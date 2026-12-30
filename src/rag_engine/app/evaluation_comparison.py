"""두 평가 실행을 견주는 유스케이스(eval-screen 티켓 12, 명세 "비교").

견주는 것은 두 실행에 함께 든 질의뿐이다. "함께 든 질의"는 지문(글과 기대 근거)이 같고 두 실행
모두에서 "평가할 수 없음"이 아닌 질의이고, 지문이 같은 질의가 여럿이면 세트에 놓인 차례대로
하나씩 맞댄다. 지표의 차이는 그 질의들만으로 다시 계산한 값의 차이라, 실행에 적힌 요약의 차이와
조금 다를 수 있다.

기준 실행과 견준 오르내림(`baseline_comparisons`, `baseline_comparison`)과 아무 두 실행의
비교(`compare_evaluations`)가 같은 규칙을 쓴다. 명령줄 도구의 보고서 비교(`eval_compare`)와는
따로다.
"""

import asyncio
import json
from collections import defaultdict, deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from typing import Final, Protocol
from uuid import UUID

from rag_engine.app.eval_stages import Stage
from rag_engine.app.evaluation_scoring import min_score_scores, stage_metrics, with_filtered
from rag_engine.domain.entities import JsonValue
from rag_engine.domain.errors import ErrorCode, InvalidInput, RequestError
from rag_engine.domain.evaluation_queries import QueryStyle
from rag_engine.domain.evaluation_runs import (
    MIN_SCORE_STAGE,
    EvaluationRun,
    QueryResult,
    RunOutcome,
    RunQuery,
    RunSettings,
    RunStatus,
    ScoredQuery,
)
from rag_engine.domain.evaluation_scores import StageMetrics
from rag_engine.domain.ports import Transaction, UnitOfWork

RUN_NOT_FOUND: Final = "평가 실행을 찾을 수 없다"
# 순위가 바뀐 질의를 갈래마다 몇 건까지 싣는지.
RANK_CHANGE_LIMIT: Final = 50
# 차이를 낼 때 부동소수의 오차를 지우는 자릿수.
_DIGITS: Final = 9

type ConditionValue = str | int | float | bool | None


class Scored(Protocol):
    """맞대는 데 쓰는 질의 사본의 모양. `RunQuery`와 `ScoredQuery`가 이 모양이다."""

    @property
    def id(self) -> UUID: ...

    @property
    def fingerprint(self) -> str: ...

    @property
    def result(self) -> QueryResult | None: ...


@dataclass(frozen=True, slots=True)
class Matching[Q: Scored]:
    """두 실행의 질의를 맞댄 결과. `pairs`는 (왼쪽, 오른쪽)이고 오른쪽 세트의 차례다."""

    pairs: tuple[tuple[Q, Q], ...]
    left_only: int
    right_only: int
    unevaluable: int


@dataclass(frozen=True, slots=True)
class StageDelta:
    """한 단계의 지표의 차이(새 값에서 앞의 값을 뺀 것)."""

    hit_at_1: float
    hit_at_3: float
    hit_at_5: float
    hit_at_10: float
    mrr: float
    recall: float
    ndcg_at_10: float
    expected_document_ratio_at_10: float


class ChangeSince(StrEnum):
    """평가 세트가 언제 뒤에 수정됐는지: 기준 실행 뒤인지, 보고 있는 실행 뒤인지."""

    BASELINE = "baseline"
    RUN = "run"


@dataclass(frozen=True, slots=True)
class SetChange:
    """두 실행의 세트 지문이 다르다. `modified_at`은 뒤에 뜬 사본의 세트를 수정한 때다."""

    since: ChangeSince
    modified_at: datetime | None


@dataclass(frozen=True, slots=True)
class BaselineComparison:
    """실행 하나를 기준 실행과 견준 것. `stages`에는 두 실행이 모두 잰 단계만 들고, 함께 든 질의가
    없으면 비어 있다. `baseline_stages`는 기준 실행이 잰 단계다."""

    baseline_run_id: UUID
    baseline_started_at: datetime | None
    common_queries: int
    baseline_stages: tuple[str, ...]
    stages: Mapping[str, StageDelta]
    set_change: SetChange | None


