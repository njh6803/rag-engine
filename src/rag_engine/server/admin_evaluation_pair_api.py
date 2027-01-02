"""짝과 두 실행 비교의 관리 API(eval-screen 티켓 12, 명세 "관리 API"). 관리자, 시스템 관리자, 관리
토큰이 부른다(`operate`).

`GET /evaluation-pairs`는 실행이나 일정이 하나라도 있는 평가 세트와 지식베이스의 짝을 낸다.
`GET /evaluation-pairs/{set_id}/{knowledge_base_id}`는 짝 하나의 기준 실행, 대기 중이거나 도는
평가, 최근에 걸린 시간, 일정을 내고 실행이 없는 짝에도 답한다. `GET /evaluation-comparisons`는
끝까지 돈 두 실행을 견준다. 기준 실행을 정하는 경로는 실행의 라우터에 있다.
"""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query
from fastapi.exceptions import RequestValidationError

from rag_engine.app.evaluation_comparison import compare_evaluations
from rag_engine.app.evaluation_pairs import get_evaluation_pair, list_evaluation_pairs
from rag_engine.domain.errors import InvalidInput
from rag_engine.domain.ports import UnitOfWork
from rag_engine.server.admin_evaluation_pair_models import (
    EvaluationComparisonResponse,
    EvaluationPairListResponse,
    EvaluationPairResponse,
    EvaluationPairSummaryResponse,
)
from rag_engine.server.api_version import API_VERSION
from rag_engine.server.problems import ProblemDetails, ValidationProblem

_PAIR_NOT_FOUND: dict[int | str, dict[str, object]] = {
    404: {
        "model": ProblemDetails,
        "description": "그런 평가 세트(`evaluation_set_not_found`)나 지식베이스"
        "(`knowledge_base_not_found`)가 없다",
    }
}
_COMPARISON_PROBLEMS: dict[int | str, dict[str, object]] = {
    404: {
        "model": ProblemDetails,
        "description": "그런 평가 실행이 없다(`evaluation_run_not_found`)",
    },
    409: {
        "model": ProblemDetails,
        "description": "끝까지 돌지 않은 평가다(`evaluation_not_completed`)",
    },
    422: {
        "model": ValidationProblem,
        "description": "두 실행이 모두 잰 단계가 아니거나 입력이 올바르지 않다(`validation_error`)",
    },
}


def build_admin_evaluation_pair_router(unit_of_work: UnitOfWork) -> APIRouter:
    router = APIRouter(prefix=f"/api/{API_VERSION}/admin")

    @router.get("/evaluation-pairs", operation_id="list_evaluation_pairs")
    async def evaluation_pairs() -> EvaluationPairListResponse:
        return EvaluationPairListResponse(
            evaluation_pairs=[
                EvaluationPairSummaryResponse.of(summary)
                for summary in await list_evaluation_pairs(unit_of_work)
            ]
        )

    @router.get(
        "/evaluation-pairs/{set_id}/{knowledge_base_id}",
        responses=_PAIR_NOT_FOUND,
        operation_id="get_evaluation_pair",
    )
    async def evaluation_pair(set_id: UUID, knowledge_base_id: UUID) -> EvaluationPairResponse:
        return EvaluationPairResponse.of(
            await get_evaluation_pair(unit_of_work, set_id, knowledge_base_id)
        )

    @router.get(
        "/evaluation-comparisons",
        responses=_COMPARISON_PROBLEMS,
        operation_id="compare_evaluations",
    )
    async def comparison(
        left_run_id: Annotated[UUID, Query(description="왼쪽 실행(흔히 앞의 것)")],
        right_run_id: Annotated[UUID, Query(description="오른쪽 실행")],
        stage: Annotated[
            Literal["vector", "keyword", "fused", "rerank", "min_score"] | None,
            Query(
                description="견줄 단계. 적지 않으면 두 실행이 모두 잰 단계 가운데 "
                "참고 단계(`min_score`)를 뺀 가장 뒤의 것"
            ),
        ] = None,
    ) -> EvaluationComparisonResponse:
        try:
            compared = await compare_evaluations(unit_of_work, left_run_id, right_run_id, stage)
        except InvalidInput as error:
            # 유스케이스는 입력 칸의 이름만 알고, 이 입력은 요청의 질의다.
            raise RequestValidationError(
                [{"type": error.kind, "loc": ("query", *error.loc), "msg": str(error)}]
            ) from None
        return EvaluationComparisonResponse.of(compared)

    return router
