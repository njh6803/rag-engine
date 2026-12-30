"""조각이 3,000개인 문서를 색인 작업이 고치는 시간을 제품 코드로 잰다(qdrant-search 13).

`index_document`를 그대로 돌리고, 검색 사본을 감싸 새 조각을 넣는 요청들과 옛 조각을 지우는 요청
하나의 시간을 따로 잰다. 파서, 청커, 임베더, 키워드 토큰화는 지어낸 것으로 바꿔 진짜
부품이 쓰는 시간은 들지 않는다.
조각마다 벡터는 1,024차원의 지어낸 수이고 낱말은 2만 낱말의 사전에서 176번 뽑는다. 사본에는 조각이
3,000개인 문서 하나만 있다. 고치기를 다섯 번 되풀이한다.

쓰는 법:
  edit_time.py
환경 변수: PROBE_POSTGRES_URL(데이터베이스를 만들 수 있는 주소, 이름 없이 `.../postgres`),
PROBE_QDRANT_URL, PROBE_QDRANT_API_KEY
"""

import asyncio
import io
import os
import random
import statistics
import tempfile
import time
from collections.abc import Collection, Sequence
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import docx
import psycopg
from psycopg import sql

from rag_engine.adapters.blob_store import LocalBlobStore
from rag_engine.adapters.connectors.registry import EntryPointConnectorRegistry
from rag_engine.adapters.index_elements import compute_index_elements
from rag_engine.adapters.postgres.copy_locks import PostgresCopyLocks
from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.index_maintenance import PostgresIndexMaintenance
from rag_engine.adapters.postgres.migrate import upgrade_to_head
from rag_engine.adapters.postgres.search_timing_store import PostgresSearchTimingStore
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.adapters.qdrant import QdrantSearchCopy
from rag_engine.app.copy_cycle import Comparison, run_copy_cycle
from rag_engine.app.copy_report import CopyDeps
from rag_engine.app.index_document import IndexDocumentDeps, index_document
from rag_engine.app.ingest import IngestRequest, ingest_document
from rag_engine.app.retry_policy import RetryPolicy
from rag_engine.domain.entities import (
    Block,
    BlockKind,
    ChunkDraft,
    ChunkingConfig,
    ChunkLocation,
    Group,
    IndexVersion,
    IndexVersionStatus,
    KnowledgeBase,
    Source,
    SourceKind,
)
from rag_engine.domain.identifiers import new_id
from rag_engine.domain.parsing import ParsedDocument, ParserVersion
from rag_engine.domain.ports import TokenMeter
from rag_engine.domain.search_copy import CopyChunk

CHUNKS = 3_000
ROUNDS = 5
DIMENSIONS = 1024
WORDS = 20_000
WORDS_PER_CHUNK = 176
DATABASE = "edit_time"
CHUNKING = ChunkingConfig(strategy="structure_first", max_tokens=512, overlap_tokens=64)


class Parser:
    def current_version(self, mime: str) -> ParserVersion | None:
        return ParserVersion("probe", "1.0.0", "1")

    async def parse(self, data: bytes, mime: str) -> ParsedDocument:
        blocks = (Block(BlockKind.PARAGRAPH, "글", None, None, 0),)
        return ParsedDocument("probe", "1.0.0", "1", blocks)


class Chunker:
    async def chunk(
        self, blocks: Sequence[Block], config: ChunkingConfig, tokens: TokenMeter
    ) -> list[ChunkDraft]:
        location = ChunkLocation(None, (), BlockKind.PARAGRAPH, (0, 0))
        drafts: list[ChunkDraft] = []
        for _ in range(CHUNKS):
            words = " ".join(
                f"w{int(random.random() ** 2 * WORDS)}" for _ in range(WORDS_PER_CHUNK)
            )
            drafts.append(ChunkDraft(words, words, 400, location))
        return drafts


