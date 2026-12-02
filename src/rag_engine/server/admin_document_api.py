"""문서 복구와 다시 수집의 관리 API(source-sync 명세 "문서 되살리기", 스토리 33, admin 명세 "다시
수집", 스토리 41). `admin` 토큰의 몫이다.

`POST /documents/{document_id}/reingest`는 화면의 문서 상태(`overall_status`)가 실패나 건너뜀인
문서 하나를 받은 상태로 돌리고 색인 작업을 다시 넣어 202로 답한다. 응답은 돌린 뒤의 문서와 새
작업의 식별자다. 없는 문서와 삭제 기록은 404 `document_not_found`, 그 밖의 상태(성공, 대기, 수집
중, 임시 삭제)는 409 `document_not_retryable`, 지운 원천의 문서는 409 `source_deleted`다. 그
원천의 동기화가 도는 중이거나 일시 중지여도 받는다.

`POST /documents/{document_id}/restore`는 밀어 넣는 원천의 지운 문서 하나를 복구해 200으로 답한다.
응답은 복구한 문서와, 되돌릴 조각이 없는 색인 판이 있어 넣은 색인 작업의 식별자(없으면 null)다.
없는 문서와 삭제 기록은 404 `document_not_found`, 지워지지 않은 문서는 409 `document_not_deleted`,
가져오는 원천의 문서는 409 `wrong_source_kind`, 지운 원천의 문서는 409 `source_deleted`다. 보관
기간이 지났는지는 보지 않는다. 가져오는 원천의 문서는 API로 복구하지 않고, 원천 폴더에 파일을 되돌려
놓으면 다음 동기화가 복구한다.
"""

from datetime import UTC, datetime
from typing import Annotated, Final
from uuid import UUID

from fastapi import APIRouter, Query, Request

from rag_engine.app.admin_document_views import get_document_chunks, get_document_content
from rag_engine.app.admin_queries import get_document_report
from rag_engine.app.reingest_document import reingest_document
from rag_engine.app.restore_document import restore_document
from rag_engine.domain.ports import UnitOfWork
from rag_engine.server.admin_api import DEFAULT_LIMIT, Limit
from rag_engine.server.admin_document_models import ChunkListResponse, ContentResponse
from rag_engine.server.admin_models import (
    DocumentReingestedResponse,
    DocumentResponse,
    DocumentRestoredResponse,
)
from rag_engine.server.api_version import API_VERSION
from rag_engine.server.problems import ProblemDetails
from rag_engine.server.request_context import request_id_of

# 파싱 결과는 화면이 한 번에 한 토막을 읽는다. 블록 하나가 작아 조각 목록보다 한 번에 많이 낸다.
CONTENT_DEFAULT_LIMIT: Final = 200
CONTENT_MAX_LIMIT: Final = 1000

_DOCUMENT_NOT_FOUND: dict[int | str, dict[str, object]] = {
    404: {"model": ProblemDetails, "description": "그 ID의 문서가 없다(`document_not_found`)"},
}
_CHUNKS_PROBLEMS: dict[int | str, dict[str, object]] = {
    404: {
        "model": ProblemDetails,
        "description": (
            "그 ID의 문서가 없다(`document_not_found`)거나 `knowledge_base`가 없는 지식베이스이거나"
            " 그 문서의 그룹이 들지 않은 지식베이스다(`knowledge_base_not_found`)"
        ),
    },
}

_RESTORE_PROBLEMS: dict[int | str, dict[str, object]] = {
    404: {"model": ProblemDetails, "description": "그 ID의 문서가 없다(`document_not_found`)"},
    409: {
        "model": ProblemDetails,
        "description": (
            "지워지지 않은 문서다(`document_not_deleted`)거나 가져오는 원천의 문서다"
            "(`wrong_source_kind`)거나 지운 원천의 문서다(`source_deleted`)"
        ),
    },
}

