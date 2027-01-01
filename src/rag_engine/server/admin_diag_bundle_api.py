"""진단 묶음의 관리 API(diag-bundle 명세 "관리 API", "묶음 폴더와 묶음의 생애", "묶음 폴더가 없거나
쓸 수 없을 때", "권한", "오류 코드와 로그", 스토리 3, 12, 13, 16, 22, 23, 25, 31). 경로의 `v1`이
버전이다(원칙 VII). 모두 시스템 관리자의 쿠키 요청만 지난다(`manage_system`. 토큰 요청은 403이다).

네 경로 모두 요청을 받을 때마다 묶음 폴더를 본다. 폴더가 없거나 쓸 수 없으면(읽을 수만 있는 폴더도)
503 `diagnostic_folder_unavailable`이다. 이름 인자는 폴더를 보기 전에 묶음 이름의 꼴로 거른다.

`GET /diagnostic-bundles`는 묶음 목록(명령으로 만든 묶음도 함께)과 남길 개수, 서버의 일정 시간대,
가장 최근 묶음의 점검 결과(`latest`)를 낸다. 가장 최근 묶음을 읽지 못하면 그 `checks`만 `null`이다.
`details`와 사실 칸은 내지 않는다. 내려받은 파일로 본다.

`POST /diagnostic-bundles`는 본문 없이 요청을 받은 서버가 그 자리에서(작업 대기열을 거치지 않는다.
작업자가 뜨지 않은 설치에서도 된다) 점검해 묶음을 만들고 201로 새 묶음의 이름과 점검 결과를 낸다.
점검에 문제가 있어도 묶음을 썼으면 201이다. 앞선 생성이 서버 프로세스 안에서 아직 돌면 409
`diagnostic_bundle_in_progress`이고, 폴더 확인을 지난 뒤 쓰기가 실패하면 503
`diagnostic_bundle_write_failed`이다. 점검 전체의 한도는 20초다(묶음을 쓰는 일은 그 한도 밖이다).

`GET /diagnostic-bundles/{name}`은 파일을 끝까지 읽은 뒤 그 바이트를 그대로 내려받게 한다. 없으면
404 `diagnostic_bundle_not_found`이다. `DELETE`는 지우고 204이며 없으면 404다. 이름의 꼴이 틀리면
폴더를 보기 전에 422다.
"""

import logging
import time
from datetime import datetime
from typing import Annotated, Final

from fastapi import APIRouter, Path, Response
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict, Field

from rag_engine.adapters.diag_bundle_log import log_created, log_write_failed
from rag_engine.app.create_diag_bundle import (
    CreateDiagBundleDeps,
    DiagBundleCreated,
    create_diag_bundle,
)
from rag_engine.app.manage_diag_bundles import (
    CreationGate,
    DiagBundleListing,
    delete_diag_bundle,
    ensure_folder_writable,
    list_diag_bundles,
    read_diag_bundle,
)
from rag_engine.domain.diag_bundle_reading import ReadCheck
from rag_engine.domain.diag_bundles import (
    DIAG_BUNDLE_NAME_PATTERN,
    KEPT_BUNDLE_COUNT,
    DiagBundleName,
    DiagBundleVia,
    DiagFolderError,
    parse_diag_bundle_name,
)
from rag_engine.domain.diag_checks import CheckResult, CheckStatus
from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.ports import DiagBundleFolder
from rag_engine.server.api_version import API_VERSION
from rag_engine.server.problems import ProblemDetails

logger = logging.getLogger(__name__)

JSON_CONTENT_TYPE: Final = "application/json"

type BundleNamePath = Annotated[
    str,
    Path(
        pattern=DIAG_BUNDLE_NAME_PATTERN,
        description=(
            "진단 묶음 파일의 이름. `rag-engine-diag-<YYYYMMDDTHHMMSSZ>-<screen|command>.json`"
            " 꼴이어야 한다"
        ),
    ),
]

