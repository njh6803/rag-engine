"""other-service-logs 프로브의 도우미. 프로젝트 네트워크에 붙인 버릴 컨테이너(서버 이미지) 안에서
돈다.

    python /probe/in_network.py < <요청 명세 JSON>

같은 폴더의 run.py 가 이 파일을 작업 폴더에 복사해 컨테이너의 `/probe` 에 읽기 전용으로 붙이고,
요청 하나마다 `docker exec -i` 로 부른다. 표준 입력으로 요청 명세(JSON 객체 하나)를 받아 요청을
보내고 표준 출력에 결과(JSON 한 줄)를 찍는다. 호스트 포트를 열지 않으므로 프록시에 닿는 길은 이
컨테이너뿐이다.

TLS 는 `/probe/ca.pem`(run.py 가 만든 버릴 자체 서명 인증서)로 검증한다. 프록시에는 이름 `proxy` 로
닿고, `Host` 머리는 요청 명세의 `host_header`(`.env` 의 `RAG_ALLOWED_HOSTS` 에 넣은 이름)로 준다.

명세의 `op`
- `http`: 요청 하나. `host`, `port`, `tls`, `method`, `path`, `headers`, `timeout` 과 본문 하나
  (`body` 글, `multipart` 객체, 없음)를 받는다. `multipart` 는 `fields`(폼 칸), `filename`,
  `content_b64`(파일 내용), `content_type` 이다. 결과는 `status`, `seconds`, `body`(글), `cookies`
  (`Set-Cookie` 마다 `이름=값`)이고, 연결하지 못했거나 시간 제한을 넘기면 `error` 다.
- `burst`: `requests` 의 `http` 명세들을 스레드로 한꺼번에 보낸다. 결과는 `results` 목록이다.
- `mcp_search`: 공식 MCP SDK 클라이언트로 `https://<host>:<port>/mcp` 에 접속해 `search` 도구를
  부른다(`tests/standalone/test_standalone_compose.py` 의 `search` 와 같은 길). `token`, `query`,
  `timeout` 을 받는다. 결과는 `is_error`, `count`(결과 수), `top`(앞의 결과 셋의 원천·키·글 앞
  120자), `content`(도구가 낸 글 앞 300자), `seconds` 다.
- `raw`: 소켓에 `data` 를 그대로 쓰고 응답의 앞 300바이트를 낸다. `tls` 가 참이면 TLS 를 맺은 뒤
  쓴다.
- `pg_connect`: psycopg 로 `postgres:5432` 에 접속을 시도한다. `user`, `password`, `dbname` 을
  받는다. 결과는 `ok` 와, 실패했을 때 예외의 종류와 글 첫 줄(`error`)이다.

`http` 와 `raw` 는 표준 라이브러리만 쓴다. `mcp_search` 는 이미지에 든 `mcp` 와 `httpx2` 를,
`pg_connect` 는 `psycopg` 를 쓴다.
"""

import asyncio
import base64
import http.client
import json
import secrets
import socket
import ssl
import sys
import threading
import time

CA_FILE = "/probe/ca.pem"
BODY_LIMIT = 200_000


def text_of(spec: dict[str, object], name: str, default: str = "") -> str:
    value = spec.get(name, default)
    return value if isinstance(value, str) else default


def number_of(spec: dict[str, object], name: str, default: float) -> float:
    value = spec.get(name, default)
    return float(value) if isinstance(value, int | float) else default


def table_of(value: object) -> dict[str, object]:
    return {str(key): item for key, item in value.items()} if isinstance(value, dict) else {}


def tls_context() -> ssl.SSLContext:
    return ssl.create_default_context(cafile=CA_FILE)


def multipart_body(part: dict[str, object]) -> tuple[bytes, str]:
    boundary = "probe-" + secrets.token_hex(8)
    chunks: list[bytes] = []
    for name, value in table_of(part.get("fields")).items():
        disposition = f'Content-Disposition: form-data; name="{name}"'
        chunks.append(f"--{boundary}\r\n{disposition}\r\n\r\n{value}\r\n".encode())
    filename = text_of(part, "filename")
    content_type = text_of(part, "content_type", "application/octet-stream")
    chunks.append(
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"'
            f"\r\nContent-Type: {content_type}\r\n\r\n"
        ).encode()
    )
    chunks.append(base64.b64decode(text_of(part, "content_b64")))
    chunks.append(f"\r\n--{boundary}--\r\n".encode())
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def http_once(spec: dict[str, object]) -> dict[str, object]:
    host = text_of(spec, "host", "proxy")
    port = int(number_of(spec, "port", 8443))
    timeout = number_of(spec, "timeout", 60.0)
    headers = {name: str(value) for name, value in table_of(spec.get("headers")).items()}
    body: bytes | None = None
    if "multipart" in spec:
        body, content_type = multipart_body(table_of(spec["multipart"]))
        headers["Content-Type"] = content_type
    elif "body" in spec:
        body = text_of(spec, "body").encode()
    if spec.get("tls", True):
        connection: http.client.HTTPConnection = http.client.HTTPSConnection(
            host, port, context=tls_context(), timeout=timeout
        )
    else:
        connection = http.client.HTTPConnection(host, port, timeout=timeout)
    started = time.monotonic()
    try:
        connection.request(
            text_of(spec, "method", "GET"), text_of(spec, "path", "/"), body, headers
        )
        response = connection.getresponse()
        data = response.read()
        cookies = [line.split(";")[0] for line in response.headers.get_all("Set-Cookie") or []]
    except (OSError, http.client.HTTPException) as error:
        seconds = round(time.monotonic() - started, 2)
        return {"error": f"{type(error).__name__}: {error}"[:300], "seconds": seconds}
    finally:
        connection.close()
    return {
        "status": response.status,
        "seconds": round(time.monotonic() - started, 2),
        "body": data.decode("utf-8", "replace")[:BODY_LIMIT],
        "body_bytes": len(data),
        "cookies": cookies,
    }


