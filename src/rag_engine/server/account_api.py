"""계정 관리 경로(admin 명세 "로그인과 계정의 경로", "계정 관리"). 이 파일이 여는 것은 다섯이다.
목록, 만들기, 비밀번호 링크 만들기, 비활성으로 바꾸기와 되돌리기, 잠금 풀기. 경로는
`/api/v1/accounts/` 아래에 둔다. 관리 API의 `/api/v1/admin/` 아래에 두면 API 포트의 프록시가
통째로 넘기는 경로에 들어 계정 관리가 API 포트에서 열린다.

로그인한 시스템 관리자만 부르고 인증 토큰으로는 열리지 않는다(권한 표 `manage_accounts`). 판정
차례는 `rag_engine.app.accounts`가 정한다. 이 파일은 그 일을 한 계정과 접속한 주소를 넘기고
`active` 값으로 비활성과 되돌리기를 가르는 일만 한다. 비밀번호 링크의 주소는 화면이 자기 주소로
조립하므로 서버는 토큰만 낸다.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Path, Request
from pydantic import BaseModel, ConfigDict, Field

from rag_engine.app.accounts import (
    AccountView,
    CreatedLink,
    create_account,
    create_password_link,
    disable_account,
    enable_account,
    list_accounts,
    unlock_account,
)
from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.operators import ACCOUNT_NAME_PATTERN, AccountState, OperatorTier
from rag_engine.server.api_version import API_VERSION
from rag_engine.server.auth_api import remote_address_of
from rag_engine.server.login_runtime import LoginRuntime
from rag_engine.server.principal import login_claims_of
from rag_engine.server.problems import ProblemDetails

# 경로에 든 이름은 소문자로 바꾸지 않고 규칙에 댄다. 어기면 422다.
type AccountNameInPath = Annotated[
    str,
    Path(
        pattern=f"^{ACCOUNT_NAME_PATTERN.pattern}$",
        description="계정 이름. 영문 소문자, 숫자, `.`, `_`, `-`로 3~32자이고 영문자나 숫자로 시작",
    ),
]

_NOT_FOUND: dict[int | str, dict[str, object]] = {
    404: {"model": ProblemDetails, "description": "그 이름의 계정이 없다(`account_not_found`)"}
}
_LINK_PROBLEMS: dict[int | str, dict[str, object]] = {
    **_NOT_FOUND,
    409: {
        "model": ProblemDetails,
        "description": (
            "시스템 관리자의 계정이다(`account_protected`)거나 비활성 계정이다(`account_disabled`)"
        ),
    },
}
_ACTIVE_PROBLEMS: dict[int | str, dict[str, object]] = {
    **_NOT_FOUND,
    409: {"model": ProblemDetails, "description": "시스템 관리자의 계정이다(`account_protected`)"},
}
_CREATE_PROBLEMS: dict[int | str, dict[str, object]] = {
    409: {
        "model": ProblemDetails,
        "description": "같은 이름의 계정이 이미 있다(`account_already_exists`)",
    }
}


class CreateAccountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(
        min_length=1,
        max_length=32,
        description="만들 계정의 이름. 영문 대문자는 소문자로 바꾼 뒤 규칙에 댄다",
    )


class SetAccountActiveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    active: bool = Field(description="참이면 활성으로 되돌리고 거짓이면 비활성으로 바꾼다")


class AccountSummary(BaseModel):
    name: str
    tier: OperatorTier = Field(description="계정의 단계")
    state: AccountState = Field(description="활성, 비활성, 비밀번호 미설정")
    locked_until: datetime | None = Field(description="지금 잠겨 있을 때 풀리는 시각. 아니면 null")
    created_at: datetime


class AccountListResponse(BaseModel):
    accounts: list[AccountSummary] = Field(
        description="시스템 관리자를 먼저, 나머지를 이름순으로 낸다. 비활성 계정도 든다"
    )


class PasswordLinkResponse(BaseModel):
    name: str
    link_token: str = Field(
        description="비밀번호 링크의 토큰. 이 응답에만 나오고 다시 볼 수 없다. 서버에는 해시만 둔다"
    )
    link_expires_at: datetime = Field(
        description="링크를 쓸 수 없게 되는 때(이 시각부터 못 쓴다). 만든 때부터 24시간 뒤"
    )


def _summary(view: AccountView) -> AccountSummary:
    return AccountSummary(
        name=view.name,
        tier=view.tier,
        state=view.state,
        locked_until=None if view.locked_until is None else view.locked_until.astimezone(UTC),
        created_at=view.created_at.astimezone(UTC),
    )


def _link_response(created: CreatedLink) -> PasswordLinkResponse:
    return PasswordLinkResponse(
        name=created.name,
        link_token=created.token,
        link_expires_at=created.expires_at.astimezone(UTC),
    )


def _acting_account(request: Request) -> str:
    """그 일을 한 시스템 관리자의 이름. 권한 표가 로그인한 요청만 지나 보내므로 없을 수 없지만,
    없으면 열지 않는다."""
    claims = login_claims_of(request.scope)
    if claims is None:
        raise RequestError(ErrorCode.UNAUTHENTICATED, "")
    return claims.name


def build_account_router(runtime: LoginRuntime) -> APIRouter:
    router = APIRouter(prefix=f"/api/{API_VERSION}/accounts")

    @router.get("", operation_id="list_accounts")
    async def list_all() -> AccountListResponse:
        """운영자 계정을 시스템 관리자를 먼저, 나머지를 이름순으로 낸다. 비활성 계정도 낸다."""
        views = await list_accounts(runtime.services)
        return AccountListResponse(accounts=[_summary(view) for view in views])

    @router.post("", status_code=201, responses=_CREATE_PROBLEMS, operation_id="create_account")
    async def create(body: CreateAccountRequest, request: Request) -> PasswordLinkResponse:
        """관리자의 계정을 만들고 첫 비밀번호 링크를 낸다. 계정에는 비밀번호가 없고(비밀번호
        미설정), 당사자가 링크로 정한다."""
        created = await create_account(
            runtime.services,
            raw_name=body.name,
            actor=_acting_account(request),
            remote_address=remote_address_of(request),
        )
        return _link_response(created)

    @router.post(
        "/{name}/link",
        status_code=201,
        responses=_LINK_PROBLEMS,
        operation_id="create_password_link",
    )
    async def create_link(name: AccountNameInPath, request: Request) -> PasswordLinkResponse:
        """비밀번호 링크를 다시 만든다. 앞의 쓰지 않은 링크는 못 쓰게 된다."""
        created = await create_password_link(
            runtime.services,
            name=name,
            actor=_acting_account(request),
            remote_address=remote_address_of(request),
        )
        return _link_response(created)

    @router.put(
        "/{name}/active",
        status_code=204,
        responses=_ACTIVE_PROBLEMS,
        operation_id="set_account_active",
    )
    async def set_active(
        name: AccountNameInPath, body: SetAccountActiveRequest, request: Request
    ) -> None:
        """계정을 비활성으로 바꾸거나 활성으로 되돌린다. 이미 그 상태면 아무것도 바꾸지 않고
        204다. 시스템 관리자의 계정에는 `active` 값과 상관없이 409 `account_protected`다."""
        actor = _acting_account(request)
        remote_address = remote_address_of(request)
        if body.active:
            await enable_account(
                runtime.services, name=name, actor=actor, remote_address=remote_address
            )
        else:
            await disable_account(
                runtime.services, name=name, actor=actor, remote_address=remote_address
            )

    @router.post(
        "/{name}/unlock", status_code=204, responses=_NOT_FOUND, operation_id="unlock_account"
    )
    async def unlock(name: AccountNameInPath, request: Request) -> None:
        """틀린 횟수와 잠금을 지운다. 잠기지 않은 계정과 시스템 관리자의 계정에도 204다."""
        await unlock_account(
            runtime.services,
            name=name,
            actor=_acting_account(request),
            remote_address=remote_address_of(request),
        )

    return router
