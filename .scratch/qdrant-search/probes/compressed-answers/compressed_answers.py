"""Qdrant의 답을 압축해 받으면 후보를 묻는 일이 왜, 언제 늦는지와 압축하지 않으면 어떤지 잰다
(티켓 26).

후보의 수가 어떤 구간에 들면 40밀리초 넘게 더 걸렸다. 넷을 본다.

1. 후보를 묻는 시간. 제품의 `search_candidates`를 후보의 수를 바꿔 가며 쉬지 않고 부른다.
2. 본문의 크기와, 답이 몇 번에 나뉘어 언제 오는지. 1과 같은 요청을 소켓으로 직접 보낸다. 받자마자
   확인을 보내게 한 때(`TCP_QUICKACK`)도 재서, 늦는 까닭이 확인을 기다리는 것인지 가른다.
3. 앞의 답을 받고 얼마나 쉬었다가 물으면 늦지 않는지.
4. 사본을 통째로 읽는 시간과 받은 바이트. 제품의 `chunk_values`로 조각 100,000개를 읽는다.

두 쪽을 견준다. "제품 그대로"는 어댑터를 건드리지 않은 것이고, "압축해 받기"는 같은 어댑터에 httpx가
스스로 적는 `accept-encoding`을 도로 넣은 것이다. 티켓 26 전의 제품은 두 쪽이 같았다. 리눅스에서만
돈다. 컬렉션을 둘 만들고 끝나면 지운다.

쓰는 법: compressed_answers.py
환경 변수: PROBE_QDRANT_URL(컨테이너의 네트워크 주소. 127.0.0.1로 낸 포트는 도커의 중계를 거친다),
PROBE_QDRANT_KEY
"""

import asyncio
import os
import platform
import random
import re
import socket
import statistics
import time
from collections import Counter
from collections.abc import Sequence
from contextlib import AsyncExitStack
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import httpx

from rag_engine.adapters.qdrant import QdrantSearchCopy
from rag_engine.domain.entities import SearchFilter
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.search_copy import CopyChunk, CopyQuery

URL, KEY = httpx.URL(os.environ["PROBE_QDRANT_URL"]), os.environ["PROBE_QDRANT_KEY"]
DIMENSIONS, CANDIDATES, WORD = 1024, 50, "휴가"
# 후보를 한 번 묻고 답을 기다리는 제한이다. 어댑터로 물을 때와 소켓으로 물을 때가 같다.
LIMIT_SECONDS = 10
SIZES = (1, 3, 5, 8, 10, 15, 20, 25, 30, 35, 40, 50)
# 새 연결의 첫 요청은 늦지 않는다. 재기 전에 몇 번 묻고 버린다.
WARM_UP, ASKS = 20, 20
WATCHED_SIZES = (5, 8, 20, 40, 50)
PAUSES = (0, 10, 20, 30, 40, 50, 100, 1000)
COPY_CHUNKS, PER_DOCUMENT, GROUPS, BATCH, AT_ONCE, ROUNDS = 100_000, 20, 10, 1000, 4, 5
rng = random.Random(26)


class Side:
    """제품의 어댑터 하나. 마지막 요청과 받은 바이트를 적어 둔다."""

    def __init__(self, label: str, database: str, encoding: str | None = None) -> None:
        self.label = label
        self.copy = QdrantSearchCopy(str(URL), KEY, database)
        if encoding is not None:
            self.copy._client.headers["accept-encoding"] = encoding
        self.copy._client.event_hooks = {"response": [self._note]}
        self.last: httpx.Request | None = None
        self.answers: Counter[str] = Counter()
        self.received = 0

    async def _note(self, response: httpx.Response) -> None:
        await response.aread()
        self.last = response.request
        self.answers[response.headers.get("content-encoding", "없음")] += 1
        self.received += response.num_bytes_downloaded


def vector(dimensions: int = DIMENSIONS) -> tuple[float, ...]:
    return tuple(rng.gauss(0, 1) for _ in range(dimensions))


def spread(spent: Sequence[float], unit: str = "ms", digits: int = 1) -> str:
    middle, least, most = statistics.median(spent), min(spent), max(spent)
    return f"가운데값 {middle:.{digits}f}{unit}({least:.{digits}f}~{most:.{digits}f})"


async def ask(side: Side, copy_id: UUID, group: UUID, size: int) -> float:
    query = CopyQuery(vector(), (WORD,), CANDIDATES, filter=SearchFilter(group_ids=(group,)))
    began = time.perf_counter()
    found = await side.copy.search_candidates(copy_id, query, limit_seconds=LIMIT_SECONDS)
    spent = (time.perf_counter() - began) * 1000
    assert (len(found.by_vector), len(found.by_words)) == (size, size)
    return spent


