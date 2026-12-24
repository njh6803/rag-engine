"""시험용: PostgreSQL의 조각(원본)과 Qdrant의 검색 사본을 맞추는 규칙만 떼어 만든 것.

규칙
1. 조각을 바꾸는 트랜잭션은 같은 트랜잭션에 "이 문서의 사본을 맞춰야 한다"는 표시를 남긴다.
2. 문서를 바꿀 때는 표시를 먼저 남기고, 새 조각을 사본에 넣고, PostgreSQL에서 바꾸고, 사본의 옛
   조각을 지우고, 표시를 지운다.
3. 한 문서의 사본은 한 번에 하나만 맞춘다(PostgreSQL의 자문 잠금). 맞추다 죽으면 잠금이 저절로
   풀린다.
4. 표시는 읽은 때의 번호와 같을 때만 지운다. 그 사이 문서가 또 바뀌었으면 표시가 남는다.
   이것만으로는 놓치는 때가 있다. `changed_midway.py`가 그것을 보이고, ADR 0046의 규칙은 그
   파일의 둘째 규칙이다.
5. 검색은 사본이 낸 조각을 PostgreSQL에서 다시 확인하고, 거기 있는 조각만 낸다.
"""

import os
import random
import uuid
import zlib
from collections.abc import Sequence

import httpx
import psycopg

DATABASE = os.environ["PROBE_DATABASE_URL"]
QDRANT = os.environ["PROBE_QDRANT_URL"]
KEY = os.environ["PROBE_QDRANT_KEY"]
DIMENSIONS = int(os.environ.get("PROBE_DIMENSIONS", "1024"))
COLLECTION = "copy"
SCHEMA = """
DROP TABLE IF EXISTS chunks, marks CASCADE;
DROP SEQUENCE IF EXISTS mark_numbers;
CREATE SEQUENCE mark_numbers;
CREATE TABLE chunks (
  id uuid PRIMARY KEY, document_id int NOT NULL, edition int NOT NULL, ordinal int NOT NULL,
  group_id int NOT NULL, words text[] NOT NULL, embedding real[] NOT NULL);
CREATE INDEX ON chunks (document_id);
CREATE TABLE marks (document_id int PRIMARY KEY, number bigint NOT NULL);
"""


def connect() -> psycopg.Connection:
    return psycopg.connect(DATABASE, autocommit=True)


def client(timeout: float = 5) -> httpx.Client:
    return httpx.Client(base_url=QDRANT, headers={"api-key": KEY}, timeout=timeout, trust_env=False)


def word_number(word: str) -> int:
    return zlib.crc32(word.encode())


def create_collection(http: httpx.Client) -> None:
    http.delete(f"/collections/{COLLECTION}")
    http.put(
        f"/collections/{COLLECTION}",
        json={
            "vectors": {"dense": {"size": DIMENSIONS, "distance": "Cosine"}},
            "sparse_vectors": {"words": {"modifier": "idf"}},
        },
    ).raise_for_status()
    for field in ("document", "group"):
        http.put(
            f"/collections/{COLLECTION}/index",
            json={"field_name": field, "field_schema": "integer"},
            params={"wait": "true"},
        ).raise_for_status()


type Row = tuple[uuid.UUID, int, int, int, int, list[str], list[float]]


def new_chunks(document: int, edition: int, group: int, count: int) -> list[Row]:
    return [
        (
            uuid.uuid4(),
            document,
            edition,
            ordinal,
            group,
            ["공통", f"문서{document}", f"판{edition}"],
            [random.gauss(0, 1) for _ in range(DIMENSIONS)],
        )
        for ordinal in range(count)
    ]


def put_points(http: httpx.Client, rows: Sequence[Row]) -> None:
    if not rows:
        return
    http.put(
        f"/collections/{COLLECTION}/points",
        params={"wait": "true"},
        json={
            "points": [
                {
                    "id": str(identifier),
                    "vector": {
                        "dense": embedding,
                        "words": {
                            "indices": [word_number(word) for word in words],
                            "values": [1.0] * len(words),
                        },
                    },
                    "payload": {"document": document, "group": group},
                }
                for identifier, document, _, _, group, words, embedding in rows
            ]
        },
    ).raise_for_status()


def delete_others(http: httpx.Client, document: int, keep: Sequence[uuid.UUID]) -> None:
    http.post(
        f"/collections/{COLLECTION}/points/delete",
        params={"wait": "true"},
        json={
            "filter": {
                "must": [{"key": "document", "match": {"value": document}}],
                "must_not": [{"has_id": [str(identifier) for identifier in keep]}],
            }
        },
    ).raise_for_status()


def mark(connection: psycopg.Connection, document: int) -> int:
    row = connection.execute(
        "INSERT INTO marks VALUES (%s, nextval('mark_numbers')) ON CONFLICT (document_id)"
        " DO UPDATE SET number = excluded.number RETURNING number",
        (document,),
    ).fetchone()
    assert row is not None
    return row[0]


