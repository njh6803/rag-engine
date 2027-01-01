"""평가 실행의 관리 API 응답 모델(eval-screen 티켓 09, 11, 23, 명세 "관리 API")."""

from collections.abc import Mapping
from dataclasses import asdict
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from rag_engine.app.evaluation_comparison import BaselineComparison, ChangeSince, StageDelta
from rag_engine.app.evaluation_runs import RunReport
from rag_engine.domain.errors import ErrorCode, JudgeFailureCategory
from rag_engine.domain.evaluation_judgments import JudgmentStatus, JudgmentTally
from rag_engine.domain.evaluation_queries import EvidenceKind, ExpectedEvidence, QueryStyle
from rag_engine.domain.evaluation_runs import (
    EvaluationRun,
    NotStartedReason,
    RunHit,
    RunOutcome,
    RunQueryDetail,
    RunQueryView,
    RunSettings,
    RunStatus,
    StarterKind,
)
from rag_engine.domain.evaluation_scores import MissCause, StageMetrics
from rag_engine.domain.evidence_check import EvidenceProblem
from rag_engine.server.admin_evaluation_deletion_models import (
    EvaluationRunKind,
    RunProgressResponse,
)
from rag_engine.server.admin_knowledge_base_models import ChunkingResponse
from rag_engine.server.admin_models import UtcTime


class RunStarterResponse(BaseModel):
    """누가 시작했거나 취소했는지. 계정이나 토큰을 삭제해도 이름이 남는다."""

    model_config = ConfigDict(frozen=True)

    kind: StarterKind = Field(description="계정, 관리 토큰, 일정 가운데 무엇인지")
    name: str = Field(description="계정의 이름이나 토큰의 이름. 일정이면 cron 표현식")


class RunSettingsResponse(BaseModel):
    """작업자가 돌기 시작할 때의 색인 버전과 지식베이스 설정."""

    model_config = ConfigDict(frozen=True)

    index_version_id: UUID = Field(description="잰 색인 버전의 UUID")
    index_version_number: int = Field(description="잰 색인 버전의 번호")
    chunking: ChunkingResponse = Field(description="그 색인 버전의 청킹 설정")
    embedding_model: str = Field(description="임베딩 모델")
    reranker_enabled: bool = Field(description="지식베이스가 리랭커를 쓰고 있었는지")
    reranker_model: str | None = Field(
        description="리랭커 모델. 리랭크를 재지 않고 지식베이스도 리랭커를 쓰지 않으면 null"
    )
    min_score: float | None = Field(description="지식베이스의 최소 점수. 없으면 null")
    candidates: int = Field(description="검색 후보 수")

    @staticmethod
    def of(settings: RunSettings) -> "RunSettingsResponse":
        return RunSettingsResponse(
            index_version_id=settings.index_version_id,
            index_version_number=settings.index_version_number,
            chunking=ChunkingResponse.model_validate(dict(settings.chunking)),
            embedding_model=settings.embedding_model,
            reranker_enabled=settings.reranker_enabled,
            reranker_model=settings.reranker_model,
            min_score=settings.min_score,
            candidates=settings.candidates,
        )


class StageMetricsResponse(BaseModel):
    """한 단계의 지표. 비율은 0과 1 사이다."""

    model_config = ConfigDict(frozen=True)

    queries: int = Field(description="지표를 낸 질의의 수. 평가할 수 없는 질의는 세지 않는다")
    hit_at_1: float = Field(description="상위 1개에 정답이 든 질의의 비율")
    hit_at_3: float = Field(description="상위 3개에 정답이 든 질의의 비율")
    hit_at_5: float = Field(description="상위 5개에 정답이 든 질의의 비율")
    hit_at_10: float = Field(description="상위 10개에 정답이 든 질의의 비율")
    mrr: float = Field(description="첫 정답 순위의 역수의 평균")
    recall: float = Field(description="상위 10개가 닿은 기대 근거의 비율의 평균")
    ndcg_at_10: float = Field(description="nDCG@10의 평균")
    ndcg_truncated: int = Field(description="nDCG의 이상 순위를 상위 10개로 자른 질의의 수")
    expected_document_ratio_at_10: float = Field(
        description="상위 10개 가운데 기대 근거의 문서에서 나온 조각의 비율의 평균"
    )

    @staticmethod
    def of(metrics: StageMetrics) -> "StageMetricsResponse":
        return StageMetricsResponse.model_validate(asdict(metrics))


