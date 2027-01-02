"""닿아 보는 어댑터의 시험이 쓰는 로컬 서버와 가짜 이름 풀기(diag-bundle 티켓 03).

시험이 바깥 DNS에 묻지 않게 하려고 이름을 푸는 함수를 가짜로 바꾼다. 로컬 서버는 답하는 것,
답하지 않는 것, 연결만 받는 것을 낸다.
"""

import asyncio
import socket
import threading
from collections.abc import AsyncGenerator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager


class Seen:
    """로컬 서버가 받은 것."""

    def __init__(self) -> None:
        self.requests: list[bytes] = []
        self.closed = asyncio.Event()


Handler = Callable[[asyncio.StreamReader, asyncio.StreamWriter, Seen], Awaitable[None]]


async def _read_head(reader: asyncio.StreamReader) -> bytes:
    return await reader.readuntil(b"\r\n\r\n")


async def _respond(writer: asyncio.StreamWriter, status_line: str, headers: str = "") -> None:
    head = f"HTTP/1.1 {status_line}\r\n{headers}Content-Length: 0\r\nConnection: close\r\n\r\n"
    writer.write(head.encode())
    await writer.drain()


def answering(status_line: str, headers: str = "") -> Handler:
    """요청을 읽고 정한 상태 줄로 답한다."""

    async def handle(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter, seen: Seen
    ) -> None:
        seen.requests.append(await _read_head(reader))
        await _respond(writer, status_line, headers)

    return handle


def replying(status: int, body: str, headers: str = "") -> Handler:
    """요청을 본문까지 읽어 `requests`에 남기고 정한 상태와 본문으로 답한다. 진짜 서버가 내지 않는
    답을 지어낼 때 쓴다."""

    async def handle(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter, seen: Seen
    ) -> None:
        head = await _read_head(reader)
        length = 0
        for line in head.split(b"\r\n"):
            name, _, value = line.partition(b":")
            if name.lower() == b"content-length":
                length = int(value)
        seen.requests.append(head + await reader.readexactly(length))
        payload = body.encode()
        writer.write(
            f"HTTP/1.1 {status} Stub\r\n{headers}Content-Type: application/json\r\n"
            f"Content-Length: {len(payload)}\r\nConnection: close\r\n\r\n".encode()
            + payload
        )
        await writer.drain()

    return handle


def trickling(body: str, *, seconds_per_byte: float) -> Handler:
    """머리는 바로 보내고 본문은 한 바이트씩 뜸을 들여 보낸다. 읽기 한 번마다의 시간 제한에는 걸리지
    않으면서 요청 전체가 오래 걸리는 서버를 흉내 낸다."""

    async def handle(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter, seen: Seen
    ) -> None:
        seen.requests.append(await _read_head(reader))
        payload = body.encode()
        writer.write(
            "HTTP/1.1 200 Stub\r\nContent-Type: application/json\r\n"
            f"Content-Length: {len(payload)}\r\nConnection: close\r\n\r\n".encode()
        )
        for byte in payload:
            writer.write(bytes([byte]))
            await writer.drain()
            await asyncio.sleep(seconds_per_byte)

    return handle


def keeping_alive(body: str, *, hangs_up: Callable[[int, float], bool]) -> Handler:
    """한 연결에서 요청을 거듭 읽어 200으로 답한다. `hangs_up(몇 번째 요청인가, 앞 답 뒤 쉰 초)`가
    참이면 답 없이 연결을 닫는다. 번호는 1부터이고 연결이 바뀌어도 이어지며, 연결의 첫 요청은 쉰
    시간이 0이다."""

    async def handle(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter, seen: Seen
    ) -> None:
        loop = asyncio.get_running_loop()
        answered_at: float | None = None
        payload = body.encode()
        while True:
            seen.requests.append(await _read_head(reader))
            idle = 0.0 if answered_at is None else loop.time() - answered_at
            if hangs_up(len(seen.requests), idle):
                return
            writer.write(
                "HTTP/1.1 200 Stub\r\nContent-Type: application/json\r\n"
                f"Content-Length: {len(payload)}\r\n\r\n".encode()
                + payload
            )
            await writer.drain()
            answered_at = loop.time()

    return handle


async def silent(reader: asyncio.StreamReader, writer: asyncio.StreamWriter, seen: Seen) -> None:
    """요청을 받고도 답하지 않는다. 요청을 보낸 연결을 클라이언트가 닫으면 `closed`를 켠다. 요청
    없이 닫힌 연결(둘째 단계의 TCP 확인)은 켜지 않는다."""
    seen.requests.append(await _read_head(reader))
    await reader.read()
    seen.closed.set()


async def accept_only(
    reader: asyncio.StreamReader, writer: asyncio.StreamWriter, seen: Seen
) -> None:
    """연결만 받고 아무것도 쓰지 않는다. 클라이언트가 보낸 것이 있는 연결을 클라이언트가 닫으면
    `closed`를 켠다. 아무것도 보내지 않고 닫힌 연결(둘째 단계의 TCP 확인)은 켜지 않는다."""
    received = b""
    while chunk := await reader.read(4096):
        received += chunk
    if received:
        seen.closed.set()


@asynccontextmanager
async def serve(handler: Handler) -> AsyncGenerator[tuple[int, Seen]]:
    seen = Seen()

    async def on_connect(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            await handler(reader, writer, seen)
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            writer.close()

    server = await asyncio.start_server(on_connect, "127.0.0.1", 0)
    try:
        yield server.sockets[0].getsockname()[1], seen
    finally:
        server.close()
        await server.wait_closed()


def free_port() -> int:
    """아무도 듣지 않는 포트. 잡았다가 바로 놓는다."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def resolving_to(address: str) -> Callable[[str, int], Sequence[str]]:
    def resolve(host: str, port: int) -> Sequence[str]:
        return (address,)

    return resolve


def name_not_found(host: str, port: int) -> Sequence[str]:
    raise socket.gaierror(-2, "Name or service not known")


def temporary_failure(host: str, port: int) -> Sequence[str]:
    raise socket.gaierror(-3, "Temporary failure in name resolution")


class BlockedResolver:
    """끝나지 않는 이름 풀기. `release`를 켜면 끝난다."""

    def __init__(self) -> None:
        self.release = threading.Event()
        self.started = threading.Event()
        self.finished = threading.Event()

    def __call__(self, host: str, port: int) -> Sequence[str]:
        self.started.set()
        self.release.wait(timeout=20)
        self.finished.set()
        return ("127.0.0.1",)
