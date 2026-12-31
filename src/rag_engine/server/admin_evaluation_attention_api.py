"""평가의 "확인 필요" 목록의 관리 API(eval-screen 티켓 19, 명세 "관리 API"). 관리자, 시스템 관리자,
관리 토큰이 부른다(`operate`). 평가는 MCP로 열지 않는다.

`GET /evaluation-attention`은 일정으로 돈 평가 가운데 떨어졌거나 실패한 것을 읽을 때마다 가려 낸다.
대시보드의 응답(`evaluation_attention`)도 같은 항목을 싣는다. 평가 세트의 "확인 필요"(맞지 않는
기대 근거)는 여기에 들지 않는다.
"""

from fastapi import APIRouter

from rag_engine.app.evaluation_attention import list_evaluation_attention
from rag_engine.domain.ports import UnitOfWork
from rag_engine.server.admin_evaluation_attention_models import (
    EvaluationAttentionListResponse,
    EvaluationAttentionResponse,
)
from rag_engine.server.api_version import API_VERSION


def build_admin_evaluation_attention_router(unit_of_work: UnitOfWork) -> APIRouter:
    router = APIRouter(prefix=f"/api/{API_VERSION}/admin")

    @router.get("/evaluation-attention", operation_id="list_evaluation_attention")
    async def attention() -> EvaluationAttentionListResponse:
        found = await list_evaluation_attention(unit_of_work)
        return EvaluationAttentionListResponse(
            evaluation_attention=[EvaluationAttentionResponse.of(item) for item in found]
        )

    return router
