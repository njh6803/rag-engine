"""내 비밀번호 바꾸기(admin 06, 명세 "비밀번호 링크와 내 비밀번호 바꾸기", "서명 키와 로그인을 끊는
일", Testing Decisions ①). 실제 uvicorn 서버와 테스트 PostgreSQL에 httpx로 접속한다. 시계와 해셔는
`create_app`에 바꿔 끼운다. 판정 차례는 형식 → 새 비밀번호의 규칙 → 잠김 → 지금 비밀번호 견줌 →
저장이다.
"""

import threading
from datetime import timedelta

import httpx
from tests.support.login_world import (
    STRONG_PASSWORD,
    World,
    account_row,
    live_login_count,
    logged_in_cookie,
    login_events,
)

PASSWORD = "/api/v1/auth/password"
LOGIN = "/api/v1/auth/login"
REFRESH = "/api/v1/auth/refresh"
ME = "/api/v1/auth/me"
NEW_PASSWORD = "Newpass1!x"
WRONG_PASSWORD = "Wrong-pass1!"
CURRENT_MESSAGE = "지금 비밀번호가 맞지 않습니다"


def _change(
    world: World,
    cookie: dict[str, str],
    current: str = STRONG_PASSWORD,
    new: str = NEW_PASSWORD,
) -> httpx.Response:
    return httpx.post(
        world.server.base_url + PASSWORD,
        json={"current_password": current, "new_password": new},
        headers=cookie,
    )


def _login(world: World, name: str, password: str) -> httpx.Response:
    return httpx.post(world.server.base_url + LOGIN, json={"name": name, "password": password})


def test_비밀번호를_바꾸면_204이고_새_비밀번호로만_로그인한다(world: World) -> None:
    cookie = logged_in_cookie(world, "bob")

    response = _change(world, cookie)

    assert response.status_code == 204
    assert _login(world, "bob", NEW_PASSWORD).status_code == 204
    assert _login(world, "bob", STRONG_PASSWORD).status_code == 401


def test_바꾼_브라우저의_로그인은_남고_다른_로그인의_갱신은_401이다(world: World) -> None:
    here = logged_in_cookie(world, "bob")
    elsewhere = logged_in_cookie(world, "bob")

    assert _change(world, here).status_code == 204

    assert live_login_count(world.server.settings, "bob") == 1
    assert httpx.post(world.server.base_url + REFRESH, headers=elsewhere).status_code == 401
    assert httpx.post(world.server.base_url + REFRESH, headers=here).status_code == 204
    assert httpx.get(world.server.base_url + ME, headers=here).status_code == 200


def test_다른_계정의_로그인은_끊지_않는다(world: World) -> None:
    other = logged_in_cookie(world, "alice")
    here = logged_in_cookie(world, "bob")

    assert _change(world, here).status_code == 204

    assert httpx.post(world.server.base_url + REFRESH, headers=other).status_code == 204


def test_지금_비밀번호가_틀리면_422이고_어긴_칸은_지금_비밀번호이다(world: World) -> None:
    cookie = logged_in_cookie(world, "bob")

    response = _change(world, cookie, current=WRONG_PASSWORD)

    assert response.status_code == 422
    assert response.json()["code"] == "validation_error"
    issue = response.json()["errors"][0]
    assert issue["loc"] == ["body", "current_password"]
    assert CURRENT_MESSAGE in issue["msg"]
    assert _login(world, "bob", STRONG_PASSWORD).status_code == 204  # 비밀번호가 그대로다.


def test_새_비밀번호가_규칙을_어기면_422이고_어긴_칸은_새_비밀번호이며_틀린_횟수에_들지_않는다(
    world: World,
) -> None:
    cookie = logged_in_cookie(world, "bob")

    responses = [_change(world, cookie, new="short") for _ in range(6)]

    assert {response.status_code for response in responses} == {422}
    issue = responses[0].json()["errors"][0]
    assert issue["loc"] == ["body", "new_password"]
    assert "too_short" in issue["msg"]
    assert account_row(world.server.settings, "bob")[:2] == (0, None)
    assert _change(world, cookie).status_code == 204  # 잠기지 않았다.


def test_지금_비밀번호가_틀려도_새_비밀번호의_규칙이_먼저라_규칙을_어기면_규칙만_알린다(
    world: World,
) -> None:
    cookie = logged_in_cookie(world, "bob")
    before = world.hasher.verify_count()

    response = _change(world, cookie, current=WRONG_PASSWORD, new="short")

    assert response.status_code == 422
    assert response.json()["errors"][0]["loc"] == ["body", "new_password"]
    assert world.hasher.verify_count() == before  # 견주지 않았다.


