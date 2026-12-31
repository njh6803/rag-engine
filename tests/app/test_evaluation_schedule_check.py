"""평가 일정의 회차 넣기(eval-screen 티켓 18, 명세 "일정과 알림", "일이 겹칠 때").

실제 테스트 PostgreSQL 위에서 돈다. 계산기는 서울 시각이고 "지금"은 시험이 넘긴다. 겹침은 한 작업
단위를 저장소의 잠금 직후에 멈춰 세우고 다른 작업 단위를 돌려 본다. 작업자의 반복에서 도는 것은
`test_worker_schedule_loop.py`가 본다.
"""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID

import pytest
import sqlalchemy as sa
from tests.records import NOW
from tests.support.copy_world import reflect
from tests.support.evaluation_run_world import (
    Query,
    index_both,
    make_set,
    passage,
    read_queries,
    read_run,
    run_queued,
    start,
)
from tests.support.evaluation_seed import Seeded, seed_run
from tests.support.pipeline import Pipeline
from tests.support.schedule_sources import SEOUL_CALCULATOR

from rag_engine.adapters.postgres.evaluation_schedule_store import PostgresEvaluationScheduleStore
from rag_engine.adapters.postgres.evaluation_set_store import PostgresEvaluationSetStore
from rag_engine.app.delete_knowledge_base import delete_knowledge_base
from rag_engine.app.evaluation_runs import Rerank, list_evaluation_runs
from rag_engine.app.evaluation_schedules import EvaluationSchedules, Switch
from rag_engine.app.evaluation_sets import delete_evaluation_set
from rag_engine.app.schedule_check import ScheduledEvaluation, check_evaluation_schedules
from rag_engine.domain.entities import KnowledgeBase
from rag_engine.domain.errors import ErrorCode, EvaluationInProgressError
from rag_engine.domain.evaluation_runs import (
    EvaluationRun,
    NotStartedReason,
    RunFilter,
    RunStatus,
    Starter,
    StarterKind,
)
from rag_engine.domain.evaluation_schedules import EvaluationSchedule
from rag_engine.domain.identifiers import new_id

# 평가는 검색 사본(Qdrant)에서 후보를 받는다(qdrant-search 18).
pytestmark = pytest.mark.usefixtures("copy_world")

MONDAY = "0 3 * * 1"
DAILY = "0 4 * * *"
# 매일 04:00(서울)의 첫 회차가 지난 직후. `NOW`에 만든 일정의 다음 때는 11-11 19:00 UTC다.
DUE = NOW + timedelta(days=1)
BY_SCHEDULE = Starter(StarterKind.SCHEDULE, DAILY)


@pytest.fixture(autouse=True)
async def _indexed(pipeline: Pipeline) -> None:
    await index_both(pipeline)


def _schedules(pipeline: Pipeline) -> EvaluationSchedules:
    return EvaluationSchedules(pipeline.unit_of_work, SEOUL_CALCULATOR)


async def _schedule(
    pipeline: Pipeline,
    *,
    set_id: UUID | None = None,
    knowledge_base: KnowledgeBase | None = None,
    rerank: bool = False,
    schedule: str = DAILY,
) -> EvaluationSchedule:
    if set_id is None:
        set_id = await make_set(pipeline, Query("출장 숙박비", (passage(),)))
    return await _schedules(pipeline).create(
        set_id,
        (knowledge_base or pipeline.knowledge_base).id,
        schedule=schedule,
        rerank=Rerank.ON if rerank else Rerank.OFF,
        drop_threshold=Decimal("0.02"),
        now=NOW,
    )


async def _check(
    pipeline: Pipeline, *, now: datetime = DUE, reranker_installed: bool = True
) -> list[ScheduledEvaluation]:
    rounds = check_evaluation_schedules(
        pipeline.unit_of_work, SEOUL_CALCULATOR, reranker_installed=reranker_installed, now=now
    )
    return [item async for item in rounds]


async def _runs(pipeline: Pipeline) -> list[EvaluationRun]:
    """최근 것부터의 실행."""
    listed = await list_evaluation_runs(pipeline.unit_of_work, RunFilter(), 50, None)
    return [item.run for item in listed]


async def _next_run_at(pipeline: Pipeline, schedule_id: UUID) -> datetime | None:
    async with pipeline.unit_of_work.begin() as transaction:
        found = await transaction.evaluation_schedules.lock(schedule_id)
    assert found is not None
    return found.next_run_at


