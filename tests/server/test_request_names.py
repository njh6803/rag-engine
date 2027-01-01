"""이름을 잘못 적은 요청을 거절한다(release-0-1 티켓 01, 명세 "모르는 이름을 거절한다").

`/api/v1`은 받는다고 적히지 않은 이름과 본문을 422 `validation_error`로 거절하고 어느 이름인지
`errors[].loc`에 적는다. 그냥 넘기면 적은 사람의 뜻과 다른 일이 벌어진다(지울 원천을 `sorce`로
적으면 기본 원천의 문서가 지워진다). 실제 uvicorn 서버와 실제 테스트 PostgreSQL 위에서 돈다.
"""

import socket
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final
from urllib.parse import urlsplit

import httpx
import psycopg
import pytest
from psycopg import sql
from pydantic import BaseModel, Field, TypeAdapter
from tests.harness import RunningServer
from tests.support.evaluation_documents import seed_content, seed_document
from tests.support.login_world import (
    STRONG_PASSWORD,
    World,
    live_login_count,
    logged_in_cookie,
)

from rag_engine.domain.media_types import PDF_MIME
from rag_engine.server.contract import contract_document

INGEST: Final = "/api/v1/ingest/documents"
SETS: Final = "/api/v1/admin/evaluation-sets"
NIL_ID: Final = "00000000-0000-7000-8000-000000000000"
PDF: Final = b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n1 0 obj\n<<>>\nendobj\n"
CSV: Final = "query,group,style,tags,source,key,passage,page\r\n연차?,,,,docs,a.md,,\r\n".encode()
HTTP_METHODS: Final = ("get", "put", "post", "delete", "patch")
STARTED: Final = datetime(2026, 12, 9, 8, 32, 0, tzinfo=UTC)

_PATHS = TypeAdapter(dict[str, dict[str, dict[str, object]]])


class _Error(BaseModel):
    loc: list[str | int]
    type: str


class _Problem(BaseModel):
    code: str
    errors: list[_Error]


class _Shape(BaseModel):
    type: str | None = None
    any_of: list["_Shape"] = Field(default=[], alias="anyOf")

    def is_list(self) -> bool:
        return self.type == "array" or any(option.is_list() for option in self.any_of)


class _Parameter(BaseModel):
    name: str
    location: str = Field(alias="in")
    shape: _Shape = Field(alias="schema")


def _documented_query(parameters: object) -> tuple[tuple[str, str], ...]:
    found = TypeAdapter(list[_Parameter]).validate_python(parameters)
    return tuple(
        (parameter.name, "x")
        for parameter in found
        if parameter.location == "query"
        for _ in range(2 if parameter.shape.is_list() else 1)
    )


@dataclass(frozen=True, slots=True)
class _Operation:
    operation_id: str
    method: str
    path: str
    request_body: object
    query: tuple[tuple[str, str], ...]
    """계약에 적힌 주소 뒤의 이름을 아무 값과 짝지은 것. 목록 꼴의 이름은 두 번 든다."""

    def url(self, server: RunningServer) -> str:
        """경로의 자리마다 없는 식별자를 채운 주소."""
        parts = self.path.replace("{", "\0").replace("}", "\0").split("\0")
        filled = "".join(NIL_ID if index % 2 == 1 else part for index, part in enumerate(parts))
        return server.base_url + filled


def _api_operations() -> list[_Operation]:
    """계약의 `/api/v1` 오퍼레이션 전부. 훑은 것이 비면 시험이 헛돌므로 비면 실패한다."""
    paths = _PATHS.validate_python(contract_document()["paths"])
    found = [
        _Operation(
            str(body["operationId"]),
            method.upper(),
            path,
            body.get("requestBody"),
            _documented_query(body.get("parameters", [])),
        )
        for path, item in paths.items()
        if path.startswith("/api/v1/")
        for method, body in item.items()
        if method in HTTP_METHODS
    ]
    assert len(found) > 100, len(found)
    return found


def _refusal(response: httpx.Response) -> list[tuple[list[str | int], str]]:
    """거절(422 `validation_error`)의 어긋난 곳과 갈래. 다른 답이면 그 본문을 들어 실패한다."""
    assert response.status_code == 422, (response.status_code, response.text)
    problem = _Problem.model_validate_json(response.content)
    assert problem.code == "validation_error"
    return [(error.loc, error.type) for error in problem.errors]


def _auth(server: RunningServer) -> dict[str, str]:
    return {"Authorization": f"Bearer {server.admin_token}"}


