"""실제 공공 문서 조각을 불려 조각이 많은 색인을 만든다.

바탕은 제품의 색인 작업이 평가 세트(`evals/public-docs`)에서 만든 조각이고, 벡터는 저장소에 기록된
실제 bge-m3 벡터다. 새 조각은 가까운 두 실제 벡터의 사이에 작은 잡음을 더해 만들고, 키워드는 두
조각의 실제 낱말을 섞는다. 주제를 열로 나눠, 여러 문서에 두루 나오지 않는 낱말에는 주제 꼬리표를
붙인다(주제 0은 그대로). 검색 질의는 주제 0의 실제 질의라 열에 하나꼴의 조각이 내용으로도 맞는다.

만든 벡터와 낱말은 PROBE_DATA_DIR에도 남기고, `speed/fill_postgres.py`와 `speed/fill_qdrant.py`가
그것을 쓴다.

쓰는 법: build_many_chunks.py <목표 조각 수>   (이미 있는 조각 뒤에 이어 넣는다)
환경 변수: PROBE_DATA_DIR
"""

import os
import pickle
import random
import sys
import time
import uuid
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import psycopg
from pgvector.psycopg import register_vector

from rag_engine.adapters.kiwi import tokenize_keywords

OUT = Path(os.environ["PROBE_DATA_DIR"])
URL = "postgresql://rag:probe@127.0.0.1:55440/scale"
RECORDS = Path("evals/public-docs/records/chunk-embeddings.f32")
DIMENSIONS = 1024
TOPICS = 10
PER_DOCUMENT = 20
BATCH = 10_000
SHARES = [0.40, 0.25, 0.15, 0.10, 0.05, 0.03, 0.01, 0.007, 0.002, 0.001]


def log(text: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} {text}", flush=True)


def base_material(connection: psycopg.Connection) -> dict[str, object]:
    cached = OUT / "base.pkl"
    if cached.exists():
        return pickle.loads(cached.read_bytes())
    rows = connection.execute(
        "SELECT id, document_id, text FROM chunks WHERE ordinal >= 0 ORDER BY document_id, ordinal"
    ).fetchall()
    tokens = [tokenize_keywords(text) for _, _, text in rows]
    spread: dict[str, set[object]] = defaultdict(set)
    for (_, document, _), words in zip(rows, tokens, strict=True):
        for word in words:
            spread[word].add(document)
    documents = len({document for _, document, _ in rows})
    general = {word for word, seen in spread.items() if len(seen) >= documents / 3}
    log(
        f"base chunks={len(rows)} documents={documents}"
        f" vocabulary={len(spread)} general={len(general)}"
    )
    log(
        f"tokens per chunk avg={np.mean([len(w) for w in tokens]):.0f}"
        f" distinct avg={np.mean([len(set(w)) for w in tokens]):.0f}"
    )
    common = Counter(word for words in tokens for word in set(words)).most_common(12)
    log("most common: " + ", ".join(f"{word}={count / len(rows):.0%}" for word, count in common))
    material = {"ids": [row[0] for row in rows], "tokens": tokens, "general": general}
    cached.write_bytes(pickle.dumps(material))
    return material


