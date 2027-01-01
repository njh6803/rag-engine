"""백업 예약의 관리 API(backup-upgrade 명세 "백업 예약", "관리 API", "권한"). 모두 시스템 관리자의
쿠키 요청만 지난다(`manage_backups`. 토큰 요청은 403이다). 경로의 `v1`이 버전이다(원칙 VII).

`GET /backup-schedules`는 예약을 이름의 차례로 내고 쪽을 나누지 않는다. 예약마다 다음 실행 시각(꺼져
있으면 `null`)과 그 예약이 만든 다 된 백업의 수와 가장 최근 기록을 싣는다. 빈 값은 JSON의 `null`이고
칸은 응답에 늘 있다. 시각은 모두 UTC이고 응답의 시간대 이름으로 화면이 바꿔 보인다.

`POST /backup-schedules`는 예약을 만들고 201, `PATCH /backup-schedules/{name}`은 일정과 보관
개수만 고친다(이름은 고칠 수 없어 `name`을 보내면 422다). `POST …/enable`과 `…/disable`은 이미 그
상태여도 200이고, `DELETE …`는 예약만 지우고 204다. 그 예약이 만든 백업과 실패 기록은 건드리지
않는다. `POST /backup-schedule-previews`는 일정을 저장하지 않고 다음 실행 셋과 시간대 이름을 낸다.
"""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Path
from pydantic import BaseModel, ConfigDict, Field

from rag_engine.app.backup_schedules import BackupSchedules
from rag_engine.app.list_backup_schedules import (
    BackupOutcome,
    BackupScheduleSummary,
    LastBackup,
    list_backup_schedules,
)
from rag_engine.domain.backup_schedules import (
    DEFAULT_RETENTION,
    RETENTION_MAX,
    RETENTION_MIN,
    SCHEDULE_NAME_PATTERN,
    BackupSchedule,
)
from rag_engine.domain.ports import BackupFolder, UnitOfWork
from rag_engine.server.api_version import API_VERSION
from rag_engine.server.problems import ProblemDetails

type BackupScheduleNamePath = Annotated[
    str,
    Path(
        pattern=SCHEDULE_NAME_PATTERN,
        description=(
            "예약의 이름. 영문 소문자와 숫자와 `-`이고 첫 글자는 소문자나 숫자이며 1자에서 32자다"
        ),
    ),
]

_SCHEDULE_DESCRIPTION = (
    "일정. 분, 시, 일, 월, 요일 다섯 칸의 cron 표현식이다. 서버의 일정 시간대로 읽는다"
)
_NOT_FOUND: dict[int | str, dict[str, object]] = {
    404: {
        "model": ProblemDetails,
        "description": "그 이름의 백업 예약이 없다(`backup_schedule_not_found`)",
    }
}
_CREATE_PROBLEMS: dict[int | str, dict[str, object]] = {
    409: {
        "model": ProblemDetails,
        "description": "같은 이름의 백업 예약이 이미 있다(`backup_schedule_name_taken`)",
    }
}


class CreateBackupScheduleRequest(BaseModel):
    """예약을 만드는 본문. 이름은 `now`와 `command`를 쓰지 못하고(값을 보는 검사로 거절한다) 만든
    뒤에는 고칠 수 없다."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(
        pattern=SCHEDULE_NAME_PATTERN,
        description="예약의 이름. 설치 안에서 하나뿐이다. `now`와 `command`는 쓰지 못한다",
    )
    schedule: str = Field(description=_SCHEDULE_DESCRIPTION)
    retention: int = Field(
        default=DEFAULT_RETENTION,
        ge=RETENTION_MIN,
        le=RETENTION_MAX,
        strict=True,
        description="보관 개수. 그 예약이 만든 백업을 이만큼 남기고 더 오래된 것을 지운다",
    )
    enabled: bool = Field(default=True, strict=True, description="켜진 채 만들지")


class UpdateBackupScheduleRequest(BaseModel):
    """예약을 고치는 본문. 보낸 칸만 고친다. 이름은 받지 않는다."""

    model_config = ConfigDict(extra="forbid")

    schedule: str | None = Field(default=None, description=_SCHEDULE_DESCRIPTION)
    retention: int | None = Field(
        default=None, ge=RETENTION_MIN, le=RETENTION_MAX, strict=True, description="보관 개수"
    )


class BackupSchedulePreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schedule: str = Field(description=_SCHEDULE_DESCRIPTION)


class BackupScheduleResponse(BaseModel):
    """예약 하나. `next_run_at`은 꺼져 있으면 `null`이고, 켜져 있으면 다음 실행 시각(UTC)이다."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(description="예약의 이름")
    schedule: str = Field(description="일정(cron 표현식)")
    retention: int = Field(description="보관 개수")
    enabled: bool = Field(description="켜져 있는가")
    next_run_at: datetime | None = Field(description="다음 실행 시각(UTC). 꺼져 있으면 빈 값")

    @staticmethod
    def of(schedule: BackupSchedule) -> "BackupScheduleResponse":
        return BackupScheduleResponse(
            name=schedule.name,
            schedule=schedule.schedule,
            retention=schedule.retention,
            enabled=schedule.enabled,
            next_run_at=schedule.next_run_at,
        )


