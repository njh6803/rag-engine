"""데이터베이스를 읽는 일의 한도(diag-bundle 티켓 06, 명세 "점검의 한도", "단위 시험").

읽기 하나마다 한도를 걸고, 한도가 지나면 읽기를 취소하되 취소에 응하지 않는 읽기는 기다리지
않고 버려둔다. 뒤늦게 끝난 결과는 쓰지 않는다. 시험은 작은 한도와 끝나지 않는 가짜 읽기를 쓴다.
"""

import asyncio
import gc
import time

import pytest

from rag_engine.app.diag_database_read import DatabaseReadTimedOutError, read_within_limit

# 끝나지 않는 가짜를 한도에서 끊었는데도 이 시간 안에 돌아오지 못하면 기다린 것이다.
PROMPT = 3.0


async def test_한도_안에_끝난_읽기의_값을_그대로_낸다() -> None:
    async def read() -> str:
        await asyncio.sleep(0)
        return "cc33"

    assert await read_within_limit(read, 1.0) == "cc33"


async def test_한도를_넘기면_시간이_찼다고_알리고_기다리지_않는다() -> None:
    started = time.monotonic()

    async def never() -> str:
        await asyncio.Event().wait()
        raise AssertionError("끝나지 않는 가짜가 끝났다")

    with pytest.raises(DatabaseReadTimedOutError):
        await read_within_limit(never, 0.05)

    assert time.monotonic() - started < PROMPT


async def test_한도가_지나면_읽기를_취소하고_정리가_끝난_뒤에_돌아온다() -> None:
    cleaned = asyncio.Event()

    async def read() -> str:
        try:
            await asyncio.Event().wait()
        finally:
            # 읽기가 쥔 연결을 돌려주는 자리다. 돌아오기 전에 끝나 있어야 연결이 쌓이지 않는다.
            await asyncio.sleep(0.01)
            cleaned.set()
        raise AssertionError("끝나지 않는 가짜가 끝났다")

    with pytest.raises(DatabaseReadTimedOutError):
        await read_within_limit(read, 0.05)

    assert cleaned.is_set()


async def test_취소에_응하지_않는_읽기는_기다리지_않고_버려둔다() -> None:
    release = asyncio.Event()
    finished = asyncio.Event()

    async def stubborn() -> str:
        # 취소를 받아도 버티다 늦게 끝나는 읽기다.
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            await release.wait()
            finished.set()
        return "늦은 값"

    started = time.monotonic()
    with pytest.raises(DatabaseReadTimedOutError):
        await read_within_limit(stubborn, 0.05, cancel_grace=0.05)

    assert time.monotonic() - started < PROMPT
    assert not finished.is_set()
    release.set()  # 버려둔 읽기가 뒤늦게 끝나도 그 값을 받는 곳이 없다
    await asyncio.sleep(0.05)
    assert finished.is_set()


async def test_읽기가_낸_오류는_시간이_찬_것으로_바꾸지_않고_그대로_올린다() -> None:
    async def broken() -> str:
        raise ConnectionError("끊겼다")

    with pytest.raises(ConnectionError):
        await read_within_limit(broken, 1.0)


async def test_읽기가_스스로_낸_시간_초과는_한도가_찬_것이_아니다() -> None:
    async def own_timeout() -> str:
        raise TimeoutError("읽기 안의 시간 초과")

    with pytest.raises(TimeoutError) as raised:
        await read_within_limit(own_timeout, 1.0)

    assert not isinstance(raised.value, DatabaseReadTimedOutError)


async def test_바깥에서_취소하면_읽기도_취소한다() -> None:
    started = asyncio.Event()
    cancelled = asyncio.Event()

    async def read() -> str:
        started.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.set()
            raise
        return "끝나지 않는다"

    task = asyncio.create_task(read_within_limit(read, 30.0))
    await started.wait()
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task
    await asyncio.sleep(0)
    assert cancelled.is_set()


async def test_읽기가_오류로_끝난_순간_바깥이_취소돼도_그_오류가_로그에_실리지_않는다() -> None:
    # 드라이버의 오류 글에는 호스트나 사용자 이름이 들 수 있어, 아무도 회수하지 않은 읽기의
    # 오류가 asyncio의 "never retrieved" 로그로 새면 안 된다(원칙 V).
    loop = asyncio.get_running_loop()
    leaked: list[str] = []
    loop.set_exception_handler(lambda _loop, context: leaked.append(str(context)))

    async def read() -> str:
        await asyncio.sleep(0)
        raise ConnectionError("표지-비밀-호스트-글")

    try:
        outer = asyncio.ensure_future(read_within_limit(read, 5.0))
        await asyncio.sleep(0)
        await asyncio.sleep(0)  # 읽기가 오류로 끝났고 바깥은 그 결과를 아직 보지 못했다
        outer.cancel()
        await asyncio.wait({outer})
        del outer
        gc.collect()
        await asyncio.sleep(0)
        gc.collect()
    finally:
        loop.set_exception_handler(None)

    assert leaked == []


async def test_한도_인자가_음수이거나_0이면_바로_시간이_찬다() -> None:
    async def never() -> str:
        await asyncio.Event().wait()
        raise AssertionError("끝나지 않는 가짜가 끝났다")

    with pytest.raises(DatabaseReadTimedOutError):
        await read_within_limit(never, 0.0)
