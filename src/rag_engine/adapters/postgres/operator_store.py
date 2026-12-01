"""`OperatorStore` 어댑터(admin 명세 "층과 의존성"). 작업 단위가 연 연결과 트랜잭션을 공유한다.

시각은 모두 부르는 쪽이 주입한 시계에서 읽어 넘긴 값이고 SQL의 `now()`나 칸의 기본값을 쓰지
않는다. 계정, 로그인 한 건과 첫 갱신용 번호, 로그인을 끊는 일, 서명 키, 로그인 기록, 갱신용
번호를 잠가 읽고 쓰고 바꾸는 일을 연다. 비밀번호 링크의 메서드는 그 표를 쓰는 티켓이 더한다.
"""

from datetime import datetime, timedelta
from uuid import UUID

import sqlalchemy as sa
from psycopg.errors import UniqueViolation
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection

from rag_engine.adapters.postgres import tables
from rag_engine.domain.operators import (
    LoginEvent,
    LoginSession,
    OperatorAccount,
    OperatorAccountConflict,
    OperatorTier,
    RefreshTarget,
    SigningKey,
)

# `signing_keys`는 한 줄뿐이고 그 줄의 `id`는 언제나 1이다.
_SIGNING_KEY_ID = 1


def _account(row: sa.RowMapping) -> OperatorAccount:
    return OperatorAccount(
        name=row["name"],
        tier=OperatorTier(row["tier"]),
        password_hash=row["password_hash"],
        disabled_at=row["disabled_at"],
        failed_attempts=row["failed_attempts"],
        locked_until=row["locked_until"],
        created_at=row["created_at"],
    )


