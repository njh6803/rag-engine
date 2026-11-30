"""admin_port_relay 프로브에서 검색 서버 자리에 서는 대역. 실제 서버가 아니다.

    python -I server_stub.py

두 포트를 듣는다.

- 8000(재는 길). compose 네트워크의 이름 `server` 로, 프록시(443 자리)와 관리자 페이지 자리의 Next
  중계가 넘긴 요청을 받는다. 경로는 `/<앞부분>/<동작>/<태그>` 꼴이고 마지막 두 토막만 본다. 어느
  요청이든 받은 머리(이름과 차례 그대로), TCP 상대, 태그, 받은 본문의 바이트 수와 SHA-256, 본문의
  첫 바이트와 끝 바이트를 받은 시각, 이 응답에 실은 `Set-Cookie` 줄을 기록에 쌓는다.
  - `login`: 쿠키 둘을 심는다. 값은 고정된 가짜 글이고 비밀이 아니다.
  - `logout`: 같은 두 이름을 지우는 줄을 낸다.
  - `blob`: 질의 `size` 바이트의 본문을 낸다. `Range: bytes=a-b` 면 206 으로 그 구간만 낸다. 원본
    문서를 내는 응답의 후보 머리를 함께 싣는다.
  - `slow`: 질의 `seconds` 초 뒤에 답한다.
  - `toolarge`: 본문을 끝까지 읽은 뒤 413 을 낸다(실제 서버가 올린 파일을 다 받은 뒤 크기를
    판정하는 모양).
  - 그 밖(`echo`, `documents` …): 받은 것을 JSON 으로 돌려준다.
- 8001(기록의 길). `/health` 는 파이썬 판을, `/log` 는 쌓인 기록을 낸다. 측정 스크립트만 읽는다.

`blob` 의 본문은 1MiB 블록의 이어 붙임이고, 블록마다 앞 8바이트가 블록 번호다. 조각이 빠지거나
차례가 바뀌면 해시가 달라진다. 같은 내용을 `run.py` 와 `browser/probe.mjs` 가 따로 지어 견준다.

표준 라이브러리만 쓴다. 회차와 표지는 측정 스크립트가 센다.
"""

from __future__ import annotations

import hashlib
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

