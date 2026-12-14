"""group-kb 명세의 프로브. 지식베이스 삭제, 지식베이스에서 그룹 빼기, 빈 그룹 삭제, 재색인 시작(그룹
넣기가 따를 길), 새 지식베이스의 첫 색인 판 세우기가 조각 수와 문서 수에 따라 얼마나 걸리는지를 실제
스키마 위에서 잰다.

    uv run python .scratch/group-kb/probes/bulk-removal/run.py [--scales 2000x10,10000x10,20000x10]
    [--port 55441] [--out <출력 파일>]

하는 일(출력의 머리글 차례)
0. 환경(Docker, 이미지, PostgreSQL과 pgvector의 버전, 스키마의 판, 저장소 커밋)을 찍는다.
규모(`문서 수 x 문서마다 조각 수`)마다 새 데이터베이스를 만들어 아래를 돈다.
1. 씨 뿌리기. 스키마를 `upgrade_to_head`로 올리고, 그룹 넷과 지식베이스 둘(`probe-a`는 그룹 1·2,
   `probe-b`는 그룹 3·4)과 그 현재 판을 제품의 `Catalog` 어댑터로 넣는다. 문서, 조각, 색인 상태,
   삭제 보관함 조각은 SQL로 지어 넣고(벡터는 1024차원 난수, 본문은 md5 40개를 이은 글), 판마다의
   HNSW 부분 색인은 제품의 `create_version_index`로 만든 뒤 `VACUUM (ANALYZE)`를 돈다.
2. 새 지식베이스의 첫 색인 판 세우기(제품 어댑터). 조각이 없는 새 판의 HNSW 부분 색인을 만드는 데
   걸리는 시간이다.
3. 재색인 시작(제품의 `start_reindex`, `probe-a`). 문서마다 색인 상태 `pending`을 쓰고 작업을
   넣는다.
4. 빈 그룹 삭제(SQL). `EXPLAIN (ANALYZE)`로 외래 키 검사마다 걸린 시간을 함께 찍는다.
5. 지식베이스에서 그룹 빼기(SQL, 트랜잭션 하나, `probe-a`에서 그룹 1).
6. 지식베이스 삭제를 트랜잭션 하나로(SQL, `probe-a`). 조각을 지운 뒤와 색인을 지운 뒤에 다른 접속이
   조각 표를 읽을 수 있는지도 본다.
7. 지식베이스 삭제를 묶음으로(`probe-b`). 색인 지우기와 조각 지우기는 제품의 `IndexMaintenance`
   어댑터(물러난 판 정리가 쓰는 길)이고 나머지는 SQL이다.

5·6과 7의 SQL은 명세가 정하려는 차례를 손으로 옮긴 것이고 제품의 코드가 아니다(그 코드는 아직 없다).
결과는 미리 적은 기대와 견주지 않고 그대로 찍는다. 시간은 이 스크립트가 문장을 보내고 답을 받을
때까지의 벽시계 시간이다.

필요한 것: Docker Engine, 로컬에 있는 이미지 `pgvector/pgvector:0.8.7-pg18-trixie`(받지 않는다), 이
저장소의 `uv` 환경. 호스트 포트 하나(기본 55441)를 127.0.0.1에만 연다. 바깥 네트워크를 쓰지 않는다.

만드는 것: 컨테이너 `rag-groupkb-probe-<무작위 8자>`와 그 익명 볼륨. 끝나면 `docker rm -f -v`로 그
컨테이너와 볼륨만 지운다. 다른 컨테이너(테스트 PostgreSQL 포함)는 건드리지 않는다.
"""

import argparse
import secrets
import subprocess
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import IO, Final
from uuid import UUID

import psycopg
from psycopg import sql

from rag_engine.adapters.index_elements import compute_index_elements
from rag_engine.adapters.postgres.engine import create_engine, run_in_selector_loop
from rag_engine.adapters.postgres.index_maintenance import PostgresIndexMaintenance
from rag_engine.adapters.postgres.migrate import head_revision, upgrade_to_head
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.adapters.postgres.vector_index import version_index_name
from rag_engine.app.reindex import start_reindex
from rag_engine.app.retire_cleanup import CLEAN_BATCH_CHUNKS
from rag_engine.domain.entities import (
    ChunkingConfig,
    Group,
    IndexVersion,
    IndexVersionStatus,
    KnowledgeBase,
)
from rag_engine.domain.identifiers import new_id

