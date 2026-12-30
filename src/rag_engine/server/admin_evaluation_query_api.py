"""평가 세트의 질의 관리 API(eval-screen 명세 "관리 API"). 관리자, 시스템 관리자, 관리 토큰이
부른다(`operate`). 경로의 `v1`이 버전이다(원칙 VII). 평가는 MCP로 열지 않는다.

`GET /evaluation-sets/{set_id}/queries`는 세트 안의 차례로 내고 `limit`과 `after`(질의의 ID)로 이어
읽으며 문체, 꼬리표, 꼬리표 없음, 기대 근거의 방식, 확인 필요만으로 거른다. `POST …`는 맨 뒤에
추가하고 201, `GET …/{query_id}`는 하나를 내고, `PUT …/{query_id}`는 통째로 바꾸고, `DELETE …`는
삭제하고 204다. `POST /evaluation-query-style-preview`는 저장하지 않고 문체만 추정하고,
`GET /evaluation-options`는 화면이 미리 알아야 하는 한도, 리랭커 서버의 유무, 관련성을 판정할 LLM이
설정됐는지와 그 모델의 이름을 낸다. LLM의 주소와 키는 내지 않는다.

추가와 수정은 새로 적은 기대 근거가 지금 문서와 맞지 않으면 422로 거절하고 어느 것인지 알린다.
읽는 경로는 기대 근거마다 맞지 않는 까닭을 싣는다.

받은 글은 로그에 남기지 않는다(원칙 V).
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from rag_engine.app.evaluation_queries import (
    CheckedQuery,
    QueryDraft,
    create_evaluation_query,
    delete_evaluation_query,
    get_evaluation_query,
    list_evaluation_queries,
    list_queries_to_check,
    preview_query_style,
    update_evaluation_query,
)
from rag_engine.app.evaluation_runs import count_evaluation_queue
from rag_engine.domain.evaluation_queries import (
    EvidenceKind,
    ExpectedEvidence,
    QueryFilter,
    QueryStyle,
    TagPresence,
)
from rag_engine.domain.evidence_check import EvidenceProblem
from rag_engine.domain.ports import QueryStyleEstimator, UnitOfWork
from rag_engine.server.admin_api import DEFAULT_LIMIT, After, Limit
from rag_engine.server.api_version import API_VERSION
from rag_engine.server.problems import (
    EvidenceRefusedProblem,
    ProblemDetails,
    TooManyQueriesProblem,
    ValidationProblem,
)

_QUERY_DESCRIPTION = "질의의 글. 앞뒤 공백을 떼고 1자 이상 1,000자 이하다"
_SOURCE_DESCRIPTION = "문서를 가진 원천의 이름"
_KEY_DESCRIPTION = "그 원천 안의 문서 키"
_SET_NOT_FOUND: dict[int | str, dict[str, object]] = {
    404: {
        "model": ProblemDetails,
        "description": "그런 평가 세트가 없다(`evaluation_set_not_found`)",
    }
}
_QUERY_NOT_FOUND: dict[int | str, dict[str, object]] = {
    404: {
        "model": ProblemDetails,
        "description": "그런 평가 세트가 없거나(`evaluation_set_not_found`) 그 세트에 그런 질의가 "
        "없다(`evaluation_query_not_found`)",
    }
}
_EVIDENCE_REFUSED_DESCRIPTION = (
    "새로 적은 기대 근거가 지금 문서와 맞지 않거나(문서가 없거나 삭제됐으면 "
    "`evidence_document_not_found`, 글귀가 문서에 없으면 `passage_not_in_document`, 쪽이 문서에 "
    "없으면 `page_not_in_document`. 본문은 `EvidenceRefusedProblem`이라 어느 기대 근거인지 싣는다)"
)
_CREATE_REFUSED: dict[int | str, dict[str, object]] = {
    422: {
        "model": TooManyQueriesProblem | EvidenceRefusedProblem | ValidationProblem,
        "description": "추가하면 질의 수의 상한을 넘거나(`too_many_queries`, 본문은 "
        "`TooManyQueriesProblem`이라 상한과 넘은 수를 싣는다) "
        f"{_EVIDENCE_REFUSED_DESCRIPTION} 입력이 올바르지 않다(`validation_error`)",
    }
}
_UPDATE_REFUSED: dict[int | str, dict[str, object]] = {
    422: {
        "model": EvidenceRefusedProblem | ValidationProblem,
        "description": f"{_EVIDENCE_REFUSED_DESCRIPTION} 입력이 올바르지 않다(`validation_error`). "
        "저장돼 있던 그대로인 기대 근거는 문서와 맞지 않아도 거절하지 않는다",
    }
}


class PassageEvidenceRequest(BaseModel):
    """글귀로 정하는 기대 근거."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["passage"]
    source: Annotated[str, Field(description=_SOURCE_DESCRIPTION)]
    key: Annotated[str, Field(description=_KEY_DESCRIPTION)]
    passage: Annotated[
        str, Field(description="문서에 있어야 하는 글귀. 앞뒤 공백을 떼고 1자 이상 2,000자 이하다")
    ]

    def evidence(self) -> ExpectedEvidence:
        return ExpectedEvidence(self.source, self.key, EvidenceKind.PASSAGE, passage=self.passage)