class Embedder:
    async def embed(self, texts: Sequence[str]) -> list[tuple[float, ...]]:
        return [tuple(random.random() - 0.5 for _ in range(DIMENSIONS)) for _ in texts]

    async def count_tokens(self, texts: Sequence[str]) -> list[int]:
        return [400 for _ in texts]

    async def max_input_tokens(self) -> int:
        return 8192


class Timed(QdrantSearchCopy):
    """넣기와 지우기의 요청마다 걸린 시간을 적는다."""

    def __init__(self, url: str, api_key: str) -> None:
        super().__init__(url, api_key, DATABASE)
        self.upserts: list[float] = []
        self.deletes: list[float] = []

    async def upsert_chunks(self, copy_id: UUID, chunks: Sequence[CopyChunk]) -> None:
        began = time.perf_counter()
        await super().upsert_chunks(copy_id, chunks)
        self.upserts.append(time.perf_counter() - began)

    async def delete_other_chunks(
        self, copy_id: UUID, document_id: UUID, keep: Collection[UUID]
    ) -> None:
        began = time.perf_counter()
        await super().delete_other_chunks(copy_id, document_id, keep)
        self.deletes.append(time.perf_counter() - began)


def create_database() -> str:
    admin_url = os.environ["PROBE_POSTGRES_URL"]
    with psycopg.connect(admin_url, autocommit=True) as admin:
        name = sql.Identifier(DATABASE)
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name))
        admin.execute(sql.SQL("CREATE DATABASE {}").format(name))
    url = f"{admin_url.rsplit('/', 1)[0]}/{DATABASE}"
    upgrade_to_head(url)
    return url


async def seed(unit_of_work: PostgresUnitOfWork) -> None:
    source = Source(new_id(), "default", SourceKind.PUSH, datetime.now(UTC))
    group = Group(new_id(), "default", "", is_default=True)
    knowledge_base = KnowledgeBase(
        id=new_id(),
        name="kb",
        description="",
        embedding_endpoint="http://tei:80",
        embedding_model="BAAI/bge-m3",
        embedding_dimensions=DIMENSIONS,
        reranker_endpoint=None,
        reranker_model=None,
        chunking=CHUNKING,
        current_index_version_id=None,
        is_default=False,
        min_score=None,
        reranker_enabled=False,
        llm_export_allowed=False,
    )
    elements = compute_index_elements("BAAI/bge-m3", DIMENSIONS, CHUNKING)
    version = IndexVersion(
        id=new_id(),
        knowledge_base_id=knowledge_base.id,
        schema_version=elements.schema_version,
        embedding_endpoint="http://tei:80",
        embedding_model="BAAI/bge-m3",
        embedding_dimensions=DIMENSIONS,
        chunking=CHUNKING,
        chunking_hash=elements.chunking_hash,
        tokenizer_version=elements.tokenizer_version,
        status=IndexVersionStatus.CURRENT,
        created_at=datetime.now(UTC),
        retired_at=None,
    )
    async with unit_of_work.begin() as transaction:
        await transaction.catalog.add_source(source)
        await transaction.catalog.add_group(group)
        await transaction.catalog.add_knowledge_base(knowledge_base)
        await transaction.catalog.add_group_to_knowledge_base(knowledge_base.id, group.id)
        await transaction.catalog.add_index_version(version)
        await transaction.index.create_version_index(version)
        await transaction.catalog.switch_current_version(knowledge_base.id, version.id)


def document_bytes(round_number: int) -> bytes:
    document = docx.Document()
    document.add_paragraph(f"{round_number}번째 글")
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


