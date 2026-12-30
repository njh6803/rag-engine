"""문서마다의 사본 잠금(`CopyLocks`). PostgreSQL의 세션 번호 잠금이다(qdrant-search 명세 "사본
잠금").

잠금마다 연결을 따로 하나 쥔다. 연결이 끊기면(작업자가 죽으면) 잠금이 저절로 풀린다. 두 정수
꼴(`pg_advisory_lock(묶음, 번호)`)이라 bigint 하나를 쓰는 다른 번호 잠금과 겹치지 않는다. 번호는
문서 UUID의 끝 네 바이트다. 다른 문서가 같은 번호를 내면 한 번에 하나만 반영할 뿐이다.
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Final
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from rag_engine.adapters.postgres.error_translation import translate, translated

# 사본 잠금의 묶음 번호.
_COPY_LOCK_GROUP: Final = 0x52414704


def _key(document_id: UUID) -> int:
    return int.from_bytes(document_id.bytes[-4:], "big", signed=True)


class PostgresCopyLocks:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    @asynccontextmanager
    async def hold(self, document_id: UUID) -> AsyncGenerator[None]:
        async with translated(), self._engine.connect() as connection:
            await connection.execution_options(isolation_level="AUTOCOMMIT")
            key = _key(document_id)
            await _lock(connection, key)
            try:
                yield
            finally:
                await _unlock(connection, key)

    @asynccontextmanager
    async def try_hold(self, document_id: UUID) -> AsyncGenerator[bool]:
        async with translated(), self._engine.connect() as connection:
            # 잠금을 쥐는 동안 트랜잭션을 열어 두지 않는다.
            await connection.execution_options(isolation_level="AUTOCOMMIT")
            key = _key(document_id)
            if not await _locked(connection, key):
                yield False
                return
            try:
                yield True
            finally:
                await _unlock(connection, key)


async def _lock(connection: AsyncConnection, key: int) -> None:
    try:
        await connection.execute(sa.select(sa.func.pg_advisory_lock(_COPY_LOCK_GROUP, key)))
    except BaseException:
        # 잡았는지 모르는 연결은 되돌려 쓰지 않는다.
        await connection.invalidate()
        raise


async def _locked(connection: AsyncConnection, key: int) -> bool:
    try:
        got = await connection.scalar(
            sa.select(sa.func.pg_try_advisory_lock(_COPY_LOCK_GROUP, key))
        )
    except BaseException:
        # 잡았는지 모르는 연결은 되돌려 쓰지 않는다.
        await connection.invalidate()
        raise
    return bool(got)


async def _unlock(connection: AsyncConnection, key: int) -> None:
    """풀지 못한 연결은 닫는다. 되돌려 쓰면 아무도 모르는 잠금이 남아 그 문서가 영영 반영되지
    않는다. 일시 오류로 풀지 못한 것은 올리지 않는다. 연결을 닫으면 잠금이 풀리고, 올리면 본문이
    마친 일의 보고를 덮는다."""
    released = False
    try:
        released = bool(
            await connection.scalar(sa.select(sa.func.pg_advisory_unlock(_COPY_LOCK_GROUP, key)))
        )
    except DBAPIError as error:
        if translate(error) is None:
            raise
    finally:
        if not released:
            await connection.invalidate()
