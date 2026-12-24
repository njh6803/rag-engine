"""제품의 검색 코드(PostgresVectorIndex.search_candidates)를 부분으로 나눠 큰 색인에서 잰다.

`speed/build_many_chunks.py`가 만든 데이터베이스(`scale`)에 붙는다. search는 합친 검색과 벡터 쪽만,
키워드 쪽만의 시간이고, recall은 벡터 색인이 정확한 상위 50개를 얼마나 담는지다. 부분마다 시간
상한(BUDGET 초)이 있고, 질의는 정해진 순서로 섞어 상한까지 돈다. n이 실제로 돈 수다. PostgreSQL이
작업자를 더 띄워 나눠 도는 것을 막지 않는다.

쓰는 법: time_parts.py <이름표> [recall] [search]
환경 변수: PROBE_DATA_DIR, BUDGET
"""

import asyncio
import json
import os
import pickle
import random
import statistics
import sys
import time
import uuid
from pathlib import Path

import numpy as np
import sqlalchemy as sa

from rag_engine.adapters.inference_records import embedding_key
from rag_engine.adapters.kiwi import tokenize_keywords
from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.vector_index import (
    PostgresVectorIndex,
    _search_parameters,
    _tsquery,
    search_sql,
)
from rag_engine.domain.entities import SearchQuery

DATA = Path(os.environ["PROBE_DATA_DIR"])
EVALS = Path("evals/public-docs")
URL = os.environ.get("SCALE_URL", "postgresql://rag:probe@127.0.0.1:55440/scale")
CANDIDATES = 50
BUDGET = float(os.environ.get("BUDGET", "40"))


def show(label: str, values: list[float]) -> str:
    ordered = sorted(values)
    half, most = (ordered[min(len(ordered) - 1, int(q * len(ordered)))] for q in (0.5, 0.95))
    return f"{label}: p50 {half:.0f} / p95 {most:.0f} / max {ordered[-1]:.0f} ms (n={len(ordered)})"


def load_queries(version: uuid.UUID, knowledge_base: uuid.UUID) -> list[tuple[str, SearchQuery]]:
    keys = (EVALS / "records/query-embeddings.keys").read_text().split()
    vectors = np.fromfile(EVALS / "records/query-embeddings.f32", dtype="<f4").reshape(-1, 1024)
    place = {key: position for position, key in enumerate(keys)}
    found: list[tuple[str, SearchQuery]] = []
    for name in ("queries-human.jsonl", "queries-keyword.jsonl"):
        for line in (EVALS / name).read_text().splitlines():
            text = json.loads(line)["query"]
            position = place[embedding_key("BAAI/bge-m3", text)]
            found.append(
                (
                    name.split("-")[1].split(".")[0],
                    SearchQuery(
                        knowledge_base_id=knowledge_base,
                        index_version_id=version,
                        dimensions=1024,
                        vector=tuple(float(v) for v in vectors[position]),
                        keywords=tuple(dict.fromkeys(tokenize_keywords(text))),
                        candidates=CANDIDATES,
                    ),
                )
            )
    random.Random(5).shuffle(found)
    return found


def with_(query: SearchQuery, **changes: object) -> SearchQuery:
    values = {name: getattr(query, name) for name in SearchQuery.__dataclass_fields__}
    values.update(changes)
    return SearchQuery(**values)


async def timed(engine, query: SearchQuery) -> tuple[float, int]:
    began = time.perf_counter()
    async with engine.begin() as connection:
        found = await PostgresVectorIndex(connection).search_candidates(query)
    return (time.perf_counter() - began) * 1000, len(found.hits)


KW_ONLY = (
    "SELECT c.id FROM chunks c, to_tsquery('simple', :keywords) AS q(query)"
    " WHERE c.index_version_id = '{version}' AND c.keywords @@ q.query"
    " AND c.group_id IN (SELECT group_id FROM knowledge_base_groups"
    " WHERE knowledge_base_id = '{kb}')"
    " ORDER BY ts_rank_cd(c.keywords, q.query) DESC, c.id LIMIT 50"
)


