"""`TokenStore` 어댑터(명세 "포트 열셋과 그 값"). 다른 표와 한 트랜잭션에 들 일이 없어 작업 단위
밖에서 부른다. 한 호출이 연결 하나를 열어 커밋까지 끝낸다."""

from collections.abc import Collection
from datetime import datetime
from typing import Final
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from rag_engine.adapters.postgres import tables
from rag_engine.domain.entities import Token, TokenRole
from rag_engine.domain.errors import ReaderTokensChanged

# 읽기 토큰을 바꾸는 트랜잭션끼리 차례를 세우는 advisory lock의 키. `catalog.py`의 키와 다르다.
READER_TOKEN_LOCK_KEY: Final = 0x52414703
# 그 잠금과 행 잠금을 기다리는 한도. 저장할 때마다 읽는다.
LOCK_TIMEOUT_SECONDS: Final = 10


def _token(row: sa.RowMapping) -> Token:
    return Token(
        id=row["id"],
        name=row["name"],
        token_hash=row["token_hash"],
        role=TokenRole(row["role"]),
        knowledge_base_ids=tuple(row["knowledge_base_ids"]),
        expires_at=row["expires_at"],
        revoked_at=row["revoked_at"],
        created_at=row["created_at"],
    )


async def _insert(connection: AsyncConnection, token: Token) -> None:
    await connection.execute(
        sa.insert(tables.tokens).values(
            id=token.id,
            name=token.name,
            token_hash=token.token_hash,
            role=token.role.value,
            knowledge_base_ids=list(token.knowledge_base_ids),
            expires_at=token.expires_at,
            revoked_at=token.revoked_at,
            created_at=token.created_at,
        )
    )


class PostgresTokenStore:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def add(self, token: Token) -> None:
        async with self._engine.begin() as connection:
            await _insert(connection, token)

    async def replace_live_readers(self, token: Token, confirmed_ids: Collection[UUID]) -> None:
        now = token.created_at
        live = sa.select(tables.tokens.c.id).where(
            tables.tokens.c.name == token.name,
            tables.tokens.c.role == TokenRole.READER.value,
            tables.tokens.c.revoked_at.is_(None),
            sa.or_(tables.tokens.c.expires_at.is_(None), tables.tokens.c.expires_at > now),
        )
        timeout = f"{int(LOCK_TIMEOUT_SECONDS * 1000)}ms"
        async with self._engine.begin() as connection:
            # 셋째 인자가 참이라 이 트랜잭션에만 걸린다.
            local = sa.func.set_config("lock_timeout", timeout, sa.true())
            await connection.execute(sa.select(local))
            await connection.execute(
                sa.select(sa.func.pg_advisory_xact_lock(READER_TOKEN_LOCK_KEY))
            )
            # 잠금과 다른 문장이라야 기다리는 동안 커밋된 것을 읽는다. 문장마다 스냅샷이 새로
            # 잡힌다.
            found = set((await connection.execute(live)).scalars())
            if found != set(confirmed_ids):
                raise ReaderTokensChanged
            await connection.execute(
                sa.update(tables.tokens)
                .where(tables.tokens.c.id.in_(found), tables.tokens.c.revoked_at.is_(None))
                .values(revoked_at=now)
            )
            await _insert(connection, token)

    async def get(self, token_id: UUID) -> Token | None:
        return await self._get_where(tables.tokens.c.id == token_id)

    async def get_by_hash(self, token_hash: str) -> Token | None:
        return await self._get_where(tables.tokens.c.token_hash == token_hash)

    async def _get_where(self, condition: sa.ColumnElement[bool]) -> Token | None:
        async with self._engine.connect() as connection:
            result = await connection.execute(sa.select(tables.tokens).where(condition))
            row = result.mappings().one_or_none()
        return None if row is None else _token(row)

    async def list_tokens(self) -> list[Token]:
        # UUIDv7은 시간순이라 id 순이 만든 순서다.
        async with self._engine.connect() as connection:
            result = await connection.execute(sa.select(tables.tokens).order_by(tables.tokens.c.id))
            return [_token(row) for row in result.mappings()]

    async def revoke(self, token_id: UUID, revoked_at: datetime) -> None:
        async with self._engine.begin() as connection:
            await connection.execute(
                sa.update(tables.tokens)
                .where(tables.tokens.c.id == token_id, tables.tokens.c.revoked_at.is_(None))
                .values(revoked_at=revoked_at)
            )

    async def has_live_admin(self, now: datetime) -> bool:
        live_admin = (
            sa.select(sa.literal(1))
            .select_from(tables.tokens)
            .where(
                tables.tokens.c.role == TokenRole.ADMIN.value,
                tables.tokens.c.revoked_at.is_(None),
                sa.or_(tables.tokens.c.expires_at.is_(None), tables.tokens.c.expires_at > now),
            )
        )
        async with self._engine.connect() as connection:
            result = await connection.execute(sa.select(sa.exists(live_admin)))
            return bool(result.scalar_one())
