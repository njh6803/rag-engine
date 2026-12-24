"""후보를 모으는 전체 시간을 같은 질의 마흔 개로 잰다. 한 사람이 차례로 검색할 때와 여덟 사람이 쉬지
않고 검색할 때를 따로 잰다.

KIND가 pg이면 PostgreSQL만 쓰는 제품 코드를, qdrant이면 Qdrant로 뽑고 PostgreSQL에서 다시 확인하는
시험용 코드를 잰다. 어느 사본의 코드를 쓰는지는 PYTHONPATH가 정한다(`support/make_copies.sh`).
RARE=1이면 조각의 10%보다 많은 곳에 든 낱말을 찾는 조건에서 빼고 점수에만 쓴다
(`quality/rank_variants.py`의 '10% 조건'과 같다). 낱말마다 든 조각의 수는 재기 전에 세어 둔다.
질의를 임베딩하는 시간은 들지 않는다. 질의의 벡터는 저장소의 추론 기록에서 읽는다.

제품에는 없는 PostgreSQL의 설정 둘을 켜고 잴 수 있다. PAGES=1이면 색인으로 띄엄띄엄 읽는 값을 싸게
어림하게 해(`random_page_cost`를 4에서 1.1로) 표를 모두 읽는 대신 색인을 더 쓰게 한다. SPLIT=1이면
나누는 데 드는 비용을 0으로 적어, 검색 하나를 여러 프로세스로 나눠 하게 시킨다.

PostgreSQL은 한 연결이 같은 문장을 되풀이하면 실행 계획을 외워 쓴다. 외운 검색 계획은 벡터 색인을
쓰지 않아, 조각 10만 개에서 검색마다 0.7초쯤 더 걸렸다. 실제 서버는 검색 앞의 토큰 확인이 되풀이
횟수를 지워 대개 외운 계획을 쓰지 않는데, 이 스크립트는 한 연결로 검색만 되풀이한다. 그래서 계획을
외우지 말라고 적는다.

질의는 평가 세트의 두 목록에서 같은 간격으로 스무 개씩 뽑는다. 무엇을 재든 마흔 개를 모두 돌고, 한
번 잴 때 질의마다 도는 횟수가 같다. 몇 바퀴를 도는지는 PASSES로 정하므로 잴 것마다 다를 수 있고
출력에 찍힌다. 시간을 정해 두고 돌면 느린 쪽은 앞의 몇 개만 돌아, 서로 다른 질의를 견주게 된다.

환경 변수: KIND, RAG_EVAL_DATABASE_URL, RAG_QDRANT_URL(qdrant일 때), RARE, PAGES, SPLIT, PASSES(한
사람이 마흔 개를 몇 바퀴 도는지, 기본 1. 여덟 사람은 그 두 배를 나눠 돈다)
"""

import asyncio
import json
import os
import statistics
import time
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote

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

EVALS = Path("evals/public-docs")
EACH = 20
PASSES = int(os.environ.get("PASSES", "1"))
# 환경 변수로 켜는 설정. 이름마다 출력에 붙는 말과 PostgreSQL에 주는 값이다.
SETTINGS = {
    "PAGES": ("색인을 더 쓰게 함", "-c random_page_cost=1.1"),
    "SPLIT": ("나눠 하게 시킴", "-c parallel_setup_cost=0 -c parallel_tuple_cost=0"),
}
CHOSEN = [SETTINGS[name] for name in SETTINGS if os.environ.get(name) == "1"]


def open_engine():
    options = ["-c plan_cache_mode=force_custom_plan", *(value for _, value in CHOSEN)]
    return create_engine(
        f"{os.environ['RAG_EVAL_DATABASE_URL']}?options={quote(' '.join(options))}"
    )