def stage_responses(stages: Mapping[str, StageMetrics]) -> dict[str, StageMetricsResponse]:
    return {stage: StageMetricsResponse.of(metrics) for stage, metrics in stages.items()}


class RunMetricsResponse(BaseModel):
    """지표의 요약. 단계의 이름은 `vector`, `keyword`, `fused`, `rerank`이고 리랭크를 재지 않은
    실행에는 `rerank`가 없다. 리랭크까지 잰 실행에 최소 점수가 있었으면 리랭크 뒤의 위쪽 10개를 그
    점수로 거른 참고 값 `min_score`가 더 있다. 조각의 줄을 저장하기 전의 판에서 끝난 실행에는
    `min_score`가 없다."""

    model_config = ConfigDict(frozen=True)

    stages: dict[str, StageMetricsResponse] = Field(description="전체 질의의 단계별 지표")
    styles: dict[str, dict[str, StageMetricsResponse]] = Field(description="문체마다의 단계별 지표")
    tags: dict[str, dict[str, StageMetricsResponse]] = Field(description="꼬리표마다의 단계별 지표")
    untagged: dict[str, StageMetricsResponse] = Field(
        description="꼬리표가 없는 질의의 단계별 지표. 그런 질의가 없거나 이 칸이 생기기 전에 끝난 "
        "실행은 비어 있다"
    )


class StageDeltaResponse(BaseModel):
    """한 단계의 지표의 차이(새 값에서 앞의 값을 뺀 것). 두 실행에 함께 든 질의만으로 다시 계산한
    값의 차이라, 실행의 지표 요약끼리 뺀 값과 조금 다를 수 있다."""

    model_config = ConfigDict(frozen=True)

    hit_at_1: float
    hit_at_3: float
    hit_at_5: float
    hit_at_10: float
    mrr: float
    recall: float
    ndcg_at_10: float
    expected_document_ratio_at_10: float

    @staticmethod
    def of(delta: StageDelta) -> "StageDeltaResponse":
        return StageDeltaResponse.model_validate(asdict(delta))


class EvaluationSetChangeResponse(BaseModel):
    """두 실행의 평가 세트 지문이 다르다."""

    model_config = ConfigDict(frozen=True)

    since: ChangeSince = Field(
        description="세트가 기준 실행 뒤에 수정됐으면 `baseline`, 보고 있는 실행이 기준보다 앞의 "
        "것이라 그 실행 뒤에 수정됐으면 `run`"
    )
    modified_at: UtcTime | None = Field(
        description="둘 가운데 뒤에 시작을 요청한 실행의 세트를 수정한 때(UTC)"
    )


class BaselineComparisonResponse(BaseModel):
    """그 짝의 기준 실행과 견준 것. 함께 든 질의(지문이 같고 두 실행 모두에서 평가할 수 있는
    질의)만으로 다시 계산한다."""

    model_config = ConfigDict(frozen=True)

    baseline_run_id: UUID
    baseline_started_at: UtcTime | None = Field(description="기준 실행을 시작한 때(UTC)")
    common_query_count: int = Field(description="함께 든 질의의 수. 0이면 `stages`가 비어 있다")
    baseline_measured_stages: list[str] = Field(description="기준 실행이 잰 단계")
    stages: dict[str, StageDeltaResponse] = Field(
        description="두 실행이 모두 잰 단계마다의 차이. 최소 점수로 거른 참고 단계 `min_score`의 "
        "차이는 실행 하나를 읽는 응답에만 싣는다"
    )
    evaluation_set_change: EvaluationSetChangeResponse | None = Field(
        description="두 실행의 평가 세트 지문이 같으면 null. 문체와 꼬리표의 수정은 지문을 바꾸지 "
        "않는다"
    )

    @staticmethod
    def of(comparison: BaselineComparison) -> "BaselineComparisonResponse":
        change = comparison.set_change
        return BaselineComparisonResponse(
            baseline_run_id=comparison.baseline_run_id,
            baseline_started_at=comparison.baseline_started_at,
            common_query_count=comparison.common_queries,
            baseline_measured_stages=list(comparison.baseline_stages),
            stages={
                stage: StageDeltaResponse.of(delta) for stage, delta in comparison.stages.items()
            },
            evaluation_set_change=None
            if change is None
            else EvaluationSetChangeResponse(since=change.since, modified_at=change.modified_at),
        )


