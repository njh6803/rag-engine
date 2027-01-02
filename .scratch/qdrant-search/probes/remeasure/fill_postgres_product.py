"""조각 10만 개를 평가 세트를 색인한 데이터베이스의 사본(`whole`)에 더한다(qdrant-search 24).

설계 때의 `speed/fill_postgres.py`와 넣는 조각이 같고, 색인을 만들지 않는 것만 다르다. 그 스크립트는
지금은 없는 HNSW 색인과 GIN 색인을 만든다. 자료 파일은 `speed/build_many_chunks.py`가 만든다.

쓰는 법: fill_postgres_product.py [파일 수, 기본 10. 파일 하나에 조각 10,000개]
환경 변수: PROBE_DATA_DIR, PROBE_POSTGRES_URL(데이터베이스를 만들 수 있는 주소, `.../postgres`).
평가 세트를 색인한 데이터베이스의 이름은 `rag_eval_real`이다.
"""

import os
import pickle
import sys
import time
import uuid
from pathlib import Path

import numpy as np
import psycopg
from pgvector.psycopg import register_vector

DATA = Path(os.environ["PROBE_DATA_DIR"])
ADMIN = os.environ["PROBE_POSTGRES_URL"]
URL = ADMIN.rsplit("/", 1)[0] + "/whole"
FILES = int(sys.argv[1]) if len(sys.argv) > 1 else 10
PER_DOCUMENT = 20


def columns_of(connection: psycopg.Connection, table: str) -> list[str]:
    return [
        row[0]
        for row in connection.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = %s"
            " AND table_schema = 'public' ORDER BY ordinal_position",
            (table,),
        )
    ]


def main() -> None:
    began = time.perf_counter()
    with psycopg.connect(ADMIN, autocommit=True) as connection:
        connection.execute("DROP DATABASE IF EXISTS whole WITH (FORCE)")
        connection.execute("CREATE DATABASE whole TEMPLATE rag_eval_real")
    with psycopg.connect(URL, autocommit=True) as connection:
        register_vector(connection)
        connection.execute("SET synchronous_commit = off")
        connection.execute("CREATE TEMP TABLE base AS SELECT * FROM chunks")
        columns = columns_of(connection, "documents")
        chunk_columns = columns_of(connection, "chunks")
        connection.execute(
            "CREATE TEMP TABLE staging (id uuid, document_id uuid, ordinal int, base uuid,"
            " embedding vector, updated_at timestamptz, keyword_text text)"
        )
        connection.execute("CREATE TEMP TABLE fresh (id uuid)")
        for number in range(FILES):
            vectors = np.load(DATA / f"vec_{number:04d}.npy")
            meta = pickle.loads((DATA / f"meta_{number:04d}.pkl").read_bytes())
            size = len(meta["ids"])
            documents = [uuid.uuid4() for _ in range(size // PER_DOCUMENT)]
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
                copy.set_types(["uuid", "uuid", "int4", "uuid", "vector", "timestamptz", "text"])
                for at in range(size):
                    copy.write_row(
                        (
                            meta["ids"][at],
                            documents[at // PER_DOCUMENT],
                            at % PER_DOCUMENT,
                            meta["base"][at],
                            vectors[at],
                            meta["updated"][at],
                            " ".join(meta["words"][at]),
                        )
                    )
            replaced = {"id", "document_id", "ordinal", "embedding", "updated_at"}
            connection.execute(
                f"INSERT INTO chunks ({', '.join(chunk_columns)}) SELECT "
                + ", ".join(
                    "to_tsvector('simple', s.keyword_text)"
                    if name == "keywords"
                    else f"s.{name}"
                    if name in replaced
                    else f"b.{name}"
                    for name in chunk_columns
                )
                + " FROM staging s JOIN base b ON b.id = s.base"
            )
        connection.execute("VACUUM ANALYZE chunks")
        connection.execute("ANALYZE documents")
        total = connection.execute("SELECT count(*) FROM chunks").fetchone()
        assert total is not None
        print(f"PostgreSQL: 조각 {total[0]}개, {time.perf_counter() - began:.0f}초")


if __name__ == "__main__":
    main()
