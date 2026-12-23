"""doc-freshness 명세의 프로브. 문서 표와 그룹 표에 칸을 더하기만 하면(조각 표는 그대로 두고)
검색이 조각마다 확인한 날과 확인 주기를 낼 수 있는지, 그 질의와 오래된 문서의 수·목록 질의가 얼마나
걸리는지, 시행일을 적는 일이 조각이 많은 문서에서 얼마나 걸리는지를 실제 스키마 위에서 본다.

    uv run python .scratch/doc-freshness/probes/review-columns/run.py [--documents 100000]
    [--indexed 3000] [--port 25443] [--out <출력 파일>]

하는 일(출력의 머리글 차례)
0. 환경(Docker, 이미지, PostgreSQL의 버전, 스키마의 판, 저장소 커밋)을 찍는다.
1. 씨 뿌리기. 스키마를 `upgrade_to_head`로 올리고 그룹 스물, 지식베이스 하나와 그 현재 판, 원천
   하나를 넣는다. 문서는 `--documents`건(갱신일은 지난 5년에 고르게 흩어진다)이고, 앞의
   `--indexed`건은 조각을 하나씩 든다. 조각이 많은 문서 셋(100, 500, 1,500개)을 더 넣는다. 벡터는
   1024차원 난수이고, 벡터 색인(HNSW)은 조각을 다 넣은 뒤 제품의 `create_version_index`로 만든다.
2. 칸 더하기. 문서 표에 확인한 날과 시행일의 출처, 그룹 표에 확인 주기를 더하는 문장의 시간을 잰다.
   제품의 마이그레이션은 아직 없어 이 스크립트가 SQL로 옮긴 것이다.
3. 검색의 마지막 `SELECT`. 제품의 `search_sql`이 내는 문장과, 그 글에 두 칸(`d.reviewed_at`,
   `g.review_interval_days`)을 끼우고 시행일을 조각의 복사 칸 대신 문서 표에서 읽게 바꾼 문장을
   번갈아 돌려 시간을 재고 계획을 찍는다. 확인한 날, 확인 주기, 시행일을 바꾼 뒤 조각 표를 고치지
   않고도 새 값이 나오는지, 조각 표의 행이 그대로인지도 본다.
4. 오래된 문서의 수와 목록. 오래된 문서가 많을 때와 적을 때, 최근에 들어온 차례와 오래된 차례로
   잰다. 오래됨과 "실패" 상태를 함께 고를 때는 지금 제품의 "실패" 조건(`overall_statuses_condition`)
   하나만 고를 때와 나란히, 데이터베이스의 JIT 컴파일을 켜고 끄며 잰다.
5. 시행일을 적을 때 조각의 복사 칸을 고치는 시간(제품의 `update_chunk_copies`)을 조각 수마다 재고,
   문서 행 하나만 고칠 때와 견준다.
6. 시간 셈. 하루를 24시간으로 셈한 SQL이 데이터베이스의 시간대에 흔들리는지, 경계의 앞뒤, 확인한
   날이 빈 값일 때, 갱신일이 아주 먼 미래일 때를 파이썬의 셈과 나란히 찍는다.

결과는 미리 적은 기대와 견주지 않고 그대로 찍는다. 시간은 이 스크립트가 문장을 보내고 답을 받을
때까지의 벽시계 시간이다.

필요한 것: Docker Engine, 로컬에 있는 이미지 `pgvector/pgvector:0.8.7-pg18-trixie`, 이 저장소의
`uv` 환경. 호스트 포트 하나(기본 25443)를 127.0.0.1에만 연다. 바깥 네트워크를 쓰지 않는다.

만드는 것: 컨테이너 `rag-freshness-probe-<무작위 8자>`와 그 익명 볼륨. 끝나면 `docker rm -f -v`로 그
컨테이너와 볼륨만 지운다. 다른 컨테이너는 건드리지 않는다.
"""

