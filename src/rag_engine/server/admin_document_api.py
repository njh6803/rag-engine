"""문서 복구와 다시 수집과 원본 내기의 관리 API(source-sync 명세 "문서 되살리기", 스토리 33. admin
명세 "다시 수집", 스토리 41. admin 명세 "원본 내기", 스토리 38~40). 복구와 다시 수집은 `admin`
토큰의 몫이고 원본은 쿠키 요청만 받는다(권한 표).

`POST /documents/{document_id}/reingest`는 화면의 문서 상태(`overall_status`)가 실패나 건너뜀인
문서 하나를 받은 상태로 돌리고 색인 작업을 다시 넣어 202로 답한다. 응답은 돌린 뒤의 문서와 새
작업의 식별자다. 없는 문서와 삭제 기록은 404 `document_not_found`, 그 밖의 상태(성공, 대기, 수집
중, 임시 삭제)는 409 `document_not_retryable`, 지운 원천의 문서는 409 `source_deleted`다. 그
원천의 동기화가 도는 중이거나 일시 중지여도 받는다.

`POST /documents/reingest-failed`는 화면의 문서 상태가 실패인 문서를 모두 다시 수집에 걸어 202로
답한다. 응답은 건 문서 수와, 20초가 지나 손대지 못한 문서 수다. 건너뜀인 문서는 고르지 않는다.

`GET /documents/{document_id}/original`은 문서의 원본 파일을 그대로 낸다. 머리와 오류는
`rag_engine.app.original`과 `rag_engine.server.original_headers`가 정한다.

`POST /documents/{document_id}/restore`는 밀어 넣는 원천의 지운 문서 하나를 복구해 200으로 답한다.
응답은 복구한 문서와, 복구가 넣은 색인 작업의 식별자(없으면 null)다. 되돌릴 조각이 없는 색인 버전이
있거나, 옛 설정의 조각이 돌아왔거나, 앞선 색인이 실패한 문서면 작업을 넣는다.
없는 문서와 삭제 기록은 404 `document_not_found`, 지워지지 않은 문서는 409 `document_not_deleted`,
가져오는 원천의 문서는 409 `wrong_source_kind`, 지운 원천의 문서는 409 `source_deleted`다. 보관
기간이 지났는지는 보지 않는다. 가져오는 원천의 문서는 API로 복구하지 않고, 원천 폴더에 파일을 되돌려
놓으면 다음 동기화가 복구한다.
"""

from datetime import UTC, datetime
from typing import Annotated, Final
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response

from rag_engine.app.admin_document_views import get_document_chunks, get_document_content
from rag_engine.app.admin_queries import get_document_report
from rag_engine.app.original import get_original
from rag_engine.app.reingest_document import reingest_document
from rag_engine.app.reingest_failed_documents import reingest_failed_documents
from rag_engine.app.restore_document import restore_document
from rag_engine.domain.ports import BlobStore, ConnectorRegistry, UnitOfWork
from rag_engine.server.admin_api import DEFAULT_LIMIT, Limit
from rag_engine.server.admin_document_models import ChunkListResponse, ContentResponse
from rag_engine.server.admin_models import (
    DocumentReingestedResponse,
    DocumentResponse,
    DocumentRestoredResponse,
    FailedDocumentsReingestedResponse,
)
from rag_engine.server.api_version import API_VERSION
from rag_engine.server.original_headers import OCTET_STREAM, PDF_CONTENT_TYPE, original_headers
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
            "그 ID의 문서가 없다(`document_not_found`)거나 `knowledge_base`가 없는 지식베이스의"
            " UUID이거나 그 문서의 그룹이 들지 않은 지식베이스다(`knowledge_base_not_found`)"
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


_ORIGINAL_PROBLEMS: dict[int | str, dict[str, object]] = {
    200: {
        "description": "원본 파일 그대로다. 형식과 상관없이 `attachment`이고 `nosniff`이며 캐시하지"
        " 않는다. PDF만 `application/pdf`이고 그 밖은 `application/octet-stream`이다",
        "content": {
            PDF_CONTENT_TYPE: {"schema": {"type": "string", "format": "binary"}},
            OCTET_STREAM: {"schema": {"type": "string", "format": "binary"}},
        },
    },
    404: {"model": ProblemDetails, "description": "그 ID의 문서가 없다(`document_not_found`)"},
    409: {
        "model": ProblemDetails,
        "description": (
            "지운 원천의 문서다(`source_deleted`). 가져온 문서의 파일이 마지막 동기화 뒤에"
            " 바뀌었거나 사라졌거나 링크나 보통 파일이 아닌 것으로 바뀌었다(`original_changed`)."
            " 임시 삭제한 가져온 문서다(`original_unavailable`)"
        ),
    },
    503: {
        "model": ProblemDetails,
        "description": (
            "가져오는 원천을 읽지 못하거나 20초 안에 돌아오지 않았다. 한도를 넘기고 돌아오지 않은"
            " 읽기가 남은 원천은 기다리지 않고 바로 같은 응답이다(`source_unreadable`)"
        ),
    },
}


def build_admin_document_router(
    unit_of_work: UnitOfWork,
    blob_store: BlobStore,
    connectors: ConnectorRegistry,
    max_upload_bytes: int,
) -> APIRouter:
    router = APIRouter(prefix=f"/api/{API_VERSION}/admin")

    @router.get(
        "/documents/{document_id}/original",
        response_class=Response,
        responses=_ORIGINAL_PROBLEMS,
        operation_id="get_document_original",
    )
    async def original(document_id: UUID) -> Response:
        found = await get_original(
            unit_of_work, blob_store, connectors, document_id, max_bytes=max_upload_bytes
        )
        return Response(content=found.data, headers=original_headers(found.key, found.mime))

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

    @router.post(
        "/documents/reingest-failed",
        status_code=202,
        operation_id="reingest_failed_documents",
    )
    async def reingest_failed(request: Request) -> FailedDocumentsReingestedResponse:
        done = await reingest_failed_documents(
            unit_of_work, request_id=request_id_of(request.scope), now=datetime.now(UTC)
        )
        return FailedDocumentsReingestedResponse(
            reingested=done.reingested, remaining=done.remaining
        )

    @router.get(
        "/documents/{document_id}/chunks",
        responses=_CHUNKS_PROBLEMS,
        operation_id="list_document_chunks",
    )
    async def chunks(
        document_id: UUID,
        knowledge_base: Annotated[
            UUID | None,
            Query(
                description="이 지식베이스(UUID)의 조각을 읽는다. 비우면 그 문서의 그룹이 든"
                " 지식베이스 가운데 이름순으로 첫째다"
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
