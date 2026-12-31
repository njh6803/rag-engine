"""진단 묶음이 Qdrant에 물어 보는 일(`SearchCopy.probe`)을 진짜 Qdrant와 받지 않는 주소에 붙여 본다
(qdrant-search 23).
"""

import asyncio
import socket
from collections.abc import AsyncGenerator, AsyncIterator, Mapping
from contextlib import asynccontextmanager
from typing import Final

import pytest

from rag_engine.adapters.qdrant import QdrantSearchCopy
from rag_engine.domain.errors import CopyFailureReason
from rag_engine.domain.search_copy import CopyStoreProbe
from rag_engine.domain.service_reach import UnreachableReason


async def _probe(url: str, key: str, *, limit_seconds: float = 5.0) -> CopyStoreProbe:
    copy = QdrantSearchCopy(url, key, "rag_probe_test")
    try:
        return await copy.probe(limit_seconds=limit_seconds)
    finally:
        await copy.aclose()


async def test_정상이면_버전과_호스트와_포트를_낸다(qdrant_url: str, qdrant_api_key: str) -> None:
    probe = await _probe(qdrant_url, qdrant_api_key)

    assert probe.failure is None
    assert probe.unreachable_reason is None
    assert probe.host == "127.0.0.1"
    assert probe.port > 0
    assert probe.version is not None
    assert probe.version.count(".") == 2


async def test_키가_다르면_키를_받지_않았다고_알리고_버전은_읽는다(qdrant_url: str) -> None:
    probe = await _probe(qdrant_url, "wrong-key")

    assert probe.failure is CopyFailureReason.BAD_KEY
    assert probe.unreachable_reason is None
    assert probe.version is not None


@pytest.mark.parametrize(
    ("url", "host", "port", "reason"),
    [
        (
            "http://name-that-does-not-exist.invalid:6333",
            "name-that-does-not-exist.invalid",
            6333,
            UnreachableReason.NAME_NOT_FOUND,
        ),
        ("http://127.0.0.1:1", "127.0.0.1", 1, UnreachableReason.REFUSED),
    ],
)
async def test_닿지_않는_주소는_갈래를_알린다(
    url: str, host: str, port: int, reason: UnreachableReason
) -> None:
    probe = await _probe(url, "test-qdrant-key")

    assert probe == CopyStoreProbe(host, port, CopyFailureReason.UNREACHABLE, reason, None)


@pytest.fixture
async def silent_server() -> AsyncIterator[str]:
    """연결은 받고 아무 답도 하지 않는 서버."""

    async def hold(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        await reader.read()
        writer.close()

    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    server = await asyncio.start_server(hold, sock=listener)
    try:
        yield f"http://127.0.0.1:{listener.getsockname()[1]}"
    finally:
        server.close()


async def test_답이_없으면_한도_안에_시간_초과로_끝난다(silent_server: str) -> None:
    loop = asyncio.get_running_loop()
    started = loop.time()

    probe = await _probe(silent_server, "test-qdrant-key", limit_seconds=0.3)

    assert probe.failure is CopyFailureReason.UNREACHABLE
    assert probe.unreachable_reason is UnreachableReason.TIMEOUT
    # 한도의 넉넉한 배수다. 다른 시험과 나란히 돌아도 넘지 않는다.
    assert loop.time() - started < 3.0


_ANSWERS: Final = {
    "/": b'{"version": "1.2.3"}',
    "/collections": b'{"result": {"collections": []}}',
}


@asynccontextmanager
async def _answering(
    health: int, answers: Mapping[str, bytes], *, version: str = "1.2.3"
) -> AsyncGenerator[str]:
    """`/healthz`에 `health`로 답하고, `answers`에 든 경로에는 그 본문으로 답하며, 그 밖의
    경로에는 말이 없는 서버."""

    async def serve(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            request = await reader.readuntil(b"\r\n\r\n")
        except asyncio.IncompleteReadError:  # 연결만 해 보고 끊는 단계가 있다.
            writer.close()
            return
        path = request.split()[1].decode()
        if path == "/healthz":
            status, body = health, b""
        elif path not in answers:
            await reader.read()
            writer.close()
            return
        else:
            body = answers[path].replace(b"1.2.3", version.encode())
            status = 200
        head = f"HTTP/1.1 {status} X\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n"
        writer.write(head.encode() + body)
        await writer.drain()
        writer.close()

    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    server = await asyncio.start_server(serve, sock=listener)
    try:
        yield f"http://127.0.0.1:{listener.getsockname()[1]}"
    finally:
        server.close()


async def test_건강_확인이_200이_아니어도_목록에_답하면_닿은_것이다() -> None:
    async with _answering(503, _ANSWERS) as url:
        probe = await _probe(url, "test-qdrant-key")

    assert (probe.failure, probe.unreachable_reason, probe.version) == (None, None, "1.2.3")


async def test_건강_확인만_답하고_목록에_말이_없으면_시간_초과다() -> None:
    async with _answering(200, {}) as url:
        probe = await _probe(url, "test-qdrant-key", limit_seconds=0.5)

    assert probe.failure is CopyFailureReason.UNREACHABLE
    assert probe.unreachable_reason is UnreachableReason.TIMEOUT
    assert probe.version is None


@pytest.mark.parametrize("version", ["test-qdrant-key", "1.2.3 extra", "v" * 60, "<html>"])
async def test_버전의_꼴이_아닌_글은_싣지_않는다(version: str) -> None:
    async with _answering(200, _ANSWERS, version=version) as url:
        probe = await _probe(url, "test-qdrant-key")

    assert (probe.failure, probe.version) == (None, None)


async def test_국제화_도메인으로_읽지_못하는_주소도_결과로_알린다() -> None:
    probe = await _probe("http://xn--a:1", "test-qdrant-key")

    assert probe == CopyStoreProbe(
        "", 0, CopyFailureReason.UNREACHABLE, UnreachableReason.OTHER, None
    )


async def test_주소의_비밀번호_조각은_호스트로_내지_않는다() -> None:
    probe = await _probe("http://user:pa@ss@127.0.0.1:1", "test-qdrant-key")

    assert (probe.host, probe.port) == ("", 0)
    assert probe.failure is CopyFailureReason.UNREACHABLE
