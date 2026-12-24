"""조각 표와 Qdrant 사본이 어긋난 동안 검색이 무엇을 내는지 본다. PostgreSQL의 변경은 모두 되돌리고,
Qdrant에서 지운 조각은 중간에 실패해도 다시 넣는다.

`support/make_copies.sh`가 만든 qdrant 사본의 코드로 돈다.

환경 변수: RAG_EVAL_DATABASE_URL, RAG_QDRANT_URL
"""

import asyncio
import json
import os
from collections import Counter
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import httpx
import numpy as np
import sqlalchemy as sa
from rag_engine.adapters.qdrant_search import QdrantSearchIndex, collection_name

from rag_engine.adapters.inference_records import embedding_key
from rag_engine.adapters.kiwi import tokenize_keywords
from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.vector_index import PostgresVectorIndex
from rag_engine.domain.entities import SearchFilter, SearchQuery

EVALS = Path("evals/public-docs")


def first_query(base, version) -> SearchQuery:
    """평가 세트의 첫 문장형 질의."""
    keys = (EVALS / "records/query-embeddings.keys").read_text().split()
    values = np.fromfile(EVALS / "records/query-embeddings.f32", dtype="<f4").reshape(len(keys), -1)
    text = json.loads((EVALS / "queries-human.jsonl").read_text().splitlines()[0])["query"]
    vector = values[keys.index(embedding_key("BAAI/bge-m3", text))]
    words = tuple(dict.fromkeys(tokenize_keywords(text)))
    return SearchQuery(base, version, 1024, tuple(map(float, vector)), words, 50)


async def main() -> None:
    engine = create_engine(os.environ["RAG_EVAL_DATABASE_URL"])
    async with engine.connect() as connection:
        base, version = (
            await connection.execute(
                sa.text("SELECT id, current_index_version_id FROM knowledge_bases")
            )
        ).one()

    async def ask(connection, query) -> Counter:
        found = await QdrantSearchIndex(connection).search_candidates(query)
        return Counter(hit.document_id for hit in found.hits)

    query = first_query(base, version)
    async with engine.connect() as connection:
        before = await ask(connection, query)
        target, had = before.most_common(1)[0]
        print(f"시작: 결과 {before.total()}개, 그 가운데 문서 D의 조각 {had}개")
        await connection.rollback()

        await PostgresVectorIndex(connection).archive_chunks(target, datetime.now(UTC))
        after = await ask(connection, query)
        print(
            f"문서 D를 PostgreSQL에서만 지움: 결과 {after.total()}개,"
            f" 문서 D의 조각 {after[target]}개"
        )
        await connection.rollback()

        other = uuid4()
        await connection.execute(
            sa.text("INSERT INTO groups (id, name) VALUES (:id, 'other')"), {"id": other}
        )
        await connection.execute(
            sa.text("UPDATE chunks SET group_id = :g WHERE document_id = :d"),
            {"g": other, "d": target},
        )
        after = await ask(connection, query)
        print(
            f"문서 D를 볼 수 없는 그룹으로 PostgreSQL에서만 옮김: 결과 {after.total()}개,"
            f" 문서 D의 조각 {after[target]}개"
        )
        await connection.rollback()

        oldest = await connection.scalar(sa.text("SELECT min(updated_at) FROM chunks"))
        since = replace(query, filter=SearchFilter(updated_after=oldest))
        before = await ask(connection, since)
        await connection.execute(
            sa.text("UPDATE chunks SET updated_at = :t WHERE document_id = :d"),
            {"t": oldest - timedelta(days=1), "d": target},
        )
        after = await ask(connection, since)
        print(
            f"갱신일 조건을 건 검색: 결과 {before.total()}개, 문서 D의 조각 {before[target]}개."
            f" 문서 D의 갱신일을 PostgreSQL에서만 조건 밖으로 옮김: 결과 {after.total()}개,"
            f" 문서 D의 조각 {after[target]}개"
        )
        await connection.rollback()

        ids = [
            str(one)
            for one in await connection.scalars(
                sa.text("SELECT id FROM chunks WHERE document_id = :d"), {"d": target}
            )
        ]
        with httpx.Client(base_url=os.environ["RAG_QDRANT_URL"], trust_env=False) as http:
            path = f"/collections/{collection_name(version.hex)}/points"
            saved = http.post(
                path, json={"ids": ids, "with_vector": True, "with_payload": True}
            ).json()["result"]
            assert len(saved) == len(ids)
            try:
                http.post(
                    f"{path}/delete", params={"wait": "true"}, json={"points": ids}
                ).raise_for_status()
                after = await ask(connection, query)
                print(
                    f"문서 D(조각 {len(ids)}개)가 PostgreSQL에는 있고 Qdrant에는 아직 없음:"
                    f" 결과 {after.total()}개, 문서 D의 조각 {after[target]}개"
                )
            finally:
                try:
                    http.put(
                        path, params={"wait": "true"}, json={"points": saved}
                    ).raise_for_status()
                except httpx.HTTPError as error:
                    raise RuntimeError(
                        "지운 조각을 Qdrant에 되돌리지 못했다. support/fill_qdrant.py로 사본을 다시"
                        " 채운 뒤에 다른 것을 잰다"
                    ) from error
        again = await ask(connection, query)
        print(f"Qdrant에 다시 넣은 뒤: 결과 {again.total()}개, 문서 D의 조각 {again[target]}개")
        try:
            await ask(
                connection, SearchQuery(base, uuid4(), 1024, query.vector, query.keywords, 50)
            )
        except httpx.HTTPStatusError as error:
            status = error.response.status_code
            print(f"사본을 아직 만들지 않은 색인 버전으로 검색: Qdrant가 {status}로 답함")
        await connection.rollback()
    await engine.dispose()


if __name__ == "__main__":
    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        runner.run(main())