def _count(server: RunningServer, table: str) -> int:
    with psycopg.connect(server.settings.database_url, autocommit=True) as connection:
        row = connection.execute(
            sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))
        ).fetchone()
    assert row is not None
    return int(row[0])


def _deleted_marks(server: RunningServer) -> list[object]:
    with psycopg.connect(server.settings.database_url, autocommit=True) as connection:
        return [row[0] for row in connection.execute("SELECT deleted_at FROM documents").fetchall()]


def _blob_count(server: RunningServer) -> int:
    return sum(1 for path in (server.settings.data_dir / "blobs").rglob("*") if path.is_file())


def _upload(
    server: RunningServer,
    *,
    data: Mapping[str, str | Sequence[str]] | None = None,
    files: list[tuple[str, tuple[str, bytes, str]]] | None = None,
) -> httpx.Response:
    return httpx.post(
        server.base_url + INGEST,
        headers=_auth(server),
        files=files or [("file", ("규정.pdf", PDF, PDF_MIME))],
        data=dict(data or {}),
    )


def _nothing_stored(server: RunningServer) -> None:
    assert (_count(server, "documents"), _count(server, "jobs"), _blob_count(server)) == (0, 0, 0)


# 수집(`ingest_document`)


@pytest.mark.parametrize("name", ["grop", "targets"])
def test_수집에_모르는_칸이_있으면_거절하고_작업도_원본도_남기지_않는다(
    server: RunningServer, name: str
) -> None:
    response = _upload(server, data={name: "인사"})

    assert _refusal(response) == [(["body", name], "extra_forbidden")]
    _nothing_stored(server)


@pytest.mark.parametrize("name", ["key", "source", "group", "metadata", "updated_at"])
def test_수집의_글_칸을_비워_보내면_거절한다(server: RunningServer, name: str) -> None:
    response = _upload(server, data={name: ""})

    assert _refusal(response) == [(["body", name], "empty")]
    _nothing_stored(server)


def test_수집에_한_번만_받는_칸을_두_번_적으면_거절한다(server: RunningServer) -> None:
    twice_key = _upload(server, data={"key": ["a.pdf", "b.pdf"]})
    twice_file = _upload(
        server,
        files=[("file", ("a.pdf", PDF, PDF_MIME)), ("file", ("b.pdf", PDF, PDF_MIME))],
    )

    assert _refusal(twice_key) == [(["body", "key"], "repeated")]
    assert _refusal(twice_file) == [(["body", "file"], "repeated")]
    _nothing_stored(server)


# 삭제(`delete_ingested_document`)


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ((("key", "규정.pdf"), ("sorce", "docs")), (["query", "sorce"], "extra_forbidden")),
        (
            (("key", "규정.pdf"), ("source", "upload"), ("source", "x")),
            (["query", "source"], "repeated"),
        ),
        ((("key", "규정.pdf"), ("key", "other.pdf")), (["query", "key"], "repeated")),
    ],
    ids=["sorce", "source-twice", "key-twice"],
)
def test_삭제의_주소_뒤_이름이_틀리면_거절하고_문서는_남는다(
    server: RunningServer,
    query: tuple[tuple[str, str], ...],
    expected: tuple[list[str], str],
) -> None:
    assert _upload(server).status_code == 202

    response = httpx.request(
        "DELETE", server.base_url + INGEST, headers=_auth(server), params=query
    )

    assert _refusal(response) == [expected]
    assert _deleted_marks(server) == [None]


def test_모르는_이름은_빠진_칸보다_먼저_알린다(server: RunningServer) -> None:
    response = httpx.request(
        "DELETE", server.base_url + INGEST, headers=_auth(server), params={"kye": "규정.pdf"}
    )

    assert _refusal(response) == [(["query", "kye"], "extra_forbidden")]


# CSV 로 올리는 두 요청


def _seed_evidence_document(server: RunningServer) -> None:
    url = server.settings.database_url
    document = seed_document(url, "docs", "a.md", at=STARTED)
    seed_content(url, document, ("휴가", 1), ("연차는 15일이다", 2), parsed_at=STARTED)


