"""계정 관리 경로와 비밀번호 링크(admin 06, 명세 "계정 관리", "비밀번호 링크와 내 비밀번호 바꾸기",
"권한 표", "로그인 기록", Testing Decisions ①). 실제 uvicorn 서버와 테스트 PostgreSQL에 httpx로
접속한다. 시계와 해셔는 `create_app`에 바꿔 끼운다.

내 비밀번호 바꾸기는 `test_password_change.py`가 본다.
"""

import hashlib
import string
import threading
from datetime import datetime, timedelta

import httpx
import psycopg
import pytest
from tests.support.login_world import (
    STRONG_PASSWORD,
    World,
    account_row,
    live_login_count,
    logged_in_cookie,
    login_events,
)

ACCOUNTS = "/api/v1/accounts"
LOGIN = "/api/v1/auth/login"
REFRESH = "/api/v1/auth/refresh"
SET_PASSWORD = "/api/v1/auth/set-password"
NEW_PASSWORD = "Newpass1!x"
URL_SAFE = set(string.ascii_letters + string.digits + "-_")
LOGIN_FAILED_MESSAGE = "로그인하지 못했습니다"


def _create(world: World, cookie: dict[str, str], name: str) -> httpx.Response:
    return httpx.post(world.server.base_url + ACCOUNTS, json={"name": name}, headers=cookie)


def _new_link_token(world: World, cookie: dict[str, str], name: str) -> str:
    response = httpx.post(f"{world.server.base_url}{ACCOUNTS}/{name}/link", headers=cookie)
    assert response.status_code == 201, response.text
    return str(response.json()["link_token"])


def _set_password(world: World, token: str, password: str = STRONG_PASSWORD) -> httpx.Response:
    return httpx.post(
        world.server.base_url + SET_PASSWORD, json={"token": token, "password": password}
    )


def _account_with_password(world: World, name: str = "carol") -> str:
    """시스템 관리자가 계정을 만들고 당사자가 링크로 비밀번호를 정한 상태를 만든다."""
    created = _create(world, logged_in_cookie(world), name)
    assert created.status_code == 201, created.text
    assert _set_password(world, created.json()["link_token"]).status_code == 204
    return name


def _put_active(world: World, cookie: dict[str, str], name: str, *, active: bool) -> httpx.Response:
    return httpx.put(
        f"{world.server.base_url}{ACCOUNTS}/{name}/active", json={"active": active}, headers=cookie
    )


def _unlock(world: World, cookie: dict[str, str], name: str) -> httpx.Response:
    return httpx.post(f"{world.server.base_url}{ACCOUNTS}/{name}/unlock", headers=cookie)


def _login(world: World, name: str, password: str = STRONG_PASSWORD) -> httpx.Response:
    return httpx.post(world.server.base_url + LOGIN, json={"name": name, "password": password})


def _without_request_id(response: httpx.Response) -> dict[str, object]:
    body: dict[str, object] = response.json()
    return {key: value for key, value in body.items() if key != "request_id"}


def test_계정을_만들면_한_번만_나가는_링크_토큰과_스물네_시간_뒤_기한이_나온다(
    world: World,
) -> None:
    cookie = logged_in_cookie(world)
    created_at = world.clock()

    response = _create(world, cookie, "Carol")

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "carol"  # 영문 대문자는 소문자로 바꾼다.
    assert len(body["link_token"]) == 43  # 32바이트 난수를 URL에 쓰는 base64로 적은 글
    assert set(body["link_token"]) <= URL_SAFE
    expires_at = datetime.fromisoformat(body["link_expires_at"])
    assert expires_at - created_at == timedelta(hours=24)


def test_서버에는_링크_토큰의_해시만_남고_토큰은_남지_않는다(world: World) -> None:
    created = _create(world, logged_in_cookie(world), "carol")
    token = created.json()["link_token"]

    # 토큰 원문이 어디에도 남지 않는다는 것은 표의 줄을 직접 읽어야 보인다.
    with psycopg.connect(world.server.settings.database_url) as connection:
        rows = connection.execute(
            "SELECT token_hash, account_name, used_at, revoked_at FROM password_links"
        ).fetchall()

    assert rows == [(hashlib.sha256(token.encode()).hexdigest(), "carol", None, None)]


