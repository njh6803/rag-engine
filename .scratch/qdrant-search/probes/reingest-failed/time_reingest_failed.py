"""실패한 문서 10,000건(조각 100,000개)에서 '모두 다시 수집' 요청 하나가 20초에 다시 수집을 거는
문서의 수와, 대시보드가 실패의 수를 세는 시간을 잰다(qdrant-search 티켓 06).

제품의 유스케이스(`reingest_failed_documents`, `read_dashboard`)를 그대로 부른다. 서버의 HTTP와
응답을 JSON으로 바꾸는 시간은 들지 않는다. '따로 센 실패'는 대시보드 응답 안에서 잰 것이 아니라
같은 집계를 다른 작업 단위에서 한 번 더 부른 시간이다. 저장소 뿌리에서 돈다.

    docker compose -f compose.test.yml up -d --wait
    RAG_TEST_DATABASE_URL=postgresql://rag_test:rag_test@127.0.0.1:55432/rag_test \
        uv run python .scratch/qdrant-search/probes/reingest-failed/time_reingest_failed.py

틀이 될 데이터베이스를 한 번 채우고, 다시 수집은 그 틀을 복제한 데이터베이스에서 잰 뒤 지운다. 문서
10,000건은 그룹 둘에 반씩 담고 지식베이스 하나가 두 그룹을 든다. 모든 문서에 실패한 색인 상태를
두고, 그 가운데 절반은 파일도 읽지 못한 실패(문서 상태가 실패)로 둔다. 조각은 모두 100,000개이고
문서마다 10개나 11개다. 다만 키의 해시가 20의 배수인 문서는 조각이 없고 임베딩 모델을 바꾼
재색인의 누락으로 적는다. 색인 버전의 벡터 색인은 만들지 않는다(다시 수집도 대시보드도 읽지
않는다). 작업자는 띄우지 않는다. 다시 수집은 작업 행을 넣기까지다.
"""

import os
import platform
import statistics
import sys
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import psycopg
import sqlalchemy as sa
from psycopg import sql

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from tests.records import make_index_version, make_knowledge_base, seed_source_and_group  # noqa: E402

from rag_engine.adapters.postgres.engine import create_engine, run_in_selector_loop  # noqa: E402
from rag_engine.adapters.postgres.migrate import upgrade_to_head  # noqa: E402
from rag_engine.adapters.postgres.search_timing_store import PostgresSearchTimingStore  # noqa: E402
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork  # noqa: E402
from rag_engine.app.admin_dashboard import read_dashboard  # noqa: E402
from rag_engine.app.reingest_failed_documents import reingest_failed_documents  # noqa: E402
from rag_engine.domain.entities import Group, IndexVersion, IndexVersionStatus  # noqa: E402
from rag_engine.domain.identifiers import new_id  # noqa: E402
from rag_engine.domain.ports import Transaction, UnitOfWork  # noqa: E402

DOCUMENTS = 10_000
CHUNKS = 100_000
CHUNKS_PER_DOCUMENT = 10
TIME_LIMIT = 20.0
BATCH_SIZES = (10, 50, 200, 1000)
REINGEST_ROUNDS = 3
DASHBOARD_ROUNDS = 11

_DOCUMENTS_SQL = """
INSERT INTO documents (id, source_id, key, group_id, title, mime, size_bytes, content_hash,
    updated_at, status, error_code, generation, created_at, modified_at)
SELECT uuidv7(), %(source)s, 'doc-' || n, CASE WHEN n %% 2 = 0 THEN %(g2)s ELSE %(g1)s END,
    '문서 ' || n, 'application/pdf', 1000, md5(n::text), now(),
    CASE WHEN n %% 4 < 2 THEN 'failed' ELSE 'parsed' END,
    CASE WHEN n %% 4 < 2 THEN 'parse_failed' END, 1, now(), now()
FROM generate_series(1, %(count)s) AS n
"""

_STATES_SQL = """
INSERT INTO document_index_states (document_id, index_version_id, status, chunk_count,
    built_content_hash, error_code, updated_at)
SELECT d.id, %(version)s, 'failed',
    CASE WHEN abs(hashtext(d.key)) %% 20 = 0 THEN 0 ELSE %(chunks)s END,
    d.content_hash, 'embedding_unavailable', now()
FROM documents d
"""