class EvaluationRunResponse(BaseModel):
    """평가 실행 하나."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    evaluation_set_id: UUID
    evaluation_set_name: str | None = Field(description="시작할 때의 평가 세트 이름")
    knowledge_base_id: UUID
    knowledge_base_name: str | None = Field(description="시작할 때의 지식베이스 이름")
    status: RunStatus = Field(description="실행의 상태. 뒤에 늘 수 있다")
    rerank: bool = Field(description="리랭크 뒤까지 재는 실행인지")
    judge: bool = Field(description="평가가 끝나면 LLM 관련성 판정까지 걸었는지")
    progress: RunProgressResponse
    started_by: RunStarterResponse
    requested_at: UtcTime = Field(description="시작을 요청한 때(UTC)")
    started_at: UtcTime | None = Field(description="작업자가 돌기 시작한 때(UTC)")
    finished_at: UtcTime | None = Field(
        description="완료, 실패, 취소로 끝난 때. 일정의 회차가 시작하지 않은 실행은 기록한 때(UTC)"
    )
    cancelled_at: UtcTime | None = Field(description="취소한 때(UTC)")
    cancelled_by: RunStarterResponse | None = Field(
        description="취소한 사람. 취소하지 않았으면 null"
    )
    evaluation_set_modified_at: UtcTime | None = Field(
        description="시작할 때 평가 세트의 수정한 때(UTC)"
    )
    evaluation_set_fingerprint: str | None = Field(
        description="시작할 때의 질의와 기대 근거의 지문. 같으면 같은 질의를 잰 것이다. 문체와 "
        "꼬리표의 수정은 바꾸지 않는다"
    )
    settings: RunSettingsResponse | None = Field(description="작업자가 돌기 전에는 null")
    changed_index_version_number: int | None = Field(
        description="색인 버전이 바뀌어 실패한 실행의, 바뀐 뒤의 번호"
    )
    failure_code: ErrorCode | None = Field(description="실패한 실행의 까닭")
    not_started_reason: NotStartedReason | None = Field(
        description="일정의 회차가 시작하지 않은 실행에서, 앞 평가가 대기 중이었는지(`queued`) "
        "돌고 있었는지(`running`). 그 밖에는 null"
    )
    metrics: RunMetricsResponse | None = Field(description="완료하기 전에는 null")
    is_baseline: bool = Field(description="이 실행이 그 짝(평가 세트와 지식베이스)의 기준인지")
    baseline_comparison: BaselineComparisonResponse | None = Field(
        description="기준 실행과 견준 것. 완료하지 않은 실행, 기준 실행 자신, 기준이 없는 짝의 "
        "실행은 null"
    )

    @staticmethod
    def of(
        run: EvaluationRun, comparison: BaselineComparison | None = None
    ) -> "EvaluationRunResponse":
        metrics = run.metrics
        return EvaluationRunResponse(
            id=run.id,
            evaluation_set_id=run.eval_set_id,
            evaluation_set_name=run.eval_set_name,
            knowledge_base_id=run.knowledge_base_id,
            knowledge_base_name=run.knowledge_base_name,
            status=run.status,
            rerank=run.rerank,
            judge=run.judge,
            progress=RunProgressResponse.of(run),
            started_by=RunStarterResponse(kind=run.started_by.kind, name=run.started_by.name),
            requested_at=run.requested_at,
            started_at=run.started_at,
            finished_at=run.finished_at,
            cancelled_at=run.cancelled_at,
            cancelled_by=None
            if run.cancelled_by is None
            else RunStarterResponse(kind=run.cancelled_by.kind, name=run.cancelled_by.name),
            evaluation_set_modified_at=run.eval_set_modified_at,
            evaluation_set_fingerprint=run.eval_set_fingerprint,
            settings=None if run.settings is None else RunSettingsResponse.of(run.settings),
            changed_index_version_number=run.changed_index_version_number,
            failure_code=run.failure_code,
            not_started_reason=run.not_started_reason,
            metrics=None
            if metrics is None
            else RunMetricsResponse(
                stages=stage_responses(metrics.stages),
                styles={style: stage_responses(found) for style, found in metrics.styles.items()},
                tags={tag: stage_responses(found) for tag, found in metrics.tags.items()},
                untagged=stage_responses(metrics.untagged),
            ),
            is_baseline=run.is_baseline,
            baseline_comparison=None
            if comparison is None
            else BaselineComparisonResponse.of(comparison),
        )


class RunningEvaluationResponse(BaseModel):
    """지금 도는 평가 하나."""

    model_config = ConfigDict(frozen=True)

    run_id: UUID
    kind: EvaluationRunKind
    evaluation_set_name: str | None
    knowledge_base_name: str | None
    progress: RunProgressResponse


class RunQueueResponse(BaseModel):
    """대기 중인 실행이 기다리는 것."""

    model_config = ConfigDict(frozen=True)

    waiting_ahead: int = Field(description="앞에서 기다리는 평가의 수")
    running: list[RunningEvaluationResponse] = Field(description="지금 도는 평가")


class JudgmentResponse(BaseModel):
    """실행의 LLM 관련성 판정. 지표는 판정으로 바뀌지 않는다."""

    model_config = ConfigDict(frozen=True)

    status: JudgmentStatus = Field(
        description="판정의 상태. `stopped`는 도는 동안 지식베이스의 허용이 꺼져 멈춘 것이다"
    )
    progress: RunProgressResponse = Field(
        description="판정값이 선 조각의 수(`measured`)와 판정할 조각의 수(`total`)"
    )
    reason: ErrorCode | None = Field(description="건너뜀, 실패, 멈춤의 까닭. 그 밖에는 null")
    failure_category: JudgeFailureCategory | None = Field(
        description="판정기 때문에 실패했을 때의 갈래"
    )
    model: str | None = Field(description="판정을 건 LLM의 모델 이름. 건 적이 없으면 null")
    finished_at: UtcTime | None = Field(
        description="판정이 끝남, 실패, 멈춤, 취소로 닫힌 때(UTC). 그 밖에는 null"
    )
    relevant_rate: float | None = Field(
        description="판정한 조각 가운데 LLM이 관련 있다고 본 비율. 판정이 끝남이 아니거나 판정한 "
        "조각이 없으면 null"
    )
    agreement_rate: float | None = Field(
        description="기대 근거에 닿은 조각 가운데 LLM도 관련 있다고 본 비율. 판정이 끝남이 "
        "아니거나 닿은 조각이 없으면 null"
    )
    candidate_count: int | None = Field(
        description="빠진 정답 후보(기대 근거에는 없는데 LLM이 관련 있다고 본 조각)의 수. "
        "판정이 끝남이 아니면 null"
    )

    @staticmethod
    def of(run: EvaluationRun, tally: JudgmentTally) -> "JudgmentResponse":
        judgment = run.judgment
        completed = judgment.status is JudgmentStatus.COMPLETED
        return JudgmentResponse(
            status=judgment.status,
            progress=RunProgressResponse(measured=tally.judged, total=tally.total),
            reason=judgment.skip_reason or judgment.failure_code,
            failure_category=judgment.failure_category,
            model=judgment.model,
            finished_at=judgment.finished_at,
            relevant_rate=tally.relevant_rate if completed else None,
            agreement_rate=tally.agreement_rate if completed else None,
            candidate_count=tally.candidates if completed else None,
        )


class EvaluationRunDetailResponse(EvaluationRunResponse):
    judgment: JudgmentResponse
    queue: RunQueueResponse | None = Field(description="대기 중인 실행이 아니면 null")
    has_document_only_evidence: bool = Field(
        description="문서만 적은 기대 근거가 섞였는지. 그런 근거는 적중률이 후하게 나온다"
    )
    query_tags: list[str] = Field(
        description="질의 사본에 쓰인 꼬리표(겹침 없이 이름 순). 끝까지 돌지 않은 실행은 비어 있다"
    )
    document_only_evidence_count: int = Field(
        description="문서만 적은 기대 근거의 수. 평가할 수 없는 질의의 것은 세지 않는다"
    )
    missed_by_cause: dict[str, int] = Field(
        description="놓친 질의의 수를 떨어진 곳(`no_matching_chunk`, `not_in_candidates`, "
        "`lost_in_fusion`, `lost_in_rerank`)마다 센 것. 놓친 질의가 없는 곳은 없다. 끝까지 돌지 "
        "않은 실행은 비어 있다"
    )
    evaluation_set_changed: bool | None = Field(
        description="지금 평가 세트의 지문이 시작할 때와 다른지. 문체와 꼬리표의 수정은 지문을 "
        "바꾸지 않는다. 지문을 적지 않은 실행은 null"
    )

    @staticmethod
    def of_report(report: RunReport) -> "EvaluationRunDetailResponse":
        queue = report.queue
        return EvaluationRunDetailResponse(
            **EvaluationRunResponse.of(report.run, report.baseline_comparison).model_dump(),
            judgment=JudgmentResponse.of(report.run, report.judgment_tally),
            evaluation_set_changed=report.evaluation_set_changed,
            queue=None
            if queue is None
            else RunQueueResponse(
                waiting_ahead=queue.waiting_ahead,
                running=[
                    RunningEvaluationResponse(
                        run_id=run.id,
                        kind=EvaluationRunKind.of(run),
                        evaluation_set_name=run.eval_set_name,
                        knowledge_base_name=run.knowledge_base_name,
                        progress=RunProgressResponse.of_current(run, queue.judgment_tallies),
                    )
                    for run in queue.running
                ],
            ),
            has_document_only_evidence=report.has_document_only_evidence,
            document_only_evidence_count=report.document_only_evidence_count,
            query_tags=list(report.query_tags),
            missed_by_cause={cause.value: count for cause, count in report.missed_by_cause.items()},
        )


class EvaluationRunListResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    evaluation_runs: list[EvaluationRunResponse]


class RunEvidenceResponse(BaseModel):
    """실행을 시작할 때 뜬 기대 근거 하나."""

    model_config = ConfigDict(frozen=True)

    kind: EvidenceKind = Field(description="정하는 방식. `document`는 적중률이 후하게 나온다")
    source: str = Field(description="문서를 가진 원천의 이름")
    key: str = Field(description="그 원천 안의 문서 키")
    passage: str | None = Field(description="글귀. 글귀 방식이 아니면 null")
    page: int | None = Field(description="쪽. 쪽 방식이 아니면 null")
    document_id: UUID | None = Field(
        description="그 원천의 그 키의 문서가 지금 있으면 그 UUID. 원천이나 문서가 삭제됐거나 "
        "없으면 null"
    )
    problem: EvidenceProblem | None = Field(
        description="평가할 때 문서와 맞지 않아 이 질의를 평가할 수 없게 한 까닭. 맞았으면 null"
    )

    @staticmethod
    def of(
        evidence: ExpectedEvidence, document_id: UUID | None, problem: EvidenceProblem | None
    ) -> "RunEvidenceResponse":
        return RunEvidenceResponse(
            kind=evidence.kind,
            source=evidence.source,
            key=evidence.key,
            passage=evidence.passage,
            page=evidence.page,
            document_id=document_id,
            problem=problem,
        )


class EvaluationRunQueryResponse(BaseModel):
    """끝난 실행의 질의 하나. 조각의 글은 싣지 않는다."""

    model_config = ConfigDict(frozen=True)

    id: UUID = Field(description="이 실행의 질의 UUID. 질의 하나를 읽을 때 쓴다")
    evaluation_query_id: UUID = Field(description="평가 세트의 질의 UUID. 그 뒤에 삭제됐을 수 있다")
    query: str = Field(description="시작할 때의 질의의 글")
    style: QueryStyle = Field(description="문체")
    tags: list[str] = Field(description="꼬리표")
    outcome: RunOutcome = Field(description="찾았는지, 놓쳤는지, 평가할 수 없었는지")
    miss_cause: MissCause | None = Field(description="놓친 질의의 떨어진 곳. 그 밖에는 null")
    first_ranks: dict[str, int | None] = Field(
        description="단계(`vector`, `keyword`, `fused`, `rerank`)마다 위쪽 10개 안에서 기대 근거에 "
        "처음 닿은 순위. 10개 안에 없으면 null이다. 재지 않은 단계는 없고, 평가할 수 없는 질의는 "
        "비어 있다"
    )
    evidence: list[RunEvidenceResponse] = Field(description="시작할 때의 기대 근거")

    @staticmethod
    def of(view: RunQueryView) -> "EvaluationRunQueryResponse":
        query = view.query
        result = query.result
        if result is None:
            raise RuntimeError("끝까지 돈 실행에 결과가 없는 질의가 있다")
        problems = {item.index: item.problem for item in result.unevaluable}
        return EvaluationRunQueryResponse(
            id=query.id,
            evaluation_query_id=query.query_id,
            query=query.query,
            style=query.style,
            tags=list(query.tags),
            outcome=result.outcome,
            miss_cause=result.miss_cause,
            first_ranks={stage: score.first_rank for stage, score in result.scores.items()},
            evidence=[
                RunEvidenceResponse.of(
                    item, view.document_id_of(item.source, item.key), problems.get(index)
                )
                for index, item in enumerate(query.evidence)
            ],
        )


class EvaluationRunQueryListResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    evaluation_run_queries: list[EvaluationRunQueryResponse]


class StagePlaceResponse(BaseModel):
    """조각이 한 단계의 순위에서 놓인 자리."""

    model_config = ConfigDict(frozen=True)

    rank: int = Field(description="1부터 세는 순위. 위쪽 10개 밖이어도 후보 안의 실제 순위다")
    score: float = Field(description="그 단계의 점수. 단계마다 뜻이 다르다")


class RunHitResponse(BaseModel):
    """질의의 결과에 든 조각 하나. 그때 검색한 글을 담는다."""

    model_config = ConfigDict(frozen=True)

    source: str = Field(description="문서를 가진 원천의 이름")
    key: str = Field(description="그 원천 안의 문서 키")
    document_name: str = Field(description="평가할 때의 문서 이름")
    section: list[str] | None = Field(
        description="절 경로의 제목 글을 바깥에서 안쪽 순으로. 문서를 완전히 삭제해 비웠으면 null"
    )
    text: str | None = Field(description="그때의 조각 글. 문서를 완전히 삭제해 비웠으면 null")
    document_id: UUID | None = Field(
        description="평가할 때의 그 문서가 지금도 있으면 그 UUID. 삭제됐거나 없으면 null"
    )
    stages: dict[str, StagePlaceResponse] = Field(
        description="단계(`vector`, `keyword`, `fused`, `rerank`)마다의 자리. 그 단계의 "
        "후보에 들지 못한 단계는 없다"
    )
    matched_evidence: list[int] = Field(
        description="이 조각이 닿은 기대 근거의 자리(0부터). `evidence`의 순서다"
    )

    @staticmethod
    def of(hit: RunHit, document_id: UUID | None) -> "RunHitResponse":
        return RunHitResponse(
            source=hit.source,
            key=hit.key,
            document_name=hit.document_name,
            section=None if hit.section is None else list(hit.section),
            text=hit.text,
            document_id=document_id,
            stages={
                stage: StagePlaceResponse(rank=place.rank, score=place.score)
                for stage, place in hit.places.items()
            },
            matched_evidence=list(hit.matched_evidence),
        )


class EvaluationRunQueryDetailResponse(EvaluationRunQueryResponse):
    hits: list[RunHitResponse] = Field(
        description="어느 단계의 위쪽 10개에 든 조각과, 놓친 질의의 기대 근거가 든 조각. 이 기능 "
        "전에 끝난 실행은 빈 목록이다"
    )

    @staticmethod
    def of_detail(detail: RunQueryDetail) -> "EvaluationRunQueryDetailResponse":
        return EvaluationRunQueryDetailResponse(
            **EvaluationRunQueryResponse.of(detail).model_dump(),
            hits=[RunHitResponse.of(hit, detail.hit_document_id(hit)) for hit in detail.hits],
        )
