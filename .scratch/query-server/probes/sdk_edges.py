"""mcp 2.3.0: 조회 주소를 짓는 저수준 `Server`에서 명세가 기대는 SDK의 동작 셋을 잰다.

`dynamic_tools.py`처럼 목록을 부를 때마다 짓는 저수준 `Server`이고, 요청마다 끝나는 꼴
(`stateless_http=True`)로 연다. 클라이언트가 2026-07-28 형식으로 부를 때와 2025-11-25 형식으로 부를
때를 모두 본다.

무엇을 재는지
- a. 목록을 짓는 함수와 도구를 처리하는 함수가 예외를 밖으로 내보내면 클라이언트가 무엇을 받는지,
  SDK가 제 로그에 예외의 글을 적는지다. 정해진 글을 담은 `MCPError`로 바꿔 내보낼 때와 견준다.
  예외의 글은 서버의 주소와 값이 든 것처럼 지어낸 글이다.
- b. 34초 걸리는 도구를 부른 클라이언트가 1초 만에 접속을 끊으면, 도구를 처리하는 함수가 언제
  무엇으로 끝나는지다.
- c. 34초 걸리는 도구를 부르고 기다리면 답이 오기 전에 무엇이 언제 오는지다.

b와 c는 서버가 답을 이어 보내는 설정(처음 값)과 JSON 하나로 한 번에 답하는
설정(`json_response=True`)을 모두 본다.

실행: uv run python .scratch/query-server/probes/sdk_edges.py
(저장소 루트에서. 바깥 네트워크와 데이터베이스는 쓰지 않는다. 모두 40초쯤 걸린다.)
출력(stdout)은 같은 폴더의 `sdk_edges.out.txt`다. 잰 판은 출력의 첫 줄이 찍는다.
"""

import asyncio
import json
import logging
import socket
import threading
import time
from collections.abc import AsyncGenerator, Awaitable, Callable, Generator, Mapping
from contextlib import asynccontextmanager, contextmanager
from dataclasses import dataclass, field
from importlib.metadata import version
from typing import Final

import httpx2
import uvicorn
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.server.context import ServerRequestContext
from mcp.server.lowlevel.server import Server
from mcp.shared.exceptions import MCPError
from mcp.types import (
    INTERNAL_ERROR,
    CallToolRequestParams,
    CallToolResult,
    ListToolsResult,
    PaginatedRequestParams,
    TextContent,
    Tool,
)
from pydantic import JsonValue

PACKAGES: Final = ("mcp", "starlette", "uvicorn", "httpx2", "anyio")
INNER: Final = "host=db.example value=1001"
FIXED: Final = "도구 목록을 만들지 못했습니다. 요청 번호 0001"
NEW: Final = "2026-07-28"
OLD: Final = "2025-11-25"
MODES: Final = ((NEW, "auto"), (OLD, "legacy"))
SECONDS: Final = 34
LEAVE: Final = 1


@dataclass(slots=True)
class Books:
    """도구를 처리하는 함수가 어떻게 끝났는지를 부른 이름표마다 적는다."""

    ended: dict[str, str] = field(default_factory=dict[str, str])


class Kept(logging.Handler):
    """SDK가 남긴 로그의 글을 모은다. 예외가 있으면 그 글까지 든다."""

    def __init__(self) -> None:
        super().__init__()
        self.texts: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.texts.append(self.format(record))


type Fail = Callable[[], Exception]


def inner_error() -> Exception:
    return RuntimeError(INNER)


def fixed_error() -> Exception:
    return MCPError(code=INTERNAL_ERROR, message=FIXED)


def text_result(value: str) -> CallToolResult:
    return CallToolResult(content=[TextContent(type="text", text=value)])


def make_server(
    books: Books, *, listing: Fail | None = None, calling: Fail | None = None
) -> Server:
    """도구 하나를 여는 서버. `listing`과 `calling`은 그 함수가 내보낼 예외다."""

    async def on_list_tools(
        _ctx: ServerRequestContext, _params: PaginatedRequestParams | None
    ) -> ListToolsResult:
        if listing is not None:
            raise listing()
        return ListToolsResult(tools=[Tool(name="slow", input_schema={"type": "object"})])

    async def on_call_tool(
        _ctx: ServerRequestContext, params: CallToolRequestParams
    ) -> CallToolResult:
        if calling is not None:
            raise calling()
        label = str((params.arguments or {}).get("label"))
        started = time.perf_counter()
        try:
            await asyncio.sleep(SECONDS)
        except BaseException as error:
            passed = time.perf_counter() - started
            books.ended[label] = f"{passed:.1f}초에 {type(error).__name__}로 끊겼다"
            raise
        books.ended[label] = f"{time.perf_counter() - started:.1f}초에 끝까지 돌았다"
        return text_result("done")

    return Server(
        "probe-edges",
        on_list_tools=on_list_tools,
        on_call_tool=on_call_tool,
        get_tool_input_schema=lambda _name: None,
    )


