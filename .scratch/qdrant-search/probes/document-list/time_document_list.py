"""문서 10,000건에서 문서 목록 한 쪽(50건)을 읽는 시간을 잰다(qdrant-search 티켓 05, 17이 다시
돈다).

제품의 `list_document_reports`를 그대로 부른다. 서버의 `GET /documents`가 부르는 함수라 HTTP와
응답을 JSON으로 바꾸는 시간은 들지 않는다. 저장소 뿌리에서 돈다.

    docker compose -f compose.test.yml up -d --wait
    RAG_TEST_DATABASE_URL=postgresql://rag_test:rag_test@127.0.0.1:55432/rag_test \
        uv run python .scratch/qdrant-search/probes/document-list/time_document_list.py

데이터베이스를 하나 만들어 채우고 끝나면 지운다. 문서 10,000건은 그룹 둘에 나눠 담고(다섯에 하나가
둘째 그룹), 지식베이스 하나가 두 그룹을, 다른 하나가 둘째 그룹을 든다. 문서의 3%는 파일을 읽지 못한
실패, 3%는 대기다. 대기가 아닌 문서는 버전마다 색인 상태를 갖는다. 그 상태는 파일을 읽지 못한
문서와 키의 해시가 10의 배수인 문서에서 실패다. 해시가 20의 배수이면 조각이 없고, 아니면 그 버전에
조각이 10개다(실패한 상태의 조각은 옛 설정의 것이다). 조각이 없는 것은 모두 모델을 바꾼 재색인의
누락으로 적는다. 색인 버전의 벡터 색인은 만들지 않는다(목록이 읽지 않는다).
"""

import os
import platform
import statistics
import sys
import time
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import psycopg
import sqlalchemy as sa
from psycopg import sql

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from tests.records import make_index_version, make_knowledge_base, seed_source_and_group  # noqa: E402

from rag_engine.adapters.postgres.engine import create_engine, run_in_selector_loop  # noqa: E402
from rag_engine.adapters.postgres.migrate import upgrade_to_head  # noqa: E402
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork  # noqa: E402
from rag_engine.app.admin_queries import list_document_reports  # noqa: E402
from rag_engine.domain.entities import (  # noqa: E402
    Group,
    IndexVersion,
    IndexVersionStatus,
    OverallStatus,
)
from rag_engine.domain.identifiers import new_id  # noqa: E402

DOCUMENTS = 10_000
CHUNKS_PER_DOCUMENT = 10
PAGE = 50
ROUNDS = 21

SIX = tuple(status for status in OverallStatus if status is not OverallStatus.DELETED)
FILTERS: tuple[tuple[str, tuple[OverallStatus, ...]], ...] = (
    ("거르지 않음", ()),
    ("모든 상태(여섯)", SIX),
    ("실패만", (OverallStatus.FAILED,)),
    ("성공만", (OverallStatus.INDEXED,)),
)

_DOCUMENTS_SQL = """
INSERT INTO documents (id, source_id, key, group_id, title, mime, size_bytes, content_hash,
    updated_at, status, error_code, generation, created_at, modified_at)
SELECT uuidv7(), %(source)s, 'doc-' || n, CASE WHEN n %% 5 = 0 THEN %(g2)s ELSE %(g1)s END,
    '문서 ' || n, 'application/pdf', 1000, md5(n::text), now(),
    CASE WHEN n %% 100 < 3 THEN 'failed' WHEN n %% 100 < 6 THEN 'received' ELSE 'parsed' END,
    CASE WHEN n %% 100 < 3 THEN 'parse_failed' END, 1, now(), now()
FROM generate_series(1, %(count)s) AS n
"""

# 파싱한 문서와 파일을 읽지 못한 문서의 색인 상태. 키의 해시가 색인 실패(10%)를 고른다.
_STATES_SQL = """
INSERT INTO document_index_states (document_id, index_version_id, status, chunk_count,
    built_content_hash, error_code, updated_at)
SELECT d.id, %(version)s,
    CASE WHEN d.status = 'failed' OR abs(hashtext(d.key)) %% 10 = 0 THEN 'failed'
        ELSE 'indexed' END,
    CASE WHEN abs(hashtext(d.key)) %% 20 = 0 AND (d.status = 'failed'
        OR abs(hashtext(d.key)) %% 10 = 0) THEN 0 ELSE %(chunks)s END,
    d.content_hash,
    CASE WHEN d.status = 'failed' OR abs(hashtext(d.key)) %% 10 = 0
        THEN 'embedding_unavailable' END,
    now()
FROM documents d
WHERE d.status <> 'received' AND d.group_id = ANY(%(groups)s)
"""

