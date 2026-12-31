"""일정으로 돈 평가의 "확인 필요" 목록(eval-screen 티켓 19, 명세 "일정과 알림"의 "떨어짐과 실패의
표시").

실제 테스트 PostgreSQL 위에서 돈다. 작업자를 돌리지 않고 순위를 정한 실행을 저장소 포트로 넣는다.
날은 `NOW`(일정을 만든 때)에서 며칠 뒤인지로 적는다. 규칙은 `_CASES` 한 표에 모은다.
"""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID

import pytest
from tests.app.test_cleanup import run_cleanup_at
from tests.records import NOW
from tests.support.evaluation_run_world import (
    LEAVE_KEY,
    STARTER,
    Query,
    index_both,
    index_file,
    make_set,
    passage,
)
from tests.support.evaluation_seed import Seeded, seed_run
from tests.support.pipeline import Pipeline
from tests.support.schedule_sources import SEOUL_CALCULATOR

from rag_engine.app.evaluation_attention import (
    AttentionItem,
    Drop,
    MetricValues,
    list_evaluation_attention,
)
from rag_engine.app.evaluation_runs import Rerank, delete_evaluation_run, set_evaluation_baseline
from rag_engine.app.evaluation_schedules import EvaluationSchedules, Switch
from rag_engine.app.evaluation_sets import list_evaluation_sets
from rag_engine.app.schedule_check import check_evaluation_schedules
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.evaluation_runs import (
    EvaluationRun,
    NotStartedReason,
    RunStatus,
    Starter,
    StarterKind,
)
from rag_engine.domain.evaluation_schedules import EvaluationSchedule
from rag_engine.domain.identifiers import new_id

# 보관 날수(`cleanup_deps`의 값).
RETENTION = 90


def _at(day: float) -> datetime:
    return NOW + timedelta(days=day)


def _ranked(*ranks: int | None, prefix: str = "q") -> tuple[Seeded, ...]:
    """순위를 하나씩 정한 질의들. 같은 `prefix`의 같은 자리는 두 실행에서 같은 질의다."""
    return tuple(Seeded(f"{prefix}{index}", rank) for index, rank in enumerate(ranks))


def _hits(count: int, *, missed: int = 0, second: int = 0) -> tuple[Seeded, ...]:
    """`count`건 가운데 `missed`건은 못 찾고 `second`건은 둘째 순위, 나머지는 첫째 순위다."""
    first = count - missed - second
    return _ranked(*([1] * first), *([2] * second), *([None] * missed))


# 열 건을 모두 첫 순위로 찾은 것과 한 건을 놓친 것(적중률@5와 MRR이 0.1씩 내려간다).
GOOD = _hits(10)
LOW = _hits(10, missed=1)