_FOLDER_UNAVAILABLE: dict[int | str, dict[str, object]] = {
    503: {
        "model": ProblemDetails,
        "description": "묶음 폴더가 없거나 쓸 수 없다(`diagnostic_folder_unavailable`)",
    },
}
_CREATE_PROBLEMS: dict[int | str, dict[str, object]] = {
    409: {
        "model": ProblemDetails,
        "description": (
            "앞선 생성이 이 서버 프로세스 안에서 아직 돈다(`diagnostic_bundle_in_progress`)"
        ),
    },
    503: {
        "model": ProblemDetails,
        "description": (
            "묶음 폴더가 없거나 쓸 수 없다(`diagnostic_folder_unavailable`)거나 폴더를 확인한 뒤"
            " 묶음을 쓰지 못했다(`diagnostic_bundle_write_failed`)"
        ),
    },
}
_DOWNLOAD_PROBLEMS: dict[int | str, dict[str, object]] = {
    200: {
        "description": (
            "묶음 파일의 바이트 그대로다. `attachment`이고 `nosniff`이며 캐시하지 않는다"
        ),
        "content": {JSON_CONTENT_TYPE: {"schema": {"type": "string", "format": "binary"}}},
    },
    404: {
        "model": ProblemDetails,
        "description": "그 이름의 묶음이 없다(`diagnostic_bundle_not_found`)",
    },
    503: _FOLDER_UNAVAILABLE[503],
}
_DELETE_PROBLEMS: dict[int | str, dict[str, object]] = {
    404: {
        "model": ProblemDetails,
        "description": "그 이름의 묶음이 없다(`diagnostic_bundle_not_found`)",
    },
    503: _FOLDER_UNAVAILABLE[503],
}


class DiagnosticCheckResponse(BaseModel):
    """점검 하나의 결과. `details`와 사실 칸은 싣지 않는다."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(description="점검의 이름")
    status: CheckStatus = Field(description="정상, 문제, 확인 못 함, 쓰지 않음")
    code: str = Field(description="결과 코드. 모르는 코드도 그대로 보인다")
    message: str = Field(description="원인 문장")

    @staticmethod
    def of_result(check: CheckResult) -> "DiagnosticCheckResponse":
        return DiagnosticCheckResponse(
            name=check.name.value, status=check.status, code=check.code.value, message=check.message
        )

    @staticmethod
    def of_read(check: ReadCheck) -> "DiagnosticCheckResponse":
        return DiagnosticCheckResponse(
            name=check.name, status=check.status, code=check.code, message=check.message
        )


class DiagnosticBundleResponse(BaseModel):
    """목록의 묶음 하나. 시각과 만든 길은 파일 이름에서, 크기는 파일에서 읽었다."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(description="묶음 파일의 이름")
    created_at: datetime = Field(description="만든 때(UTC)")
    created_via: DiagBundleVia = Field(description="만든 길. 시스템 화면(`screen`)이나 명령")
    size_bytes: int = Field(description="파일 크기(바이트)")


class LatestDiagnosticBundleResponse(BaseModel):
    """가장 최근 묶음의 점검 결과. 묶음을 읽지 못하면 `checks`만 `null`이다."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(description="묶음 파일의 이름")
    created_at: datetime = Field(description="만든 때(UTC)")
    checks: list[DiagnosticCheckResponse] | None = Field(
        description="점검마다의 결과. 묶음 파일을 읽지 못하면 `null`"
    )


class DiagnosticBundleListResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    diagnostic_bundles: list[DiagnosticBundleResponse] = Field(description="묶음 목록. 최근 것부터")
    retention: int = Field(description="남기는 묶음의 수")
    timezone: str = Field(description="서버의 일정 시간대 이름")
    latest: LatestDiagnosticBundleResponse | None = Field(
        description="가장 최근 묶음의 점검 결과. 묶음이 없으면 `null`"
    )

    @staticmethod
    def of(listing: DiagBundleListing, timezone: str) -> "DiagnosticBundleListResponse":
        latest = listing.latest
        return DiagnosticBundleListResponse(
            diagnostic_bundles=[
                DiagnosticBundleResponse(
                    name=entry.name.text,
                    created_at=entry.name.created_at,
                    created_via=entry.name.via,
                    size_bytes=entry.size,
                )
                for entry in listing.items
            ],
            retention=KEPT_BUNDLE_COUNT,
            timezone=timezone,
            latest=None
            if latest is None
            else LatestDiagnosticBundleResponse(
                name=latest.entry.name.text,
                created_at=latest.entry.name.created_at,
                checks=None
                if latest.checks is None
                else [DiagnosticCheckResponse.of_read(check) for check in latest.checks],
            ),
        )


class DiagnosticBundleCreatedResponse(BaseModel):
    """새 묶음의 이름과 점검 결과(201)."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(description="새 묶음 파일의 이름")
    created_at: datetime = Field(description="만든 때(UTC)")
    created_via: DiagBundleVia = Field(description="만든 길. 이 경로는 늘 `screen`이다")
    size_bytes: int = Field(description="파일 크기(바이트)")
    checks: list[DiagnosticCheckResponse] = Field(description="점검마다의 결과")

    @staticmethod
    def of(created: DiagBundleCreated) -> "DiagnosticBundleCreatedResponse":
        name = created.written.name
        return DiagnosticBundleCreatedResponse(
            name=name.text,
            created_at=name.created_at,
            created_via=name.via,
            size_bytes=created.size_bytes,
            checks=[DiagnosticCheckResponse.of_result(check) for check in created.checks],
        )


