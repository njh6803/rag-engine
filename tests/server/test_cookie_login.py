"""쿠키 로그인과 요청 판정(admin 04, 명세 "요청을 판정하는 차례", "로그인", "로그인 상태",
"요청 출처 검사와 접속 주소", Testing Decisions ①). 실제 uvicorn 서버와 테스트 PostgreSQL에 httpx로
접속한다. 시계와 해셔는 `create_app`에 바꿔 끼운다.

httpx는 `Secure` 쿠키를 http 주소로 돌려보내지 않으므로 `Set-Cookie`를 읽어 `Cookie` 머리로 직접
보낸다. 브라우저가 아닌 프로그램의 요청은 `Sec-Fetch-Site`도 `Origin`도 싣지 않으므로 출처 검사를
그대로 지난다.
"""

import threading
from collections.abc import Callable
from datetime import timedelta

import httpx
import psycopg
import pytest
from psycopg import sql
from tests.harness import RunningServer
from tests.support.login_world import (
    STRONG_PASSWORD,
    EventRow,
    World,
    account_row,
    live_login_count,
    login_events,
    seed_account,
)

LOGIN = "/api/v1/auth/login"
LOGOUT = "/api/v1/auth/logout"
ME = "/api/v1/auth/me"
SETUP = "/api/v1/auth/setup"
TOKENS = "/api/v1/admin/tokens"
SAME_ORIGIN = {"Sec-Fetch-Site": "same-origin"}
COOKIE_ATTRIBUTES = "HttpOnly; Secure; SameSite=Strict; Path=/"
ORIGIN_MESSAGE = "이 요청의 출처를 받지 않습니다"
INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "시험", "version": "0"},
    },
}


def _login(
    world: World,
    name: str = "alice",
    password: str = STRONG_PASSWORD,
    headers: dict[str, str] | list[tuple[str, str]] | None = None,
) -> httpx.Response:
    return httpx.post(
        world.server.base_url + LOGIN,
        json={"name": name, "password": password},
        headers=headers,
    )


def _cookie_of(response: httpx.Response) -> dict[str, str]:
    """로그인 응답이 심은 쿠키를 `Cookie` 머리로 바꾼다."""
    pairs = [line.split(";", 1)[0] for line in response.headers.get_list("set-cookie")]
    return {"Cookie": "; ".join(pairs)}


def _logged_in(world: World, name: str = "alice") -> dict[str, str]:
    response = _login(world, name)
    assert response.status_code == 204, response.text
    return _cookie_of(response)


def _access_cookie_value(cookie: dict[str, str]) -> str:
    return cookie["Cookie"].split(";")[0].split("=", 1)[1]


def _without_request_id(response: httpx.Response) -> dict[str, object]:
    body: dict[str, object] = response.json()
    return {key: value for key, value in body.items() if key != "request_id"}


def test_맞는_비밀번호로_로그인하면_204와_쿠키_둘이_심긴다(world: World) -> None:
    response = _login(world)

    assert response.status_code == 204
    access, refresh = response.headers.get_list("set-cookie")
    assert access.startswith("__Host-rag_at=")
    assert access.endswith(f"; {COOKIE_ATTRIBUTES}")
    assert "Max-Age" not in access
    # 기본 쉬는 시간 30분이 총 시간 8시간보다 짧아 그 30분이 `Max-Age`다.
    assert refresh.startswith("__Host-rag_rt=")
    assert refresh.endswith(f"; Max-Age=1800; {COOKIE_ATTRIBUTES}")
    assert "Domain" not in access + refresh


def test_영문_대문자_이름도_같은_계정으로_로그인한다(world: World) -> None:
    response = _login(world, name="ALICE")

    assert response.status_code == 204
    me = httpx.get(world.server.base_url + ME, headers=_cookie_of(response))
    assert me.json()["name"] == "alice"


def test_지금_누구인지는_이름_단계_수명_업로드_상한을_낸다(world: World) -> None:
    system_admin = httpx.get(world.server.base_url + ME, headers=_logged_in(world, "alice"))
    admin = httpx.get(world.server.base_url + ME, headers=_logged_in(world, "bob"))

    upload_limit = world.server.settings.max_upload_mb
    assert system_admin.json() == {
        "name": "alice",
        "tier": "system_admin",
        "token_minutes": 5,
        "max_upload_mb": upload_limit,
    }
    assert admin.json()["tier"] == "admin"


