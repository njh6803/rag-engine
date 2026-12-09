"""백업의 관리 API(backup-upgrade 명세 "관리 API", "권한", 스토리 16, 17, 19~23, 36, 37). 모두
시스템 관리자의 쿠키 요청만 지난다(`manage_backups`. 토큰 요청은 403이다). 경로의 `v1`이
버전이다(원칙 VII).

`GET /backups`는 백업 폴더의 세 꼴(다 된 백업, 만드는 중인 파일, 실패 기록)과 파일이 아직 없는 백업
작업을 최근 것부터 한 목록으로 낸다. 빈 값은 JSON의 `null`이고 칸은 응답에 늘 있다. `limit`과
`after`(마지막으로 본 줄의 이름)로 쪽을 나눈다. 파일이 아직 없는 작업의 줄은 `after` 없이 청한 첫
쪽 맨 앞에만 들고 `limit`에 세지 않는다. 답하기 전에 기한이 지난 도는 백업 작업을 닫고 남은
`.partial`을 치우는데, 그 일이 실패해도 목록 요청은 실패하지 않는다.

`POST /backups`('지금 백업')는 대기 중인 백업 작업을 넣고 202와 작업의 ID를 낸다. 만드는 일은
작업자가 그 작업을 꺼내 한다. 넣기 전에 기한이 지난 도는 백업 작업을 닫고 남은 `.partial`을 치우는데
그 일이 실패해도 요청은 실패하지 않는다. 대기 중이거나 도는 백업 작업이 있으면 409
`backup_in_progress`다.

`GET /backup-status`는 백업 경고(마지막 백업 실패, 예약한 때에 시작되지 않음, 켜진 예약 없음)와
서버의 일정 시간대를 낸다. 대시보드 응답의 `backup` 칸과 같은 모양이고, 디스크의 자리 두 칸은 이
경로에서만 값이 찬다. 답하기 전에 기한이 지난 도는 백업 작업을 닫고 남은 `.partial`을 치우는데, 그
일이 실패해도 요청은 실패하지 않는다.

`DELETE /backups/{name}`은 다 된 백업이나 실패 기록을 지우고 204를 낸다. 같은 이름의 다 된 백업과
실패 기록이 함께 있으면 둘 다 지운다. 이름이 다 된 백업의 꼴(`pattern`)에 맞지 않으면 파일 시스템에
닿기 전에 422, 그 이름의 백업이 없으면 404 `backup_not_found`, 만드는 중인 백업이면 409
`backup_in_progress`다.
"""

import logging
from collections.abc import Callable
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, Field

from rag_engine.adapters.backup_closing import close_and_log
from rag_engine.app.backup_warnings import read_backup_warnings
from rag_engine.app.close_interrupted_backups import BackupClosingDeps
from rag_engine.app.delete_backup import delete_backup
from rag_engine.app.list_backups import BackupListing, BackupRow, BackupStatus, list_backups
from rag_engine.app.request_backup import request_backup_now
from rag_engine.domain.backups import (
    BACKUP_NAME_PATTERN,
    BackupStem,
    BackupTrigger,
    job_error_code,
    parse_backup_name,
)
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.ports import BackupFolder, UnitOfWork
from rag_engine.server.admin_api import DEFAULT_LIMIT, Limit
from rag_engine.server.api_version import API_VERSION
from rag_engine.server.backup_status_models import BackupStatusResponse
from rag_engine.server.problems import ProblemDetails
from rag_engine.server.request_context import request_id_of

logger = logging.getLogger(__name__)

type BackupNameAfter = Annotated[
    str | None,
    Query(
        pattern=BACKUP_NAME_PATTERN,
        description="마지막으로 본 줄의 이름. 그 다음부터 낸다. 다 된 백업의 이름 꼴이어야 한다",
    ),
]
type BackupNamePath = Annotated[
    str,
    Path(
        pattern=BACKUP_NAME_PATTERN,
        description="지울 백업의 이름. 다 된 백업의 이름 꼴(`<줄기>.backup`)이어야 한다",
    ),
]

_CREATE_PROBLEMS: dict[int | str, dict[str, object]] = {
    409: {
        "model": ProblemDetails,
        "description": "대기 중이거나 도는 백업이 이미 있다(`backup_in_progress`)",
    },
}
_DELETE_PROBLEMS: dict[int | str, dict[str, object]] = {
    404: {
        "model": ProblemDetails,
        "description": "그 이름의 다 된 백업이나 실패 기록이 없다(`backup_not_found`)",
    },
    409: {
        "model": ProblemDetails,
        "description": "만드는 중인 백업이다(`backup_in_progress`)",
    },
}


class BackupRequestedResponse(BaseModel):
    """'지금 백업' 요청의 응답(202). 백업은 뒤에서 작업자가 만든다."""

    model_config = ConfigDict(frozen=True)

    job_id: UUID = Field(description="대기열에 넣은 백업 작업의 식별자")


