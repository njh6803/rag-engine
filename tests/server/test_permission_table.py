"""권한 표(admin 04, 명세 "권한 표"). 계약 파일의 오퍼레이션이 표와 꼭 맞고, 표의 줄마다 서버가
그대로 판정하는지 본다.

앞의 두 시험은 데이터베이스 없이 돈다. 뒤의 전수 시험은 계약 파일의 모든 오퍼레이션을 실제 HTTP로
부른다. 칸은 비워 보내 막힘이 없으면 404나 422로 끝나게 한다(권한은 칸의 형식보다 먼저 본다). 본문을
받지 않는 오퍼레이션에는 본문을 싣지 않는다(실으면 422라 그 뒤를 보지 못한다).
"""

from collections.abc import Iterable
from dataclasses import dataclass

import httpx
from pydantic import TypeAdapter
from tests.harness import RunningServer
from tests.support.login_world import (
    STRONG_PASSWORD,
    World,
    live_login_count,
)

from rag_engine.domain.diag_checks import SCREEN_TOTAL_LIMIT_SECONDS
from rag_engine.server.contract import contract_document
from rag_engine.server.permissions import PERMISSIONS, CookieAccess, Permission

LOGIN_PATH = "/api/v1/auth/login"
NIL_ID = "00000000-0000-7000-8000-000000000000"
HTTP_METHODS = {"get", "put", "post", "delete", "patch"}
# 진단 묶음 만들기는 설정의 서비스 이름(tei, reranker)을 실제로 조회하고, 답이 늦으면 점검 하나의
# 한도인 5초를 기다린 뒤에 201을 낸다. httpx의 기본값도 5초라 그때는 시험이 서버보다 먼저 끊는다.
# 그래서 점검 전체의 한도(20초)보다 길게 기다린다.
REQUEST_TIMEOUT_SECONDS = SCREEN_TOTAL_LIMIT_SECONDS + 10
_PATHS = TypeAdapter(dict[str, dict[str, dict[str, object]]])


@dataclass(frozen=True, slots=True)
class Operation:
    operation_id: str
    method: str
    path: str
    json_body: dict[str, object] | None


def _contract_operations() -> list[Operation]:
    paths = _PATHS.validate_python(contract_document()["paths"])
    operations: list[Operation] = []
    for path, item in paths.items():
        for method, body in item.items():
            if method in HTTP_METHODS:
                operation_id = body["operationId"]
                assert isinstance(operation_id, str)
                json_body: dict[str, object] | None = {} if "requestBody" in body else None
                operations.append(Operation(operation_id, method.upper(), path, json_body))
    return operations


def table_problems(operation_ids: Iterable[str], table: dict[str, Permission]) -> list[str]:
    """계약의 오퍼레이션 이름과 표의 열쇠가 어긋난 곳을 글로 적는다. 맞으면 빈 목록이다."""
    names = list(operation_ids)
    problems = [
        f"계약에 이름이 겹친다: {name}" for name in sorted(set(names)) if names.count(name) > 1
    ]
    problems += [f"표에 줄이 없다: {name}" for name in sorted(set(names) - table.keys())]
    problems += [f"표에만 있는 이름이다: {name}" for name in sorted(table.keys() - set(names))]
    return problems


def test_계약_파일의_오퍼레이션과_권한_표의_열쇠가_꼭_맞는다() -> None:
    names = [operation.operation_id for operation in _contract_operations()]

    assert table_problems(names, PERMISSIONS) == []


def test_표에서_줄_하나를_빼거나_표에만_있는_이름을_더하면_시험이_실패로_가린다() -> None:
    names = [operation.operation_id for operation in _contract_operations()]
    without_one = {key: value for key, value in PERMISSIONS.items() if key != "list_tokens"}
    with_extra = {**PERMISSIONS, "ghost_operation": Permission(CookieAccess.OPERATE, token=True)}

    assert table_problems(names, without_one) == ["표에 줄이 없다: list_tokens"]
    assert table_problems(names, with_extra) == ["표에만 있는 이름이다: ghost_operation"]
    assert table_problems([*names, "list_tokens"], PERMISSIONS) == [
        "계약에 이름이 겹친다: list_tokens"
    ]


def _cookie_header(response: httpx.Response) -> dict[str, str]:
    pairs = [line.split(";", 1)[0] for line in response.headers.get_list("set-cookie")]
    return {"Cookie": "; ".join(pairs)}