def test_쿠키로_관리_API를_부른다(world: World) -> None:
    response = httpx.get(world.server.base_url + TOKENS, headers=_logged_in(world))

    assert response.status_code == 200


@pytest.mark.parametrize("name", ["nobody", "x"])
def test_실패_셋의_본문은_같고_해시_견줌은_꼭_한_번이다(world: World, name: str) -> None:
    # `x`는 이름 규칙에 어긋나는 이름이라 DB를 보지 않는 갈래이고, 그래도 가짜 해시와 한 번 견준다.
    for _ in range(5):
        _login(world, "bob", "Wrong-pass1!")
    bodies: list[dict[str, object]] = []
    for attempt in (
        {"name": name, "password": STRONG_PASSWORD},  # 없는 이름
        {"name": "alice", "password": "Wrong-pass1!"},  # 틀린 비밀번호
        {"name": "bob", "password": STRONG_PASSWORD},  # 잠긴 계정(맞는 비밀번호여도)
    ):
        before = world.hasher.verify_count()
        response = httpx.post(world.server.base_url + LOGIN, json=attempt)
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"
        assert world.hasher.verify_count() - before == 1
        bodies.append(_without_request_id(response))

    assert bodies[0] == bodies[1] == bodies[2]
    assert bodies[0]["code"] == "unauthenticated"
    assert bodies[0]["detail"] == "로그인하지 못했습니다"


def test_다섯_번_틀리면_1분_잠기고_잠긴_동안은_세지_않고_여섯째_뒤에는_2분이다(
    world: World,
) -> None:
    for _ in range(5):
        assert _login(world, "bob", "Wrong-pass1!").status_code == 401
    failed, locked_until, _ = account_row(world.server.settings, "bob")
    assert (failed, locked_until) == (5, world.clock() + timedelta(minutes=1))

    # 잠긴 동안은 맞는 비밀번호도 받지 않고 틀린 횟수에도 세지 않는다.
    assert _login(world, "bob").status_code == 401
    assert account_row(world.server.settings, "bob")[0] == 5

    world.clock.advance(timedelta(seconds=61))
    assert _login(world, "bob", "Wrong-pass1!").status_code == 401
    failed, locked_until, _ = account_row(world.server.settings, "bob")
    assert (failed, locked_until) == (6, world.clock() + timedelta(minutes=2))


def test_잠금은_1분_뒤에_풀리고_여섯째_틀림_뒤에는_2분_동안_맞는_비밀번호도_받지_않는다(
    world: World,
) -> None:
    for _ in range(5):
        _login(world, "bob", "Wrong-pass1!")
    assert _login(world, "bob").status_code == 401
    world.clock.advance(timedelta(seconds=61))
    assert _login(world, "bob").status_code == 204

    for _ in range(5):
        _login(world, "alice", "Wrong-pass1!")
    world.clock.advance(timedelta(seconds=61))
    assert _login(world, "alice", "Wrong-pass1!").status_code == 401  # 여섯째
    world.clock.advance(timedelta(seconds=61))
    assert _login(world, "alice").status_code == 401  # 2분 동안 잠겼다
    world.clock.advance(timedelta(seconds=61))
    assert _login(world, "alice").status_code == 204


@pytest.mark.parametrize(
    "statement",
    [
        sql.SQL(
            "UPDATE operator_accounts SET password_hash = 'fake$Other-pass1!' WHERE name = 'bob'"
        ),
        sql.SQL("UPDATE operator_accounts SET disabled_at = now() WHERE name = 'bob'"),
    ],
)
def test_견주는_사이에_해시가_바뀌거나_계정이_꺼지면_아무것도_바꾸지_않고_401이다(
    world: World, statement: sql.SQL
) -> None:
    world.hasher.hold()
    status: list[int] = []
    attempt = threading.Thread(target=lambda: status.append(_login(world, "bob").status_code))
    attempt.start()
    try:
        assert world.hasher.entered.wait(timeout=10)
        with psycopg.connect(world.server.settings.database_url, autocommit=True) as other:
            other.execute(statement)  # 견주는 동안 줄이 잠겨 있지 않으니 바로 바꿀 수 있다
    finally:
        world.hasher.release()
        attempt.join(timeout=10)

    assert status == [401]
    assert live_login_count(world.server.settings, "bob") == 0
    assert login_events(world.server.settings)[-1].kind == "login_failed"