class WithoutCommonWords(PostgresVectorIndex):
    """흔한 낱말을 찾는 조건에서 뺀 제품의 검색. 남는 낱말이 없으면 모두 쓴다."""

    holders: dict[str, int] = {}
    total = 0

    @classmethod
    async def count_words(cls, engine) -> None:
        async with engine.connect() as connection:
            rows = await connection.execute(
                sa.text("SELECT word, ndoc FROM ts_stat('SELECT keywords FROM chunks')")
            )
            cls.holders = {row.word: row.ndoc for row in rows}
            cls.total = await connection.scalar(sa.text("SELECT count(*) FROM chunks"))

    async def search_candidates(self, query: SearchQuery) -> None:
        rare = [w for w in query.keywords if self.holders.get(w, 0) <= 0.1 * self.total]
        before, after = "c.keywords @@ q.query", "c.keywords @@ to_tsquery('simple', :rare)"
        text = search_sql(query)
        assert text.count(before) == 1
        await self._apply_search_settings(query)
        await self._connection.execute(
            sa.text(text.replace(before, after)),
            {**_search_parameters(query), "rare": _tsquery(rare or query.keywords)},
        )


def load_queries(base, version) -> list[SearchQuery]:
    """두 목록에서 `EACH`개씩 뽑아 문장형과 키워드형을 번갈아 낸다."""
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
            1024,
            tuple(map(float, values[place[embedding_key("BAAI/bge-m3", text)]])),
            tuple(dict.fromkeys(tokenize_keywords(text))),
            50,
        )
        for pair in zip(*chosen, strict=True)
        for text in pair
    ]


async def read_base(engine) -> tuple[list[SearchQuery], int]:
    """질의 마흔 개와 조각의 수."""
    async with engine.connect() as connection:
        base, version = (
            await connection.execute(
                sa.text("SELECT id, current_index_version_id FROM knowledge_bases")
            )
        ).one()
        total = await connection.scalar(sa.text("SELECT count(*) FROM chunks"))
    return load_queries(base, version), total


async def helpers_so_far(engine) -> int:
    """PostgreSQL이 일을 나눠 맡기려고 이 데이터베이스에서 지금까지 더 띄운 프로세스의 수. 연결이
    끊길 때 셈이 적히므로 먼저 모두 끊는다."""
    await engine.dispose()
    await asyncio.sleep(1)
    async with engine.connect() as connection:
        return await connection.scalar(
            sa.text(
                "SELECT parallel_workers_launched FROM pg_stat_database"
                " WHERE datname = current_database()"
            )
        )


async def main() -> None:
    engine = open_engine()
    queries, total = await read_base(engine)
    name = "ts_rank_cd" if "ts_rank_cd" in search_sql(queries[0]) else "ts_rank"
    if os.environ["KIND"] == "qdrant":
        from rag_engine.adapters.qdrant_search import QdrantSearchIndex as Index

        name = "Qdrant"
    elif os.environ.get("RARE") == "1":
        Index = WithoutCommonWords
        await Index.count_words(engine)
        name += ", 흔한 낱말을 뺌"
    else:
        Index = PostgresVectorIndex
    name += "".join(f", {label}" for label, _ in CHOSEN)

    async def one(query: SearchQuery) -> float:
        began = time.perf_counter()
        async with engine.connect() as connection, connection.begin():
            await Index(connection).search_candidates(query)
        return (time.perf_counter() - began) * 1000

    async def person(waiting: Iterator[SearchQuery], times: list[float]) -> None:
        for query in waiting:
            times.append(await one(query))

    for query in queries[:6]:
        await one(query)
    for users, passes in ((1, PASSES), (8, 2 * PASSES)):
        before = await helpers_so_far(engine)
        times: list[float] = []
        waiting = iter(queries * passes)
        began = time.perf_counter()
        await asyncio.gather(*(person(waiting, times) for _ in range(users)))
        rate = len(times) / (time.perf_counter() - began)
        helpers = await helpers_so_far(engine) - before
        times.sort()
        print(
            f"{name} 조각 {total}개, 동시 {users}명: 중앙값 {statistics.median(times):.0f}ms,"
            f" 95번째 {times[int(0.95 * len(times))]:.0f}ms, 초당 {rate:.1f}건"
            f" (질의 {len(queries)}개를 {passes}바퀴, n={len(times)}),"
            f" PostgreSQL이 더 띄운 프로세스 {helpers}개",
            flush=True,
        )
    await engine.dispose()


if __name__ == "__main__":
    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        runner.run(main())
