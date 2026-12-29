"""평가 실행의 관리 API 응답 모델(eval-screen 티켓 09, 명세 "관리 API")."""

from collections.abc import Mapping
from dataclasses import asdict
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from rag_engine.app.evaluation_runs import RunReport
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.evaluation_runs import EvaluationRun, RunSettings, RunStatus, StarterKind
from rag_engine.domain.evaluation_scores import StageMetrics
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


def _stages(stages: Mapping[str, StageMetrics]) -> dict[str, StageMetricsResponse]:
    return {stage: StageMetricsResponse.of(metrics) for stage, metrics in stages.items()}


class RunMetricsResponse(BaseModel):
    """지표의 요약. 단계의 이름은 `vector`, `keyword`, `fused`, `rerank`이고 리랭크를 재지 않은
    실행에는 `rerank`가 없다."""

    model_config = ConfigDict(frozen=True)

    stages: dict[str, StageMetricsResponse] = Field(description="전체 질의의 단계별 지표")
    styles: dict[str, dict[str, StageMetricsResponse]] = Field(description="문체마다의 단계별 지표")
    tags: dict[str, dict[str, StageMetricsResponse]] = Field(description="꼬리표마다의 단계별 지표")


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
    progress: RunProgressResponse
    started_by: RunStarterResponse
    requested_at: UtcTime = Field(description="시작을 요청한 때(UTC)")
    started_at: UtcTime | None = Field(description="작업자가 돌기 시작한 때(UTC)")
    finished_at: UtcTime | None = Field(description="완료, 실패, 취소로 끝난 때(UTC)")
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
    metrics: RunMetricsResponse | None = Field(description="완료하기 전에는 null")

    @staticmethod
    def of(run: EvaluationRun) -> "EvaluationRunResponse":
        metrics = run.metrics
        return EvaluationRunResponse(
            id=run.id,
            evaluation_set_id=run.eval_set_id,
            evaluation_set_name=run.eval_set_name,
            knowledge_base_id=run.knowledge_base_id,
            knowledge_base_name=run.knowledge_base_name,
            status=run.status,
            rerank=run.rerank,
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
            metrics=None
            if metrics is None
            else RunMetricsResponse(
                stages=_stages(metrics.stages),
                styles={style: _stages(found) for style, found in metrics.styles.items()},
                tags={tag: _stages(found) for tag, found in metrics.tags.items()},
            ),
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


class EvaluationRunDetailResponse(EvaluationRunResponse):
    queue: RunQueueResponse | None = Field(description="대기 중인 실행이 아니면 null")
    has_document_only_evidence: bool = Field(
        description="문서만 적은 기대 근거가 섞였는지. 그런 근거는 적중률이 후하게 나온다"
    )

    @staticmethod
    def of_report(report: RunReport) -> "EvaluationRunDetailResponse":
        queue = report.queue
        return EvaluationRunDetailResponse(
            **EvaluationRunResponse.of(report.run).model_dump(),
            queue=None
            if queue is None
            else RunQueueResponse(
                waiting_ahead=queue.waiting_ahead,
                running=[
                    RunningEvaluationResponse(
                        run_id=run.id,
                        kind=EvaluationRunKind.EVALUATION,
                        evaluation_set_name=run.eval_set_name,
                        knowledge_base_name=run.knowledge_base_name,
                        progress=RunProgressResponse.of(run),
                    )
                    for run in queue.running
                ],
            ),
            has_document_only_evidence=report.has_document_only_evidence,
        )


class EvaluationRunListResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    evaluation_runs: list[EvaluationRunResponse]
