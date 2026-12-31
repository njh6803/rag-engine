"""평가를 취소하고 삭제하는 유스케이스와, 그 일이 작업자와 겹칠 때(eval-screen 티켓 10, 명세
"취소", "일이 겹칠 때").

실제 테스트 PostgreSQL 위에서 `test_run_evaluation.py`와 같은 세계를 쓴다.
"""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import timedelta
from enum import Enum, auto
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.records import NOW
from tests.support.evaluation_run_world import (
    DEFAULT_QUERIES,
    FakeReranker,
    Rerank,
    Reranking,
    index_both,
    make_set,
    process,
    process_until_stopped,
    read_queries,
    read_run,
    run_queued,
    start,
    worker_deps,
)
from tests.support.gated_connectors import AfterCommitUnitOfWork
from tests.support.pipeline import Pipeline

from rag_engine.app.evaluation_runs import cancel_evaluation, delete_evaluation_run
from rag_engine.domain.errors import (
    ErrorCode,
    EvaluationInProgressError,
    PermanentFailure,
    RequestError,
    TransientFailure,
)
from rag_engine.domain.evaluation_runs import EvaluationRun, RunStatus, Starter, StarterKind
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.ports import Transaction, UnitOfWork

# 평가는 검색 사본(Qdrant)에서 후보를 받는다(qdrant-search 18).
pytestmark = pytest.mark.usefixtures("copy_world")

_CANCELLER = Starter(StarterKind.TOKEN, "배포 토큰")
_LATER = NOW + timedelta(minutes=5)


async def _job_rows(pipeline: Pipeline) -> list[tuple[str, str | None, int]]:
    async with pipeline.engine.connect() as connection:
        rows = await connection.execute(
            sa.text(
                "SELECT status, last_error_code, attempts FROM jobs"
                " WHERE kind = 'run_evaluation' ORDER BY id"
            )
        )
        return [(row[0], row[1], row[2]) for row in rows]


async def _queued_run(pipeline: Pipeline, *, rerank: Rerank = Rerank.OFF) -> UUID:
    await index_both(pipeline)
    set_id = await make_set(pipeline, *DEFAULT_QUERIES)
    return await start(pipeline, set_id, rerank=rerank)


async def _cancel(pipeline: Pipeline, run_id: UUID) -> None:
    await cancel_evaluation(pipeline.unit_of_work, run_id, cancelled_by=_CANCELLER, now=_LATER)


class _Stop(Enum):
    """평가를 그만두게 하는 두 길. 삭제는 취소한 뒤에만 된다."""

    CANCEL = auto()
    DELETE = auto()


async def _stop_run(pipeline: Pipeline, run_id: UUID, stop_by: _Stop) -> None:
    await _cancel(pipeline, run_id)
    if stop_by is _Stop.DELETE:
        await delete_evaluation_run(pipeline.unit_of_work, run_id)


async def _run_or_none(pipeline: Pipeline, run_id: UUID) -> EvaluationRun | None:
    async with pipeline.unit_of_work.begin() as transaction:
        return await transaction.evaluation_runs.get(run_id)


def _assert_nothing_written(run: EvaluationRun | None, stop_by: _Stop) -> None:
    """작업자가 취소된 실행에 아무것도 덧쓰지 않았다. 삭제한 실행은 없다."""
    if stop_by is _Stop.DELETE:
        assert run is None
        return
    assert run is not None
    assert (run.status, run.failure_code, run.finished_at) == (RunStatus.CANCELLED, None, _LATER)
    assert (run.measured_count, run.metrics) == (0, None)


_STOPS = pytest.mark.parametrize("stop_by", list(_Stop), ids=["취소", "삭제"])


async def _returned_after_one_result(pipeline: Pipeline) -> UUID:
    """질의 하나를 잰 뒤 리랭커의 일시 실패로 작업이 대기 중으로 되돌려진 실행."""
    run_id = await _queued_run(pipeline, rerank=Rerank.ON)
    reranker = FakeReranker()

    async def fail_second_call() -> None:
        if reranker.calls == 2:
            raise TransientFailure(ErrorCode.EMBEDDING_UNAVAILABLE, "답하지 않는다")

    reranker.act = fail_second_call
    await run_queued(pipeline, Reranking(reranker))
    return run_id


