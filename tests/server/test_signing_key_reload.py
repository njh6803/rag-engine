"""서명 키를 바꾼 뒤 도는 서버가 키를 다시 읽는 장면(admin 05, 명세 "서명 키와 로그인을 끊는 일",
Testing Decisions ①). 실제 uvicorn 서버와 테스트 PostgreSQL에 httpx로 접속한다. 시계는 가짜 시계이고
다시 읽기는 붙잡거나 실패시킬 수 있는 가짜 읽기로 바꿔 끼운다(`GatedSigningKeyReader`).

다시 읽기의 규칙 자체(한 번에 하나, 늦게 돌아온 결과 버리기, 실패해도 시각 적기, 경고 로그)는
`test_signing_key_cache.py`가 서버 없이 본다. 여기서는 옛 짧은 JWT가 밖에서 어떻게 보이는지를
본다.
"""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta

import httpx
import pytest
from tests.harness import RunningServer
from tests.support.login_world import (
    STRONG_PASSWORD,
    FakeClock,
    GatedSigningKeyReader,
    RecordingHasher,
    seed_account,
)

from rag_engine.adapters.postgres.bootstrap import rotate_signing_key_in_database
from rag_engine.domain.operators import OperatorTier

LOGIN = "/api/v1/auth/login"
REFRESH = "/api/v1/auth/refresh"
TOKENS = "/api/v1/admin/tokens"


@dataclass(frozen=True, slots=True)
class KeyWorld:
    server: RunningServer
    clock: FakeClock
    reader: GatedSigningKeyReader

    def rotate(self) -> None:
        rotate_signing_key_in_database(self.server.settings)

    def logged_in(self) -> dict[str, str]:
        response = httpx.post(
            self.server.base_url + LOGIN, json={"name": "alice", "password": STRONG_PASSWORD}
        )
        assert response.status_code == 204, response.text
        return _cookie_of(response)

    def tokens(self, cookie: dict[str, str]) -> int:
        return httpx.get(self.server.base_url + TOKENS, headers=cookie).status_code

    def refresh(self, cookie: dict[str, str]) -> httpx.Response:
        return httpx.post(self.server.base_url + REFRESH, headers=cookie)


def _cookie_of(response: httpx.Response) -> dict[str, str]:
    pairs = [line.split(";", 1)[0] for line in response.headers.get_list("set-cookie")]
    return {"Cookie": "; ".join(pairs)}


@pytest.fixture
def key_world(
    run_server: Callable[..., RunningServer], seeded_database_url: str
) -> Callable[..., KeyWorld]:
    def build(reload_timeout: float = 5.0) -> KeyWorld:
        clock = FakeClock()
        reader = GatedSigningKeyReader(seeded_database_url)
        server = run_server(
            clock=clock,
            hasher=RecordingHasher(),
            signing_key_reader=reader,
            signing_key_reload_timeout=reload_timeout,
        )
        seed_account(server.settings, "alice", STRONG_PASSWORD, tier=OperatorTier.SYSTEM_ADMIN)
        return KeyWorld(server, clock, reader)

    return build


def test_10초_안에는_옛_JWT가_통하고_10초가_지나면_401이며_갱신하면_새_키로_이어진다(
    key_world: Callable[..., KeyWorld],
) -> None:
    world = key_world()
    old = world.logged_in()
    world.rotate()

    world.clock.advance(timedelta(seconds=9))
    assert world.tokens(old) == 200

    world.clock.advance(timedelta(seconds=1))
    assert world.tokens(old) == 401
    renewed = world.refresh(old)
    assert renewed.status_code == 204
    assert world.tokens(_cookie_of(renewed)) == 200


def test_요청_없이_10초를_넘긴_뒤_몰려온_요청은_모두_다시_읽기를_기다려_옛_JWT가_401이다(
    key_world: Callable[..., KeyWorld],
) -> None:
    world = key_world()
    old = world.logged_in()
    world.rotate()
    world.clock.advance(timedelta(seconds=11))
    world.reader.hold_next()
    statuses: list[int] = []

    def request() -> None:
        statuses.append(world.tokens(old))

    threads = [threading.Thread(target=request) for _ in range(4)]
    for thread in threads:
        thread.start()
    assert world.reader.entered.wait(timeout=10)
    time.sleep(0.3)
    # 도는 동안 온 요청은 메모리의 옛 키로 판정하지 않고 다시 읽기가 끝나기를 기다린다.
    assert statuses == []

    world.reader.release()
    for thread in threads:
        thread.join(timeout=10)

    assert statuses == [401] * 4
    assert world.reader.calls == 2


def test_다시_읽기가_한도를_넘기면_옛_키로_판정하고_10초_뒤_다음_읽기가_새_키를_쓴다(
    key_world: Callable[..., KeyWorld],
) -> None:
    # 한도는 붙잡힌 읽기를 포기하는 때이고, 그 뒤의 진짜 데이터베이스 읽기도 이 한도 안에 끝나야
    # 한다. 느린 기계에서 흔들리지 않도록 홀로 도는 시간의 넉넉한 배수로 둔다.
    world = key_world(reload_timeout=2.0)
    old = world.logged_in()
    world.clock.advance(timedelta(seconds=11))
    # 키를 바꾸기 전에 읽기를 시작해 붙잡는다. 이 읽기를 풀면 옛 키가 돌아온다.
    world.reader.hold_next()
    assert world.tokens(old) == 200
    world.rotate()

    world.clock.advance(timedelta(seconds=10))
    assert world.tokens(old) == 401
    # 붙잡아 둔 앞 읽기를 옛 키로 풀어도 새 키는 덮이지 않는다.
    world.reader.release()
    time.sleep(0.2)

    assert world.tokens(old) == 401
    assert world.reader.calls == 3
    renewed = world.refresh(old)
    assert renewed.status_code == 204
    assert world.tokens(_cookie_of(renewed)) == 200


def test_다시_읽기가_실패하는_동안은_10초를_넘겨서도_옛_JWT가_통하고_성공하면_401이다(
    key_world: Callable[..., KeyWorld],
) -> None:
    world = key_world()
    old = world.logged_in()
    world.rotate()
    world.reader.failing = True

    world.clock.advance(timedelta(seconds=11))
    assert world.tokens(old) == 200
    assert world.reader.calls == 2
    # 실패한 읽기도 시각을 적으므로 다음 다시 읽기는 그 뒤 10초에 선다.
    world.clock.advance(timedelta(seconds=5))
    assert world.tokens(old) == 200
    assert world.reader.calls == 2
    world.clock.advance(timedelta(seconds=6))
    assert world.tokens(old) == 200
    assert world.reader.calls == 3

    world.reader.failing = False
    world.clock.advance(timedelta(seconds=10))
    assert world.tokens(old) == 401
    renewed = world.refresh(old)
    assert renewed.status_code == 204
    assert world.tokens(_cookie_of(renewed)) == 200