@dataclass
class _World:
    pipeline: Pipeline
    set_id: UUID
    schedule: EvaluationSchedule

    def schedules(self) -> EvaluationSchedules:
        return EvaluationSchedules(self.pipeline.unit_of_work, SEOUL_CALCULATOR)

    async def manual(self, day: float, queries: Sequence[Seeded], *, rerank: bool = False) -> UUID:
        """손으로 시작해 끝까지 돈 실행."""
        return await seed_run(self.pipeline, self.set_id, queries, rerank=rerank, at=_at(day))

    async def baseline(
        self, day: float, queries: Sequence[Seeded], *, rerank: bool = False
    ) -> UUID:
        """손으로 돌린 실행을 끝난 5분 뒤에 기준으로 정한다."""
        run_id = await self.manual(day, queries, rerank=rerank)
        await self.make_baseline(run_id, day)
        return run_id

    async def make_baseline(self, run_id: UUID, day: float) -> None:
        await set_evaluation_baseline(
            self.pipeline.unit_of_work, run_id, now=_at(day) + timedelta(minutes=5)
        )

    async def round(self, day: float, queries: Sequence[Seeded], *, rerank: bool = False) -> UUID:
        """일정으로 돌아 끝까지 돈 회차."""
        return await seed_run(
            self.pipeline,
            self.set_id,
            queries,
            rerank=rerank,
            at=_at(day),
            schedule_id=self.schedule.id,
        )

    async def failed(self, day: float, code: ErrorCode = ErrorCode.EMBEDDING_UNAVAILABLE) -> UUID:
        """일정으로 돌다 `code`로 실패한 회차."""
        run_id = await self._running(day)
        async with self.pipeline.unit_of_work.begin() as transaction:
            await transaction.evaluation_runs.fail(run_id, code, _at(day) + timedelta(seconds=60))
        return run_id

    async def cancelled(self, day: float) -> UUID:
        run_id = await self._running(day)
        async with self.pipeline.unit_of_work.begin() as transaction:
            await transaction.evaluation_runs.cancel(run_id, STARTER, _at(day))
        return run_id

    async def _running(self, day: float) -> UUID:
        return await seed_run(
            self.pipeline,
            self.set_id,
            GOOD,
            status=RunStatus.RUNNING,
            at=_at(day),
            schedule_id=self.schedule.id,
        )

    async def skipped(self, day: float) -> None:
        """앞 평가 때문에 시작하지 않은 회차."""
        async with self.pipeline.unit_of_work.begin() as transaction:
            await transaction.evaluation_runs.add(
                EvaluationRun(
                    id=new_id(),
                    eval_set_id=self.set_id,
                    knowledge_base_id=self.pipeline.knowledge_base.id,
                    status=RunStatus.NOT_STARTED,
                    rerank=False,
                    started_by=Starter(StarterKind.SCHEDULE, self.schedule.schedule),
                    requested_at=_at(day),
                    finished_at=_at(day),
                    schedule_id=self.schedule.id,
                    not_started_reason=NotStartedReason.RUNNING,
                    eval_set_name=None,
                    knowledge_base_name=None,
                    eval_set_modified_at=None,
                    eval_set_fingerprint=None,
                ),
                [],
            )

    async def change(
        self, day: float, *, threshold: str | None = None, enabled: Switch | None = None
    ) -> None:
        await self.schedules().update(
            self.schedule.id,
            drop_threshold=None if threshold is None else Decimal(threshold),
            enabled=enabled,
            now=_at(day),
        )

    async def items(self) -> list[AttentionItem]:
        return await list_evaluation_attention(self.pipeline.unit_of_work)


async def _world(pipeline: Pipeline, *, name: str | None = None) -> _World:
    """질의가 없는 세트와 그 세트의 매일 일정(폭 0.02). 일정의 때는 시험이 정하는 날과 상관없다."""
    return await _scheduled(pipeline, await make_set(pipeline, name=name))


async def _scheduled(pipeline: Pipeline, set_id: UUID) -> _World:
    schedule = await EvaluationSchedules(pipeline.unit_of_work, SEOUL_CALCULATOR).create(
        set_id,
        pipeline.knowledge_base.id,
        schedule="0 4 * * *",
        rerank=Rerank.OFF,
        drop_threshold=Decimal("0.02"),
        now=NOW,
    )
    return _World(pipeline, set_id, schedule)


type _Seen = tuple[str, int, str]


def _seen(item: AttentionItem) -> _Seen:
    """(갈래, 실행이 끝난 날, 견준 단계 또는 실패 코드)."""
    assert item.run.finished_at is not None
    day = (item.run.finished_at - NOW).days
    if isinstance(item.finding, Drop):
        return ("drop", day, item.finding.stage)
    return ("failure", day, item.finding.code.value)


def _drop(day: int, stage: str = "fused") -> _Seen:
    return ("drop", day, stage)


def _failure(day: int, code: ErrorCode = ErrorCode.EMBEDDING_UNAVAILABLE) -> _Seen:
    return ("failure", day, code.value)


# 폭의 경계.


async def _just_inside(world: _World) -> None:
    # 51건 가운데 한 건을 놓치면 두 지표가 0.0196 내려간다.
    await world.baseline(1, _hits(51))
    await world.round(2, _hits(51, missed=1))


async def _hit_rate_exactly(world: _World) -> None:
    # 다섯째 순위 한 건을 놓치면 적중률@5는 꼭 0.02(부동소수로는 0.020000000000000018),
    # MRR은 0.004 내려간다.
    await world.baseline(1, _ranked(*([1] * 49), 5))
    await world.round(2, _ranked(*([1] * 49), None))


async def _mrr_exactly(world: _World) -> None:
    # 25건 가운데 한 건이 둘째 순위가 되면 MRR만 꼭 0.02 내려간다.
    await world.baseline(1, _hits(25))
    await world.round(2, _hits(25, second=1))