class Condition(StrEnum):
    """두 실행에서 다를 수 있는 조건."""

    KNOWLEDGE_BASE = "knowledge_base"
    INDEX_VERSION = "index_version"
    CHUNKING = "chunking"
    EMBEDDING_MODEL = "embedding_model"
    RERANKER = "reranker"
    MIN_SCORE = "min_score"
    CANDIDATES = "candidates"
    RERANK_MEASURED = "rerank_measured"
    EVALUATION_SET = "evaluation_set"


@dataclass(frozen=True, slots=True)
class Difference:
    """다른 조건 한 줄. `field`는 청킹의 칸 이름이나 리랭커의 `enabled`, `model`이다. 평가 세트는
    지문으로만 가려 값이 없다."""

    condition: Condition
    field: str | None
    left: ConditionValue
    right: ConditionValue


@dataclass(frozen=True, slots=True)
class QueryCounts:
    common: int
    left_only: int
    right_only: int
    unevaluable: int


@dataclass(frozen=True, slots=True)
class MetricsComparison:
    """함께 든 질의로 다시 낸 왼쪽과 오른쪽의 지표와 그 차이(오른쪽에서 왼쪽을 뺀 것)."""

    left: StageMetrics
    right: StageMetrics
    difference: StageDelta


class RankChange(StrEnum):
    """고른 단계에서 기대 근거에 처음 닿은 순위가 어떻게 바뀌었는지."""

    NEWLY_MISSED = "newly_missed"
    NEWLY_FOUND = "newly_found"
    MOVED_DOWN = "moved_down"
    MOVED_UP = "moved_up"
    UNCHANGED = "unchanged"


@dataclass(frozen=True, slots=True)
class RankedQuery:
    """함께 든 질의 하나의 두 순위. 글, 문체, 꼬리표는 오른쪽 실행의 것이다. 순위가 `None`이면 위쪽
    10개 안에 없다."""

    query: str
    style: QueryStyle
    tags: tuple[str, ...]
    left_run_query_id: UUID
    right_run_query_id: UUID
    left_rank: int | None
    right_rank: int | None


@dataclass(frozen=True, slots=True)
class RankChangeGroup:
    """갈래 하나의 전체 수와 처음 몇 건."""

    total: int
    queries: tuple[RankedQuery, ...]


@dataclass(frozen=True, slots=True)
class Comparison:
    """두 실행의 비교. `metrics`는 함께 든 질의가 없으면 `None`이고 그때 `styles`와 `tags`는 비어
    있다."""

    left: EvaluationRun
    right: EvaluationRun
    stage: str
    comparable_stages: tuple[str, ...]
    differences: tuple[Difference, ...]
    same_conditions: tuple[Condition, ...]
    counts: QueryCounts
    metrics: MetricsComparison | None
    styles: Mapping[str, MetricsComparison]
    tags: Mapping[str, MetricsComparison]
    rank_changes: Mapping[RankChange, RankChangeGroup]


def match_queries[Q: Scored](left: Sequence[Q], right: Sequence[Q]) -> Matching[Q]:
    """세트의 차례로 놓인 두 실행의 질의를 지문으로 맞댄다."""
    waiting: defaultdict[str, deque[Q]] = defaultdict(deque)
    for query in left:
        waiting[query.fingerprint].append(query)
    pairs: list[tuple[Q, Q]] = []
    right_only = unevaluable = 0
    for query in right:
        same = waiting.get(query.fingerprint)
        if not same:
            right_only += 1
            continue
        other = same.popleft()
        if _evaluable(other) and _evaluable(query):
            pairs.append((other, query))
        else:
            unevaluable += 1
    left_only = sum(len(queries) for queries in waiting.values())
    return Matching(tuple(pairs), left_only, right_only, unevaluable)


