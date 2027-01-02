"""문서마다의 사본 잠금(qdrant-search 11, 명세 "사본 잠금"). 실제 테스트 PostgreSQL의 번호 잠금을
본다.
"""

import asyncio
from collections.abc import AsyncIterator

import pytest
import sqlalchemy as sa
from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine

from rag_engine.adapters.postgres.copy_locks import PostgresCopyLocks
from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.domain.identifiers import new_id

_HELD = sa.text(
    "SELECT pid FROM pg_locks WHERE locktype = 'advisory' AND database ="
    " (SELECT oid FROM pg_database WHERE datname = current_database())"
)


@pytest.fixture
async def engine(empty_database_url: str) -> AsyncIterator[AsyncEngine]:
    made = create_engine(empty_database_url)
    try:
        yield made
    finally:
        await made.dispose()


async def _holders(engine: AsyncEngine) -> list[int]:
    async with engine.connect() as connection:
        return list((await connection.execute(_HELD)).scalars())


async def _wait_until_released(engine: AsyncEngine) -> None:
    """닫은 연결의 잠금은 서버가 그 접속을 끝낼 때 풀린다."""
    async with asyncio.timeout(10):
        while await _holders(engine):
            await asyncio.sleep(0.01)


async def test_다른_쪽이_쥔_문서는_기다리지_않고_거짓이고_다른_문서는_함께_쥔다(
    engine: AsyncEngine,
) -> None:
    locks = PostgresCopyLocks(engine)
    document, other = new_id(), new_id()

    async with (
        locks.try_hold(document) as first,
        locks.try_hold(document) as second,
        locks.try_hold(other) as third,
    ):
        held = (first, second, third)

    assert held == (True, False, True)


async def _wait_until_lock_rows(engine: AsyncEngine, count: int) -> None:
    """pg_locks에는 쥔 잠금과 기다리는 잠금이 모두 보인다."""
    async with asyncio.timeout(10):
        while len(await _holders(engine)) != count:
            await asyncio.sleep(0.01)


async def test_기다리는_잠금은_다른_쪽이_풀_때까지_기다렸다_잡는다(engine: AsyncEngine) -> None:
    locks = PostgresCopyLocks(engine)
    document = new_id()
    entered = asyncio.Event()

    async def later() -> None:
        async with locks.hold(document):
            entered.set()

    async with locks.hold(document):
        waiting = asyncio.create_task(later())
        await _wait_until_lock_rows(engine, 2)
        assert not entered.is_set()

    await waiting
    assert entered.is_set()
    assert await _holders(engine) == []


async def test_기다려_잡은_잠금은_본문이_예외로_끝나도_푼다(engine: AsyncEngine) -> None:
    locks = PostgresCopyLocks(engine)

    with pytest.raises(RuntimeError, match="시험용"):
        async with locks.hold(new_id()):
            raise RuntimeError("시험용")

    assert await _holders(engine) == []


async def test_잠금을_기다리다_취소되면_잠금이_남지_않는다(engine: AsyncEngine) -> None:
    locks = PostgresCopyLocks(engine)
    document = new_id()

    async def later() -> None:
        async with locks.hold(document):
            pass

    async with locks.hold(document):
        waiting = asyncio.create_task(later())
        await _wait_until_lock_rows(engine, 2)
        waiting.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiting

    await _wait_until_released(engine)
    async with locks.try_hold(document) as again:
        assert again


async def test_블록을_나가면_풀려_다시_잡는다(engine: AsyncEngine) -> None:
    locks = PostgresCopyLocks(engine)
    document = new_id()
    async with locks.try_hold(document):
        pass

    assert await _holders(engine) == []
    async with locks.try_hold(document) as again:
        assert again


async def test_본문이_예외로_끝나도_푼다(engine: AsyncEngine) -> None:
    locks = PostgresCopyLocks(engine)

    with pytest.raises(RuntimeError, match="시험용"):
        async with locks.try_hold(new_id()):
            raise RuntimeError("시험용")

    assert await _holders(engine) == []


async def test_풀지_못한_연결은_되돌려_쓰지_않고_닫아_잠금이_남지_않는다(
    engine: AsyncEngine,
) -> None:
    locks = PostgresCopyLocks(engine)
    document = new_id()

    def refuse_unlock(*arguments: object) -> None:
        """셋째 인자가 실행할 문장이다."""
        if "pg_advisory_unlock" in str(arguments[2]):
            raise RuntimeError("시험용 풀기 실패")

    event.listen(engine.sync_engine, "before_cursor_execute", refuse_unlock)
    try:
        with pytest.raises(RuntimeError, match="풀기 실패"):
            async with locks.try_hold(document):
                pass
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", refuse_unlock)

    await _wait_until_released(engine)
    async with locks.try_hold(document) as again:
        assert again


async def test_잠금을_쥔_접속이_끊기면_풀린다(engine: AsyncEngine) -> None:
    """작업자가 죽은 것과 같다."""
    locks = PostgresCopyLocks(engine)
    document = new_id()
    holding = locks.try_hold(document)
    assert await holding.__aenter__()
    (pid,) = await _holders(engine)

    async with engine.connect() as connection:
        await connection.execute(sa.select(sa.func.pg_terminate_backend(pid)))

    await _wait_until_released(engine)
    async with locks.try_hold(document) as again:
        assert again
    # 블록을 나가며 풀지 못해도 올리지 않는다.
    await holding.__aexit__(None, None, None)