HERE: Final = Path(__file__).resolve().parent
IMAGE: Final = "pgvector/pgvector:0.8.7-pg18-trixie"
DIMENSIONS: Final = 1024
CHUNKING: Final = ChunkingConfig(strategy="structure_first", max_tokens=512, overlap_tokens=64)
LOCATION: Final = '{"page": null, "section": [], "block_kind": "paragraph", "block_range": [0, 0]}'
# 색인을 한꺼번에 짓는 동안만 쓰는 값이다. 지우기와 넣기의 시간에는 닿지 않는다.
BUILD_MEMORY: Final = "2GB"
LOCK_WAIT: Final = "500ms"

# 조각과 삭제 보관함 조각을 짓는 `SELECT`. 벡터와 본문은 바깥 행을 가리키는 `LATERAL`이라 행마다
# 새로 뽑힌다.
CHUNK_SELECT: Final = (
    "SELECT uuidv7(), d.id, %(version)s, o, b.body, 512, %(location)s::jsonb, e.embedding,"
    " to_tsvector('simple', b.body), d.content_hash, d.group_id, d.updated_at"
    " FROM documents d"
    " CROSS JOIN generate_series(0, %(per)s - 1) AS o"
    " CROSS JOIN LATERAL (SELECT array_agg(random())::vector AS embedding"
    f" FROM generate_series(1, {DIMENSIONS}) WHERE o >= 0 AND d.id IS NOT NULL) AS e"
    " CROSS JOIN LATERAL (SELECT string_agg(md5(random()::text), ' ') AS body"
    " FROM generate_series(1, 40) WHERE o >= 0 AND d.id IS NOT NULL) AS b"
    " WHERE d.group_id = ANY(%(groups)s)"
)
CHUNK_COLUMNS: Final = (
    "id, document_id, index_version_id, ordinal, text, token_count, location, embedding,"
    " keywords, source_content_hash, group_id, updated_at"
)


class Log:
    """줄마다 화면과 출력 파일에 함께 쓴다."""

    def __init__(self, handle: IO[str]) -> None:
        self._handle = handle

    def line(self, text: str = "") -> None:
        print(text, flush=True)
        self._handle.write(text + "\n")
        self._handle.flush()


@dataclass(frozen=True, slots=True)
class Scale:
    documents: int
    chunks_per_document: int

    @property
    def deleted_documents(self) -> int:
        return self.documents // 10


@dataclass(frozen=True, slots=True)
class Seeded:
    groups: tuple[Group, Group, Group, Group]
    base_a: KnowledgeBase
    version_a: IndexVersion
    base_b: KnowledgeBase
    version_b: IndexVersion

    def members(self) -> list[tuple[KnowledgeBase, IndexVersion, tuple[Group, Group]]]:
        first, second, third, fourth = self.groups
        return [
            (self.base_a, self.version_a, (first, second)),
            (self.base_b, self.version_b, (third, fourth)),
        ]


def docker(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", *arguments], capture_output=True, text=True, encoding="utf-8", check=False
    )


def new_knowledge_base(name: str) -> KnowledgeBase:
    return KnowledgeBase(
        id=new_id(),
        name=name,
        description="",
        embedding_endpoint="http://embedding:80",
        embedding_model="BAAI/bge-m3",
        embedding_dimensions=DIMENSIONS,
        reranker_endpoint=None,
        reranker_model=None,
        chunking=CHUNKING,
        current_index_version_id=None,
        is_default=False,
        min_score=None,
    )