def _bundle_name(name: str) -> DiagBundleName:
    """이름 꼴은 경로 인자에 건 `pattern`이 가린다. 꼴은 맞으나 없는 날짜이면 같은 422로
    거절한다."""
    parsed = parse_diag_bundle_name(name)
    if parsed is None:
        raise RequestValidationError(
            [
                {
                    "type": "string_pattern_mismatch",
                    "loc": ("path", "name"),
                    "msg": "진단 묶음 이름의 꼴이 아니다",
                }
            ]
        )
    return parsed


def build_admin_diag_bundle_router(
    folder: DiagBundleFolder, deps: CreateDiagBundleDeps, timezone: str
) -> APIRouter:
    router = APIRouter(prefix=f"/api/{API_VERSION}/admin")
    gate = CreationGate()

    @router.get(
        "/diagnostic-bundles",
        responses=_FOLDER_UNAVAILABLE,
        operation_id="list_diagnostic_bundles",
    )
    async def bundles() -> DiagnosticBundleListResponse:
        await ensure_folder_writable(folder)
        return DiagnosticBundleListResponse.of(await list_diag_bundles(folder), timezone)

    @router.post(
        "/diagnostic-bundles",
        status_code=201,
        responses=_CREATE_PROBLEMS,
        operation_id="create_diagnostic_bundle",
    )
    async def create() -> DiagnosticBundleCreatedResponse:
        """본문 없이 서버가 그 자리에서 점검해 묶음 하나를 만든다. 작업 대기열을 거치지 않는다."""
        await ensure_folder_writable(folder)
        with gate.hold():
            started = time.monotonic()
            try:
                created = await create_diag_bundle(deps, DiagBundleVia.SCREEN)
            except DiagFolderError as error:
                log_write_failed(
                    logger,
                    via=DiagBundleVia.SCREEN,
                    duration_ms=(time.monotonic() - started) * 1000,
                    error=error,
                )
                # 폴더 오류의 글은 옮기지 않는다(원칙 V).
                raise RequestError(
                    ErrorCode.DIAGNOSTIC_BUNDLE_WRITE_FAILED, "진단 묶음 파일을 쓰지 못했다"
                ) from None
            log_created(
                logger,
                created,
                via=DiagBundleVia.SCREEN,
                duration_ms=(time.monotonic() - started) * 1000,
            )
        return DiagnosticBundleCreatedResponse.of(created)

    @router.get(
        "/diagnostic-bundles/{name}",
        responses=_DOWNLOAD_PROBLEMS,
        operation_id="download_diagnostic_bundle",
    )
    async def download(name: BundleNamePath) -> Response:
        parsed = _bundle_name(name)
        await ensure_folder_writable(folder)
        content = await read_diag_bundle(folder, parsed)
        return Response(
            content=content,
            headers={
                "Content-Type": JSON_CONTENT_TYPE,
                "Content-Disposition": f'attachment; filename="{parsed.text}"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )

    @router.delete(
        "/diagnostic-bundles/{name}",
        status_code=204,
        responses=_DELETE_PROBLEMS,
        operation_id="delete_diagnostic_bundle",
    )
    async def remove(name: BundleNamePath) -> None:
        parsed = _bundle_name(name)
        await ensure_folder_writable(folder)
        await delete_diag_bundle(folder, parsed)

    return router
