"""로그인 갱신 `POST /api/v1/auth/refresh`(admin 05, 명세 "로그인 상태", 스토리 20, 21,
Testing Decisions ①). 실제 uvicorn 서버와 테스트 PostgreSQL에 httpx로 접속하고 시계와 해셔는
`create_app`에 바꿔 끼운다.

httpx는 `Secure` 쿠키를 http 주소로 돌려보내지 않으므로 `Set-Cookie`를 읽어 `Cookie` 머리로 직접
보낸다.
"""

import threading
from datetime import timedelta
from typing import LiteralString

import httpx
import psycopg
from tests.support.login_world import (
    STRONG_PASSWORD,
    EventRow,
    World,
    live_login_count,
    login_events,
)

LOGIN = "/api/v1/auth/login"
LOGOUT = "/api/v1/auth/logout"
REFRESH = "/api/v1/auth/refresh"
ME = "/api/v1/auth/me"
TOKENS = "/api/v1/admin/tokens"
ATTRIBUTES = "HttpOnly; Secure; SameSite=Strict; Path=/"
CLEARING = [
    f"__Host-rag_at=; Max-Age=0; {ATTRIBUTES}",
    f"__Host-rag_rt=; Max-Age=0; {ATTRIBUTES}",
]


def _logged_in(world: World, name: str = "alice") -> dict[str, str]:
    response = httpx.post(
        world.server.base_url + LOGIN, json={"name": name, "password": STRONG_PASSWORD}
    )
    assert response.status_code == 204, response.text
    return _cookie_of(response)


def _cookie_of(response: httpx.Response) -> dict[str, str]:
    pairs = [line.split(";", 1)[0] for line in response.headers.get_list("set-cookie")]
    return {"Cookie": "; ".join(pairs)}


def _refresh_cookie_value(cookie: dict[str, str]) -> str:
    return cookie["Cookie"].split("; ")[1].split("=", 1)[1]


def _refresh(
    world: World, cookie: dict[str, str], headers: dict[str, str] | None = None
) -> httpx.Response:
    return httpx.post(world.server.base_url + REFRESH, headers={**cookie, **(headers or {})})


def _only_refresh_cookie(cookie: dict[str, str]) -> dict[str, str]:
    return {"Cookie": cookie["Cookie"].split("; ")[1]}


def _max_age(response: httpx.Response) -> int:
    refresh_line = response.headers.get_list("set-cookie")[1]
    (max_age,) = [
        int(part.split("=", 1)[1])
        for part in refresh_line.split("; ")
        if part.startswith("Max-Age")
    ]
    return max_age


def _execute(world: World, statement: LiteralString, *parameters: object) -> None:
    with psycopg.connect(world.server.settings.database_url, autocommit=True) as connection:
        connection.execute(statement, parameters)


def _assert_rejected(response: httpx.Response) -> None:
    assert response.status_code == 401
    assert response.headers.get_list("set-cookie") == CLEARING
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json()["code"] == "unauthenticated"


def test_짧은_JWT가_만료돼도_갱신하면_새_쿠키_둘이_오고_요청이_이어진다(world: World) -> None:
    cookie = _logged_in(world)
    world.clock.advance(timedelta(minutes=6))
    assert httpx.get(world.server.base_url + TOKENS, headers=cookie).status_code == 401

    response = _refresh(world, cookie)

    assert response.status_code == 204
    access, refresh = response.headers.get_list("set-cookie")
    assert access.startswith("__Host-rag_at=") and access.endswith(f"; {ATTRIBUTES}")
    assert "Max-Age" not in access
    assert refresh.startswith("__Host-rag_rt=") and refresh.endswith(f"; {ATTRIBUTES}")
    renewed = _cookie_of(response)
    assert _refresh_cookie_value(renewed) != _refresh_cookie_value(cookie)
    assert httpx.get(world.server.base_url + TOKENS, headers=renewed).status_code == 200


def test_갱신은_갱신용_번호만_보고_짧은_JWT가_없어도_된다(world: World) -> None:
    cookie = _logged_in(world)

    response = _refresh(world, _only_refresh_cookie(cookie))

    assert response.status_code == 204