def new_version(base: KnowledgeBase) -> IndexVersion:
    elements = compute_index_elements(base.embedding_model, base.embedding_dimensions, CHUNKING)
    return IndexVersion(
        id=new_id(),
        knowledge_base_id=base.id,
        schema_version=elements.schema_version,
        embedding_endpoint=base.embedding_endpoint,
        embedding_model=elements.embedding_model,
        embedding_dimensions=elements.embedding_dimensions,
        chunking=CHUNKING,
        chunking_hash=elements.chunking_hash,
        tokenizer_version=elements.tokenizer_version,
        status=IndexVersionStatus.CURRENT,
        created_at=datetime.now(UTC),
        retired_at=None,
    )


async def add_records(url: str, seeded: Seeded) -> None:
    engine = create_engine(url)
    try:
        async with PostgresUnitOfWork(engine).begin() as transaction:
            for group in seeded.groups:
                await transaction.catalog.add_group(group)
            for base, version, groups in seeded.members():
                await transaction.catalog.add_knowledge_base(base)
                for group in groups:
                    await transaction.catalog.add_group_to_knowledge_base(base.id, group.id)
                await transaction.catalog.add_index_version(version)
                await transaction.catalog.switch_current_version(base.id, version.id)
    finally:
        await engine.dispose()


async def build_version_index(url: str, version: IndexVersion) -> float:
    engine = create_engine(url)
    try:
        async with PostgresUnitOfWork(engine).begin() as transaction:
            started = time.perf_counter()
            await transaction.index.create_version_index(version)
            return time.perf_counter() - started
    finally:
        await engine.dispose()


async def add_empty_knowledge_base(url: str) -> tuple[float, float]:
    """새 지식베이스와 그 첫 현재 판을 한 작업 단위에서 세운다. 색인 만들기와 전체에 걸린 시간을
    낸다."""
    base = new_knowledge_base("probe-new")
    version = new_version(base)
    engine = create_engine(url)
    try:
        started = time.perf_counter()
        async with PostgresUnitOfWork(engine).begin() as transaction:
            await transaction.catalog.add_knowledge_base(base)
            await transaction.catalog.add_index_version(version)
            index_started = time.perf_counter()
            await transaction.index.create_version_index(version)
            index_elapsed = time.perf_counter() - index_started
            await transaction.catalog.switch_current_version(base.id, version.id)
        return index_elapsed, time.perf_counter() - started
    finally:
        await engine.dispose()


async def reindex(url: str, name: str) -> tuple[UUID, int, float]:
    engine = create_engine(url)
    try:
        started = time.perf_counter()
        result = await start_reindex(
            PostgresUnitOfWork(engine),
            PostgresIndexMaintenance(engine),
            compute_index_elements,
            name,
            request_id=new_id(),
            now=datetime.now(UTC),
        )
        return result.index_version_id, result.jobs_enqueued, time.perf_counter() - started
    finally:
        await engine.dispose()


@dataclass(frozen=True, slots=True)
class BatchCleanup:
    drop_seconds: float
    batches: int
    deleted: int
    delete_seconds: float
    slowest_batch_seconds: float


async def clean_in_batches(url: str, version_id: UUID) -> BatchCleanup:
    engine = create_engine(url)
    try:
        maintenance = PostgresIndexMaintenance(engine)
        started = time.perf_counter()
        await maintenance.drop_version_index(version_id)
        drop_seconds = time.perf_counter() - started
        batches = deleted = 0
        slowest = 0.0
        started = time.perf_counter()
        while True:
            batch_started = time.perf_counter()
            count = await maintenance.delete_version_chunks(version_id, CLEAN_BATCH_CHUNKS)
            if count == 0:
                break
            batches += 1
            deleted += count
            slowest = max(slowest, time.perf_counter() - batch_started)
        return BatchCleanup(drop_seconds, batches, deleted, time.perf_counter() - started, slowest)
    finally:
        await engine.dispose()


def timed_statement(
    log: Log,
    cursor: psycopg.Cursor[tuple[object, ...]],
    label: str,
    statement: str | sql.Composed,
    parameters: dict[str, object] | None = None,
) -> None:
    started = time.perf_counter()
    cursor.execute(statement, parameters)
    elapsed = time.perf_counter() - started
    log.line(f"  {label}: {elapsed:.3f}초, 행 {cursor.rowcount}")


