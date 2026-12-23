"""대시보드 집계의 관리 API(명세 "화면이 쓰는 조회", 스토리 28, 30). 경로의 `v1`이 버전이다(원칙
VII).

`GET /api/v1/admin/dashboard`는 임시 삭제하지 않은 문서를 화면의 문서 상태로 센 값, 지식베이스마다
현재 버전에서 그 지식베이스에 든 그룹의 문서가 가진 조각 수의 합, 최근 24시간의 검색 지연, 백업
경고(`backup`)를 낸다. 원천 표와 색인 칸은 원천 목록과 지식베이스 목록으로 그린다.
"""

import logging
from collections.abc import Callable
from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from rag_engine.adapters.backup_closing import close_and_log
from rag_engine.app.admin_dashboard import DashboardReport, read_dashboard
from rag_engine.app.backup_warnings import read_backup_warnings
from rag_engine.app.close_interrupted_backups import BackupClosingDeps
from rag_engine.domain.ports import SearchTimingStore, UnitOfWork
from rag_engine.server.api_version import API_VERSION
from rag_engine.server.backup_status_models import BackupStatusResponse

logger = logging.getLogger(__name__)


class DocumentTotalsResponse(BaseModel):
    """임시 삭제하지 않은 문서를 화면의 문서 상태로 센 값. `total`은 여섯의 합이다."""

    model_config = ConfigDict(frozen=True)

    total: int
    waiting: int = Field(description="받았고 색인 작업이 돌고 있지 않은 문서")
    ingesting: int = Field(description="색인 작업이 돌고 있거나 볼 버전의 색인이 끝나지 않은 문서")
    indexed: int
    no_knowledge_base: int = Field(
        description="파싱을 마쳤지만 그룹이 어느 지식베이스에도 들지 않아 검색에 나오지 않는 문서"
    )
    skipped: int
    failed: int


class SearchLatencyResponse(BaseModel):
    """최근 `window_hours`시간의 검색 건수와 전체 시간(ms)의 가운데값과 느린 쪽의 값. 한 건도 없으면
    `count`가 0이고 둘은 null이다."""

    model_config = ConfigDict(frozen=True)

    window_hours: int
    count: int
    p50_ms: float | None = Field(description="전체 시간의 가운데값(ms)")
    p95_ms: float | None = Field(description="전체 시간의 느린 쪽의 값(ms). 95번째 백분위")


class DashboardResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    documents: DocumentTotalsResponse
    chunks: int = Field(
        description=(
            "지식베이스마다 현재 색인 버전에서 그 지식베이스에 든 그룹의 문서가 가진 조각 수의 합을"
            " 더한 값"
        )
    )
    search_latency: SearchLatencyResponse
    backup: BackupStatusResponse = Field(
        description="백업 경고와 서버의 일정 시간대 이름. 디스크의 자리 두 칸은 늘 빈 값이다"
    )

    @staticmethod
    def of(report: DashboardReport, backup: BackupStatusResponse) -> "DashboardResponse":
        documents = report.documents
        latency = report.search_latency
        return DashboardResponse(
            documents=DocumentTotalsResponse(
                total=documents.total,
                waiting=documents.waiting,
                ingesting=documents.ingesting,
                indexed=documents.indexed,
                no_knowledge_base=documents.no_knowledge_base,
                skipped=documents.skipped,
                failed=documents.failed,
            ),
            chunks=report.chunks,
            search_latency=SearchLatencyResponse(
                window_hours=report.window_hours,
                count=latency.count,
                p50_ms=latency.p50_ms,
                p95_ms=latency.p95_ms,
            ),
            backup=backup,
        )


def build_admin_dashboard_router(
    unit_of_work: UnitOfWork,
    timings: SearchTimingStore,
    clock: Callable[[], datetime],
    backup_closing: BackupClosingDeps,
    timezone: str,
) -> APIRouter:
    """대시보드를 읽을 때마다 끊긴 백업을 한 번 닫아 본다. 닫는 일이 실패해도 대시보드는 그대로
    답한다(`close_and_log`가 `Exception`까지는 밖으로 내지 않는다). 백업 경고는 시스템 관리자가
    아닌 운영자도 읽으므로 디스크의 자리 두 칸을 비워 낸다."""
    router = APIRouter(prefix=f"/api/{API_VERSION}/admin")

    @router.get("/dashboard", operation_id="get_dashboard")
    async def dashboard() -> DashboardResponse:
        now = clock()
        await close_and_log(logger, unit_of_work, backup_closing, now)
        warnings = await read_backup_warnings(unit_of_work, backup_closing.folder, now)
        return DashboardResponse.of(
            await read_dashboard(unit_of_work, timings, now),
            BackupStatusResponse.without_sizes(warnings, timezone),
        )

    return router
