"""로그인 경로(admin 명세 "로그인과 계정의 경로", "로그인", "로그인 상태"). 이 파일이 여는 것은
일곱이다. 로그인, 갱신, 로그아웃, 링크로 비밀번호 정하기, 내 비밀번호 바꾸기, 지금 누구인지, 첫 계정
확인. 경로는 `/api/v1/auth/` 아래에 둔다. 관리 API의 `/api/v1/admin/` 아래에 두면 API 포트의
프록시가 통째로 넘기는 경로에 들어 로그인이 API 포트에서 열린다.

판정 차례는 `rag_engine.app.login`(로그인, 갱신, 로그아웃)과 `rag_engine.app.passwords`(비밀번호
정하기와 바꾸기)가 정한다. 이 파일은 쿠키를 심고 지우는 일과 접속한 주소를 읽는 일만 한다.
접속한 주소는 `X-Forwarded-For` 머리가 꼭 하나이고 값이 IP 주소로 읽힐 때만 남기고 그 밖에는
비운다. `X-Real-IP`와 `X-Forwarded-Host`는 읽지 않는다.
"""

import ipaddress

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from rag_engine.app.login import LoggedIn, log_in, log_out, needs_first_account, refresh_login
from rag_engine.app.passwords import change_my_password, set_password_by_link
from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.operators import OperatorTier
from rag_engine.domain.ports import UnitOfWork
from rag_engine.server.api_version import API_VERSION
from rag_engine.server.login_cookies import (
    REFRESH_COOKIE,
    clearing_cookie_lines,
    request_cookie,
    session_cookie_lines,
)
from rag_engine.server.login_runtime import LoginRuntime
from rag_engine.server.principal import login_claims_of
from rag_engine.server.problem_response import problem_response
from rag_engine.server.problems import ProblemDetails
from rag_engine.server.request_context import request_id_of

_SET_PASSWORD_PROBLEMS: dict[int | str, dict[str, object]] = {
    404: {
        "model": ProblemDetails,
        "description": (
            "링크가 없거나 이미 쓰였거나 기한이 지났거나 못 쓰게 한 것이다(`link_unusable`)"
        ),
    }
}
_CHANGE_PASSWORD_PROBLEMS: dict[int | str, dict[str, object]] = {
    409: {"model": ProblemDetails, "description": "계정이 잠겨 있다(`account_locked`)"}
}


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(
        min_length=1, max_length=32, description="계정 이름. 영문 대문자는 소문자로 본다"
    )
    password: str = Field(min_length=1, max_length=1024, description="비밀번호")


class SetPasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(
        min_length=1, max_length=256, description="비밀번호 링크의 토큰(주소의 `#` 뒤)"
    )
    password: str = Field(min_length=1, max_length=1024, description="정할 비밀번호")


class ChangePasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(min_length=1, max_length=1024, description="지금 비밀번호")
    new_password: str = Field(min_length=1, max_length=1024, description="새 비밀번호")


class MeResponse(BaseModel):
    name: str = Field(description="로그인한 계정의 이름")
    tier: OperatorTier = Field(description="계정의 단계")
    token_minutes: int = Field(description="짧은 JWT의 수명(분). 화면이 끊김 안내에 쓴다")
    max_upload_mb: int = Field(description="올릴 수 있는 파일의 크기 상한(MiB)")


class SetupResponse(BaseModel):
    needs_first_account: bool = Field(description="운영자 계정이 하나도 없으면 참")


def remote_address_of(request: Request) -> str | None:
    """`X-Forwarded-For`가 한 줄이고 쉼표 없이 IP 하나일 때만 그 주소를 낸다."""
    values = request.headers.getlist("x-forwarded-for")
    if len(values) != 1:
        return None
    candidate = values[0].strip()
    try:
        address = ipaddress.ip_address(candidate)
    except ValueError:
        return None
    # `fe80::1%eth0`처럼 범위 식별자(`%` 뒤의 글)가 붙은 글은 파이썬이 IP로 읽지만, 그 글은 보내는
    # 쪽이 마음대로 지을 수 있어 기록에 남기지 않는다.
    if isinstance(address, ipaddress.IPv6Address) and address.scope_id is not None:
        return None
    return str(address)


def _plant_session_cookies(response: Response, logged_in: LoggedIn) -> None:
    for line in session_cookie_lines(
        logged_in.access_token, logged_in.refresh_token, logged_in.refresh_max_age
    ):
        response.headers.append("set-cookie", line)


def _rejected_refresh(request: Request, error: RequestError) -> Response:
    """갱신이 거절되면 401과 함께 쿠키 둘을 지우는 줄을 싣는다. 번호가 이미 못 쓰게 됐으니 화면이
    같은 번호로 다시 부르지 않고 로그인 화면으로 가게 하려는 것이다."""
    rejected = problem_response(
        error.code,
        request_id_of(request.scope),
        detail=str(error) or None,
        headers={"WWW-Authenticate": "Bearer"},
    )
    for line in clearing_cookie_lines():
        rejected.headers.append("set-cookie", line)
    return rejected


