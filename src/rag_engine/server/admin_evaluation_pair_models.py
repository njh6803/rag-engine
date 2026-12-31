"""짝과 두 실행 비교의 관리 API 응답 모델(eval-screen 티켓 12, 명세 "관리 API"). 짝은 평가 세트와
지식베이스의 조합이다."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from rag_engine.app.evaluation_comparison import (
    Comparison,
    Condition,
    ConditionValue,
    MetricsComparison,
    RankChange,
    RankChangeGroup,
)
from rag_engine.app.evaluation_pairs import PairDetail, PairSummary
from rag_engine.domain.evaluation_queries import QueryStyle
from rag_engine.domain.evaluation_runs import EvaluationRun, RunStatus, TrendRun
from rag_engine.server.admin_evaluation_deletion_models import RunProgressResponse
from rag_engine.server.admin_evaluation_run_models import (
    BaselineComparisonResponse,
    EvaluationRunResponse,
    RunSettingsResponse,
    StageDeltaResponse,
    StageMetricsResponse,
    stage_responses,
)
from rag_engine.server.admin_evaluation_schedule_models import EvaluationScheduleResponse
from rag_engine.server.admin_models import UtcTime


class EvaluationPairLatestRunResponse(BaseModel):
    """짝에서 가장 최근에 끝까지 돈 실행. 지표는 그 실행의 마지막 단계의 것이다."""

    model_config = ConfigDict(frozen=True)

    run_id: UUID
    started_at: UtcTime | None
    finished_at: UtcTime | None
    stage: str = Field(description="마지막 단계. 리랭크까지 쟀으면 `rerank`, 아니면 `fused`")
    hit_at_5: float | None = Field(description="평가할 수 있는 질의가 없었으면 null")
    mrr: float | None = Field(description="평가할 수 있는 질의가 없었으면 null")
    baseline_comparison: BaselineComparisonResponse | None = Field(
        description="기준 실행과 견준 것. 이 실행이 기준이거나 기준이 없으면 null"
    )


class EvaluationPairActiveRunResponse(BaseModel):
    """짝에서 지금 도는 평가. 도는 것이 없으면 가장 먼저 기다리는 평가다."""

    model_config = ConfigDict(frozen=True)

    run_id: UUID
    status: RunStatus
    progress: RunProgressResponse


class EvaluationTrendRunResponse(BaseModel):
    """지표의 흐름 그래프에 드는 실행 하나. 대기 중이거나 도는 실행은 들지 않는다."""

    model_config = ConfigDict(frozen=True)

    run_id: UUID
    status: RunStatus
    rerank: bool = Field(description="리랭크까지 잰 실행인지")
    requested_at: UtcTime
    started_at: UtcTime | None = Field(description="시작하지 않았으면 null")
    stages: dict[str, StageMetricsResponse] = Field(
        description="끝까지 돈 실행의 단계별 지표. 그 밖의 상태거나 평가할 수 있는 질의가 없었으면 "
        "비어 있다"
    )

    @staticmethod
    def of(run: TrendRun) -> "EvaluationTrendRunResponse":
        return EvaluationTrendRunResponse(
            run_id=run.id,
            status=run.status,
            rerank=run.rerank,
            requested_at=run.requested_at,
            started_at=run.started_at,
            stages=stage_responses(run.stages),
        )


class EvaluationPairSummaryResponse(BaseModel):
    """짝 목록의 줄."""

    model_config = ConfigDict(frozen=True)

    evaluation_set_id: UUID
    evaluation_set_name: str = Field(description="지금의 평가 세트 이름")
    query_count: int = Field(description="지금 평가 세트의 질의 수")
    knowledge_base_id: UUID
    knowledge_base_name: str = Field(description="지금의 지식베이스 이름")
    has_baseline: bool = Field(description="기준 실행이 있는지")
    latest_run: EvaluationPairLatestRunResponse | None = Field(
        description="끝까지 돈 실행이 없으면 null"
    )
    active_run: EvaluationPairActiveRunResponse | None = Field(
        description="대기 중이거나 도는 평가가 없으면 null"
    )
    schedule: EvaluationScheduleResponse | None = Field(description="일정이 없으면 null")
    recent_runs: list[EvaluationTrendRunResponse] = Field(
        description="첫 화면의 작은 그래프에 드는 가장 최근의 끝난 실행 12건까지. 요청한 "
        "차례다(오래된 것이 앞)"
    )
    baseline_stages: dict[str, StageMetricsResponse] | None = Field(
        description="기준 실행의 단계별 지표. 기준이 없으면 null"
    )

    @staticmethod
    def of(summary: PairSummary) -> "EvaluationPairSummaryResponse":
        latest = None
        if summary.latest is not None:
            run = summary.latest.run
            comparison = summary.latest.baseline_comparison
            metrics = summary.latest.metrics
            latest = EvaluationPairLatestRunResponse(
                run_id=run.id,
                started_at=run.started_at,
                finished_at=run.finished_at,
                stage=summary.latest.stage,
                hit_at_5=None if metrics is None else metrics.hit_at_5,
                mrr=None if metrics is None else metrics.mrr,
                baseline_comparison=None
                if comparison is None
                else BaselineComparisonResponse.of(comparison),
            )
        active = summary.active
        return EvaluationPairSummaryResponse(
            evaluation_set_id=summary.eval_set_id,
            evaluation_set_name=summary.eval_set_name,
            query_count=summary.query_count,
            knowledge_base_id=summary.knowledge_base_id,
            knowledge_base_name=summary.knowledge_base_name,
            has_baseline=summary.has_baseline,
            latest_run=latest,
            active_run=None
            if active is None
            else EvaluationPairActiveRunResponse(
                run_id=active.id, status=active.status, progress=RunProgressResponse.of(active)
            ),
            schedule=None
            if summary.schedule is None
            else EvaluationScheduleResponse.of(summary.schedule),
            recent_runs=[EvaluationTrendRunResponse.of(run) for run in summary.trend],
            baseline_stages=None
            if summary.baseline_stages is None
            else stage_responses(summary.baseline_stages),
        )


class EvaluationPairListResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    evaluation_pairs: list[EvaluationPairSummaryResponse]


class EvaluationPairResponse(BaseModel):
    """짝 하나. 실행이 없는 짝은 기준 실행, 도는 평가, 걸린 시간이 모두 비어 있고, 일정이 없는 짝은
    일정이 비어 있다."""

    model_config = ConfigDict(frozen=True)

    evaluation_set_id: UUID
    knowledge_base_id: UUID
    baseline: EvaluationRunResponse | None = Field(description="기준 실행. 정하지 않았으면 null")
    active_runs: list[EvaluationRunResponse] = Field(
        description="대기 중이거나 도는 평가. 요청한 차례다"
    )
    last_duration_seconds_without_rerank: int | None = Field(
        description="합친 뒤까지 잰 가장 최근의 끝난 실행이 걸린 시간(초)"
    )
    last_duration_seconds_with_rerank: int | None = Field(
        description="리랭크까지 잰 가장 최근의 끝난 실행이 걸린 시간(초)"
    )
    schedule: EvaluationScheduleResponse | None = Field(description="일정이 없으면 null")
    recent_runs: list[EvaluationTrendRunResponse] = Field(
        description="지표의 흐름 그래프에 드는 가장 최근의 끝난 실행 30건까지. 요청한 "
        "차례다(오래된 것이 앞)"
    )

    @staticmethod
    def of(detail: PairDetail) -> "EvaluationPairResponse":
        return EvaluationPairResponse(
            evaluation_set_id=detail.eval_set_id,
            knowledge_base_id=detail.knowledge_base_id,
            baseline=None if detail.baseline is None else EvaluationRunResponse.of(detail.baseline),
            active_runs=[EvaluationRunResponse.of(run) for run in detail.active],
            last_duration_seconds_without_rerank=detail.seconds_without_rerank,
            last_duration_seconds_with_rerank=detail.seconds_with_rerank,
            schedule=None
            if detail.schedule is None
            else EvaluationScheduleResponse.of(detail.schedule),
            recent_runs=[EvaluationTrendRunResponse.of(run) for run in detail.trend],
        )


class ComparedRunResponse(BaseModel):
    """견주는 실행 하나."""

    model_config = ConfigDict(frozen=True)

    run_id: UUID
    evaluation_set_id: UUID
    evaluation_set_name: str | None
    knowledge_base_id: UUID
    knowledge_base_name: str | None
    rerank: bool
    requested_at: UtcTime
    started_at: UtcTime | None
    is_baseline: bool
    query_count: int = Field(description="시작할 때 평가 세트의 질의 수")
    evaluation_set_modified_at: UtcTime | None = Field(
        description="시작할 때 평가 세트의 수정한 때(UTC)"
    )
    settings: RunSettingsResponse | None

    @staticmethod
    def of(run: EvaluationRun) -> "ComparedRunResponse":
        return ComparedRunResponse(
            run_id=run.id,
            evaluation_set_id=run.eval_set_id,
            evaluation_set_name=run.eval_set_name,
            knowledge_base_id=run.knowledge_base_id,
            knowledge_base_name=run.knowledge_base_name,
            rerank=run.rerank,
            requested_at=run.requested_at,
            started_at=run.started_at,
            is_baseline=run.is_baseline,
            query_count=run.query_count,
            evaluation_set_modified_at=run.eval_set_modified_at,
            settings=None if run.settings is None else RunSettingsResponse.of(run.settings),
        )


class ConditionDifferenceResponse(BaseModel):
    """두 실행에서 다른 조건 한 줄."""

    model_config = ConfigDict(frozen=True)

    condition: Condition = Field(description="조건의 이름. 뒤에 늘 수 있다")
    field: str | None = Field(
        description="`chunking`은 설정의 칸 이름, `reranker`는 `enabled`나 `model`. 그 밖에는 null"
    )
    left: ConditionValue = Field(
        description="`evaluation_set`은 지문으로만 가려 null이다. 이름, 질의 수, 수정한 때는 "
        "`left`와 `right` 실행에 있다"
    )
    right: ConditionValue


class ComparedQueryCountsResponse(BaseModel):
    """견준 질의의 수."""

    model_config = ConfigDict(frozen=True)

    common: int = Field(description="함께 든 질의")
    left_only: int = Field(description="왼쪽에만 든 질의")
    right_only: int = Field(description="오른쪽에만 든 질의")
    unevaluable: int = Field(description="어느 한쪽에서 평가할 수 없어 뺀 질의")


class MetricsComparisonResponse(BaseModel):
    """함께 든 질의만으로 다시 계산한 지표. 차이는 오른쪽에서 왼쪽을 뺀 것이다."""

    model_config = ConfigDict(frozen=True)

    left: StageMetricsResponse
    right: StageMetricsResponse
    difference: StageDeltaResponse

    @staticmethod
    def of(compared: MetricsComparison) -> "MetricsComparisonResponse":
        return MetricsComparisonResponse(
            left=StageMetricsResponse.of(compared.left),
            right=StageMetricsResponse.of(compared.right),
            difference=StageDeltaResponse.of(compared.difference),
        )


class RankedQueryResponse(BaseModel):
    """함께 든 질의 하나의 두 순위. 글, 문체, 꼬리표는 오른쪽 실행의 것이다."""

    model_config = ConfigDict(frozen=True)

    query: str
    style: QueryStyle
    tags: list[str]
    left_run_query_id: UUID
    right_run_query_id: UUID
    left_rank: int | None = Field(description="처음 닿은 순위. 위쪽 10개 안에 없으면 null")
    right_rank: int | None = Field(description="처음 닿은 순위. 위쪽 10개 안에 없으면 null")


class RankChangeGroupResponse(BaseModel):
    """순위가 바뀐 갈래 하나."""

    model_config = ConfigDict(frozen=True)

    total: int = Field(description="이 갈래의 전체 질의 수")
    queries: list[RankedQueryResponse] = Field(description="오른쪽 세트의 차례로 처음 50건")

    @staticmethod
    def of(group: RankChangeGroup) -> "RankChangeGroupResponse":
        return RankChangeGroupResponse(
            total=group.total,
            queries=[
                RankedQueryResponse(
                    query=item.query,
                    style=item.style,
                    tags=list(item.tags),
                    left_run_query_id=item.left_run_query_id,
                    right_run_query_id=item.right_run_query_id,
                    left_rank=item.left_rank,
                    right_rank=item.right_rank,
                )
                for item in group.queries
            ],
        )


class RankChangesResponse(BaseModel):
    """고른 단계에서 처음 닿은 순위로 가른 다섯 갈래."""

    model_config = ConfigDict(frozen=True)

    newly_missed: RankChangeGroupResponse = Field(description="왼쪽은 10위 안, 오른쪽은 밖")
    newly_found: RankChangeGroupResponse = Field(description="왼쪽은 10위 밖, 오른쪽은 안")
    moved_down: RankChangeGroupResponse
    moved_up: RankChangeGroupResponse
    unchanged: RankChangeGroupResponse


class EvaluationComparisonResponse(BaseModel):
    """끝까지 돈 두 실행의 비교."""

    model_config = ConfigDict(frozen=True)

    left: ComparedRunResponse
    right: ComparedRunResponse
    stage: str = Field(description="견준 단계")
    comparable_stages: list[str] = Field(description="두 실행이 모두 잰 단계")
    differences: list[ConditionDifferenceResponse] = Field(description="다른 조건의 줄")
    same_conditions: list[Condition] = Field(description="두 실행이 같은 조건")
    query_counts: ComparedQueryCountsResponse
    metrics: MetricsComparisonResponse | None = Field(description="함께 든 질의가 없으면 null")
    styles: dict[str, MetricsComparisonResponse] = Field(
        description="오른쪽 실행의 문체마다의 지표"
    )
    tags: dict[str, MetricsComparisonResponse] = Field(
        description="오른쪽 실행의 꼬리표마다의 지표. 꼬리표가 없는 질의는 들지 않는다"
    )
    rank_changes: RankChangesResponse

    @staticmethod
    def of(comparison: Comparison) -> "EvaluationComparisonResponse":
        counts = comparison.counts
        changes = comparison.rank_changes
        return EvaluationComparisonResponse(
            left=ComparedRunResponse.of(comparison.left),
            right=ComparedRunResponse.of(comparison.right),
            stage=comparison.stage,
            comparable_stages=list(comparison.comparable_stages),
            differences=[
                ConditionDifferenceResponse(
                    condition=item.condition, field=item.field, left=item.left, right=item.right
                )
                for item in comparison.differences
            ],
            same_conditions=list(comparison.same_conditions),
            query_counts=ComparedQueryCountsResponse(
                common=counts.common,
                left_only=counts.left_only,
                right_only=counts.right_only,
                unevaluable=counts.unevaluable,
            ),
            metrics=None
            if comparison.metrics is None
            else MetricsComparisonResponse.of(comparison.metrics),
            styles={
                style: MetricsComparisonResponse.of(found)
                for style, found in comparison.styles.items()
            },
            tags={
                tag: MetricsComparisonResponse.of(found) for tag, found in comparison.tags.items()
            },
            rank_changes=RankChangesResponse(
                newly_missed=RankChangeGroupResponse.of(changes[RankChange.NEWLY_MISSED]),
                newly_found=RankChangeGroupResponse.of(changes[RankChange.NEWLY_FOUND]),
                moved_down=RankChangeGroupResponse.of(changes[RankChange.MOVED_DOWN]),
                moved_up=RankChangeGroupResponse.of(changes[RankChange.MOVED_UP]),
                unchanged=RankChangeGroupResponse.of(changes[RankChange.UNCHANGED]),
            ),
        )
