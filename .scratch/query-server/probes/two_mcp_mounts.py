"""mcp 2.3.0: 한 FastAPI 앱에 MCP 서버 인스턴스 둘을 서로 다른 경로에 붙일 수 있는지 잰다.

근거로 드는 곳은 조회 서버 설계 인터뷰(2026-12-24)의 선택지 설명이다. 조회 도구를 문서 검색과 같은
프로세스의 다른 주소에 둘 수 있는지를 고르기 전에, 그 배치가 서는지와 주소마다 도구 목록이
갈리는지를 본다.

이 저장소가 MCP 하위 앱을 붙이는 방식을 그대로 쓴다(`src/rag_engine/server/app.py`의
`assemble_app`, 커밋 `7bb02c6`). `MCPServer`를 만들고 `@mcp.tool`로 도구를 등록하고
`streamable_http_app(stateless_http=True, json_response=False, transport_security=…)`로 하위 앱을
내어 FastAPI 앱에 마운트하며, 마운트한 하위 앱의 lifespan은 돌지 않으므로 최상위 FastAPI의
lifespan이 `session_manager.run()`을 연다. 다른 점은 `MCPServer` 인스턴스가 둘이고 lifespan이 세션
관리자 둘을 모두 연다는 것뿐이다. 문서 쪽 서버는 지금 도구와 같은 이름 셋을, 조회 쪽 서버는 이
프로브만의 이름 둘(`probe_`로 시작한다. 설계가 정한 이름이 아니다)을 등록한다. 인증 미들웨어와
데이터베이스는 붙이지 않는다.

배치 셋을 차례로 띄운다. 배치마다 새 서버를 127.0.0.1의 빈 포트에 띄운다.
- A 접두 마운트: 조회 앱을 `/query`에 마운트한다(안쪽 경로는 기본값 `/mcp`). 주소는 `/mcp`와
  `/query/mcp`다.
- B `/mcp` 아래: 조회 앱을 `/mcp`에 마운트하고 안쪽 경로를 `/query`로 준다. 주소는 `/mcp`와
  `/mcp/query`다.
- C 둘 다 `/`에 마운트: 문서 앱을 먼저, 조회 앱(안쪽 경로 `/query-mcp`)을 뒤에 `/`에 마운트한다.
  주소는 `/mcp`와 `/query-mcp`다.

배치마다 주소 둘에 넷을 찍는다. (1) 맨 HTTP POST(`ping`)의 상태 코드, (2) SDK Client가 본 서버
이름과 `list_tools`의 도구 이름, (3) 그 주소의 도구를 부른 결과, (4) 다른 주소의 도구 이름으로 부른
결과다. 끝에 이 저장소의 `is_mcp_path`(인증 미들웨어가 MCP 경로인지 가르는 함수)가 후보 경로를
어떻게 판정하는지 찍는다.

실행: uv run python .scratch/query-server/probes/two_mcp_mounts.py
(저장소 루트에서. 바깥 네트워크와 데이터베이스는 쓰지 않는다. SDK의 로그는 stderr로 나가고 판정
줄은 stdout이다.) 출력(stdout)은 같은 폴더의 `two_mcp_mounts.out.txt`다.

잰 판은 출력의 첫 줄이 찍는다(`importlib.metadata`).
타입 검사는 `.scratch/core/probes/mcp-sdk/probe_sdk.py` 독스트링의 방법대로 한다(저장소 설정은
`.scratch` 아래를 보지 않는다).
"""

import asyncio
import socket
import threading
import time
from collections.abc import AsyncGenerator, Generator
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass
from importlib.metadata import version
from typing import TypeGuard

import httpx2
import uvicorn
from fastapi import FastAPI
from mcp import Client
from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import TextContent, ToolAnnotations

from rag_engine.server.request_context import is_mcp_path

READ_ONLY = ToolAnnotations(read_only_hint=True)
DOCS_TOOL = "search"
QUERY_TOOL = "probe_run_query"
PACKAGES = ("mcp", "fastapi", "starlette", "uvicorn", "httpx2")


@dataclass(frozen=True)
class Layout:
    label: str
    # 조회 앱을 마운트하는 자리와 조회 앱 안쪽의 경로, 그리고 클라이언트가 치는 조회 주소.
    query_mount: str
    query_inner_path: str
    query_url_path: str
    # 문서 앱(`/` 마운트)을 조회 앱보다 먼저 마운트하는가. 이 저장소는 `/` 마운트를 맨 뒤에 둔다.
    docs_first: bool = False


LAYOUTS = (
    Layout("A 접두 마운트", "/query", "/mcp", "/query/mcp"),
    Layout("B /mcp 아래", "/mcp", "/query", "/mcp/query"),
    Layout("C 둘 다 / 에 마운트", "/", "/query-mcp", "/query-mcp", docs_first=True),
)


def is_group(error: BaseException) -> TypeGuard[BaseExceptionGroup[BaseException]]:
    return isinstance(error, BaseExceptionGroup)


