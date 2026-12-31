"""그룹을 넓히는 저장이, 지금 내용으로 만들지 않은 조각이 남은 문서를 조각 표에서 바로 찾는 시간과,
그 조각을 검색에서 빼는 두 방법(문서의 행에 표시만 달기, 조각을 지우기)의 시간을 제품의 스키마에서
잰다.

문서마다의 색인 기록(`document_index_states`)으로 추리면 빠르지만, 기록이 지워진 때와 색인 버전이
여럿인 때를 하나하나 따져야 한다. 조각의 행에는 어느 내용으로 만들었는지가 적혀 있으므로 문서의 지금
내용과 견주면 따질 것이 없다. 대신 그 그룹의 조각을 모두 읽는다. 그 값이 치를 만한지 본다.

자료는 문서 100,000건, 조각 500,000개(문서마다 5개)다. 그룹 셋에 문서를 1,000건, 9,000건, 90,000건씩
넣는다. 그룹마다 문서 10건의 내용 확인값을 바꿔 새 내용의 색인을 기다리는 문서로 만들고, 가장 큰
그룹에서는 그 수를 1,000건과 10,000건으로 늘려 다시 잰다. 조각의 글은 한글 450글자쯤(1.3KB)이고,
키워드 칸은 그 글을 빈칸으로 나눈 낱말이다. 임베딩은 제품의 기본 모델과 같은 1,024차원이고, 임의로
만든 벡터 200개를 돌려 쓴다. 벡터 색인은 만들지 않고 키워드의 GIN 색인은 지우고 잰다. 둘 다
`qdrant-search`가 없앤다. 표시를 담을 칸은 제품에 아직 없어 스크립트가 더한다.

때마다 PostgreSQL을 다시 띄운 뒤 처음 찾는 한 번을 재고(PostgreSQL의 캐시는 비었지만 운영체제의 파일
캐시에는 남아 있다), 이어서 다섯 번의 가운데값을 잰다. 표시를 다는 시간은 찾은 문서의 행을 번호
차례로 잠그고, 표시를 적고, 커밋할 때까지다. 지우는 시간은 문서의 행과 색인 버전의 행을 잠그고,
조각을 지우고, 반영 대기 표시를 남기고, 커밋할 때까지다. 지운 조각은 다음 것을 재기 전에
다시 넣는다.

쓰는 법: stale_chunks.py
환경 변수: PROBE_DATABASE_URL(빈 데이터베이스. `postgresql://` 주소), PROBE_POSTGRES_CONTAINER(다시
띄울 컨테이너의 이름)
"""

import os
import statistics
import subprocess
import time
import uuid

import psycopg

from rag_engine.adapters.postgres.migrate import upgrade_to_head

DATABASE = os.environ["PROBE_DATABASE_URL"]
CONTAINER = os.environ["PROBE_POSTGRES_CONTAINER"]
SIZES = (1_000, 9_000, 90_000)
# 잴 때마다의 (그룹의 차례, 새 내용의 색인을 기다리는 문서 수).
ROUNDS = ((0, 10), (1, 10), (2, 10), (2, 1_000), (2, 10_000))
PER_DOCUMENT, TIMES = 5, 5
TEXTS, SYLLABLES, VECTORS, DIMENSIONS = 2_000, 450, 200, 1_024

FIND = """
SELECT d.id FROM documents d
WHERE d.group_id = %(group)s AND d.deleted_at IS NULL
  AND EXISTS (SELECT 1 FROM chunks c
    WHERE c.document_id = d.id AND c.source_content_hash <> d.content_hash)
ORDER BY d.id
"""
LOCK = "SELECT id FROM documents WHERE id = ANY(%(found)s::uuid[]) ORDER BY id FOR UPDATE"
HIDE = "UPDATE documents SET old_chunks_hidden = true WHERE id = ANY(%(found)s::uuid[])"
SHARE = "SELECT id FROM index_versions ORDER BY id FOR SHARE"
REMOVE = """
WITH removed AS (
  DELETE FROM chunks c USING documents d
  WHERE d.id = c.document_id AND d.id = ANY(%(found)s::uuid[])
    AND c.source_content_hash <> d.content_hash
  RETURNING c.document_id, c.index_version_id)
INSERT INTO search_copy_marks (document_id, index_version_id, left_by_filling,
  left_by_chunk_change, first_marked_at)
SELECT DISTINCT document_id, index_version_id, false, true, now() FROM removed
"""
FILL = """
INSERT INTO chunks (id, document_id, index_version_id, ordinal, text, token_count, location,
  embedding, keywords, source_content_hash, group_id, updated_at)
SELECT uuidv7(), d.id, v.id, o, t.body, 300, '{}', e.embedding, t.keywords, md5(d.key),
  d.group_id, now()
FROM documents d CROSS JOIN index_versions v CROSS JOIN generate_series(1, %(per)s) AS o
JOIN probe_texts t ON t.n = (substr(d.key, 5)::int * 7 + o) %% %(texts)s
JOIN probe_vectors e ON e.n = (substr(d.key, 5)::int * 3 + o) %% %(vectors)s
WHERE NOT EXISTS (SELECT 1 FROM chunks c WHERE c.document_id = d.id)
"""