def test_만든_계정은_비밀번호_미설정으로_목록에_보이고_링크로_정하면_활성이_된다(
    world: World,
) -> None:
    cookie = logged_in_cookie(world)
    created = _create(world, cookie, "carol")

    before = httpx.get(world.server.base_url + ACCOUNTS, headers=cookie)
    assert _set_password(world, created.json()["link_token"]).status_code == 204
    after = httpx.get(world.server.base_url + ACCOUNTS, headers=cookie)

    def states(response: httpx.Response) -> dict[str, str]:
        return {item["name"]: item["state"] for item in response.json()["accounts"]}

    assert states(before) == {"alice": "active", "bob": "active", "carol": "password_unset"}
    assert states(after)["carol"] == "active"


def test_계정_목록은_시스템_관리자를_먼저_이름순으로_내고_비활성_계정도_낸다(
    world: World,
) -> None:
    cookie = logged_in_cookie(world)
    _account_with_password(world, "zed")
    _account_with_password(world, "carol")
    assert _put_active(world, cookie, "carol", active=False).status_code == 204

    response = httpx.get(world.server.base_url + ACCOUNTS, headers=cookie)

    assert response.status_code == 200
    items = response.json()["accounts"]
    assert [(item["name"], item["tier"], item["state"]) for item in items] == [
        ("alice", "system_admin", "active"),
        ("bob", "admin", "active"),
        ("carol", "admin", "disabled"),
        ("zed", "admin", "active"),
    ]
    assert set(items[0]) == {"name", "tier", "state", "locked_until", "created_at"}


def test_잠긴_계정은_잠금이_풀리는_시각이_목록에_보이고_잠금이_풀린_뒤에는_비운다(
    world: World,
) -> None:
    cookie = logged_in_cookie(world)
    for _ in range(5):
        _login(world, "bob", "Wrong-pass1!")

    def bob_locked_until() -> str | None:
        items = httpx.get(world.server.base_url + ACCOUNTS, headers=cookie).json()["accounts"]
        return next(item["locked_until"] for item in items if item["name"] == "bob")

    locked = bob_locked_until()
    world.clock.advance(timedelta(minutes=1, seconds=1))

    assert locked is not None
    assert bob_locked_until() is None


@pytest.mark.parametrize("existing", ["bob", "BOB"])
def test_있는_이름으로_계정을_만들면_409이고_비활성_계정의_이름도_쓸_수_없다(
    world: World, existing: str
) -> None:
    cookie = logged_in_cookie(world)
    _put_active(world, cookie, "bob", active=False)

    response = _create(world, cookie, existing)

    assert response.status_code == 409
    assert response.json()["code"] == "account_already_exists"


@pytest.mark.parametrize("name", ["ab", "a" * 33, ".abc", "kim kim", "관리자1"])
def test_이름_규칙을_어긴_계정은_422이고_어긴_칸은_이름이다(world: World, name: str) -> None:
    response = _create(world, logged_in_cookie(world), name)

    assert response.status_code == 422
    assert response.json()["errors"][0]["loc"] == ["body", "name"]


def test_링크로_비밀번호를_정한_뒤_그_계정으로_로그인한다(world: World) -> None:
    created = _create(world, logged_in_cookie(world), "carol")

    spent = _set_password(world, created.json()["link_token"], NEW_PASSWORD)

    assert spent.status_code == 204
    assert not spent.headers.get_list("set-cookie")  # 자동으로 로그인시키지 않는다.
    assert _login(world, "carol", NEW_PASSWORD).status_code == 204
    assert _login(world, "carol", STRONG_PASSWORD).status_code == 401


def test_쓴_링크는_다시_쓸_수_없다(world: World) -> None:
    created = _create(world, logged_in_cookie(world), "carol")
    token = created.json()["link_token"]
    assert _set_password(world, token).status_code == 204

    again = _set_password(world, token, NEW_PASSWORD)

    assert again.status_code == 404
    assert again.json()["code"] == "link_unusable"
    assert again.json()["detail"] == "이 링크는 더 쓸 수 없습니다"
    assert _login(world, "carol", STRONG_PASSWORD).status_code == 204