async def time_candidates(sides: list[Side], copy_id: UUID, groups: dict[int, UUID]) -> None:
    print(f"\n1. 후보를 묻는 시간. 크기마다 한쪽에 {ASKS}번, 이어서 다른 쪽에 {ASKS}번")
    for side in sides:
        for _ in range(WARM_UP):
            await ask(side, copy_id, groups[20], 20)
        assert side.last is not None
        print(f"{side.label}: accept-encoding {side.last.headers['accept-encoding']!r}를 보냄")
    for size, group in groups.items():
        told: list[str] = []
        for side in sides:
            spent = [await ask(side, copy_id, group, size) for _ in range(ASKS)]
            told.append(f"{side.label} {spread(spent)}")
        print(f"벡터 후보와 낱말 후보 {size}개씩: {', '.join(told)}", flush=True)


def raw(request: httpx.Request) -> bytes:
    lines = [f"{request.method} {request.url.raw_path.decode()} HTTP/1.1"]
    lines += [f"{name}: {value}" for name, value in request.headers.items()]
    return "\r\n".join([*lines, "", ""]).encode() + request.content


def ended(got: bytes) -> bool:
    head, _, body = got.partition(b"\r\n\r\n")
    size = re.search(rb"content-length: (\d+)", head, re.IGNORECASE)
    return len(body) >= int(size[1]) if size else body.endswith(b"\r\n0\r\n\r\n")


def arrivals(
    sock: socket.socket, sent: bytes, *, ack_at_once: bool
) -> tuple[list[tuple[float, int]], int]:
    """답이 온 시각(보낸 때부터의 밀리초)과 그때 받은 바이트, 그리고 머리를 뺀 본문의 바이트."""
    got, pieces = b"", []
    began = time.perf_counter()
    sock.sendall(sent)
    while not ended(got):
        part = sock.recv(1 << 20)
        assert part, "Qdrant가 연결을 끊었다"
        pieces.append(((time.perf_counter() - began) * 1000, len(part)))
        got += part
        if ack_at_once:
            # 미뤄 둔 확인을 지금 보낸다. 켜 두어도 곧 풀리는 설정이라 받을 때마다 켠다.
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_QUICKACK, 1)
    return pieces, len(got.partition(b"\r\n\r\n")[2])


def delayed_acks() -> int:
    """이 컴퓨터의 커널이 확인을 미뤘다가 보낸 횟수. 다른 연결의 것도 든다."""
    names, counts = (
        line.split()
        for line in Path("/proc/net/netstat").read_text().splitlines()
        if line.startswith("TcpExt:")
    )
    return int(counts[names.index("DelayedACKs")])


async def watch_arrivals(sides: list[Side], copy_id: UUID, groups: dict[int, UUID]) -> None:
    print(f"\n2. 본문의 크기와 답이 나뉘어 온 시각. 같은 요청을 소켓으로 {ASKS}번씩")
    compressed, product = sides
    ways = (
        (compressed, compressed.label, False),
        (compressed, f"{compressed.label}, 확인을 바로 보냄", True),
        (product, product.label, False),
    )
    packet = 0
    for size in WATCHED_SIZES:
        for side, label, ack_at_once in ways:
            await ask(side, copy_id, groups[size], size)
            assert side.last is not None
            sent = raw(side.last)
            address = (URL.host, URL.port or 80)
            with socket.create_connection(address, timeout=LIMIT_SECONDS) as sock:
                for _ in range(WARM_UP):
                    arrivals(sock, sent, ack_at_once=ack_at_once)
                before = delayed_acks()
                runs = [arrivals(sock, sent, ack_at_once=ack_at_once) for _ in range(ASKS)]
                delayed = delayed_acks() - before
                packet = sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_MAXSEG)
            whole = spread([pieces[-1][0] for pieces, _ in runs])
            pieces, body = runs[-1]
            last = ", ".join(f"{at:.1f}ms에 {amount}바이트" for at, amount in pieces)
            print(
                f"후보 {size}개씩, {label}: 다 받기까지 {whole}, 커널이 미룬 확인 {delayed}번, "
                f"마지막 답은 본문 {body}바이트이고 {last}",
                flush=True,
            )
    print(f"패킷 하나에 실리는 크기: {packet}바이트")


async def time_pauses(side: Side, copy_id: UUID, group: UUID) -> None:
    print(f"\n3. 앞의 답을 받고 쉬었다가 묻는 시간. 후보 20개씩, {side.label}, {ASKS}번씩")
    for pause in PAUSES:
        spent: list[float] = []
        for _ in range(ASKS):
            await asyncio.sleep(pause / 1000)
            spent.append(await ask(side, copy_id, group, 20))
        late = sum(one > 30 for one in spent)
        print(f"{pause}ms 쉼: {spread(spent)}, 30ms를 넘은 것 {late}번", flush=True)