def build_auth_router(
    runtime: LoginRuntime, unit_of_work: UnitOfWork, *, max_upload_mb: int
) -> APIRouter:
    router = APIRouter(prefix=f"/api/{API_VERSION}/auth")

    @router.post("/login", status_code=204, operation_id="log_in")
    async def log_in_route(body: LoginRequest, request: Request, response: Response) -> None:
        """계정 이름과 비밀번호로 로그인한다. 성공하면 쿠키 둘(`__Host-rag_at`, `__Host-rag_rt`)을
        심는다. 본문의 칸이 형식에 맞으면(이름 1~32자, 비밀번호 1~1024자) 어느 갈래로 실패하든 401
        `unauthenticated`와 같은 문구 하나다. 형식이 틀린 본문은 422다."""
        logged_in = await log_in(
            runtime.services,
            name=body.name,
            password=body.password,
            remote_address=remote_address_of(request),
        )
        _plant_session_cookies(response, logged_in)

    @router.post("/refresh", status_code=204, operation_id="refresh_login", response_model=None)
    async def refresh_login_route(request: Request, response: Response) -> Response | None:
        """갱신용 번호(쿠키 `__Host-rag_rt`)로 새 번호와 새 짧은 JWT를 받아 쿠키 둘을 심는다. 짧은
        JWT는 보지 않는다. 번호가 없거나 모르는 번호이거나, 그 로그인이 끊겼거나 쉬는 시간이나 총
        시간이 지났거나, 계정이 비활성이거나 잠겼거나, 이미 쓴 번호가 10초가 지나 다시 오면 401과
        쿠키를 지우는 줄 둘이다. 로그인 없이 연다."""
        try:
            logged_in = await refresh_login(
                runtime.services,
                refresh_token=request_cookie(request.scope, REFRESH_COOKIE),
                remote_address=remote_address_of(request),
            )
        except RequestError as error:
            return _rejected_refresh(request, error)
        _plant_session_cookies(response, logged_in)
        return None

    @router.post("/logout", status_code=204, operation_id="log_out")
    async def log_out_route(request: Request, response: Response) -> None:
        """로그인 한 건을 끊고 쿠키를 지운다. 짧은 JWT가 만료됐으면 화면이 갱신한 뒤 다시 부른다."""
        claims = login_claims_of(request.scope)
        if claims is None:
            raise RequestError(ErrorCode.UNAUTHENTICATED, "")
        await log_out(
            runtime.services,
            name=claims.name,
            session_id=claims.session_id,
            remote_address=remote_address_of(request),
        )
        for line in clearing_cookie_lines():
            response.headers.append("set-cookie", line)

    @router.post(
        "/set-password",
        status_code=204,
        responses=_SET_PASSWORD_PROBLEMS,
        operation_id="set_password_by_link",
    )
    async def set_password_by_link_route(body: SetPasswordRequest, request: Request) -> None:
        """비밀번호 링크의 토큰으로 자기 비밀번호를 정한다. 로그인 없이 연다. 판정은 형식(422) →
        링크(없거나 쓰였거나 기한이 지났거나 못 쓰게 한 것이면 404 `link_unusable`) → 비밀번호
        규칙(422) 차례다. 성공하면 잠금과 틀린 횟수를 지우고 그 계정의 로그인을 모두 끊는다.
        자동으로 로그인시키지 않는다."""
        await set_password_by_link(
            runtime.services,
            token=body.token,
            password=body.password,
            remote_address=remote_address_of(request),
        )

    @router.post(
        "/password",
        status_code=204,
        responses=_CHANGE_PASSWORD_PROBLEMS,
        operation_id="change_my_password",
    )
    async def change_my_password_route(body: ChangePasswordRequest, request: Request) -> None:
        """로그인한 계정의 비밀번호를 바꾼다. 판정은 형식(422) → 새 비밀번호의 규칙(422, 틀린
        횟수에 들지 않는다) → 잠김(409 `account_locked`) → 지금 비밀번호 견줌(틀리면 422이고 어긴
        칸은 `current_password`) 차례다. 성공하면 바꾼 브라우저의 로그인만 남기고 그 계정의 다른
        로그인을 모두 끊는다."""
        claims = login_claims_of(request.scope)
        if claims is None:
            raise RequestError(ErrorCode.UNAUTHENTICATED, "")
        await change_my_password(
            runtime.services,
            name=claims.name,
            session_id=claims.session_id,
            current_password=body.current_password,
            new_password=body.new_password,
            remote_address=remote_address_of(request),
        )

    @router.get("/me", operation_id="get_me")
    async def get_me(request: Request) -> MeResponse:
        """지금 로그인한 계정이 누구인지 낸다. 짧은 JWT만 보고 쿠키를 새로 내지 않는다."""
        claims = login_claims_of(request.scope)
        if claims is None:
            raise RequestError(ErrorCode.UNAUTHENTICATED, "")
        return MeResponse(
            name=claims.name,
            tier=claims.tier,
            token_minutes=int(runtime.services.policy.token_lifetime.total_seconds() // 60),
            max_upload_mb=max_upload_mb,
        )

    @router.get("/setup", operation_id="get_setup")
    async def get_setup() -> SetupResponse:
        """운영자 계정이 하나도 없는지 낸다. 로그인 없이 열리므로 그 밖의 것은 싣지 않는다."""
        return SetupResponse(needs_first_account=await needs_first_account(unit_of_work))

    return router
