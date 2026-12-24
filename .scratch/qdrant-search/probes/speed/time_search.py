"""후보를 모으는 전체 시간을 한 명일 때와 여덟 명이 쉬지 않고 검색할 때로 잰다.

KIND가 pg이면 PostgreSQL만 쓰는 제품 코드를, qdrant이면 Qdrant로 뽑고 PostgreSQL에서 다시 확인하는
시험용 코드를 잰다. 어느 사본의 코드를 쓰는지는 PYTHONPATH가 정한다(`support/make_copies.sh`).
질의를 임베딩하는 시간은 들지 않는다. 질의의 벡터는 저장소의 추론 기록에서 읽는다.

환경 변수: KIND, SECONDS_EACH, RAG_EVAL_DATABASE_URL, RAG_QDRANT_URL(qdrant일 때)
"""

import asyncio
import json
import os
import statistics
import time
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import sqlalchemy as sa

from rag_engine.adapters.inference_records import embedding_key
from rag_engine.adapters.kiwi import tokenize_keywords
from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.vector_index import PostgresVectorIndex, search_sql
from rag_engine.domain.entities import SearchQuery

SECONDS = float(os.environ.get("SECONDS_EACH", "8"))
EVALS = Path("evals/public-docs")
if os.environ["KIND"] == "qdrant":
    from rag_engine.adapters.qdrant_search import QdrantSearchIndex as Index
else:
    Index = PostgresVectorIndex


def load_queries(base, version) -> list[SearchQuery]:
    keys = (EVALS / "records/query-embeddings.keys").read_text().split()
    values = np.fromfile(EVALS / "records/query-embeddings.f32", dtype="<f4").reshape(len(keys), -1)
    place = {key: at for at, key in enumerate(keys)}
    texts = [
        [
            json.loads(line)["query"]
            for line in (EVALS / f"queries-{n}.jsonl").read_text().splitlines()
        ]
        for n in ("human", "keyword")
    ]
    mixed = [text for pair in zip(*texts, strict=True) for text in pair]
    return [
        SearchQuery(
            base,
            version,
            1024,
            tuple(map(float, values[place[embedding_key("BAAI/bge-m3", text)]])),
            tuple(dict.fromkeys(tokenize_keywords(text))),
            50,
        )
        for text in mixed
    ]


async def main() -> None:
    engine = create_engine(os.environ["RAG_EVAL_DATABASE_URL"])
    async with engine.connect() as connection:
        base, version = (
            await connection.execute(
                sa.text("SELECT id, current_index_version_id FROM knowledge_bases")
            )
        ).one()
        total = await connection.scalar(sa.text("SELECT count(*) FROM chunks"))
    queries = load_queries(base, version)
    rank = (
        "Qdrant"
        if os.environ["KIND"] == "qdrant"
        else ("ts_rank_cd" if "ts_rank_cd" in search_sql(queries[0]) else "ts_rank")
    )

    async def one(query) -> tuple[float, int]:
        began = time.perf_counter()
        async with engine.connect() as connection, connection.begin():
            found = await Index(connection).search_candidates(query)
        return (time.perf_counter() - began) * 1000, len(found.hits)

    async def person(stop: float, turn: Iterator[int], times: list[float]) -> None:
        while time.perf_counter() < stop:
            took, _ = await one(queries[next(turn) % len(queries)])
            times.append(took)

    for query in queries[:6]:
        await one(query)
    for users in (1, 8):
        times: list[float] = []
        turn = iter(range(10**9))
        began = time.perf_counter()
        stop = began + SECONDS
        await asyncio.gather(*(person(stop, turn, times) for _ in range(users)))
        rate = len(times) / (time.perf_counter() - began)
        times.sort()
        print(
            f"{rank:10} 조각 {total}개, 동시 {users}명: 중앙값 {statistics.median(times):.0f}ms,"
            f" 95번째 {times[int(0.95 * len(times))]:.0f}ms, 초당 {rate:.1f}건 (n={len(times)})",
            flush=True,
        )
    await engine.dispose()


if __name__ == "__main__":
    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        runner.run(main())
