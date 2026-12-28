"""mcp 2.3.0: 조회 주소의 도구 목록이 토큰마다 다르고, 서버를 다시 켜지 않아도 바뀌게 할 수 있는지
잰다.

검색 주소의 도구 셋은 `MCPServer`에 `@mcp.tool`로 등록한 고정된 목록이다. 미리 적어 둔 조회는
화면에서 저장하는 순간 도구가 되고 토큰마다 보이는 것이 다르므로, 목록을 부를 때마다 짓는
저수준 `Server`(`mcp.server.lowlevel.server.Server`)를 쓴다. 그 서버를 `two_mcp_mounts.py`의 배치
A대로 `/query`에 마운트하고, 문서 검색 쪽 `MCPServer`는 `/`에 그대로 마운트한다.

조회의 정의는 데이터베이스 대신 메모리의 목록이고, 토큰은 `Authorization` 헤더의 글자 `all`과
`one`이다. `all`은 연결 둘을 모두, `one`은 첫째 연결만 쓴다. 이름은 이 프로브만의 것이다.

무엇을 재는지(클라이언트가 2026-07-28 형식으로 붙을 때와, 그 전의 initialize 형식으로 붙을 때)
- a. 토큰마다 `tools/list`에 나오는 이름과, 한 조회의 입력 스키마와 표시다.
- b. 접속을 유지한 채 조회를 하나 더하면 다음 `tools/list`에 나오는지다.
- c. 부른 결과가 글과 구조화된 결과에 같은 내용으로 오는지, SDK 클라이언트가 출력 스키마로 하는
  검사를 지나는지다.
- d. 틀린 값(빠진 값, 모르는 값, 종류가 다른 값, 서버가 채우는 `requester_id`)이 무엇이 되는지다.
- e. 토큰이 쓰지 못하는 연결의 조회와 아예 없는 이름이 같은 답을 받는지다.
- f. `tools/call` 한 번에 목록을 짓는 처리기가 몇 번 도는지다. `get_tool_input_schema`를 주지 않을
  때와, 늘 `None`을 내는 함수를 줄 때를 견준다.
- g. 클라이언트가 요청의 `_meta`에 요청자를 실어 부르면 도구를 부르는 처리기가 그 값을 그대로
  보는지다. 요청자의 키는 ADR 0034의 것이고, 싣지 않고 부른 때도 본다.

실행: uv run python .scratch/query-server/probes/dynamic_tools.py
(저장소 루트에서. 바깥 네트워크와 데이터베이스는 쓰지 않는다. SDK의 로그는 stderr로 나간다.)
출력(stdout)은 같은 폴더의 `dynamic_tools.out.txt`다. 잰 판은 출력의 첫 줄이 찍는다.
"""

import asyncio
import json
import re
import socket
import threading
import time
from collections.abc import AsyncGenerator, Generator, Mapping
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum
from importlib.metadata import version
from typing import Final

import httpx2
import uvicorn
from fastapi import FastAPI
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.server import MCPServer
from mcp.server.context import ServerRequestContext
from mcp.server.lowlevel.server import Server
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import (
    CallToolRequestParams,
    CallToolResult,
    ListToolsResult,
    PaginatedRequestParams,
    TextContent,
    Tool,
    ToolAnnotations,
)
from pydantic import BaseModel, ConfigDict, JsonValue
from starlette.requests import Request
from starlette.types import ASGIApp, Receive, Scope, Send

PACKAGES: Final = ("mcp", "fastapi", "starlette", "uvicorn", "httpx2", "pydantic")
REQUESTER_KEY: Final = "io.github.njh6803/requester"
READ_ONLY: Final = ToolAnnotations(
    read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
)
DAY: Final = re.compile(r"\d{4}-\d{2}-\d{2}")
WHOLE: Final = re.compile(r"[+-]?\d+")
NUMBER: Final = re.compile(r"[+-]?\d+(\.\d+)?")


class Kind(StrEnum):
    TEXT = "text"
    INTEGER = "integer"
    DECIMAL = "decimal"
    DATE = "date"
    BOOLEAN = "boolean"


SCHEMA: Final[Mapping[Kind, dict[str, JsonValue]]] = {
    Kind.TEXT: {"type": "string"},
    Kind.INTEGER: {"type": "integer"},
    Kind.DECIMAL: {"type": "number"},
    Kind.DATE: {"type": "string", "format": "date"},
    Kind.BOOLEAN: {"type": "boolean"},
}


