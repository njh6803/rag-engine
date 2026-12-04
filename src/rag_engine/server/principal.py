"""인증 미들웨어가 판정한 요청자를 ASGI scope의 `state`에 두고 꺼낸다.

요청자는 둘 중 하나다. 인증 토큰의 레코드(`Authorization` 머리가 있는 토큰 요청) 또는 짧은 JWT의
칸(쿠키 요청). 판정 없이 지나는 요청(`/health`)과 로그인 없이 여는 경로 넷은 쿠키가 있어도 어느
쪽도 두지 않는다.
"""

from starlette.types import Scope

from rag_engine.domain.entities import Token
from rag_engine.domain.operators import LoginClaims
from rag_engine.server.request_context import scope_state

_TOKEN_KEY = "token"
_LOGIN_KEY = "login"


def set_token(scope: Scope, token: Token) -> None:
    scope_state(scope)[_TOKEN_KEY] = token


def set_login_claims(scope: Scope, claims: LoginClaims) -> None:
    scope_state(scope)[_LOGIN_KEY] = claims


def token_of(scope: Scope) -> Token | None:
    token = scope_state(scope).get(_TOKEN_KEY)
    return token if isinstance(token, Token) else None


def login_claims_of(scope: Scope) -> LoginClaims | None:
    claims = scope_state(scope).get(_LOGIN_KEY)
    return claims if isinstance(claims, LoginClaims) else None
