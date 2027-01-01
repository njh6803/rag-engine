"""요청 ID와 로그(명세 "로그, 요청 ID, 지연 기록", 스토리 37·38, ADR 0004·0015).

`http_request` 이벤트가 요청마다 한 줄 남고, 토큰 원문과 질의·문서 글은 어떤 줄에도 없다. 서버는
스레드에서 돌고 로그는 시험의 stdout으로 나온다.
"""

import json
import re
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import psycopg
import pytest
from psycopg import sql
from pydantic import TypeAdapter
from tests.harness import LogCapture, RunningServer

PATH = "/api/v1/admin/tokens"
SAMPLE_ID = "01960000-0000-7000-8000-000000000000"
CONTRACT_FILE = Path(__file__).resolve().parents[2] / "openapi.json"
HTTP_METHODS = {"get", "put", "post", "delete", "patch"}
_PATHS = TypeAdapter(dict[str, dict[str, object]])


def _auth(server: RunningServer) -> dict[str, str]:
    return {"Authorization": f"Bearer {server.admin_token}"}


def test_요청마다_http_request_한_줄이_응답_헤더의_요청_ID와_함께_남는다(
    server: RunningServer, log_capture: LogCapture
) -> None:
    log_capture.text()

    response = httpx.get(server.base_url + PATH, headers=_auth(server))

    (line,) = log_capture.events("http_request", count=1)
    assert line["request_id"] == response.headers["x-request-id"]
    assert (line["method"], line["path"], line["status"]) == ("GET", PATH, 200)
    assert isinstance(line["duration_ms"], float)
    assert line["duration_ms"] >= 0


def test_경로는_템플릿으로_남고_실제_id와_쿼리_문자열은_남지_않는다(
    server: RunningServer, log_capture: LogCapture
) -> None:
    log_capture.text()

    httpx.delete(f"{server.base_url}{PATH}/{SAMPLE_ID}", headers=_auth(server))
    httpx.get(server.base_url + "/health?key=비밀_문서_키")
    httpx.get(server.base_url + "/없는/경로/비밀")

    lines = log_capture.events("http_request", count=3)
    assert [(line["status"], line["path"]) for line in lines] == [
        (404, f"{PATH}/{{token_id}}"),
        (200, "/health"),
        (401, "unmatched"),
    ]
    text = log_capture.text()
    assert SAMPLE_ID not in text
    assert "비밀" not in text


def test_계정_경로도_템플릿으로_남고_계정_이름은_남지_않는다(
    server: RunningServer, log_capture: LogCapture
) -> None:
    log_capture.text()

    # 인증 토큰으로는 계정 관리가 403이지만 경로를 찾은 요청이라 템플릿이 남는다.
    httpx.post(f"{server.base_url}/api/v1/accounts/zed.person/link", headers=_auth(server))
    httpx.put(
        f"{server.base_url}/api/v1/accounts/zed.person/active",
        json={"active": False},
        headers=_auth(server),
    )

    lines = log_capture.events("http_request", count=2)
    assert [(line["status"], line["path"]) for line in lines] == [
        (403, "/api/v1/accounts/{name}/link"),
        (403, "/api/v1/accounts/{name}/active"),
    ]
    assert "zed.person" not in log_capture.text()


@pytest.mark.parametrize(
    ("path", "status"),
    [
        ("/api/v1/admin/evaluation-sets/imports", 422),
        ("/api/v1/admin/evaluation-schedules/preview", 422),
        ("/api/v1/admin/documents/reingest-failed", 202),
    ],
)
def test_다른_경로의_id_자리에도_맞는_주소는_실제로_답한_경로로_남는다(
    server: RunningServer, log_capture: LogCapture, path: str, status: int
) -> None:
    log_capture.text()

    httpx.post(server.base_url + path, headers=_auth(server))

    (line,) = log_capture.events("http_request", count=1)
    assert (line["method"], line["status"], line["path"]) == ("POST", status, path)


def test_메서드가_틀린_요청은_주소가_맞는_경로의_템플릿이_남는다(
    server: RunningServer, log_capture: LogCapture
) -> None:
    log_capture.text()

    response = httpx.put(f"{server.base_url}{PATH}/{SAMPLE_ID}", headers=_auth(server))

    # 지금은 모든 주소를 받는 `/mcp` 하위 앱이 404로 답한다.
    assert response.status_code in (404, 405)
    (line,) = log_capture.events("http_request", count=1)
    assert (line["method"], line["path"]) == ("PUT", f"{PATH}/{{token_id}}")


