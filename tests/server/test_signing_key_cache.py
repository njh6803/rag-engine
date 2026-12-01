"""서명 키를 메모리에 두고 10초마다 다시 읽는 부품(admin 05, 명세 "서명 키와 로그인을 끊는 일").

서버를 띄우지 않고 가짜 읽기와 가짜 시계로 본다. 실제 서버에서 옛 짧은 JWT가 401이 되는 장면은
`test_signing_key_reload.py`가 HTTP로 본다. 여기서는 다시 읽기의 규칙(한 번에 하나, 5초 한도, 늦게
돌아온 결과 버리기, 시작한 요청과 따로 돌기, 실패해도 시각 적기)을 본다.
"""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

import pytest

from rag_engine.adapters.log_format import JsonLinesFormatter
from rag_engine.domain.errors import ConfigurationError
from rag_engine.domain.operators import SigningKey
from rag_engine.server.signing_key_cache import SigningKeyCache

START = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)
OLD = b"o" * 32
NEW = b"n" * 32


class Clock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


class Reader:
    """읽을 때마다 `key`를 읽어 두고(읽기를 시작한 때의 값), `gate`가 닫혀 있으면 열릴 때까지
    붙잡았다가 돌려준다. `ignore_cancel`이면 취소를 받아도 끝까지 기다렸다 돌려준다."""

    def __init__(self) -> None:
        self.key: bytes | None = OLD
        self.calls = 0
        self.gate = asyncio.Event()
        self.gate.set()
        self.failure: Exception | None = None
        self.ignore_cancel = False
        self.cancel_notices = 0

    async def __call__(self) -> SigningKey | None:
        self.calls += 1
        snapshot = self.key
        if self.failure is not None:
            raise self.failure
        try:
            await self.gate.wait()
        except asyncio.CancelledError:
            self.cancel_notices += 1
            if not self.ignore_cancel:
                raise
            await self.gate.wait()
        return None if snapshot is None else SigningKey(key=snapshot, created_at=START)


def _cache(reader: Reader, clock: Clock, *, timeout: float = 0.2) -> SigningKeyCache:
    return SigningKeyCache(reader, clock, interval=timedelta(seconds=10), reload_timeout=timeout)


async def _settle() -> None:
    for _ in range(5):
        await asyncio.sleep(0)


def _warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]


async def test_뜰_때_한_번_읽고_10초_안에는_다시_읽지_않는다() -> None:
    reader, clock = Reader(), Clock()
    cache = _cache(reader, clock)
    await cache.start()

    clock.advance(9.9)
    reader.key = NEW

    assert await cache.current() == OLD
    assert reader.calls == 1


async def test_뜰_때_키가_없으면_설정_오류다() -> None:
    reader = Reader()
    reader.key = None

    with pytest.raises(ConfigurationError, match="rag-engine migrate"):
        await _cache(reader, Clock()).start()


async def test_10초가_지나면_다시_읽고_바뀐_키를_쓴다() -> None:
    reader, clock = Reader(), Clock()
    cache = _cache(reader, clock)
    await cache.start()
    reader.key = NEW

    clock.advance(10)

    assert await cache.current() == NEW
    assert reader.calls == 2


async def test_도는_동안_온_요청은_모두_그_다시_읽기를_기다려_그_결과를_쓴다() -> None:
    reader, clock = Reader(), Clock()
    cache = _cache(reader, clock, timeout=5)
    await cache.start()
    reader.key = NEW
    clock.advance(11)
    reader.gate.clear()

    waiters = [asyncio.create_task(cache.current()) for _ in range(5)]
    await _settle()
    assert not any(waiter.done() for waiter in waiters)
    reader.gate.set()

    assert await asyncio.gather(*waiters) == [NEW] * 5
    assert reader.calls == 2


async def test_다시_읽기를_시작한_요청이_끊겨도_읽기는_멈추지_않는다() -> None:
    reader, clock = Reader(), Clock()
    cache = _cache(reader, clock, timeout=5)
    await cache.start()
    reader.key = NEW
    clock.advance(11)
    reader.gate.clear()
    starter = asyncio.create_task(cache.current())
    await _settle()
    follower = asyncio.create_task(cache.current())
    await _settle()

    starter.cancel()
    await _settle()
    reader.gate.set()

    assert await follower == NEW
    assert reader.calls == 2


async def test_한도를_넘기면_그_순간_실패로_끝나_기다린_요청은_메모리의_키를_쓰고_경고를_남긴다(
    caplog: pytest.LogCaptureFixture,
) -> None:
    reader, clock = Reader(), Clock()
    cache = _cache(reader, clock, timeout=0.05)
    await cache.start()
    reader.key = NEW
    clock.advance(11)
    reader.gate.clear()

    with caplog.at_level(logging.WARNING):
        key = await cache.current()

    assert key == OLD
    assert _warnings(caplog) == ["signing_key_reload_timed_out"]