@dataclass(frozen=True, slots=True)
class Param:
    name: str
    kind: Kind
    description: str


@dataclass(frozen=True, slots=True)
class Query:
    name: str
    connection: str
    description: str
    params: tuple[Param, ...] = ()


class QueryResult(BaseModel):
    """모든 조회가 함께 쓰는 결과 형식. 이 모델의 스키마가 도구마다의 출력 스키마다."""

    model_config = ConfigDict(frozen=True)

    format_version: str
    columns: list[str]
    rows: list[list[str | int | float | bool | None]]
    truncated: bool


@dataclass(slots=True)
class Store:
    queries: list[Query]
    list_calls: int = 0
    requester: object = None


@dataclass(frozen=True, slots=True)
class Setting:
    """서버 하나. `lookup`이 참이면 `get_tool_input_schema`에 늘 `None`을 내는 함수를 준다."""

    lookup: bool
    store: Store = field(
        default_factory=lambda: Store(
            [
                Query(
                    "leave-balance",
                    "groupware",
                    "내 남은 연차를 돌려준다.",
                    (
                        Param("from_date", Kind.DATE, "찾기 시작하는 날"),
                        Param("days", Kind.INTEGER, "며칠 치를 볼지"),
                        Param("ratio", Kind.DECIMAL, "비율"),
                        Param("kind", Kind.TEXT, "휴가 종류"),
                        Param("used", Kind.BOOLEAN, "쓴 것만 볼지"),
                    ),
                ),
                Query("wms-stock", "wms", "창고의 재고를 돌려준다."),
            ]
        )
    )


SCOPES: Final[Mapping[str, frozenset[str] | None]] = {"all": None, "one": frozenset({"groupware"})}