def measured_stages(run: EvaluationRun) -> tuple[str, ...]:
    """끝까지 돈 실행이 잰 단계를 차례대로 낸다. 참고 단계는 지표에 든 실행에만 있다."""
    stages = [stage.value for stage in Stage if stage is not Stage.RERANK or run.rerank]
    if run.metrics is not None and MIN_SCORE_STAGE in run.metrics.stages:
        stages.append(MIN_SCORE_STAGE)
    return tuple(stages)


def pair_of(run: EvaluationRun) -> tuple[UUID, UUID]:
    """실행이 든 짝(평가 세트, 지식베이스)."""
    return run.eval_set_id, run.knowledge_base_id


def last_stage(stages: Sequence[str]) -> str:
    """잰 단계 가운데 가장 뒤의 것. 참고 단계는 빼고 고른다."""
    return [stage for stage in stages if stage != MIN_SCORE_STAGE][-1]


async def completed_run(transaction: Transaction, run_id: UUID) -> EvaluationRun:
    """끝까지 돈 실행을 낸다. 없으면 `evaluation_run_not_found`, 끝나지 않았으면
    `evaluation_not_completed`다."""
    run = await transaction.evaluation_runs.get(run_id)
    if run is None:
        raise RequestError(ErrorCode.EVALUATION_RUN_NOT_FOUND, RUN_NOT_FOUND)
    if run.status is not RunStatus.COMPLETED:
        raise RequestError(ErrorCode.EVALUATION_NOT_COMPLETED, "끝까지 돌지 않은 평가다")
    return run


async def baseline_comparisons(
    transaction: Transaction,
    runs: Sequence[EvaluationRun],
    *,
    baselines: Sequence[EvaluationRun] | None = None,
) -> dict[UUID, BaselineComparison]:
    """목록용. 실행의 UUID마다 그 짝의 기준 실행과 견준 것을 낸다. 끝까지 돌지 않은 실행, 기준
    실행 자신, 기준이 없는 짝의 실행은 결과에 없다. 저장한 채점 재료만 읽으므로 참고 단계의 차이는
    없다. 이미 읽은 기준 실행이 있으면 `baselines`로 넘긴다. 다시 읽으면 그 사이에 기준이 바뀌어
    함께 내는 "기준 실행이 있는지"와 어긋난다."""
    targets = await _with_baselines(transaction, runs, baselines)
    if not targets:
        return {}
    scored = await transaction.evaluation_runs.list_scored_queries(
        {run.id for target in targets for run in target}
    )
    # 질의 수만 건을 다시 계산하는 동안 다른 요청(MCP 검색 등)이 멈추지 않게 스레드에서 한다.
    return await asyncio.to_thread(_against_stored, targets, scored)


async def baseline_comparison(
    transaction: Transaction, run: EvaluationRun
) -> BaselineComparison | None:
    """실행 하나를 볼 때 쓴다. 두 실행이 모두 참고 단계를 냈으면 그 차이도 낸다. 참고 단계는 조각의
    줄과 기대 근거를 읽어야 해서 여기서만 낸다."""
    targets = await _with_baselines(transaction, [run])
    if not targets:
        return None
    baseline = targets[0][1]
    both_filtered = MIN_SCORE_STAGE in measured_stages(run) and MIN_SCORE_STAGE in measured_stages(
        baseline
    )
    read = _filtered_queries if both_filtered else _stored_queries
    current, former = await read(transaction, run), await read(transaction, baseline)
    if not current or not former:
        return None
    return await asyncio.to_thread(_matched, run, baseline, former, current)