class PostgresOperatorStore:
    def __init__(self, connection: AsyncConnection) -> None:
        self._connection = connection

    async def add_account(self, account: OperatorAccount) -> None:
        # 실패한 문장은 트랜잭션을 못 쓰게 만들므로 저장점 안에서 넣어 충돌만 올린다.
        try:
            async with self._connection.begin_nested():
                await self._connection.execute(
                    sa.insert(tables.operator_accounts).values(
                        name=account.name,
                        tier=account.tier.value,
                        password_hash=account.password_hash,
                        disabled_at=account.disabled_at,
                        failed_attempts=account.failed_attempts,
                        locked_until=account.locked_until,
                        created_at=account.created_at,
                    )
                )
        except IntegrityError as error:
            # 유일 제약(이름이 기본 키, 시스템 관리자 부분 유일 색인)의 위반만 충돌이다. CHECK나
            # NOT NULL 위반은 코드의 잘못이라 그대로 올린다.
            if not isinstance(error.orig, UniqueViolation):
                raise
            raise OperatorAccountConflict(
                "같은 이름의 계정이 있거나 시스템 관리자가 이미 있다"
            ) from None

    async def get_account(self, name: str) -> OperatorAccount | None:
        statement = sa.select(tables.operator_accounts).where(
            tables.operator_accounts.c.name == name
        )
        return await self._one_account(statement)

    async def count_accounts(self) -> int:
        result = await self._connection.execute(
            sa.select(sa.func.count()).select_from(tables.operator_accounts)
        )
        return result.scalar_one()

    async def lock_account(self, name: str) -> OperatorAccount | None:
        statement = (
            sa.select(tables.operator_accounts)
            .where(tables.operator_accounts.c.name == name)
            .with_for_update()
        )
        return await self._one_account(statement)

    async def lock_system_admin(self) -> OperatorAccount | None:
        statement = (
            sa.select(tables.operator_accounts)
            .where(tables.operator_accounts.c.tier == OperatorTier.SYSTEM_ADMIN.value)
            .with_for_update()
        )
        return await self._one_account(statement)

    async def _one_account(
        self, statement: sa.Select[tuple[object, ...]]
    ) -> OperatorAccount | None:
        result = await self._connection.execute(statement)
        row = result.mappings().one_or_none()
        return None if row is None else _account(row)

    async def reset_password(self, name: str, password_hash: str) -> None:
        await self._connection.execute(
            sa.update(tables.operator_accounts)
            .where(tables.operator_accounts.c.name == name)
            .values(password_hash=password_hash, failed_attempts=0, locked_until=None)
        )

    async def set_failures(
        self, name: str, failed_attempts: int, locked_until: datetime | None
    ) -> None:
        await self._connection.execute(
            sa.update(tables.operator_accounts)
            .where(tables.operator_accounts.c.name == name)
            .values(failed_attempts=failed_attempts, locked_until=locked_until)
        )

    async def clear_failures(self, name: str, *, new_password_hash: str | None = None) -> None:
        values: dict[str, object] = {"failed_attempts": 0, "locked_until": None}
        if new_password_hash is not None:
            values["password_hash"] = new_password_hash
        await self._connection.execute(
            sa.update(tables.operator_accounts)
            .where(tables.operator_accounts.c.name == name)
            .values(**values)
        )

    async def add_login_session(self, session: LoginSession, refresh_token_hash: str) -> None:
        await self._connection.execute(
            sa.insert(tables.login_sessions).values(
                id=session.id,
                account_name=session.account_name,
                logged_in_at=session.logged_in_at,
                last_refreshed_at=session.last_refreshed_at,
                revoked_at=session.revoked_at,
            )
        )
        await self._connection.execute(
            sa.insert(tables.refresh_tokens).values(
                token_hash=refresh_token_hash,
                session_id=session.id,
                created_at=session.logged_in_at,
            )
        )

    async def end_login(self, session_id: UUID, ended_at: datetime) -> None:
        await self._connection.execute(
            sa.update(tables.login_sessions)
            .where(
                tables.login_sessions.c.id == session_id,
                tables.login_sessions.c.revoked_at.is_(None),
            )
            .values(revoked_at=ended_at)
        )

    async def lock_refresh_target(self, token_hash: str) -> RefreshTarget | None:
        tokens = tables.refresh_tokens
        sessions = tables.login_sessions
        session_id = (
            await self._connection.execute(
                sa.select(tokens.c.session_id).where(tokens.c.token_hash == token_hash)
            )
        ).scalar_one_or_none()
        if session_id is None:
            return None
        # 줄을 잠근 뒤에 쓴 시각을 읽는다. 앞선 요청이 커밋하기를 기다렸다가 새로 읽어야 그 요청이
        # 적은 쓴 시각을 본다(READ COMMITTED는 문장마다 새로 읽는다).
        row = (
            (
                await self._connection.execute(
                    sa.select(sessions).where(sessions.c.id == session_id).with_for_update()
                )
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            return None
        used_at = (
            await self._connection.execute(
                sa.select(tokens.c.used_at).where(tokens.c.token_hash == token_hash)
            )
        ).scalar_one_or_none()
        return RefreshTarget(
            session=LoginSession(
                id=row["id"],
                account_name=row["account_name"],
                logged_in_at=row["logged_in_at"],
                last_refreshed_at=row["last_refreshed_at"],
                revoked_at=row["revoked_at"],
            ),
            token_used_at=used_at,
        )

    async def mark_refresh_token_used(self, token_hash: str, used_at: datetime) -> None:
        tokens = tables.refresh_tokens
        await self._connection.execute(
            sa.update(tokens)
            .where(tokens.c.token_hash == token_hash, tokens.c.used_at.is_(None))
            .values(used_at=used_at)
        )

    async def add_refresh_token(
        self, session_id: UUID, token_hash: str, created_at: datetime
    ) -> None:
        await self._connection.execute(
            sa.insert(tables.refresh_tokens).values(
                token_hash=token_hash, session_id=session_id, created_at=created_at
            )
        )

    async def touch_login(self, session_id: UUID, refreshed_at: datetime) -> None:
        await self._connection.execute(
            sa.update(tables.login_sessions)
            .where(tables.login_sessions.c.id == session_id)
            .values(last_refreshed_at=refreshed_at)
        )

    async def delete_ended_logins(
        self, name: str, *, now: datetime, idle: timedelta, total: timedelta
    ) -> None:
        sessions = tables.login_sessions
        await self._connection.execute(
            sa.delete(sessions).where(
                sessions.c.account_name == name,
                sa.or_(
                    sessions.c.revoked_at.is_not(None),
                    sessions.c.last_refreshed_at <= now - idle,
                    sessions.c.logged_in_at <= now - total,
                ),
            )
        )

    async def end_logins_of(self, name: str, ended_at: datetime) -> None:
        await self._connection.execute(
            sa.update(tables.login_sessions)
            .where(
                tables.login_sessions.c.account_name == name,
                tables.login_sessions.c.revoked_at.is_(None),
            )
            .values(revoked_at=ended_at)
        )

    async def get_signing_key(self) -> SigningKey | None:
        result = await self._connection.execute(
            sa.select(tables.signing_keys.c.key, tables.signing_keys.c.created_at)
        )
        row = result.one_or_none()
        return None if row is None else SigningKey(key=bytes(row.key), created_at=row.created_at)

    async def add_signing_key_if_absent(self, key: SigningKey) -> None:
        await self._connection.execute(
            postgres_insert(tables.signing_keys)
            .values(id=_SIGNING_KEY_ID, key=key.key, created_at=key.created_at)
            .on_conflict_do_nothing(index_elements=[tables.signing_keys.c.id])
        )

    async def replace_signing_key(self, key: SigningKey) -> None:
        statement = postgres_insert(tables.signing_keys).values(
            id=_SIGNING_KEY_ID, key=key.key, created_at=key.created_at
        )
        await self._connection.execute(
            statement.on_conflict_do_update(
                index_elements=[tables.signing_keys.c.id],
                set_={"key": statement.excluded.key, "created_at": statement.excluded.created_at},
            )
        )

    async def add_login_event(self, event: LoginEvent) -> None:
        await self._connection.execute(
            sa.insert(tables.login_events).values(
                occurred_at=event.occurred_at,
                kind=event.kind.value,
                target_account=event.target_account,
                actor_account=event.actor_account,
                remote_address=event.remote_address,
            )
        )