class TokenGate:
    """제품의 인증 미들웨어 자리. 토큰을 읽어 scope에 둔다."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            header = Request(scope).headers.get("authorization", "")
            scope["probe_token"] = header.removeprefix("Bearer ")
        await self._app(scope, receive, send)


def visible(ctx: ServerRequestContext, store: Store) -> list[Query]:
    request: Request | None = ctx.request
    if request is None:
        raise LookupError("HTTP 요청 밖에서 불렸다")
    token: str = request.scope["probe_token"]
    allowed = SCOPES[token]
    return [query for query in store.queries if allowed is None or query.connection in allowed]


def tool_of(query: Query) -> Tool:
    properties: dict[str, JsonValue] = {
        param.name: {**SCHEMA[param.kind], "description": param.description}
        for param in query.params
    }
    required: list[JsonValue] = [param.name for param in query.params]
    return Tool(
        name=query.name,
        description=query.description,
        input_schema={
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        },
        output_schema=QueryResult.model_json_schema(),
        annotations=READ_ONLY,
    )


def read(kind: Kind, value: object) -> object:
    """부른 값 하나를 종류에 맞는 파이썬 값으로 바꾼다. 맞지 않으면 `ValueError`다."""
    match kind, value:
        case Kind.BOOLEAN, bool():
            return value
        case _, bool():
            raise ValueError
        case Kind.TEXT, str():
            return value
        case Kind.INTEGER, int():
            return value
        case Kind.INTEGER, float() if value.is_integer():
            return int(value)
        case Kind.INTEGER, str() if WHOLE.fullmatch(value):
            return int(value)
        case Kind.DECIMAL, int() | float():
            number = Decimal(str(value))
            if number.is_finite():
                return number
            raise ValueError
        case Kind.DECIMAL, str() if NUMBER.fullmatch(value):
            return Decimal(value)
        case Kind.DATE, str() if DAY.fullmatch(value):
            return date.fromisoformat(value)
        case _:
            raise ValueError


def wrong(query: Query, arguments: Mapping[str, object]) -> str | None:
    """틀린 까닭 한 줄. 값 자체는 싣지 않는다."""
    known = {param.name: param for param in query.params}
    unknown = sorted(set(arguments) - set(known))
    missing = [name for name in known if name not in arguments]
    if unknown:
        return f"모르는 값: {', '.join(unknown)}"
    if missing:
        return f"빠진 값: {', '.join(missing)}"
    for name, param in known.items():
        try:
            read(param.kind, arguments[name])
        except ValueError:
            return f"{name}의 종류가 다르다({param.kind})"
    return None


def text_result(text: str, *, is_error: bool) -> CallToolResult:
    return CallToolResult(content=[TextContent(type="text", text=text)], is_error=is_error)


def query_server(setting: Setting) -> Server:
    store = setting.store

    async def on_list_tools(
        ctx: ServerRequestContext, _params: PaginatedRequestParams | None
    ) -> ListToolsResult:
        store.list_calls += 1
        return ListToolsResult(tools=[tool_of(query) for query in visible(ctx, store)])

    async def on_call_tool(
        ctx: ServerRequestContext, params: CallToolRequestParams
    ) -> CallToolResult:
        store.requester = (ctx.meta or {}).get(REQUESTER_KEY)
        found = next((query for query in visible(ctx, store) if query.name == params.name), None)
        if found is None:
            return text_result(f"Unknown tool: {params.name}", is_error=True)
        arguments: Mapping[str, object] = params.arguments or {}
        problem = wrong(found, arguments)
        if problem is not None:
            body = {"code": "invalid_argument", "detail": problem}
            return text_result(json.dumps(body, ensure_ascii=False), is_error=True)
        values = [str(read(param.kind, arguments[param.name])) for param in found.params]
        output = QueryResult(
            format_version="1.0",
            columns=[param.name for param in found.params],
            rows=[[*values]],
            truncated=False,
        )
        return CallToolResult(
            content=[TextContent(type="text", text=output.model_dump_json())],
            structured_content=output.model_dump(mode="json"),
        )

    if setting.lookup:
        return Server(
            "probe-query",
            on_list_tools=on_list_tools,
            on_call_tool=on_call_tool,
            get_tool_input_schema=lambda _name: None,
        )
    return Server("probe-query", on_list_tools=on_list_tools, on_call_tool=on_call_tool)


def docs_server() -> MCPServer:
    mcp = MCPServer(name="probe-docs", version="0")

    @mcp.tool(name="search", annotations=READ_ONLY)
    def search(query: str = "") -> str:
        return f"docs:{query}"

    return mcp


def build(setting: Setting) -> FastAPI:
    security = TransportSecuritySettings(allowed_hosts=["127.0.0.1", "127.0.0.1:*"])
    docs = docs_server()
    query = query_server(setting)
    docs_app = docs.streamable_http_app(
        stateless_http=True, json_response=False, transport_security=security
    )
    query_app = query.streamable_http_app(
        stateless_http=True, json_response=False, transport_security=security
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        async with docs.session_manager.run(), query.session_manager.run():
            yield

    app = FastAPI(lifespan=lifespan)
    app.mount("/query", query_app)
    app.mount("/", docs_app)
    app.add_middleware(TokenGate)
    return app


@contextmanager
def serve(app: FastAPI) -> Generator[str]:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port: int = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.01)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(10)


@asynccontextmanager
async def connect(url: str, token: str, mode: str) -> AsyncGenerator[Client]:
    async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}) as http:
        async with Client(streamable_http_client(url, http_client=http), mode=mode) as client:
            yield client


def shown(result: CallToolResult) -> str:
    texts = [item.text for item in result.content if isinstance(item, TextContent)]
    return f"is_error={result.is_error} 글={texts} 구조화={result.structured_content is not None}"


GOOD: Final[Mapping[str, JsonValue]] = {
    "from_date": "2026-12-28",
    "days": 7,
    "ratio": 0.1,
    "kind": "연차",
    "used": True,
}
BAD: Final[tuple[tuple[str, dict[str, JsonValue]], ...]] = (
    ("빠진 값", {name: value for name, value in GOOD.items() if name != "days"}),
    ("모르는 값", {**GOOD, "extra": 1}),
    ("서버가 채우는 이름", {**GOOD, "requester_id": "1002"}),
    ("날짜 자리에 20261228", {**GOOD, "from_date": 20261228}),
    ("날짜 자리에 '2026-12-28T00:00:00'", {**GOOD, "from_date": "2026-12-28T00:00:00"}),
    ("날짜 자리에 '2026-02-30'", {**GOOD, "from_date": "2026-02-30"}),
    ("정수 자리에 7.5", {**GOOD, "days": 7.5}),
    ("글자 자리에 수", {**GOOD, "kind": 3}),
    ("참·거짓 자리에 'true'", {**GOOD, "used": "true"}),
)
LOOSE: Final[tuple[tuple[str, dict[str, JsonValue]], ...]] = (
    ("정수 자리에 7.0", {**GOOD, "days": 7.0}),
    ("정수 자리에 '7'", {**GOOD, "days": "7"}),
    ("소수 자리에 '1234.50'", {**GOOD, "ratio": "1234.50"}),
)


async def measure(base: str, setting: Setting, label: str, mode: str) -> None:
    url = f"{base}/query/mcp"
    say = f"[{label}]"
    async with connect(url, "all", mode) as client:
        print(f"{say} 붙은 형식: {client.protocol_version}")
        listed = await client.list_tools()
        print(f"{say} a. all의 목록: {[tool.name for tool in listed.tools]}")
        first = listed.tools[0]
        print(f"{say} a. 입력 스키마: {json.dumps(first.input_schema, ensure_ascii=False)}")
        marks = first.annotations
        shape = None if marks is None else marks.model_dump(exclude_none=True)
        print(f"{say} a. 표시: {shape}, ttl_ms={listed.ttl_ms}, cache_scope={listed.cache_scope}")
        async with connect(url, "one", mode) as narrow:
            names = [tool.name for tool in (await narrow.list_tools()).tools]
            print(f"{say} a. one의 목록: {names}")
        setting.store.queries.append(Query("added-later", "wms", "나중에 더한 조회"))
        names = [tool.name for tool in (await client.list_tools()).tools]
        print(f"{say} b. 접속한 채 더한 뒤 all의 목록: {names}")
        setting.store.queries.pop()
        result = await client.call_tool("leave-balance", dict(GOOD))
        same = [
            json.loads(item.text) == result.structured_content
            for item in result.content
            if isinstance(item, TextContent)
        ]
        print(f"{say} c. 부른 결과: {shown(result)}, 글과 구조화된 결과가 같다={same}")
        for name, arguments in BAD:
            print(f"{say} d. {name}: {shown(await client.call_tool('leave-balance', arguments))}")
        for name, arguments in LOOSE:
            result = await client.call_tool("leave-balance", arguments)
            print(f"{say} d. 받아 주는 값, {name}: {shown(result)}")
    async with connect(url, "one", mode) as narrow:
        for name in ("wms-stock", "no-such-query", "search"):
            print(f"{say} e. one이 {name}을 부름: {shown(await narrow.call_tool(name, {}))}")
    async with connect(url, "all", mode) as client:
        sent: dict[str, JsonValue] = {"anonymous": False, "id": "1001", "groups": ["hr", "인사팀"]}
        await client.call_tool("wms-stock", {}, meta={REQUESTER_KEY: sent})
        got = setting.store.requester
        print(f"{say} g. 요청자를 실어 부르면 처리기가 본 값: {got}, 보낸 값과 같다={got == sent}")
        await client.call_tool("wms-stock", {})
        print(f"{say} g. 싣지 않고 부르면 처리기가 본 값: {setting.store.requester}")
    async with connect(f"{base}/mcp", "one", mode) as docs:
        names = [tool.name for tool in (await docs.list_tools()).tools]
        print(f"{say} e. 문서 검색 주소의 목록: {names}")


async def count_listings(base: str, setting: Setting, label: str, mode: str) -> None:
    async with connect(f"{base}/query/mcp", "all", mode) as client:
        await client.list_tools()
        setting.store.list_calls = 0
        for _ in range(5):
            await client.call_tool("leave-balance", dict(GOOD))
        calls = setting.store.list_calls
        print(f"[{label}] f. 부르기 다섯 번 동안 목록 처리기가 돈 횟수: {calls}")


def main() -> None:
    print("잰 판:", ", ".join(f"{name} {version(name)}" for name in PACKAGES))
    for lookup in (True, False):
        setting = Setting(lookup=lookup)
        given = "늘 None을 내는 함수" if lookup else "주지 않음"
        print(f"\n== get_tool_input_schema: {given}")
        with serve(build(setting)) as base:
            for mode, label in (("auto", "2026-07-28 형식"), ("legacy", "그 전 형식")):
                if lookup:
                    asyncio.run(measure(base, setting, label, mode))
                asyncio.run(count_listings(base, setting, label, mode))


if __name__ == "__main__":
    main()
