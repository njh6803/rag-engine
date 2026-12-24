"""지금 제품의 검색을 벡터 쪽과 키워드 쪽으로 갈라 잰다. 데이터베이스와 질의 마흔 개와 연결의 설정은
`speed/time_search.py`와 같다.

SQL은 제품이 만드는 문장에서 벡터 쪽과 키워드 쪽의 앞부분을 그대로 떼어 쓴다. 이어서 벡터 색인이
정확한 상위 50개를 얼마나 담는지 본다. 정확한 상위 50개는 제품의 진단 검색이 색인을 쓰지 않고 전부
대 본 것이다. 진단 검색은 문장에 표시를 붙여 색인을 쓰는 검색과 다른 문장이 되므로, PostgreSQL이
외워 둔 계획이 둘 사이에 섞이지 않는다. PostgreSQL이 색인을 두고 전부 대 보기도 하므로, 질의마다
색인을 정말 썼는지와 정말 쓰지 않았는지를 PostgreSQL의 셈으로 본다.

환경 변수: RAG_EVAL_DATABASE_URL
"""

import asyncio
import statistics
import time
from dataclasses import replace

import numpy as np
import sqlalchemy as sa
from time_search import open_engine, read_base

from rag_engine.adapters.postgres.vector_index import (
    PostgresVectorIndex,
    _candidate_parts,
    _search_parameters,
)
from rag_engine.domain.entities import CandidateScan, SearchQuery

SIDES = {"벡터 쪽": ("vec", "vector"), "키워드 쪽": ("kw", "keywords")}
VECTOR_INDEX_USED = sa.text(
    "SELECT coalesce(sum(pg_stat_get_xact_numscans(indexrelid)), 0) FROM pg_index"
    " WHERE indrelid = 'chunks'::regclass"
    " AND starts_with(indexrelid::regclass::text, 'ix_chunks_hnsw')"
)


def show(label: str, values: list[float]) -> str:
    ordered = sorted(values)
    return (
        f"{label}: 중앙값 {statistics.median(ordered):.0f}ms,"
        f" 95번째 {ordered[int(0.95 * len(ordered))]:.0f}ms, 최대 {ordered[-1]:.0f}ms"
        f" (n={len(ordered)})"
    )


async def one_side(connection, query: SearchQuery, side: str) -> float:
    """한쪽만 돈 시간(밀리초)."""
    await PostgresVectorIndex(connection)._apply_search_settings(query)
    table, asked = SIDES[side]
    part = _candidate_parts(query).ctes[list(SIDES).index(side)]
    parameters = {name: _search_parameters(query)[name] for name in (asked, "candidates")}
    began = time.perf_counter()
    await connection.execute(sa.text(f"WITH {part} SELECT id FROM {table}"), parameters)
    return (time.perf_counter() - began) * 1000


async def holding(connection, query: SearchQuery) -> int:
    """질의의 낱말이 하나라도 든 조각의 수. 키워드 쪽이 점수를 매기는 조각이다."""
    return await connection.scalar(
        sa.text(
            "SELECT count(*) FROM chunks WHERE index_version_id = :version"
            " AND keywords @@ to_tsquery('simple', :keywords)"
        ),
        {"version": query.index_version_id, "keywords": _search_parameters(query)["keywords"]},
    )


async def exact_top(connection, query: SearchQuery) -> set:
    """벡터를 전부 대 본 정확한 상위 50개."""
    used = await connection.scalar(VECTOR_INDEX_USED)
    exact = await PostgresVectorIndex(connection).diagnose_candidates(
        query, scan=CandidateScan.EXACT
    )
    assert await connection.scalar(VECTOR_INDEX_USED) == used
    return {line.hit.chunk_id for line in exact.hits}


async def near_top(connection, query: SearchQuery) -> set:
    """제품의 검색이 벡터 색인으로 낸 상위 50개."""
    used = await connection.scalar(VECTOR_INDEX_USED)
    near = await PostgresVectorIndex(connection).search_candidates(query)
    assert await connection.scalar(VECTOR_INDEX_USED) == used + 1
    return {hit.chunk_id for hit in near.hits}


async def main() -> None:
    engine = open_engine()
    queries, total = await read_base(engine)
    times: dict[str, list[float]] = {side: [] for side in SIDES}
    held: list[int] = []
    shares: list[float] = []
    for query in queries:
        for side in SIDES:
            async with engine.begin() as connection:
                times[side].append(await one_side(connection, query, side))
        plain = replace(query, keywords=())
        async with engine.begin() as connection:
            held.append(await holding(connection, query))
            right = await exact_top(connection, plain)
        async with engine.begin() as connection:
            near = await near_top(connection, plain)
        shares.append(len(right & near) / len(right))
    print(f"조각 {total}개, 질의 {len(queries)}개")
    for side, values in times.items():
        print(show(f"  {side}만", values))
    print(f"  질의의 낱말이 든 조각: 중앙값 {statistics.median(held):.0f}개, 최대 {max(held)}개")
    together = np.corrcoef(held, times["키워드 쪽"])[0, 1]
    print(f"  그 조각의 수와 키워드 쪽 시간의 상관계수: {together:.2f}")
    print(
        "  벡터 색인이 낸 50개에 정확한 상위 50개가 든 비율:"
        f" 평균 {np.mean(shares):.3f}, 최소 {min(shares):.2f}"
    )
    await engine.dispose()


if __name__ == "__main__":
    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        runner.run(main())