@pytest.mark.parametrize(
    ("data", "files", "expected"),
    [
        ({"name": "규정", "descripton": "x"}, 1, (["body", "descripton"], "extra_forbidden")),
        ({"name": ["규정", "다른 이름"]}, 1, (["body", "name"], "repeated")),
        ({"name": "규정"}, 2, (["body", "file"], "repeated")),
    ],
)
def test_CSV로_새_세트를_만드는_요청의_이름이_틀리면_거절한다(
    world: World,
    data: dict[str, str | list[str]],
    files: int,
    expected: tuple[list[str], str],
) -> None:
    server = world.server
    _seed_evidence_document(server)

    response = httpx.post(
        server.base_url + f"{SETS}/imports",
        headers=_auth(server),
        files=[("file", ("q.csv", CSV, "text/csv"))] * files,
        data=data,
    )

    assert _refusal(response) == [expected]
    assert _count(server, "eval_sets") == 0


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ({"mode": "append", "mod": "replace"}, (["body", "mod"], "extra_forbidden")),
        ({"mode": ["append", "replace"]}, (["body", "mode"], "repeated")),
    ],
)
def test_있는_세트에_CSV를_올리는_요청의_이름이_틀리면_거절한다(
    server: RunningServer,
    data: dict[str, str | list[str]],
    expected: tuple[list[str], str],
) -> None:
    created = httpx.post(server.base_url + SETS, headers=_auth(server), json={"name": "규정"})
    assert created.status_code == 201, created.text
    set_id = TypeAdapter(str).validate_python(created.json()["id"])

    response = httpx.post(
        server.base_url + f"{SETS}/{set_id}/imports",
        headers=_auth(server),
        files={"file": ("q.csv", CSV, "text/csv")},
        data=data,
    )

    assert _refusal(response) == [expected]


def test_설명을_비운_CSV_올리기는_지금처럼_받는다(world: World) -> None:
    server = world.server
    _seed_evidence_document(server)

    response = httpx.post(
        server.base_url + f"{SETS}/imports",
        headers=_auth(server),
        files={"file": ("q.csv", CSV, "text/csv")},
        data={"name": "규정", "description": ""},
        timeout=60,
    )

    assert response.status_code == 201, response.text


# JSON 본문 여섯


@pytest.mark.parametrize(
    ("method", "path", "body", "account"),
    [
        ("POST", "/api/v1/auth/login", {"name": "alice", "password": STRONG_PASSWORD}, None),
        ("POST", "/api/v1/auth/set-password", {"token": "x", "password": STRONG_PASSWORD}, None),
        (
            "POST",
            "/api/v1/auth/password",
            {"current_password": STRONG_PASSWORD, "new_password": STRONG_PASSWORD + "2"},
            "alice",
        ),
        ("POST", "/api/v1/accounts", {"name": "carol"}, "alice"),
        ("PUT", "/api/v1/accounts/bob/active", {"active": False}, "alice"),
        ("POST", "/api/v1/admin/search", {"query": "휴가", "knowledge_base": NIL_ID}, "alice"),
    ],
    ids=["login", "set-password", "change-password", "create-account", "set-active", "search"],
)
def test_JSON_본문의_모르는_칸은_거절하고_아무_일도_하지_않는다(
    world: World,
    method: str,
    path: str,
    body: dict[str, object],
    account: str | None,
) -> None:
    headers = {} if account is None else logged_in_cookie(world, account)
    logins = live_login_count(world.server.settings, "alice")

    response = httpx.request(
        method, world.server.base_url + path, headers=headers, json={**body, "zzz": 1}
    )

    assert _refusal(response) == [(["body", "zzz"], "extra_forbidden")]
    # 로그인 생성, 계정 생성, 비활성화, 비밀번호 변경이 모두 일어나지 않았다.
    assert live_login_count(world.server.settings, "alice") == logins
    assert _count(world.server, "operator_accounts") == 2
    logged_in_cookie(world, "bob")
    logged_in_cookie(world, "alice")


# 전체 오퍼레이션 훑기


def test_모든_API_오퍼레이션이_주소_뒤의_모르는_이름을_거절한다(world: World) -> None:
    cookie = logged_in_cookie(world, "alice")

    accepted: dict[str, object] = {}
    for operation in _api_operations():
        response = httpx.request(
            operation.method,
            operation.url(world.server),
            headers=cookie,
            params={"zzz": "1"},
        )
        if response.status_code != 422 or (["query", "zzz"], "extra_forbidden") not in _refusal(
            response
        ):
            accepted[operation.operation_id] = (response.status_code, response.text)

    assert accepted == {}


def test_계약에_적힌_주소_뒤의_이름은_모두_지나간다(world: World) -> None:
    """위 훑기의 반대쪽이다. 이름을 읽는 방법이 풀지 못하는 선언을 가진 경로가 생기면 여기서
    빨개진다. 모든 요청에 모르는 이름 `zzz`를 함께 실어, 처리하기 전에 거절로 끝나게 한다. 그 답이
    `zzz` 말고 다른 이름을 들면 실패다."""
    cookie = logged_in_cookie(world, "alice")
    with_query = [operation for operation in _api_operations() if operation.query]
    assert len(with_query) > 5, len(with_query)
    assert any(len(dict(operation.query)) < len(operation.query) for operation in with_query)

    refused: dict[str, object] = {}
    for operation in with_query:
        response = httpx.request(
            operation.method,
            operation.url(world.server),
            headers=cookie,
            params=(*operation.query, ("zzz", "1")),
        )
        found = _refusal(response) if response.status_code == 422 else []
        if found != [(["query", "zzz"], "extra_forbidden")]:
            refused[operation.operation_id] = (response.status_code, found)

    assert refused == {}, refused


