"""지식베이스 관리 API(명세 "관리 API", 스토리 33). 모두 `admin` 토큰의 몫이다(인증 미들웨어가
`reader`의 REST를 막는다).

`GET /knowledge-bases`와 `GET /knowledge-bases/{knowledge_base_id}`는 "재색인 필요"와 만드는 중인
버전의 진행을 낸다. 지식베이스는 이름이 아니라 UUID로 가리킨다. `POST
/knowledge-bases/{knowledge_base_id}/reindex`는 새 버전을 만들고 문서마다 작업을 넣어 202로
답한다. 이미 만드는 중인 버전이 있으면 409 `reindex_in_progress`다. `DELETE
/knowledge-bases/{knowledge_base_id}`는 지식베이스를 삭제하고 204다. 기본 지식베이스면 409
`knowledge_base_protected`다.
"""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from rag_engine.app.add_knowledge_base_group import add_knowledge_base_group
from rag_engine.app.admin_knowledge_bases import (
    get_knowledge_base_detail,
    list_knowledge_base_reports,
)
from rag_engine.app.create_knowledge_base import NewKnowledgeBase, create_knowledge_base
from rag_engine.app.delete_knowledge_base import delete_knowledge_base
from rag_engine.app.installation import RerankerServer, read_installation
from rag_engine.app.reindex import start_reindex
from rag_engine.app.remove_knowledge_base_group import remove_knowledge_base_group
from rag_engine.app.tokens import count_reader_tokens
from rag_engine.app.update_knowledge_base import (
    NOT_SENT,
    KnowledgeBaseChanges,
    update_knowledge_base,
)
from rag_engine.domain.entities import ChunkingConfig
from rag_engine.domain.ports import (
    ComputeIndexElements,
    IndexMaintenance,
    SearchCopy,
    TokenStore,
    UnitOfWork,
)
from rag_engine.server.admin_knowledge_base_models import (
    InstallationResponse,
    KnowledgeBaseDetailResponse,
    KnowledgeBaseListResponse,
    KnowledgeBaseResponse,
    ReindexResponse,
)
from rag_engine.server.api_version import API_VERSION
from rag_engine.server.problems import (
    EvaluationInProgressProblem,
    ProblemDetails,
    ValidationProblem,
)
from rag_engine.server.request_context import request_id_of

_NOT_FOUND: dict[int | str, dict[str, object]] = {
    404: {
        "model": ProblemDetails,
        "description": "그 UUID의 지식베이스가 없다(`knowledge_base_not_found`)",
    },
}
# 칸의 규칙(`validation_error`)은 `ValidationProblem`이고, 리랭커 규칙의 두 거부는
# `ProblemDetails`다.
_WRITE_422: dict[str, object] = {
    "model": ValidationProblem | ProblemDetails,
    "description": (
        "이름이나 설명이 규칙에 어긋나거나 청킹과 최소 점수가 범위를 벗어났다"
        "(`validation_error`). 최소 점수 기본값이 있는데 리랭커를 껐다"
        "(`min_score_requires_reranker`). 리랭커 서버가 없는 설치에서 리랭커를 켜거나 최소 "
        "점수 기본값을 적었다(`reranker_not_installed`)"
    ),
}
_NAME_TAKEN: dict[str, object] = {
    "model": ProblemDetails,
    "description": "같은 이름의 지식베이스가 이미 있다(`knowledge_base_name_taken`)",
}
_DELETE_PROBLEMS: dict[int | str, dict[str, object]] = {
    **_NOT_FOUND,
    409: {
        "model": ProblemDetails | EvaluationInProgressProblem,
        "description": "기본 지식베이스이거나(`knowledge_base_protected`) 대기 중이거나 도는 "
        "평가가 있다(`evaluation_in_progress`, 본문은 `EvaluationInProgressProblem`이라 실행의 "
        "UUID를 싣는다)",
    },
}
_CREATE_PROBLEMS: dict[int | str, dict[str, object]] = {
    404: {
        "model": ProblemDetails,
        "description": "적은 그룹 가운데 없는 것이 있다(`group_not_found`)",
    },
    409: _NAME_TAKEN,
    422: _WRITE_422,
}
_UPDATE_PROBLEMS: dict[int | str, dict[str, object]] = {
    **_NOT_FOUND,
    409: _NAME_TAKEN,
    422: _WRITE_422,
}
_ADD_GROUP_PROBLEMS: dict[int | str, dict[str, object]] = {
    404: {
        "model": ProblemDetails,
        "description": (
            "그 UUID의 지식베이스가 없다(`knowledge_base_not_found`)거나 그 UUID의 그룹이 없다"
            "(`group_not_found`)"
        ),
    },
}
_REINDEX_RESPONSES: dict[int | str, dict[str, object]] = {
    **_NOT_FOUND,
    409: {
        "model": ProblemDetails,
        "description": "만드는 중인 색인 버전이 이미 있다(`reindex_in_progress`)",
    },
}