@contextmanager
def serve(server: Server, *, json_response: bool = False) -> Generator[str]:
    app = server.streamable_http_app(stateless_http=True, json_response=json_response)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port: int = sock.getsockname()[1]
    running = uvicorn.Server(uvicorn.Config(app, log_level="critical"))
    thread = threading.Thread(target=running.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    while not running.started:
        time.sleep(0.01)
    try:
        yield f"http://127.0.0.1:{port}/mcp"
    finally:
        running.should_exit = True
        thread.join(10)


@asynccontextmanager
async def connect(url: str, mode: str) -> AsyncGenerator[Client]:
    async with httpx2.AsyncClient() as http:
        async with Client(streamable_http_client(url, http_client=http), mode=mode) as client:
            yield client


async def seen_by(call: Awaitable[ListToolsResult | CallToolResult]) -> str:
    """클라이언트가 받은 것을 한 줄로. 예외면 그 글이다."""
    try:
        result = await call
    except MCPError as error:
        return f"오류 {error.error.code}, 글 {error.error.message!r}"
    if isinstance(result, ListToolsResult):
        return f"목록 {[tool.name for tool in result.tools]}"
    texts = [item.text for item in result.content if isinstance(item, TextContent)]
    return f"도구의 답 is_error={result.is_error} 글={texts}"


def leaks(kept: Kept) -> None:
    cases: tuple[tuple[str, str, Fail], ...] = (
        ("목록을 짓는 함수가 예외를 그대로 내보냄", "list", inner_error),
        ("목록을 짓는 함수가 정해진 글의 MCPError로 바꿔 내보냄", "list", fixed_error),
        ("도구를 처리하는 함수가 예외를 그대로 내보냄", "call", inner_error),
    )
    for label, kind, fail in cases:
        listing = fail if kind == "list" else None
        calling = fail if kind == "call" else None
        with serve(make_server(Books(), listing=listing, calling=calling)) as url:
            for protocol, mode in MODES:
                kept.texts.clear()

                async def ask(mode: str = mode, kind: str = kind, url: str = url) -> str:
                    async with connect(url, mode) as client:
                        if kind == "list":
                            return await seen_by(client.list_tools())
                        return await seen_by(client.call_tool("slow", {}))

                got = asyncio.run(ask())
                logged = any(INNER in text for text in kept.texts)
                print(
                    f"a. [{protocol}] {label}: 클라이언트가 받은 것은 {got}."
                    f" 예외의 글이 클라이언트에 {'갔다' if INNER in got else '가지 않았다'},"
                    f" SDK의 로그에 {'있다' if logged else '없다'}"
                )


def request(protocol: str, label: str) -> tuple[dict[str, str], dict[str, JsonValue]]:
    """`tools/call` 하나의 머리글과 본문. 2026-07-28 형식은 클라이언트의 정보를 요청마다 싣는다."""
    headers = {
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": protocol,
    }
    params: dict[str, JsonValue] = {"name": "slow", "arguments": {"label": label}}
    if protocol == NEW:
        headers |= {"Mcp-Method": "tools/call", "Mcp-Name": "slow"}
        params["_meta"] = {
            "io.modelcontextprotocol/protocolVersion": protocol,
            "io.modelcontextprotocol/clientInfo": {"name": "probe", "version": "0"},
            "io.modelcontextprotocol/clientCapabilities": {},
        }
    return headers, {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}


async def wait(url: str, protocol: str, label: str) -> list[str]:
    """답이 올 때까지 기다리며 온 조각마다 온 때와 앞부분을 적는다."""
    headers, body = request(protocol, label)
    marks: list[str] = []
    started = time.perf_counter()
    async with httpx2.AsyncClient(timeout=60) as http:
        async with http.stream("POST", url, headers=headers, json=body) as response:
            async for chunk in response.aiter_raw():
                passed = time.perf_counter() - started
                kind = "신호" if chunk.startswith(b":") else "답"
                marks.append(f"{passed:.1f}초에 {kind} {json.dumps(chunk[:22].decode())}")
    return marks


async def leave(url: str, protocol: str, label: str) -> None:
    """부르고 1초 만에 접속을 끊는다."""
    headers, body = request(protocol, label)
    async with httpx2.AsyncClient(timeout=60) as http:
        try:
            async with asyncio.timeout(LEAVE):
                await http.post(url, headers=headers, json=body)
        except TimeoutError:
            return


async def slow(urls: Mapping[str, str], books: Books) -> None:
    labels = [(name, url, protocol) for name, url in urls.items() for protocol in (NEW, OLD)]
    leaving = [leave(url, protocol, f"b {name} {protocol}") for name, url, protocol in labels]
    waiting = [wait(url, protocol, f"c {name} {protocol}") for name, url, protocol in labels]
    _, marks = await asyncio.gather(asyncio.gather(*leaving), asyncio.gather(*waiting))
    for name, _url, protocol in labels:
        ended = books.ended.get(f"b {name} {protocol}", "끝나지 않았다")
        print(f"b. [{protocol}] {name}, {LEAVE}초 만에 끊음: 도구를 처리하는 함수는 {ended}")
    for (name, _url, protocol), got in zip(labels, marks, strict=True):
        ended = books.ended[f"c {name} {protocol}"]
        print(f"c. [{protocol}] {name}, 기다림: {', '.join(got)}. 함수는 {ended}")


def main() -> None:
    print("잰 판:", ", ".join(f"{name} {version(name)}" for name in PACKAGES))
    kept = Kept()
    logging.basicConfig(handlers=[kept], level=logging.WARNING)
    leaks(kept)
    books = Books()
    with (
        serve(make_server(books)) as streaming,
        serve(make_server(books), json_response=True) as one,
    ):
        asyncio.run(slow({"이어 보내는 응답": streaming, "JSON 하나": one}, books))


if __name__ == "__main__":
    main()