async def compare_evaluations(
    unit_of_work: UnitOfWork, left_id: UUID, right_id: UUID, stage: str | None
) -> Comparison:
    """끝까지 돈 두 실행을 견준다. 짝이 달라도 견준다. `stage`를 적지 않으면 두 실행이 모두 잰
    단계 가운데 참고 단계를 뺀 가장 뒤의 것이고, 한쪽만 잰 단계를 적으면 `validation_error`다."""
    async with unit_of_work.begin() as transaction:
        left = await completed_run(transaction, left_id)
        right = await completed_run(transaction, right_id)
        right_stages = measured_stages(right)
        comparable = tuple(found for found in measured_stages(left) if found in right_stages)
        chosen = stage or last_stage(comparable)
        if chosen not in comparable:
            raise InvalidInput(("stage",), "invalid_value", "두 실행이 모두 잰 단계만 견줄 수 있다")
        read = _filtered_queries if chosen == MIN_SCORE_STAGE else _stored_queries
        left_queries = await read(transaction, left)
        right_queries = await read(transaction, right)
    # 끝까지 돈 실행에는 질의가 있다. 없으면 읽는 사이에 지워진 것이다.
    if not left_queries or not right_queries:
        raise RequestError(ErrorCode.EVALUATION_RUN_NOT_FOUND, RUN_NOT_FOUND)
    return await asyncio.to_thread(
        _comparison, left, right, chosen, comparable, left_queries, right_queries
    )


def _comparison(
    left: EvaluationRun,
    right: EvaluationRun,
    chosen: str,
    comparable: tuple[str, ...],
    left_queries: Sequence[RunQuery],
    right_queries: Sequence[RunQuery],
) -> Comparison:
    matching = match_queries(left_queries, right_queries)
    differences, same = _conditions(left, right)
    return Comparison(
        left=left,
        right=right,
        stage=chosen,
        comparable_stages=comparable,
        differences=differences,
        same_conditions=same,
        counts=QueryCounts(
            len(matching.pairs), matching.left_only, matching.right_only, matching.unevaluable
        ),
        metrics=compared_metrics(matching.pairs, chosen),
        styles=_grouped(matching.pairs, chosen, lambda query: (query.style.value,)),
        tags=_grouped(matching.pairs, chosen, lambda query: query.tags),
        rank_changes=_rank_changes(matching.pairs, chosen),
    )


def _against_stored(
    targets: Sequence[tuple[EvaluationRun, EvaluationRun]],
    scored: Mapping[UUID, Sequence[ScoredQuery]],
) -> dict[UUID, BaselineComparison]:
    found: dict[UUID, BaselineComparison] = {}
    for run, baseline in targets:
        current, former = scored.get(run.id, []), scored.get(baseline.id, [])
        # 읽는 사이에 지워진 실행은 사본이 없다. 견주지 않는다.
        if current and former:
            found[run.id] = _matched(run, baseline, former, current)
    return found


def _matched[Q: Scored](
    run: EvaluationRun, baseline: EvaluationRun, former: Sequence[Q], current: Sequence[Q]
) -> BaselineComparison:
    return _against(run, baseline, match_queries(former, current))


async def _with_baselines(
    transaction: Transaction,
    runs: Sequence[EvaluationRun],
    known: Sequence[EvaluationRun] | None = None,
) -> list[tuple[EvaluationRun, EvaluationRun]]:
    """견줄 (실행, 그 짝의 기준 실행)."""
    # 읽을 때 기준이던 실행은 뺀다. 그새 기준이 바뀌면 기준이라고 낸 응답에 견준 것이 붙는다.
    completed = [run for run in runs if run.status is RunStatus.COMPLETED and not run.is_baseline]
    if not completed:
        return []
    if known is None:
        known = await transaction.evaluation_runs.list_baselines(
            {pair_of(run) for run in completed}
        )
    baselines = {pair_of(baseline): baseline for baseline in known}
    return [
        (run, baseline)
        for run in completed
        if (baseline := baselines.get(pair_of(run))) is not None and baseline.id != run.id
    ]


def _evaluable(query: Scored) -> bool:
    return query.result is not None and query.result.outcome is not RunOutcome.UNEVALUABLE


async def _stored_queries(transaction: Transaction, run: EvaluationRun) -> list[RunQuery]:
    return await transaction.evaluation_runs.list_queries(run.id)


