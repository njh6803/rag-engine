"""한도로 끊은 데이터베이스 읽기가 연결을 쥔 채 남지 않는다(diag-bundle 티켓 06, 명세 "점검의
한도", "서버 시험과 계약 시험").

테스트 PostgreSQL에서 답이 늦는 읽기(`pg_sleep`)를 한도로 끊기를 되풀이하고, 되풀이하기 전과
뒤에 엔진 풀이 빌려 준 연결의 수와 데이터베이스가 보는 접속의 수가 같은지 본다. 읽기를 취소해서
연결을 돌려주는 길이 서는지(`statement_timeout`을 걸지 않아도 되는지)를 가르는 시험이다. 근거가 된
측정은 `.scratch/diag-bundle/probes/database-read-cancel/`이다.
"""

import asyncio
import time

import psycopg
import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncEngine

from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.migrate import head_revision, revision_chain
from rag_engine.adapters.postgres.schema_revision import PostgresSchemaRevisionReader
from rag_engine.app.diag_database_read import DatabaseReadTimedOutError, read_within_limit

SLEEP_SECONDS = 20
ROUNDS = 5
READ_LIMIT = 0.3
# 답이 늦는 읽기를 한도로 끊고도 이 시간 안에 돌아오지 못하면 읽기가 끝나기를 기다린 것이다.
PROMPT = 5.0


def _server_connections(database_url: str) -> int:
    """이 데이터베이스에 붙어 있는 접속의 수(이 확인 자신은 뺀다)."""
    with psycopg.connect(database_url) as connection:
        row = connection.execute(
            "SELECT count(*) FROM pg_stat_activity"
            " WHERE datname = current_database() AND pid <> pg_backend_pid()"
        ).fetchone()
    assert row is not None
    return int(row[0])


def _borrowed(engine: AsyncEngine) -> int:
    pool = engine.pool
    checkedout = getattr(pool, "checkedout", None)
    assert callable(checkedout)
    count = checkedout()
    assert isinstance(count, int)
    return count


async def _server_connections_settle(database_url: str, expected: int) -> int:
    """닫은 접속을 데이터베이스가 목록에서 치우기까지 잠깐 기다려 접속의 수를 낸다."""
    deadline = time.monotonic() + 3.0
    count = _server_connections(database_url)
    while count > expected and time.monotonic() < deadline:
        await asyncio.sleep(0.05)
        count = _server_connections(database_url)
    return count


async def test_모양_번호를_읽는_어댑터는_올린_데이터베이스에서_사슬의_끝을_낸다(
    engine: AsyncEngine,
) -> None:
    assert (
        await PostgresSchemaRevisionReader(lambda: engine).read_schema_revision() == head_revision()
    )
    assert head_revision() == revision_chain()[-1]


def _idle(engine: AsyncEngine) -> int:
    """엔진 풀이 돌려받아 쥐고 있는 연결의 수."""
    checkedin = getattr(engine.pool, "checkedin", None)
    assert callable(checkedin)
    count = checkedin()
    assert isinstance(count, int)
    return count


async def test_엔진은_처음_읽을_때_한_번_만들고_dispose가_그_엔진을_닫는다(
    empty_database_url: str,
) -> None:
    created: list[AsyncEngine] = []

    def factory() -> AsyncEngine:
        engine = create_engine(empty_database_url)
        created.append(engine)
        return engine

    reader = PostgresSchemaRevisionReader(factory)
    await reader.dispose()  # 읽은 적이 없으면 엔진을 만들지도 않고 할 일도 없다
    assert created == []

    assert await reader.read_schema_revision() is None  # 표가 없는 빈 데이터베이스다
    assert await reader.read_schema_revision() is None
    assert len(created) == 1
    assert _idle(created[0]) == 1  # 읽은 연결은 풀로 돌아와 있다

    await reader.dispose()
    assert _idle(created[0]) == 0


async def test_엔진을_만들지_못하면_읽기의_오류로_올라오고_dispose는_할_일이_없다() -> None:
    def broken() -> AsyncEngine:
        raise ValueError("만들 수 없는 주소다")

    reader = PostgresSchemaRevisionReader(broken)

    with pytest.raises(ValueError):
        await reader.read_schema_revision()
    await reader.dispose()


async def test_한도로_끊은_읽기를_되풀이해도_쥔_연결이_늘지_않는다(
    engine: AsyncEngine, empty_database_url: str
) -> None:
    async def slow_read() -> None:
        async with engine.connect() as connection:
            await connection.execute(sa.text(f"SELECT pg_sleep({SLEEP_SECONDS})"))

    before_borrowed = _borrowed(engine)
    before_connections = _server_connections(empty_database_url)
    started = time.monotonic()

    for _ in range(ROUNDS):
        with pytest.raises(DatabaseReadTimedOutError):
            await read_within_limit(slow_read, READ_LIMIT)

    assert time.monotonic() - started < PROMPT  # 20초짜리 읽기를 기다리지 않았다
    assert _borrowed(engine) == before_borrowed
    after = await _server_connections_settle(empty_database_url, before_connections)
    assert after == before_connections


async def test_한도로_끊은_뒤에도_같은_엔진으로_다시_읽을_수_있다(engine: AsyncEngine) -> None:
    async def slow_read() -> None:
        async with engine.connect() as connection:
            await connection.execute(sa.text(f"SELECT pg_sleep({SLEEP_SECONDS})"))

    with pytest.raises(DatabaseReadTimedOutError):
        await read_within_limit(slow_read, READ_LIMIT)

    reader = PostgresSchemaRevisionReader(lambda: engine)
    assert await read_within_limit(reader.read_schema_revision, 5.0) == head_revision()