class ChunkingRequest(BaseModel):
    """청킹의 세 값. 전략은 지금 구조 우선(`structure_first`) 하나뿐이다."""

    model_config = ConfigDict(extra="forbid")

    strategy: Annotated[
        str, Field(description="청킹 전략. 설치 정보의 `chunking_strategies` 중 하나")
    ]
    max_tokens: Annotated[int, Field(description="조각 최대 크기. 64 이상 8192 이하")]
    overlap_tokens: Annotated[
        int, Field(description="조각 사이의 겹침. 0 이상이고 조각 최대 크기의 절반 이하")
    ]

    def to_config(self) -> ChunkingConfig:
        return ChunkingConfig(self.strategy, self.max_tokens, self.overlap_tokens)


class CreateKnowledgeBaseRequest(BaseModel):
    """지식베이스 생성의 본문. 임베딩 서버와 모델, 리랭커 서버는 고르지 않는다(ADR 0029). LLM으로
    내보내기 허용도 받지 않는다. 새 지식베이스는 늘 꺼진 채 시작하고 수정으로만 켠다."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[
        str,
        Field(
            description=(
                "지식베이스 이름. 저장하기 전에 다듬는다(NFC, 앞뒤 공백, 이어진 공백). "
                "다듬은 이름은 1자 이상 50자 이하이고 줄 바꿈이나 UUID 모양의 글자를 담지 "
                "않는다. 같은 이름이 있으면 409다. 대소문자는 가린다"
            )
        ),
    ]
    description: Annotated[str, Field(description="설명. 500자 이하이고 비어도 된다")] = ""
    groups: Annotated[
        list[UUID],
        Field(
            default_factory=list,
            description="처음부터 넣을 그룹의 UUID 목록. 없는 그룹이 있으면 404",
        ),
    ]
    chunking: Annotated[
        ChunkingRequest | None,
        Field(description="청킹. 적지 않으면 제품의 기본값(구조 우선, 512, 64)"),
    ] = None
    reranker_enabled: Annotated[
        bool | None,
        Field(
            description="리랭커 사용. 적지 않으면 설치에 리랭커 서버가 있을 때 켜고 없을 때 끈다"
        ),
    ] = None
    min_score: Annotated[
        float | None,
        Field(description="검색의 최소 점수 기본값. 0 이상 1 이하. 적지 않으면 비운다"),
    ] = None


class UpdateKnowledgeBaseRequest(BaseModel):
    """지식베이스 수정의 본문. 보낸 칸만 고치고 보내지 않은 칸은 그대로 둔다. `min_score`에 `null`을
    보내면 비운다. 그룹은 넣기와 빼기로만 바꾼다. 임베딩 서버와 모델, 리랭커 서버는 고르지 않는다
    (ADR 0029)."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[
        str | None,
        Field(
            description=(
                "지식베이스 이름. 생성의 이름 규칙과 같다. 같은 이름이 있으면 409다. "
                "UUID와 화면의 주소는 그대로다. 보내지 않으면(또는 null이면) 그대로 둔다"
            )
        ),
    ] = None
    description: Annotated[
        str | None,
        Field(description="설명. 500자 이하이고 비어도 된다. 보내지 않으면 그대로 둔다"),
    ] = None
    chunking: Annotated[
        ChunkingRequest | None,
        Field(
            description="청킹. 세 값을 한 묶음으로 바꾸고, 바꾸면 재색인이 필요해진다."
            " 보내지 않으면 그대로 둔다"
        ),
    ] = None
    reranker_enabled: Annotated[
        bool | None,
        Field(
            description="리랭커 사용. 켜면 서버가 자기 설정의 리랭커 주소와 모델을"
            " 적고 끄면 비운다. 보내지 않으면 그대로 둔다"
        ),
    ] = None
    min_score: Annotated[
        float | None,
        Field(
            description="검색의 최소 점수 기본값. 0 이상 1 이하. 보내지 않으면 그대로 두고 null을"
            " 보내면 비운다"
        ),
    ] = None
    llm_export_allowed: Annotated[
        bool | None,
        Field(
            description="LLM으로 내보내기 허용. 켜면 검색 평가의 LLM 판정이 이 지식베이스의"
            " 질의와 조각의 글을 설치 밖의 LLM으로 보낼 수 있다. 재색인은 필요하지 않다."
            " 보내지 않으면 그대로 둔다"
        ),
    ] = None


