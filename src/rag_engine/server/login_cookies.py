"""로그인 쿠키 둘을 심고 지우고 읽는다(admin 명세 "로그인 상태").

쿠키는 `__Host-` 접두사라 `Secure; Path=/`이고 `Domain`이 없어야 한다. 짧은 JWT의 쿠키에는
`Max-Age`가 없어 브라우저를 닫으면 사라진다. 갱신용 번호의 쿠키는 `Max-Age`를 가져 브라우저를
닫았다 열어도 쉬는 시간 안이면 이어진다. 지우는 응답은 두 쿠키를 빈 값과 `Max-Age=0`으로 낸다.
`Set-Cookie`를 라이브러리에 맡기지 않고 글자 그대로 적는다. 속성의 대소문자와 순서가 계약이다.
"""

from datetime import timedelta
from typing import Final

from starlette.datastructures import Headers
from starlette.requests import cookie_parser
from starlette.types import Scope

ACCESS_COOKIE: Final = "__Host-rag_at"
REFRESH_COOKIE: Final = "__Host-rag_rt"
_ATTRIBUTES: Final = "HttpOnly; Secure; SameSite=Strict; Path=/"


def session_cookie_lines(
    access_token: str, refresh_token: str, refresh_max_age: timedelta
) -> list[str]:
    """로그인이나 갱신에 성공했을 때 심는 `Set-Cookie` 두 줄."""
    return [
        f"{ACCESS_COOKIE}={access_token}; {_ATTRIBUTES}",
        # 0이면 브라우저가 쿠키를 지우므로 남은 시간이 1초 미만이어도 1초로 낸다.
        f"{REFRESH_COOKIE}={refresh_token}; Max-Age={max(1, int(refresh_max_age.total_seconds()))};"
        f" {_ATTRIBUTES}",
    ]


def clearing_cookie_lines() -> list[str]:
    """두 쿠키를 지우는 `Set-Cookie` 두 줄."""
    return [f"{name}=; Max-Age=0; {_ATTRIBUTES}" for name in (ACCESS_COOKIE, REFRESH_COOKIE)]


def request_cookie(scope: Scope, name: str) -> str | None:
    """요청의 `Cookie` 머리에서 쿠키 하나를 읽는다. 머리가 여럿이면 모두 본다."""
    for header in Headers(scope=scope).getlist("cookie"):
        value = cookie_parser(header).get(name)
        if value:
            return value
    return None
