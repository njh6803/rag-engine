"""작업자 하나는 평가와 판정의 작업을 합쳐 한 번에 하나만 돌린다(eval-screen 티켓 09, 명세 "평가
실행"). 상시로 도는 작업자(`serve`)를 실제 테스트 PostgreSQL 위에서 돌린다.
"""

import asyncio
from collections.abc import Awaitable, Callable

import pytest
import sqlalchemy as sa
from tests.records import NOW
from tests.support.docx_files import docx_bytes
from tests.support.evaluation_run_world import (
    DEFAULT_QUERIES,
    FakeReranker,
    Rerank,
    Reranking,
    index_both,
    make_set,
    start,
    worker_deps,
)
from tests.support.judgment_world import (
    ScriptedJudge,
    allow_export,
    completed_run,
    judging_deps,
    request_judgment,
)
from tests.support.pipeline import LEASE_SECONDS, Pipeline
from tests.support.schedule_sources import SEOUL_CALCULATOR

from rag_engine.app.index_document import IndexDocumentDeps
from rag_engine.worker.schedule_loop import ScheduleDeps
from rag_engine.worker.service import WorkerConfig, serve

# 평가는 검색 사본(Qdrant)에서 후보를 받는다(qdrant-search 18).
pytestmark = pytest.mark.usefixtures("copy_world")

WAIT_SECONDS = 60.0
POLL_SECONDS = 0.05


class _PollOnly:
    """알림 없이 폴링으로만 도는 작업자 반복의 듣기."""

    async def run(self, on_notify: Callable[[], None], ready: asyncio.Event) -> None:
        ready.set()
        await asyncio.Event().wait()


def _serve(
    pipeline: Pipeline, deps: IndexDocumentDeps, *, concurrency: int, stop: asyncio.Event
) -> asyncio.Task[None]:
    config = WorkerConfig(
        worker_id="worker-eval",
        lease_seconds=LEASE_SECONDS,
        concurrency=concurrency,
        poll_seconds=POLL_SECONDS,
    )
    schedules = ScheduleDeps(
        pipeline.unit_of_work, SEOUL_CALCULATOR, lambda: NOW, reranker_installed=False
    )
    return asyncio.create_task(
        serve(deps, config, stop=stop, listener=_PollOnly(), schedules=schedules)
    )


async def _jobs(pipeline: Pipeline, kind: str) -> list[str]:
    async with pipeline.engine.connect() as connection:
        rows = await connection.execute(
            sa.text("SELECT status FROM jobs WHERE kind = :kind ORDER BY id"), {"kind": kind}
        )
        return [row[0] for row in rows]


async def _until(condition: Callable[[], Awaitable[bool]]) -> None:
    try:
        async with asyncio.timeout(WAIT_SECONDS):
            while not await condition():
                await asyncio.sleep(0.02)
    except TimeoutError:
        raise AssertionError(
            f"{condition.__name__} 조건이 {WAIT_SECONDS}초 안에 되지 않았다"
        ) from None


async def test_자리가_둘이어도_평가는_하나만_돌고_색인_작업은_함께_돈다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    await start(pipeline, set_id, rerank=Rerank.ON)
    await start(pipeline, set_id, rerank=Rerank.ON)
    holding = asyncio.Event()
    release = asyncio.Event()

    async def hold() -> None:
        holding.set()
        async with asyncio.timeout(WAIT_SECONDS):
            await release.wait()

    deps = worker_deps(pipeline, Reranking(FakeReranker(act=hold)))
    stop = asyncio.Event()
    serving = _serve(pipeline, deps, concurrency=2, stop=stop)
    try:
        async with asyncio.timeout(WAIT_SECONDS):
            await holding.wait()
        await pipeline.ingest(docx_bytes("새 규정", "새 문서의 본문이다."), "새.docx")

        async def indexed() -> bool:
            return (await _jobs(pipeline, "index_document"))[-1] == "succeeded"

        await _until(indexed)

        assert await _jobs(pipeline, "run_evaluation") == ["running", "queued"]
        release.set()

        async def both_done() -> bool:
            return await _jobs(pipeline, "run_evaluation") == ["succeeded", "succeeded"]

        await _until(both_done)
    finally:
        release.set()
        stop.set()
        async with asyncio.timeout(WAIT_SECONDS):
            await serving


async def test_자리가_하나인_작업자도_평가를_꺼낸다(pipeline: Pipeline) -> None:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    await start(pipeline, set_id)
    stop = asyncio.Event()
    serving = _serve(pipeline, worker_deps(pipeline), concurrency=1, stop=stop)
    try:

        async def done() -> bool:
            return await _jobs(pipeline, "run_evaluation") == ["succeeded"]

        await _until(done)
    finally:
        stop.set()
        async with asyncio.timeout(WAIT_SECONDS):
            await serving


async def test_판정이_도는_동안_평가를_더_꺼내지_않고_같은_짝의_회차는_시작한다(
    pipeline: Pipeline,
) -> None:
    await index_both(pipeline)
    await allow_export(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    run_id = await completed_run(pipeline, set_id=set_id)
    await request_judgment(pipeline, run_id)
    holding = asyncio.Event()
    release = asyncio.Event()

    async def hold(number: int) -> None:
        holding.set()
        async with asyncio.timeout(WAIT_SECONDS):
            await release.wait()

    deps = judging_deps(pipeline, ScriptedJudge(act=hold))
    stop = asyncio.Event()
    serving = _serve(pipeline, deps, concurrency=2, stop=stop)
    try:
        async with asyncio.timeout(WAIT_SECONDS):
            await holding.wait()
        # 판정은 겹침으로 세지 않아 같은 짝의 다음 평가가 시작되고 줄을 선다.
        await start(pipeline, set_id)
        await pipeline.ingest(docx_bytes("새 규정", "새 문서의 본문이다."), "새.docx")

        async def indexed() -> bool:
            return (await _jobs(pipeline, "index_document"))[-1] == "succeeded"

        await _until(indexed)

        assert await _jobs(pipeline, "judge_evaluation") == ["running"]
        assert (await _jobs(pipeline, "run_evaluation"))[-1] == "queued"
        release.set()

        async def both_done() -> bool:
            judged = await _jobs(pipeline, "judge_evaluation") == ["succeeded"]
            return judged and (await _jobs(pipeline, "run_evaluation"))[-1] == "succeeded"

        await _until(both_done)
    finally:
        release.set()
        stop.set()
        async with asyncio.timeout(WAIT_SECONDS):
            await serving