async def _filtered_queries(transaction: Transaction, run: EvaluationRun) -> list[RunQuery]:
    """실행의 질의 사본에 최소 점수로 거른 참고 단계의 채점 재료를 더한다."""
    queries = await _stored_queries(transaction, run)
    if run.settings is None or run.settings.min_score is None:
        return queries
    scores = await min_score_scores(transaction, run.id, run.settings.min_score, queries)
    # 조각의 줄은 질의 사본과 따로 읽는다. 그 사이에 실행이 삭제되면 줄이 비어 0점이 되므로, 줄을
    # 읽은 뒤에도 실행이 있는지 본다.
    if await transaction.evaluation_runs.get(run.id) is None:
        return []
    return [
        query
        if query.result is None
        else replace(query, result=with_filtered(query.result, scores.get(query.id)))
        for query in queries
    ]


def _results[Q: Scored](queries: Sequence[Q]) -> list[QueryResult]:
    return [query.result for query in queries if query.result is not None]


def _delta(former: StageMetrics, current: StageMetrics) -> StageDelta:
    def difference(before: float, after: float) -> float:
        # 0을 더해 `-0.0`을 `0.0`으로 만든다.
        return round(after - before, _DIGITS) + 0.0

    return StageDelta(
        hit_at_1=difference(former.hit_at_1, current.hit_at_1),
        hit_at_3=difference(former.hit_at_3, current.hit_at_3),
        hit_at_5=difference(former.hit_at_5, current.hit_at_5),
        hit_at_10=difference(former.hit_at_10, current.hit_at_10),
        mrr=difference(former.mrr, current.mrr),
        recall=difference(former.recall, current.recall),
        ndcg_at_10=difference(former.ndcg_at_10, current.ndcg_at_10),
        expected_document_ratio_at_10=difference(
            former.expected_document_ratio_at_10, current.expected_document_ratio_at_10
        ),
    )


def _against[Q: Scored](
    run: EvaluationRun, baseline: EvaluationRun, matching: Matching[Q]
) -> BaselineComparison:
    former = stage_metrics(_results([left for left, _ in matching.pairs]))
    current = stage_metrics(_results([right for _, right in matching.pairs]))
    stages = {
        stage: _delta(former[stage], current[stage])
        for stage in measured_stages(run)
        if stage in former and stage in current
    }
    return BaselineComparison(
        baseline_run_id=baseline.id,
        baseline_started_at=baseline.started_at,
        common_queries=len(matching.pairs),
        baseline_stages=measured_stages(baseline),
        stages=stages,
        set_change=_set_change(run, baseline),
    )


def _set_change(run: EvaluationRun, baseline: EvaluationRun) -> SetChange | None:
    if run.eval_set_fingerprint == baseline.eval_set_fingerprint:
        return None
    # 식별자가 UUIDv7이라 ID의 차례가 사본을 뜬 차례다.
    if run.id > baseline.id:
        return SetChange(ChangeSince.BASELINE, run.eval_set_modified_at)
    return SetChange(ChangeSince.RUN, baseline.eval_set_modified_at)


def _scalar(value: JsonValue) -> ConditionValue:
    if value is None or isinstance(value, str | int | float | bool):
        return value
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _settings(run: EvaluationRun) -> RunSettings:
    if run.settings is None:
        raise RuntimeError("끝까지 돈 실행에 설정이 없다")
    return run.settings


