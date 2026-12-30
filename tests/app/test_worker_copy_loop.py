"""작업자의 반영 반복(qdrant-search 11, 명세 "밀린 표시를 훑는 반영 반복", "진단 묶음과 로그").

실제 테스트 PostgreSQL과 Qdrant 위에서 `run_copy_loop`와 `serve`를 돌린다. 반복이 언제 도는지,
예외와 종료 신호를 어떻게 다루는지, 로그에 무엇을 몇 번 남기는지를 본다.
"""

import asyncio
import json
import logging
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import replace
from uuid import UUID, uuid4

import pytest
from tests.support.copy_world import CopyWorld
from tests.support.docx_files import docx_bytes
from tests.support.interleaving import FlakyUnitOfWork
from tests.support.pipeline import LEASE_SECONDS
from tests.support.search_copy import Operation
from tests.support.search_copy_marks import all_marks

from rag_engine.adapters.log_format import JsonLinesFormatter
from rag_engine.domain.errors import CopyFailureReason
from rag_engine.worker import copy_loop
from rag_engine.worker.copy_loop import run_copy_loop
from rag_engine.worker.service import WorkerConfig, serve

WAIT_SECONDS = 30.0
POLL_SECONDS = 0.02
# 종료 시험이 폴링으로 지나가지 않도록 대기 기한보다 훨씬 길게 둔다.
LONG_POLL_SECONDS = 5 * WAIT_SECONDS
LOGGER = "rag_engine.worker.copy_loop"


@asynccontextmanager
async def _looping(
    copy_world: CopyWorld, *, poll_seconds: float = POLL_SECONDS
) -> AsyncGenerator[asyncio.Task[None]]:
    stop = asyncio.Event()
    task = asyncio.create_task(run_copy_loop(copy_world.deps, stop, poll_seconds=poll_seconds))
    try:
        yield task
    finally:
        stop.set()
        async with asyncio.timeout(WAIT_SECONDS):
            await task


async def _until(condition: Callable[[], Awaitable[bool]]) -> None:
    async with asyncio.timeout(WAIT_SECONDS):
        while not await condition():
            await asyncio.sleep(0.01)


def _settled(copy_world: CopyWorld) -> Callable[[], Awaitable[bool]]:
    """다 채웠고 남은 표시가 없는지 보는 조건."""

    async def check() -> bool:
        state = await copy_world.state()
        if state is None or state.filled_at is None:
            return False
        return not await all_marks(copy_world.pipeline.engine)

    return check


def _lines(caplog: pytest.LogCaptureFixture) -> list[dict[str, object]]:
    formatter = JsonLinesFormatter()
    return [
        json.loads(formatter.format(record)) for record in caplog.records if record.name == LOGGER
    ]


def _events(caplog: pytest.LogCaptureFixture) -> list[object]:
    return [line["event"] for line in _lines(caplog)]


def _attempted(
    copy_world: CopyWorld, operation: Operation, times: int
) -> Callable[[], Awaitable[bool]]:
    async def check() -> bool:
        return copy_world.faulty.attempts.count(operation) >= times

    return check


def _listed_again(copy_world: CopyWorld) -> Callable[[], Awaitable[bool]]:
    """지금부터 컬렉션의 목록을 두 번 더 읽으려 했는지 보는 조건."""
    done = copy_world.faulty.attempts.count(Operation.LIST_COLLECTIONS)
    return _attempted(copy_world, Operation.LIST_COLLECTIONS, done + 2)


class _SilentListener:
    async def run(self, on_notify: Callable[[], None], ready: asyncio.Event) -> None:
        ready.set()
        await asyncio.Event().wait()


async def test_작업자는_뜨자마자_있던_문서를_채우고_그_뒤에_올린_문서도_반영한다(
    copy_world: CopyWorld,
) -> None:
    await copy_world.index("규정.docx")
    stop = asyncio.Event()
    config = WorkerConfig(
        worker_id="worker-test",
        lease_seconds=LEASE_SECONDS,
        concurrency=1,
        poll_seconds=POLL_SECONDS,
    )
    worker = asyncio.create_task(
        serve(
            copy_world.pipeline.deps(),
            config,
            stop=stop,
            listener=_SilentListener(),
            schedules=copy_world.pipeline.schedules(),
            reflection=copy_world.deps,
        )
    )
    try:
        await _until(_settled(copy_world))
        await copy_world.pipeline.ingest(docx_bytes("휴가.docx", "휴가 규정이다."), "휴가.docx")

        async def reflected() -> bool:
            return len(await copy_world.expected()) == 2 and await _settled(copy_world)()

        await _until(reflected)
        assert await copy_world.stored() == await copy_world.expected()
    finally:
        stop.set()
        async with asyncio.timeout(WAIT_SECONDS):
            await worker