async def _hit_rate_over(world: _World) -> None:
    # 적중률@5는 0.04, MRR은 0.008 내려간다.
    await world.baseline(1, _ranked(*([1] * 23), 5, 5))
    await world.round(2, _ranked(*([1] * 23), 5, None))


async def _mrr_over(world: _World) -> None:
    # 적중률@5는 그대로이고 MRR만 0.04 내려간다.
    await world.baseline(1, _hits(25))
    await world.round(2, _hits(25, second=2))


# 견줄 것.


async def _no_baseline(world: _World) -> None:
    await world.manual(1, GOOD)
    await world.round(2, LOW)


async def _no_common_query(world: _World) -> None:
    await world.baseline(1, _ranked(1, 1, prefix="앞"))
    await world.round(2, _ranked(None, None, prefix="뒤"))


def _reranked(*, fused_missed: bool, rerank_missed: bool) -> tuple[Seeded, ...]:
    """열 건을 모두 찾되, 첫 건만 합친 뒤나 리랭크 뒤에서 놓친다."""
    first: dict[str, int | None] = {}
    if fused_missed:
        first["fused"] = None
    if rerank_missed:
        first["rerank"] = None
    return (Seeded("q0", 1, ranks=first), *_hits(10)[1:])


async def _both_reranked(world: _World) -> None:
    # 둘 다 리랭크를 쟀으면 리랭크 뒤를 견준다. 합친 뒤는 같다.
    await world.baseline(1, _reranked(fused_missed=False, rerank_missed=False), rerank=True)
    await world.round(2, _reranked(fused_missed=False, rerank_missed=True), rerank=True)


async def _one_reranked_and_fused_same(world: _World) -> None:
    # 회차가 리랭크를 재지 않으면 합친 뒤를 견준다. 기준의 리랭크 뒤(모두 찾음)와 견주지 않는다.
    await world.baseline(1, _reranked(fused_missed=True, rerank_missed=False), rerank=True)
    await world.round(2, _reranked(fused_missed=True, rerank_missed=False))


async def _one_reranked_and_fused_down(world: _World) -> None:
    await world.baseline(1, _reranked(fused_missed=False, rerank_missed=True), rerank=True)
    await world.round(2, _reranked(fused_missed=True, rerank_missed=False))


# 떨어진 뒤의 회차.


async def _dropped(world: _World) -> None:
    await world.baseline(1, GOOD)
    await world.round(2, LOW)


async def _recovered(world: _World) -> None:
    await _dropped(world)
    await world.round(3, GOOD)


async def _next_skipped(world: _World) -> None:
    await _dropped(world)
    await world.skipped(3)


async def _next_cancelled(world: _World) -> None:
    await _dropped(world)
    await world.cancelled(3)


async def _next_failed(world: _World) -> None:
    await _dropped(world)
    await world.failed(3)


async def _widened(world: _World) -> None:
    await _dropped(world)
    await world.change(3, threshold="0.2")


async def _narrowed(world: _World) -> None:
    await _just_inside(world)
    await world.change(3, threshold="0.01")


async def _new_baseline(world: _World) -> None:
    # 새 기준보다 낮은 회차라도 기준을 정하기 전에 끝났으면 판정하지 않는다.
    await _dropped(world)
    await world.baseline(3, GOOD)


async def _round_after_new_baseline(world: _World) -> None:
    await _new_baseline(world)
    await world.round(4, LOW)


async def _round_made_baseline(world: _World) -> None:
    await world.baseline(1, GOOD)
    dropped = await world.round(2, LOW)
    await world.make_baseline(dropped, 3)


async def _baseline_deleted(world: _World) -> None:
    baseline = await world.baseline(1, GOOD)
    await world.round(2, LOW)
    await delete_evaluation_run(world.pipeline.unit_of_work, baseline)


async def _recovery_deleted(world: _World) -> None:
    # 떨어짐과 실패를 지운 마지막 회차를 삭제하면 남은 회차로 다시 판정한다.
    await _next_failed(world)
    recovered = await world.round(4, GOOD)
    assert await world.items() == []
    await delete_evaluation_run(world.pipeline.unit_of_work, recovered)


# 일정을 끄고 지우는 것.


async def _turned_off(world: _World) -> None:
    await _next_failed(world)
    await world.change(4, enabled=Switch.OFF)


