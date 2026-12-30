"""평가 세트와 지식베이스의 짝을 읽는 유스케이스(eval-screen 티켓 12, 명세 "관리 API").

짝은 따로 저장하지 않고 실행과 일정에서 찾는다. 실행이나 일정이 하나라도 있는 조합이 짝이다. 짝
하나의 읽기는 둘 다 없는 조합에도 답한다. 평가를 시작하는 창이 처음 고른 짝에도 묻기 때문이다.
"""

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from uuid import UUID

from rag_engine.app.evaluation_comparison import (
    BaselineComparison,
    baseline_comparisons,
    last_stage,
    measured_stages,
    pair_of,
)
from rag_engine.app.evaluation_runs import KNOWLEDGE_BASE_NOT_FOUND, SET_NOT_FOUND
from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.evaluation_runs import EvaluationRun, RerankScope, RunPair, RunStatus
from rag_engine.domain.evaluation_schedules import EvaluationSchedule
from rag_engine.domain.evaluation_scores import StageMetrics
from rag_engine.domain.ports import UnitOfWork


@dataclass(frozen=True, slots=True)
class LatestRun:
    """짝에서 가장 최근에 끝까지 돈 실행. `stage`는 목록에 지표를 내는 마지막 단계이고
    `metrics`는 그 단계의 것이다. 평가할 수 있는 질의가 없었으면 비어 있다."""

    run: EvaluationRun
    baseline_comparison: BaselineComparison | None
    stage: str
    metrics: StageMetrics | None


@dataclass(frozen=True, slots=True)
class PairSummary(RunPair):
    """짝 목록의 줄. `latest`는 가장 최근에 끝까지 돈 실행이고 `active`는 지금 도는 평가, 도는 것이
    없으면 가장 먼저 기다리는 평가다. `schedule`은 그 짝의 일정이다."""

    has_baseline: bool
    latest: LatestRun | None
    active: EvaluationRun | None
    schedule: EvaluationSchedule | None


@dataclass(frozen=True, slots=True)
class PairDetail:
    """짝 하나. `active`는 대기 중이거나 도는 평가이고 걸린 시간은 끝까지 돈 가장 최근 실행의
    것이다(초). 그런 실행이 없으면 비어 있다."""

    eval_set_id: UUID
    knowledge_base_id: UUID
    baseline: EvaluationRun | None
    active: tuple[EvaluationRun, ...]
    seconds_without_rerank: int | None
    seconds_with_rerank: int | None
    schedule: EvaluationSchedule | None


async def list_evaluation_pairs(unit_of_work: UnitOfWork) -> list[PairSummary]:
    """실행이나 일정이 하나라도 있는 짝을 모두 낸다. 가장 최근에 요청한 실행(실행이 없으면 일정을
    만든 때)이 있는 짝이 앞이다."""
    async with unit_of_work.begin() as transaction:
        runs = transaction.evaluation_runs
        pairs = await runs.list_pairs()
        keys = [(pair.eval_set_id, pair.knowledge_base_id) for pair in pairs]
        baselines = await runs.list_baselines(keys)
        with_baseline = {pair_of(run) for run in baselines}
        latest = {pair_of(run): run for run in await runs.list_latest_completed(keys)}
        active: dict[tuple[UUID, UUID], EvaluationRun] = {}
        # 도는 평가를 앞에, 그다음은 요청한 차례로 놓고 짝마다 첫 것을 고른다.
        for run in sorted(
            await runs.list_active(keys),
            key=lambda run: (run.status is not RunStatus.RUNNING, run.id),
        ):
            active.setdefault(pair_of(run), run)
        comparisons = await baseline_comparisons(
            transaction, list(latest.values()), baselines=baselines
        )
        schedules = {
            (found.eval_set_id, found.knowledge_base_id): found
            for found in await transaction.evaluation_schedules.list_for_pairs(keys)
        }
    summaries: list[PairSummary] = []
    for pair, key in zip(pairs, keys, strict=True):
        newest = latest.get(key)
        summaries.append(
            PairSummary(
                **asdict(pair),
                has_baseline=key in with_baseline,
                latest=None if newest is None else _latest(newest, comparisons.get(newest.id)),
                active=active.get(key),
                schedule=schedules.get(key),
            )
        )
    return summaries


def _latest(run: EvaluationRun, comparison: BaselineComparison | None) -> LatestRun:
    stage = last_stage(measured_stages(run))
    metrics = None if run.metrics is None else run.metrics.stages.get(stage)
    return LatestRun(run, comparison, stage, metrics)


async def get_evaluation_pair(
    unit_of_work: UnitOfWork, set_id: UUID, knowledge_base_id: UUID
) -> PairDetail:
    """짝 하나. 세트나 지식베이스가 없을 때만 찾을 수 없다고 답한다."""
    async with unit_of_work.begin() as transaction:
        if await transaction.evaluation_sets.get(set_id) is None:
            raise RequestError(ErrorCode.EVALUATION_SET_NOT_FOUND, SET_NOT_FOUND)
        if await transaction.catalog.get_knowledge_base_by_id(knowledge_base_id) is None:
            raise RequestError(ErrorCode.KNOWLEDGE_BASE_NOT_FOUND, KNOWLEDGE_BASE_NOT_FOUND)
        runs = transaction.evaluation_runs
        key = [(set_id, knowledge_base_id)]
        baselines = await runs.list_baselines(key)
        active = await runs.list_active(key)
        without = await runs.list_latest_completed(key, scope=RerankScope.WITHOUT_RERANK)
        reranked = await runs.list_latest_completed(key, scope=RerankScope.WITH_RERANK)
        schedules = await transaction.evaluation_schedules.list_for_pairs(key)
    return PairDetail(
        eval_set_id=set_id,
        knowledge_base_id=knowledge_base_id,
        baseline=baselines[0] if baselines else None,
        active=tuple(active),
        seconds_without_rerank=_seconds(without),
        seconds_with_rerank=_seconds(reranked),
        schedule=schedules[0] if schedules else None,
    )


def _seconds(found: Sequence[EvaluationRun]) -> int | None:
    """찾은 실행이 걸린 시간(초). 찾은 실행이 없으면 비운다."""
    run = found[0] if found else None
    if run is None or run.started_at is None or run.finished_at is None:
        return None
    return round((run.finished_at - run.started_at).total_seconds())