def timed_commit(log: Log, connection: psycopg.Connection[tuple[object, ...]]) -> None:
    started = time.perf_counter()
    connection.commit()
    log.line(f"  커밋: {time.perf_counter() - started:.3f}초")


def explain(
    log: Log,
    cursor: psycopg.Cursor[tuple[object, ...]],
    statement: str,
    parameters: dict[str, object],
) -> None:
    for (plan_line,) in cursor.execute("EXPLAIN (COSTS OFF) " + statement, parameters):
        log.line(f"    계획| {plan_line}")


def read_chunks_from_another_connection(url: str) -> str:
    """다른 접속이 조각 표를 읽을 수 있는지 본다. 잠금을 `LOCK_WAIT`까지만 기다린다."""
    with psycopg.connect(url, autocommit=True) as other:
        other.execute(sql.SQL("SET lock_timeout = {}").format(sql.Literal(LOCK_WAIT)))
        try:
            other.execute("SELECT 1 FROM chunks LIMIT 1")
        except psycopg.errors.LockNotAvailable:
            return f"잠금을 {LOCK_WAIT} 기다리다 끊겼다(LockNotAvailable)"
        return "바로 읽었다"


def insert_documents(
    cursor: psycopg.Cursor[tuple[object, ...]],
    source_id: UUID,
    groups: list[UUID],
    prefix: str,
    count: int,
    deleted_at: datetime | None,
) -> None:
    cursor.execute(
        "INSERT INTO documents (id, source_id, key, group_id, title, mime, size_bytes,"
        " content_hash, updated_at, status, generation, created_at, modified_at, deleted_at)"
        " SELECT uuidv7(), %(source)s, %(prefix)s || i, (%(groups)s::uuid[])[1 + (i %% 4)],"
        " '문서 ' || i, 'text/plain', 1000, md5(%(prefix)s || i), now(), 'parsed', 1, now(),"
        " now(), %(deleted_at)s::timestamptz FROM generate_series(1, %(count)s) AS i",
        {
            "source": source_id,
            "prefix": prefix,
            "groups": groups,
            "count": count,
            "deleted_at": deleted_at,
        },
    )


def seed(log: Log, url: str, scale: Scale) -> Seeded:
    log.line("-- 1. 씨 뿌리기 --")
    base_a, base_b = new_knowledge_base("probe-a"), new_knowledge_base("probe-b")
    first, second, third, fourth = (Group(new_id(), f"probe-group-{n}", "") for n in range(1, 5))
    seeded = Seeded(
        (first, second, third, fourth), base_a, new_version(base_a), base_b, new_version(base_b)
    )
    run_in_selector_loop(add_records(url, seeded))
    group_ids = [group.id for group in seeded.groups]
    with psycopg.connect(url, autocommit=True) as connection, connection.cursor() as cursor:
        source_id = new_id()
        cursor.execute(
            "INSERT INTO sources (id, name, kind) VALUES (%s, 'probe', 'push')", [source_id]
        )
        insert_documents(cursor, source_id, group_ids, "live-", scale.documents, None)
        insert_documents(
            cursor, source_id, group_ids, "gone-", scale.deleted_documents, datetime.now(UTC)
        )
        for _base, version, groups in seeded.members():
            parameters: dict[str, object] = {
                "version": version.id,
                "per": scale.chunks_per_document,
                "location": LOCATION,
                "groups": [group.id for group in groups],
            }
            timed_statement(
                log,
                cursor,
                "조각 넣기(살아 있는 문서)",
                f"INSERT INTO chunks ({CHUNK_COLUMNS}) {CHUNK_SELECT} AND d.deleted_at IS NULL",
                parameters,
            )
            timed_statement(
                log,
                cursor,
                "삭제 보관함 조각 넣기(임시 삭제 문서)",
                f"INSERT INTO archived_chunks ({CHUNK_COLUMNS}, archived_at)"
                f" {CHUNK_SELECT.replace(' FROM documents d', ', now() FROM documents d', 1)}"
                " AND d.deleted_at IS NOT NULL",
                parameters,
            )
            timed_statement(
                log,
                cursor,
                "색인 상태 넣기",
                "INSERT INTO document_index_states (document_id, index_version_id, status,"
                " chunk_count, built_content_hash, updated_at)"
                " SELECT d.id, %(version)s, 'indexed', %(per)s, d.content_hash, now()"
                " FROM documents d WHERE d.group_id = ANY(%(groups)s) AND d.deleted_at IS NULL",
                parameters,
            )
    for _base, version, _groups in seeded.members():
        elapsed = run_in_selector_loop(build_version_index(url, version))
        log.line(f"  HNSW 부분 색인 만들기(제품 어댑터, 조각이 든 판): {elapsed:.3f}초")
    with psycopg.connect(url, autocommit=True) as connection:
        for table in ("documents", "document_index_states", "chunks", "archived_chunks"):
            connection.execute(sql.SQL("VACUUM (ANALYZE) {}").format(sql.Identifier(table)))
    return seeded