def test_본문의_칸이_틀리면_422이다(world: World) -> None:
    cookie = logged_in_cookie(world, "bob")

    response = httpx.post(
        world.server.base_url + PASSWORD,
        json={"current_password": "", "new_password": ""},
        headers=cookie,
    )

    assert response.status_code == 422
    assert {tuple(error["loc"]) for error in response.json()["errors"]} == {
        ("body", "current_password"),
        ("body", "new_password"),
    }


def test_지금_비밀번호를_네_번_틀린_뒤_다섯째에_맞게_적어_바꾸면_204이고_잠금이_남지_않는다(
    world: World,
) -> None:
    cookie = logged_in_cookie(world, "bob")
    for _ in range(4):
        assert _change(world, cookie, current=WRONG_PASSWORD).status_code == 422

    assert _change(world, cookie).status_code == 204

    assert account_row(world.server.settings, "bob")[:2] == (0, None)
    assert httpx.post(world.server.base_url + REFRESH, headers=cookie).status_code == 204


def test_지금_비밀번호를_다섯_번_틀리면_여섯째는_409_잠김이고_견주지_않는다(
    world: World,
) -> None:
    cookie = logged_in_cookie(world, "bob")
    for _ in range(5):
        assert _change(world, cookie, current=WRONG_PASSWORD).status_code == 422
    before = world.hasher.verify_count()

    response = _change(world, cookie)

    assert response.status_code == 409
    assert response.json()["code"] == "account_locked"
    assert world.hasher.verify_count() == before
    assert _login(world, "bob", STRONG_PASSWORD).status_code == 401  # 잠긴 동안은 로그인도 막힌다.


def test_잠금이_풀릴_때까지_기다리면_다시_바꿀_수_있다(world: World) -> None:
    cookie = logged_in_cookie(world, "bob")
    for _ in range(5):
        _change(world, cookie, current=WRONG_PASSWORD)
    world.clock.advance(timedelta(minutes=1, seconds=1))

    assert _change(world, cookie).status_code == 204


def test_견주는_사이에_링크로_비밀번호가_정해지면_바꾸기는_422이고_링크로_정한_비밀번호가_남는다(
    world: World,
) -> None:
    admin_cookie = logged_in_cookie(world, "alice")
    cookie = logged_in_cookie(world, "bob")
    link = httpx.post(f"{world.server.base_url}/api/v1/accounts/bob/link", headers=admin_cookie)
    token = link.json()["link_token"]
    world.hasher.hold()
    results: list[httpx.Response] = []
    changer = threading.Thread(target=lambda: results.append(_change(world, cookie)))
    changer.start()
    assert world.hasher.entered.wait(timeout=10), "바꾸기가 견줌에 닿지 않았다"

    spent = httpx.post(
        world.server.base_url + "/api/v1/auth/set-password",
        json={"token": token, "password": "Linkset1!xy"},
    )
    world.hasher.release()
    changer.join(timeout=10)

    assert spent.status_code == 204
    assert [response.status_code for response in results] == [422]
    assert results[0].json()["errors"][0]["loc"] == ["body", "current_password"]
    assert _login(world, "bob", "Linkset1!xy").status_code == 204
    assert _login(world, "bob", NEW_PASSWORD).status_code == 401


def test_비밀번호를_바꾼_일은_본인을_한_계정으로_로그인_기록에_남긴다(world: World) -> None:
    cookie = logged_in_cookie(world, "bob")
    request = httpx.post(
        world.server.base_url + PASSWORD,
        json={"current_password": STRONG_PASSWORD, "new_password": NEW_PASSWORD},
        headers={**cookie, "X-Forwarded-For": "198.51.100.9"},
    )
    assert request.status_code == 204

    changed = [
        event for event in login_events(world.server.settings) if event.kind == "password_changed"
    ]

    assert [(event.target, event.actor, event.remote_address) for event in changed] == [
        ("bob", "bob", "198.51.100.9")
    ]


def test_비활성으로_바뀐_계정은_짧은_JWT가_남아_있어도_비밀번호를_바꾸지_못한다(
    world: World,
) -> None:
    admin_cookie = logged_in_cookie(world, "alice")
    cookie = logged_in_cookie(world, "bob")
    httpx.put(
        f"{world.server.base_url}/api/v1/accounts/bob/active",
        json={"active": False},
        headers=admin_cookie,
    )

    response = _change(world, cookie)

    assert response.status_code == 401
    assert _login(world, "bob", STRONG_PASSWORD).status_code == 401