def test_잠금을_거는_다섯째_시도도_저장된_해시와_견주어_맞으면_로그인된다(world: World) -> None:
    for _ in range(4):
        _login(world, "bob", "Wrong-pass1!")

    response = _login(world, "bob")

    assert response.status_code == 204
    assert account_row(world.server.settings, "bob")[:2] == (0, None)
    # 잠금은 줄을 잠그는 단계에서 적히므로 잠금과 성공이 둘 다 남는다.
    kinds = sorted(event.kind for event in login_events(world.server.settings))
    assert kinds == ["locked", *["login_failed"] * 4, "login_succeeded"]


def test_견주는_동안은_계정_줄의_잠금을_쥐지_않고_틀린_횟수는_이미_세어_둔다(world: World) -> None:
    world.hasher.hold()
    status: list[int] = []
    attempt = threading.Thread(
        target=lambda: status.append(_login(world, "bob", "Wrong-pass1!").status_code)
    )
    attempt.start()
    try:
        assert world.hasher.entered.wait(timeout=10)
        assert account_row(world.server.settings, "bob")[0] == 1
        # 다른 연결이 기다리지 않고 그 줄을 잠글 수 있어야 한다. 줄 잠금을 쥔 채 견주면 실패한다.
        with psycopg.connect(world.server.settings.database_url) as other:
            other.execute("SELECT 1 FROM operator_accounts WHERE name = 'bob' FOR UPDATE NOWAIT")
    finally:
        world.hasher.release()
        attempt.join(timeout=10)

    assert status == [401]


def test_로그인하면_연속_틀린_횟수가_지워진다(world: World) -> None:
    for _ in range(3):
        _login(world, "bob", "Wrong-pass1!")
    assert account_row(world.server.settings, "bob")[0] == 3

    _login(world, "bob")

    assert account_row(world.server.settings, "bob")[:2] == (0, None)


def test_옛_매개변수의_해시는_로그인에_성공하면_그_자리에서_다시_해시한다(world: World) -> None:
    seed_account(world.server.settings, "carol", stored_hash=f"old${STRONG_PASSWORD}")
    before = len(world.hasher.hash_calls)

    assert _login(world, "carol").status_code == 204

    assert len(world.hasher.hash_calls) - before == 1
    assert account_row(world.server.settings, "carol")[2] == f"fake${STRONG_PASSWORD}"


def test_로그인_기록은_갈래마다_칸을_채운다(world: World) -> None:
    cookie = _logged_in(world, "alice")
    _login(world, "bob", "Wrong-pass1!")
    _login(world, "nobody")
    httpx.post(world.server.base_url + LOGOUT, headers=cookie)

    assert login_events(world.server.settings) == [
        EventRow("login_succeeded", "alice", "alice", None),
        EventRow("login_failed", "bob", None, None),
        EventRow("login_failed", None, None, None),
        EventRow("logged_out", "alice", "alice", None),
    ]


