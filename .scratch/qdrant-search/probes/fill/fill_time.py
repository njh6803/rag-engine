"""제품 코드로 검색 사본을 처음부터 채우는 시간을 잰다(qdrant-search 11).

조각 100,000개를 세 모양으로 둔다. 문서 5,000건에 조각 20개씩(`per20`), 조각 하나짜리 문서
100,000건(`single`), 문서 50건에 조각 2,000개씩(`per2000`)이다. 채우기 시작부터 남은 표시가 없어질
때까지를 작업자의 코드(`run_copy_cycle`)로 돈다. 함께 반영하는 문서 수와 요청 하나의 조각 수는
인자로 바꿔 잰다. 벡터는 1,024차원의 지어낸 수이고 낱말은 2만 낱말의 사전에서 조각마다 176번 뽑는다.
임베딩 모델은 돌리지 않는다.

쓰는 법:
  fill_time.py prepare <per20|single|per2000>
  fill_time.py fill <per20|single|per2000> <함께 반영하는 문서 수> <요청 하나의 조각 수>
환경 변수: PROBE_POSTGRES_URL(데이터베이스를 만들 수 있는 주소, 이름 없이 `.../postgres`),
PROBE_QDRANT_URL, PROBE_QDRANT_API_KEY
"""

import asyncio
import os
import sys
import time
from dataclasses import replace
from datetime import UTC, datetime

import psycopg
from psycopg import sql

from rag_engine.adapters.index_elements import compute_index_elements
from rag_engine.adapters.postgres.copy_locks import PostgresCopyLocks
from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.migrate import upgrade_to_head
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.adapters.qdrant import QdrantSearchCopy
from rag_engine.app import reflect_marks
from rag_engine.app.copy_cycle import Comparison, run_copy_cycle
from rag_engine.app.copy_report import CopyDeps
from rag_engine.app.fill_copies import start_fill
from rag_engine.domain.entities import (
    ChunkingConfig,
    Group,
    IndexVersion,
    IndexVersionStatus,
    KnowledgeBase,
    Source,
    SourceKind,
)
from rag_engine.domain.identifiers import new_id

CHUNKS = 100_000
PER_DOCUMENT = {"per20": 20, "single": 1, "per2000": 2000}
CHUNKING = ChunkingConfig(strategy="structure_first", max_tokens=512, overlap_tokens=64)

_DOCUMENTS = """
INSERT INTO documents (id, source_id, key, group_id, title, mime, size_bytes, content_hash,
  updated_at, status, generation, created_at, modified_at)
SELECT gen_random_uuid(), %(source)s, 'k' || n, %(group)s, 't' || n, 'text/plain', 1, 'h' || n,
  now(), 'parsed', 1, now(), now()
FROM generate_series(1, %(documents)s) AS n
"""
# 부분 질의가 바깥 줄의 값을 써야 줄마다 다시 셈한다.
_CHUNKS = """
INSERT INTO chunks (id, document_id, index_version_id, ordinal, text, token_count, location,
  embedding, keywords, source_content_hash, group_id, updated_at)
SELECT gen_random_uuid(), d.id, %(version)s, o, '조각의 글', 400, '{}'::jsonb,
  (SELECT array_agg(random() - 0.5)::real[] FROM generate_series(1, 1024) WHERE o >= 0
     AND d.id IS NOT NULL)::vector,
  (SELECT to_tsvector('simple', string_agg('w' || floor(power(random(), 2) * 20000)::int, ' '))
     FROM generate_series(1, 176) WHERE o >= 0 AND d.id IS NOT NULL),
  d.content_hash, d.group_id, d.updated_at
FROM documents AS d, generate_series(0, %(per_document)s - 1) AS o
"""


def database_url(case: str) -> str:
    base, _ = os.environ["PROBE_POSTGRES_URL"].rsplit("/", 1)
    return f"{base}/fill_{case}"