async def test_꺼내지_않은_평가를_취소하면_누가_언제를_적고_작업을_닫는다(
    pipeline: Pipeline,
) -> None:
    run_id = await _queued_run(pipeline)

    await _cancel(pipeline, run_id)

    run = await read_run(pipeline, run_id)
    assert run.status is RunStatus.CANCELLED
    assert (run.cancelled_by, run.cancelled_at, run.finished_at) == (_CANCELLER, _LATER, _LATER)
    assert (run.failure_code, run.measured_count) == (None, 0)
    assert await _job_rows(pipeline) == [("failed", "evaluation_cancelled", 0)]


async def test_일시_실패로_되돌려진_평가를_취소하면_잰_수를_적고_작업을_닫는다(
    pipeline: Pipeline,
) -> None:
    run_id = await _returned_after_one_result(pipeline)

    await _cancel(pipeline, run_id)

    run = await read_run(pipeline, run_id)
    assert (run.status, run.measured_count) == (RunStatus.CANCELLED, 1)
    [(status, code, _)] = await _job_rows(pipeline)
    assert (status, code) == ("failed", "evaluation_cancelled")


@pytest.mark.parametrize("ended", ["완료", "취소"])
async def test_끝났거나_이미_취소한_평가는_취소할_수_없다(pipeline: Pipeline, ended: str) -> None:
    run_id = await _queued_run(pipeline)
    if ended == "완료":
        await run_queued(pipeline)
    else:
        await _cancel(pipeline, run_id)

    with pytest.raises(RequestError) as refused:
        await _cancel(pipeline, run_id)

    assert refused.value.code is ErrorCode.EVALUATION_NOT_RUNNING


async def test_없는_평가의_취소와_삭제는_찾을_수_없음이다(pipeline: Pipeline) -> None:
    with pytest.raises(RequestError) as cancelling:
        await _cancel(pipeline, new_id())
    with pytest.raises(RequestError) as deleting:
        await delete_evaluation_run(pipeline.unit_of_work, new_id())

    assert cancelling.value.code is ErrorCode.EVALUATION_RUN_NOT_FOUND
    assert deleting.value.code is ErrorCode.EVALUATION_RUN_NOT_FOUND


@pytest.mark.parametrize("baseline", [False, True], ids=["보통_실행", "기준_실행"])
async def test_끝난_평가를_삭제하면_질의_사본까지_없어진다(
    pipeline: Pipeline, *, baseline: bool
) -> None:
    run_id = await _queued_run(pipeline)
    await run_queued(pipeline)
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE eval_runs SET is_baseline = :baseline"), {"baseline": baseline}
        )

    await delete_evaluation_run(pipeline.unit_of_work, run_id)

    assert await _run_or_none(pipeline, run_id) is None
    assert await read_queries(pipeline, run_id) == []


@pytest.mark.parametrize("status", [RunStatus.QUEUED, RunStatus.RUNNING])
async def test_대기_중이거나_도는_평가는_삭제할_수_없다(
    pipeline: Pipeline, status: RunStatus
) -> None:
    if status is RunStatus.RUNNING:
        run_id = await _returned_after_one_result(pipeline)
    else:
        run_id = await _queued_run(pipeline)

    with pytest.raises(EvaluationInProgressError) as refused:
        await delete_evaluation_run(pipeline.unit_of_work, run_id)

    assert refused.value.run_ids == (run_id,)
    assert (await read_run(pipeline, run_id)).status is status


@_STOPS
async def test_꺼낸_직후에_취소를_본_작업자는_아무것도_쓰지_않고_작업만_닫는다(
    pipeline: Pipeline, stop_by: _Stop
) -> None:
    run_id = await _queued_run(pipeline)
    job = await pipeline.claim()
    await _stop_run(pipeline, run_id, stop_by)

    await process(worker_deps(pipeline), job)

    run = await _run_or_none(pipeline, run_id)
    _assert_nothing_written(run, stop_by)
    assert run is None or run.started_at is None
    assert await _job_rows(pipeline) == [("failed", "evaluation_cancelled", 1)]