def burst(spec: dict[str, object]) -> dict[str, object]:
    requests = spec.get("requests")
    specs = [table_of(item) for item in requests] if isinstance(requests, list) else []
    results: list[dict[str, object]] = [{} for _ in specs]

    def work(index: int) -> None:
        results[index] = http_once(specs[index])

    threads = [threading.Thread(target=work, args=(index,)) for index in range(len(specs))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return {"results": results}


async def mcp_call(spec: dict[str, object]) -> dict[str, object]:
    import httpx2
    from mcp import Client
    from mcp.client.streamable_http import streamable_http_client

    host = text_of(spec, "host", "proxy")
    port = int(number_of(spec, "port", 8443))
    headers = {
        "Authorization": "Bearer " + text_of(spec, "token"),
        "Host": text_of(spec, "host_header"),
    }
    timeout = httpx2.Timeout(number_of(spec, "timeout", 60.0))
    async with httpx2.AsyncClient(headers=headers, verify=tls_context(), timeout=timeout) as web:
        url = f"https://{host}:{port}/mcp"
        async with Client(streamable_http_client(url, http_client=web)) as client:
            result = await client.call_tool("search", {"query": text_of(spec, "query")})
    structured = table_of(result.structured_content)
    found = structured.get("results")
    rows = [table_of(item) for item in found] if isinstance(found, list) else []
    texts = [getattr(item, "text", "") for item in result.content]
    return {
        "is_error": result.is_error is True,
        "count": len(rows),
        "top": [
            {"source": row.get("source"), "key": row.get("key"), "text": str(row.get("text"))[:120]}
            for row in rows[:3]
        ],
        "content": " ".join(str(text) for text in texts)[:300],
    }


def mcp_search(spec: dict[str, object]) -> dict[str, object]:
    started = time.monotonic()
    try:
        outcome = asyncio.run(mcp_call(spec))
    except BaseException as error:
        inner = error
        while isinstance(inner, BaseExceptionGroup) and inner.exceptions:
            inner = inner.exceptions[0]
        outcome = {"error": f"{type(inner).__name__}: {inner}"[:300]}
    outcome["seconds"] = round(time.monotonic() - started, 2)
    return outcome


def raw(spec: dict[str, object]) -> dict[str, object]:
    host = text_of(spec, "host", "proxy")
    port = int(number_of(spec, "port", 8443))
    timeout = number_of(spec, "timeout", 15.0)
    try:
        plain = socket.create_connection((host, port), timeout=timeout)
        opened = (
            tls_context().wrap_socket(plain, server_hostname=host) if spec.get("tls") else plain
        )
        opened.sendall(text_of(spec, "data").encode())
        head = opened.recv(300)
        opened.close()
    except OSError as error:
        return {"error": f"{type(error).__name__}: {error}"[:300]}
    return {"head": head.decode("utf-8", "replace")}


def pg_connect(spec: dict[str, object]) -> dict[str, object]:
    import psycopg

    try:
        connection = psycopg.connect(
            host="postgres",
            port=5432,
            user=text_of(spec, "user"),
            password=text_of(spec, "password"),
            dbname=text_of(spec, "dbname"),
            connect_timeout=10,
        )
    except psycopg.Error as error:
        first = (str(error).splitlines() or [""])[0]
        return {"ok": False, "error": f"{type(error).__name__}: {first}"[:300]}
    connection.close()
    return {"ok": True}


def main() -> int:
    spec = table_of(json.loads(sys.stdin.read()))
    operations = {
        "http": http_once,
        "burst": burst,
        "mcp_search": mcp_search,
        "raw": raw,
        "pg_connect": pg_connect,
    }
    operation = operations.get(text_of(spec, "op"))
    if operation is None:
        print(json.dumps({"error": "unknown op"}))
        return 2
    print(json.dumps(operation(spec), ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