_REINGEST_PROBLEMS: dict[int | str, dict[str, object]] = {
    404: {"model": ProblemDetails, "description": "그 ID의 문서가 없다(`document_not_found`)"},
    409: {
        "model": ProblemDetails,
        "description": (
            "화면의 문서 상태가 실패나 건너뜀이 아닌 문서다(`document_not_retryable`)거나"
            " 지운 원천의 문서다(`source_deleted`)"
        ),
    },
}


def build_admin_document_router(unit_of_work: UnitOfWork) -> APIRouter:
    router = APIRouter(prefix=f"/api/{API_VERSION}/admin")

    @router.post(
        "/documents/{document_id}/restore",
        responses=_RESTORE_PROBLEMS,
        operation_id="restore_document",
    )
    async def restore(document_id: UUID, request: Request) -> DocumentRestoredResponse:
        restored = await restore_document(
            unit_of_work,
            document_id,
            request_id=request_id_of(request.scope),
            now=datetime.now(UTC),
        )
        # 복구한 작업 단위가 끝난 뒤 읽는다. 그 사이 다른 요청이 문서를 다시 지우면 응답의 문서가
        # 이미 다시 지워진 모양(`deleted_at`이 찬 것)일 수 있다. 복구는 그 전에 끝나 있다.
        report = await get_document_report(unit_of_work, restored.document_id)
        return DocumentRestoredResponse(
            document=DocumentResponse.of(report), job_id=restored.job_id
        )

    @router.post(
        "/documents/{document_id}/reingest",
        status_code=202,
        responses=_REINGEST_PROBLEMS,
        operation_id="reingest_document",
    )
    async def reingest(document_id: UUID, request: Request) -> DocumentReingestedResponse:
        reingested = await reingest_document(
            unit_of_work,
            document_id,
            request_id=request_id_of(request.scope),
            now=datetime.now(UTC),
        )
        # 문서는 다시 넣은 작업 단위 안에서 읽어 둔 것이다. 작업자가 그 사이 새 작업을 잡아도 응답은
        # 대기다. 앞선 작업이 아직 도는 중이면 수집 중으로 나간다(명세 "다시 수집").
        return DocumentReingestedResponse(
            document=DocumentResponse.of(reingested.report), job_id=reingested.job_id
        )

    @router.get(
        "/documents/{document_id}/chunks",
        responses=_CHUNKS_PROBLEMS,
        operation_id="list_document_chunks",
    )
    async def chunks(
        document_id: UUID,
        knowledge_base: Annotated[
            str | None,
            Query(
                description="이 지식베이스의 조각을 읽는다. 비우면 그 문서의 그룹이 든 지식베이스"
                " 가운데 이름순으로 첫째다"
            ),
        ] = None,
        limit: Limit = DEFAULT_LIMIT,
        after: Annotated[
            int | None, Query(ge=0, description="마지막으로 본 조각의 차례 번호. 그 다음부터 낸다")
        ] = None,
    ) -> ChunkListResponse:
        page = await get_document_chunks(
            unit_of_work, document_id, knowledge_base=knowledge_base, limit=limit, after=after
        )
        return ChunkListResponse.of(page)

    @router.get(
        "/documents/{document_id}/content",
        responses=_DOCUMENT_NOT_FOUND,
        operation_id="get_document_content",
    )
    async def content(
        document_id: UUID,
        start: Annotated[
            int, Query(ge=0, description="이 순번의 블록부터 낸다(0부터. 기본 0)")
        ] = 0,
        limit: Annotated[
            int,
            Query(
                ge=1,
                le=CONTENT_MAX_LIMIT,
                description=f"한 번에 낼 블록 수(기본 {CONTENT_DEFAULT_LIMIT})",
            ),
        ] = CONTENT_DEFAULT_LIMIT,
    ) -> ContentResponse:
        page = await get_document_content(unit_of_work, document_id, start=start, limit=limit)
        return ContentResponse.of(page)

    return router