def test_갈래마다_접속_주소와_계정_칸이_채워진다(world: World) -> None:
    from_proxy = {"X-Forwarded-For": "203.0.113.7"}
    for _ in range(5):
        _login(world, "bob", "Wrong-pass1!", headers=from_proxy)
    world.clock.advance(timedelta(seconds=61))
    cookie = _cookie_of(_login(world, "bob", headers=from_proxy))
    httpx.post(world.server.base_url + LOGOUT, headers={**cookie, **from_proxy})

    events = login_events(world.server.settings)

    # `locked`는 잠금을 거는 시도가 줄을 잠그는 단계에서 먼저 적고, 틀림은 결과가 나온 뒤에 적는다.
    # 잠금이 풀린 뒤의 여섯째 시도도 횟수가 6이 되어 잠금을 다시 거는 시도라서, 맞는 비밀번호여도
    # `locked`가 먼저 남고 곧 `login_succeeded`가 따른다.
    address = "203.0.113.7"
    assert events == [
        *[EventRow("login_failed", "bob", None, address)] * 4,
        EventRow("locked", "bob", None, address),
        EventRow("login_failed", "bob", None, address),
        EventRow("locked", "bob", None, address),
        EventRow("login_succeeded", "bob", "bob", address),
        EventRow("logged_out", "bob", "bob", address),
    ]


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        ([("X-Forwarded-For", "203.0.113.7")], "203.0.113.7"),
        ([("X-Forwarded-For", "2001:db8::1")], "2001:db8::1"),
        ([("X-Forwarded-For", "203.0.113.7, 198.51.100.1")], None),
        ([("X-Forwarded-For", "203.0.113.7"), ("X-Forwarded-For", "198.51.100.1")], None),
        ([("X-Forwarded-For", "not-an-ip")], None),
        (
            [("X-Forwarded-For", "fe80::1%eth0")],
            None,
        ),  # 범위 식별자가 붙은 글은 IP 하나로 보지 않는다
        ([("X-Real-IP", "203.0.113.7")], None),
        ([], None),
    ],
)
def test_접속한_주소는_X_Forwarded_For가_하나이고_IP일_때만_남는다(
    world: World, headers: list[tuple[str, str]], expected: str | None
) -> None:
    _login(world, "nobody", headers=headers)

    assert login_events(world.server.settings)[-1].remote_address == expected


def test_로그아웃은_쿠키를_지우고_로그인_한_건을_끊는다(world: World) -> None:
    cookie = _logged_in(world)
    assert live_login_count(world.server.settings, "alice") == 1

    response = httpx.post(world.server.base_url + LOGOUT, headers=cookie)

    assert response.status_code == 204
    assert response.headers.get_list("set-cookie") == [
        f"__Host-rag_at=; Max-Age=0; {COOKIE_ATTRIBUTES}",
        f"__Host-rag_rt=; Max-Age=0; {COOKIE_ATTRIBUTES}",
    ]
    assert live_login_count(world.server.settings, "alice") == 0


def test_로그인하지_않은_로그아웃은_401이다(world: World) -> None:
    assert httpx.post(world.server.base_url + LOGOUT).status_code == 401


PUBLIC_FOUR = [
    ("POST", LOGIN),
    ("POST", "/api/v1/auth/refresh"),
    ("POST", "/api/v1/auth/set-password"),
    ("GET", SETUP),
]
FOREIGN_ORIGINS = [
    {"Sec-Fetch-Site": "cross-site"},
    {"Sec-Fetch-Site": "same-site"},
    {"Sec-Fetch-Site": "none"},
    {"Origin": "https://evil.example"},
    {"Sec-Fetch-Site": "cross-site", "Origin": "https://evil.example"},
]


def test_출처가_다른_쿠키_요청은_공개_경로_넷과_GET까지_모두_403이다(world: World) -> None:
    for method, path in PUBLIC_FOUR:
        for headers in FOREIGN_ORIGINS:
            response = httpx.request(method, world.server.base_url + path, headers=headers)

            assert response.status_code == 403, (method, path, headers)
            body = response.json()
            assert (body["code"], body["detail"]) == ("forbidden", ORIGIN_MESSAGE)


def test_같은_출처이면_Origin이_있어도_출처_검사를_지난다(world: World) -> None:
    headers = {**SAME_ORIGIN, "Origin": world.server.base_url}

    setup = httpx.get(world.server.base_url + SETUP, headers=headers)

    assert setup.status_code == 200


def test_맞는_쿠키도_출처가_다르면_GET이든_아니든_403이다(world: World) -> None:
    cookie = _logged_in(world)

    for headers in FOREIGN_ORIGINS:
        response = httpx.get(world.server.base_url + TOKENS, headers={**cookie, **headers})
        assert (response.status_code, response.json()["detail"]) == (403, ORIGIN_MESSAGE)
    ok = httpx.get(world.server.base_url + TOKENS, headers={**cookie, **SAME_ORIGIN})
    assert ok.status_code == 200