async def time_whole_copy(sides: list[Side], copy_id: UUID) -> None:
    print(f"\n4. 사본을 통째로 읽는 시간. 조각 {COPY_CHUNKS:,}개를 두 쪽이 번갈아 {ROUNDS}번씩")
    spent: dict[str, list[float]] = {side.label: [] for side in sides}
    for side in sides:
        side.received = 0
        side.answers.clear()
    for _ in range(ROUNDS):
        for side in sides:
            began = time.perf_counter()
            read = {value.chunk_id async for value in side.copy.chunk_values(copy_id)}
            spent[side.label].append(time.perf_counter() - began)
            assert len(read) == COPY_CHUNKS
    for side in sides:
        megabytes = side.received / ROUNDS / 1_000_000
        kinds = ", ".join(f"{kind} {count}번" for kind, count in side.answers.items())
        told = spread(spent[side.label], "초", 2)
        print(
            f"{side.label}: {told}, 한 번에 받은 본문 {megabytes:.1f}MB, "
            f"답의 content-encoding {kinds}",
            flush=True,
        )


async def fill_groups(copy: QdrantSearchCopy, copy_id: UUID) -> dict[int, UUID]:
    """그룹마다 조각을 `SIZES`의 수만큼 넣는다. 그룹 하나만 조건으로 물으면 후보가 그 수가 된다."""
    groups = {size: uuid4() for size in SIZES}
    now = datetime.now(UTC)
    for size, group in groups.items():
        chunks = [
            CopyChunk(new_id(), new_id(), group, now, vector(), {WORD: 1 + number % 3, "일": 2})
            for number in range(size)
        ]
        await copy.upsert_chunks(copy_id, chunks)
    return groups


async def fill_whole_copy(copy: QdrantSearchCopy, copy_id: UUID) -> None:
    """식별자는 제품의 것을 쓰고, 한 문서의 조각은 문서와 그룹과 갱신일이 같다. 읽을 때 벡터를
    싣지 않으므로 벡터는 작게 둔다."""
    groups = [uuid4() for _ in range(GROUPS)]
    first = datetime(2026, 1, 1, tzinfo=UTC)
    chunks: list[CopyChunk] = []
    for number in range(COPY_CHUNKS // PER_DOCUMENT):
        document, group = new_id(), groups[number % GROUPS]
        updated = first + timedelta(seconds=rng.random() * 30_000_000)
        chunks += [
            CopyChunk(new_id(), document, group, updated, vector(4), {WORD: 1})
            for _ in range(PER_DOCUMENT)
        ]
    batches = [chunks[start : start + BATCH] for start in range(0, COPY_CHUNKS, BATCH)]
    for start in range(0, len(batches), AT_ONCE):
        together = batches[start : start + AT_ONCE]
        await asyncio.gather(*(copy.upsert_chunks(copy_id, batch) for batch in together))


async def main() -> None:
    if URL.scheme != "http":
        # 둘째 측정은 요청을 소켓에 그대로 쓴다. https 주소면 키가 암호화되지 않은 채 나간다.
        raise SystemExit("PROBE_QDRANT_URL은 http 주소여야 한다")
    qdrant = httpx.get(URL, headers={"api-key": KEY}, trust_env=False).json()["version"]
    print(f"Qdrant {qdrant}, httpx {httpx.__version__}, {platform.system()} {platform.release()}")
    database = f"probe_{uuid4().hex}"
    default = httpx.Client().headers["accept-encoding"]
    sides = [Side("압축해 받기", database, default), Side("제품 그대로", database)]
    copy, small, whole = sides[0].copy, uuid4(), uuid4()
    async with AsyncExitStack() as cleanup:
        # 하나를 지우지 못해도 나머지를 지우고 두 어댑터를 닫는다. 넣은 것의 거꾸로 돈다.
        for side in sides:
            cleanup.push_async_callback(side.copy.aclose)
        for copy_id in (small, whole):
            cleanup.push_async_callback(copy.delete_collection, copy_id)
        await copy.create_collection(small, DIMENSIONS)
        groups = await fill_groups(copy, small)
        await time_candidates(sides, small, groups)
        await watch_arrivals(sides, small, groups)
        await time_pauses(sides[0], small, groups[20])
        await copy.create_collection(whole, 4)
        await fill_whole_copy(copy, whole)
        await time_whole_copy(sides, whole)


if __name__ == "__main__":
    asyncio.run(main())
