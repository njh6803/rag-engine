"""지식베이스 하나와 평가 세트 하나의 응답에 함께 싣는, 삭제 확인 창의 칸(eval-screen 티켓 09,
명세 "관리 API"). 평가 실행의 응답도 진행과 갈래의 모델을 여기서 가져다 쓴다."""

from collections.abc import Mapping
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from rag_engine.domain.evaluation_judgments import JudgmentTally
from rag_engine.domain.evaluation_runs import DeletionImpact, EvaluationRun, RunStatus
from rag_engine.server.admin_models import UtcTime


class EvaluationRunKind(StrEnum):
    """대기 중이거나 도는 것의 갈래."""

    EVALUATION = "evaluation"
    JUDGMENT = "judgment"

    @staticmethod
    def of(run: EvaluationRun) -> "EvaluationRunKind":
        """판정이 아직 끝나지 않은 실행은 판정이고 그 밖에는 평가다."""
        if run.judgment.active:
            return EvaluationRunKind.JUDGMENT
        return EvaluationRunKind.EVALUATION


class RunProgressResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    measured: int = Field(description="결과를 저장한 질의의 수. 판정이면 판정값이 선 조각의 수")
    total: int = Field(description="실행이 잴 질의의 수. 판정이면 판정할 조각의 수")

    @staticmethod
    def of(run: EvaluationRun) -> "RunProgressResponse":
        """평가의 진행."""
        return RunProgressResponse(measured=run.measured_count, total=run.query_count)

    @staticmethod
    def of_current(
        run: EvaluationRun, judgments: Mapping[UUID, JudgmentTally]
    ) -> "RunProgressResponse":
        """지금 도는 것의 진행. 판정이 아직 끝나지 않은 실행은 `judgments`에 든 판정의 진행이고 그
        밖에는 평가의 진행이다."""
        if not run.judgment.active:
            return RunProgressResponse.of(run)
        tally = judgments.get(run.id, JudgmentTally())
        return RunProgressResponse(measured=tally.judged, total=tally.total)


class EvaluationRunsToDeleteResponse(BaseModel):
    """함께 삭제되는 평가 실행."""

    model_config = ConfigDict(frozen=True)

    count: int = Field(description="함께 삭제되는 평가 실행의 수")
    baseline_count: int = Field(description="그 가운데 기준 실행의 수")
    baseline_started_at: UtcTime | None = Field(
        description="기준 실행이 하나뿐일 때 그 실행을 시작한 때(UTC)"
    )


class EvaluationSchedulesToDeleteResponse(BaseModel):
    """함께 삭제되는 평가 일정."""

    model_config = ConfigDict(frozen=True)

    count: int = Field(description="함께 삭제되는 일정의 수")
    schedule: str | None = Field(description="일정이 하나뿐일 때 그 cron 표현식")


class EvaluationBlockerResponse(BaseModel):
    """삭제를 막는 실행 하나. 끝나거나 실패해야 삭제할 수 있다."""

    model_config = ConfigDict(frozen=True)

    run_id: UUID
    kind: EvaluationRunKind
    evaluation_set_name: str | None = Field(description="시작할 때의 평가 세트 이름")
    status: RunStatus
    started_at: UtcTime | None
    progress: RunProgressResponse


class DeletionImpactFields(BaseModel):
    """지식베이스 하나와 평가 세트 하나의 응답에 함께 싣는, 삭제 확인 창의 칸."""

    model_config = ConfigDict(frozen=True)

    evaluation_runs_to_delete: EvaluationRunsToDeleteResponse
    evaluation_schedules_to_delete: EvaluationSchedulesToDeleteResponse
    evaluation_blockers: list[EvaluationBlockerResponse] = Field(
        description="삭제를 막는 실행. 있으면 삭제를 `evaluation_in_progress`(409)로 거절한다"
    )

    @staticmethod
    def of_impact(impact: DeletionImpact) -> "DeletionImpactFields":
        return DeletionImpactFields(
            evaluation_runs_to_delete=EvaluationRunsToDeleteResponse(
                count=impact.run_count,
                baseline_count=impact.baseline_count,
                baseline_started_at=impact.baseline_started_at,
            ),
            evaluation_schedules_to_delete=EvaluationSchedulesToDeleteResponse(
                count=impact.schedule_count, schedule=impact.schedule_cron
            ),
            evaluation_blockers=[
                EvaluationBlockerResponse(
                    run_id=run.id,
                    kind=EvaluationRunKind.of(run),
                    evaluation_set_name=run.eval_set_name,
                    status=run.status,
                    started_at=run.started_at,
                    progress=RunProgressResponse.of_current(run, impact.judgment_tallies),
                )
                for run in impact.blocking
            ],
        )