_CHUNKS_SQL = """
INSERT INTO chunks (id, document_id, index_version_id, ordinal, text, token_count, location,
    embedding, keywords, source_content_hash, group_id, updated_at, old_settings)
SELECT uuidv7(), s.document_id, s.index_version_id, ordinal, repeat('조각의 글이다. ', 40), 100,
    '{}', '[1,2,3]', to_tsvector('simple', '조각의 글'), d.content_hash, d.group_id, now(), true
FROM document_index_states s
JOIN documents d ON d.id = s.document_id
CROSS JOIN generate_series(0, %(chunks)s - 1) AS ordinal
WHERE s.index_version_id = %(version)s AND s.chunk_count > 0
"""

# 조각이 없는 문서가 있어 모자란 만큼을 조각이 있는 문서에 하나씩 더해 100,000개를 맞춘다.
_TOP_UP_SQL = """
INSERT INTO chunks (id, document_id, index_version_id, ordinal, text, token_count, location,
    embedding, keywords, source_content_hash, group_id, updated_at, old_settings)
SELECT uuidv7(), document_id, index_version_id, %(chunks)s, text, token_count, location,
    embedding, keywords, source_content_hash, group_id, updated_at, old_settings
FROM chunks
WHERE ordinal = 0
ORDER BY document_id
LIMIT %(total)s - (SELECT count(*) FROM chunks)
"""

# 하나씩 더한 조각을 색인 상태의 조각 수에도 적는다. 대시보드는 이 수를 합해 조각 수를 낸다.
_COUNT_SQL = """
UPDATE document_index_states s SET chunk_count = c.chunk_count
FROM (
    SELECT document_id, index_version_id, count(*) AS chunk_count
    FROM chunks GROUP BY document_id, index_version_id
) AS c
WHERE s.document_id = c.document_id AND s.index_version_id = c.index_version_id
"""

_MISSES_SQL = """
INSERT INTO reindex_misses (document_id, index_version_id, content_hash, by_model)
SELECT s.document_id, s.index_version_id, d.content_hash, true
FROM document_index_states s JOIN documents d ON d.id = s.document_id
WHERE s.index_version_id = %(version)s AND s.chunk_count = 0
"""


class _TimedUnitOfWork:
    """작업 단위 하나마다 걸린 시간(커밋까지)을 적는다."""

    def __init__(self, inner: UnitOfWork) -> None:
        self._inner = inner
        self.seconds: list[float] = []

    @asynccontextmanager
    async def begin(self) -> AsyncIterator[Transaction]:
        started = time.perf_counter()
        async with self._inner.begin() as transaction:
            yield transaction
        self.seconds.append(time.perf_counter() - started)


async def _seed_catalog(url: str) -> tuple[str, list[Group], IndexVersion]:
    engine = create_engine(url)
    try:
        unit_of_work = PostgresUnitOfWork(engine)
        source, first = await seed_source_and_group(unit_of_work, "g1")
        second = Group(new_id(), "g2", "")
        knowledge_base = replace(make_knowledge_base("k1"), embedding_dimensions=3)
        version = replace(
            make_index_version(knowledge_base, IndexVersionStatus.CURRENT), embedding_dimensions=3
        )
        async with unit_of_work.begin() as transaction:
            await transaction.catalog.add_group(second)
            await transaction.catalog.add_knowledge_base(knowledge_base)
            for group in (first, second):
                await transaction.catalog.add_group_to_knowledge_base(knowledge_base.id, group.id)
            await transaction.catalog.add_index_version(version)
            await transaction.catalog.switch_current_version(knowledge_base.id, version.id)
        return str(source.id), [first, second], version
    finally:
        await engine.dispose()


def _fill(url: str, source_id: str, groups: list[Group], version: IndexVersion) -> None:
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute(
            _DOCUMENTS_SQL,
            {"source": source_id, "g1": groups[0].id, "g2": groups[1].id, "count": DOCUMENTS},
        )
        values = {"version": version.id, "chunks": CHUNKS_PER_DOCUMENT}
        connection.execute(_STATES_SQL, values)
        connection.execute(_CHUNKS_SQL, values)
        connection.execute(_TOP_UP_SQL, {**values, "total": CHUNKS})
        connection.execute(_COUNT_SQL)
        connection.execute(_MISSES_SQL, values)
        connection.execute("VACUUM ANALYZE")
        for table in ("documents", "document_index_states", "chunks", "reindex_misses"):
            row = connection.execute(
                sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))
            ).fetchone()
            print(f"{table}: {None if row is None else row[0]}줄")
        counted = connection.execute(
            "SELECT sum(chunk_count) FROM document_index_states"
        ).fetchone()
        print(f"색인 상태의 조각 수 합: {None if counted is None else counted[0]}")