async def _jobs(pipeline: Pipeline) -> int:
    async with pipeline.engine.connect() as connection:
        found = await connection.scalar(
            sa.text("SELECT count(*) FROM jobs WHERE kind = 'run_evaluation'")
        )
    return int(found or 0)


async def test_때가_된_일정은_일정이_시작한_대기_중인_평가를_하나_넣는다(
    pipeline: Pipeline,
) -> None:
    schedule = await _schedule(pipeline, rerank=True)

    handled = await _check(pipeline)

    [run] = await _runs(pipeline)
    assert [(item.run_id, item.status, item.reason) for item in handled] == [
        (run.id, RunStatus.QUEUED, None)
    ]
    assert (run.status, run.rerank, run.started_by) == (RunStatus.QUEUED, True, BY_SCHEDULE)
    assert (run.schedule_id, run.requested_at, run.finished_at) == (schedule.id, DUE, None)
    assert len(await read_queries(pipeline, run.id)) == 1
    assert await _jobs(pipeline) == 1
    following = await _next_run_at(pipeline, schedule.id)
    assert following is not None and following > DUE


async def test_회차로_넣은_평가는_작업자가_끝까지_돌고_일정을_고쳐도_이름이_그대로다(
    pipeline: Pipeline,
) -> None:
    schedule = await _schedule(pipeline)
    await _check(pipeline)
    # 작업을 꺼낼 때의 시각은 작업을 넣은 회차의 시각 뒤여야 한다.
    pipeline.clock[0] = DUE
    await reflect(pipeline)

    await run_queued(pipeline)
    await _schedules(pipeline).update(schedule.id, schedule=MONDAY, now=DUE)

    [run] = await _runs(pipeline)
    assert (run.status, run.started_by) == (RunStatus.COMPLETED, BY_SCHEDULE)


async def test_때가_아직이거나_꺼진_일정은_아무것도_넣지_않는다(pipeline: Pipeline) -> None:
    disabled = await _schedule(pipeline)
    await _schedules(pipeline).update(disabled.id, enabled=Switch.OFF, now=NOW)

    assert await _check(pipeline) == []
    await _schedules(pipeline).update(disabled.id, enabled=Switch.ON, now=NOW)
    assert await _check(pipeline, now=NOW) == []
    assert await _runs(pipeline) == []


async def test_때가_여러_번_지났어도_회차는_하나다(pipeline: Pipeline) -> None:
    schedule = await _schedule(pipeline)
    much_later = NOW + timedelta(days=30)

    await _check(pipeline, now=much_later)
    await _check(pipeline, now=much_later)

    assert len(await _runs(pipeline)) == 1
    following = await _next_run_at(pipeline, schedule.id)
    assert following is not None and following > much_later


async def test_연결_여덟이_동시에_확인해도_회차는_일정마다_하나다(pipeline: Pipeline) -> None:
    await _schedule(pipeline)
    await _schedule(pipeline, set_id=await make_set(pipeline, Query("연차", (passage(),))))

    results = await asyncio.gather(*(_check(pipeline) for _ in range(8)))

    recorded = sum(len(handled) for handled in results)
    assert recorded == 2, f"넣은 회차 수 {recorded}"
    assert [run.status for run in await _runs(pipeline)] == [RunStatus.QUEUED] * 2


@pytest.mark.parametrize(
    ("status", "reason"),
    [
        (RunStatus.QUEUED, NotStartedReason.QUEUED),
        (RunStatus.RUNNING, NotStartedReason.RUNNING),
    ],
)
async def test_앞_평가가_대기_중이거나_돌면_시작하지_않음을_남기고_까닭을_적는다(
    pipeline: Pipeline, status: RunStatus, reason: NotStartedReason
) -> None:
    set_id = await make_set(pipeline, Query("출장 숙박비", (passage(),)))
    schedule = await _schedule(pipeline, set_id=set_id)
    # 손으로 시작한 평가도 센다.
    earlier = await seed_run(pipeline, set_id, (Seeded("가", 1),), status=status)

    handled = await _check(pipeline)

    recorded = next(run for run in await _runs(pipeline) if run.id != earlier)
    assert [(item.status, item.reason) for item in handled] == [(RunStatus.NOT_STARTED, reason)]
    assert (recorded.status, recorded.not_started_reason) == (RunStatus.NOT_STARTED, reason)
    assert (recorded.requested_at, recorded.finished_at) == (DUE, DUE)
    assert (recorded.started_by, recorded.schedule_id) == (BY_SCHEDULE, schedule.id)
    assert recorded.failure_code is None
    assert await _jobs(pipeline) == 0