COOKIE_ATTRIBUTES = "HttpOnly; Secure; SameSite=Strict; Path=/"
ACCESS_COOKIE = "__Host-rag_at"
REFRESH_COOKIE = "__Host-rag_rt"
REFRESH_MAX_AGE = 1800
EPOCH = "Thu, 01 Jan 1970 00:00:00 GMT"
BLOCK = 1024 * 1024
PATTERN = bytes(range(256)) * (BLOCK // 256)
READ_SIZE = 64 * 1024
# 원본 문서를 내는 응답의 후보 머리. 이 머리들이 중계와 프록시를 지나 그대로 닿는지를 잰다.
DISPOSITION = "inline; filename=\"probe.pdf\"; filename*=UTF-8''%EC%8B%9C%ED%97%98.pdf"
BLOB_HEADERS = (
    ("Content-Type", "application/pdf"),
    ("Content-Disposition", DISPOSITION),
    ("X-Content-Type-Options", "nosniff"),
    ("Content-Security-Policy", "sandbox; default-src 'none'"),
    ("Cross-Origin-Resource-Policy", "same-origin"),
    ("Cache-Control", "private, no-store"),
    ("Accept-Ranges", "bytes"),
)


def block(index: int) -> bytes:
    return index.to_bytes(8, "big") + PATTERN[8:]


def content(start: int, stop: int) -> bytes:
    """본문의 [start, stop) 구간."""
    parts: list[bytes] = []
    position = start
    while position < stop:
        index, offset = divmod(position, BLOCK)
        take = min(BLOCK - offset, stop - position)
        parts.append(block(index)[offset : offset + take])
        position += take
    return b"".join(parts)


class Journal:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._entries: list[dict[str, object]] = []

    def add(self, entry: dict[str, object]) -> None:
        with self._lock:
            entry["seq"] = len(self._entries)
            self._entries.append(entry)

    def all(self) -> list[dict[str, object]]:
        with self._lock:
            return list(self._entries)


JOURNAL = Journal()


def set_lines() -> list[str]:
    return [
        f"{ACCESS_COOKIE}=at-probe-value; {COOKIE_ATTRIBUTES}",
        f"{REFRESH_COOKIE}=rt-probe-value; {COOKIE_ATTRIBUTES}; Max-Age={REFRESH_MAX_AGE}",
    ]


def clear_lines() -> list[str]:
    return [
        f"{name}=; {COOKIE_ATTRIBUTES}; Max-Age=0; Expires={EPOCH}"
        for name in (ACCESS_COOKIE, REFRESH_COOKIE)
    ]


class Measured(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: object) -> None:
        return

    def do_GET(self) -> None:
        self.answer()

    def do_POST(self) -> None:
        self.answer()

    def do_DELETE(self) -> None:
        self.answer()

    def do_OPTIONS(self) -> None:
        self.answer()

    def read_body(self) -> dict[str, object]:
        """본문을 끝까지 읽고 크기, 해시, 첫 바이트와 끝 바이트의 시각을 낸다."""
        digest = hashlib.sha256()
        total = 0
        first: float | None = None
        chunked = "chunked" in (self.headers.get("Transfer-Encoding") or "").lower()
        if chunked:
            while True:
                size = int(self.rfile.readline().split(b";")[0].strip() or b"0", 16)
                if size == 0:
                    while self.rfile.readline().strip():
                        pass
                    break
                remaining = size
                while remaining:
                    piece = self.rfile.read(min(READ_SIZE, remaining))
                    if not piece:
                        break
                    first = first or time.time()
                    digest.update(piece)
                    total += len(piece)
                    remaining -= len(piece)
                self.rfile.readline()
        else:
            remaining = int(self.headers.get("Content-Length") or "0")
            while remaining:
                piece = self.rfile.read(min(READ_SIZE, remaining))
                if not piece:
                    break
                first = first or time.time()
                digest.update(piece)
                total += len(piece)
                remaining -= len(piece)
        return {
            "body_bytes": total,
            "body_sha256": digest.hexdigest() if total else None,
            "body_first_at": first,
            "body_last_at": time.time() if total else None,
            "body_chunked": chunked,
        }

    def answer(self) -> None:
        arrived = time.time()
        split = urlsplit(self.path)
        query = parse_qs(split.query)
        tokens = [token for token in split.path.split("/") if token]
        action = tokens[-2] if len(tokens) >= 2 else ""
        tag = tokens[-1] if tokens else ""
        headers = [[name, value] for name, value in self.headers.items()]
        body = self.read_body()
        lines: list[str] = []
        status = 200
        extra: list[tuple[str, str]] = [("Content-Type", "application/json")]
        payload = b""
        if action == "login":
            lines = set_lines()
            status = 204
        elif action == "logout":
            lines = clear_lines()
            status = 204
        elif action == "slow":
            time.sleep(float((query.get("seconds") or ["0"])[0]))
            payload = json.dumps({"tag": tag, "slept": True}).encode()
        elif action == "toolarge":
            status = 413
            payload = json.dumps({"code": "upload_too_large", "status": 413}).encode()
            extra = [("Content-Type", "application/problem+json")]
        elif action == "blob":
            size = int((query.get("size") or ["0"])[0])
            start, stop = 0, size
            requested = self.headers.get("Range")
            if requested is not None and requested.startswith("bytes="):
                low, _, high = requested.removeprefix("bytes=").partition("-")
                start = int(low)
                stop = min(size, int(high) + 1) if high else size
                status = 206
            extra = list(BLOB_HEADERS)
            if status == 206:
                extra.append(("Content-Range", f"bytes {start}-{stop - 1}/{size}"))
            self.record(arrived, action, tag, headers, body, lines, status)
            self.send_response(status)
            for name, value in extra:
                self.send_header(name, value)
            self.send_header("Content-Length", str(stop - start))
            self.end_headers()
            position = start
            while position < stop:
                piece = content(position, min(stop, position + BLOCK))
                self.wfile.write(piece)
                position += len(piece)
            return
        else:
            payload = json.dumps({"tag": tag, "headers": headers, **body}).encode()
        self.record(arrived, action, tag, headers, body, lines, status)
        self.send_response(status)
        if status != 204:
            for name, value in extra:
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        for line in lines:
            self.send_header("Set-Cookie", line)
        self.end_headers()
        if status != 204:
            self.wfile.write(payload)

    def record(
        self,
        arrived: float,
        action: str,
        tag: str,
        headers: list[list[str]],
        body: dict[str, object],
        lines: list[str],
        status: int,
    ) -> None:
        JOURNAL.add(
            {
                "method": self.command,
                "path": urlsplit(self.path).path,
                "action": action,
                "tag": tag,
                "headers": headers,
                "peer": self.client_address[0],
                "arrived_at": arrived,
                "set_cookie": lines,
                "status": status,
                **body,
            }
        )


class Control(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: object) -> None:
        return

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path == "/health":
            payload = json.dumps({"python": sys.version.split()[0]}).encode()
        elif path == "/log":
            payload = json.dumps(JOURNAL.all()).encode()
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def main() -> int:
    measured = ThreadingHTTPServer(("0.0.0.0", 8000), Measured)
    control = ThreadingHTTPServer(("0.0.0.0", 8001), Control)
    measured.daemon_threads = True
    control.daemon_threads = True
    threading.Thread(target=control.serve_forever, daemon=True).start()
    measured.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
