"""평가 일정의 관리 API(eval-screen 티켓 18, 명세 "관리 API", "일정과 알림"). 관리자, 시스템 관리자,
관리 토큰이 부른다(`operate`). 평가는 MCP로 열지 않는다.

`POST /evaluation-schedules`는 켜진 일정을 만들고 201, `PATCH /evaluation-schedules/{schedule_id}`는
보낸 칸만 고치고(평가 세트와 지식베이스는 받지 않는다), `DELETE …`는 일정만 지우고 204다. 그
일정으로 돈 실행은 남는다. `POST /evaluation-schedules/preview`는 저장하지 않고 다음 실행 셋과
시간대 이름을 낸다. 일정은 짝의 목록과 짝 하나의 응답에도 실린다.
"""

from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter
from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from rag_engine.app.evaluation_runs import Rerank
from rag_engine.app.evaluation_schedules import EvaluationSchedules, Switch
from rag_engine.domain.evaluation_schedules import DEFAULT_DROP_THRESHOLD
from rag_engine.server.admin_evaluation_schedule_models import EvaluationScheduleResponse
from rag_engine.server.admin_models import UtcTime
from rag_engine.server.api_version import API_VERSION
from rag_engine.server.problems import ProblemDetails

_DECIMAL_PLACES = 3

_NOT_FOUND: dict[int | str, dict[str, object]] = {
    404: {
        "model": ProblemDetails,
        "description": "그런 평가 일정이 없다(`evaluation_schedule_not_found`)",
    }
}
_CREATE_PROBLEMS: dict[int | str, dict[str, object]] = {
    404: {
        "model": ProblemDetails,
        "description": "그런 평가 세트(`evaluation_set_not_found`)나 지식베이스"
        "(`knowledge_base_not_found`)가 없다",
    },
    409: {
        "model": ProblemDetails,
        "description": "그 평가 세트와 지식베이스에 일정이 이미 있다"
        "(`evaluation_schedule_exists`). 판정을 켤 때는 지식베이스가 LLM으로 내보내기를 허용하지 "
        "않거나"
        "(`llm_export_not_allowed`) 판정기가 설정되어 있지 않다(`judge_not_configured`)",
    },
}
_UPDATE_PROBLEMS: dict[int | str, dict[str, object]] = {
    **_NOT_FOUND,
    409: {
        "model": ProblemDetails,
        "description": "판정을 새로 켜는데 지식베이스가 LLM으로 내보내기를 허용하지 않거나"
        "(`llm_export_not_allowed`) 판정기가 설정되어 있지 않다(`judge_not_configured`)",
    },
}


def _three_places(value: float) -> float:
    exponent = Decimal(repr(value)).as_tuple().exponent
    if not isinstance(exponent, int) or exponent < -_DECIMAL_PLACES:
        raise ValueError("소수 셋째 자리까지만 적을 수 있다")
    return value


type DropThreshold = Annotated[float, Field(gt=0, le=1, strict=True), AfterValidator(_three_places)]

_SCHEDULE_DESCRIPTION = (
    "일정. 분, 시, 일, 월, 요일 다섯 칸의 cron 표현식이다. 서버의 일정 시간대로 읽는다"
)
_RERANK_DESCRIPTION = "회차가 리랭크 뒤까지 잴지"
_JUDGE_DESCRIPTION = "회차의 평가가 끝나면 LLM으로 관련성을 판정할지"
_THRESHOLD_DESCRIPTION = (
    "알리는 하락 폭. 적중률@5나 MRR이 기준 실행보다 얼마나 내려간 것을 떨어짐으로 볼지다. 0보다 "
    "크고 1 이하이며 소수 셋째 자리까지다"
)


