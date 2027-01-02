"""검색 시험의 관리 API(명세 "검색 시험", 스토리 56~58). 경로의 `v1`이 버전이다(원칙 VII).

`POST /api/v1/admin/search`는 MCP `search` 도구와 같은 유스케이스를 불러 같은 질의에 같은 결과를
낸다. 응답의 결과 항목은 MCP 결과 항목의 칸에 조각이 속한 그룹(`group_id`, `group`)을 더한 모델이고
도구 계약의 `format_version`은 싣지 않는다. MCP 검색 도구의 결과에는 그룹을 싣지 않는다. 질의는
저장하지 않고 로그에도 남기지 않는다(원칙 V). 로그에는 지연만 남는다.
"""

import logging
import time
from typing import Final
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from rag_engine.adapters.log_format import log_event
from rag_engine.app.search import SearchDeps, SearchRequest, search_documents
from rag_engine.domain.entities import SearchHit
from rag_engine.domain.errors import InvalidArgument, InvalidInput
from rag_engine.server.api_version import API_VERSION
from rag_engine.server.problems import ProblemDetails, SearchUnavailableProblem
from rag_engine.server.request_context import request_id_of
from rag_engine.server.search_tool import search_result_of
from rag_engine.server.tool_models import SearchResult

logger = logging.getLogger(__name__)

_MS_PER_SECOND: Final = 1000.0
_RESPONSES: dict[int | str, dict[str, object]] = {
    404: {
        "model": ProblemDetails,
        "description": "그 UUID의 지식베이스가 없다(`knowledge_base_not_found`)",
    },
    503: {
        "model": SearchUnavailableProblem,
        "description": (
            "지금은 검색을 마치지 못했다(`search_unavailable`). 임베딩 서버, 리랭커,"
            " 데이터베이스, Qdrant를 쓸 수 없거나 검색 시간 한도를 넘긴 때 따위다. 까닭을 가를 수"
            " 있으면 `cause`를 싣는다"
        ),
    },
}


class SearchTestRequest(BaseModel):
    """검색 시험의 본문. 칸의 뜻과 값의 범위 판정은 MCP `search` 도구의 입력을 따르지만 입력의
    모양은 같지 않다. 거르는 조건이 `filter` 객체가 아니라 평평한 칸이고(그룹은 `groups`),
    `knowledge_base`는 비울 수 없고, 시각 칸이 받는 글의 꼴이 MCP 도구와 달라 오프셋이 붙은
    시각으로 보낸다. 결과 수 `top_k`를 비우면 서버의 기본값을 쓴다. `min_score`를 비우면
    지식베이스의 기본값을 따른다."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    query: str = Field(min_length=1, description="찾을 질문. 저장하지도 로그에 남기지도 않는다")
    knowledge_base: UUID = Field(description="찾을 지식베이스의 UUID")
    groups: list[UUID] | None = Field(
        default=None,
        description=(
            "이 그룹의 문서에서만 찾는다. 그룹의 UUID는 지식베이스 목록의 groups에서 얻는다."
            " 비우거나 주지 않으면 그 지식베이스의 모든 그룹에서 찾는다. 없는 그룹의 UUID는"
            " 오류 없이 어느 문서에도 맞지 않는다(없는 UUID만 주면 빈 결과다). 뜻은 MCP 검색"
            " 도구의 filter.groups와 같다"
        ),
    )
    top_k: int | None = Field(default=None, description="결과 수의 상한. 비우면 서버의 기본값")
    min_score: float | None = Field(
        default=None,
        description="이 값보다 리랭크 점수가 낮은 결과를 뺀다(0 이상 1 이하). 비우면 기본값",
    )
    updated_after: AwareDatetime | None = Field(
        default=None, description="문서의 갱신일이 이 시각 이후(포함)인 결과만. 오프셋이 붙은 시각"
    )
    updated_before: AwareDatetime | None = Field(
        default=None,
        description="문서의 갱신일이 이 시각 이전(제외)인 결과만. 오프셋이 붙은 시각",
    )


class SearchTestResult(SearchResult):
    """검색 시험의 결과 항목. MCP 검색 도구의 결과 항목에 조각이 속한 그룹을 더한 것이다."""

    group_id: UUID = Field(description="조각이 속한 그룹의 UUID")
    group: str = Field(description="조각이 속한 그룹의 이름")


class SearchTestResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    knowledge_base_id: UUID = Field(description="검색에 쓴 지식베이스의 UUID")
    knowledge_base: str = Field(description="검색에 쓴 지식베이스의 이름")
    results: list[SearchTestResult] = Field(
        description=(
            "점수 순의 결과. MCP 검색 도구의 결과 항목의 칸에 그룹(group_id, group)을 더한"
            " 모델이다. 현재 색인 버전이 없으면 빈 배열이다"
        )
    )
    took_ms: float = Field(description="서버가 잰 검색 전체 시간(ms)")


def _result_of(hit: SearchHit, rank: int) -> SearchTestResult:
    # `dict(모델)`은 칸 이름과 값(안쪽 모델은 모델 그대로)의 쌍이라 덤프해서 다시 검증하는 왕복이
    # 없다.
    return SearchTestResult(
        **dict(search_result_of(hit, rank)), group_id=hit.group_id, group=hit.group
    )


def build_admin_search_router(deps: SearchDeps, *, default_top_k: int) -> APIRouter:
    router = APIRouter(prefix=f"/api/{API_VERSION}/admin")

    @router.post("/search", responses=_RESPONSES, operation_id="search_documents")
    async def search_test(body: SearchTestRequest, request: Request) -> SearchTestResponse:
        started = time.perf_counter()
        try:
            found = await search_documents(
                deps,
                SearchRequest(
                    query=body.query,
                    top_k=default_top_k if body.top_k is None else body.top_k,
                    knowledge_base=body.knowledge_base,
                    # 이 경로는 로그인한 운영자와 admin 토큰만 연다(권한 표가 읽기 토큰을 403으로
                    # 막는다). admin 토큰에는 지식베이스 범위를 줄 수 없으므로(`app/tokens.py`의
                    # 발급 검사) 비운 범위, 곧 모든 지식베이스가 맞다. 그룹은 요청이 준 것만으로
                    # 거른다(비우면 거르지 않는다).
                    allowed_knowledge_base_ids=(),
                    groups=None if body.groups is None else tuple(body.groups),
                    updated_after=body.updated_after,
                    updated_before=body.updated_before,
                    min_score=body.min_score,
                ),
            )
        except InvalidArgument as error:
            # 유스케이스가 틀린 칸을 가리키면 요청 본문의 그 칸을 가리키는 422로 낸다.
            raise InvalidInput((error.field,), "invalid_argument", str(error)) from None
        took_ms = (time.perf_counter() - started) * _MS_PER_SECOND
        log_event(
            logger,
            "search",
            request_id=request_id_of(request.scope),
            duration_ms=took_ms,
            embedding_ms=found.timings.embedding_ms,
            sql_ms=found.timings.sql_ms,
            rerank_ms=found.timings.rerank_ms,
        )
        return SearchTestResponse(
            knowledge_base_id=found.knowledge_base_id,
            knowledge_base=found.knowledge_base,
            results=[_result_of(hit, rank) for rank, hit in enumerate(found.hits, start=1)],
            took_ms=took_ms,
        )

    return router