def report_sizes(log: Log, url: str) -> None:
    with psycopg.connect(url, autocommit=True) as connection:
        for table in ("documents", "document_index_states", "chunks", "archived_chunks", "jobs"):
            row = connection.execute(
                sql.SQL(
                    "SELECT (SELECT count(*) FROM {table}), pg_relation_size({name}),"
                    " pg_total_relation_size({name})"
                ).format(table=sql.Identifier(table), name=sql.Literal(table))
            ).fetchone()
            log.line(
                f"  표 {table}: 행 {row[0]}, 본표 {row[1]}바이트, 색인과 TOAST 포함 {row[2]}바이트"
            )


def measure_empty_knowledge_base(log: Log, url: str) -> None:
    log.line("-- 2. 새 지식베이스의 첫 색인 판 세우기(제품 어댑터) --")
    index_elapsed, total = run_in_selector_loop(add_empty_knowledge_base(url))
    log.line(f"  조각이 없는 새 판의 HNSW 부분 색인 만들기: {index_elapsed:.3f}초")
    log.line(f"  작업 단위 전체(지식베이스 행, 판 행, 색인, 전환, 커밋): {total:.3f}초")


def measure_reindex_start(log: Log, url: str, seeded: Seeded) -> None:
    log.line("-- 3. 재색인 시작(제품의 start_reindex, probe-a) --")
    version_id, enqueued, elapsed = run_in_selector_loop(reindex(url, seeded.base_a.name))
    log.line(f"  start_reindex 전체: {elapsed:.3f}초, 넣은 작업 {enqueued}건")
    with psycopg.connect(url, autocommit=True) as connection:
        pending = connection.execute(
            "SELECT count(*) FROM document_index_states WHERE index_version_id = %s"
            " AND status = 'pending'",
            [version_id],
        ).fetchone()
        jobs = connection.execute("SELECT count(*) FROM jobs WHERE status = 'queued'").fetchone()
    log.line(f"  새 판의 pending 행 {pending[0]}, 대기 작업 행 {jobs[0]}")


def measure_empty_group_delete(log: Log, url: str) -> None:
    log.line("-- 4. 빈 그룹 삭제(SQL) --")
    group_id = new_id()
    with psycopg.connect(url) as connection, connection.cursor() as cursor:
        cursor.execute("INSERT INTO groups (id, name) VALUES (%s, 'probe-empty-group')", [group_id])
        connection.commit()
        started = time.perf_counter()
        plan = cursor.execute(
            "EXPLAIN (ANALYZE, COSTS OFF) DELETE FROM groups WHERE id = %s", [group_id]
        ).fetchall()
        elapsed = time.perf_counter() - started
        for (plan_line,) in plan:
            log.line(f"    계획| {plan_line}")
        log.line(f"  DELETE FROM groups(외래 키 검사 포함): {elapsed:.3f}초")
        timed_commit(log, connection)


