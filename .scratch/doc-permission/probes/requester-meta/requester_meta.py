"""MCP 클라이언트가 요청의 `_meta`에 실은 요청자가 제품의 읽기 도구 셋까지 그대로 오는지 본다.

ADR 0034의 키(`io.github.njh6803/requester`)와 모양이다. 제품의 도구를 그대로 등록하고
(`register_search_tool`, `register_read_tools`) 제품의 기본 설정(`mcp_stateless` 참,
`mcp_json_response` 거짓)으로 띄운다. 도구마다 맨 처음 부르는 `request_scope`를 바꿔, 그때 보이는
`ctx.request_context.meta`를 적고 멈춘다. 그 뒤의 검색과 조회는 돌지 않는다. 데이터베이스와 인증은
쓰지 않는다.

SDK의 클라이언트가 2026-07-28 형식으로 붙을 때(`auto`)와 그 전의 initialize 형식으로 붙을
때(`legacy`)를 모두 본다. 바깥 네트워크를 쓰지 않는다. 쓰는 법: requester_meta.py
"""

import asyncio
import json
import logging
import socket
from contextlib import asynccontextmanager
from importlib.metadata import version

import httpx2
import uvicorn
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from rag_engine.server import read_tools, search_tool

KEY = "io.github.njh6803/requester"
CALLS = {
    "search": {"query": "휴가"},
    "get_document": {"document_id": "00000000-0000-0000-0000-000000000000"},
    "list_knowledge_bases": {},
}
SENT = {
    "로그인한 요청자": {"anonymous": False, "id": "20231234", "groups": ["인사팀", "과장"]},
    "서명된 증명": {"anonymous": False, "assertion": "a.b.c"},
    "익명 요청자": {"anonymous": True},
    "모르는 칸이 든 요청자": {"anonymous": True, "later": {"x": [1, None]}},
    "객체가 아닌 값(글자)": "20231234",
    "객체가 아닌 값(null)": None,
    "접근 그룹 1,000개": {
        "anonymous": False,
        "id": "1",
        "groups": [f"부서 {n}" for n in range(1000)],
    },
}
seen: list[object] = []


class Stopped(Exception):
    """본 것을 적었으니 도구를 더 돌리지 않는다."""


def record(ctx: object) -> None:
    meta = ctx.request_context.meta
    seen.append("(_meta 없음)" if meta is None else dict(meta).get(KEY, "(키 없음)"))
    raise Stopped


def server_app() -> tuple[MCPServer, object]:
    search_tool.request_scope = record
    read_tools.request_scope = record
    mcp = MCPServer(name="requester-meta-probe")
    search_tool.register_search_tool(mcp, None, default_top_k=5)
    read_tools.register_read_tools(mcp, None, max_text_chars=1000)
    allowed = TransportSecuritySettings(allowed_hosts=["127.0.0.1:*"])
    return mcp, mcp.streamable_http_app(
        stateless_http=True, json_response=False, transport_security=allowed
    )


@asynccontextmanager
async def running(app: object):
    listener = socket.create_server(("127.0.0.1", 0))
    server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
    task = asyncio.create_task(server.serve(sockets=[listener]))
    while not server.started:
        await asyncio.sleep(0.01)
    try:
        yield f"http://127.0.0.1:{listener.getsockname()[1]}/mcp"
    finally:
        server.should_exit = True
        await task


async def main() -> None:
    logging.disable(logging.CRITICAL)
    print(", ".join(f"{name} {version(name)}" for name in ("mcp", "pydantic", "httpx2")))
    _, app = server_app()
    async with running(app) as url, httpx2.AsyncClient() as http:
        for mode, label in (("auto", "2026-07-28 형식"), ("legacy", "그 전 형식")):
            print(f"\n== {label} ==")
            async with Client(streamable_http_client(url, http_client=http), mode=mode) as client:
                for tool, arguments in CALLS.items():
                    await client.call_tool(tool, arguments)
                    print(f"{tool}, 요청자를 싣지 않음: 도구가 본 것 {seen.pop()}")
                    for name, sent in SENT.items():
                        await client.call_tool(tool, arguments, meta={KEY: sent})
                        got = seen.pop()
                        same = (
                            "같음"
                            if got == sent
                            else f"다름({json.dumps(got, ensure_ascii=False)[:80]})"
                        )
                        print(f"{tool}, {name}: 보낸 값과 {same}, 종류 {type(got).__name__}")


if __name__ == "__main__":
    asyncio.run(main())