def test_갱신_응답의_Max_Age는_쉬는_시간과_총_시간의_남은_몫_가운데_짧은_것이다(
    world: World,
) -> None:
    cookie = _logged_in(world)
    first = _refresh(world, cookie)
    assert _max_age(first) == 30 * 60  # 쉬는 시간 30분이 총 시간의 남은 몫보다 짧다
    cookie = _cookie_of(first)

    # 20분마다 갱신해 쉬는 시간 안에서 총 시간(8시간)의 끝 가까이로 간다.
    response = first
    for _ in range(23):
        world.clock.advance(timedelta(minutes=20))
        response = _refresh(world, cookie)
        assert response.status_code == 204
        cookie = _cookie_of(response)

    # 로그인한 뒤 7시간 40분이 지났다. 총 시간의 남은 몫 20분이 쉬는 시간 30분보다 짧다.
    assert _max_age(response) == 20 * 60


def test_총_시간을_넘기면_쉬는_시간_안에_갱신해도_401이다(world: World) -> None:
    cookie = _logged_in(world)
    for _ in range(23):
        world.clock.advance(timedelta(minutes=20))
        response = _refresh(world, cookie)
        assert response.status_code == 204
        cookie = _cookie_of(response)

    world.clock.advance(timedelta(minutes=20))

    _assert_rejected(_refresh(world, cookie))


def test_쉬는_시간을_넘기면_401이고_쿠키를_지우는_줄_둘이다(world: World) -> None:
    cookie = _logged_in(world)
    world.clock.advance(timedelta(minutes=29))
    renewed = _refresh(world, cookie)
    assert renewed.status_code == 204

    world.clock.advance(timedelta(minutes=31))

    _assert_rejected(_refresh(world, _cookie_of(renewed)))


def test_로그아웃한_뒤_그_갱신용_번호로_갱신하면_401이다(world: World) -> None:
    cookie = _logged_in(world)
    assert httpx.post(world.server.base_url + LOGOUT, headers=cookie).status_code == 204

    _assert_rejected(_refresh(world, cookie))


def test_갱신용_번호가_없거나_모르는_번호이면_401이고_쿠키를_지우는_줄_둘이다(
    world: World,
) -> None:
    missing = httpx.post(world.server.base_url + REFRESH)
    unknown = _refresh(world, {"Cookie": "__Host-rag_rt=unknown-number"})
    only_access = _refresh(world, {"Cookie": _logged_in(world)["Cookie"].split("; ")[0]})

    for response in (missing, unknown, only_access):
        _assert_rejected(response)


def test_쓴_지_10초가_안_된_번호는_끊지_않고_새_번호를_하나_더_내고_10초_뒤의_재사용은_끊는다(
    world: World,
) -> None:
    first = _logged_in(world)
    used = _refresh(world, first)
    assert used.status_code == 204
    world.clock.advance(timedelta(seconds=9))

    within_grace = _refresh(world, first)

    assert within_grace.status_code == 204
    assert _refresh_cookie_value(_cookie_of(within_grace)) != _refresh_cookie_value(
        _cookie_of(used)
    )
    # 10초는 처음 쓴 때부터 센다. 9초 뒤에 다시 쓴 것이 쓴 시각을 새로 적었다면 이 요청은 9초라
    # 통과했을 것이다.
    world.clock.advance(timedelta(seconds=9))

    reused = _refresh(world, first, {"X-Forwarded-For": "203.0.113.7"})

    _assert_rejected(reused)
    assert live_login_count(world.server.settings, "alice") == 0
    # 그 로그인 한 건이 끊겼으므로 이미 내준 새 번호도 통하지 않는다.
    _assert_rejected(_refresh(world, _cookie_of(used)))
    _assert_rejected(_refresh(world, _cookie_of(within_grace)))


def test_10초_뒤의_재사용은_로그인_기록에_refresh_reused로_남는다(world: World) -> None:
    first = _logged_in(world)
    _refresh(world, first)
    world.clock.advance(timedelta(seconds=10))

    _refresh(world, first, {"X-Forwarded-For": "203.0.113.7"})

    events = login_events(world.server.settings)
    assert events[-1] == EventRow("refresh_reused", "alice", None, "203.0.113.7")
    assert [event.kind for event in events].count("refresh_reused") == 1