def connect() -> psycopg.Connection:
    """데이터베이스가 뜰 때까지 기다렸다가 붙는다."""
    until = time.monotonic() + 60
    while True:
        try:
            return psycopg.connect(DATABASE, autocommit=True)
        except psycopg.OperationalError:
            if time.monotonic() > until:
                raise
            time.sleep(0.5)


def fill(connection: psycopg.Connection) -> None:
    """조각이 하나도 없는 문서에 조각을 넣는다."""
    connection.execute(FILL, {"per": PER_DOCUMENT, "texts": TEXTS, "vectors": VECTORS})


def seed(connection: psycopg.Connection) -> list[uuid.UUID]:
    """그룹, 원천, 문서, 색인 버전, 조각을 넣고 그룹의 ID를 작은 것부터 낸다."""
    groups = [uuid.uuid4() for _ in SIZES]
    source = uuid.uuid4()
    with connection.cursor() as cursor:
        cursor.executemany(
            "INSERT INTO groups (id, name, is_default) VALUES (%s, %s, false)",
            [(group, f"그룹 {at}") for at, group in enumerate(groups)],
        )
    connection.execute(
        "INSERT INTO sources (id, name, kind) VALUES (%s, 'probe', 'push')", [source]
    )
    connection.execute(
        """
        INSERT INTO documents (id, source_id, key, group_id, title, mime, size_bytes, content_hash,
          updated_at, status, generation, created_at, modified_at)
        SELECT uuidv7(), %(source)s, 'doc-' || i,
          CASE WHEN i <= %(small)s THEN %(first)s::uuid WHEN i <= %(small)s + %(middle)s
            THEN %(second)s::uuid ELSE %(third)s::uuid END,
          '문서 ' || i, 'text/plain', 1000, md5('doc-' || i), now(), 'parsed', 1, now(), now()
        FROM generate_series(1, %(count)s) AS i
        """,
        {
            "source": source,
            "small": SIZES[0],
            "middle": SIZES[1],
            "first": groups[0],
            "second": groups[1],
            "third": groups[2],
            "count": sum(SIZES),
        },
    )
    connection.execute(
        "INSERT INTO index_versions (id, schema_version, embedding_endpoint, embedding_model,"
        " embedding_dimensions, chunking_config, chunking_hash, tokenizer_version, status,"
        " created_at) VALUES (%s, 1, '', 'probe', %s, '{}', '', '', 'current', now())",
        [uuid.uuid4(), DIMENSIONS],
    )
    connection.execute(
        """
        CREATE TABLE probe_texts AS
        SELECT n, body, to_tsvector('simple', body) AS keywords
        FROM (SELECT n, (SELECT string_agg(CASE WHEN random() < 0.25 THEN ' '
              ELSE chr(44032 + floor(random() * 11172)::int) END, '')
            FROM generate_series(1, %(syllables)s + n * 0)) AS body
          FROM generate_series(0, %(texts)s - 1) AS n) AS made
        """,
        {"syllables": SYLLABLES, "texts": TEXTS},
    )
    connection.execute(
        """
        CREATE TABLE probe_vectors AS
        SELECT n, (SELECT array_agg(random() - 0.5)
          FROM generate_series(1, %(dimensions)s + n * 0))::vector AS embedding
        FROM generate_series(0, %(vectors)s - 1) AS n
        """,
        {"dimensions": DIMENSIONS, "vectors": VECTORS},
    )
    fill(connection)
    return groups