def leaves(error: BaseException) -> list[str]:
    """예외 묶음을 풀어 잎 예외의 타입과 글을 낸다."""
    if is_group(error):
        return [leaf for inner in error.exceptions for leaf in leaves(inner)]
    return [f"{type(error).__name__}: {str(error)[:160]}"]


def docs_server() -> MCPServer:
    mcp = MCPServer(name="probe-docs", version="0")

    @mcp.tool(name=DOCS_TOOL, annotations=READ_ONLY)
    def search(query: str = "") -> str:
        return f"docs:{DOCS_TOOL}"

    @mcp.tool(name="get_document", annotations=READ_ONLY)
    def get_document() -> str:
        return "docs:get_document"

    @mcp.tool(name="list_knowledge_bases", annotations=READ_ONLY)
    def list_knowledge_bases() -> str:
        return "docs:list_knowledge_bases"

    return mcp


def query_server() -> MCPServer:
    mcp = MCPServer(name="probe-query", version="0")

    @mcp.tool(name="probe_list_queries", annotations=READ_ONLY)
    def list_queries() -> str:
        return "query:probe_list_queries"

    @mcp.tool(name=QUERY_TOOL, annotations=READ_ONLY)
    def run_query() -> str:
        return f"query:{QUERY_TOOL}"

    return mcp


def build(layout: Layout) -> FastAPI:
    security = TransportSecuritySettings(allowed_hosts=["127.0.0.1", "127.0.0.1:*"])
    docs = docs_server()
    query = query_server()
    docs_app = docs.streamable_http_app(
        stateless_http=True, json_response=False, transport_security=security
    )
    query_app = query.streamable_http_app(
        streamable_http_path=layout.query_inner_path,
        stateless_http=True,
        json_response=False,
        transport_security=security,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        async with docs.session_manager.run(), query.session_manager.run():
            yield

    app = FastAPI(lifespan=lifespan)
    if layout.docs_first:
        app.mount("/", docs_app)
        app.mount(layout.query_mount, query_app)
    else:
        app.mount(layout.query_mount, query_app)
        app.mount("/", docs_app)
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


async def raw_status(url: str) -> int:
    body: dict[str, object] = {"jsonrpc": "2.0", "id": 1, "method": "ping", "params": {}}
    headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
    async with httpx2.AsyncClient(timeout=10) as http:
        response = await http.post(url, json=body, headers=headers)
    return response.status_code


async def call(client: Client, tool: str) -> str:
    """도구를 불러 결과를 한 줄로 낸다. 오류 결과와 예외도 글로 낸다."""
    try:
        result = await client.call_tool(tool, {})
    except Exception as error:
        return f"예외 {leaves(error)}"
    texts = [item.text[:120] for item in result.content if isinstance(item, TextContent)]
    return f"is_error={result.is_error} content={texts}"


async def describe(client: Client, own_tool: str, other_tool: str) -> list[str]:
    info = client.server_info
    listed = await client.list_tools()
    return [
        f"서버 이름 -> {None if info is None else info.name}",
        f"list_tools -> {sorted(tool.name for tool in listed.tools)}",
        f"자기 도구 {own_tool} -> {await call(client, own_tool)}",
        f"다른 주소의 도구 {other_tool} -> {await call(client, other_tool)}",
    ]


async def ask(url: str, own_tool: str, other_tool: str) -> None:
    print(f"  맨 POST ping -> {await raw_status(url)}")
    try:
        async with Client(url) as client:
            lines = await describe(client, own_tool, other_tool)
    except Exception as error:
        lines = [f"SDK Client 접속 실패 -> {leaves(error)}"]
    for line in lines:
        print(f"  {line}")


async def measure(base: str, layout: Layout) -> None:
    print(f"[{layout.label}] 문서 주소 /mcp")
    await ask(f"{base}/mcp", DOCS_TOOL, QUERY_TOOL)
    print(f"[{layout.label}] 조회 주소 {layout.query_url_path}")
    await ask(f"{base}{layout.query_url_path}", QUERY_TOOL, DOCS_TOOL)


def main() -> None:
    print("잰 판:", ", ".join(f"{name} {version(name)}" for name in PACKAGES))
    for layout in LAYOUTS:
        print()
        print(
            f"== 배치 {layout.label}: 조회 앱 마운트 {layout.query_mount!r},"
            f" 안쪽 경로 {layout.query_inner_path!r}, 문서 앱을 먼저 마운트={layout.docs_first}"
        )
        with serve(build(layout)) as base:
            asyncio.run(measure(base, layout))
    print()
    print("== 이 저장소의 is_mcp_path(src/rag_engine/server/request_context.py)")
    for path in ("/mcp", *(layout.query_url_path for layout in LAYOUTS)):
        print(f"is_mcp_path({path!r}) -> {is_mcp_path(path)}")


if __name__ == "__main__":
    main()