def measure_group_removal(log: Log, url: str, seeded: Seeded) -> None:
    log.line("-- 5. 지식베이스에서 그룹 빼기(SQL, 트랜잭션 하나, probe-a에서 그룹 1) --")
    with psycopg.connect(url) as connection, connection.cursor() as cursor:
        live = [
            row[0]
            for row in cursor.execute(
                "SELECT id FROM index_versions WHERE knowledge_base_id = %s"
                " AND status IN ('building', 'current')",
                [seeded.base_a.id],
            )
        ]
        log.line(f"  살아 있는 판 {len(live)}개(현재 판과 3에서 생긴 건설 중인 판)")
        parameters: dict[str, object] = {
            "base": seeded.base_a.id,
            "group": seeded.groups[0].id,
            "live": live,
        }
        connection.commit()
        delete_chunks = (
            "DELETE FROM chunks WHERE index_version_id = ANY(%(live)s) AND group_id = %(group)s"
        )
        delete_states = (
            "DELETE FROM document_index_states s USING documents d WHERE s.document_id = d.id"
            " AND d.group_id = %(group)s AND s.index_version_id = ANY(%(live)s)"
        )
        explain(log, cursor, delete_chunks, parameters)
        explain(log, cursor, delete_states, parameters)
        connection.commit()
        started = time.perf_counter()
        timed_statement(
            log,
            cursor,
            "지식베이스 행 잠그기",
            "SELECT id FROM knowledge_bases WHERE id = %(base)s FOR UPDATE",
            parameters,
        )
        timed_statement(log, cursor, "조각 지우기", delete_chunks, parameters)
        timed_statement(log, cursor, "색인 상태 지우기", delete_states, parameters)
        timed_statement(
            log,
            cursor,
            "소속 행 지우기",
            "DELETE FROM knowledge_base_groups WHERE knowledge_base_id = %(base)s"
            " AND group_id = %(group)s",
            parameters,
        )
        timed_commit(log, connection)
        log.line(f"  트랜잭션 전체: {time.perf_counter() - started:.3f}초")


def measure_delete_in_one_transaction(log: Log, url: str, seeded: Seeded) -> None:
    log.line("-- 6. 지식베이스 삭제를 트랜잭션 하나로(SQL, probe-a) --")
    with psycopg.connect(url) as connection, connection.cursor() as cursor:
        versions = [
            row[0]
            for row in cursor.execute(
                "SELECT id FROM index_versions WHERE knowledge_base_id = %s", [seeded.base_a.id]
            )
        ]
        parameters: dict[str, object] = {"base": seeded.base_a.id, "versions": versions}
        delete_chunks = "DELETE FROM chunks WHERE index_version_id = ANY(%(versions)s)"
        delete_archived = "DELETE FROM archived_chunks WHERE index_version_id = ANY(%(versions)s)"
        delete_states = (
            "DELETE FROM document_index_states WHERE index_version_id = ANY(%(versions)s)"
        )
        explain(log, cursor, delete_chunks, parameters)
        explain(log, cursor, delete_archived, parameters)
        explain(log, cursor, delete_states, parameters)
        connection.commit()
        started = time.perf_counter()
        timed_statement(
            log,
            cursor,
            "지식베이스 행 잠그기",
            "SELECT id FROM knowledge_bases WHERE id = %(base)s FOR UPDATE",
            parameters,
        )
        timed_statement(log, cursor, "조각 지우기", delete_chunks, parameters)
        timed_statement(log, cursor, "삭제 보관함 조각 지우기", delete_archived, parameters)
        timed_statement(log, cursor, "색인 상태 지우기", delete_states, parameters)
        timed_statement(
            log,
            cursor,
            "현재 판 참조 비우기",
            "UPDATE knowledge_bases SET current_index_version_id = NULL WHERE id = %(base)s",
            parameters,
        )
        timed_statement(
            log,
            cursor,
            "색인 판 행 지우기(외래 키 검사 포함)",
            "DELETE FROM index_versions WHERE knowledge_base_id = %(base)s",
            parameters,
        )
        timed_statement(
            log,
            cursor,
            "소속 행 지우기",
            "DELETE FROM knowledge_base_groups WHERE knowledge_base_id = %(base)s",
            parameters,
        )
        timed_statement(
            log,
            cursor,
            "지식베이스 행 지우기",
            "DELETE FROM knowledge_bases WHERE id = %(base)s",
            parameters,
        )
        log.line(
            "  색인을 지우기 전, 다른 접속의 조각 표 읽기: "
            + read_chunks_from_another_connection(url)
        )
        for version_id in versions:
            timed_statement(
                log,
                cursor,
                "HNSW 부분 색인 지우기(트랜잭션 안의 DROP INDEX)",
                sql.SQL("DROP INDEX IF EXISTS {}").format(
                    sql.Identifier(version_index_name(version_id))
                ),
            )
        log.line(
            "  색인을 지운 뒤 커밋 전, 다른 접속의 조각 표 읽기: "
            + read_chunks_from_another_connection(url)
        )
        timed_commit(log, connection)
        log.line(
            f"  트랜잭션 전체(다른 접속의 읽기 확인 포함): {time.perf_counter() - started:.3f}초"
        )