def spoil(connection: psycopg.Connection, group: uuid.UUID, count: int) -> None:
    """그룹의 문서 가운데 `count`건만 새 내용의 색인을 기다리게 한다. 앞에서 바꾼 것은 되돌린다."""
    connection.execute(
        "UPDATE documents SET content_hash = md5(key), old_chunks_hidden = false"
        " WHERE content_hash <> md5(key) OR old_chunks_hidden"
    )
    connection.execute(
        "UPDATE documents SET content_hash = md5(content_hash) WHERE id IN"
        " (SELECT id FROM documents WHERE group_id = %s ORDER BY id DESC LIMIT %s)",
        [group, count],
    )
    connection.execute("VACUUM ANALYZE")


def find(connection: psycopg.Connection, group: uuid.UUID) -> tuple[float, list[uuid.UUID]]:
    """찾는 데 걸린 밀리초와 찾은 문서."""
    began = time.perf_counter()
    rows = connection.execute(FIND, {"group": group}).fetchall()
    return (time.perf_counter() - began) * 1000, [row[0] for row in rows]


def hide(connection: psycopg.Connection, found: list[uuid.UUID]) -> float:
    """찾은 문서에 표시를 달아 커밋하는 데 걸린 밀리초."""
    began = time.perf_counter()
    with connection.transaction():
        connection.execute(LOCK, {"found": found}).fetchall()
        marked = connection.execute(HIDE, {"found": found}).rowcount
    took = (time.perf_counter() - began) * 1000
    if marked != len(found):
        raise SystemExit(f"찾은 문서 {len(found)}건 가운데 {marked}건에만 표시했다")
    return took


def remove(connection: psycopg.Connection, found: list[uuid.UUID]) -> float:
    """찾은 문서의 옛 조각을 지우고 반영 대기 표시를 남겨 커밋하는 데 걸린 밀리초."""
    began = time.perf_counter()
    with connection.transaction():
        connection.execute(LOCK, {"found": found}).fetchall()
        connection.execute(SHARE).fetchall()
        marked = connection.execute(REMOVE, {"found": found}).rowcount
    took = (time.perf_counter() - began) * 1000
    if marked != len(found):
        raise SystemExit(f"찾은 문서 {len(found)}건 가운데 {marked}건에서만 지웠다")
    connection.execute("DELETE FROM search_copy_marks")
    return took


def main() -> None:
    upgrade_to_head(DATABASE)
    with connect() as connection:
        print(connection.execute("SELECT version()").fetchall()[0][0].split(" on ")[0])
        connection.execute(
            "ALTER TABLE documents ADD COLUMN old_chunks_hidden boolean NOT NULL DEFAULT false"
        )
        connection.execute("DROP INDEX ix_chunks_keywords")
        groups = seed(connection)
        connection.execute("VACUUM ANALYZE")
        size, inside = connection.execute(
            "SELECT pg_size_pretty(pg_total_relation_size('chunks')),"
            " pg_size_pretty(pg_relation_size('chunks'))"
        ).fetchall()[0]
        print(f"조각 {sum(SIZES) * PER_DOCUMENT:,}개. 표와 색인의 크기 {size}, 표만 {inside}")
    for at, waiting in ROUNDS:
        with connect() as connection:
            fill(connection)
            spoil(connection, groups[at], waiting)
        subprocess.run(["docker", "restart", CONTAINER], check=True, capture_output=True)
        with connect() as connection:
            first, found = find(connection, groups[at])
            times = [find(connection, groups[at])[0] for _ in range(TIMES)]
            hiding = hide(connection, found)
            removing = remove(connection, found)
        if len(found) != waiting:
            raise SystemExit(f"기다리는 문서 {waiting}건 가운데 {len(found)}건을 찾았다")
        print(
            f"  문서 {SIZES[at]:,}건, 조각 {SIZES[at] * PER_DOCUMENT:,}개인 그룹,"
            f" 새 내용의 색인을 기다리는 문서 {waiting:,}건: 다시 띄운 뒤 처음 찾기 {first:,.0f}ms,"
            f" 찾기의 가운데값 {statistics.median(times):,.0f}ms,"
            f" 가장 느린 것 {max(times):,.0f}ms (n={len(times)}), 표시 달기 {hiding:,.0f}ms,"
            f" 조각 {waiting * PER_DOCUMENT:,}개 지우기 {removing:,.0f}ms",
            flush=True,
        )


if __name__ == "__main__":
    main()
