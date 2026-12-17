"""릴리스 정보의 관리 API(diag-bundle 티켓 02, 명세 "관리 API", "권한", 스토리 2, 31).

실제 uvicorn 서버와 실제 테스트 PostgreSQL 위에서 돈다. `alice`는 시스템 관리자, `bob`은 관리자다.
응답의 값과 차례가 `rag-engine --version`이 찍는 것과 같은지 본다(명세 "명령 시험").
"""

import os
from typing import Final

import httpx
import pytest
from tests.harness import LogCapture
from tests.support.login_world import World, logged_in_cookie

from rag_engine.main import main
from rag_engine.server.tool_models import FORMAT_VERSION

PATH: Final = "/api/v1/admin/release"
LOGIN_PATH: Final = "/api/v1/auth/login"


def _version_output(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> list[str]:
    """필수 설정 없이 도는 `--version`의 출력. 개발자 셸의 `RAG_*`가 결과를 바꾸지 못하게 지운다."""
    for name in [name for name in os.environ if name.startswith("RAG_")]:
        monkeypatch.delenv(name)
    capsys.readouterr()
    with pytest.raises(SystemExit) as caught:
        main(["--version"])
    assert caught.value.code == 0
    return capsys.readouterr().out.splitlines()


def test_시스템_관리자의_쿠키로_부르면_200과_릴리스_번호와_계약마다의_버전이_온다(
    world: World,
) -> None:
    response = httpx.get(world.server.base_url + PATH, headers=logged_in_cookie(world, "alice"))

    assert response.status_code == 200, f"시스템 관리자의 쿠키가 거절됐다: {response.status_code}"
    body = response.json()
    assert list(body) == ["release", "contracts"]
    assert all(list(contract) == ["name", "version"] for contract in body["contracts"])
    assert body["contracts"][0] == {"name": "검색 도구의 형식", "version": FORMAT_VERSION}


def test_응답의_값과_차례가_version_명령의_출력과_같다(
    world: World,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    log_capture: LogCapture,
) -> None:
    body = httpx.get(world.server.base_url + PATH, headers=logged_in_cookie(world, "alice")).json()
    # 서버는 응답을 보낸 뒤에 `http_request` 줄을 찍고, 서버와 시험이 한 프로세스라 그 줄이 같은
    # stdout에 늦게 섞인다. 이 시험이 보낸 두 요청(로그인과 릴리스 조회)의 줄이 모두 온 뒤에 부른다.
    # 개수만 세면 앞선 요청의 줄이 모자란 몫을 채우므로, 온 줄이 그 두 요청의 것인지도 본다.
    logged = log_capture.events("http_request", count=2)
    assert {line["path"] for line in logged} == {LOGIN_PATH, PATH}, (
        f"기다린 로그 줄이 이 시험의 두 요청이 아니다: {logged!r}"
    )

    lines = _version_output(capsys, monkeypatch)

    assert lines[0] == f"rag-engine {body['release']}", f"명령의 첫 줄이 다르다: {lines[0]!r}"
    assert lines[1:] == [
        f"{contract['name']} {contract['version']}" for contract in body["contracts"]
    ], f"명령의 계약 줄이 응답과 다르다: {lines[1:]!r}"


def test_관리자의_쿠키는_403이다(world: World) -> None:
    response = httpx.get(world.server.base_url + PATH, headers=logged_in_cookie(world, "bob"))

    assert response.status_code == 403, (
        f"관리자의 쿠키가 시스템 경로를 열었다: {response.status_code}"
    )


def test_인증_토큰은_403이다(world: World) -> None:
    response = httpx.get(
        world.server.base_url + PATH,
        headers={"Authorization": f"Bearer {world.server.admin_token}"},
    )

    assert response.status_code == 403, f"인증 토큰이 시스템 경로를 열었다: {response.status_code}"


def test_로그인하지_않은_요청은_401이다(world: World) -> None:
    assert httpx.get(world.server.base_url + PATH).status_code == 401