def test_본문을_받지_않는_모든_API_오퍼레이션이_본문을_거절한다(world: World) -> None:
    cookie = logged_in_cookie(world, "alice")
    bodyless = [operation for operation in _api_operations() if operation.request_body is None]
    assert len(bodyless) > 40, len(bodyless)

    accepted: dict[str, object] = {}
    for operation in bodyless:
        response = httpx.request(
            operation.method, operation.url(world.server), headers=cookie, content=b"{}"
        )
        if response.status_code != 422 or _refusal(response) != [(["body"], "extra_forbidden")]:
            accepted[operation.operation_id] = (response.status_code, response.text)

    assert accepted == {}


@pytest.mark.parametrize("chunked", [False, True], ids=["empty", "chunked-empty"])
def test_빈_본문은_받지_않는_오퍼레이션을_지난다(server: RunningServer, *, chunked: bool) -> None:
    response = httpx.request(
        "DELETE",
        server.base_url + f"/api/v1/admin/tokens/{NIL_ID}",
        headers=_auth(server),
        content=iter(()) if chunked else b"",
    )

    assert response.status_code == 404, response.text


def test_본문이_끝나지_않아도_첫_바이트에서_거절한다(server: RunningServer) -> None:
    """본문을 끝까지 모으지 않는다. 조각 하나를 보내고 끝(길이 0인 조각)을 보내지 않은 채 답을
    기다린다. 모으는 서버라면 답하지 않아 시간 초과가 난다."""
    address = urlsplit(server.base_url)
    assert address.hostname is not None and address.port is not None
    head = (
        "POST /api/v1/admin/sources/x/check HTTP/1.1\r\n"
        f"Host: {address.netloc}\r\n"
        f"Authorization: Bearer {server.admin_token}\r\n"
        "Transfer-Encoding: chunked\r\n\r\n"
        "1\r\nx\r\n"
    ).encode()

    with socket.create_connection((address.hostname, address.port), timeout=10) as connection:
        connection.sendall(head)
        answer = connection.recv(65536)

    assert answer.startswith(b"HTTP/1.1 422 "), answer


def test_여러_번_적게_되어_있는_이름은_지금처럼_여러_번_받는다(server: RunningServer) -> None:
    """값은 조회가 빠른 상태로 고른다. `indexed` 거르기는 빈 데이터베이스에서도 2초쯤 걸려
    다른 실행과 겹치면 httpx의 기본 시간 제한 5초를 넘겼다(개발 PC에서 손으로 봤다. PostgreSQL의
    `jit`를 끄면 0.07초였다)."""
    response = httpx.get(
        server.base_url + "/api/v1/admin/documents",
        headers=_auth(server),
        params=[("overall_status", "failed"), ("overall_status", "skipped")],
    )

    assert response.status_code == 200, response.text


# 권한이 먼저다


@pytest.mark.parametrize(
    ("method", "path", "body", "token", "status"),
    [
        ("GET", "/api/v1/admin/jobs?zzz=1", None, False, 401),
        ("POST", "/api/v1/admin/search", {"zzz": 1}, False, 401),
        ("DELETE", f"/api/v1/admin/tokens/{NIL_ID}", {}, False, 401),
        ("GET", "/api/v1/accounts?zzz=1", None, True, 403),
    ],
)
def test_권한_판정이_이름_검사보다_먼저다(
    server: RunningServer,
    method: str,
    path: str,
    body: dict[str, object] | None,
    *,
    token: bool,
    status: int,
) -> None:
    response = httpx.request(
        method, server.base_url + path, headers=_auth(server) if token else {}, json=body
    )

    assert response.status_code == status, response.text


@pytest.mark.parametrize(
    ("method", "path"),
    [("POST", "/api/v1/auth/refresh"), ("GET", "/api/v1/auth/setup")],
)
def test_로그인_없이_여는_경로도_모르는_이름을_알린다(
    server: RunningServer, method: str, path: str
) -> None:
    response = httpx.request(method, server.base_url + path, params={"zzz": "1"})

    assert _refusal(response) == [(["query", "zzz"], "extra_forbidden")]