async def part_search(engine, queries) -> None:
    for _, query in queries[:6]:
        await timed(engine, query)
    totals: dict[str, list[float]] = {"human": [], "keyword": []}
    vector_only: list[float] = []
    keyword_only: list[float] = []
    matched: list[int] = []
    until = time.perf_counter() + BUDGET
    for kind, query in queries:
        if time.perf_counter() > until:
            break
        took, _ = await timed(engine, query)
        totals[kind].append(took)
        took, _ = await timed(engine, with_(query, keywords=()))
        vector_only.append(took)
        async with engine.begin() as connection:
            text = sa.text(
                KW_ONLY.format(version=query.index_version_id, kb=query.knowledge_base_id)
            )
            began = time.perf_counter()
            await connection.execute(text, {"keywords": _tsquery(query.keywords)})
            keyword_only.append((time.perf_counter() - began) * 1000)
            count = await connection.scalar(
                sa.text(
                    "SELECT count(*) FROM chunks c WHERE c.index_version_id = :v"
                    " AND c.keywords @@ to_tsquery('simple', :k)"
                ),
                {"v": query.index_version_id, "k": _tsquery(query.keywords)},
            )
            matched.append(count)
    print(show("  합친 검색(문장형 질의)", totals["human"]))
    print(show("  합친 검색(낱말형 질의)", totals["keyword"]))
    print(show("  벡터 쪽만", vector_only))
    print(show("  키워드 쪽만", keyword_only))
    print(f"  키워드에 걸린 조각 수: p50 {statistics.median(matched):.0f} / 최대 {max(matched)}")
    a, b = np.polyfit(np.array(matched, float), np.array(keyword_only, float), 1)
    print(
        f"  키워드 쪽 시간 ≈ {b:.0f}ms + 걸린 조각 1만 개마다 {a * 10000:.0f}ms"
        f" (상관 {np.corrcoef(matched, keyword_only)[0, 1]:.2f})"
    )


async def exact_ids(connection, query: SearchQuery) -> list[uuid.UUID]:
    await connection.execute(sa.text("SET LOCAL enable_indexscan = off"))
    plain = with_(query, keywords=())
    rows = await connection.execute(sa.text(search_sql(plain)), _search_parameters(plain))
    return [row[1] for row in rows if row[1] is not None]


async def near_ids(connection, query: SearchQuery, ef: int | None = None) -> list[uuid.UUID]:
    plain = with_(query, keywords=())
    if ef is None:
        found = await PostgresVectorIndex(connection).search_candidates(plain)
        return [hit.chunk_id for hit in found.hits]
    await connection.execute(sa.text(f"SET LOCAL hnsw.ef_search = {ef}"))
    rows = await connection.execute(sa.text(search_sql(plain)), _search_parameters(plain))
    return [row[1] for row in rows if row[1] is not None]


async def part_recall(engine, queries) -> None:
    shares: dict[int | None, list[float]] = {None: [], 100: [], 200: []}
    times: dict[int | None, list[float]] = {None: [], 100: [], 200: []}
    exact_ms: list[float] = []
    until = time.perf_counter() + BUDGET
    for _, query in queries:
        if time.perf_counter() > until:
            break
        async with engine.begin() as connection:
            began = time.perf_counter()
            exact = await exact_ids(connection, query)
            exact_ms.append((time.perf_counter() - began) * 1000)
        for ef in shares:
            async with engine.begin() as connection:
                began = time.perf_counter()
                near = await near_ids(connection, query, ef)
                times[ef].append((time.perf_counter() - began) * 1000)
            shares[ef].append(len(set(near) & set(exact)) / len(exact))
    for ef in shares:
        name = "제품 값(ef=50)" if ef is None else f"ef={ef}"
        print(
            f"  {name}: 정확한 상위 50개와 겹치는 비율 평균 {np.mean(shares[ef]):.3f},"
            f" 최소 {min(shares[ef]):.2f}, p50 {np.median(times[ef]):.0f}ms (n={len(shares[ef])})"
        )
    print(show("  색인 없이 전부 대 보는 검색", exact_ms))


async def main() -> None:
    label, parts = sys.argv[1], sys.argv[2:] or ["recall", "search"]
    engine = create_engine(URL)
    kept = pickle.loads((DATA / "groups.pkl").read_bytes())
    queries = load_queries(kept["version"], kept["knowledge_base"])
    async with engine.begin() as connection:
        total = await connection.scalar(
            sa.text("SELECT reltuples::bigint FROM pg_class WHERE relname='chunks'")
        )
        shared = await connection.scalar(sa.text("SHOW shared_buffers"))
    print(
        f"== {label}: 조각 약 {total}개, 질의 {len(queries)}개, 후보 {CANDIDATES},"
        f" shared_buffers {shared}"
    )
    steps = {
        "search": part_search,
        "recall": part_recall,
    }
    for part in parts:
        print(f"[{part}] {time.strftime('%H:%M:%S')}", flush=True)
        await steps[part](engine, queries)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