@_STOPS
async def test_재는_중에_취소하면_결과를_저장하지_않는다(
    pipeline: Pipeline, stop_by: _Stop
) -> None:
    run_id = await _queued_run(pipeline, rerank=Rerank.ON)
    reranker = FakeReranker(act=lambda: _stop_run(pipeline, run_id, stop_by))

    await run_queued(pipeline, Reranking(reranker))

    _assert_nothing_written(await _run_or_none(pipeline, run_id), stop_by)
    assert [query.result for query in await read_queries(pipeline, run_id)] == (
        [] if stop_by is _Stop.DELETE else [None, None]
    )
    assert reranker.calls == 1
    assert await _job_rows(pipeline) == [("failed", "evaluation_cancelled", 1)]


class _PauseOnFirstResult:
    """결과를 처음 저장한 작업 단위를 커밋하기 직전에 멈춘다. 그 작업 단위는 실행 행의 잠금을 쥐고
    있다."""

    def __init__(self, inner: UnitOfWork, run_id: UUID) -> None:
        self._inner = inner
        self._run_id = run_id
        self.paused = asyncio.Event()
        self.release = asyncio.Event()

    def begin(self) -> AbstractAsyncContextManager[Transaction]:
        return self._begin()

    @asynccontextmanager
    async def _begin(self) -> AsyncGenerator[Transaction]:
        async with self._inner.begin() as transaction:
            yield transaction
            if not self.paused.is_set():
                queries = await transaction.evaluation_runs.list_queries(self._run_id)
                if any(query.result is not None for query in queries):
                    self.paused.set()
                    await self.release.wait()


async def test_결과를_저장하는_중에_온_취소는_저장을_기다리고_그_뒤는_재지_않는다(
    pipeline: Pipeline,
) -> None:
    run_id = await _queued_run(pipeline, rerank=Rerank.ON)
    pausing = _PauseOnFirstResult(pipeline.unit_of_work, run_id)
    reranker = FakeReranker()
    deps = worker_deps(pipeline, Reranking(reranker), unit_of_work=pausing)
    worker = asyncio.create_task(process(deps, await pipeline.claim()))
    await pausing.paused.wait()
    cancelling = asyncio.create_task(_cancel(pipeline, run_id))

    async def let_cancel_finish() -> None:
        await cancelling

    reranker.act = let_cancel_finish
    finished, _ = await asyncio.wait({cancelling}, timeout=0.3)
    assert not finished, "취소가 결과를 저장하는 작업 단위를 기다리지 않았다"
    pausing.release.set()
    await worker

    run = await read_run(pipeline, run_id)
    assert (run.status, run.measured_count) == (RunStatus.CANCELLED, 1)
    saved = [query.result for query in await read_queries(pipeline, run_id) if query.result]
    assert len(saved) == 1
    assert await _job_rows(pipeline) == [("failed", "evaluation_cancelled", 1)]


async def test_마지막_결과를_저장한_뒤_취소하면_끝남으로_닫지_않는다(pipeline: Pipeline) -> None:
    run_id = await _queued_run(pipeline)
    committed = AfterCommitUnitOfWork(pipeline.unit_of_work)

    async def cancel_after_last_result() -> None:
        queries = await read_queries(pipeline, run_id)
        if all(query.result is not None for query in queries):
            committed.hook = None
            await _cancel(pipeline, run_id)

    committed.hook = cancel_after_last_result

    await process(worker_deps(pipeline, unit_of_work=committed), await pipeline.claim())

    assert committed.hook is None, "마지막 결과를 저장한 자리에 닿지 못했다"
    run = await read_run(pipeline, run_id)
    assert (run.status, run.measured_count, run.metrics) == (RunStatus.CANCELLED, 2, None)
    assert await _job_rows(pipeline) == [("failed", "evaluation_cancelled", 1)]