async def measure(url: str, data_dir: Path) -> None:
    engine = create_engine(url)
    unit_of_work = PostgresUnitOfWork(engine)
    search_copy = Timed(os.environ["PROBE_QDRANT_URL"], os.environ["PROBE_QDRANT_API_KEY"])
    locks = PostgresCopyLocks(engine)
    blob_store = LocalBlobStore(data_dir)
    deps = IndexDocumentDeps(
        unit_of_work=unit_of_work,
        blob_store=blob_store,
        parse_runner=Parser(),
        embedder_for=lambda version: Embedder(),
        chunker_for=lambda strategy: Chunker(),
        tokenize_keywords=str.split,
        now=lambda: datetime.now(UTC),
        retry=RetryPolicy(max_attempts=6, backoff_base_seconds=30.0),
        maintenance=PostgresIndexMaintenance(engine),
        search_copy=search_copy,
        copy_locks=locks,
        connectors=EntryPointConnectorRegistry(lambda: []),
        source_read_timeout_seconds=600.0,
        max_upload_bytes=1024 * 1024,
        deleted_retention_days=30,
        sync_record_retention_days=90,
        search_timings=PostgresSearchTimingStore(engine),
        search_timing_retention_days=30,
        evaluation_retention_days=90,
    )

    async def index(round_number: int) -> float:
        await ingest_document(
            unit_of_work,
            blob_store,
            IngestRequest(
                filename="규정.docx",
                data=document_bytes(round_number),
                key=None,
                group=None,
                metadata={},
                updated_at=None,
            ),
            request_id=new_id(),
            now=datetime.now(UTC),
            max_upload_bytes=1024 * 1024,
        )
        async with unit_of_work.begin() as transaction:
            job = await transaction.jobs.claim("probe", datetime.now(UTC), 600.0)
        assert job is not None
        search_copy.upserts.clear()
        search_copy.deletes.clear()
        began = time.perf_counter()
        result = await index_document(deps, job)
        seconds = time.perf_counter() - began
        assert not result.copies.failures and not result.copies.errors, result.copies
        async with unit_of_work.begin() as transaction:
            await transaction.jobs.finish(job, result.outcome, datetime.now(UTC))
        return seconds

    try:
        for copy_id in await search_copy.list_collections():
            await search_copy.delete_collection(copy_id)
        await seed(unit_of_work)
        copy_deps = CopyDeps(unit_of_work, search_copy, locks, lambda: datetime.now(UTC))
        while (
            await run_copy_cycle(copy_deps, comparison=Comparison.NOT_DUE, stopping=lambda: False)
        ).progressed:
            pass
        first = await index(0)
        print(f"처음 넣기(옛 조각 없음): 작업 {first:.2f}초", flush=True)
        totals: list[float] = []
        inserts: list[float] = []
        deletes: list[float] = []
        for round_number in range(1, ROUNDS + 1):
            seconds = await index(round_number)
            (delete,) = search_copy.deletes
            totals.append(seconds)
            inserts.append(sum(search_copy.upserts))
            deletes.append(delete)
            async with unit_of_work.begin() as transaction:
                (target,) = await transaction.index.list_copy_targets()
            assert target.copy_id is not None
            points = 0
            async for _ in search_copy.chunk_values(target.copy_id):
                points += 1
            assert points == CHUNKS, points
            print(
                f"고치기 {round_number}: 작업 {seconds:.2f}초, 넣기 요청"
                f" {len(search_copy.upserts)}개의 합 {sum(search_copy.upserts):.2f}초,"
                f" 지우기 요청 1개 {delete * 1000:.0f}밀리초, 사본의 조각 {points:,}개",
                flush=True,
            )
        print(
            f"가운데값: 작업 {statistics.median(totals):.2f}초, 넣기"
            f" {statistics.median(inserts):.2f}초, 지우기"
            f" {statistics.median(deletes) * 1000:.0f}밀리초"
            f" (지우기의 범위 {min(deletes) * 1000:.0f}~{max(deletes) * 1000:.0f}밀리초)"
        )
    finally:
        for copy_id in await search_copy.list_collections():
            await search_copy.delete_collection(copy_id)
        await search_copy.aclose()
        await engine.dispose()


def main() -> None:
    url = create_database()
    with tempfile.TemporaryDirectory() as data_dir:
        asyncio.run(measure(url, Path(data_dir)))


if __name__ == "__main__":
    main()
