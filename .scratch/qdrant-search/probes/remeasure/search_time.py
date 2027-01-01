"""제품 코드의 검색과 채우기를 조각 10만 개에서 다시 잰다(qdrant-search 24, 명세 "다시 재기").

설계 때(`speed/time_search.py`)와 같은 방법으로 불린 조각과 같은 질의 마흔 개를 쓴다. 후보를 뽑는
것은 제품의 `find_candidates`(Qdrant에 벡터와 낱말을 묻고 조각 표에서 확인해 합친다)이고, 질의를
임베딩하는 시간과 리랭크는 들지 않는다. 질의의 벡터는 저장소의 추론 기록에서 읽는다.

차례는 이렇다. 사본의 줄과 컬렉션을 지우고 제품의 채우기(`start_fill`, `run_copy_cycle`)로 처음부터
채우며 시간을 잰다. 채운 직후에는 Qdrant가 벡터 색인을 짓는 동안의 검색 시간을 한 사람으로 되풀이해
재고, 색인을 다 지을 때까지 걸린 시간을 적는다. 다 지은 뒤에 한 사람과 여덟 사람의 시간을 잰다.
"다 지었다"는 컬렉션의 상태가 `green`이고 색인한 벡터의 수가 10초 동안 늘지 않은 것으로 가린다.
다 짓기까지 걸린 시간은 확인이 끝난 때가 아니라 그 10초가 시작한 때(수가 마지막으로 바뀐 때)까지로
센다.

쓰는 법: search_time.py
환경 변수: PROBE_DATABASE_URL(`fill_postgres_product.py`가 만든 `whole`), PROBE_QDRANT_URL,
PROBE_QDRANT_API_KEY, PASSES(한 사람이 마흔 개를 몇 바퀴 도는지, 기본 10. 여덟 사람은 그 두 배)
"""

import asyncio
import json
import logging
import os
import statistics
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import httpx
import numpy as np
import sqlalchemy as sa

from rag_engine.adapters.inference_records import embedding_key
from rag_engine.adapters.kiwi import tokenize_keywords
from rag_engine.adapters.postgres.copy_locks import PostgresCopyLocks
from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.adapters.qdrant import QdrantSearchCopy, collection_prefix
from rag_engine.app.copy_cycle import Comparison, run_copy_cycle
from rag_engine.app.copy_report import CopyDeps
from rag_engine.app.fill_copies import start_fill
from rag_engine.app.find_candidates import FindDeps, find_candidates
from rag_engine.domain.entities import CandidateScan, SearchQuery

EVALS = Path("evals/public-docs")
EACH = 20
PASSES = int(os.environ.get("PASSES", "10"))
CANDIDATES = 50
DIMENSIONS = 1024
STABLE_SECONDS = 10.0
BUILD_LIMIT_SECONDS = 1800.0

QDRANT_URL = os.environ["PROBE_QDRANT_URL"]
QDRANT_KEY = os.environ["PROBE_QDRANT_API_KEY"]
DATABASE_URL = os.environ["PROBE_DATABASE_URL"]