def measure_delete_in_batches(log: Log, url: str, seeded: Seeded) -> None:
    log.line("-- 7. 지식베이스 삭제를 묶음으로(probe-b) --")
    result = run_in_selector_loop(clean_in_batches(url, seeded.version_b.id))
    log.line(
        "  HNSW 부분 색인 지우기(제품 어댑터, DROP INDEX CONCURRENTLY):"
        f" {result.drop_seconds:.3f}초"
    )
    log.line(
        f"  조각 지우기(제품 어댑터, 묶음 {CLEAN_BATCH_CHUNKS}개씩): 묶음 {result.batches}번,"
        f" 조각 {result.deleted}개, 모두 {result.delete_seconds:.3f}초,"
        f" 가장 오래 걸린 묶음 {result.slowest_batch_seconds:.3f}초"
    )
    parameters: dict[str, object] = {"base": seeded.base_b.id, "version": seeded.version_b.id}
    with psycopg.connect(url) as connection, connection.cursor() as cursor:
        started = time.perf_counter()
        timed_statement(
            log,
            cursor,
            "삭제 보관함 조각 지우기",
            "DELETE FROM archived_chunks WHERE index_version_id = %(version)s",
            parameters,
        )
        timed_statement(
            log,
            cursor,
            "색인 상태 지우기",
            "DELETE FROM document_index_states WHERE index_version_id = %(version)s",
            parameters,
        )
        timed_statement(
            log,
            cursor,
            "현재 판 참조 비우기",
            "UPDATE knowledge_bases SET current_index_version_id = NULL WHERE id = %(base)s",
            parameters,
        )
        timed_statement(
            log,
            cursor,
            "색인 판 행 지우기(외래 키 검사 포함)",
            "DELETE FROM index_versions WHERE knowledge_base_id = %(base)s",
            parameters,
        )
        timed_statement(
            log,
            cursor,
            "소속 행 지우기",
            "DELETE FROM knowledge_base_groups WHERE knowledge_base_id = %(base)s",
            parameters,
        )
        timed_statement(
            log,
            cursor,
            "지식베이스 행 지우기",
            "DELETE FROM knowledge_bases WHERE id = %(base)s",
            parameters,
        )
        timed_commit(log, connection)
        log.line(f"  남은 행을 지운 트랜잭션 전체: {time.perf_counter() - started:.3f}초")


def run_scale(log: Log, url: str, scale: Scale) -> None:
    chunks = scale.documents * scale.chunks_per_document
    log.line()
    log.line(
        f"== 규모: 살아 있는 문서 {scale.documents}건 x 문서마다 조각 {scale.chunks_per_document}개"
        f" = 조각 {chunks}개(지식베이스 둘이 절반씩), 임시 삭제 문서 {scale.deleted_documents}건 =="
    )
    upgrade_to_head(url)
    seeded = seed(log, url, scale)
    report_sizes(log, url)
    measure_empty_knowledge_base(log, url)
    measure_reindex_start(log, url, seeded)
    measure_empty_group_delete(log, url)
    measure_group_removal(log, url, seeded)
    measure_delete_in_one_transaction(log, url, seeded)
    measure_delete_in_batches(log, url, seeded)
    report_sizes(log, url)


def wait_until_ready(url: str) -> None:
    deadline = time.monotonic() + 120
    while True:
        try:
            with psycopg.connect(url, connect_timeout=3) as connection:
                connection.execute("SELECT 1")
        except psycopg.OperationalError:
            if time.monotonic() > deadline:
                raise
            time.sleep(1)
        else:
            return