async def seed(url: str) -> tuple[Source, Group, IndexVersion]:
    engine = create_engine(url)
    source = Source(new_id(), "default", SourceKind.PUSH, datetime.now(UTC))
    group = Group(new_id(), "default", "", is_default=True)
    knowledge_base = KnowledgeBase(
        id=new_id(),
        name="kb",
        description="",
        embedding_endpoint="http://tei:80",
        embedding_model="BAAI/bge-m3",
        embedding_dimensions=1024,
        reranker_endpoint=None,
        reranker_model=None,
        chunking=CHUNKING,
        current_index_version_id=None,
        is_default=False,
        min_score=None,
        reranker_enabled=False,
        llm_export_allowed=False,
    )
    elements = compute_index_elements("BAAI/bge-m3", 1024, CHUNKING)
    version = IndexVersion(
        id=new_id(),
        knowledge_base_id=knowledge_base.id,
        schema_version=elements.schema_version,
        embedding_endpoint="http://tei:80",
        embedding_model="BAAI/bge-m3",
        embedding_dimensions=1024,
        chunking=CHUNKING,
        chunking_hash=elements.chunking_hash,
        tokenizer_version=elements.tokenizer_version,
        status=IndexVersionStatus.CURRENT,
        created_at=datetime.now(UTC),
        retired_at=None,
    )
    async with PostgresUnitOfWork(engine).begin() as transaction:
        await transaction.catalog.add_source(source)
        await transaction.catalog.add_group(group)
        await transaction.catalog.add_knowledge_base(knowledge_base)
        await transaction.catalog.add_group_to_knowledge_base(knowledge_base.id, group.id)
        await transaction.catalog.add_index_version(version)
    await engine.dispose()
    return source, group, replace(version)


def prepare(case: str) -> None:
    url = database_url(case)
    name = url.rsplit("/", 1)[1]
    with psycopg.connect(os.environ["PROBE_POSTGRES_URL"], autocommit=True) as admin:
        admin.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
        )
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    upgrade_to_head(url)
    source, group, version = asyncio.run(seed(url))
    per_document = PER_DOCUMENT[case]
    values = {
        "source": source.id,
        "group": group.id,
        "version": version.id,
        "documents": CHUNKS // per_document,
        "per_document": per_document,
    }
    began = time.perf_counter()
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute(_DOCUMENTS, values)
        connection.execute(_CHUNKS, values)
        connection.execute("VACUUM ANALYZE")
    print(f"준비 {case}: {time.perf_counter() - began:.0f}초")


def reset(url: str) -> None:
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute("DELETE FROM search_copy_marks")
        connection.execute("DELETE FROM search_copies")
        connection.execute("VACUUM ANALYZE")


async def fill(case: str, documents_at_once: int, chunks_per_request: int) -> None:
    url = database_url(case)
    reset(url)
    reflect_marks.DOCUMENTS_AT_ONCE = documents_at_once
    reflect_marks.CHUNKS_PER_REQUEST = chunks_per_request
    engine = create_engine(url, at_least_connections=documents_at_once * 2 + 1)
    search_copy = QdrantSearchCopy(
        os.environ["PROBE_QDRANT_URL"], os.environ["PROBE_QDRANT_API_KEY"], f"fill_{case}"
    )
    deps = CopyDeps(
        PostgresUnitOfWork(engine),
        search_copy,
        PostgresCopyLocks(engine),
        lambda: datetime.now(UTC),
    )
    try:
        for copy_id in await search_copy.list_collections():
            await search_copy.delete_collection(copy_id)
        async with deps.unit_of_work.begin() as transaction:
            (target,) = await transaction.index.list_copy_targets()
        began, cpu = time.perf_counter(), time.process_time()
        started = await start_fill(deps, target.index_version_id, replaces=None)
        marked = time.perf_counter()
        cycles = 0
        while True:
            report = await run_copy_cycle(
                deps, comparison=Comparison.NOT_DUE, stopping=lambda: False
            )
            cycles += 1
            assert not report.errors and not report.failures, (report.errors, report.failures)
            if not report.progressed:
                break
        ended, spent = time.perf_counter(), time.process_time() - cpu
        async with deps.unit_of_work.begin() as transaction:
            (target,) = await transaction.index.list_copy_targets()
        assert target.filled_at is not None
        assert target.copy_id is not None
        points = 0
        async for _ in search_copy.chunk_values(target.copy_id):
            points += 1
        print(
            f"{case} 문서 {started.started[0].documents:,}건, 조각 {points:,}개,"
            f" 함께 {documents_at_once}, 요청당 {chunks_per_request}:"
            f" 표시 남기기 {marked - began:.1f}초, 넣기 {ended - marked:.1f}초,"
            f" 모두 {ended - began:.1f}초, 이 프로세스의 CPU {spent:.1f}초 ({cycles}차례)",
            flush=True,
        )
    finally:
        await search_copy.aclose()
        await engine.dispose()


def main() -> None:
    action, case = sys.argv[1], sys.argv[2]
    if action == "prepare":
        prepare(case)
        return
    asyncio.run(fill(case, int(sys.argv[3]), int(sys.argv[4])))


if __name__ == "__main__":
    main()