def load_queries(base, version) -> list[SearchQuery]:
    """두 목록에서 `EACH`개씩 뽑아 문장형과 키워드형을 번갈아 낸다(설계 때와 같은 마흔 개)."""
    keys = (EVALS / "records/query-embeddings.keys").read_text().split()
    values = np.fromfile(EVALS / "records/query-embeddings.f32", dtype="<f4").reshape(len(keys), -1)
    place = {key: at for at, key in enumerate(keys)}
    chosen = []
    for name in ("human", "keyword"):
        lines = (EVALS / f"queries-{name}.jsonl").read_text().splitlines()
        chosen.append([json.loads(lines[at * len(lines) // EACH])["query"] for at in range(EACH)])
    return [
        SearchQuery(
            base,
            version,
            tuple(map(float, values[place[embedding_key("BAAI/bge-m3", text)]])),
            tuple(dict.fromkeys(tokenize_keywords(text))),
            CANDIDATES,
        )
        for pair in zip(*chosen, strict=True)
        for text in pair
    ]


def summary(times: list[float]) -> str:
    ordered = sorted(times)
    p95 = ordered[int(0.95 * len(ordered))]
    return (
        f"가운데값 {statistics.median(ordered):.0f}ms, 95번째 {p95:.0f}ms,"
        f" 가장 긴 것 {ordered[-1]:.0f}ms, n={len(ordered)}"
    )


async def collection_state(client: httpx.AsyncClient, name: str) -> tuple[str, int, int]:
    answer = (await client.get(f"/collections/{name}")).json()["result"]
    return answer["status"], answer["points_count"], answer["indexed_vectors_count"]


async def main() -> None:
    logging.disable(logging.CRITICAL)
    database = DATABASE_URL.rsplit("/", 1)[1]
    engine = create_engine(DATABASE_URL, at_least_connections=17)
    search_copy = QdrantSearchCopy(QDRANT_URL, QDRANT_KEY, database)
    unit_of_work = PostgresUnitOfWork(engine)
    copy_deps = CopyDeps(
        unit_of_work, search_copy, PostgresCopyLocks(engine), lambda: datetime.now(UTC)
    )
    find_deps = FindDeps(unit_of_work, search_copy)
    client = httpx.AsyncClient(
        base_url=QDRANT_URL, headers={"api-key": QDRANT_KEY}, trust_env=False, timeout=60
    )
    async with engine.connect() as connection:
        base, version = (
            await connection.execute(
                sa.text("SELECT id, current_index_version_id FROM knowledge_bases")
            )
        ).one()
        total = await connection.scalar(sa.text("SELECT count(*) FROM chunks"))
    queries = load_queries(base, version)

    async with engine.connect() as connection, connection.begin():
        await connection.execute(sa.text("DELETE FROM search_copy_marks"))
        await connection.execute(sa.text("DELETE FROM search_copies"))
    for copy_id in await search_copy.list_collections():
        await search_copy.delete_collection(copy_id)

    async def one(query: SearchQuery) -> float:
        began = time.perf_counter()
        found = await find_candidates(
            find_deps,
            query,
            scan=CandidateScan.INDEX,
            deadline=asyncio.get_running_loop().time() + 30,
        )
        assert found.is_current and found.hits, "검색이 비었다. 사본이 덜 찼거나 질의가 틀렸다"
        return (time.perf_counter() - began) * 1000

    # 채우기. 작업자와 같은 반영 반복을 밀린 것이 없을 때까지 돈다.
    async with unit_of_work.begin() as transaction:
        targets = await transaction.index.list_copy_targets()
    began, cpu = time.perf_counter(), time.process_time()
    for target in targets:
        await start_fill(copy_deps, target.index_version_id, replaces=None)
    while True:
        report = await run_copy_cycle(
            copy_deps, comparison=Comparison.NOT_DUE, stopping=lambda: False
        )
        assert not report.errors and not report.failures, (report.errors, report.failures)
        if not report.progressed:
            break
    filled = time.perf_counter()
    async with unit_of_work.begin() as transaction:
        (target,) = await transaction.index.list_copy_targets()
    assert target.filled_at is not None and target.copy_id is not None
    print(
        f"채우기: 조각 {total}개, {filled - began:.1f}초, 이 프로세스의 CPU"
        f" {time.process_time() - cpu:.1f}초",
        flush=True,
    )

    # 색인을 짓는 동안의 검색.
    name = collection_prefix(database) + target.copy_id.hex
    during: list[float] = []
    first_state = await collection_state(client, name)
    print(
        f"채운 직후: 상태 {first_state[0]}, 조각 {first_state[1]}개,"
        f" 색인한 벡터 {first_state[2]}개",
        flush=True,
    )
    last_indexed, stable_since = -1, time.perf_counter()
    ready = None
    while time.perf_counter() - filled < BUILD_LIMIT_SECONDS:
        for query in queries:
            during.append(await one(query))
        status, points, indexed = await collection_state(client, name)
        now = time.perf_counter()
        if indexed != last_indexed or status != "green":
            last_indexed, stable_since = indexed, now
        elif now - stable_since >= STABLE_SECONDS:
            ready = (stable_since - filled, status, points, indexed)
            break
        await asyncio.sleep(1)
    assert ready is not None, "색인을 다 짓지 못했다"
    print(
        f"색인을 짓는 동안과 지은 직후 {STABLE_SECONDS:.0f}초의 검색(한 사람): {summary(during)}",
        flush=True,
    )
    print(
        f"색인 완료: 채운 때부터 {ready[0]:.0f}초, 상태 {ready[1]}, 조각 {ready[2]}개,"
        f" 색인한 벡터 {ready[3]}개",
        flush=True,
    )

    async def person(waiting: Iterator[SearchQuery], times: list[float]) -> None:
        for query in waiting:
            times.append(await one(query))

    for query in queries[:6]:
        await one(query)
    for users, passes in ((1, PASSES), (8, 2 * PASSES)):
        times: list[float] = []
        waiting = iter(queries * passes)
        start = time.perf_counter()
        await asyncio.gather(*(person(waiting, times) for _ in range(users)))
        rate = len(times) / (time.perf_counter() - start)
        print(
            f"조각 {total}개, 동시 {users}명: {summary(times)}, 초당 {rate:.1f}건"
            f" (질의 {len(queries)}개를 {passes}바퀴)",
            flush=True,
        )
    await client.aclose()
    await search_copy.aclose()
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