def write_chunks(connection: psycopg.Connection, document: int, rows: Sequence[Row]) -> int:
    """조각을 통째로 바꾸고 같은 트랜잭션에 표시를 남긴다."""
    with connection.transaction():
        number = mark(connection, document)
        connection.execute("DELETE FROM chunks WHERE document_id = %s", (document,))
        with connection.cursor() as cursor:
            cursor.executemany("INSERT INTO chunks VALUES (%s, %s, %s, %s, %s, %s, %s)", rows)
    return number


def try_lock(connection: psycopg.Connection, document: int) -> bool:
    row = connection.execute("SELECT pg_try_advisory_lock(%s)", (document,)).fetchone()
    assert row is not None
    return row[0]


def lock(connection: psycopg.Connection, document: int) -> None:
    connection.execute("SELECT pg_advisory_lock(%s)", (document,))


def unlock(connection: psycopg.Connection, document: int) -> None:
    connection.execute("SELECT pg_advisory_unlock(%s)", (document,))


def clear_mark(connection: psycopg.Connection, document: int, number: int) -> None:
    connection.execute(
        "DELETE FROM marks WHERE document_id = %s AND number = %s", (document, number)
    )


def replace_first_in_copy(
    connection: psycopg.Connection, http: httpx.Client, document: int, rows: Sequence[Row]
) -> None:
    """규칙 2의 차례대로 문서를 바꾼다. Qdrant에 닿지 못하면 PostgreSQL만 바꾸고 표시를 남겨
    둔다."""
    lock(connection, document)
    try:
        mark(connection, document)
        try:
            put_points(http, rows)
        except httpx.HTTPError:
            write_chunks(connection, document, rows)
            return
        number = write_chunks(connection, document, rows)
        try:
            delete_others(http, document, [row[0] for row in rows])
        except httpx.HTTPError:
            return
        clear_mark(connection, document, number)
    finally:
        unlock(connection, document)


def replace_after_commit(
    connection: psycopg.Connection, http: httpx.Client, document: int, rows: Sequence[Row]
) -> None:
    """견주어 볼 차례. PostgreSQL을 먼저 바꾸고 그 뒤에 사본을 맞춘다."""
    write_chunks(connection, document, rows)
    apply_mark(connection, http, document)


def apply_mark(connection: psycopg.Connection, http: httpx.Client, document: int) -> bool:
    """표시가 남은 문서 하나의 사본을 PostgreSQL의 지금 조각에 맞춘다."""
    if not try_lock(connection, document):
        return False
    try:
        found = connection.execute(
            "SELECT number FROM marks WHERE document_id = %s", (document,)
        ).fetchone()
        if found is None:
            return False
        rows = connection.execute(
            "SELECT id, document_id, edition, ordinal, group_id, words, embedding FROM chunks"
            " WHERE document_id = %s ORDER BY ordinal",
            (document,),
        ).fetchall()
        put_points(http, rows)
        delete_others(http, document, [row[0] for row in rows])
        clear_mark(connection, document, found[0])
        return True
    finally:
        unlock(connection, document)


def drain(connection: psycopg.Connection, http: httpx.Client) -> int:
    done = 0
    while True:
        waiting = connection.execute(
            "SELECT document_id FROM marks ORDER BY number LIMIT 200"
        ).fetchall()
        if not waiting:
            return done
        for (document,) in waiting:
            done += apply_mark(connection, http, document)


def search_once(
    connection: psycopg.Connection, http: httpx.Client, word: str
) -> tuple[list[tuple[int, int]], bool]:
    """낱말 하나로 찾는다. (조각의 (개정 번호, 차례) 목록, 확인에서 빠진 조각이 있었는지)를 낸다."""
    answer = http.post(
        f"/collections/{COLLECTION}/points/query",
        json={
            "query": {"indices": [word_number(word)], "values": [1.0]},
            "using": "words",
            "limit": 50,
        },
    )
    answer.raise_for_status()
    ids = [point["id"] for point in answer.json()["result"]["points"]]
    rows = connection.execute(
        "SELECT edition, ordinal FROM chunks WHERE id = ANY(%s::uuid[])", (ids,)
    ).fetchall()
    return [(row[0], row[1]) for row in rows], len(rows) < len(ids)


def copy_content(http: httpx.Client) -> dict[str, tuple[int, int]]:
    content: dict[str, tuple[int, int]] = {}
    offset = None
    while True:
        answer = http.post(
            f"/collections/{COLLECTION}/points/scroll",
            json={"limit": 10000, "with_payload": True, "with_vector": False, "offset": offset},
        )
        answer.raise_for_status()
        result = answer.json()["result"]
        for point in result["points"]:
            content[point["id"]] = (point["payload"]["document"], point["payload"]["group"])
        offset = result["next_page_offset"]
        if offset is None:
            return content


def original_content(connection: psycopg.Connection) -> dict[str, tuple[int, int]]:
    return {
        str(row[0]): (row[1], row[2])
        for row in connection.execute("SELECT id, document_id, group_id FROM chunks").fetchall()
    }
