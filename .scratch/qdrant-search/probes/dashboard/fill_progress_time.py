"""문서 10,000건(조각 100,000개)에서 대시보드가 검색 사본을 채우는 진행을 세는 시간을 잰다
(qdrant-search 티켓 20).

제품의 유스케이스(`read_dashboard`)를 그대로 부른다. 서버의 HTTP, 응답을 JSON으로 바꾸는 시간,
Qdrant에 상태를 묻는 시간(대시보드가 이 일과 나란히 돈다)은 들지 않는다. 저장소 뿌리에서 돈다.

    docker compose -f compose.test.yml up -d --wait
    RAG_TEST_DATABASE_URL=postgresql://rag_test:rag_test@127.0.0.1:55432/rag_test \
        uv run python .scratch/qdrant-search/probes/dashboard/fill_progress_time.py

데이터베이스 하나를 새로 만들어 채우고 끝나면 지운다. 문서 10,000건은 지식베이스 하나가 든 그룹
하나에 담고, 문서마다 조각 10개다. 조각의 벡터는 제품과 같은 1,024차원의 수를 지어 넣어 조각 표의
행 크기를 흉내 낸다. 색인 버전의 벡터 색인은 만들지 않는다(세는 일이 읽지 않는다). 사본의 상태 줄과
반영 대기 표시를 바꿔 세 경우를 잰다.

- 다 채움: 사본이 다 채워져 조각을 세지 않는다(평소).
- 절반 남음: 채우기가 남긴 표시가 문서의 절반에 있다. 조각을 모두 세고 남은 것을 가른다.
- 모두 남음: 모든 문서에 표시가 있다(Qdrant의 자료를 막 잃은 때).

`fill_chunks 세기만`은 같은 데이터베이스에서 `count_fill_chunks`만 따로 부른 시간이고, 진행을
세는 데 새로 더한 일이다. `색인된 문서 세기`는 대시보드가 전부터 하던 일 가운데 `indexed` 문서를
세는 `count_documents`만 따로 부른 시간이다. 표시가 있으면 이 질의가 느려져 함께 잰다.
"""

import os
import platform
import statistics
import sys
import time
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
from rag_engine.domain.entities import (  # noqa: E402
    Group,
    IndexVersion,
    IndexVersionStatus,
    OverallStatus,
)
from rag_engine.domain.ports import DocumentQuery  # noqa: E402
from rag_engine.domain.search_copy import SEARCH_COPY_FORMAT_VERSION  # noqa: E402

DOCUMENTS = 10_000
CHUNKS_PER_DOCUMENT = 10
DIMENSIONS = 1024
ROUNDS = 11

_INDEXED = DocumentQuery(
    state=None,
    group_id=None,
    key=None,
    limit=0,
    after=None,
    overall_statuses=(OverallStatus.INDEXED,),
)

_DOCUMENTS_SQL = """
INSERT INTO documents (id, source_id, key, group_id, title, mime, size_bytes, content_hash,
    updated_at, status, generation, created_at, modified_at)
SELECT uuidv7(), %(source)s, 'doc-' || n, %(group)s, '문서 ' || n, 'application/pdf', 1000,
    md5(n::text), now(), 'parsed', 1, now(), now()
FROM generate_series(1, %(count)s) AS n
"""

_STATES_SQL = """
INSERT INTO document_index_states (document_id, index_version_id, status, chunk_count,
    built_content_hash, updated_at)
SELECT d.id, %(version)s, 'indexed', %(chunks)s, d.content_hash, now()
FROM documents d
"""

# 벡터는 지어낸 수 100벌을 돌려 쓴다. 벡터마다 새로 지으면 채우는 데만 오래 걸리고, 세는 일은 벡터를
# 읽지 않는다.
_CHUNKS_SQL = """
WITH vectors AS (
    SELECT n, (SELECT array_agg(random())::real[]::vector FROM generate_series(1, %(dims)s)
               WHERE n IS NOT NULL) AS embedding
    FROM generate_series(0, 99) AS n
)
INSERT INTO chunks (id, document_id, index_version_id, ordinal, text, token_count, location,
    embedding, keywords, source_content_hash, group_id, updated_at, old_settings)
SELECT uuidv7(), s.document_id, s.index_version_id, ordinal, repeat('조각의 글이다. ', 40), 100,
    '{}', v.embedding, to_tsvector('simple', '조각의 글'), d.content_hash, d.group_id, now(), false
FROM document_index_states s
JOIN documents d ON d.id = s.document_id
CROSS JOIN generate_series(0, %(chunks)s - 1) AS ordinal
JOIN vectors v ON v.n = ordinal * 10 + abs(hashtext(d.key)) %% 10
WHERE s.index_version_id = %(version)s
"""

_COPY_SQL = """
INSERT INTO search_copies (index_version_id, copy_id, format_version, fill_started_at,
    collection_created_at)
VALUES (%(version)s, uuidv7(), %(format)s, now(), now())
"""

# 채우기가 남긴 표시를 문서의 앞 몫(`every`번째마다 하나)에 놓는다.
_MARKS_SQL = """
INSERT INTO search_copy_marks (document_id, index_version_id, left_by_filling,
    left_by_chunk_change, first_marked_at)
SELECT s.document_id, s.index_version_id, true, false, now()
FROM document_index_states s JOIN documents d ON d.id = s.document_id
WHERE s.index_version_id = %(version)s AND split_part(d.key, '-', 2)::int %% %(every)s = 0
"""


