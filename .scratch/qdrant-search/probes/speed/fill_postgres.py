"""조각 10만 개를 평가 세트를 색인한 데이터베이스의 사본(`whole`)에 더한다.

벡터 색인과 키워드 색인은 다 넣은 뒤에 만든다. 벡터와 낱말은 `speed/build_many_chunks.py`가 남긴
것이고, 조각의 글과 위치는 평가 세트의 조각에서 돌려 쓴다.

쓰는 법: fill_postgres.py [파일 수, 기본 10. 파일 하나에 조각 10,000개]
환경 변수: PROBE_DATA_DIR
"""

import os
import pickle
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import psycopg
from pgvector.psycopg import register_vector

DATA = Path(os.environ["PROBE_DATA_DIR"])
ADMIN = "postgresql://rag:probe@127.0.0.1:55440/postgres"
URL = "postgresql://rag:probe@127.0.0.1:55440/whole"
FILES = int(sys.argv[1]) if len(sys.argv) > 1 else 10


def main() -> None:
    began = time.perf_counter()
    with psycopg.connect(ADMIN, autocommit=True) as connection:
        connection.execute("DROP DATABASE IF EXISTS whole WITH (FORCE)")
        connection.execute("CREATE DATABASE whole TEMPLATE rag_eval_real")
    with psycopg.connect(URL, autocommit=True) as connection:
        register_vector(connection)
        connection.execute("SET synchronous_commit = off")
        for (name,) in connection.execute(
            "SELECT indexname FROM pg_indexes WHERE tablename = 'chunks'"
            " AND (indexname LIKE 'ix_chunks_hnsw%' OR indexname = 'ix_chunks_keywords')"
        ).fetchall():
            connection.execute(f'DROP INDEX "{name}"')
        connection.execute(
            "CREATE TEMP TABLE base AS"
            " SELECT c.*, row_number() OVER (ORDER BY id) - 1 AS n FROM chunks c"
        )
        amount = connection.execute("SELECT count(*) FROM base").fetchone()[0]
        columns = [
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'documents'"
                " AND table_schema = 'public' ORDER BY ordinal_position"
            )
        ]
        chunk_columns = [
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'chunks'"
                " AND table_schema = 'public' ORDER BY ordinal_position"
            )
        ]
        connection.execute(
            "CREATE TEMP TABLE staging (id uuid, document_id uuid, ordinal int, n bigint,"
            " embedding vector, updated_at timestamptz, keyword_text text)"
        )
        connection.execute("CREATE TEMP TABLE fresh (id uuid)")
        for number in range(FILES):
            vectors = np.load(DATA / f"vec_{number:04d}.npy")
            meta = pickle.loads((DATA / f"meta_{number:04d}.pkl").read_bytes())
            size = len(meta["ids"])
            documents = [uuid.uuid4() for _ in range(size // 20)]
            connection.execute("TRUNCATE staging, fresh")
            with connection.cursor().copy("COPY fresh FROM STDIN") as copy:
                for one in documents:
                    copy.write_row((one,))
            selected = ", ".join(
                "f.id" if name == "id" else "f.id::text" if name == "key" else f"d.{name}"
                for name in columns
            )
            connection.execute(
                f"INSERT INTO documents ({', '.join(columns)}) SELECT {selected}"
                " FROM fresh f CROSS JOIN (SELECT * FROM documents ORDER BY id LIMIT 1) d"
            )
            with connection.cursor().copy("COPY staging FROM STDIN WITH (FORMAT BINARY)") as copy:
                copy.set_types(["uuid", "uuid", "int4", "int8", "vector", "timestamptz", "text"])
                for at in range(size):
                    copy.write_row(
                        (
                            uuid.UUID(str(meta["ids"][at])),
                            documents[at // 20],
                            at % 20,
                            (number * size + at) % amount,
                            vectors[at],
                            datetime.fromtimestamp(float(meta["updated"][at]), UTC),
                            " ".join(meta["words"][at]),
                        )
                    )
            replaced = {"id", "document_id", "ordinal", "embedding", "updated_at"}
            connection.execute(
                f"INSERT INTO chunks ({', '.join(chunk_columns)}) SELECT "
                + ", ".join(
                    "to_tsvector('simple', s.keyword_text)"
                    if n == "keywords"
                    else f"s.{n}"
                    if n in replaced
                    else f"b.{n}"
                    for n in chunk_columns
                )
                + " FROM staging s JOIN base b ON b.n = s.n"
            )
        connection.execute("SET maintenance_work_mem = '900MB'")
        connection.execute("SET max_parallel_maintenance_workers = 3")
        version = connection.execute(
            "SELECT current_index_version_id FROM knowledge_bases"
        ).fetchone()[0]
        print(f"넣기까지 {time.perf_counter() - began:.0f}초", flush=True)
        connection.execute("CREATE INDEX ix_chunks_keywords ON chunks USING gin (keywords)")
        connection.execute(
            f'CREATE INDEX "ix_chunks_hnsw_{version.hex}" ON chunks USING hnsw'
            f" ((embedding::vector(1024)) vector_cosine_ops) WHERE index_version_id = '{version}'"
        )
        connection.execute("VACUUM ANALYZE chunks")
        connection.execute("ANALYZE documents")
        total = connection.execute("SELECT count(*) FROM chunks").fetchone()[0]
        print(f"PostgreSQL: 조각 {total}개, {time.perf_counter() - began:.0f}초")


if __name__ == "__main__":
    main()
