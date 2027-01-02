"""평가 일정의 관리 API 응답 모델(eval-screen 티켓 18, 명세 "관리 API"). 일정의 경로와 짝의 응답이
함께 쓴다."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from rag_engine.domain.evaluation_schedules import EvaluationSchedule
from rag_engine.server.admin_models import UtcTime


class EvaluationScheduleResponse(BaseModel):
    """평가 일정 하나. `next_run_at`은 꺼져 있으면 `null`이다."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    evaluation_set_id: UUID
    knowledge_base_id: UUID
    schedule: str = Field(description="일정(cron 표현식)")
    rerank: bool = Field(description="회차가 리랭크 뒤까지 잴지")
    judge: bool = Field(description="회차의 평가가 끝나면 LLM으로 관련성을 판정할지")
    enabled: bool = Field(description="켜져 있는가")
    next_run_at: UtcTime | None = Field(description="다음 실행 시각(UTC). 꺼져 있으면 빈 값")
    drop_threshold: float = Field(description="알리는 하락 폭")

    @staticmethod
    def of(schedule: EvaluationSchedule) -> "EvaluationScheduleResponse":
        return EvaluationScheduleResponse(
            id=schedule.id,
            evaluation_set_id=schedule.eval_set_id,
            knowledge_base_id=schedule.knowledge_base_id,
            schedule=schedule.schedule,
            rerank=schedule.rerank,
            judge=schedule.judge,
            enabled=schedule.enabled,
            next_run_at=schedule.next_run_at,
            drop_threshold=float(schedule.drop_threshold),
        )