async def _turned_on_again(world: _World) -> None:
    await _turned_off(world)
    await world.change(5, enabled=Switch.ON)


async def _round_after_turned_on(world: _World) -> None:
    await _turned_on_again(world)
    await world.round(6, LOW)


async def _schedule_deleted(world: _World) -> None:
    await _next_failed(world)
    await world.schedules().delete(world.schedule.id)


# 손으로 시작한 실행.


async def _manual_low(world: _World) -> None:
    await world.baseline(1, GOOD)
    await world.manual(2, LOW)


async def _manual_recovered(world: _World) -> None:
    await _next_failed(world)
    await world.manual(4, GOOD)


# 실패.


async def _failed_then_completed(world: _World) -> None:
    await world.failed(2)
    await world.round(3, GOOD)


async def _failed_then_no_values(world: _World) -> None:
    await world.failed(2)
    await world.skipped(3)
    await world.cancelled(4)


async def _failed_without_baseline(world: _World) -> None:
    await world.failed(2, ErrorCode.INDEX_VERSION_CHANGED)


async def _failed_then_new_baseline(world: _World) -> None:
    await world.failed(2)
    await world.baseline(3, GOOD)


async def _failed_at_start_check(world: _World) -> None:
    # 세트에 질의가 없어 일정의 확인이 실패한 실행을 남긴다.
    rounds = check_evaluation_schedules(
        world.pipeline.unit_of_work, SEOUL_CALCULATOR, reranker_installed=False, now=_at(1)
    )
    assert [item.status async for item in rounds] == [RunStatus.FAILED]


@dataclass(frozen=True)
class _Case:
    arrange: Callable[[_World], Awaitable[None]]
    expected: tuple[_Seen, ...]


_CASES = {
    "폭_바로_안": _Case(_just_inside, ()),
    "적중률이_꼭_폭만큼": _Case(_hit_rate_exactly, ()),
    "MRR이_꼭_폭만큼": _Case(_mrr_exactly, ()),
    "적중률이_폭을_넘음": _Case(_hit_rate_over, (_drop(2),)),
    "MRR이_폭을_넘음": _Case(_mrr_over, (_drop(2),)),
    "기준이_없음": _Case(_no_baseline, ()),
    "함께_든_질의가_0건": _Case(_no_common_query, ()),
    "둘_다_리랭크를_재면_리랭크_뒤": _Case(_both_reranked, (_drop(2, "rerank"),)),
    "한쪽만_리랭크면_합친_뒤가_같음": _Case(_one_reranked_and_fused_same, ()),
    "한쪽만_리랭크면_합친_뒤가_내려감": _Case(_one_reranked_and_fused_down, (_drop(2),)),
    "다음_회차가_회복": _Case(_recovered, ()),
    "다음_회차가_시작하지_않음": _Case(_next_skipped, (_drop(2),)),
    "다음_회차가_취소": _Case(_next_cancelled, (_drop(2),)),
    "떨어짐과_실패가_함께": _Case(_next_failed, (_failure(3), _drop(2))),
    "폭을_넓힘": _Case(_widened, ()),
    "폭을_좁힘": _Case(_narrowed, (_drop(2),)),
    "기준을_새로_정함": _Case(_new_baseline, ()),
    "새_기준_뒤의_회차": _Case(_round_after_new_baseline, (_drop(4),)),
    "그_회차를_기준으로": _Case(_round_made_baseline, ()),
    "기준_실행을_삭제": _Case(_baseline_deleted, ()),
    "회복한_회차를_삭제": _Case(_recovery_deleted, (_failure(3), _drop(2))),
    "일정을_끔": _Case(_turned_off, ()),
    "끄고_다시_켬": _Case(_turned_on_again, ()),
    "다시_켠_뒤의_회차": _Case(_round_after_turned_on, (_drop(6),)),
    "일정을_삭제": _Case(_schedule_deleted, ()),
    "손으로_시작한_실행은_세우지_않음": _Case(_manual_low, ()),
    "손으로_시작한_실행은_지우지_않음": _Case(_manual_recovered, (_failure(3), _drop(2))),
    "실패_뒤_회차가_끝까지_돎": _Case(_failed_then_completed, ()),
    "실패_뒤_시작하지_않음과_취소": _Case(_failed_then_no_values, (_failure(2),)),
    "기준이_없어도_실패": _Case(
        _failed_without_baseline, (_failure(2, ErrorCode.INDEX_VERSION_CHANGED),)
    ),
    "기준을_새로_정해도_실패": _Case(_failed_then_new_baseline, (_failure(2),)),
    "시작_확인에_걸려_실패": _Case(
        _failed_at_start_check, (_failure(1, ErrorCode.EVALUATION_SET_EMPTY),)
    ),
}