async def test_대기_중인_것과_도는_것이_함께_있으면_돌고_있었다고_적는다(
    pipeline: Pipeline,
) -> None:
    set_id = await make_set(pipeline, Query("출장 숙박비", (passage(),)))
    await _schedule(pipeline, set_id=set_id)
    await seed_run(pipeline, set_id, (Seeded("가", 1),), status=RunStatus.QUEUED)
    await seed_run(pipeline, set_id, (Seeded("가", 1),), status=RunStatus.RUNNING)

    [handled] = await _check(pipeline)

    assert handled.reason is NotStartedReason.RUNNING


async def test_다른_짝의_평가는_겹침으로_세지_않는다(pipeline: Pipeline) -> None:
    await _schedule(pipeline)
    other = await make_set(pipeline, Query("연차", (passage(),)))
    await start(pipeline, other)

    [handled] = await _check(pipeline)

    assert handled.status is RunStatus.QUEUED


async def _empty_set(pipeline: Pipeline) -> EvaluationSchedule:
    return await _schedule(pipeline, set_id=await make_set(pipeline))


async def _not_indexed(pipeline: Pipeline) -> EvaluationSchedule:
    schedule = await _schedule(pipeline)
    async with pipeline.engine.begin() as connection:
        await connection.execute(
            sa.text("UPDATE knowledge_bases SET current_index_version_id = NULL")
        )
    return schedule


async def _rerank_without_server(pipeline: Pipeline) -> EvaluationSchedule:
    return await _schedule(pipeline, rerank=True)


@pytest.mark.parametrize(
    ("arrange", "installed", "code"),
    [
        (_empty_set, True, ErrorCode.EVALUATION_SET_EMPTY),
        (_not_indexed, True, ErrorCode.KNOWLEDGE_BASE_NOT_INDEXED),
        (_rerank_without_server, False, ErrorCode.RERANKER_NOT_INSTALLED),
    ],
)
async def test_시작_확인에_걸린_회차는_그_코드로_실패한_실행을_남기고_끝난_때를_적는다(
    pipeline: Pipeline,
    arrange: Callable[[Pipeline], Awaitable[EvaluationSchedule]],
    *,
    installed: bool,
    code: ErrorCode,
) -> None:
    schedule = await arrange(pipeline)

    [handled] = await _check(pipeline, reranker_installed=installed)

    run = await read_run(pipeline, handled.run_id)
    assert (handled.status, handled.reason) == (RunStatus.FAILED, code)
    assert (run.status, run.failure_code, run.finished_at) == (RunStatus.FAILED, code, DUE)
    assert (run.started_at, run.started_by, run.schedule_id) == (None, BY_SCHEDULE, schedule.id)
    assert await _jobs(pipeline) == 0
    following = await _next_run_at(pipeline, schedule.id)
    assert following is not None and following > DUE


class _Gate:
    """저장소 메서드가 잠금을 잡은 직후에 멈춰, `release`가 설 때까지 그 작업 단위를 열어 둔다."""

    def __init__(self) -> None:
        self.paused = asyncio.Event()
        self.release = asyncio.Event()

    async def wait(self) -> None:
        if not self.paused.is_set():
            self.paused.set()
            await self.release.wait()


def _gate_set_lock(monkeypatch: pytest.MonkeyPatch) -> _Gate:
    gate = _Gate()
    original = PostgresEvaluationSetStore.lock

    async def lock(store: PostgresEvaluationSetStore, set_id: UUID) -> object:
        found = await original(store, set_id)
        await gate.wait()
        return found

    monkeypatch.setattr(PostgresEvaluationSetStore, "lock", lock)
    return gate


def _gate_schedule_lock(monkeypatch: pytest.MonkeyPatch) -> _Gate:
    gate = _Gate()
    original = PostgresEvaluationScheduleStore.lock

    async def lock(store: PostgresEvaluationScheduleStore, schedule_id: UUID) -> object:
        found = await original(store, schedule_id)
        await gate.wait()
        return found

    monkeypatch.setattr(PostgresEvaluationScheduleStore, "lock", lock)
    return gate