async def _seed_catalog(url: str) -> tuple[str, Group, IndexVersion]:
    engine = create_engine(url)
    try:
        unit_of_work = PostgresUnitOfWork(engine)
        source, group = await seed_source_and_group(unit_of_work, "g1")
        knowledge_base = replace(make_knowledge_base("k1"), embedding_dimensions=DIMENSIONS)
        version = replace(
            make_index_version(knowledge_base, IndexVersionStatus.CURRENT),
            embedding_dimensions=DIMENSIONS,
        )
        async with unit_of_work.begin() as transaction:
            await transaction.catalog.add_knowledge_base(knowledge_base)
            await transaction.catalog.add_group_to_knowledge_base(knowledge_base.id, group.id)
            await transaction.catalog.add_index_version(version)
            await transaction.catalog.switch_current_version(knowledge_base.id, version.id)
        return str(source.id), group, version
    finally:
        await engine.dispose()


def _fill(url: str, source_id: str, group: Group, version: IndexVersion) -> None:
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute(
            _DOCUMENTS_SQL, {"source": source_id, "group": group.id, "count": DOCUMENTS}
        )
        values = {"version": version.id, "chunks": CHUNKS_PER_DOCUMENT, "dims": DIMENSIONS}
        connection.execute(_STATES_SQL, values)
        connection.execute(_CHUNKS_SQL, values)
        connection.execute(_COPY_SQL, {"version": version.id, "format": SEARCH_COPY_FORMAT_VERSION})
        # 표의 통계가 없으면 문서 수를 세는 질의가 느린 계획을 고른다.
        connection.execute("VACUUM ANALYZE")
        for table in ("documents", "document_index_states", "chunks"):
            row = connection.execute(
                sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))
            ).fetchone()
            print(f"{table}: {None if row is None else row[0]}줄")


def _set_state(url: str, version: IndexVersion, every: int | None) -> None:
    """`every`가 None이면 다 채운 사본이고, 1이면 문서 모두에, 2면 절반에 표시가 남은 사본이다."""
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute("DELETE FROM search_copy_marks")
        if every is None:
            connection.execute("UPDATE search_copies SET filled_at = now()")
        else:
            connection.execute("UPDATE search_copies SET filled_at = NULL")
            connection.execute(_MARKS_SQL, {"version": version.id, "every": every})
        connection.execute("VACUUM ANALYZE search_copy_marks")
        connection.execute("VACUUM ANALYZE chunks")
        connection.execute("VACUUM ANALYZE search_copies")


async def _measure(url: str, label: str, version: IndexVersion) -> None:
    engine = create_engine(url)
    try:
        unit_of_work = PostgresUnitOfWork(engine)
        timings = PostgresSearchTimingStore(engine)
        whole: list[float] = []
        counting: list[float] = []
        indexed: list[float] = []
        preparing: tuple[tuple[int, int], ...] = ()
        # 첫 번은 연결을 여는 시간이 들어 버린다.
        for round_number in range(ROUNDS + 1):
            started = time.perf_counter()
            report = await read_dashboard(unit_of_work, timings, datetime.now(UTC))
            elapsed = (time.perf_counter() - started) * 1000
            async with unit_of_work.begin() as transaction:
                started = time.perf_counter()
                await transaction.index.count_fill_chunks([version.id])
                only = (time.perf_counter() - started) * 1000
                started = time.perf_counter()
                await transaction.documents.count_documents(_INDEXED)
                documents = (time.perf_counter() - started) * 1000
            preparing = tuple(
                (item.progress.filled_chunks, item.progress.total_chunks)
                for item in report.preparing
            )
            if round_number:
                whole.append(elapsed)
                counting.append(only)
                indexed.append(documents)
        for name, times in (
            ("대시보드 전체", whole),
            ("fill_chunks 세기만", counting),
            ("색인된 문서 세기", indexed),
        ):
            print(
                f"{label} {name}: 가운데값 {statistics.median(times):.0f}ms"
                f" (가장 짧음 {min(times):.0f}ms, 가장 김 {max(times):.0f}ms), {ROUNDS}번"
            )
        print(f"{label} 응답의 (채운 조각, 전체 조각): {preparing}")
    finally:
        await engine.dispose()


async def _server_version(url: str) -> str:
    engine = create_engine(url)
    try:
        async with engine.connect() as connection:
            return str(await connection.scalar(sa.text("SHOW server_version")))
    finally:
        await engine.dispose()


def main() -> None:
    admin_url = os.environ["RAG_TEST_DATABASE_URL"]
    base = admin_url.rsplit("/", 1)[0]
    name = f"rag_probe_{uuid4().hex}"
    with psycopg.connect(admin_url, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        url = f"{base}/{name}"
        print(f"{platform.system()} {platform.release()}, {os.cpu_count()}코어")
        upgrade_to_head(url)
        print(f"PostgreSQL {run_in_selector_loop(_server_version(url))}")
        source_id, group, version = run_in_selector_loop(_seed_catalog(url))
        _fill(url, source_id, group, version)
        for label, every in (("다 채움", None), ("절반 남음", 2), ("모두 남음", 1)):
            _set_state(url, version, every)
            run_in_selector_loop(_measure(url, label, version))
    finally:
        with psycopg.connect(admin_url, autocommit=True) as admin:
            admin.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
            )


if __name__ == "__main__":
    main()