def build_admin_knowledge_base_router(
    unit_of_work: UnitOfWork,
    maintenance: IndexMaintenance,
    search_copy: SearchCopy,
    compute_elements: ComputeIndexElements,
    reranker: RerankerServer,
    token_store: TokenStore,
) -> APIRouter:
    router = APIRouter(prefix=f"/api/{API_VERSION}/admin")

    async def detail_response(knowledge_base_id: UUID) -> KnowledgeBaseDetailResponse:
        detail = await get_knowledge_base_detail(unit_of_work, compute_elements, knowledge_base_id)
        return KnowledgeBaseDetailResponse.detail_of(
            detail,
            await read_installation(unit_of_work, reranker),
            await count_reader_tokens(token_store, knowledge_base_id),
        )

    @router.get("/knowledge-bases", operation_id="list_knowledge_bases")
    async def knowledge_bases() -> KnowledgeBaseListResponse:
        found = await list_knowledge_base_reports(unit_of_work, compute_elements)
        return KnowledgeBaseListResponse(
            knowledge_bases=[KnowledgeBaseResponse.of(report) for report in found],
            installation=InstallationResponse.of(await read_installation(unit_of_work, reranker)),
        )

    @router.post(
        "/knowledge-bases",
        status_code=201,
        responses=_CREATE_PROBLEMS,
        operation_id="create_knowledge_base",
    )
    async def create(
        body: CreateKnowledgeBaseRequest, request: Request
    ) -> KnowledgeBaseDetailResponse:
        created_id = await create_knowledge_base(
            unit_of_work,
            compute_elements,
            NewKnowledgeBase(
                name=body.name,
                description=body.description,
                group_ids=tuple(body.groups),
                chunking=None if body.chunking is None else body.chunking.to_config(),
                reranker_enabled=body.reranker_enabled,
                min_score=body.min_score,
            ),
            reranker=reranker,
            request_id=request_id_of(request.scope),
            now=datetime.now(UTC),
        )
        return await detail_response(created_id)

    @router.get(
        "/knowledge-bases/{knowledge_base_id}",
        responses=_NOT_FOUND,
        operation_id="get_knowledge_base",
    )
    async def knowledge_base(knowledge_base_id: UUID) -> KnowledgeBaseDetailResponse:
        return await detail_response(knowledge_base_id)

    @router.patch(
        "/knowledge-bases/{knowledge_base_id}",
        responses=_UPDATE_PROBLEMS,
        operation_id="update_knowledge_base",
    )
    async def update(
        knowledge_base_id: UUID, body: UpdateKnowledgeBaseRequest
    ) -> KnowledgeBaseDetailResponse:
        await update_knowledge_base(
            unit_of_work,
            knowledge_base_id,
            KnowledgeBaseChanges(
                name=body.name,
                description=body.description,
                chunking=None if body.chunking is None else body.chunking.to_config(),
                reranker_enabled=body.reranker_enabled,
                min_score=body.min_score if "min_score" in body.model_fields_set else NOT_SENT,
                llm_export_allowed=body.llm_export_allowed,
            ),
            reranker=reranker,
        )
        return await detail_response(knowledge_base_id)

    @router.delete(
        "/knowledge-bases/{knowledge_base_id}",
        status_code=204,
        responses=_DELETE_PROBLEMS,
        operation_id="delete_knowledge_base",
    )
    async def delete(knowledge_base_id: UUID, request: Request) -> Response:
        """지식베이스를 삭제한다. 되돌릴 수 없다. 그 지식베이스의 검색과 조회는 바로
        `knowledge_base_not_found`가 되고 조각이 차지한 자리는 작업자가 뒤에서 비운다. 기본
        지식베이스는 409 `knowledge_base_protected`다. 대기 중이거나 도는 평가가 있으면 409
        `evaluation_in_progress`이고, 끝난 평가 실행은 함께 삭제된다. 그 지식베이스를 범위에 적은
        인증 토큰의 범위는 그대로 남아 아무것도 더 보지 못한다."""
        await delete_knowledge_base(
            unit_of_work,
            knowledge_base_id,
            request_id=request_id_of(request.scope),
            now=datetime.now(UTC),
        )
        return Response(status_code=204)

    @router.put(
        "/knowledge-bases/{knowledge_base_id}/groups/{group_id}",
        status_code=204,
        responses=_ADD_GROUP_PROBLEMS,
        operation_id="add_knowledge_base_group",
    )
    async def add_group(knowledge_base_id: UUID, group_id: UUID, request: Request) -> Response:
        """그룹을 지식베이스에 넣는다. 이미 든 그룹을 다시 넣어도 204다. 그 지식베이스의 맞추기
        작업을 넣으며, 그룹 문서의 색인은 작업자가 이어서 한다."""
        await add_knowledge_base_group(
            unit_of_work,
            knowledge_base_id,
            group_id,
            request_id=request_id_of(request.scope),
            now=datetime.now(UTC),
        )
        return Response(status_code=204)

    @router.delete(
        "/knowledge-bases/{knowledge_base_id}/groups/{group_id}",
        status_code=204,
        responses=_NOT_FOUND,
        operation_id="remove_knowledge_base_group",
    )
    async def remove_group(knowledge_base_id: UUID, group_id: UUID, request: Request) -> Response:
        """그룹을 지식베이스에서 뺀다. 들지 않은 그룹을 빼도 204다. 빼면 그 그룹 문서의 조각이 그
        지식베이스의 검색에서 바로 빠지고 지식베이스 화면의 문서 수와 조각 수도 바로 줄어든다.
        조각이 차지한 자리는 작업자가 뒤에서 비운다. 같은 그룹이 든 다른 지식베이스는 영향이
        없다."""
        await remove_knowledge_base_group(
            unit_of_work,
            knowledge_base_id,
            group_id,
            request_id=request_id_of(request.scope),
            now=datetime.now(UTC),
        )
        return Response(status_code=204)

    @router.post(
        "/knowledge-bases/{knowledge_base_id}/reindex",
        status_code=202,
        responses=_REINDEX_RESPONSES,
        operation_id="reindex_knowledge_base",
    )
    async def reindex(knowledge_base_id: UUID, request: Request) -> ReindexResponse:
        started = await start_reindex(
            unit_of_work,
            maintenance,
            search_copy,
            compute_elements,
            knowledge_base_id,
            request_id=request_id_of(request.scope),
            now=datetime.now(UTC),
        )
        return ReindexResponse.of(started)

    return router