async def _overlap(
    gate: _Gate,
    first: Callable[[], Awaitable[object]],
    second: Callable[[], Awaitable[object]],
) -> tuple[object, object]:
    """`first`가 `gate`에서 멈춘 채로 `second`를 시작해, `second`가 기다리는지 본 뒤 둘을 끝낸다.
    둘의 결과나 예외를 낸다. 서로를 기다리면 PostgreSQL이 한쪽을 예외로 끝낸다."""
    async with asyncio.timeout(60):
        holding = asyncio.ensure_future(first())
        await gate.paused.wait()
        waiting = asyncio.ensure_future(second())
        done, _ = await asyncio.wait({waiting}, timeout=0.5)
        assert not done
        gate.release.set()
        return await asyncio.gather(holding, waiting, return_exceptions=True)


@pytest.mark.parametrize("first", ["세트_삭제", "회차"])
async def test_회차와_세트의_삭제가_겹쳐도_서로_기다리다_멈추지_않는다(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch, first: str
) -> None:
    schedule = await _schedule(pipeline)

    def check() -> Awaitable[object]:
        return _check(pipeline)

    def delete() -> Awaitable[object]:
        return delete_evaluation_set(pipeline.unit_of_work, schedule.eval_set_id)

    if first == "세트_삭제":
        deleted, handled = await _overlap(_gate_set_lock(monkeypatch), delete, check)
        assert (deleted, handled) == (None, [])
        assert await _runs(pipeline) == []
    else:
        handled, deleted = await _overlap(_gate_schedule_lock(monkeypatch), check, delete)
        assert isinstance(handled, list)
        assert isinstance(deleted, EvaluationInProgressError)
        assert len(await _runs(pipeline)) == 1


async def test_회차가_일정_행을_잡은_동안_지식베이스_삭제는_기다리고_서로_멈추지_않는다(
    pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch
) -> None:
    second, _ = await pipeline.add_knowledge_base("사내", pipeline.group)
    await _schedule(pipeline, knowledge_base=second)

    handled, deleted = await _overlap(
        _gate_schedule_lock(monkeypatch),
        lambda: _check(pipeline),
        lambda: delete_knowledge_base(
            pipeline.unit_of_work, second.id, request_id=new_id(), now=DUE
        ),
    )

    assert isinstance(handled, list)
    assert isinstance(deleted, EvaluationInProgressError)


async def test_세트나_지식베이스를_삭제하면_일정도_사라진다(pipeline: Pipeline) -> None:
    second, _ = await pipeline.add_knowledge_base("사내", pipeline.group)
    of_set = await _schedule(pipeline)
    of_base = await _schedule(pipeline, knowledge_base=second)

    await delete_evaluation_set(pipeline.unit_of_work, of_set.eval_set_id)
    await delete_knowledge_base(pipeline.unit_of_work, second.id, request_id=new_id(), now=NOW)

    async with pipeline.unit_of_work.begin() as transaction:
        assert await transaction.evaluation_schedules.lock(of_set.id) is None
        assert await transaction.evaluation_schedules.lock(of_base.id) is None


class _BrokenFor:
    """`expression`의 다음 때를 셈하다 예기치 않게 실패하는 계산기. 나머지는 서울 시각이다."""

    def __init__(self, expression: str) -> None:
        self._expression = expression

    def validate(self, expression: str) -> None:
        SEOUL_CALCULATOR.validate(expression)

    def next_run(self, expression: str, after: datetime) -> datetime:
        if expression == self._expression:
            raise RuntimeError("시험용 예기치 않은 예외")
        return SEOUL_CALCULATOR.next_run(expression, after)


async def test_뒤_일정의_회차가_실패해도_앞에서_넣은_회차는_받는다(pipeline: Pipeline) -> None:
    first = await _schedule(pipeline)
    later = await make_set(pipeline, Query("연차", (passage(),)))
    await _schedule(pipeline, set_id=later, schedule=MONDAY)
    seen: list[UUID] = []

    with pytest.raises(RuntimeError):
        async for item in check_evaluation_schedules(
            pipeline.unit_of_work,
            _BrokenFor(MONDAY),
            reranker_installed=True,
            now=NOW + timedelta(days=10),
        ):
            seen.append(item.schedule_id)

    assert seen == [first.id]
    assert len(await _runs(pipeline)) == 1
