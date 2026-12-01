"""인증 미들웨어(FastAPI 앱 바깥의 ASGI, admin 명세 "요청을 판정하는 차례", ADR 0014, ADR 0025).

요청 하나를 이 차례로 가르고 먼저 걸린 것으로 답한다. 경로를 찾고(5) 권한 표를 보고(6) 칸의 형식을
보고(7) 경로의 판정을 하는(8) 일은 이 미들웨어 뒤의 FastAPI와 라우터의 의존성(`check_permission`)이
한다. 자격(3, 4)을 경로 찾기보다 먼저 보므로 요청 출처 검사를 지난 로그인하지 않은 요청에는 없는
경로도 401이다. 다만 공개 경로 넷은 자격 없이 지나므로 아직 지어지지 않은 둘(갱신, 링크로 비밀번호
정하기)은 404가 되고, 출처 검사를 어긴 요청은 경로가 없어도 403이다.

1. `/health`는 판정 없이 답한다.
2. `/mcp`는 인증 토큰만 본다. 쿠키를 보지 않고 요청 출처 검사도 걸지 않는다.
3. `Authorization` 머리가 있으면 토큰 요청이다. 없음·모름·회수는 401 `unauthenticated`, 만료는 401
   `token_expired`, `reader`가 `/mcp` 밖을 부르면 403 `forbidden`이다. 쿠키를 보지 않으며 토큰이
   틀렸다고 쿠키로 넘어가지 않는다. 요청 출처 검사도 걸지 않는다.
4. `Authorization` 머리가 없으면 쿠키 요청이다. 요청 출처 검사를 먼저 하고(어기면 403), 공개 넷이면
   지나며, 그 밖이면 쿠키 `__Host-rag_at`의 짧은 JWT를 검증한다. 없거나 서명이 틀리거나 만료됐으면
   401 `unauthenticated`다. 만료를 다른 코드로 가르지 않는다.

판정한 요청자(토큰 레코드나 짧은 JWT의 칸)는 ASGI scope의 `state`에 둔다(`server.principal`). MCP
도구는 SDK의 Context로 그 값에 닿는다(`ctx.request_context.request.scope`, 프로브
`.scratch/core/probes/mcp-sdk/probe_scope.py`). 허용 호스트 판정(421)은 MCP SDK의 전송 보안이
`/mcp`에서만 한다.
"""

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from rag_engine.app.tokens import authenticate
from rag_engine.domain.entities import Token, TokenRole
from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.ports import TokenStore
from rag_engine.server.login_cookies import ACCESS_COOKIE, request_cookie
from rag_engine.server.login_runtime import LoginRuntime
from rag_engine.server.permissions import PUBLIC_ENDPOINTS
from rag_engine.server.principal import set_login_claims, set_token, token_of
from rag_engine.server.problem_response import problem_response
from rag_engine.server.request_context import is_mcp_path, request_id_of

HEALTH_PATH = "/health"
ORIGIN_REJECTED_MESSAGE = "이 요청의 출처를 받지 않습니다"
_BEARER = "bearer"
_POLICY_VIOLATION = 1008  # 웹소켓 닫힘 코드 "정책 위반"(RFC 6455 7.4.1)
_CHALLENGE = {"WWW-Authenticate": "Bearer"}


def authenticated_token(scope: Scope) -> Token:
    """미들웨어가 판정해 둔 토큰 레코드. 미들웨어를 지나지 않은 scope면 오류다."""
    token = token_of(scope)
    if token is not None:
        return token
    raise LookupError("인증을 지나지 않은 scope다")


def _bearer_token(scope: Scope) -> str | None:
    scheme, _, credentials = Headers(scope=scope).get("authorization", "").partition(" ")
    credentials = credentials.strip()
    return credentials if scheme.lower() == _BEARER and credentials else None


def origin_allowed(headers: Headers) -> bool:
    """요청 출처 검사. `Sec-Fetch-Site` 머리가 있으면 값이 `same-origin`일 때만 받는다. 그 머리가
    없으면 `Origin` 머리도 없을 때만 받는다(브라우저가 아닌 프로그램). 다른 머리는 보지 않는다."""
    site = headers.get("sec-fetch-site")
    if site is not None:
        return site == "same-origin"
    return "origin" not in headers


class AuthMiddleware:
    def __init__(self, app: ASGIApp, token_store: TokenStore, login: LoginRuntime) -> None:
        self.app = app
        self._tokens = token_store
        self._login = login

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return
        if scope["type"] != "http":
            # 웹소켓처럼 이 서버가 열지 않은 연결은 인증할 길이 없어 닫는다(기본이 닫힘, 원칙 V).
            await receive()
            await send({"type": "websocket.close", "code": _POLICY_VIOLATION})
            return
        if scope["path"] == HEALTH_PATH:
            await self.app(scope, receive, send)
            return
        if is_mcp_path(scope["path"]) or "authorization" in Headers(scope=scope):
            admitted = await self._admit_token_request(scope, receive, send)
        else:
            admitted = await self._admit_cookie_request(scope, receive, send)
        if admitted:
            await self.app(scope, receive, send)

    async def _admit_token_request(self, scope: Scope, receive: Receive, send: Send) -> bool:
        request_id = request_id_of(scope)
        try:
            token = await authenticate(self._tokens, _bearer_token(scope), self._login.clock())
        except RequestError as error:
            response = problem_response(error.code, request_id, headers=_CHALLENGE)
            await response(scope, receive, send)
            return False
        if token.role is TokenRole.READER and not is_mcp_path(scope["path"]):
            await problem_response(ErrorCode.FORBIDDEN, request_id)(scope, receive, send)
            return False
        set_token(scope, token)
        return True

    async def _admit_cookie_request(self, scope: Scope, receive: Receive, send: Send) -> bool:
        request_id = request_id_of(scope)
        if not origin_allowed(Headers(scope=scope)):
            response = problem_response(
                ErrorCode.FORBIDDEN, request_id, detail=ORIGIN_REJECTED_MESSAGE
            )
            await response(scope, receive, send)
            return False
        if (scope["method"], scope["path"]) in PUBLIC_ENDPOINTS:
            return True
        services = self._login.services
        cookie = request_cookie(scope, ACCESS_COOKIE)
        # 키를 마지막으로 읽은 지 10초가 지났으면 이 요청이 다시 읽고(도는 읽기가 있으면 그것을
        # 기다려), 그 결과의 키로 판정한다. 쿠키가 없으면 키를 볼 일이 없어 읽지 않는다.
        claims = (
            None
            if cookie is None
            else services.codec.verify(
                cookie, await services.signing_keys.current(), services.clock()
            )
        )
        if claims is None:
            response = problem_response(ErrorCode.UNAUTHENTICATED, request_id, headers=_CHALLENGE)
            await response(scope, receive, send)
            return False
        set_login_claims(scope, claims)
        return True
