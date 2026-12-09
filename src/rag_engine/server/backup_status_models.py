"""백업 경고의 응답 모양(backup-upgrade 명세 "백업 경고").

백업 상태 경로(`GET /api/v1/admin/backup-status`, 시스템 관리자만)와 대시보드 응답의 `backup` 칸이
같은 모양을 쓴다. 칸은 응답에 늘 있고 값이 없으면 JSON의 `null`이다. 대시보드는 시스템 관리자가 아닌
운영자도 읽으므로, 대시보드 쪽 경고는 디스크의 자리(`required_bytes`, `free_bytes`)를 빈 값으로
낸다. 경고에는 처음부터 파일 이름이 없다.
"""

from dataclasses import replace
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from rag_engine.app.backup_warnings import BackupWarning, WarningKind
from rag_engine.domain.errors import ErrorCode


class BackupWarningResponse(BaseModel):
    """백업 경고 하나. `kind`에 따라 값이 있는 칸이 다르다."""

    model_config = ConfigDict(frozen=True)

    kind: WarningKind = Field(
        description="경고의 종류. 마지막 백업 실패, 예약한 때에 시작되지 않음, 켜진 예약 없음"
    )
    schedule_name: str | None = Field(
        description="경고가 가리키는 예약의 이름. 켜진 예약 없음에서는 빈 값"
    )
    at: datetime | None = Field(
        description="실패한 백업을 시작한 때나 밀린 때(UTC). 켜진 예약 없음에서는 빈 값"
    )
    code: ErrorCode | None = Field(description="실패 코드. 마지막 백업 실패에만 있다")
    required_bytes: int | None = Field(
        description="필요한 자리(바이트). 백업 상태 경로에서 필요한 자리를 알 때만 값이 찬다. "
        "대시보드 응답에서는 늘 빈 값"
    )
    free_bytes: int | None = Field(
        description="그때 남은 자리(바이트). 백업 상태 경로에서 필요한 자리를 알 때만 값이 찬다. "
        "대시보드 응답에서는 늘 빈 값"
    )
    more: int | None = Field(description="더 밀린 예약의 수. 예약한 때에 시작되지 않음에만 있다")

    @staticmethod
    def of(warning: BackupWarning) -> "BackupWarningResponse":
        return BackupWarningResponse(
            kind=warning.kind,
            schedule_name=warning.schedule_name,
            at=warning.at,
            code=warning.code,
            required_bytes=warning.required_bytes,
            free_bytes=warning.free_bytes,
            more=warning.more,
        )

    @staticmethod
    def without_sizes(warning: BackupWarning) -> "BackupWarningResponse":
        """디스크의 자리 두 칸을 빈 값으로 낸다. 대시보드 응답이 쓴다."""
        return BackupWarningResponse.of(replace(warning, required_bytes=None, free_bytes=None))


class BackupStatusResponse(BaseModel):
    """백업 경고의 목록과 서버의 일정 시간대 이름. 경고가 없으면 목록이 비어 있다."""

    model_config = ConfigDict(frozen=True)

    warnings: list[BackupWarningResponse]
    timezone: str = Field(description="서버의 일정 시간대 이름")

    @staticmethod
    def of(warnings: list[BackupWarning], timezone: str) -> "BackupStatusResponse":
        return BackupStatusResponse(
            warnings=[BackupWarningResponse.of(warning) for warning in warnings],
            timezone=timezone,
        )

    @staticmethod
    def without_sizes(warnings: list[BackupWarning], timezone: str) -> "BackupStatusResponse":
        """경고마다 디스크의 자리 두 칸을 빈 값으로 낸다. 대시보드 응답이 쓴다."""
        return BackupStatusResponse(
            warnings=[BackupWarningResponse.without_sizes(warning) for warning in warnings],
            timezone=timezone,
        )