async def test_종료_신호를_받으면_다음_차례를_기다리지_않고_끝난다(
    copy_world: CopyWorld,
) -> None:
    async with _looping(copy_world, poll_seconds=LONG_POLL_SECONDS):
        await _until(_settled(copy_world))


async def test_종료_신호를_받으면_보내던_요청을_마치고_끝나며_남은_것은_표시로_남는다(
    copy_world: CopyWorld,
) -> None:
    await copy_world.drain()
    document = await copy_world.index("규정.docx")
    await copy_world.fill_chunks(document, 201)
    hold = copy_world.faulty.hold(Operation.UPSERT_CHUNKS)
    stop = asyncio.Event()
    task = asyncio.create_task(run_copy_loop(copy_world.deps, stop, poll_seconds=POLL_SECONDS))
    async with asyncio.timeout(WAIT_SECONDS):
        await hold.entered.wait()

    stop.set()
    hold.release.set()

    async with asyncio.timeout(WAIT_SECONDS):
        await task
    assert copy_world.faulty.attempts.count(Operation.UPSERT_CHUNKS) == 1
    assert len(await copy_world.stored()) == 200
    assert [mark.document_id for mark in await all_marks(copy_world.pipeline.engine)] == [document]


@pytest.mark.parametrize(
    ("error", "event"),
    [
        (RuntimeError("남기면 안 되는 글"), "copy_loop_failed"),
        (None, "copy_loop_database_unavailable"),
    ],
)
async def test_반복의_예외는_종류만_남기고_다음_차례에_이어_한다(
    copy_world: CopyWorld,
    caplog: pytest.LogCaptureFixture,
    error: Exception | None,
    event: str,
) -> None:
    await copy_world.index("규정.docx")
    flaky = FlakyUnitOfWork(copy_world.pipeline.unit_of_work)
    flaky.fail_next(1, error=error)
    stop = asyncio.Event()

    with caplog.at_level(logging.INFO, logger=LOGGER):
        task = asyncio.create_task(
            run_copy_loop(
                replace(copy_world.deps, unit_of_work=flaky), stop, poll_seconds=POLL_SECONDS
            )
        )
        try:
            await _until(_settled(copy_world))
        finally:
            stop.set()
            await task

    assert _events(caplog).count(event) == 1
    assert "남기면 안 되는 글" not in "".join(
        json.dumps(line, ensure_ascii=False) for line in _lines(caplog)
    )


async def test_채우기의_시작과_끝을_버전과_수와_시간만_적어_남긴다(
    copy_world: CopyWorld, caplog: pytest.LogCaptureFixture
) -> None:
    await copy_world.index("규정.docx")

    with caplog.at_level(logging.INFO, logger=LOGGER):
        async with _looping(copy_world):
            await _until(_settled(copy_world))

    version = str(copy_world.pipeline.version.id)
    (started, finished) = _lines(caplog)
    assert (started["event"], started["index_version_id"], started["documents"]) == (
        "copy_fill_started",
        version,
        1,
    )
    assert (finished["event"], finished["index_version_id"]) == ("copy_fill_finished", version)
    assert "duration_ms" in finished
    assert "연차휴가" not in caplog.text


async def test_반영하지_못한_까닭은_바뀔_때_한_번만_남긴다(
    copy_world: CopyWorld, caplog: pytest.LogCaptureFixture
) -> None:
    await copy_world.drain()
    await copy_world.index("규정.docx")
    copy_world.faulty.fail(CopyFailureReason.UNREACHABLE)

    with caplog.at_level(logging.INFO, logger=LOGGER):
        async with _looping(copy_world):
            await _until(_attempted(copy_world, Operation.UPSERT_CHUNKS, 3))
            copy_world.faulty.recover()
            await _until(_settled(copy_world))
            await copy_world.index("휴가.docx")
            await _until(_settled(copy_world))
            copy_world.faulty.fail(CopyFailureReason.UNREACHABLE)
            attempts = copy_world.faulty.attempts.count(Operation.UPSERT_CHUNKS)
            await copy_world.index("출장.docx")
            await _until(_attempted(copy_world, Operation.UPSERT_CHUNKS, attempts + 3))
            copy_world.faulty.recover()

    failed = [line["reason"] for line in _lines(caplog) if line["event"] == "copy_failed"]
    assert failed == ["unreachable", "unreachable"]


