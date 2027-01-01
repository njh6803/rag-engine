"""평가의 "확인 필요" 항목의 관리 API 응답 모델(eval-screen 티켓 19, 명세 "떨어짐과 실패의 표시").
목록 경로와 대시보드의 응답이 함께 쓴다."""

from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from rag_engine.app.evaluation_attention import AttentionItem, Drop, Failure, MetricValues
from rag_engine.domain.errors import ErrorCode
from rag_engine.server.admin_evaluation_deletion_models import RunProgressResponse
from rag_engine.server.admin_models import UtcTime


class EvaluationAttentionKind(StrEnum):
    DROP = "drop"
    FAILURE = "failure"


class EvaluationAttentionValuesResponse(BaseModel):
    """지표 하나의 두 값. 두 실행에 함께 든 질의만으로 낸 것이다."""

    model_config = ConfigDict(frozen=True)

    baseline: float = Field(description="기준 실행의 값")
    current: float = Field(description="일정으로 돈 이번 실행의 값")

    @staticmethod
    def of(values: MetricValues) -> "EvaluationAttentionValuesResponse":
        return EvaluationAttentionValuesResponse(baseline=values.baseline, current=values.current)


class EvaluationDropResponse(BaseModel):
    """떨어짐의 값."""

    model_config = ConfigDict(frozen=True)

    baseline_run_id: UUID
    stage: str = Field(
        description="견준 단계. 두 실행이 모두 리랭크까지 쟀으면 `rerank`, 아니면 `fused`"
    )
    hit_at_5: EvaluationAttentionValuesResponse
    mrr: EvaluationAttentionValuesResponse
    drop_threshold: float = Field(description="그 일정의 알리는 하락 폭")

    @staticmethod
    def of(drop: Drop) -> "EvaluationDropResponse":
        return EvaluationDropResponse(
            baseline_run_id=drop.baseline_run_id,
            stage=drop.stage,
            hit_at_5=EvaluationAttentionValuesResponse.of(drop.hit_at_5),
            mrr=EvaluationAttentionValuesResponse.of(drop.mrr),
            drop_threshold=float(drop.threshold),
        )


class EvaluationFailureResponse(BaseModel):
    """실패의 값."""

    model_config = ConfigDict(frozen=True)

    code: ErrorCode = Field(description="실패한 까닭")
    progress: RunProgressResponse = Field(
        description="몇 건에서 멈췄는지. 시작 확인에 걸린 회차는 둘 다 0이다"
    )


class EvaluationAttentionResponse(BaseModel):
    """ "확인 필요" 한 줄. 일정으로 돈 평가가 떨어졌거나 실패했다. `kind`에 맞는 칸(`drop`이나
    `failure`) 하나만 값이 있다."""

    model_config = ConfigDict(frozen=True)

    kind: EvaluationAttentionKind
    evaluation_set_id: UUID
    evaluation_set_name: str = Field(description="지금의 평가 세트 이름")
    knowledge_base_id: UUID
    knowledge_base_name: str = Field(description="지금의 지식베이스 이름")
    run_id: UUID = Field(description="표시의 근거가 된 회차의 실행")
    requested_at: UtcTime = Field(description="회차를 넣은 때(UTC)")
    started_at: UtcTime | None = Field(description="작업자가 돌기 시작한 때(UTC)")
    finished_at: UtcTime = Field(description="끝난 때(UTC)")
    drop: EvaluationDropResponse | None = Field(description="떨어짐의 값. 실패면 null")
    failure: EvaluationFailureResponse | None = Field(description="실패의 값. 떨어짐이면 null")

    @staticmethod
    def of(item: AttentionItem) -> "EvaluationAttentionResponse":
        run = item.run
        drop: EvaluationDropResponse | None = None
        failure: EvaluationFailureResponse | None = None
        match item.finding:
            case Drop() as found:
                kind = EvaluationAttentionKind.DROP
                drop = EvaluationDropResponse.of(found)
            case Failure(code=code):
                kind = EvaluationAttentionKind.FAILURE
                failure = EvaluationFailureResponse(code=code, progress=RunProgressResponse.of(run))
        return EvaluationAttentionResponse(
            kind=kind,
            evaluation_set_id=item.pair.eval_set_id,
            evaluation_set_name=item.pair.eval_set_name,
            knowledge_base_id=item.pair.knowledge_base_id,
            knowledge_base_name=item.pair.knowledge_base_name,
            run_id=run.id,
            requested_at=run.requested_at,
            started_at=run.started_at,
            finished_at=item.finished_at,
            drop=drop,
            failure=failure,
        )


class EvaluationAttentionListResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    evaluation_attention: list[EvaluationAttentionResponse] = Field(
        description="최근에 끝난 실행의 것부터. 없으면 빈 목록"
    )