class BackupFailureResponse(BaseModel):
    """실패한 백업의 까닭. 자리가 모자라 실패했고 필요한 자리를 알 때만 두 수가 있다."""

    model_config = ConfigDict(frozen=True)

    code: ErrorCode = Field(description="실패 코드")
    required_bytes: int | None = Field(description="필요한 자리(바이트). 모르면 빈 값")
    free_bytes: int | None = Field(description="그때 남은 자리(바이트). 모르면 빈 값")


class BackupResponse(BaseModel):
    """백업 목록의 줄 하나. `name`과 `started_at`은 파일이 아직 없고 줄기도 정해지지 않은 백업
    작업의 줄에서만 비어 있다."""

    model_config = ConfigDict(frozen=True)

    name: str | None = Field(description="백업의 이름(`<줄기>.backup`)")
    status: BackupStatus = Field(description="다 됨, 실패, 백업 중")
    started_at: datetime | None = Field(description="백업을 시작한 때(UTC)")
    trigger: BackupTrigger = Field(description="생성 방법. 예약, '지금 백업', 명령")
    schedule_name: str | None = Field(description="예약이 만든 백업이면 그 예약의 이름")
    size_bytes: int | None = Field(description="다 된 것과 만드는 중인 것의 파일 크기(바이트)")
    failure: BackupFailureResponse | None = Field(description="실패한 백업의 까닭")

    @staticmethod
    def of(row: BackupRow) -> "BackupResponse":
        failure = row.failure
        return BackupResponse(
            name=row.name,
            status=row.status,
            started_at=row.started_at,
            trigger=row.trigger,
            schedule_name=row.schedule_name,
            size_bytes=row.size_bytes,
            failure=None
            if failure is None
            else BackupFailureResponse(
                code=job_error_code(failure.code),
                required_bytes=failure.required_bytes,
                free_bytes=failure.free_bytes,
            ),
        )


class BackupListResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    backups: list[BackupResponse]
    total_count: int = Field(description="줄 전체의 수. 파일이 아직 없는 작업의 줄도 센다")
    total_bytes: int = Field(description="다 된 백업과 만드는 중인 파일의 크기 합(바이트)")
    free_bytes: int = Field(description="백업 볼륨이 든 디스크에 남은 자리(바이트)")
    timezone: str = Field(description="서버의 일정 시간대 이름")

    @staticmethod
    def of(listing: BackupListing, timezone: str) -> "BackupListResponse":
        return BackupListResponse(
            backups=[BackupResponse.of(row) for row in listing.rows],
            total_count=listing.total_count,
            total_bytes=listing.total_bytes,
            free_bytes=listing.free_bytes,
            timezone=timezone,
        )


def _stem_of(name: str, loc: tuple[str, str]) -> BackupStem:
    """이름 꼴은 경로 인자와 질의에 건 `pattern`이 가린다. 이름의 시각이 없는 날짜이면(꼴은 맞다)
    여기서 같은 422로 거절한다."""
    stem = parse_backup_name(name)
    if stem is None:
        raise RequestValidationError(
            [{"type": "string_pattern_mismatch", "loc": loc, "msg": "백업 이름의 꼴이 아니다"}]
        )
    return stem


def build_admin_backup_router(
    unit_of_work: UnitOfWork,
    folder: BackupFolder,
    backup_closing: BackupClosingDeps,
    clock: Callable[[], datetime],
    timezone: str,
) -> APIRouter:
    router = APIRouter(prefix=f"/api/{API_VERSION}/admin")

    @router.get("/backups", operation_id="list_backups")
    async def backups(
        limit: Limit = DEFAULT_LIMIT, after: BackupNameAfter = None
    ) -> BackupListResponse:
        await close_and_log(logger, unit_of_work, backup_closing, clock())
        after_stem = None if after is None else _stem_of(after, ("query", "after"))
        listing = await list_backups(unit_of_work, folder, limit=limit, after=after_stem)
        return BackupListResponse.of(listing, timezone)

    @router.get("/backup-status", operation_id="get_backup_status")
    async def backup_status() -> BackupStatusResponse:
        now = clock()
        await close_and_log(logger, unit_of_work, backup_closing, now)
        warnings = await read_backup_warnings(unit_of_work, folder, now)
        return BackupStatusResponse.of(warnings, timezone)

    @router.post(
        "/backups",
        status_code=202,
        responses=_CREATE_PROBLEMS,
        operation_id="create_backup",
    )
    async def create(request: Request) -> BackupRequestedResponse:
        """백업 작업을 대기열에 넣는다. 만드는 일은 작업자가 한다. 넣기 전에 기한이 지난 도는 백업
        작업을 닫고 남은 `.partial`을 치우되, 그 일이 실패해도 요청은 실패하지 않는다."""
        now = clock()
        await close_and_log(logger, unit_of_work, backup_closing, now)
        job = await request_backup_now(
            unit_of_work, request_id=request_id_of(request.scope), now=now
        )
        return BackupRequestedResponse(job_id=job.id)

    @router.delete(
        "/backups/{name}",
        status_code=204,
        responses=_DELETE_PROBLEMS,
        operation_id="delete_backup",
    )
    async def remove(name: BackupNamePath) -> None:
        await delete_backup(unit_of_work, folder, _stem_of(name, ("path", "name")))

    return router