def _conditions(
    left: EvaluationRun, right: EvaluationRun
) -> tuple[tuple[Difference, ...], tuple[Condition, ...]]:
    """다른 조건의 줄과, 다른 줄이 없는 조건. 청킹은 지금 코드가 모르는 칸까지 칸마다 본다."""
    a, b = _settings(left), _settings(right)
    found: list[Difference] = []

    def differ(
        condition: Condition, field: str | None, before: ConditionValue, after: ConditionValue
    ) -> None:
        found.append(Difference(condition, field, before, after))

    if left.knowledge_base_id != right.knowledge_base_id:
        differ(Condition.KNOWLEDGE_BASE, None, left.knowledge_base_name, right.knowledge_base_name)
    # 지식베이스가 다르면 색인 버전의 UUID는 늘 다르므로, 그때는 보이는 번호로만 가린다.
    same_base = left.knowledge_base_id == right.knowledge_base_id
    if a.index_version_number != b.index_version_number or (
        same_base and a.index_version_id != b.index_version_id
    ):
        differ(Condition.INDEX_VERSION, None, a.index_version_number, b.index_version_number)
    for key in dict.fromkeys([*a.chunking, *b.chunking]):
        if a.chunking.get(key) != b.chunking.get(key):
            differ(
                Condition.CHUNKING, key, _scalar(a.chunking.get(key)), _scalar(b.chunking.get(key))
            )
    if a.embedding_model != b.embedding_model:
        differ(Condition.EMBEDDING_MODEL, None, a.embedding_model, b.embedding_model)
    if a.reranker_enabled != b.reranker_enabled:
        differ(Condition.RERANKER, "enabled", a.reranker_enabled, b.reranker_enabled)
    if a.reranker_model != b.reranker_model:
        differ(Condition.RERANKER, "model", a.reranker_model, b.reranker_model)
    if a.min_score != b.min_score:
        differ(Condition.MIN_SCORE, None, a.min_score, b.min_score)
    if a.candidates != b.candidates:
        differ(Condition.CANDIDATES, None, a.candidates, b.candidates)
    if left.rerank != right.rerank:
        differ(Condition.RERANK_MEASURED, None, left.rerank, right.rerank)
    if left.eval_set_fingerprint != right.eval_set_fingerprint:
        differ(Condition.EVALUATION_SET, None, None, None)
    different = {item.condition for item in found}
    return tuple(found), tuple(item for item in Condition if item not in different)


def compared_metrics[Q: Scored](
    pairs: Sequence[tuple[Q, Q]], stage: str
) -> MetricsComparison | None:
    """맞댄 질의들만으로 다시 낸 그 단계의 지표와 차이. 그 단계를 잰 질의가 없으면 `None`이다."""
    left = stage_metrics(_results([before for before, _ in pairs])).get(stage)
    right = stage_metrics(_results([after for _, after in pairs])).get(stage)
    if left is None or right is None:
        return None
    return MetricsComparison(left, right, _delta(left, right))


def _grouped(
    pairs: Sequence[tuple[RunQuery, RunQuery]],
    stage: str,
    keys: Callable[[RunQuery], Sequence[str]],
) -> dict[str, MetricsComparison]:
    """오른쪽 실행의 질의에서 뽑은 이름(문체나 꼬리표)마다 지표를 낸다. 이름 순이다."""
    groups: defaultdict[str, list[tuple[RunQuery, RunQuery]]] = defaultdict(list)
    for before, after in pairs:
        for key in set(keys(after)):
            groups[key].append((before, after))
    return {
        key: compared
        for key in sorted(groups)
        if (compared := compared_metrics(groups[key], stage)) is not None
    }


def _first_rank(query: RunQuery, stage: str) -> int | None:
    if query.result is None or stage not in query.result.scores:
        return None
    return query.result.scores[stage].first_rank


def _change(before: int | None, after: int | None) -> RankChange:
    if before is not None and after is None:
        return RankChange.NEWLY_MISSED
    if before is None and after is not None:
        return RankChange.NEWLY_FOUND
    if before is None or after is None or before == after:
        return RankChange.UNCHANGED
    return RankChange.MOVED_DOWN if after > before else RankChange.MOVED_UP


def _rank_changes(
    pairs: Sequence[tuple[RunQuery, RunQuery]], stage: str
) -> dict[RankChange, RankChangeGroup]:
    found: dict[RankChange, list[RankedQuery]] = {change: [] for change in RankChange}
    for before, after in pairs:
        left, right = _first_rank(before, stage), _first_rank(after, stage)
        found[_change(left, right)].append(
            RankedQuery(after.query, after.style, after.tags, before.id, after.id, left, right)
        )
    return {
        change: RankChangeGroup(len(queries), tuple(queries[:RANK_CHANGE_LIMIT]))
        for change, queries in found.items()
    }
