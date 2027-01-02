"""수집 API(명세 "수집 API"). `POST /api/v1/ingest/documents`와 같은 경로의 `DELETE`이고 `admin`
토큰의 몫이다(인증 미들웨어가 `reader`의 REST를 막는다). 삭제는 임시 삭제로 204이고, 이미 지운
문서도 204, 없는 키는 404 `document_not_found`, 키가 없거나 비었거나 NUL 문자를 담으면 422다.

`POST`는 `unchanged`만 200이고 나머지는 202다. 크기 상한은 세 곳에서 본다. 본문이 끊는 자리(상한에
1MiB를 더한 값)를 넘으면 라우트가 다 받기 전에 끊는다(`server.upload_cut`). 그 안의 요청은 처리기가
멀티파트 파서가 임시 파일로 받아 알게 된 업로드 크기(`file.size`)로 본문을 메모리로 읽기 전에 본다.
처리기의 검사가 없어도 유스케이스가 같은 상한을 다시 보지만 그때는 본문이 이미 메모리에 올라 있다.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Form, Query, Request, Response

from rag_engine.app.delete_document import delete_document
from rag_engine.app.ingest import (
    IngestRequest,
    ensure_within_upload_limit,
    ingest_document,
)
from rag_engine.domain.entities import IngestAction
from rag_engine.domain.ports import BlobStore, UnitOfWork
from rag_engine.server.api_version import API_VERSION
from rag_engine.server.ingest_models import (
    Body_ingest_document,
    DocumentKey,
    IngestResponse,
)
from rag_engine.server.problems import ProblemDetails
from rag_engine.server.request_context import request_id_of
from rag_engine.server.source_name import SourceName
from rag_engine.server.upload_cut import upload_cut_route

_PROBLEMS: dict[int | str, dict[str, object]] = {
    404: {
        "model": ProblemDetails,
        "description": "그룹이나 원천이 없다(`group_not_found`, `source_not_found`)",
    },
    409: {
        "model": ProblemDetails,
        "description": "가져오는 원천의 이름이다(`wrong_source_kind`). 밀어 넣는 원천에만 넣는다",
    },
    413: {"model": ProblemDetails, "description": "업로드가 크기 상한을 넘었다"},
    415: {"model": ProblemDetails, "description": "PDF, DOCX, HWPX가 아니다"},
}


_INGEST_RESPONSES: dict[int | str, dict[str, object]] = {
    200: {
        "model": IngestResponse,
        "description": "같은 본문이라 바뀐 것이 없다(`unchanged`). 받은 문서는 202다",
    },
    **_PROBLEMS,
}


_DELETE_PROBLEMS: dict[int | str, dict[str, object]] = {
    404: {
        "model": ProblemDetails,
        "description": "그 키의 문서나 그 이름의 원천이 없다"
        "(`document_not_found`, `source_not_found`)",
    },
    409: {
        "model": ProblemDetails,
        "description": "가져오는 원천의 이름이다(`wrong_source_kind`). 밀어 넣는 원천에서만 지운다",
    },
}


def build_ingest_router(
    unit_of_work: UnitOfWork, blob_store: BlobStore, max_upload_bytes: int
) -> APIRouter:
    router = APIRouter(prefix=f"/api/{API_VERSION}/ingest")

    async def ingest(
        request: Request,
        response: Response,
        fields: Annotated[Body_ingest_document, Form(media_type="multipart/form-data")],
    ) -> IngestResponse:
        file = fields.file
        if file.size is not None:
            ensure_within_upload_limit(file.size, max_upload_bytes)
        result = await ingest_document(
            unit_of_work,
            blob_store,
            IngestRequest(
                filename=file.filename,
                data=await file.read(),
                key=fields.key,
                group=fields.group,
                metadata=fields.metadata,
                updated_at=fields.updated_at,
                source=fields.source,
            ),
            request_id=request_id_of(request.scope),
            now=datetime.now(UTC),
            max_upload_bytes=max_upload_bytes,
        )
        if result.action is IngestAction.UNCHANGED:
            response.status_code = 200
        return IngestResponse(
            action=result.action, document_id=result.document_id, job_id=result.job_id
        )

    # 본문을 다 받기 전에 끊는 확인은 이 요청에만 건다. 같은 경로의 지우기에는 걸지 않는다.
    router.add_api_route(
        "/documents",
        ingest,
        methods=["POST"],
        status_code=202,
        responses=_INGEST_RESPONSES,
        operation_id="ingest_document",
        route_class_override=upload_cut_route(max_upload_bytes),
    )

    @router.delete(
        "/documents",
        status_code=204,
        responses=_DELETE_PROBLEMS,
        operation_id="delete_ingested_document",
    )
    async def delete(
        request: Request,
        key: Annotated[DocumentKey, Query()],
        source: Annotated[
            SourceName | None,
            Query(description="문서가 든 밀어 넣는 원천의 이름. 없으면 `default`다"),
        ] = None,
    ) -> Response:
        await delete_document(
            unit_of_work,
            key,
            source_name=source,
            now=datetime.now(UTC),
            request_id=request_id_of(request.scope),
        )
        return Response(status_code=204)

    return router