import argparse
import random
import secrets
import statistics
import subprocess
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import IO, Final
from uuid import UUID

import psycopg
import sqlalchemy as sa
from psycopg import sql

from rag_engine.adapters.index_elements import compute_index_elements
from rag_engine.adapters.postgres import tables
from rag_engine.adapters.postgres.engine import create_engine, run_in_selector_loop
from rag_engine.adapters.postgres.migrate import head_revision, upgrade_to_head
from rag_engine.adapters.postgres.overall_status import overall_statuses_condition
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.adapters.postgres.vector_index import search_sql
from rag_engine.domain.entities import (
    ChunkingConfig,
    Group,
    IndexVersion,
    IndexVersionStatus,
    KnowledgeBase,
    OverallStatus,
    SearchQuery,
)
from rag_engine.domain.identifiers import new_id

HERE: Final = Path(__file__).resolve().parent
IMAGE: Final = "pgvector/pgvector:0.8.7-pg18-trixie"
DIMENSIONS: Final = 1024
CANDIDATES: Final = 50
GROUPS: Final = 20
CHUNKING: Final = ChunkingConfig(strategy="structure_first", max_tokens=512, overlap_tokens=64)
LOCATION: Final = '{"page": null, "section": [], "block_kind": "paragraph", "block_range": [0, 0]}'
# (조각 수, 복사 칸을 고쳐 볼 횟수)
LARGE_DOCUMENTS: Final = ((100, 3), (500, 2), (1500, 1))
SEARCH_ROUNDS: Final = 60
LIST_ROUNDS: Final = 9
PRODUCT_COLUMNS: Final = "g.name AS group_name"
NEW_COLUMNS: Final = PRODUCT_COLUMNS + ", d.reviewed_at, g.review_interval_days"
COPIED_DATE: Final = "c.effective_date"
DOCUMENT_DATE: Final = "d.effective_date"

