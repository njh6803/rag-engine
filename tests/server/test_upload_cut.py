"""상한을 넘는 업로드를 다 받기 전에 끊는다(release-0-1 03, 명세 "상한을 넘는 파일을 받다가
끊는다").

끊는 자리는 상한(`RAG_MAX_UPLOAD_MB`)에 1MiB를 더한 값이다. 상한을 1MiB로 두어 끊는 자리가 2MiB다.

"다 받기 전에"는 보내는 쪽이 끝까지 보내지 않은 것으로 본다. HTTP 라이브러리는 본문을 다 보낸 뒤에야
답을 읽기도 하고, 쉬지 않고 보내면 답보다 본문이 먼저 끝나기도 해 맞게 지은 서버에서도 빨갛다.
그래서 소켓으로 직접 보내며 조각마다 잠깐 쉬어 답을 본다. 걸린 시간으로 판정하지 않는다.
"""

import http.client
import json
import select
import socket
from collections.abc import Callable, Iterator
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import psycopg
import pytest
from tests.harness import RunningServer

PATH = "/api/v1/ingest/documents"
_MIB = 1024 * 1024
_LIMIT = _MIB  # run_server(max_upload_mb=1)
_CUT = _LIMIT + _MIB
_PIECE = 64 * 1024
# 끊는 자리를 넘긴 뒤에도 남는 조각(약 100개)마다 쉬므로, 답이 몇 초 늦어도 다 보내기 전에 본다.
_PAUSE_SECONDS = 0.05
_SOCKET_TIMEOUT_SECONDS = 10
_BOUNDARY = "cut-test-boundary"
_REFUSED = "업로드가 크기 상한을 넘었다"


@pytest.fixture
def small(run_server: Callable[..., RunningServer]) -> RunningServer:
    return run_server(max_upload_mb=1)


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _connect(server: RunningServer) -> socket.socket:
    address = urlsplit(server.base_url)
    assert address.hostname is not None and address.port is not None
    return socket.create_connection(
        (address.hostname, address.port), timeout=_SOCKET_TIMEOUT_SECONDS
    )


def _head(server: RunningServer, token: str | None, *extra: str) -> bytes:
    lines = [
        f"POST {PATH} HTTP/1.1",
        f"Host: {urlsplit(server.base_url).netloc}",
        f"Content-Type: multipart/form-data; boundary={_BOUNDARY}",
        *([] if token is None else [f"Authorization: Bearer {token}"]),
        *extra,
    ]
    return ("\r\n".join(lines) + "\r\n\r\n").encode()


def _answer(connection: socket.socket) -> tuple[http.client.HTTPResponse, bytes]:
    response = http.client.HTTPResponse(connection)
    response.begin()
    return response, response.read()


def _answer_to_head_only(
    server: RunningServer, token: str | None, length: int
) -> tuple[http.client.HTTPResponse, bytes]:
    """길이만 적고 본문은 한 바이트도 보내지 않은 채 답을 기다린다. 본문을 읽으려는 서버라면 답하지
    않아 시간 초과가 난다."""
    with _connect(server) as connection:
        connection.sendall(_head(server, token, f"Content-Length: {length}"))
        return _answer(connection)


def _chunk(data: bytes) -> bytes:
    return f"{len(data):x}\r\n".encode() + data + b"\r\n"


def _send_until_answered(
    server: RunningServer, total: int
) -> tuple[int, http.client.HTTPResponse, bytes]:
    """길이를 적지 않고 `total`바이트까지 조각으로 보내다 답이 오면 멈춘다. 보낸 양과 답을 낸다. 끝
    조각(길이 0)은 보내지 않으므로, 본문의 끝을 기다리는 서버라면 답하지 않아 시간 초과가 난다."""
    opening = (
        f"--{_BOUNDARY}\r\n"
        'Content-Disposition: form-data; name="file"; filename="big.pdf"\r\n'
        "Content-Type: application/pdf\r\n\r\n"
    ).encode()
    with _connect(server) as connection:
        head = _head(server, server.admin_token, "Transfer-Encoding: chunked")
        connection.sendall(head + _chunk(opening))
        sent = len(opening)
        while sent < total:
            connection.sendall(_chunk(b"0" * _PIECE))
            sent += _PIECE
            if select.select([connection], [], [], _PAUSE_SECONDS)[0]:
                break
        response, body = _answer(connection)
    return sent, response, body


def _assert_upload_too_large(
    status: int, content_type: str | None, body: bytes, request_id: str
) -> None:
    assert status == 413, body
    assert content_type is not None and content_type.startswith("application/problem+json"), (
        content_type
    )
    problem = json.loads(body)
    assert problem["code"] == "upload_too_large"
    assert problem["detail"] == _REFUSED
    assert problem["status"] == 413
    assert problem["request_id"] == request_id


def _assert_problem(response: http.client.HTTPResponse, body: bytes) -> None:
    _assert_upload_too_large(
        response.status,
        response.getheader("content-type"),
        body,
        response.getheader("x-request-id") or "",
    )


def _blobs(server: RunningServer) -> list[Path]:
    return [path for path in (server.settings.data_dir / "blobs").rglob("*") if path.is_file()]


def _counts(server: RunningServer) -> tuple[int, int]:
    with psycopg.connect(server.settings.database_url, autocommit=True) as connection:
        row = connection.execute(
            "SELECT (SELECT count(*) FROM documents), (SELECT count(*) FROM jobs)"
        ).fetchone()
    assert row is not None
    documents, jobs = row
    assert isinstance(documents, int) and isinstance(jobs, int)
    return documents, jobs