_CHUNKS_SQL = """
INSERT INTO chunks (id, document_id, index_version_id, ordinal, text, token_count, location,
    embedding, keywords, source_content_hash, group_id, updated_at, old_settings)
SELECT uuidv7(), s.document_id, s.index_version_id, ordinal, repeat('조각의 글이다. ', 40), 100,
    '{}', '[1,2,3]', to_tsvector('simple', '조각의 글'), d.content_hash, d.group_id, now(),
    s.status = 'failed'
FROM document_index_states s
JOIN documents d ON d.id = s.document_id
CROSS JOIN generate_series(0, %(chunks)s - 1) AS ordinal
WHERE s.index_version_id = %(version)s AND s.chunk_count > 0
"""

_MISSES_SQL = """
INSERT INTO reindex_misses (document_id, index_version_id, content_hash, by_model)
SELECT s.document_id, s.index_version_id, d.content_hash, true
FROM document_index_states s JOIN documents d ON d.id = s.document_id
WHERE s.index_version_id = %(version)s AND s.chunk_count = 0
"""


async def _seed_catalog(
    url: str,
) -> tuple[str, list[Group], list[tuple[IndexVersion, list[Group]]]]:
    engine = create_engine(url)
    try:
        unit_of_work = PostgresUnitOfWork(engine)
        source, first = await seed_source_and_group(unit_of_work, "g1")
        second = Group(new_id(), "g2", "")
        versions: list[tuple[IndexVersion, list[Group]]] = []
        async with unit_of_work.begin() as transaction:
            await transaction.catalog.add_group(second)
            for name, members in (("k1", [first, second]), ("k2", [second])):
                knowledge_base = replace(make_knowledge_base(name), embedding_dimensions=3)
                await transaction.catalog.add_knowledge_base(knowledge_base)
                for group in members:
                    await transaction.catalog.add_group_to_knowledge_base(
                        knowledge_base.id, group.id
                    )
                version = replace(
                    make_index_version(knowledge_base, IndexVersionStatus.CURRENT),
                    embedding_dimensions=3,
                )
                await transaction.catalog.add_index_version(version)
                await transaction.catalog.switch_current_version(knowledge_base.id, version.id)
                versions.append((version, members))
        return str(source.id), [first, second], versions
    finally:
        await engine.dispose()


def _fill(
    url: str,
    source_id: str,
    groups: list[Group],
    versions: list[tuple[IndexVersion, list[Group]]],
) -> None:
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute(
            _DOCUMENTS_SQL,
            {"source": source_id, "g1": groups[0].id, "g2": groups[1].id, "count": DOCUMENTS},
        )
        for version, members in versions:
            values = {
                "version": version.id,
                "chunks": CHUNKS_PER_DOCUMENT,
                "groups": [group.id for group in members],
            }
            connection.execute(_STATES_SQL, values)
            connection.execute(_CHUNKS_SQL, values)
            connection.execute(_MISSES_SQL, values)
        connection.execute("VACUUM ANALYZE")
        for table in ("documents", "document_index_states", "chunks", "reindex_misses"):
            row = connection.execute(
                sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(table))
            ).fetchone()
            print(f"{table}: {None if row is None else row[0]}줄")


async def _measure(url: str) -> None:
    engine = create_engine(url)
    try:
        unit_of_work = PostgresUnitOfWork(engine)
        async with engine.connect() as connection:
            version = await connection.scalar(sa.text("SHOW server_version"))
        print(f"PostgreSQL {version}, 쪽 {PAGE}건, 갈래마다 {ROUNDS}번")
        for label, statuses in FILTERS:
            times: list[float] = []
            total = 0
            # 첫 번은 연결을 여는 시간이 들어 버린다.
            for round_number in range(ROUNDS + 1):
                started = time.perf_counter()
                page = await list_document_reports(
                    unit_of_work,
                    state=None,
                    overall_statuses=statuses,
                    group=None,
                    source=None,
                    key=None,
                    limit=PAGE,
                    after=None,
                )
                if round_number:
                    times.append((time.perf_counter() - started) * 1000)
                total = page.total
            print(
                f"{label}: 가운데값 {statistics.median(times):.0f}ms"
                f" (가장 짧음 {min(times):.0f}ms, 가장 김 {max(times):.0f}ms), 전체 {total}건"
            )
    finally:
        await engine.dispose()


def main() -> None:
    admin_url = os.environ["RAG_TEST_DATABASE_URL"]
    name = f"rag_probe_{uuid4().hex}"
    url = f"{admin_url.rsplit('/', 1)[0]}/{name}"
    with psycopg.connect(admin_url, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        print(f"{platform.system()} {platform.release()}, {os.cpu_count()}코어")
        upgrade_to_head(url)
        source_id, groups, versions = run_in_selector_loop(_seed_catalog(url))
        _fill(url, source_id, groups, versions)
        run_in_selector_loop(_measure(url))
    finally:
        with psycopg.connect(admin_url, autocommit=True) as admin:
            admin.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
            )


if __name__ == "__main__":
    main()