def report_environment(log: Log, container: str, url: str) -> None:
    log.line("== 0. 환경 ==")
    log.line(f"  잰 때: {datetime.now(UTC).isoformat(timespec='seconds')}")
    version = docker("version", "--format", "{{.Client.Version}} {{.Server.Version}}")
    log.line(f"  Docker 클라이언트와 엔진: {version.stdout.strip()}")
    image = docker("image", "inspect", IMAGE, "--format", "{{.Id}}")
    log.line(f"  이미지: {IMAGE} {image.stdout.strip()}")
    mounts = docker(
        "inspect", container, "--format", "{{range .Mounts}}{{.Type}} {{.Destination}};{{end}}"
    )
    log.line(f"  컨테이너의 마운트: {mounts.stdout.strip()}")
    commit = subprocess.run(
        ["git", "-c", "core.longpaths=true", "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
        cwd=HERE,
    )
    log.line(f"  저장소 커밋: {commit.stdout.strip()}")
    log.line(f"  스키마의 판(alembic head): {head_revision()}")
    with psycopg.connect(url, autocommit=True) as connection:
        log.line(f"  {connection.execute('SELECT version()').fetchone()[0]}")
        for name in (
            "shared_buffers",
            "maintenance_work_mem",
            "max_wal_size",
            "synchronous_commit",
            "fsync",
            "max_parallel_maintenance_workers",
        ):
            value = connection.execute(sql.SQL("SHOW {}").format(sql.Identifier(name))).fetchone()
            log.line(f"  {name} = {value[0]}")
    log.line(
        f"  색인을 짓는 동안의 maintenance_work_mem(데이터베이스마다 따로 준 값) = {BUILD_MEMORY}"
    )


def measure(log: Log, container: str, port: int, password: str, scales: list[Scale]) -> None:
    started = docker(
        "run",
        "-d",
        "--name",
        container,
        "--shm-size",
        "2g",
        "-e",
        "POSTGRES_USER=probe",
        "-e",
        f"POSTGRES_PASSWORD={password}",
        "-e",
        "POSTGRES_DB=postgres",
        "-p",
        f"127.0.0.1:{port}:5432",
        IMAGE,
    )
    if started.returncode != 0:
        raise SystemExit(f"컨테이너를 띄우지 못했다: {started.stderr.strip()}")
    base_url = f"postgresql://probe:{password}@127.0.0.1:{port}"
    wait_until_ready(base_url + "/postgres")
    report_environment(log, container, base_url + "/postgres")
    for number, scale in enumerate(scales, start=1):
        database = f"probe_{number}"
        with psycopg.connect(base_url + "/postgres", autocommit=True) as connection:
            connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
            connection.execute(
                sql.SQL("ALTER DATABASE {} SET maintenance_work_mem = {}").format(
                    sql.Identifier(database), sql.Literal(BUILD_MEMORY)
                )
            )
        run_scale(log, f"{base_url}/{database}", scale)
        with psycopg.connect(base_url + "/postgres", autocommit=True) as connection:
            connection.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(database)))


def parse_scales(text: str) -> list[Scale]:
    scales: list[Scale] = []
    for part in text.split(","):
        documents, chunks_per_document = part.split("x")
        scales.append(Scale(int(documents), int(chunks_per_document)))
    return scales


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scales", default="2000x10,10000x10,20000x10")
    parser.add_argument("--port", type=int, default=55441)
    parser.add_argument("--out", type=Path, default=HERE / "run_out.txt")
    arguments = parser.parse_args()
    container = f"rag-groupkb-probe-{secrets.token_hex(4)}"
    password = secrets.token_hex(16)
    with arguments.out.open("w", encoding="utf-8", newline="\n") as handle:
        log = Log(handle)
        try:
            measure(log, container, arguments.port, password, parse_scales(arguments.scales))
        finally:
            removed = docker("rm", "-f", "-v", container)
            log.line()
            log.line(f"== 치우기: docker rm -f -v {container} 종료 코드 {removed.returncode} ==")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
