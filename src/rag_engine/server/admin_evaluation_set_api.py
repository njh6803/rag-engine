"""평가 세트의 관리 API(eval-screen 명세 "관리 API"). 관리자, 시스템 관리자, 관리 토큰이 부른다
(`operate`). 경로의 `v1`이 버전이다(원칙 VII). 평가는 MCP로 열지 않는다.

`GET /evaluation-sets`는 최근에 만든 세트부터 내고 `limit`과 `after`로 이어 읽는다.
`POST /evaluation-sets`는 질의가 없는 세트를 만들고 201, `PATCH /evaluation-sets/{set_id}`는 이름과
설명 가운데 보낸 것만 고치고("수정한 때"는 그대로다), `DELETE …`는 세트를 삭제하고 204다. 세트에
딸린 질의와 기대 근거, 평가 실행과 평가 일정도 함께 삭제된다.
"""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict, Field

from rag_engine.app.evaluation_sets import (
    create_evaluation_set,
    delete_evaluation_set,
    get_evaluation_set,
    list_evaluation_sets,
    update_evaluation_set,
)
from rag_engine.domain.evaluation_sets import EvaluationSet
from rag_engine.domain.ports import UnitOfWork
from rag_engine.server.admin_api import DEFAULT_LIMIT, After, Limit
from rag_engine.server.api_version import API_VERSION
from rag_engine.server.problems import ProblemDetails

_NAME_DESCRIPTION = (
    "평가 세트의 이름. 저장하기 전에 다듬는다(NFC, 앞뒤 공백, 이어진 공백). 다듬은 이름은 1자 이상 "
    "100자 이하이고 줄 바꿈이나 탭 같은 제어 문자를 담지 않는다. 같은 이름의 세트가 "
    "있으면 409다. 대소문자는 가린다"
)
_NOT_FOUND: dict[int | str, dict[str, object]] = {
    404: {
        "model": ProblemDetails,
        "description": "그런 평가 세트가 없다(`evaluation_set_not_found`)",
    }
}
_NAME_TAKEN: dict[int | str, dict[str, object]] = {
    409: {
        "model": ProblemDetails,
        "description": "같은 이름의 평가 세트가 이미 있다(`evaluation_set_name_taken`)",
    }
}


class CreateEvaluationSetRequest(BaseModel):
    """평가 세트 생성의 본문."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, Field(description=_NAME_DESCRIPTION)]
    description: Annotated[str, Field(description="세트의 설명. 500자 이하이고 비어도 된다")] = ""


class UpdateEvaluationSetRequest(BaseModel):
    """평가 세트 수정의 본문. 보낸 칸만 고친다."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[
        str | None,
        Field(description="새 이름. 규칙은 생성과 같다. 적지 않으면 그대로 둔다"),
    ] = None
    description: Annotated[
        str | None,
        Field(description="새 설명. 빈 글자는 설명을 비운다. 적지 않으면 그대로 둔다"),
    ] = None


class EvaluationSetResponse(BaseModel):
    """평가 세트 하나."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    name: str = Field(description="평가 세트의 이름")
    description: str = Field(description="평가 세트의 설명")
    modified_at: datetime = Field(
        description="질의나 기대 근거가 마지막으로 바뀐 때(UTC). 이름과 설명의 수정은 세지 않는다"
    )
    created_at: datetime = Field(description="만든 때(UTC)")

    @staticmethod
    def of(evaluation_set: EvaluationSet) -> "EvaluationSetResponse":
        return EvaluationSetResponse(
            id=evaluation_set.id,
            name=evaluation_set.name,
            description=evaluation_set.description,
            modified_at=evaluation_set.modified_at,
            created_at=evaluation_set.created_at,
        )


class EvaluationSetListResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    evaluation_sets: list[EvaluationSetResponse]


def build_admin_evaluation_set_router(
    unit_of_work: UnitOfWork, clock: Callable[[], datetime]
) -> APIRouter:
    router = APIRouter(prefix=f"/api/{API_VERSION}/admin")

    @router.get("/evaluation-sets", operation_id="list_evaluation_sets")
    async def evaluation_sets(
        limit: Limit = DEFAULT_LIMIT, after: After = None
    ) -> EvaluationSetListResponse:
        found = await list_evaluation_sets(unit_of_work, limit, after)
        return EvaluationSetListResponse(
            evaluation_sets=[EvaluationSetResponse.of(item) for item in found]
        )

    @router.post(
        "/evaluation-sets",
        status_code=201,
        responses=_NAME_TAKEN,
        operation_id="create_evaluation_set",
    )
    async def create(body: CreateEvaluationSetRequest) -> EvaluationSetResponse:
        created = await create_evaluation_set(unit_of_work, body.name, body.description, clock())
        return EvaluationSetResponse.of(created)

    @router.get(
        "/evaluation-sets/{set_id}", responses=_NOT_FOUND, operation_id="get_evaluation_set"
    )
    async def evaluation_set(set_id: UUID) -> EvaluationSetResponse:
        return EvaluationSetResponse.of(await get_evaluation_set(unit_of_work, set_id))

    @router.patch(
        "/evaluation-sets/{set_id}",
        responses={**_NOT_FOUND, **_NAME_TAKEN},
        operation_id="update_evaluation_set",
    )
    async def update(set_id: UUID, body: UpdateEvaluationSetRequest) -> EvaluationSetResponse:
        changed = await update_evaluation_set(
            unit_of_work, set_id, name=body.name, description=body.description
        )
        return EvaluationSetResponse.of(changed)

    @router.delete(
        "/evaluation-sets/{set_id}",
        status_code=204,
        responses=_NOT_FOUND,
        operation_id="delete_evaluation_set",
    )
    async def delete(set_id: UUID) -> Response:
        await delete_evaluation_set(unit_of_work, set_id)
        return Response(status_code=204)

    return router