@_STOPS
@pytest.mark.parametrize(
    "failure",
    [
        PermanentFailure(ErrorCode.EMBEDDING_REJECTED, "거절"),
        TransientFailure(ErrorCode.EMBEDDING_UNAVAILABLE, "답하지 않는다"),
        ValueError("짐작하지 못한 오류"),
    ],
    ids=["영구_실패", "일시_실패", "예기치_않은_오류"],
)
async def test_취소와_실패가_겹치면_실패로_닫지도_다시_예약하지도_않는다(
    pipeline: Pipeline, failure: Exception, stop_by: _Stop
) -> None:
    run_id = await _queued_run(pipeline, rerank=Rerank.ON)
    reranker = FakeReranker(act=lambda: _stop_run(pipeline, run_id, stop_by), fail=failure)

    await run_queued(pipeline, Reranking(reranker))

    _assert_nothing_written(await _run_or_none(pipeline, run_id), stop_by)
    assert await _job_rows(pipeline) == [("failed", "evaluation_cancelled", 1)]


async def test_취소와_색인_버전의_바뀜이_겹치면_취소됨으로_남는다(pipeline: Pipeline) -> None:
    run_id = await _queued_run(pipeline, rerank=Rerank.ON)
    version = await pipeline.add_building_version()

    async def switch_version_and_cancel() -> None:
        async with pipeline.engine.begin() as connection:
            await connection.execute(
                sa.text("UPDATE knowledge_bases SET current_index_version_id = :version"),
                {"version": version.id},
            )
        await _cancel(pipeline, run_id)

    await run_queued(pipeline, Reranking(FakeReranker(act=switch_version_and_cancel)))

    run = await read_run(pipeline, run_id)
    _assert_nothing_written(run, _Stop.CANCEL)
    assert run.changed_index_version_number is None
    assert await _job_rows(pipeline) == [("failed", "evaluation_cancelled", 1)]


async def test_실패로_닫은_응답을_잃은_뒤_삭제해도_작업의_실패_코드는_남는다(
    pipeline: Pipeline,
) -> None:
    run_id = await _queued_run(pipeline, rerank=Rerank.ON)
    version = await pipeline.add_building_version()
    losing = AfterCommitUnitOfWork(pipeline.unit_of_work)

    async def switch_version() -> None:
        async with pipeline.engine.begin() as connection:
            await connection.execute(
                sa.text("UPDATE knowledge_bases SET current_index_version_id = :version"),
                {"version": version.id},
            )

    async def lose_failure_reply() -> None:
        run = await _run_or_none(pipeline, run_id)
        if run is not None and run.status is RunStatus.FAILED:
            losing.hook = None
            await delete_evaluation_run(pipeline.unit_of_work, run_id)
            raise ConnectionError("커밋 응답을 받지 못했다")

    losing.hook = lose_failure_reply
    reranking = Reranking(FakeReranker(act=switch_version))
    deps = worker_deps(pipeline, reranking, unit_of_work=losing)

    await process(deps, await pipeline.claim())

    assert losing.hook is None, "실패로 닫은 작업 단위의 응답을 잃는 자리에 닿지 못했다"
    assert await _run_or_none(pipeline, run_id) is None
    assert await _job_rows(pipeline) == [("failed", "index_version_changed", 1)]


async def test_종료_신호로_되돌려진_평가를_취소하면_작업을_닫는다(pipeline: Pipeline) -> None:
    run_id = await _queued_run(pipeline, rerank=Rerank.ON)
    await process_until_stopped(pipeline, await pipeline.claim())

    await _cancel(pipeline, run_id)

    assert (await read_run(pipeline, run_id)).status is RunStatus.CANCELLED
    assert await _job_rows(pipeline) == [("failed", "evaluation_cancelled", 0)]


@_STOPS
async def test_종료_신호와_취소가_겹치면_되돌리지_않고_작업을_닫는다(
    pipeline: Pipeline, stop_by: _Stop
) -> None:
    run_id = await _queued_run(pipeline, rerank=Rerank.ON)

    await process_until_stopped(
        pipeline,
        await pipeline.claim(),
        before_stop=lambda: _stop_run(pipeline, run_id, stop_by),
    )

    _assert_nothing_written(await _run_or_none(pipeline, run_id), stop_by)
    assert await _job_rows(pipeline) == [("failed", "evaluation_cancelled", 1)]