def _assert_nothing_left(server: RunningServer) -> None:
    assert _counts(server) == (0, 0)
    assert _blobs(server) == []


def test_길이가_끊는_자리를_넘는_요청은_본문을_받지_않고_413이다(small: RunningServer) -> None:
    response, body = _answer_to_head_only(small, small.admin_token, _CUT + 1)

    _assert_problem(response, body)
    _assert_nothing_left(small)


def test_길이를_적지_않은_큰_업로드는_다_보내기_전에_413이다(small: RunningServer) -> None:
    total = _CUT * 4

    sent, response, body = _send_until_answered(small, total)

    assert sent < total, f"{sent}바이트를 다 보낸 뒤에 답이 왔다"
    _assert_problem(response, body)
    _assert_nothing_left(small)


def _multipart_of(total: int) -> tuple[bytes, str]:
    """파일이 상한과 같은 크기이고 요청 본문 전체가 `total`바이트인 폼. 남는 몫은 `metadata`가 쓴다.
    본문과 `Content-Type`을 낸다."""
    file = b"%PDF-" + b"0" * (_LIMIT - 5)

    def build(padding: int) -> httpx.Request:
        request = httpx.Request(
            "POST",
            "http://test",
            files={"file": ("규정.pdf", file)},
            data={"metadata": json.dumps({"a": "x" * padding})},
        )
        request.read()
        return request

    request = build(total - len(build(0).content))
    assert len(request.content) == total
    return request.content, request.headers["content-type"]


def _in_pieces(content: bytes) -> Iterator[bytes]:
    for start in range(0, len(content), _PIECE):
        yield content[start : start + _PIECE]


def _post_raw(
    server: RunningServer, content: bytes, content_type: str, *, chunked: bool, query: str = ""
) -> httpx.Response:
    """지은 본문을 그대로 보낸다. `chunked`면 길이를 적지 않고 조각으로 보낸다."""
    return httpx.post(
        server.base_url + PATH + query,
        headers={**_auth(server.admin_token), "Content-Type": content_type},
        content=_in_pieces(content) if chunked else content,
    )


@pytest.mark.parametrize("chunked", [False, True], ids=["length", "chunked"])
def test_상한_안의_파일은_요청_전체가_끊는_자리까지만_지난다(
    small: RunningServer, *, chunked: bool
) -> None:
    over, content_type = _multipart_of(_CUT + 1)

    refused = _post_raw(small, over, content_type, chunked=chunked)

    _assert_upload_too_large(
        refused.status_code,
        refused.headers["content-type"],
        refused.content,
        refused.headers["x-request-id"],
    )
    _assert_nothing_left(small)

    exact, content_type = _multipart_of(_CUT)

    accepted = _post_raw(small, exact, content_type, chunked=chunked)

    assert accepted.status_code == 202, accepted.text


@pytest.mark.parametrize("chunked", [False, True], ids=["length", "chunked"])
def test_너무_큰_파일은_이름이_어긋나도_422가_아니라_413이다(
    small: RunningServer, *, chunked: bool
) -> None:
    file = ("big.pdf", b"%PDF-" + b"0" * (_CUT * 2))
    requests = {
        "query": httpx.Request("POST", "http://test?zzz=1", files={"file": file}),
        "empty": httpx.Request("POST", "http://test", files={"file": file}, data={"group": ""}),
        "repeated": httpx.Request(
            "POST", "http://test", files={"file": file}, data={"source": ["a", "b"]}
        ),
    }

    answers: dict[str, tuple[int, str]] = {}
    for name, request in requests.items():
        request.read()
        query = request.url.query.decode()
        response = _post_raw(
            small,
            request.content,
            request.headers["content-type"],
            chunked=chunked,
            query=f"?{query}" if query else "",
        )
        answers[name] = (response.status_code, response.json()["code"])

    assert answers == {name: (413, "upload_too_large") for name in requests}
    _assert_nothing_left(small)


def test_토큰이_없거나_검색만_하는_토큰은_큰_파일에도_401과_403을_받는다(
    small: RunningServer,
) -> None:
    reader = httpx.post(
        small.base_url + "/api/v1/admin/tokens",
        headers=_auth(small.admin_token),
        json={"name": "읽기", "role": "reader"},
    ).json()["token"]

    anonymous, _ = _answer_to_head_only(small, None, _CUT + 1)
    forbidden, _ = _answer_to_head_only(small, reader, _CUT + 1)

    assert (anonymous.status, forbidden.status) == (401, 403)


def test_지우기는_끊는_자리를_넘는_본문도_지금처럼_받지_않는_본문이다(small: RunningServer) -> None:
    response = httpx.request(
        "DELETE",
        small.base_url + PATH,
        headers=_auth(small.admin_token),
        params={"key": "a.pdf"},
        content=b"0" * (_CUT + 1),
    )

    assert response.status_code == 422, response.text
    assert [issue["loc"] for issue in response.json()["errors"]] == [["body"]]


def test_평가_세트의_CSV에는_문서의_끊는_자리를_걸지_않는다(small: RunningServer) -> None:
    response = httpx.post(
        small.base_url + "/api/v1/admin/evaluation-sets/imports",
        headers=_auth(small.admin_token),
        files={"file": ("queries.csv", b"0" * (_CUT + 1))},
        data={"name": "큰 표"},
    )

    # 다 받아서 파일을 CSV로 읽은 뒤의 답이다(칸 하나가 파이썬 `csv`의 칸 상한을 넘는다).
    assert (response.status_code, response.json()["code"]) == (422, "csv_invalid"), response.text
