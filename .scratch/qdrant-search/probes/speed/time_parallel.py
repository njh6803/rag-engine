"""같은 검색을 PostgreSQL의 프로세스 하나가 할 때와 셋이 나눠 할 때의 시간을 견준다.

환경 변수: KIND=pg, RAG_EVAL_DATABASE_URL
"""

import asyncio
import os
import statistics
import time

import sqlalchemy as sa
from time_search import load_queries

from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.vector_index import PostgresVectorIndex, search_sql


async def main():
    engine = create_engine(os.environ["RAG_EVAL_DATABASE_URL"])
    async with engine.connect() as c:
        base, version = (
            await c.execute(sa.text("SELECT id, current_index_version_id FROM knowledge_bases"))
        ).one()
        await c.rollback()
        for label, settings in (
            ("나누지 않음", {"max_parallel_workers_per_gather": "0"}),
            (
                "셋이 나눔",
                {
                    "parallel_setup_cost": "0",
                    "parallel_tuple_cost": "0",
                    "max_parallel_workers_per_gather": "2",
                },
            ),
        ):
            times = []
            for query in load_queries(base, version)[:8]:
                for name, value in settings.items():
                    await c.execute(sa.text(f"SET LOCAL {name} = {value}"))
                began = time.perf_counter()
                await PostgresVectorIndex(c).search_candidates(query)
                times.append((time.perf_counter() - began) * 1000)
                await c.rollback()
            rank = "ts_rank_cd" if "ts_rank_cd" in search_sql(query) else "ts_rank"
            middle = statistics.median(times)
            print(f"{rank} {label}: 중앙값 {middle:.0f}ms (n={len(times)})", flush=True)
    await engine.dispose()


with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as r:
    r.run(main())