def test_계약_파일의_모든_요청이_제_경로의_템플릿으로_남는다(
    server: RunningServer, log_capture: LogCapture
) -> None:
    """인증 없이 보내 아무것도 바꾸지 않는다. 거절된 요청에도 경로는 남는다."""
    paths = _PATHS.validate_python(json.loads(CONTRACT_FILE.read_text(encoding="utf-8"))["paths"])
    operations = [
        (method.upper(), template)
        for template, item in paths.items()
        for method in item
        if method in HTTP_METHODS
    ]
    assert operations
    log_capture.text()

    sent: dict[str, tuple[str, str]] = {}
    with httpx.Client(base_url=server.base_url) as client:
        for method, template in operations:
            response = client.request(method, re.sub(r"\{[^}]+\}", SAMPLE_ID, template))
            sent[response.headers["x-request-id"]] = (method, template)

    lines = log_capture.events("http_request", count=len(operations))
    assert {line["request_id"]: (line["method"], line["path"]) for line in lines} == sent


def test_인증에_실패한_요청도_요청_ID와_상태가_로그에_남는다(
    server: RunningServer, log_capture: LogCapture
) -> None:
    log_capture.text()

    response = httpx.get(server.base_url + PATH)

    (line,) = log_capture.events("http_request", count=1)
    assert (line["request_id"], line["status"], line["path"]) == (
        response.headers["x-request-id"],
        401,
        PATH,
    )


def test_로그에_토큰_원문이_없다(server: RunningServer, log_capture: LogCapture) -> None:
    log_capture.text()
    wrong = "rag_wrong_token_value"
    created = httpx.post(
        server.base_url + PATH, headers=_auth(server), json={"name": "원문", "role": "reader"}
    ).json()
    own = {"Authorization": f"Bearer {created['token']}"}
    httpx.get(server.base_url + PATH, headers={"Authorization": f"Bearer {wrong}"})
    httpx.get(server.base_url + PATH, headers=own)
    httpx.post(server.mcp_url, headers={**own, "Host": "evil.example.com"}, json={})

    assert len(log_capture.events("http_request", count=4)) == 4
    text = log_capture.text()
    for secret in (wrong, created["token"], server.admin_token):
        assert secret not in text


def test_text_형식은_JSON이_아닌_한_줄이다(
    run_server: Callable[..., RunningServer], log_capture: LogCapture
) -> None:
    server = run_server(log_format="text")
    log_capture.text()

    httpx.get(server.base_url + "/health")

    (line,) = log_capture.lines_containing("http_request", count=1)
    assert not line.startswith("{")
    assert "path=/health" in line
    assert "status=200" in line


def test_처리하지_못한_오류는_500_internal_error이고_연결_정보와_원인_메시지를_남기지_않는다(
    run_server: Callable[..., RunningServer],
    seeded_database_url: str,
    make_seeded_database: Callable[[], str],
    log_capture: LogCapture,
) -> None:
    # 앱은 뜰 때 서명 키를 읽으므로 데이터베이스가 있어야 뜬다. 뜬 뒤에 그 데이터베이스를 지워
    # 요청 처리 중의 연결 실패를 만든다.
    doomed_url = make_seeded_database()
    doomed_name = urlsplit(doomed_url).path.lstrip("/")
    server = run_server(database_url=doomed_url)
    with psycopg.connect(seeded_database_url, autocommit=True) as admin:
        admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(doomed_name)))
    log_capture.text()

    response = httpx.get(server.base_url + PATH, headers=_auth(server))

    assert response.status_code == 500
    assert response.headers["content-type"] == "application/problem+json"
    body = response.json()
    assert (body["code"], body["request_id"]) == (
        "internal_error",
        response.headers["x-request-id"],
    )
    assert "detail" not in body
    (failure,) = log_capture.events("request_failed", count=1)
    assert failure["request_id"] == response.headers["x-request-id"]
    assert (failure["level"], failure["status"]) == ("error", 500)
    text = log_capture.text()
    assert doomed_name not in text
    assert "rag_test" not in text