class PageEvidenceRequest(BaseModel):
    """쪽으로 정하는 기대 근거."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["page"]
    source: Annotated[str, Field(description=_SOURCE_DESCRIPTION)]
    key: Annotated[str, Field(description=_KEY_DESCRIPTION)]
    page: Annotated[int, Field(strict=True, description="문서의 쪽. 1 이상의 정수다")]

    def evidence(self) -> ExpectedEvidence:
        return ExpectedEvidence(self.source, self.key, EvidenceKind.PAGE, page=self.page)


class DocumentEvidenceRequest(BaseModel):
    """문서만으로 정하는 기대 근거."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["document"]
    source: Annotated[str, Field(description=_SOURCE_DESCRIPTION)]
    key: Annotated[str, Field(description=_KEY_DESCRIPTION)]

    def evidence(self) -> ExpectedEvidence:
        return ExpectedEvidence(self.source, self.key, EvidenceKind.DOCUMENT)


type EvidenceRequest = Annotated[
    PassageEvidenceRequest | PageEvidenceRequest | DocumentEvidenceRequest,
    Field(discriminator="kind"),
]


class EvaluationQueryRequest(BaseModel):
    """질의의 추가와 수정의 본문. 수정은 통째로 바꾸므로 적지 않은 칸은 비운 것이다."""

    model_config = ConfigDict(extra="forbid")

    query: Annotated[str, Field(description=_QUERY_DESCRIPTION)]
    style: Annotated[
        QueryStyle | None,
        Field(
            description="문체. 비우면 글에서 추정한다. 수정에서도 같아서, 추정한 값으로 두려면 "
            "응답의 style_auto가 true인 style을 되돌려 보내지 않는다"
        ),
    ] = None
    tags: Annotated[
        list[str],
        Field(
            description="꼬리표. 하나가 1자 이상 50자 이하이고 쉼표와 줄 바꿈이 없으며 20개까지다. "
            "같은 것은 합친다"
        ),
    ] = Field(default_factory=list)
    evidence: Annotated[
        list[EvidenceRequest],
        Field(description="기대 근거. 1개 이상 20개 이하이고 같은 것은 합친다"),
    ]

    def draft(self) -> QueryDraft:
        return QueryDraft(
            query=self.query,
            style=self.style,
            tags=self.tags,
            evidence=[item.evidence() for item in self.evidence],
        )


