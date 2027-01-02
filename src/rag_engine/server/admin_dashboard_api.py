"""대시보드 집계의 관리 API(명세 "화면이 쓰는 조회", 스토리 28, 30). 경로의 `v1`이 버전이다(원칙
VII).

`GET /api/v1/admin/dashboard`는 임시 삭제하지 않은 문서를 화면의 문서 상태로 센 값, 지식베이스마다
현재 버전에서 그 지식베이스에 든 그룹의 문서가 가진 조각 수의 합, 최근 24시간의 검색 지연, 백업
경고(`backup`), 실패한 문서가 검색되는지와 까닭(`failed_documents`), 평가의 "확인 필요" 항목
(`evaluation_attention`, `GET …/evaluation-attention`과 같다), Qdrant의 상태와 검색 사본을 채우는
지식베이스(`search_copy`)를 낸다. 원천 표와 색인 칸은 원천 목록과 지식베이스 목록으로 그린다.

Qdrant에 묻는 1초는 다른 값을 읽는 일과 나란히 돈다. Qdrant에 닿지 않아도 대시보드는 답한다.
"""

import asyncio
import logging
from collections.abc import Callable, Sequence
from datetime import datetime
from enum import StrEnum
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from rag_engine.adapters.backup_closing import close_and_log
from rag_engine.app.admin_dashboard import DashboardReport, read_dashboard
from rag_engine.app.backup_warnings import read_backup_warnings
from rag_engine.app.close_interrupted_backups import BackupClosingDeps
from rag_engine.app.copy_block import FoundCopyBlock, find_copy_block_with_answer
from rag_engine.app.evaluation_attention import AttentionItem, list_evaluation_attention
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.ports import SearchCopy, SearchTimingStore, UnitOfWork
from rag_engine.server.admin_evaluation_attention_models import EvaluationAttentionResponse
from rag_engine.server.admin_knowledge_base_models import SearchCopyProgressResponse
from rag_engine.server.api_version import API_VERSION
from rag_engine.server.backup_status_models import BackupStatusResponse

logger = logging.getLogger(__name__)


class DocumentTotalsResponse(BaseModel):
    """임시 삭제하지 않은 문서를 화면의 문서 상태로 센 값. `total`은 여섯의 합이다."""

    model_config = ConfigDict(frozen=True)

    total: int
    waiting: int = Field(description="받았고 색인 작업이 돌고 있지 않은 문서")
    ingesting: int = Field(
        description=(
            "색인 작업이 돌고 있거나 볼 버전의 색인이 끝나지 않았거나, 색인은 성공했지만 검색"
            " 사본에 반영되기를 기다리는 문서"
        )
    )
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


class FailureReasonResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    error_code: ErrorCode
    documents: int


class FailedDocumentsResponse(BaseModel):
    """화면의 문서 상태가 실패인 문서를 한 번씩 센 값. `searchable`과 `not_searchable`의 합이
    `documents.failed`다."""

    model_config = ConfigDict(frozen=True)

    searchable: int = Field(description="실패했지만 앞서 만든 조각으로 계속 검색되는 문서 수")
    not_searchable: int = Field(
        description=(
            "실패했고 한 지식베이스에서라도 검색되지 않는 문서 수. 어느 지식베이스에도 들지 않은"
            " 실패한 문서도 든다"
        )
    )
    not_searchable_all_by_model: bool = Field(
        description=(
            "검색되지 않는 문서가 있고 모두 임베딩 모델을 바꾼 재색인이라 옛 설정의 조각을 쓸 수"
            " 없는 때"
        )
    )
    reasons: list[FailureReasonResponse] = Field(
        description="까닭(문서 조회의 `overall_error_code`)마다의 문서 수. 많은 것부터 다섯까지"
    )
    other_reason_count: int = Field(description="`reasons`에 넣지 않은 까닭의 가짓수")
    other_document_count: int = Field(description="`reasons`에 넣지 않은 까닭의 문서 수")


class QdrantStatus(StrEnum):
    """대시보드가 보는 Qdrant의 상태. `ok`가 아니면 검색 사본이 막힌 까닭이다. `worker_bad_key`는
    서버의 키는 받아들여지는데 작업자에 적은 키가 거절당한 것이다."""

    OK = "ok"
    UNREACHABLE = "unreachable"
    BAD_KEY = "bad_key"
    WORKER_BAD_KEY = "worker_bad_key"
    NO_SPACE = "no_space"
    REJECTED = "rejected"

    @staticmethod
    def of(found: FoundCopyBlock) -> "QdrantStatus":
        if found.only_worker_key_rejected:
            return QdrantStatus.WORKER_BAD_KEY
        return QdrantStatus.OK if found.block is None else QdrantStatus(found.block.value)


