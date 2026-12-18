"""그룹의 관리 API(group-kb 명세 "관리 API", 스토리 2~14, 68). 목록, 생성, 하나, 수정, 삭제 다섯
경로이고 모두 로그인한 운영자(시스템 관리자와 관리자)와 관리 토큰이 부른다.

경로의 `group_id`는 UUID다. 이름은 사람이 읽는 글자라 언제든 고칠 수 있고, 프로그램은 UUID로
가리킨다. 생성은 201과 만든 것의 전체 응답을 내고, 수정은 보낸 칸만 고쳐 200과 고친 뒤의 전체 응답을
낸다. 이름은 저장하기 전에 다듬고(NFC, 앞뒤 공백, 이어진 공백) 1자 이상 50자 이하여야 한다. 어긋나면
422 `validation_error`이고 `loc`이 어긋난 칸을 가리킨다. 삭제는 문서와 가져오는 원천이 하나도 남지
않은 그룹만 하고(204) 남았으면 409 `group_not_empty`가 남은 것의 수와 보관 기간이 끝나는 때를
싣는다.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict, Field

from rag_engine.app.admin_groups import (
    create_group,
    delete_group,
    get_group,
    list_group_usages,
    update_group,
)
from rag_engine.domain.ports import UnitOfWork
from rag_engine.server.admin_models import GroupDetailResponse, GroupListResponse, GroupResponse
from rag_engine.server.api_version import API_VERSION
from rag_engine.server.problems import GroupNotEmptyProblem, ProblemDetails, ValidationProblem

_NOT_FOUND: dict[int | str, dict[str, object]] = {
    404: {"model": ProblemDetails, "description": "그 UUID의 그룹이 없다(`group_not_found`)"},
}
_WRITE_PROBLEMS: dict[int | str, dict[str, object]] = {
    409: {
        "model": ProblemDetails,
        "description": "같은 이름의 그룹이 이미 있다(`group_name_taken`)",
    },
    422: {
        "model": ValidationProblem,
        "description": (
            "이름이 1자 이상 50자 이하가 아니거나 줄 바꿈이나 UUID 모양의 글자를 담았다. 설명이 "
            "500자를 넘었다(`validation_error`)"
        ),
    },
}
_UPDATE_PROBLEMS: dict[int | str, dict[str, object]] = {**_NOT_FOUND, **_WRITE_PROBLEMS}
_DELETE_PROBLEMS: dict[int | str, dict[str, object]] = {
    **_NOT_FOUND,
    409: {
        "model": GroupNotEmptyProblem | ProblemDetails,
        "description": (
            "기본 그룹은 지울 수 없다(`group_protected`, 본문은 `ProblemDetails`). "
            "문서(임시 삭제해 보관 중인 것 포함)나 가져오는 원천(지운 뒤 보관 중인 것 포함)이 "
            "남았다(`group_not_empty`, 본문은 `GroupNotEmptyProblem`이라 남은 것의 수 넷과 "
            "보관 기간이 끝나는 때를 싣는다)"
        ),
    },
}


class CreateGroupRequest(BaseModel):
    """그룹 생성의 본문."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[
        str,
        Field(
            description=(
                "그룹 이름. 저장하기 전에 다듬는다(NFC, 앞뒤 공백, 이어진 공백). 다듬은 이름은 1자 "
                "이상 50자 이하이고 줄 바꿈이나 UUID 모양의 글자를 담지 않는다. 같은 이름의 그룹이 "
                "있으면 409다. 대소문자는 가린다"
            )
        ),
    ]
    description: Annotated[str, Field(description="그룹의 설명. 500자 이하이고 비어도 된다")] = ""


class UpdateGroupRequest(BaseModel):
    """그룹 수정의 본문. 보낸 칸만 고친다."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[
        str | None,
        Field(description="새 이름. 규칙은 생성과 같다. 적지 않으면 그대로 둔다"),
    ] = None
    description: Annotated[
        str | None,
        Field(description="새 설명. 빈 글자는 설명을 비운다. 적지 않으면 그대로 둔다"),
    ] = None


def build_admin_group_router(unit_of_work: UnitOfWork, retention_days: int) -> APIRouter:
    router = APIRouter(prefix=f"/api/{API_VERSION}/admin")

    @router.get("/groups", operation_id="list_groups")
    async def groups() -> GroupListResponse:
        found = await list_group_usages(unit_of_work)
        return GroupListResponse(groups=[GroupResponse.of(usage) for usage in found])

    @router.post("/groups", status_code=201, responses=_WRITE_PROBLEMS, operation_id="create_group")
    async def create(body: CreateGroupRequest) -> GroupDetailResponse:
        usage = await create_group(unit_of_work, body.name, body.description)
        return GroupDetailResponse.detail_of(usage, retention_days)

    @router.get("/groups/{group_id}", responses=_NOT_FOUND, operation_id="get_group")
    async def group(group_id: UUID) -> GroupDetailResponse:
        return GroupDetailResponse.detail_of(
            await get_group(unit_of_work, group_id), retention_days
        )

    @router.patch("/groups/{group_id}", responses=_UPDATE_PROBLEMS, operation_id="update_group")
    async def update(group_id: UUID, body: UpdateGroupRequest) -> GroupDetailResponse:
        usage = await update_group(
            unit_of_work, group_id, name=body.name, description=body.description
        )
        return GroupDetailResponse.detail_of(usage, retention_days)

    @router.delete(
        "/groups/{group_id}",
        status_code=204,
        responses=_DELETE_PROBLEMS,
        operation_id="delete_group",
    )
    async def delete(group_id: UUID) -> Response:
        await delete_group(unit_of_work, group_id, retention_days=retention_days)
        return Response(status_code=204)

    return router