class EvidenceResponse(BaseModel):
    """기대 근거 하나."""

    model_config = ConfigDict(frozen=True)

    kind: EvidenceKind = Field(description="정하는 방식")
    source: str = Field(description=_SOURCE_DESCRIPTION)
    key: str = Field(description=_KEY_DESCRIPTION)
    passage: str | None = Field(description="글귀. 글귀 방식이 아니면 null")
    page: int | None = Field(description="쪽. 쪽 방식이 아니면 null")
    document_id: UUID | None = Field(
        description="그 원천의 그 키의 문서가 지금 있으면 그 UUID. 원천이나 문서가 삭제됐거나 "
        "없으면 null"
    )
    problem: EvidenceProblem | None = Field(
        description="지금 문서와 맞지 않는 까닭. 맞으면 null. 여럿에 걸리면 하나만 싣는다. "
        "`document_not_in_knowledge_base`는 이 평가 세트로 가장 최근에 평가를 시작한 지식베이스에 "
        "대어 보고, 평가를 돌린 적이 없으면 나오지 않는다. 까닭은 뒤에 늘 수 있다"
    )


class EvaluationQueryResponse(BaseModel):
    """평가 세트의 질의 하나."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    query: str = Field(description="질의의 글")
    style: QueryStyle = Field(description="문체")
    style_auto: bool = Field(description="문체를 글에서 추정했는지. 사람이 골랐으면 false")
    tags: list[str] = Field(description="꼬리표")
    evidence: list[EvidenceResponse] = Field(description="기대 근거")

    @staticmethod
    def of(checked: CheckedQuery) -> "EvaluationQueryResponse":
        query = checked.query
        return EvaluationQueryResponse(
            id=query.id,
            query=query.query,
            style=query.style,
            style_auto=query.style_auto,
            tags=list(query.tags),
            evidence=[
                EvidenceResponse(
                    kind=item.kind,
                    source=item.source,
                    key=item.key,
                    passage=item.passage,
                    page=item.page,
                    document_id=checked.document_id_of(item),
                    problem=checked.problem_of(item),
                )
                for item in query.evidence
            ],
        )


class EvaluationQueryListResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    evaluation_queries: list[EvaluationQueryResponse]


class QueryStylePreviewRequest(BaseModel):
    """문체 추정해 보기의 본문."""

    model_config = ConfigDict(extra="forbid")

    query: Annotated[str, Field(description=_QUERY_DESCRIPTION)]


class QueryStylePreviewResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    style: QueryStyle = Field(description="추정한 문체")


class EvaluationOptionsResponse(BaseModel):
    """평가 화면이 미리 알아야 하는 것."""

    model_config = ConfigDict(frozen=True)

    max_queries: int = Field(description="평가 세트 하나의 질의 수 상한")
    retention_days: int = Field(description="평가 실행을 보관하는 날수")
    reranker_installed: bool = Field(description="설치에 리랭커 서버가 있는지")
    running_evaluations: int = Field(description="설치 전체에서 지금 도는 평가와 판정의 수")
    waiting_evaluations: int = Field(description="설치 전체에서 기다리는 평가와 판정의 수")
    judge_configured: bool = Field(
        description="관련성을 판정할 LLM이 설정됐는지. 주소와 모델과 키가 모두 있어야 참이다"
    )
    judge_model: str | None = Field(
        description="관련성을 판정할 LLM의 모델 이름. 설정되지 않았으면 비운다"
    )


@dataclass(frozen=True, slots=True)
class EvaluationOptions:
    """설치의 설정에서 온 값. `judge_model`은 판정기의 설정 셋이 모두 있을 때만 채운다. 판정기의
    주소와 키는 여기에 들이지 않는다(원칙 V)."""

    max_queries: int
    retention_days: int
    reranker_installed: bool
    judge_model: str | None


def build_admin_evaluation_query_router(
    unit_of_work: UnitOfWork,
    estimate_style: QueryStyleEstimator,
    clock: Callable[[], datetime],
    options: EvaluationOptions,
) -> APIRouter:
    router = APIRouter(prefix=f"/api/{API_VERSION}/admin")
    queries_path = "/evaluation-sets/{set_id}/queries"
    query_path = "/evaluation-sets/{set_id}/queries/{query_id}"

    @router.get(queries_path, responses=_SET_NOT_FOUND, operation_id="list_evaluation_queries")
    async def evaluation_queries(
        set_id: UUID,
        *,
        style: Annotated[QueryStyle | None, Query(description="이 문체의 질의만")] = None,
        tag: Annotated[
            str | None,
            Query(description="이 꼬리표가 붙은 질의만", min_length=1, pattern=r"^[^\x00]+$"),
        ] = None,
        untagged: Annotated[bool, Query(description="꼬리표가 없는 질의만")] = False,
        evidence_kind: Annotated[
            EvidenceKind | None, Query(description="이 방식의 기대 근거가 하나라도 있는 질의만")
        ] = None,
        needs_check: Annotated[
            bool, Query(description="지금 문서와 맞지 않는 기대 근거가 하나라도 있는 질의만")
        ] = False,
        limit: Limit = DEFAULT_LIMIT,
        after: After = None,
    ) -> EvaluationQueryListResponse:
        presence = TagPresence.UNTAGGED if untagged else TagPresence.ANY
        query_filter = QueryFilter(
            style=style, tag=tag, presence=presence, evidence_kind=evidence_kind
        )
        read = list_queries_to_check if needs_check else list_evaluation_queries
        found = await read(unit_of_work, set_id, query_filter, limit, after)
        return EvaluationQueryListResponse(
            evaluation_queries=[EvaluationQueryResponse.of(item) for item in found]
        )

    @router.post(
        queries_path,
        status_code=201,
        responses={**_SET_NOT_FOUND, **_CREATE_REFUSED},
        operation_id="create_evaluation_query",
    )
    async def create(set_id: UUID, body: EvaluationQueryRequest) -> EvaluationQueryResponse:
        created = await create_evaluation_query(
            unit_of_work,
            estimate_style,
            set_id,
            body.draft(),
            max_queries=options.max_queries,
            now=clock(),
        )
        return EvaluationQueryResponse.of(created)

    @router.get(query_path, responses=_QUERY_NOT_FOUND, operation_id="get_evaluation_query")
    async def evaluation_query(set_id: UUID, query_id: UUID) -> EvaluationQueryResponse:
        return EvaluationQueryResponse.of(
            await get_evaluation_query(unit_of_work, set_id, query_id)
        )

    @router.put(
        query_path,
        responses={**_QUERY_NOT_FOUND, **_UPDATE_REFUSED},
        operation_id="update_evaluation_query",
    )
    async def update(
        set_id: UUID, query_id: UUID, body: EvaluationQueryRequest
    ) -> EvaluationQueryResponse:
        changed = await update_evaluation_query(
            unit_of_work, estimate_style, set_id, query_id, body.draft(), now=clock()
        )
        return EvaluationQueryResponse.of(changed)

    @router.delete(
        query_path,
        status_code=204,
        responses=_QUERY_NOT_FOUND,
        operation_id="delete_evaluation_query",
    )
    async def delete(set_id: UUID, query_id: UUID) -> Response:
        await delete_evaluation_query(unit_of_work, set_id, query_id, now=clock())
        return Response(status_code=204)

    @router.post("/evaluation-query-style-preview", operation_id="preview_evaluation_query_style")
    async def preview_style(body: QueryStylePreviewRequest) -> QueryStylePreviewResponse:
        return QueryStylePreviewResponse(
            style=await preview_query_style(estimate_style, body.query)
        )

    @router.get("/evaluation-options", operation_id="get_evaluation_options")
    async def evaluation_options() -> EvaluationOptionsResponse:
        queue = await count_evaluation_queue(unit_of_work)
        return EvaluationOptionsResponse(
            running_evaluations=queue.running,
            waiting_evaluations=queue.waiting,
            max_queries=options.max_queries,
            retention_days=options.retention_days,
            reranker_installed=options.reranker_installed,
            judge_configured=options.judge_model is not None,
            judge_model=options.judge_model,
        )

    return router