class PreparingKnowledgeBaseResponse(SearchCopyProgressResponse):
    id: UUID
    name: str


class DashboardSearchCopyResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: QdrantStatus = Field(
        description=(
            "`ok`, 닿지 못함(`unreachable`), 비밀 키가 다름(`bad_key`), 작업자의 비밀 키만"
            " 다름(`worker_bad_key`), Qdrant의 디스크에 남은 자리가 없음(`no_space`), 그 밖의"
            " 거절(`rejected`)"
        )
    )
    knowledge_bases: list[PreparingKnowledgeBaseResponse] = Field(
        description=(
            "검색 사본을 채우고 있거나 기다리는 지식베이스와, 지금 채우는 것이 시작한 뒤에 다 채운"
            " 지식베이스. 조각이 없는 지식베이스는 넣지 않고, 채우는 것이 없으면 비어 있다"
        )
    )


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
    failed_documents: FailedDocumentsResponse = Field(
        description="실패한 문서가 검색되는지와 까닭. 실패한 문서가 없으면 수가 모두 0이다"
    )
    evaluation_attention: list[EvaluationAttentionResponse] = Field(
        description="일정으로 돈 평가의 떨어짐과 실패. 최근에 끝난 실행의 것부터"
    )
    search_copy: DashboardSearchCopyResponse

    @staticmethod
    def of(
        report: DashboardReport,
        backup: BackupStatusResponse,
        attention: Sequence[AttentionItem],
        found: FoundCopyBlock,
    ) -> "DashboardResponse":
        documents = report.documents
        latency = report.search_latency
        failed = report.failed_documents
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
            failed_documents=FailedDocumentsResponse(
                searchable=failed.searchable,
                not_searchable=failed.not_searchable,
                not_searchable_all_by_model=failed.not_searchable_all_by_model,
                reasons=[
                    FailureReasonResponse(error_code=one.error_code, documents=one.documents)
                    for one in failed.reasons
                ],
                other_reason_count=failed.other_reasons,
                other_document_count=failed.other_documents,
            ),
            evaluation_attention=[EvaluationAttentionResponse.of(item) for item in attention],
            search_copy=DashboardSearchCopyResponse(
                status=QdrantStatus.of(found),
                knowledge_bases=[
                    PreparingKnowledgeBaseResponse(
                        id=preparing.knowledge_base_id,
                        name=preparing.name,
                        state=preparing.progress.state,
                        total_chunks=preparing.progress.total_chunks,
                        filled_chunks=preparing.progress.filled_chunks,
                    )
                    for preparing in report.preparing
                ],
            ),
        )


def build_admin_dashboard_router(
    unit_of_work: UnitOfWork,
    timings: SearchTimingStore,
    clock: Callable[[], datetime],
    backup_closing: BackupClosingDeps,
    timezone: str,
    search_copy: SearchCopy,
) -> APIRouter:
    """대시보드를 읽을 때마다 끊긴 백업을 한 번 닫아 본다. 닫는 일이 실패해도 대시보드는 그대로
    답한다(`close_and_log`가 `Exception`까지는 밖으로 내지 않는다). 백업 경고는 시스템 관리자가
    아닌 운영자도 읽으므로 디스크의 자리 두 칸을 비워 낸다."""
    router = APIRouter(prefix=f"/api/{API_VERSION}/admin")

    @router.get("/dashboard", operation_id="get_dashboard")
    async def dashboard() -> DashboardResponse:
        now = clock()
        await close_and_log(logger, unit_of_work, backup_closing, now)

        async def read() -> tuple[DashboardReport, BackupStatusResponse, list[AttentionItem]]:
            warnings = await read_backup_warnings(unit_of_work, backup_closing.folder, now)
            report = await read_dashboard(unit_of_work, timings, now)
            attention = await list_evaluation_attention(unit_of_work)
            return report, BackupStatusResponse.without_sizes(warnings, timezone), attention

        (report, backup, attention), found = await asyncio.gather(
            read(), find_copy_block_with_answer(unit_of_work, search_copy, None)
        )
        return DashboardResponse.of(report, backup, attention, found)

    return router