def test_토큰_요청은_출처_검사를_받지_않는다(world: World) -> None:
    token = {"Authorization": f"Bearer {world.server.admin_token}"}

    for headers in FOREIGN_ORIGINS:
        response = httpx.get(world.server.base_url + TOKENS, headers={**token, **headers})
        assert response.status_code == 200, headers


@pytest.mark.parametrize("path", [LOGIN, LOGOUT, ME, SETUP])
def test_맞는_관리_토큰으로_로그인과_계정_경로를_부르면_문구_없는_403이다(
    world: World, path: str
) -> None:
    token = {"Authorization": f"Bearer {world.server.admin_token}"}
    method = "GET" if path in {ME, SETUP} else "POST"

    response = httpx.request(method, world.server.base_url + path, headers=token, json=None)

    assert response.status_code == 403
    body = response.json()
    assert body["code"] == "forbidden"
    assert "detail" not in body


def test_권한은_칸의_형식보다_먼저_보고_JSON이_아닌_본문만_권한보다_먼저_422다(
    world: World,
) -> None:
    token = {"Authorization": f"Bearer {world.server.admin_token}"}
    url = world.server.base_url + LOGIN

    empty_object = httpx.post(url, headers=token, json={})
    not_json = httpx.post(
        url, headers={**token, "Content-Type": "application/json"}, content=b"{not json"
    )

    assert empty_object.status_code == 403
    assert not_json.status_code == 422


def test_쿠키로_MCP를_부르면_토큰이_없는_요청이라_401이다(world: World) -> None:
    cookie = _logged_in(world)

    response = httpx.post(
        world.server.mcp_url,
        json=INITIALIZE,
        headers={**cookie, **SAME_ORIGIN, "Accept": "application/json, text/event-stream"},
    )

    assert response.status_code == 401


def test_틀린_토큰은_맞는_쿠키가_있어도_401이다(world: World) -> None:
    cookie = _logged_in(world)

    response = httpx.get(
        world.server.base_url + TOKENS, headers={**cookie, "Authorization": "Bearer rag_wrong"}
    )

    assert response.status_code == 401


def test_로그인하지_않으면_없는_경로도_401이고_로그인하면_404다(world: World) -> None:
    missing = world.server.base_url + "/없는/경로"

    anonymous = httpx.get(missing)
    logged_in = httpx.get(missing, headers=_logged_in(world))

    assert anonymous.status_code == 401
    assert anonymous.headers["www-authenticate"] == "Bearer"
    assert logged_in.status_code == 404


def test_출처_검사는_경로를_찾기_전에_걸고_공개_경로_밖은_자격_검사_전이라_없는_경로도_403이다(
    world: World,
) -> None:
    missing = world.server.base_url + "/없는/경로"
    foreign = {"Sec-Fetch-Site": "cross-site"}

    cross_site = httpx.get(missing, headers=foreign)
    # 링크로 비밀번호 정하기는 공개 경로라 자격 없이 지나고, 본문이 없으니 형식 검사에서 422다.
    public = httpx.post(world.server.base_url + "/api/v1/auth/set-password")

    assert cross_site.status_code == 403
    assert public.status_code == 422


def test_짧은_JWT는_수명이_지나면_401이고_고친_것도_401이다(world: World) -> None:
    cookie = _logged_in(world)
    url = world.server.base_url + TOKENS

    world.clock.advance(timedelta(minutes=4))
    assert httpx.get(url, headers=cookie).status_code == 200

    tampered = {"Cookie": f"__Host-rag_at={_access_cookie_value(cookie)}x"}
    assert httpx.get(url, headers=tampered).status_code == 401

    world.clock.advance(timedelta(minutes=2))
    expired = httpx.get(url, headers=cookie)
    assert (expired.status_code, expired.json()["code"]) == (401, "unauthenticated")
    assert expired.headers["www-authenticate"] == "Bearer"


def test_계정이_있으면_첫_계정_확인은_거짓이고_다른_칸을_싣지_않는다(world: World) -> None:
    response = httpx.get(world.server.base_url + SETUP)

    assert response.json() == {"needs_first_account": False}


def test_계정이_하나도_없으면_첫_계정_확인은_참이다(
    run_server: Callable[..., RunningServer],
) -> None:
    server = run_server()

    response = httpx.get(server.base_url + SETUP)

    assert response.json() == {"needs_first_account": True}