async def test_한도를_넘긴_읽기에는_취소를_알린다() -> None:
    reader, clock = Reader(), Clock()
    cache = _cache(reader, clock, timeout=0.05)
    await cache.start()
    clock.advance(11)
    reader.gate.clear()

    await cache.current()
    await _settle()

    assert reader.cancel_notices == 1, f"읽기가 받은 취소 알림 {reader.cancel_notices}번"


async def test_읽기_시각은_읽기를_시작한_때이고_끝난_때가_아니다() -> None:
    reader, clock = Reader(), Clock()
    cache = _cache(reader, clock, timeout=5)
    await cache.start()
    clock.advance(11)
    reader.gate.clear()
    waiter = asyncio.create_task(cache.current())
    await _settle()
    clock.advance(5)  # 읽기가 붙잡힌 동안 시계가 흐른다
    reader.key = NEW
    reader.gate.set()
    assert await waiter == OLD

    # 읽기를 시작한 때(11초)에서 10초가 지났으면 끝난 때(16초)에서 5.5초뿐이어도 다시 읽는다.
    clock.advance(5.5)
    reader.key = b"x" * 32

    assert await cache.current() == b"x" * 32
    assert reader.calls == 3


async def test_뜰_때의_읽기_시각도_읽기를_시작한_때다() -> None:
    reader, clock = Reader(), Clock()
    cache = _cache(reader, clock, timeout=5)
    reader.gate.clear()
    starting = asyncio.create_task(cache.start())
    await _settle()
    clock.advance(5)
    reader.gate.set()
    await starting

    # 뜨기 시작한 때(0초)에서 10초가 지났으면 끝난 때(5초)에서 5.5초뿐이어도 다시 읽는다.
    clock.advance(5.5)
    reader.key = NEW

    assert await cache.current() == NEW
    assert reader.calls == 2


async def test_늦게_돌아온_결과는_버리고_하나만_도는_자리도_비워_10초_뒤_다음_읽기가_선다() -> None:
    reader, clock = Reader(), Clock()
    reader.ignore_cancel = True
    cache = _cache(reader, clock, timeout=0.05)
    await cache.start()
    reader.key = NEW
    clock.advance(11)
    reader.gate.clear()
    assert await cache.current() == OLD
    assert reader.calls == 2

    # 취소를 무시한 앞의 읽기가 늦게 돌아와도 메모리의 키는 그대로다.
    reader.gate.set()
    await _settle()
    assert await cache.current() == OLD
    assert reader.calls == 2

    clock.advance(10)
    assert await cache.current() == NEW
    assert reader.calls == 3


async def test_앞의_읽기가_옛_키로_돌아와도_뒤의_성공한_읽기의_키를_덮지_못한다() -> None:
    reader, clock = Reader(), Clock()
    reader.ignore_cancel = True
    cache = _cache(reader, clock, timeout=0.05)
    await cache.start()
    clock.advance(11)
    reader.gate.clear()
    assert await cache.current() == OLD  # 옛 키를 읽어 두고 붙잡힌 읽기가 5초를 넘겨 실패했다
    reader.key = NEW
    reader.gate.set()
    clock.advance(10)

    assert await cache.current() == NEW
    await _settle()
    assert await cache.current() == NEW


async def test_읽기가_실패하면_메모리의_키를_쓰고_경고를_남기며_시각은_실패해도_적는다(
    caplog: pytest.LogCaptureFixture,
) -> None:
    reader, clock = Reader(), Clock()
    cache = _cache(reader, clock)
    await cache.start()
    reader.failure = RuntimeError("연결이 끊겼다")

    with caplog.at_level(logging.WARNING):
        clock.advance(11)
        assert await cache.current() == OLD
        clock.advance(5)
        assert await cache.current() == OLD
        assert reader.calls == 2
        clock.advance(6)
        assert await cache.current() == OLD

    assert reader.calls == 3
    assert _warnings(caplog) == ["signing_key_reload_failed"] * 2


async def test_다시_읽었는데_키가_없으면_실패로_보고_메모리의_키를_쓴다(
    caplog: pytest.LogCaptureFixture,
) -> None:
    reader, clock = Reader(), Clock()
    cache = _cache(reader, clock)
    await cache.start()
    reader.key = None

    with caplog.at_level(logging.WARNING):
        clock.advance(10)
        assert await cache.current() == OLD

    assert _warnings(caplog) == ["signing_key_reload_failed"]


async def test_경고_로그에_예외의_글과_키의_값이_없다(caplog: pytest.LogCaptureFixture) -> None:
    reader, clock = Reader(), Clock()
    cache = _cache(reader, clock)
    await cache.start()
    reader.failure = RuntimeError(f"읽다가 {OLD!r}에서 실패")

    with caplog.at_level(logging.WARNING):
        clock.advance(10)
        await cache.current()

    formatter = JsonLinesFormatter()
    lines = [formatter.format(record) for record in caplog.records]
    assert lines
    assert all("ooooo" not in line and "읽다가" not in line for line in lines)