def test_링크를_다시_만들면_앞_링크는_쓸_수_없고_새_링크는_쓸_수_있다(world: World) -> None:
    cookie = logged_in_cookie(world)
    first = _create(world, cookie, "carol").json()["link_token"]
    second = _new_link_token(world, cookie, "carol")

    stale = _set_password(world, first)
    fresh = _set_password(world, second)

    assert stale.status_code == 404
    assert stale.json()["code"] == "link_unusable"
    assert fresh.status_code == 204


def test_스물네_시간이_지난_링크는_쓸_수_없다(world: World) -> None:
    created = _create(world, logged_in_cookie(world), "carol")
    world.clock.advance(timedelta(hours=24, seconds=1))

    response = _set_password(world, created.json()["link_token"])

    assert response.status_code == 404
    assert response.json()["code"] == "link_unusable"


def test_기한의_시각_자체부터_링크는_쓸_수_없다(world: World) -> None:
    created = _create(world, logged_in_cookie(world), "carol")
    world.clock.advance(timedelta(hours=24))

    response = _set_password(world, created.json()["link_token"])

    assert response.status_code == 404
    assert response.json()["code"] == "link_unusable"


def test_스물네_시간이_되기_전의_링크는_쓸_수_있다(world: World) -> None:
    created = _create(world, logged_in_cookie(world), "carol")
    world.clock.advance(timedelta(hours=23, minutes=59))

    assert _set_password(world, created.json()["link_token"]).status_code == 204


def test_모르는_토큰과_형식이_틀린_본문의_답은_가른다(world: World) -> None:
    unknown = _set_password(world, "x" * 43)
    malformed = httpx.post(world.server.base_url + SET_PASSWORD, json={"token": "", "password": ""})

    assert unknown.status_code == 404
    assert unknown.json()["code"] == "link_unusable"
    assert malformed.status_code == 422


def test_링크가_쓸_수_없으면_비밀번호가_규칙을_어겨도_404이고_링크가_맞으면_규칙을_본다(
    world: World,
) -> None:
    created = _create(world, logged_in_cookie(world), "carol")

    unusable = _set_password(world, "x" * 43, "short")
    too_short = _set_password(world, created.json()["link_token"], "short")
    still_usable = _set_password(world, created.json()["link_token"])

    assert unusable.status_code == 404
    assert too_short.status_code == 422
    assert too_short.json()["errors"][0]["loc"] == ["body", "password"]
    assert "too_short" in too_short.json()["errors"][0]["msg"]
    assert still_usable.status_code == 204  # 규칙을 어겨 거절된 시도가 링크를 쓰지 않는다.