@pytest.mark.parametrize("case", _CASES.values(), ids=_CASES.keys())
async def test_떨어짐과_실패의_규칙(pipeline: Pipeline, case: _Case) -> None:
    world = await _world(pipeline)

    await case.arrange(world)

    assert [_seen(item) for item in await world.items()] == list(case.expected)


async def test_떨어짐의_항목은_짝과_실행과_두_지표의_두_값과_폭을_담는다(
    pipeline: Pipeline,
) -> None:
    world = await _world(pipeline, name="사내 규정 질의")
    baseline = await world.baseline(1, GOOD)
    # 기준에 없던 질의를 놓친 것은 함께 든 질의가 아니라 값에 들지 않는다.
    dropped = await world.round(2, (*LOW, Seeded("새 질의", None)))

    [item] = await world.items()

    assert (item.pair.eval_set_id, item.pair.knowledge_base_id) == (
        world.set_id,
        pipeline.knowledge_base.id,
    )
    assert (item.pair.eval_set_name, item.pair.knowledge_base_name) == (
        "사내 규정 질의",
        pipeline.knowledge_base.name,
    )
    assert item.run.id == dropped
    assert item.finding == Drop(
        baseline_run_id=baseline,
        stage="fused",
        hit_at_5=MetricValues(1.0, 0.9),
        mrr=MetricValues(1.0, 0.9),
        threshold=Decimal("0.020"),
    )


async def test_여러_짝의_항목은_최근에_끝난_실행의_것부터다(pipeline: Pipeline) -> None:
    first = await _world(pipeline, name="가")
    second = await _world(pipeline, name="나")
    await first.failed(3)
    await second.failed(4)
    await first.baseline(1, GOOD)
    await first.round(2, LOW)

    listed = [(item.pair.eval_set_name, _seen(item)) for item in await first.items()]

    assert listed == [("나", _failure(4)), ("가", _failure(3)), ("가", _drop(2))]


async def test_날수_정리가_돌아도_표시가_그대로다(pipeline: Pipeline) -> None:
    # 일정의 간격이 보관 날수보다 길고, 표시의 근거인 회차보다 손으로 돌린 실행이 더 최근이다.
    world = await _world(pipeline)
    await world.schedules().update(world.schedule.id, schedule="0 4 1 1 *", now=NOW)
    await world.baseline(1, GOOD)
    old = await world.round(2, LOW)
    await world.round(3, LOW)
    await world.failed(4)
    manual = await world.manual(5, GOOD)
    before = await world.items()

    await run_cleanup_at(pipeline, days_later=RETENTION + 10)

    async with pipeline.unit_of_work.begin() as transaction:
        # 근거가 아닌 옛 회차는 지워졌고 손으로 돌린 실행은 남았다.
        assert await transaction.evaluation_runs.get(old) is None
        assert await transaction.evaluation_runs.get(manual) is not None
    assert [_seen(item) for item in before] == [_failure(4), _drop(3)]
    assert await world.items() == before


async def test_평가_세트의_맞지_않는_기대_근거는_목록에_들지_않는다(pipeline: Pipeline) -> None:
    # 세트를 만든 뒤 문서를 고쳐 세트 화면의 "확인 필요"가 선 세트다. 회차는 떨어지지 않았다.
    await index_both(pipeline)
    set_id = await make_set(pipeline, Query("연차는 며칠", (passage(),)), name="낡은 세트")
    await index_file(pipeline, LEAVE_KEY, "글귀가 사라진 새 본문이다.")
    [summary] = (await list_evaluation_sets(pipeline.unit_of_work, 10, None)).summaries
    assert summary.needs_check_count == 1
    world = await _scheduled(pipeline, set_id)
    await world.baseline(1, GOOD)
    await world.round(2, GOOD)

    assert await world.items() == []