def main() -> None:
    target = int(sys.argv[1])
    OUT.mkdir(parents=True, exist_ok=True)
    real = np.fromfile(RECORDS, dtype="<f4").reshape(-1, DIMENSIONS)
    real = real / np.linalg.norm(real, axis=1, keepdims=True)
    similarity = real @ real.T
    neighbours = np.argsort(-similarity, axis=1)[:, 1:11]
    rng = np.random.default_rng(7)
    shifts = rng.normal(size=(TOPICS, DIMENSIONS))
    shifts /= np.linalg.norm(shifts, axis=1, keepdims=True)
    shifts[0] = 0.0
    with psycopg.connect(URL, autocommit=True) as connection:
        register_vector(connection)
        connection.execute("SET synchronous_commit = off")
        connection.execute("SET maintenance_work_mem = '512MB'")
        material = base_material(connection)
        base_ids = material["ids"]
        base_tokens = material["tokens"]
        general = material["general"]
        version, knowledge_base, first_group = connection.execute(
            "SELECT k.current_index_version_id, k.id, g.group_id FROM knowledge_bases k"
            " JOIN knowledge_base_groups g ON g.knowledge_base_id = k.id LIMIT 1"
        ).fetchone()
        groups_file = OUT / "groups.pkl"
        if groups_file.exists():
            groups = pickle.loads(groups_file.read_bytes())["groups"]
        else:
            columns = [
                row[0]
                for row in connection.execute(
                    "SELECT column_name FROM information_schema.columns WHERE table_name = 'groups'"
                    " ORDER BY ordinal_position"
                )
            ]
            groups = [first_group]
            for number in range(1, TOPICS):
                new = uuid.uuid4()
                selected = ", ".join(
                    f"'{new}'::uuid"
                    if name == "id"
                    else f"'측정{number}'"
                    if name == "name"
                    else "false"
                    if name == "is_default"
                    else name
                    for name in columns
                )
                connection.execute(
                    f"INSERT INTO groups ({', '.join(columns)}) SELECT {selected}"
                    " FROM groups WHERE id = %s",
                    (first_group,),
                )
                connection.execute(
                    "INSERT INTO knowledge_base_groups (knowledge_base_id, group_id)"
                    " VALUES (%s, %s)",
                    (knowledge_base, new),
                )
                groups.append(new)
            groups_file.write_bytes(
                pickle.dumps(
                    {"groups": groups, "version": version, "knowledge_base": knowledge_base}
                )
            )
        done = len(list(OUT.glob("vec_*.npy"))) * BATCH
        index_name = f"ix_chunks_hnsw_{version.hex}"
        connection.execute(f'DROP INDEX IF EXISTS "{index_name}"')
        connection.execute("DROP INDEX IF EXISTS ix_chunks_keywords")
        template_document = connection.execute("SELECT id FROM documents LIMIT 1").fetchone()[0]
        document_columns = [
            row[0]
            for row in connection.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'documents'"
                " ORDER BY ordinal_position"
            )
        ]
        connection.execute(
            "CREATE UNLOGGED TABLE IF NOT EXISTS staging (id uuid, document_id uuid, ordinal int,"
            " base uuid, keyword_text text, embedding vector, group_id uuid,"
            " updated_at timestamptz)"
        )
        started = time.perf_counter()
        picker = random.Random(1000 + done)
        rng = np.random.default_rng([7, done])
        for start in range(done, target, BATCH):
            chosen = rng.integers(0, len(base_ids), BATCH)
            partner_rank = rng.integers(0, neighbours.shape[1], BATCH)
            weight = rng.uniform(0.0, 0.5, BATCH)[:, None].astype(np.float32)
            documents = BATCH // PER_DOCUMENT
            topic_of = rng.integers(0, TOPICS, documents)
            group_of = rng.choice(len(SHARES), documents, p=np.array(SHARES) / sum(SHARES))
            when = [
                datetime(2024, 1, 1, tzinfo=UTC) + timedelta(days=float(d))
                for d in rng.uniform(0, 1080, documents)
            ]
            topics = np.repeat(topic_of, PER_DOCUMENT)
            real_index = chosen % len(real)
            partner = neighbours[real_index, partner_rank]
            vectors = (1 - weight) * real[real_index] + weight * real[partner]
            vectors = vectors + 0.6 * shifts[topics].astype(np.float32)
            vectors = vectors + rng.normal(0, 0.20 / np.sqrt(DIMENSIONS), vectors.shape).astype(
                np.float32
            )
            vectors = (vectors / np.linalg.norm(vectors, axis=1, keepdims=True)).astype(np.float32)
            document_ids = [uuid.uuid4() for _ in range(documents)]
            chunk_ids = [uuid.uuid4() for _ in range(BATCH)]
            words: list[list[str]] = []
            for position in range(BATCH):
                mine = base_tokens[chosen[position]]
                other = base_tokens[int(partner[position]) % len(base_tokens)]
                topic = int(topics[position])
                mixed = [
                    picker.choice(other) if other and picker.random() < 0.25 else word
                    for word in mine
                ]
                words.append(
                    mixed if topic == 0 else [w if w in general else f"{w}t{topic}" for w in mixed]
                )
            values = ", ".join(
                {
                    "id": "x.id",
                    "key": "'scale/' || x.id",
                    "group_id": "x.group_id",
                    "updated_at": "x.updated_at",
                }.get(name, f"d.{name}")
                for name in document_columns
            )
            connection.execute(
                f"INSERT INTO documents ({', '.join(document_columns)}) SELECT {values}"
                " FROM documents d,"
                " unnest(%s::uuid[], %s::uuid[], %s::timestamptz[]) AS x(id, group_id, updated_at)"
                " WHERE d.id = %s",
                (document_ids, [groups[g] for g in group_of], when, template_document),
            )
            connection.execute("TRUNCATE staging")
            with connection.cursor().copy(
                "COPY staging (id, document_id, ordinal, base, keyword_text, embedding, group_id,"
                " updated_at)"
                " FROM STDIN WITH (FORMAT BINARY)"
            ) as copy:
                copy.set_types(
                    ["uuid", "uuid", "int4", "uuid", "text", "vector", "uuid", "timestamptz"]
                )
                for position in range(BATCH):
                    owner = position // PER_DOCUMENT
                    copy.write_row(
                        (
                            chunk_ids[position],
                            document_ids[owner],
                            position % PER_DOCUMENT,
                            base_ids[chosen[position]],
                            " ".join(words[position]),
                            vectors[position],
                            groups[group_of[owner]],
                            when[owner],
                        )
                    )
            connection.execute(
                "INSERT INTO chunks (id, document_id, index_version_id, ordinal, text, token_count,"
                " location, embedding, keywords, source_content_hash, group_id, updated_at,"
                " effective_date, access_groups)"
                " SELECT s.id, s.document_id, %s, s.ordinal, b.text, b.token_count, b.location,"
                " s.embedding, to_tsvector('simple', s.keyword_text), b.source_content_hash,"
                " s.group_id, s.updated_at, NULL, '{}'"
                " FROM staging s JOIN chunks b ON b.id = s.base",
                (version,),
            )
            number = start // BATCH
            np.save(OUT / f"vec_{number:04d}.npy", vectors)
            (OUT / f"meta_{number:04d}.pkl").write_bytes(
                pickle.dumps(
                    {
                        "ids": chunk_ids,
                        "words": words,
                        "groups": np.repeat(group_of, PER_DOCUMENT),
                        "updated": np.repeat(np.array([w.timestamp() for w in when]), PER_DOCUMENT),
                    }
                )
            )
            if number % 5 == 4:
                speed = (start + BATCH - done) / (time.perf_counter() - started)
                log(f"rows {start + BATCH} ({speed:.0f}/s)")
        log(f"loaded {target} in {time.perf_counter() - started:.0f}s")
        connection.execute("SET maintenance_work_mem = '4GB'")
        connection.execute("SET max_parallel_maintenance_workers = 3")
        began = time.perf_counter()
        connection.execute("CREATE INDEX ix_chunks_keywords ON chunks USING gin (keywords)")
        log(f"gin {time.perf_counter() - began:.0f}s")
        began = time.perf_counter()
        connection.execute(
            f'CREATE INDEX "{index_name}" ON chunks USING hnsw ((embedding::vector({DIMENSIONS}))'
            f" vector_cosine_ops) WHERE index_version_id = '{version}'"
        )
        log(f"hnsw (4GB, parallel) {time.perf_counter() - began:.0f}s")
        connection.execute("DROP TABLE staging")
        connection.execute("VACUUM ANALYZE")
        for name, size in connection.execute(
            "SELECT c.relname, pg_relation_size(c.oid) FROM pg_class c"
            " JOIN pg_index i ON i.indexrelid = c.oid"
            " WHERE i.indrelid = 'chunks'::regclass UNION ALL"
            " SELECT 'heap', pg_relation_size('chunks') UNION ALL"
            " SELECT 'toast', pg_relation_size(reltoastrelid) FROM pg_class"
            " WHERE relname = 'chunks'"
        ).fetchall():
            log(f"size {name}: {size / 1024 / 1024:.0f} MiB")
        log(f"chunks total {connection.execute('SELECT count(*) FROM chunks').fetchone()[0]}")


if __name__ == "__main__":
    main()