def test_같은_링크로_비밀번호_정하기를_동시에_둘_보내면_하나만_204이고_다른_하나는_404이다(
    world: World,
) -> None:
    created = _create(world, logged_in_cookie(world), "carol")
    token = created.json()["link_token"]
    gate = threading.Barrier(2)
    statuses: list[tuple[int, object]] = []

    def send(password: str) -> None:
        gate.wait()
        response = _set_password(world, token, password)
        statuses.append(
            (response.status_code, response.json().get("code") if response.text else None)
        )

    threads = [
        threading.Thread(target=send, args=(STRONG_PASSWORD,)),
        threading.Thread(target=send, args=(NEW_PASSWORD,)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(statuses, key=lambda item: item[0]) == [(204, None), (404, "link_unusable")]


def test_링크로_비밀번호를_정하면_그_계정의_로그인이_모두_끊기고_잠금이_풀린다(
    world: World,
) -> None:
    name = _account_with_password(world)
    cookie = logged_in_cookie(world, name)
    for _ in range(5):
        _login(world, name, "Wrong-pass1!")
    token = _new_link_token(world, logged_in_cookie(world), name)

    assert _set_password(world, token, NEW_PASSWORD).status_code == 204

    assert live_login_count(world.server.settings, name) == 0
    assert httpx.post(world.server.base_url + REFRESH, headers=cookie).status_code == 401
    failed_attempts, locked_until, _ = account_row(world.server.settings, name)
    assert (failed_attempts, locked_until) == (0, None)
    assert _login(world, name, NEW_PASSWORD).status_code == 204


def test_저장을_기다리는_사이_링크를_못_쓰게_하면_비밀번호는_바뀌지_않고_404이다(
    world: World,
) -> None:
    token = _create(world, logged_in_cookie(world), "carol").json()["link_token"]
    results: list[httpx.Response] = []
    with psycopg.connect(world.server.settings.database_url) as holder:
        # 계정의 줄을 잡아 두면 요청은 링크를 처음 본 뒤 저장 트랜잭션의 줄 잠금에서 기다린다.
        holder.execute("SELECT 1 FROM operator_accounts WHERE name = 'carol' FOR UPDATE")
        sender = threading.Thread(target=lambda: results.append(_set_password(world, token)))
        sender.start()
        _wait_until_a_request_waits_for_a_lock(world.server.settings.database_url)
        holder.execute("UPDATE password_links SET revoked_at = now() WHERE account_name = 'carol'")
        holder.commit()
    sender.join()

    assert [(response.status_code, response.json()["code"]) for response in results] == [
        (404, "link_unusable")
    ]
    assert account_row(world.server.settings, "carol")[2] is None  # 비밀번호가 정해지지 않았다.


def _wait_until_a_request_waits_for_a_lock(database_url: str) -> None:
    with psycopg.connect(database_url, autocommit=True) as observer:
        for _ in range(400):
            waiting = observer.execute(
                "SELECT count(*) FROM pg_stat_activity"
                " WHERE wait_event_type = 'Lock' AND datname = current_database()"
            ).fetchone()
            if waiting is not None and waiting[0] > 0:
                return
            threading.Event().wait(0.025)
    pytest.fail("요청이 줄 잠금에서 기다리지 않았다")


def test_비활성으로_바꿨다_되돌려도_그때_못_쓰게_한_링크는_다시_쓸_수_없다(world: World) -> None:
    cookie = logged_in_cookie(world)
    token = _create(world, cookie, "carol").json()["link_token"]

    _put_active(world, cookie, "carol", active=False)
    _put_active(world, cookie, "carol", active=True)

    result = _set_password(world, token)
    assert result.status_code == 404
    assert result.json()["code"] == "link_unusable"


def test_이미_잠기지_않은_계정의_잠금_풀기는_로그인_기록을_늘리지_않는다(world: World) -> None:
    cookie = logged_in_cookie(world)
    before = len(login_events(world.server.settings))

    assert _unlock(world, cookie, "bob").status_code == 204

    assert len(login_events(world.server.settings)) == before


def test_없는_계정에_링크_만들기와_비활성_바꾸기와_잠금_풀기를_하면_404이다(
    world: World,
) -> None:
    cookie = logged_in_cookie(world)

    responses = [
        httpx.post(f"{world.server.base_url}{ACCOUNTS}/nobody/link", headers=cookie),
        _put_active(world, cookie, "nobody", active=False),
        _unlock(world, cookie, "nobody"),
    ]

    assert [response.status_code for response in responses] == [404, 404, 404]
    assert {response.json()["code"] for response in responses} == {"account_not_found"}


def test_경로의_이름이_규칙을_어기면_422이다(world: World) -> None:
    cookie = logged_in_cookie(world)

    response = httpx.post(f"{world.server.base_url}{ACCOUNTS}/AB/link", headers=cookie)

    assert response.status_code == 422
    assert response.json()["errors"][0]["loc"] == ["path", "name"]


def test_비활성_계정에_링크를_만들면_409이다(world: World) -> None:
    cookie = logged_in_cookie(world)
    _account_with_password(world)
    _put_active(world, cookie, "carol", active=False)

    response = httpx.post(f"{world.server.base_url}{ACCOUNTS}/carol/link", headers=cookie)

    assert response.status_code == 409
    assert response.json()["code"] == "account_disabled"


def test_잠긴_계정의_잠금을_풀면_시계를_넘기지_않아도_로그인한다(world: World) -> None:
    cookie = logged_in_cookie(world)
    for _ in range(5):
        _login(world, "bob", "Wrong-pass1!")
    assert _login(world, "bob").status_code == 401

    unlocked = _unlock(world, cookie, "bob")

    assert unlocked.status_code == 204
    assert _login(world, "bob").status_code == 204
    assert account_row(world.server.settings, "bob")[:2] == (0, None)


def test_잠기지_않은_계정과_시스템_관리자의_계정에도_잠금_풀기는_204이다(world: World) -> None:
    cookie = logged_in_cookie(world)

    assert _unlock(world, cookie, "bob").status_code == 204
    assert _unlock(world, cookie, "alice").status_code == 204


def test_비활성으로_바꾸면_그_계정의_로그인_갱신_쓰지_않은_링크가_모두_막힌다(
    world: World,
) -> None:
    cookie = logged_in_cookie(world)
    name = _account_with_password(world)
    logged_in = logged_in_cookie(world, name)
    unused_link = _new_link_token(world, cookie, name)

    assert _put_active(world, cookie, name, active=False).status_code == 204

    assert live_login_count(world.server.settings, name) == 0
    assert _login(world, name).status_code == 401
    assert httpx.post(world.server.base_url + REFRESH, headers=logged_in).status_code == 401
    link_result = _set_password(world, unused_link, NEW_PASSWORD)
    assert link_result.status_code == 404
    assert link_result.json()["code"] == "link_unusable"


def test_비활성으로_바꾼_계정을_되돌리면_다시_로그인한다(world: World) -> None:
    cookie = logged_in_cookie(world)
    name = _account_with_password(world)
    _put_active(world, cookie, name, active=False)

    restored = _put_active(world, cookie, name, active=True)

    assert restored.status_code == 204
    assert _login(world, name).status_code == 204
    listed = httpx.get(world.server.base_url + ACCOUNTS, headers=cookie).json()["accounts"]
    assert next(item["state"] for item in listed if item["name"] == name) == "active"


def test_이미_그_상태인_계정에_바꾸기를_부르면_204이고_로그인_기록이_늘지_않는다(
    world: World,
) -> None:
    cookie = logged_in_cookie(world)
    name = _account_with_password(world)
    before = len(login_events(world.server.settings))

    assert _put_active(world, cookie, name, active=True).status_code == 204
    after_noop_enable = len(login_events(world.server.settings))
    assert _put_active(world, cookie, name, active=False).status_code == 204
    assert _put_active(world, cookie, name, active=False).status_code == 204
    after_disable_twice = len(login_events(world.server.settings))

    assert after_noop_enable == before
    assert after_disable_twice == before + 1  # 한 번 바꾼 일만 적는다.


def test_시스템_관리자의_계정에_링크_만들기와_비활성_바꾸기는_409_보호이다(world: World) -> None:
    cookie = logged_in_cookie(world)

    responses = [
        httpx.post(f"{world.server.base_url}{ACCOUNTS}/alice/link", headers=cookie),
        _put_active(world, cookie, "alice", active=False),
        _put_active(world, cookie, "alice", active=True),  # 이미 활성이어도 보호가 먼저다.
    ]

    assert [response.status_code for response in responses] == [409, 409, 409]
    assert {response.json()["code"] for response in responses} == {"account_protected"}
    assert _login(world, "alice").status_code == 204


def test_관리자의_쿠키는_계정_경로_다섯이_모두_403이고_본문의_형식도_보지_않는다(
    world: World,
) -> None:
    cookie = logged_in_cookie(world, "bob")
    base = world.server.base_url + ACCOUNTS

    responses = [
        httpx.get(base, headers=cookie),
        httpx.post(base, json={"name": "carol"}, headers=cookie),
        httpx.post(base, json={"nome": 1}, headers=cookie),  # 칸을 틀리게 적어도 422가 아니다.
        httpx.post(base + "/alice/link", headers=cookie),
        httpx.put(base + "/alice/active", json={"active": False}, headers=cookie),
        httpx.put(base + "/alice/active", json={"wrong": 1}, headers=cookie),
        httpx.post(base + "/alice/unlock", headers=cookie),
    ]

    assert [response.status_code for response in responses] == [403] * 7
    assert {response.json()["code"] for response in responses} == {"forbidden"}
    assert responses[0].json()["detail"] == "이 계정으로는 할 수 없습니다"


def test_맞는_관리_토큰으로도_계정_경로와_링크로_비밀번호_정하기는_403이다(world: World) -> None:
    headers = {"Authorization": f"Bearer {world.server.admin_token}"}
    base = world.server.base_url + ACCOUNTS

    responses = [
        httpx.get(base, headers=headers),
        httpx.post(base, json={"name": "carol"}, headers=headers),
        httpx.post(base + "/bob/link", headers=headers),
        httpx.put(base + "/bob/active", json={"active": False}, headers=headers),
        httpx.post(base + "/bob/unlock", headers=headers),
        httpx.post(
            world.server.base_url + SET_PASSWORD,
            json={"token": "x" * 43, "password": STRONG_PASSWORD},
            headers=headers,
        ),
        httpx.post(
            world.server.base_url + "/api/v1/auth/password",
            json={"current_password": STRONG_PASSWORD, "new_password": NEW_PASSWORD},
            headers=headers,
        ),
    ]

    assert [response.status_code for response in responses] == [403] * 7


def test_로그인하지_않은_요청은_계정_경로가_401이다(world: World) -> None:
    base = world.server.base_url + ACCOUNTS

    responses = [httpx.get(base), httpx.post(base, json={"name": "carol"})]

    assert [response.status_code for response in responses] == [401, 401]
    assert {response.json()["code"] for response in responses} == {"unauthenticated"}


@pytest.mark.parametrize("site", ["cross-site", "same-site", "none"])
def test_링크로_비밀번호_정하기에도_요청_출처_검사가_걸린다(world: World, site: str) -> None:
    created = _create(world, logged_in_cookie(world), "carol")

    response = httpx.post(
        world.server.base_url + SET_PASSWORD,
        json={"token": created.json()["link_token"], "password": STRONG_PASSWORD},
        headers={"Sec-Fetch-Site": site},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "이 요청의 출처를 받지 않습니다"
    # 거절된 요청이 링크를 쓰지 않았다.
    assert _set_password(world, created.json()["link_token"]).status_code == 204


def test_비밀번호_미설정_계정과_비활성_계정의_로그인_실패는_글자까지_같은_401이고_견줌이_한_번이다(
    world: World,
) -> None:
    cookie = logged_in_cookie(world)
    unset = _create(world, cookie, "dave").json()["name"]
    disabled = _account_with_password(world, "carol")
    _put_active(world, cookie, disabled, active=False)
    bodies: list[dict[str, object]] = []

    for name in (unset, disabled, "nobody"):
        before = world.hasher.verify_count()
        response = _login(world, name)
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"
        assert world.hasher.verify_count() - before == 1
        bodies.append(_without_request_id(response))

    assert bodies[0] == bodies[1] == bodies[2]
    assert bodies[0]["detail"] == LOGIN_FAILED_MESSAGE


def test_계정을_다루는_일은_그_일을_한_시스템_관리자와_함께_로그인_기록에_남는다(
    world: World,
) -> None:
    cookie = logged_in_cookie(world)
    created = _create(world, cookie, "carol")
    _new_link_token(world, cookie, "carol")
    assert _set_password(world, created.json()["link_token"]).status_code == 404  # 앞 링크라 실패
    token = _new_link_token(world, cookie, "carol")
    _set_password(world, token)
    _put_active(world, cookie, "carol", active=False)
    _put_active(world, cookie, "carol", active=True)
    for _ in range(5):
        _login(world, "bob", "Wrong-pass1!")
    _unlock(world, cookie, "bob")

    events = login_events(world.server.settings)

    login_kinds = {"login_succeeded", "login_failed", "locked"}
    managed = [
        (event.kind, event.target, event.actor) for event in events if event.kind not in login_kinds
    ]
    assert managed == [
        ("account_created", "carol", "alice"),
        ("link_created", "carol", "alice"),
        ("link_created", "carol", "alice"),
        ("link_created", "carol", "alice"),
        ("password_set_by_link", "carol", None),
        ("account_disabled", "carol", "alice"),
        ("account_enabled", "carol", "alice"),
        ("unlocked", "bob", "alice"),
    ]


def test_계정을_다루는_일의_로그인_기록은_한_계정과_접속한_주소를_적는다(world: World) -> None:
    cookie = logged_in_cookie(world)
    _create(world, cookie, "carol")
    link_request = httpx.post(
        f"{world.server.base_url}{ACCOUNTS}/carol/link",
        headers={**cookie, "X-Forwarded-For": "203.0.113.7"},
    )
    assert link_request.status_code == 201

    by_create, by_link_route = [
        event for event in login_events(world.server.settings) if event.kind == "link_created"
    ]

    assert by_create.remote_address is None
    assert by_link_route.remote_address == "203.0.113.7"