# 제품의 `_is_live()`와 같은 조건을 SQL 글로 옮긴 것이다.
LIVE: Final = (
    "documents.deleted_at IS NULL AND NOT EXISTS (SELECT 1 FROM sources"
    " WHERE sources.id = documents.source_id AND sources.deleted_at IS NOT NULL)"
)
STALE: Final = (
    "EXISTS (SELECT 1 FROM groups g WHERE g.id = documents.group_id"
    " AND CAST(:now AS timestamptz) - GREATEST(documents.updated_at, documents.reviewed_at)"
    " >= g.review_interval_days * interval '24 hours')"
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
class Seeded:
    groups: tuple[Group, ...]
    base: KnowledgeBase
    version: IndexVersion
    large: dict[int, UUID]


def docker(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", *arguments], capture_output=True, text=True, encoding="utf-8", check=False
    )


def summary(samples: Sequence[float]) -> str:
    ordered = sorted(samples)
    slow = ordered[min(len(ordered) - 1, round(len(ordered) * 0.95))]
    return (
        f"가운데값 {statistics.median(ordered) * 1000:.1f}ms, 95번째 백분위 {slow * 1000:.1f}ms,"
        f" 가장 느린 것 {ordered[-1] * 1000:.1f}ms ({len(ordered)}번)"
    )


def make_records() -> tuple[tuple[Group, ...], KnowledgeBase, IndexVersion]:
    groups = tuple(Group(new_id(), f"probe-group-{n}", "") for n in range(GROUPS))
    base = KnowledgeBase(
        id=new_id(),
        name="probe",
        description="",
        embedding_endpoint="http://embedding:80",
        embedding_model="BAAI/bge-m3",
        embedding_dimensions=DIMENSIONS,
        reranker_endpoint=None,
        reranker_model=None,
        reranker_enabled=False,
        chunking=CHUNKING,
        current_index_version_id=None,
        is_default=False,
        min_score=None,
    )
    elements = compute_index_elements(base.embedding_model, base.embedding_dimensions, CHUNKING)
    version = IndexVersion(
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
    return groups, base, version


async def add_records(
    url: str, groups: tuple[Group, ...], base: KnowledgeBase, version: IndexVersion
) -> None:
    engine = create_engine(url)
    try:
        async with PostgresUnitOfWork(engine).begin() as transaction:
            await transaction.catalog.add_knowledge_base(base)
            for group in groups:
                await transaction.catalog.add_group(group)
                await transaction.catalog.add_group_to_knowledge_base(base.id, group.id)
            await transaction.catalog.add_index_version(version)
            await transaction.catalog.switch_current_version(base.id, version.id)
    finally:
        await engine.dispose()


async def build_version_index(url: str, version: IndexVersion) -> None:
    engine = create_engine(url)
    try:
        async with PostgresUnitOfWork(engine).begin() as transaction:
            await transaction.index.create_version_index(version)
    finally:
        await engine.dispose()


def insert_chunks(
    cursor: psycopg.Cursor[tuple[object, ...]], version: UUID, prefix: str, per: int
) -> int:
    cursor.execute(
        "INSERT INTO chunks (id, document_id, index_version_id, ordinal, text, token_count,"
        " location, embedding, keywords, source_content_hash, group_id, updated_at)"
        " SELECT uuidv7(), d.id, %(version)s, o, b.body, 512, %(location)s::jsonb, e.embedding,"
        " to_tsvector('simple', b.body), d.content_hash, d.group_id, d.updated_at"
        " FROM documents d CROSS JOIN generate_series(0, %(per)s - 1) AS o"
        " CROSS JOIN LATERAL (SELECT array_agg(random())::vector AS embedding"
        f" FROM generate_series(1, {DIMENSIONS}) WHERE o >= 0 AND d.id IS NOT NULL) AS e"
        " CROSS JOIN LATERAL (SELECT string_agg(md5(random()::text), ' ') AS body"
        " FROM generate_series(1, 40) WHERE o >= 0 AND d.id IS NOT NULL) AS b"
        " WHERE d.key LIKE %(prefix)s",
        {"version": version, "location": LOCATION, "per": per, "prefix": prefix + "%"},
    )
    return cursor.rowcount


def insert_documents(
    cursor: psycopg.Cursor[tuple[object, ...]],
    source_id: UUID,
    groups: list[UUID],
    prefix: str,
    count: int,
) -> None:
    cursor.execute(
        "INSERT INTO documents (id, source_id, key, group_id, title, mime, size_bytes,"
        " content_hash, updated_at, status, generation, created_at, modified_at)"
        " SELECT uuidv7(), %(source)s, %(prefix)s || i, (%(groups)s::uuid[])[1 + (i %% %(n)s)],"
        " '문서 ' || i, 'text/plain', 1000, md5(%(prefix)s || i),"
        " now() - random() * interval '43800 hours', 'parsed', 1, now(), now()"
        " FROM generate_series(1, %(count)s) AS i",
        {
            "source": source_id,
            "prefix": prefix,
            "groups": groups,
            "n": len(groups),
            "count": count,
        },
    )


def seed(log: Log, url: str, documents: int, indexed: int) -> Seeded:
    log.line()
    log.line("== 1. 씨 뿌리기 ==")
    started = time.perf_counter()
    upgrade_to_head(url)
    groups, base, version = make_records()
    run_in_selector_loop(add_records(url, groups, base, version))
    group_ids = [group.id for group in groups]
    large: dict[int, UUID] = {}
    with psycopg.connect(url, autocommit=True) as connection, connection.cursor() as cursor:
        source_id = new_id()
        cursor.execute(
            "INSERT INTO sources (id, name, kind) VALUES (%s, 'probe', 'push')", [source_id]
        )
        insert_documents(cursor, source_id, group_ids, "indexed-", indexed)
        insert_documents(cursor, source_id, group_ids, "plain-", documents - indexed)
        chunks = insert_chunks(cursor, version.id, "indexed-", 1)
        for size, _rounds in LARGE_DOCUMENTS:
            prefix = f"large-{size}-"
            insert_documents(cursor, source_id, group_ids, prefix, 1)
            chunks += insert_chunks(cursor, version.id, prefix, size)
            row = cursor.execute(
                "SELECT id FROM documents WHERE key LIKE %s", [prefix + "%"]
            ).fetchone()
            large[size] = row[0]
        cursor.execute(
            "INSERT INTO document_index_states (document_id, index_version_id, status,"
            " chunk_count, built_content_hash, updated_at)"
            " SELECT DISTINCT d.id, %s::uuid, 'indexed', 1, d.content_hash, now()"
            " FROM documents d JOIN chunks c ON c.document_id = d.id",
            [version.id],
        )
        connection.execute("ALTER DATABASE probe SET maintenance_work_mem = '1GB'")
    index_started = time.perf_counter()
    run_in_selector_loop(build_version_index(url, version))
    index_seconds = time.perf_counter() - index_started
    with psycopg.connect(url, autocommit=True) as connection:
        for table in ("documents", "document_index_states", "chunks", "groups"):
            connection.execute(sql.SQL("VACUUM (ANALYZE) {}").format(sql.Identifier(table)))
    log.line(
        f"  문서 {documents + len(LARGE_DOCUMENTS)}건, 조각 {chunks}개, 그룹 {GROUPS}개,"
        f" 지식베이스 1개. 걸린 시간 {time.perf_counter() - started:.1f}초"
        f"(그 가운데 벡터 색인 만들기 {index_seconds:.1f}초)"
    )
    return Seeded(groups, base, version, large)


def add_columns(log: Log, url: str) -> None:
    log.line()
    log.line("== 2. 칸 더하기(SQL. 제품의 마이그레이션이 아니다) ==")
    with psycopg.connect(url) as connection:
        for statement in (
            "ALTER TABLE groups ADD COLUMN review_interval_days integer",
            "ALTER TABLE groups ADD CONSTRAINT ck_groups_review_interval_days"
            " CHECK (review_interval_days BETWEEN 1 AND 3650)",
            "ALTER TABLE documents ADD COLUMN reviewed_at timestamptz",
            "ALTER TABLE documents ADD COLUMN effective_date_origin text",
            "ALTER TABLE documents ADD CONSTRAINT ck_documents_effective_date_origin"
            " CHECK ((effective_date IS NULL) = (effective_date_origin IS NULL))",
        ):
            started = time.perf_counter()
            connection.execute(statement)
            log.line(f"  {(time.perf_counter() - started) * 1000:.1f}ms | {statement}")
        connection.commit()


def set_intervals(url: str, days: Sequence[int | None]) -> None:
    """그룹 이름의 번호 차례로 확인 주기를 적는다. 모자란 뒤쪽은 비운다."""
    with psycopg.connect(url, autocommit=True) as connection:
        for number in range(GROUPS):
            value = days[number] if number < len(days) else None
            connection.execute(
                "UPDATE groups SET review_interval_days = %s WHERE name = %s",
                [value, f"probe-group-{number}"],
            )
        connection.execute("ANALYZE groups")


async def time_search(
    log: Log, url: str, seeded: Seeded, statements: dict[str, str], keywords: str
) -> None:
    engine = create_engine(url)
    samples: dict[str, list[float]] = {name: [] for name in statements}
    generator = random.Random(20261223)
    try:
        async with engine.connect() as connection:
            # 제품의 검색이 거는 설정과 같다(후보 50개를 채우게 한다).
            await connection.execute(sa.text(f"SET hnsw.ef_search = {CANDIDATES}"))
            for _ in range(SEARCH_ROUNDS):
                vector = [generator.random() for _ in range(DIMENSIONS)]
                parameters = {
                    "vector": "[" + ",".join(map(repr, vector)) + "]",
                    "candidates": CANDIDATES,
                    "keywords": keywords,
                }
                names = list(statements)
                generator.shuffle(names)
                for name in names:
                    started = time.perf_counter()
                    rows = (await connection.execute(sa.text(statements[name]), parameters)).all()
                    samples[name].append(time.perf_counter() - started)
                    if len(rows) != CANDIDATES:
                        log.line(f"  {name}: 줄 {len(rows)}개가 나왔다(기대가 아니라 사실이다)")
            for name, values in samples.items():
                log.line(f"  {name}: {summary(values)}")
            for name, statement in statements.items():
                plan = await connection.execute(
                    sa.text("EXPLAIN (ANALYZE, BUFFERS, COSTS OFF) " + statement), parameters
                )
                lines = [row[0] for row in plan]
                log.line(f"  계획({name}):")
                for plan_line in lines:
                    if any(
                        word in plan_line
                        for word in ("Scan", "Join", "Nested", "Time", "JIT", "Hash")
                    ):
                        log.line(f"    {plan_line}")
    finally:
        await engine.dispose()


def chunk_rows_digest(url: str) -> str:
    """조각 표의 모든 행이 놓인 자리와 쓴 트랜잭션을 한 값으로 줄인다. 한 행이라도 고치면 바뀐다."""
    with psycopg.connect(url, autocommit=True) as connection:
        row = connection.execute(
            "SELECT count(*), md5(string_agg(ctid::text || xmin::text, ',' ORDER BY ctid))"
            " FROM chunks"
        ).fetchone()
    return f"행 {row[0]}개, {row[1]}"


async def read_new_columns(
    url: str, statement: str, parameters: dict[str, object]
) -> list[tuple[object, object, object]]:
    engine = create_engine(url)
    try:
        async with engine.connect() as connection:
            rows = (await connection.execute(sa.text(statement), parameters)).mappings().all()
            return [
                (row["reviewed_at"], row["review_interval_days"], row["effective_date"])
                for row in rows
            ]
    finally:
        await engine.dispose()


def measure_search(log: Log, url: str, seeded: Seeded) -> None:
    log.line()
    log.line("== 3. 검색의 마지막 SELECT ==")
    query = SearchQuery(
        knowledge_base_id=seeded.base.id,
        index_version_id=seeded.version.id,
        dimensions=DIMENSIONS,
        vector=(0.5,) * DIMENSIONS,
        keywords=("a",),
        candidates=CANDIDATES,
    )
    product = search_sql(query)
    log.line(
        f"  제품의 문장에서 `{PRODUCT_COLUMNS}`가 나오는 횟수: {product.count(PRODUCT_COLUMNS)}"
    )
    log.line(f"  `{COPIED_DATE}`가 나오는 횟수: {product.count(COPIED_DATE)}")
    extended = product.replace(PRODUCT_COLUMNS, NEW_COLUMNS).replace(COPIED_DATE, DOCUMENT_DATE)
    with psycopg.connect(url, autocommit=True) as connection:
        token = connection.execute(
            "SELECT word FROM ts_stat('SELECT keywords FROM chunks LIMIT 200') LIMIT 1"
        ).fetchone()[0]
    keywords = f"'{token}'"
    run_in_selector_loop(
        time_search(
            log, url, seeded, {"제품의 문장": product, "칸을 더한 문장": extended}, keywords
        )
    )
    parameters: dict[str, object] = {
        "vector": "[" + ",".join(["0.5"] * DIMENSIONS) + "]",
        "candidates": CANDIDATES,
        "keywords": keywords,
    }
    before = chunk_rows_digest(url)
    first = run_in_selector_loop(read_new_columns(url, extended, parameters))
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute(
            "UPDATE documents SET reviewed_at = '2026-12-01T00:00:00Z',"
            " effective_date = '2026-01-01', effective_date_origin = 'operator'"
        )
    set_intervals(url, [730] * GROUPS)
    second = run_in_selector_loop(read_new_columns(url, extended, parameters))
    after = chunk_rows_digest(url)
    log.line("  결과에 나온 (확인한 날, 확인 주기, 시행일)의 서로 다른 값")
    log.line(f"    바꾸기 전 {len(first)}줄: {sorted(set(map(str, first)))}")
    log.line(f"    바꾼 뒤 {len(second)}줄: {sorted(set(map(str, second)))}")
    log.line(f"  조각 표, 바꾸기 전: {before}")
    log.line(f"  조각 표, 바꾼 뒤:   {after}")
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute(
            "UPDATE documents SET reviewed_at = NULL, effective_date = NULL,"
            " effective_date_origin = NULL"
        )
        connection.execute("VACUUM (ANALYZE) documents")


async def time_lists(log: Log, url: str, now: datetime) -> None:
    failed = overall_statuses_condition([OverallStatus.FAILED])
    newest = "documents.id DESC"
    oldest = "GREATEST(documents.updated_at, documents.reviewed_at), documents.id"
    where = f"{LIVE} AND {STALE}"
    statements: dict[str, sa.TextClause] = {
        "살아 있는 문서 수": sa.text(f"SELECT count(*) FROM documents WHERE {LIVE}"),
        "오래된 문서 수": sa.text(f"SELECT count(*) FROM documents WHERE {where}"),
        "목록 첫 쪽(최근에 들어온 차례)": sa.text(
            f"SELECT * FROM documents WHERE {where} ORDER BY {newest} LIMIT 50"
        ),
        "목록 첫 쪽(오래된 차례)": sa.text(
            f"SELECT * FROM documents WHERE {where} ORDER BY {oldest} LIMIT 50"
        ),
    }
    count = sa.select(sa.func.count()).select_from(tables.documents)
    combined: dict[str, sa.Select[int]] = {
        "실패만 고른 수(지금 제품의 조건)": count.where(failed),
        "오래됨과 실패를 함께 고른 수": count.where(sa.text(where), failed),
    }
    engine = create_engine(url)
    try:
        async with engine.connect() as connection:
            for jit in ("on", "off"):
                await connection.execute(sa.text(f"SET jit = {jit}"))
                for name, statement in combined.items():
                    values: list[float] = []
                    for _ in range(3):
                        started = time.perf_counter()
                        await connection.execute(statement, {"now": now})
                        values.append(time.perf_counter() - started)
                    log.line(f"  jit={jit}, {name}: {summary(values)}")
            await connection.execute(sa.text("RESET jit"))
            for name, statement in statements.items():
                samples: list[float] = []
                size = 0
                first: object = None
                for _ in range(LIST_ROUNDS):
                    started = time.perf_counter()
                    rows = (await connection.execute(statement, {"now": now})).all()
                    samples.append(time.perf_counter() - started)
                    size = len(rows)
                    first = rows[0][0] if size == 1 else f"줄 {size}개"
                log.line(f"  {name}: 결과 {first}. {summary(samples)}")
            for name in ("오래된 문서 수", "목록 첫 쪽(최근에 들어온 차례)"):
                statement = statements[name]
                plan = await connection.execute(
                    sa.text(f"EXPLAIN (ANALYZE, COSTS OFF, BUFFERS OFF) {statement}"),
                    {"now": now},
                )
                log.line(f"  계획({name}):")
                for row in plan:
                    log.line(f"    {row[0]}")
    finally:
        await engine.dispose()


def measure_lists(log: Log, url: str) -> None:
    now = datetime.now(UTC)
    log.line()
    log.line("== 4. 오래된 문서의 수와 목록 ==")
    log.line("-- 그룹 열에 확인 주기 30~1,095일, 나머지 열은 없음(오래된 문서가 많다) --")
    set_intervals(url, [30, 90, 180, 365, 730, 1095, 30, 90, 180, 365])
    run_in_selector_loop(time_lists(log, url, now))
    log.line("-- 그룹 하나에만 확인 주기 1,820일(오래된 문서가 적다) --")
    set_intervals(url, [1820])
    run_in_selector_loop(time_lists(log, url, now))


async def time_effective_date(log: Log, url: str, seeded: Seeded) -> None:
    engine = create_engine(url)
    try:
        for size, rounds in LARGE_DOCUMENTS:
            document_id = seeded.large[size]
            for number in range(rounds):
                started = time.perf_counter()
                async with PostgresUnitOfWork(engine).begin() as transaction:
                    document = await transaction.documents.lock(document_id)
                    if document is None:
                        raise RuntimeError("씨로 넣은 문서가 없다")
                    await transaction.index.update_chunk_copies(document)
                log.line(
                    f"  조각 {size}개 문서, 조각의 복사 칸 고치기 {number + 1}번째:"
                    f" {(time.perf_counter() - started) * 1000:.1f}ms"
                )
            started = time.perf_counter()
            async with engine.begin() as connection:
                await connection.execute(
                    sa.text(
                        "UPDATE documents SET effective_date = :day,"
                        " effective_date_origin = 'operator' WHERE id = :id"
                    ),
                    {"day": date(2026, 1, 1), "id": document_id},
                )
            log.line(
                f"  조각 {size}개 문서, 문서 행 하나만 고치기:"
                f" {(time.perf_counter() - started) * 1000:.1f}ms"
            )
    finally:
        await engine.dispose()


def measure_effective_date(log: Log, url: str, seeded: Seeded) -> None:
    log.line()
    log.line("== 5. 시행일을 적을 때 조각의 복사 칸을 고치는 시간 ==")
    run_in_selector_loop(time_effective_date(log, url, seeded))


def python_stale(
    now: datetime, updated_at: datetime, reviewed_at: datetime | None, days: int | None
) -> bool | None:
    if days is None:
        return None
    latest = updated_at if reviewed_at is None else max(updated_at, reviewed_at)
    return now - latest >= timedelta(hours=24 * days)


def measure_arithmetic(log: Log, url: str) -> None:
    log.line()
    log.line("== 6. 시간 셈 ==")
    # 뉴욕의 서머타임이 시작되는 날(2026-03-08)을 사이에 둔 한 주기다.
    updated = datetime(2026, 3, 8, 5, 0, tzinfo=UTC)
    second = timedelta(seconds=1)
    day = timedelta(hours=24)
    cases: list[tuple[str, datetime, datetime, datetime | None, int | None]] = [
        ("경계 1초 앞", updated + day - second, updated, None, 1),
        ("경계", updated + day, updated, None, 1),
        ("경계 1초 뒤", updated + day + second, updated, None, 1),
        ("확인한 날이 더 늦다", updated + 3 * day, updated, updated + 2.5 * day, 1),
        ("갱신일이 더 늦다", updated + 3 * day, updated + 2.5 * day, updated, 1),
        ("확인 주기 없음", updated + 3 * day, updated, None, None),
        ("갱신일이 미래", updated, updated + 3 * day, None, 1),
        ("갱신일이 9999년", updated, datetime(9999, 12, 31, tzinfo=UTC), None, 3650),
        ("갱신일이 1년", updated, datetime(1, 1, 1, tzinfo=UTC), None, 3650),
    ]
    with psycopg.connect(url, autocommit=True) as connection:
        for zone in ("UTC", "America/New_York", "Asia/Seoul"):
            connection.execute(sql.SQL("SET timezone = {}").format(sql.Literal(zone)))
            log.line(f"  데이터베이스 시간대 {zone}")
            for label, now, updated_at, reviewed_at, days in cases:
                row = connection.execute(
                    "SELECT %(now)s::timestamptz"
                    " - GREATEST(%(updated)s::timestamptz, %(reviewed)s::timestamptz)"
                    " >= %(days)s::int * interval '24 hours',"
                    " GREATEST(%(updated)s::timestamptz, %(reviewed)s::timestamptz)"
                    " + %(days)s::int * interval '1 day' <= %(now)s::timestamptz",
                    {
                        "now": now,
                        "updated": updated_at,
                        "reviewed": reviewed_at,
                        "days": days,
                    },
                ).fetchone()
                log.line(
                    f"    {label}: 파이썬(빼기) {python_stale(now, updated_at, reviewed_at, days)},"
                    f" SQL(빼기, 24시간) {row[0]}, SQL(더하기, '1 day') {row[1]}"
                )
    try:
        log.line(f"  파이썬 더하기: {datetime(9999, 12, 31, tzinfo=UTC) + timedelta(days=30)}")
    except OverflowError as error:
        log.line(f"  파이썬 더하기(9999-12-31에 30일): OverflowError({error})")


def wait_until_ready(url: str) -> None:
    deadline = time.monotonic() + 60
    while True:
        try:
            with psycopg.connect(url, connect_timeout=3) as connection:
                connection.execute("SELECT 1")
        except psycopg.OperationalError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.5)
        else:
            return


def report_environment(log: Log, url: str) -> None:
    log.line("== 0. 환경 ==")
    log.line(f"  잰 때: {datetime.now(UTC).isoformat(timespec='seconds')}")
    version = docker("version", "--format", "{{.Client.Version}} {{.Server.Version}}")
    log.line(f"  Docker 클라이언트와 엔진: {version.stdout.strip()}")
    image = docker("image", "inspect", IMAGE, "--format", "{{.Id}}")
    log.line(f"  이미지: {IMAGE} {image.stdout.strip()}")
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
        for name in ("shared_buffers", "jit", "jit_above_cost", "max_parallel_workers_per_gather"):
            value = connection.execute(sql.SQL("SHOW {}").format(sql.Identifier(name))).fetchone()
            log.line(f"  {name} = {value[0]}")


def measure(
    log: Log, container: str, port: int, password: str, documents: int, indexed: int
) -> None:
    started = docker(
        "run",
        "-d",
        "--name",
        container,
        "--shm-size",
        "1g",
        "-e",
        "POSTGRES_USER=probe",
        "-e",
        f"POSTGRES_PASSWORD={password}",
        "-e",
        "POSTGRES_DB=probe",
        "-p",
        f"127.0.0.1:{port}:5432",
        IMAGE,
    )
    if started.returncode != 0:
        raise SystemExit(f"컨테이너를 띄우지 못했다: {started.stderr.strip()}")
    url = f"postgresql://probe:{password}@127.0.0.1:{port}/probe"
    wait_until_ready(url)
    report_environment(log, url)
    seeded = seed(log, url, documents, indexed)
    add_columns(log, url)
    measure_search(log, url, seeded)
    measure_lists(log, url)
    measure_effective_date(log, url, seeded)
    measure_arithmetic(log, url)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--documents", type=int, default=100_000)
    parser.add_argument("--indexed", type=int, default=3_000)
    parser.add_argument("--port", type=int, default=25443)
    parser.add_argument("--out", type=Path, default=HERE / "run_out.txt")
    arguments = parser.parse_args()
    container = f"rag-freshness-probe-{secrets.token_hex(4)}"
    password = secrets.token_hex(16)
    began = time.perf_counter()
    with arguments.out.open("w", encoding="utf-8", newline="\n") as handle:
        log = Log(handle)
        try:
            measure(
                log, container, arguments.port, password, arguments.documents, arguments.indexed
            )
        finally:
            removed = docker("rm", "-f", "-v", container)
            log.line()
            log.line(f"== 치우기: docker rm -f -v {container} 종료 코드 {removed.returncode} ==")
            log.line(f"  전체 {time.perf_counter() - began:.0f}초")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