class CreateEvaluationScheduleRequest(BaseModel):
    """일정을 만드는 본문. 만든 일정은 켜진 채로 시작한다."""

    model_config = ConfigDict(extra="forbid")

    evaluation_set_id: UUID = Field(description="회차가 잴 평가 세트")
    knowledge_base_id: UUID = Field(description="회차가 잴 지식베이스")
    schedule: str = Field(description=_SCHEDULE_DESCRIPTION)
    rerank: bool | None = Field(
        default=None,
        strict=True,
        description="회차가 리랭크 뒤까지 잴지. 적지 않으면 만들 때의 지식베이스의 리랭커 사용 "
        "설정을 따른다",
    )
    drop_threshold: DropThreshold = Field(
        default=float(DEFAULT_DROP_THRESHOLD), description=_THRESHOLD_DESCRIPTION
    )
    judge: bool = Field(default=False, strict=True, description=_JUDGE_DESCRIPTION)

    def rerank_choice(self) -> Rerank:
        if self.rerank is None:
            return Rerank.SETTING
        return Rerank.ON if self.rerank else Rerank.OFF


class UpdateEvaluationScheduleRequest(BaseModel):
    """일정을 고치는 본문. 보낸 칸만 고친다. 평가 세트와 지식베이스는 받지 않는다."""

    model_config = ConfigDict(extra="forbid")

    schedule: str | None = Field(default=None, description=_SCHEDULE_DESCRIPTION)
    rerank: bool | None = Field(default=None, strict=True, description=_RERANK_DESCRIPTION)
    drop_threshold: DropThreshold | None = Field(default=None, description=_THRESHOLD_DESCRIPTION)
    enabled: bool | None = Field(
        default=None, strict=True, description="켜거나 끈다. 끄면 다음 실행 시각이 빈다"
    )
    judge: bool | None = Field(default=None, strict=True, description=_JUDGE_DESCRIPTION)


class EvaluationSchedulePreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schedule: str = Field(description=_SCHEDULE_DESCRIPTION)


class EvaluationSchedulePreviewResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    next_runs: list[UtcTime] = Field(description="지금보다 뒤의 실행 시각 셋(UTC)")
    timezone: str = Field(description="일정을 읽는 시간대 이름")


def build_admin_evaluation_schedule_router(
    schedules: EvaluationSchedules, clock: Callable[[], datetime], timezone: str
) -> APIRouter:
    router = APIRouter(prefix=f"/api/{API_VERSION}/admin")

    @router.post(
        "/evaluation-schedules",
        status_code=201,
        responses=_CREATE_PROBLEMS,
        operation_id="create_evaluation_schedule",
    )
    async def create(body: CreateEvaluationScheduleRequest) -> EvaluationScheduleResponse:
        created = await schedules.create(
            body.evaluation_set_id,
            body.knowledge_base_id,
            schedule=body.schedule,
            rerank=body.rerank_choice(),
            drop_threshold=Decimal(repr(body.drop_threshold)),
            now=clock(),
            judge=Switch.ON if body.judge else Switch.OFF,
        )
        return EvaluationScheduleResponse.of(created)

    @router.patch(
        "/evaluation-schedules/{schedule_id}",
        responses=_UPDATE_PROBLEMS,
        operation_id="update_evaluation_schedule",
    )
    async def update(
        schedule_id: UUID, body: UpdateEvaluationScheduleRequest
    ) -> EvaluationScheduleResponse:
        changed = await schedules.update(
            schedule_id,
            schedule=body.schedule,
            rerank=Switch.of(body.rerank),
            drop_threshold=None
            if body.drop_threshold is None
            else Decimal(repr(body.drop_threshold)),
            enabled=Switch.of(body.enabled),
            judge=Switch.of(body.judge),
            now=clock(),
        )
        return EvaluationScheduleResponse.of(changed)

    @router.delete(
        "/evaluation-schedules/{schedule_id}",
        status_code=204,
        responses=_NOT_FOUND,
        operation_id="delete_evaluation_schedule",
    )
    async def remove(schedule_id: UUID) -> None:
        await schedules.delete(schedule_id)

    @router.post("/evaluation-schedules/preview", operation_id="preview_evaluation_schedule")
    async def preview(
        body: EvaluationSchedulePreviewRequest,
    ) -> EvaluationSchedulePreviewResponse:
        runs = schedules.preview(body.schedule, clock())
        return EvaluationSchedulePreviewResponse(next_runs=runs, timezone=timezone)

    return router
