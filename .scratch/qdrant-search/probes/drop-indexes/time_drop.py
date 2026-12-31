"""조각 100,000개에서 0018(검색 색인 지우기)이 걸리는 시간을 잰다(qdrant-search 티켓 19).

`RAG_TEST_DATABASE_URL`의 서버에 새 데이터베이스를 만들어 0017까지 올리고, 1,024차원의 지어낸
벡터와 낱말 30개를 가진 조각 100,000개를 넣고, 0017의 서버가 만들던 HNSW 부분 색인을 건 뒤
`alembic upgrade 0018`의 시간을 잰다. 끝나면 데이터베이스를 지운다. 벡터와 낱말은 난수라 임베딩
서버를 부르지 않는다.

    uv run python .scratch/qdrant-search/probes/drop-indexes/time_drop.py
"""

import os
import time
from datetime import UTC, datetime
from urllib.parse import urlsplit, urlunsplit

import psycopg
from alembic import command
from alembic.config import Config
from psycopg import sql
from psycopg.types.json import Jsonb

from rag_engine.adapters.postgres.migrate import MIGRATIONS_DIRECTORY, async_database_url
from rag_engine.domain.identifiers import new_id

CHUNKS = 100_000
DOCUMENTS = 5_000
DIMENSIONS = 1024
DATABASE = "drop_index_probe"
NOW = datetime(2026, 12, 31, tzinfo=UTC)


def upgrade(url: str, revision: str) -> None:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIRECTORY))
    config.attributes["url"] = async_database_url(url)
    command.upgrade(config, revision)


def insert(connection: psycopg.Connection, table: str, **values: object) -> object:
    row = {"id": new_id(), **values}
    query = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
        sql.Identifier(table),
        sql.SQL(", ").join(sql.Identifier(column) for column in row),
        sql.SQL(", ").join(sql.Placeholder() for _ in row),
    )
    connection.execute(query, list(row.values()))
    return row["id"]


def fill(connection: psycopg.Connection) -> str:
    """지식베이스 하나와 문서, 조각을 넣고 색인 버전의 UUID를 낸다."""
    source = insert(connection, "sources", name="default", kind="push")
    group = insert(connection, "groups", name="group")
    knowledge_base = insert(
        connection,
        "knowledge_bases",
        name="kb",
        embedding_endpoint="http://tei:80",
        embedding_model="BAAI/bge-m3",
        embedding_dimensions=DIMENSIONS,
        chunking_strategy="structure_first",
        chunk_tokens=512,
        chunk_overlap_tokens=64,
        is_default=True,
    )
    version = insert(
        connection,
        "index_versions",
        knowledge_base_id=knowledge_base,
        schema_version=1,
        embedding_endpoint="http://tei:80",
        embedding_model="BAAI/bge-m3",
        embedding_dimensions=DIMENSIONS,
        chunking_config=Jsonb({"strategy": "structure_first"}),
        chunking_hash="h",
        tokenizer_version="t",
        status="current",
        created_at=NOW,
    )
    documents = [
        insert(
            connection,
            "documents",
            source_id=source,
            key=f"{number}.pdf",
            group_id=group,
            title="제목",
            mime="application/pdf",
            size_bytes=10,
            content_hash="h",
            blob_path="blobs/x",
            updated_at=NOW,
            status="received",
            generation=1,
            created_at=NOW,
            modified_at=NOW,
        )
        for number in range(DOCUMENTS)
    ]
    # `n * 0`은 조각마다 난수를 새로 뽑게 하려는 것이다. 없으면 안쪽 질의를 한 번만 돈다.
    connection.execute(
        "INSERT INTO chunks (id, document_id, index_version_id, ordinal, text, token_count,"
        " location, embedding, keywords, source_content_hash, group_id, updated_at)"
        " SELECT gen_random_uuid(), d.id, %(version)s, n / %(documents)s, '조각 ' || n, 100,"
        ' \'{"page": null, "section": [], "block_kind": "paragraph",'
        ' "block_range": [0, 0]}\'::jsonb,'
        " ARRAY(SELECT random() - 0.5 + n * 0 FROM generate_series(1, %(dimensions)s))"
        "::real[]::vector,"
        " to_tsvector('simple', (SELECT string_agg("
        "'w' || (random() * 20000 + n * 0 + i * 0)::int, ' ')"
        " FROM generate_series(1, 30) AS i)),"
        " 'h', %(group)s, %(now)s"
        " FROM generate_series(0, %(chunks)s - 1) AS n"
        " JOIN unnest(%(ids)s::uuid[]) WITH ORDINALITY AS d(id, number)"
        " ON d.number - 1 = n %% %(documents)s",
        {
            "version": version,
            "documents": DOCUMENTS,
            "dimensions": DIMENSIONS,
            "group": group,
            "now": NOW,
            "chunks": CHUNKS,
            "ids": documents,
        },
    )
    return str(version).replace("-", "")


def main() -> None:
    server = os.environ["RAG_TEST_DATABASE_URL"]
    parts = urlsplit(server)
    url = urlunsplit(parts._replace(path=f"/{DATABASE}"))
    drop = sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(DATABASE))
    with psycopg.connect(server, autocommit=True) as admin:
        admin.execute(drop)
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(DATABASE)))
    try:
        upgrade(url, "0017")
        with psycopg.connect(url, autocommit=True) as connection:
            started = time.perf_counter()
            version = fill(connection)
            print(f"조각 넣기 {time.perf_counter() - started:.1f}초", flush=True)
            started = time.perf_counter()
            # 병렬 만들기는 컨테이너의 공유 메모리(/dev/shm)가 모자라 실패해 한 프로세스로 만든다.
            connection.execute("SET max_parallel_maintenance_workers = 0")
            connection.execute("SET maintenance_work_mem = '1GB'")
            connection.execute(
                sql.SQL(
                    "CREATE INDEX {} ON chunks USING hnsw"
                    " ((embedding::vector(1024)) vector_cosine_ops) WHERE index_version_id = {}"
                ).format(sql.Identifier(f"ix_chunks_hnsw_{version}"), sql.Literal(version))
            )
            print(f"HNSW 색인 만들기 {time.perf_counter() - started:.1f}초", flush=True)
            connection.execute("CHECKPOINT")
            count = connection.execute("SELECT count(*) FROM chunks").fetchone()
            print(f"조각 {count and count[0]}개, {DIMENSIONS}차원")
            for name in ("ix_chunks_keywords", f"ix_chunks_hnsw_{version}"):
                size = connection.execute(
                    "SELECT pg_size_pretty(pg_relation_size(%s::regclass))", [name]
                ).fetchone()
                print(f"색인 {name[:16]}... 크기 {size and size[0]}")
        started = time.perf_counter()
        upgrade(url, "0018")
        print(f"0018 올리기 {time.perf_counter() - started:.3f}초")
        with psycopg.connect(url, autocommit=True) as connection:
            left = connection.execute(
                "SELECT count(*) FROM pg_indexes WHERE tablename = 'chunks'"
                " AND (indexdef LIKE '%USING gin%' OR indexdef LIKE '%USING hnsw%')"
            ).fetchone()
            print(f"남은 GIN·HNSW 색인 {left and left[0]}개")
    finally:
        with psycopg.connect(server, autocommit=True) as admin:
            admin.execute(drop)


if __name__ == "__main__":
    main()