def _send(server: RunningServer, operation: Operation, headers: dict[str, str]) -> int:
    path = operation.path.replace("{", "\0").replace("}", "\0")
    parts = path.split("\0")
    filled = "".join(NIL_ID if index % 2 == 1 else part for index, part in enumerate(parts))
    sent = httpx.request(
        operation.method,
        server.base_url + filled,
        headers=headers,
        json=operation.json_body,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    return sent.status_code


def _is_denied_or_broken(status: int) -> bool:
    """권한 때문에 거절됐거나(401, 403) 처리하다 서버가 깨진(5xx) 응답인가.

    열려 있어야 할 줄에서 권한 검사나 처리기가 깨져 5xx가 나도 401과 403만 보면 초록이 되므로
    둘을 함께 실패로 센다. 계약이 허용하는 200, 204, 404, 422는 실패가 아니다.
    """
    return status in {401, 403} or status >= 500


def _logged_in_cookie(world: World, name: str = "bob") -> dict[str, str]:
    response = httpx.post(
        world.server.base_url + LOGIN_PATH, json={"name": name, "password": STRONG_PASSWORD}
    )
    assert response.status_code == 204, response.text
    return _cookie_header(response)


def test_로그인하지_않은_요청은_공개_경로_밖의_모든_오퍼레이션에서_401이다(world: World) -> None:
    results = {
        operation.operation_id: _send(world.server, operation, {})
        for operation in _contract_operations()
        if PERMISSIONS[operation.operation_id].cookie
        in {
            CookieAccess.OPERATE,
            CookieAccess.MANAGE_ACCOUNTS,
            CookieAccess.MANAGE_BACKUPS,
            CookieAccess.MANAGE_SYSTEM,
            CookieAccess.LOGGED_IN,
        }
    }

    assert {name: status for name, status in results.items() if status != 401} == {}


# 갱신은 쿠키의 갱신용 번호를 스스로 판정해 번호가 없으면 401을 낸다(권한 검사가 아니다). 그
# 401은 쿠키를 지우는 줄과 함께 오므로 `tests/server/test_cookie_refresh.py`가 따로 본다.
_OWN_JUDGMENT_401 = {"refresh_login"}


def test_공개_경로는_로그인_없이_401도_403도_아니다(world: World) -> None:
    results = {
        operation.operation_id: _send(world.server, operation, {})
        for operation in _contract_operations()
        if PERMISSIONS[operation.operation_id].cookie is CookieAccess.PUBLIC
        and operation.operation_id not in _OWN_JUDGMENT_401
    }

    assert results
    assert {name: status for name, status in results.items() if _is_denied_or_broken(status)} == {}


def test_표대로_인증_토큰은_토큰을_허용한_줄만_열고_나머지는_403이다(world: World) -> None:
    headers = {"Authorization": f"Bearer {world.server.admin_token}"}

    for operation in _contract_operations():
        permission = PERMISSIONS[operation.operation_id]
        status = _send(world.server, operation, headers)
        if permission.token:
            assert not _is_denied_or_broken(status), (operation, status)
        else:
            assert status == 403, (operation, status)


_SYSTEM_ADMIN_ONLY = {
    CookieAccess.MANAGE_ACCOUNTS,
    CookieAccess.MANAGE_BACKUPS,
    CookieAccess.MANAGE_SYSTEM,
}


def test_표대로_로그인한_관리자의_쿠키는_계정_관리와_백업_다루기와_시스템_화면_밖의_줄을_연다(
    world: World,
) -> None:
    headers = _logged_in_cookie(world)

    for operation in _contract_operations():
        permission = PERMISSIONS[operation.operation_id]
        if operation.operation_id == "log_out":
            continue  # 마지막에 따로 본다. 로그아웃은 로그인 한 건을 끊는다.
        status = _send(world.server, operation, headers)
        if permission.cookie in _SYSTEM_ADMIN_ONLY:
            assert status == 403, (operation, status)
        else:
            assert not _is_denied_or_broken(status), (operation, status)


def test_표대로_시스템_관리자의_쿠키는_모든_줄을_연다(world: World) -> None:
    headers = _logged_in_cookie(world, "alice")
    # 백업 목록은 폴더를 훑으므로 폴더가 있어야 열린 길로 끝난다(없으면 설치 고장으로 500이다).
    world.server.settings.backup_dir.mkdir(exist_ok=True)

    for operation in _contract_operations():
        if operation.operation_id == "log_out":
            continue
        status = _send(world.server, operation, headers)
        if PERMISSIONS[operation.operation_id].cookie is CookieAccess.PUBLIC:
            continue  # 로그인한 쿠키로 공개 경로를 부르면 그 경로의 몫이다.
        assert not _is_denied_or_broken(status), (operation, status)


def test_로그아웃은_쿠키_요청으로만_열린다(world: World) -> None:
    headers = _logged_in_cookie(world)

    url = world.server.base_url + "/api/v1/auth/logout"
    assert live_login_count(world.server.settings, "bob") == 1

    assert httpx.post(url, headers=headers).status_code == 204
    assert live_login_count(world.server.settings, "bob") == 0