async def _measure_dashboard(url: str) -> None:
    engine = create_engine(url)
    try:
        unit_of_work = PostgresUnitOfWork(engine)
        timings = PostgresSearchTimingStore(engine)
        async with engine.connect() as connection:
            print(f"PostgreSQL {await connection.scalar(sa.text('SHOW server_version'))}")
        whole: list[float] = []
        tally: list[float] = []
        failed = 0
        # 첫 번은 연결을 여는 시간이 들어 버린다.
        for round_number in range(DASHBOARD_ROUNDS + 1):
            started = time.perf_counter()
            report = await read_dashboard(unit_of_work, timings, datetime.now(UTC))
            elapsed = (time.perf_counter() - started) * 1000
            async with unit_of_work.begin() as transaction:
                started = time.perf_counter()
                await transaction.index.tally_failed_documents()
                only = (time.perf_counter() - started) * 1000
            if round_number:
                whole.append(elapsed)
                tally.append(only)
            failed = report.documents.failed
        for label, times in (("대시보드 전체", whole), ("따로 센 실패", tally)):
            print(
                f"{label}: 가운데값 {statistics.median(times):.0f}ms"
                f" (가장 짧음 {min(times):.0f}ms, 가장 김 {max(times):.0f}ms),"
                f" {DASHBOARD_ROUNDS}번, 실패 {failed}건"
            )
    finally:
        await engine.dispose()


async def _measure_reingest(url: str, batch_size: int) -> str:
    engine = create_engine(url)
    try:
        unit_of_work = _TimedUnitOfWork(PostgresUnitOfWork(engine))
        started = time.perf_counter()
        result = await reingest_failed_documents(
            unit_of_work,
            request_id=new_id(),
            now=datetime.now(UTC),
            time_limit=TIME_LIMIT,
            batch_size=batch_size,
        )
        elapsed = time.perf_counter() - started
        # 첫 작업 단위는 다시 수집할 문서를 고르는 것이라 묶음의 시간에 넣지 않는다.
        choosing, batches = unit_of_work.seconds[0], unit_of_work.seconds[1:]
        async with engine.connect() as connection:
            jobs = await connection.scalar(sa.text("SELECT count(*) FROM jobs"))
        return (
            f"다시 수집을 건 문서 {result.reingested}건, 남은 문서 {result.remaining}건,"
            f" 작업 {jobs}개, 걸린 시간 {elapsed:.1f}초 (고르기 {choosing * 1000:.0f}ms,"
            f" 묶음 {len(batches)}개, 묶음 가운데값 {statistics.median(batches) * 1000:.0f}ms,"
            f" 가장 긴 묶음 {max(batches) * 1000:.0f}ms)"
        )
    finally:
        await engine.dispose()


def _create(admin_url: str, name: str, template: str | None = None) -> None:
    with psycopg.connect(admin_url, autocommit=True) as admin:
        statement = sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name))
        if template is not None:
            statement += sql.SQL(" TEMPLATE {}").format(sql.Identifier(template))
        admin.execute(statement)


def _drop(admin_url: str, name: str) -> None:
    with psycopg.connect(admin_url, autocommit=True) as admin:
        admin.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
        )


def main() -> None:
    admin_url = os.environ["RAG_TEST_DATABASE_URL"]
    base = admin_url.rsplit("/", 1)[0]
    template = f"rag_probe_{uuid4().hex}"
    _create(admin_url, template)
    try:
        print(f"{platform.system()} {platform.release()}, {os.cpu_count()}코어")
        url = f"{base}/{template}"
        upgrade_to_head(url)
        source_id, groups, version = run_in_selector_loop(_seed_catalog(url))
        _fill(url, source_id, groups, version)
        run_in_selector_loop(_measure_dashboard(url))
        for batch_size in BATCH_SIZES:
            for round_number in range(1, REINGEST_ROUNDS + 1):
                name = f"rag_probe_{uuid4().hex}"
                _create(admin_url, name, template)
                try:
                    line = run_in_selector_loop(_measure_reingest(f"{base}/{name}", batch_size))
                    print(f"묶음 {batch_size}건, {round_number}번째: {line}")
                finally:
                    _drop(admin_url, name)
    finally:
        _drop(admin_url, template)


if __name__ == "__main__":
    main()