def test_끊긴_로그인에_되풀이한_갱신은_재사용으로_다시_적지_않는다(world: World) -> None:
    first = _logged_in(world)
    _refresh(world, first)
    world.clock.advance(timedelta(seconds=10))
    _refresh(world, first)

    _refresh(world, first)

    kinds = [event.kind for event in login_events(world.server.settings)]
    assert kinds.count("refresh_reused") == 1


def test_비활성으로_바꾼_계정의_갱신은_401이고_그_로그인_한_건도_끊는다(world: World) -> None:
    cookie = _logged_in(world, "bob")
    _execute(
        world, "UPDATE operator_accounts SET disabled_at = %s WHERE name = 'bob'", "2026-01-01"
    )

    _assert_rejected(_refresh(world, cookie))

    assert live_login_count(world.server.settings, "bob") == 0
    # 활성으로 되돌려도 끊긴 로그인은 돌아오지 않는다.
    _execute(world, "UPDATE operator_accounts SET disabled_at = NULL WHERE name = 'bob'")
    _assert_rejected(_refresh(world, cookie))


def test_잠긴_동안_온_갱신은_401이고_그_로그인_한_건을_끊는다(world: World) -> None:
    cookie = _logged_in(world)
    for _ in range(5):
        httpx.post(
            world.server.base_url + LOGIN, json={"name": "alice", "password": "Wrong-pass1!"}
        )

    _assert_rejected(_refresh(world, cookie))

    assert live_login_count(world.server.settings, "alice") == 0
    # 잠금이 풀린 뒤에도 끊긴 로그인이다.
    world.clock.advance(timedelta(minutes=2))
    _assert_rejected(_refresh(world, cookie))


def test_새_짧은_JWT의_단계는_갱신할_때_계정에서_읽은_값이다(world: World) -> None:
    cookie = _logged_in(world, "bob")
    me = httpx.get(world.server.base_url + ME, headers=cookie)
    assert me.json()["tier"] == "admin"
    # 시스템 관리자는 하나뿐이므로 둘의 단계를 한 번에 맞바꾼다.
    _execute(
        world,
        "UPDATE operator_accounts SET tier = CASE name WHEN 'alice' THEN 'admin'"
        " ELSE 'system_admin' END WHERE name IN ('alice', 'bob')",
    )

    renewed = _refresh(world, cookie)

    assert renewed.status_code == 204
    promoted = httpx.get(world.server.base_url + ME, headers=_cookie_of(renewed))
    assert promoted.json()["tier"] == "system_admin"


def test_같은_번호로_동시에_온_갱신_둘은_차례로_판정해_둘_다_새_번호를_받는다(
    world: World,
) -> None:
    first = _logged_in(world)
    barrier = threading.Barrier(2)
    responses: list[httpx.Response] = []

    def send() -> None:
        barrier.wait()
        responses.append(_refresh(world, first))

    threads = [threading.Thread(target=send) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(response.status_code for response in responses) == [204, 204]
    numbers = {_refresh_cookie_value(_cookie_of(response)) for response in responses}
    assert len(numbers) == 2
    assert live_login_count(world.server.settings, "alice") == 1
    # 쓴 시각은 먼저 판정한 쪽이 한 번만 적는다. 10초 뒤에는 그 번호가 재사용이다.
    world.clock.advance(timedelta(seconds=10))
    _assert_rejected(_refresh(world, first))


def test_관리_토큰으로_갱신을_부르면_문구_없는_403이다(world: World) -> None:
    token = {"Authorization": f"Bearer {world.server.admin_token}"}

    response = httpx.post(world.server.base_url + REFRESH, headers=token)

    assert response.status_code == 403
    assert "detail" not in response.json()


def test_갱신에도_요청_출처_검사가_걸린다(world: World) -> None:
    cookie = _logged_in(world)

    response = _refresh(world, cookie, {"Sec-Fetch-Site": "cross-site"})

    assert response.status_code == 403
    assert response.json()["detail"] == "이 요청의 출처를 받지 않습니다"
    # 거절된 요청은 번호를 쓴 것으로 치지 않는다.
    assert _refresh(world, cookie, {"Sec-Fetch-Site": "same-origin"}).status_code == 204