class LastBackupResponse(BaseModel):
    """그 예약의 가장 최근 기록. 다 된 백업이나 실패 기록이다."""

    model_config = ConfigDict(frozen=True)

    started_at: datetime = Field(description="그 백업을 시작한 때(UTC)")
    status: BackupOutcome = Field(description="다 됨이나 실패")

    @staticmethod
    def of(last: LastBackup) -> "LastBackupResponse":
        return LastBackupResponse(started_at=last.started_at, status=last.status)


class BackupScheduleItemResponse(BackupScheduleResponse):
    """목록의 예약 하나. 예약의 칸에 그 예약이 만든 다 된 백업의 수와 가장 최근 기록이 더해진다."""

    backup_count: int = Field(description="그 예약이 만든 다 된 백업의 수")
    last_backup: LastBackupResponse | None = Field(
        description="그 예약의 가장 최근 기록. 기록이 없으면 빈 값"
    )

    @staticmethod
    def of_summary(summary: BackupScheduleSummary) -> "BackupScheduleItemResponse":
        schedule = summary.schedule
        last = summary.last_backup
        return BackupScheduleItemResponse(
            name=schedule.name,
            schedule=schedule.schedule,
            retention=schedule.retention,
            enabled=schedule.enabled,
            next_run_at=schedule.next_run_at,
            backup_count=summary.backup_count,
            last_backup=None if last is None else LastBackupResponse.of(last),
        )


class BackupScheduleListResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    backup_schedules: list[BackupScheduleItemResponse]
    timezone: str = Field(description="서버의 일정 시간대 이름")


class BackupSchedulePreviewResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    next_runs: list[datetime] = Field(description="지금보다 뒤의 실행 시각 셋(UTC)")
    timezone: str = Field(description="일정을 읽는 시간대 이름")


def build_admin_backup_schedule_router(
    unit_of_work: UnitOfWork,
    folder: BackupFolder,
    backup_schedules: BackupSchedules,
    clock: Callable[[], datetime],
    timezone: str,
) -> APIRouter:
    router = APIRouter(prefix=f"/api/{API_VERSION}/admin")

    @router.get("/backup-schedules", operation_id="list_backup_schedules")
    async def schedules() -> BackupScheduleListResponse:
        found = await list_backup_schedules(unit_of_work, folder)
        return BackupScheduleListResponse(
            backup_schedules=[BackupScheduleItemResponse.of_summary(summary) for summary in found],
            timezone=timezone,
        )

    @router.post(
        "/backup-schedules",
        status_code=201,
        responses=_CREATE_PROBLEMS,
        operation_id="create_backup_schedule",
    )
    async def create(body: CreateBackupScheduleRequest) -> BackupScheduleResponse:
        created = await backup_schedules.create(
            name=body.name,
            schedule=body.schedule,
            retention=body.retention,
            enabled=body.enabled,
            now=clock(),
        )
        return BackupScheduleResponse.of(created)

    @router.patch(
        "/backup-schedules/{name}", responses=_NOT_FOUND, operation_id="update_backup_schedule"
    )
    async def update(
        name: BackupScheduleNamePath, body: UpdateBackupScheduleRequest
    ) -> BackupScheduleResponse:
        changed = await backup_schedules.update(
            name, schedule=body.schedule, retention=body.retention, now=clock()
        )
        return BackupScheduleResponse.of(changed)

    @router.post(
        "/backup-schedules/{name}/enable",
        responses=_NOT_FOUND,
        operation_id="enable_backup_schedule",
    )
    async def enable(name: BackupScheduleNamePath) -> BackupScheduleResponse:
        changed = await backup_schedules.enable(name, now=clock())
        return BackupScheduleResponse.of(changed)

    @router.post(
        "/backup-schedules/{name}/disable",
        responses=_NOT_FOUND,
        operation_id="disable_backup_schedule",
    )
    async def disable(name: BackupScheduleNamePath) -> BackupScheduleResponse:
        changed = await backup_schedules.disable(name, now=clock())
        return BackupScheduleResponse.of(changed)

    @router.delete(
        "/backup-schedules/{name}",
        status_code=204,
        responses=_NOT_FOUND,
        operation_id="delete_backup_schedule",
    )
    async def remove(name: BackupScheduleNamePath) -> None:
        await backup_schedules.delete(name)

    @router.post("/backup-schedule-previews", operation_id="preview_backup_schedule")
    async def preview(body: BackupSchedulePreviewRequest) -> BackupSchedulePreviewResponse:
        runs = backup_schedules.preview(body.schedule, clock())
        return BackupSchedulePreviewResponse(next_runs=runs, timezone=timezone)

    return router