async def test_목록을_다시_읽은_뒤에_또_읽지_못하면_까닭을_다시_남긴다(
    copy_world: CopyWorld, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(copy_loop, "_COMPARE_EVERY_SECONDS", 0.0)
    await copy_world.drain()
    copy_world.faulty.fail(CopyFailureReason.REJECTED, Operation.LIST_COLLECTIONS)

    with caplog.at_level(logging.INFO, logger=LOGGER):
        async with _looping(copy_world):
            await _until(_listed_again(copy_world))
            copy_world.faulty.recover()
            await _until(_listed_again(copy_world))
            copy_world.faulty.fail(CopyFailureReason.REJECTED, Operation.LIST_COLLECTIONS)
            await _until(_listed_again(copy_world))

    failed = [line["reason"] for line in _lines(caplog) if line["event"] == "copy_failed"]
    assert failed == ["rejected", "rejected"]


async def test_목록을_읽어_돌아온_것을_안_뒤의_장애는_다시_남긴다(
    copy_world: CopyWorld, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(copy_loop, "_COMPARE_EVERY_SECONDS", 0.0)
    await copy_world.drain()
    copy_world.faulty.fail(CopyFailureReason.UNREACHABLE)

    with caplog.at_level(logging.INFO, logger=LOGGER):
        async with _looping(copy_world):
            await _until(_listed_again(copy_world))
            copy_world.faulty.recover()
            await _until(_listed_again(copy_world))
            copy_world.faulty.fail(CopyFailureReason.UNREACHABLE)
            await _until(_listed_again(copy_world))

    failed = [line["reason"] for line in _lines(caplog) if line["event"] == "copy_failed"]
    assert failed == ["unreachable", "unreachable"]


async def _damage(copy_world: CopyWorld) -> UUID:
    """다 채운 사본에서 문서 하나의 조각을 표시 없이 지운다."""
    await copy_world.drain()
    document = await copy_world.index("규정.docx")
    await copy_world.drain()
    state = await copy_world.state()
    assert state is not None
    await copy_world.qdrant.delete_other_chunks(state.copy_id, document, ())
    return document


def _repaired(copy_world: CopyWorld) -> Callable[[], Awaitable[bool]]:
    async def check() -> bool:
        return await copy_world.stored() == await copy_world.expected()

    return check


async def test_작업자는_뜰_때_표시_없이_어긋난_문서를_찾아_고치고_수를_남긴다(
    copy_world: CopyWorld, caplog: pytest.LogCaptureFixture
) -> None:
    await _damage(copy_world)
    await copy_world.qdrant.create_collection(uuid4(), 16)

    with caplog.at_level(logging.INFO, logger=LOGGER):
        async with _looping(copy_world):
            await _until(_repaired(copy_world))

    state = await copy_world.state()
    assert state is not None
    assert await copy_world.qdrant.list_collections() == {state.copy_id}
    (compared,) = [line for line in _lines(caplog) if line["event"] == "copy_compared"]
    assert (compared["index_version_id"], compared["chunks"], compared["documents"]) == (
        str(copy_world.pipeline.version.id),
        1,
        1,
    )
    assert "copy_orphans_removed" in _events(caplog)


async def test_뜰_때_닿지_못하면_처음_닿은_때에_한_번_견준다(
    copy_world: CopyWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(copy_loop, "_COMPARE_EVERY_SECONDS", 0.0)
    await _damage(copy_world)
    copy_world.faulty.fail(CopyFailureReason.UNREACHABLE)
    compared_before = copy_world.faulty.attempts.count(Operation.CHUNK_VALUES)

    async with _looping(copy_world):
        await _until(_listed_again(copy_world))
        copy_world.faulty.recover()
        await _until(_repaired(copy_world))
        await _until(_listed_again(copy_world))

    assert copy_world.faulty.attempts.count(Operation.CHUNK_VALUES) == compared_before + 1
