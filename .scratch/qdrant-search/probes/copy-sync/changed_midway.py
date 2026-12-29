"""새 조각을 Qdrant에 넣고 조각 표를 바꾸기 전에 문서의 값이 바뀌면, 사본이 어긋난 채 남는지 본다.

제품에서 그런 값은 갱신일이다. 같은 내용을 갱신일만 바꿔 다시 보내면 문서의 세대가 오르지 않아, 돌고
있던 색인 작업이 그만두지 않고 조각을 쓴다. 여기서는 `rules.py`가 사본에 담는 그룹 칸에 그 값을
적었다. 둘 다 조각 표와 사본에 함께 적는 값이고, 조각은 그대로인 채 값만 바뀐다.

견주는 규칙은 둘이다.
1. 조각 표를 바꿀 때 매긴 번호가 그대로면 표시를 지운다(`rules.py`의 `replace_first_in_copy`).
2. 거기에 더해, 사본에 넣은 값이 조각 표에 쓴 값과 다르면 표시를 지우지 않는다. 남은 표시는 조각
   표의 값으로 다시 반영한다.

먼저 문서 하나에서 그 사이에 값을 한 번 바꾼다. 이어서 문서 300개를 프로세스 여섯이 둘씩 짝지어
나눠, 문서마다 한 쪽이 조각을 쓰는 때에 다른 쪽이 값을 한 번 바꾼다.
"""

import multiprocessing
import random
import time
from collections.abc import Callable, Sequence
from multiprocessing.sharedctypes import Synchronized
from multiprocessing.synchronize import Barrier

import httpx
import psycopg
import rules
from break_things import compare

DOCUMENTS = 300
PAIRS = 3


def value_now(connection: psycopg.Connection, document: int, *, lock: bool = False) -> int:
    row = connection.execute(
        "SELECT value FROM documents WHERE id = %s" + (" FOR UPDATE" if lock else ""), (document,)
    ).fetchone()
    assert row is not None
    return row[0]


def change_value(
    connection: psycopg.Connection, http: httpx.Client, document: int, value: int
) -> None:
    """갱신일만 바꾼 수집. 문서의 값과 이미 있는 조각의 값을 함께 고치고 표시를 남긴다."""
    with connection.transaction():
        connection.execute("UPDATE documents SET value = %s WHERE id = %s", (value, document))
        rules.mark(connection, document)
        connection.execute(
            "UPDATE chunks SET group_id = %s WHERE document_id = %s", (value, document)
        )
    rules.apply_mark(connection, http, document)


def write_document(
    connection: psycopg.Connection,
    http: httpx.Client,
    document: int,
    *,
    compare_values: bool,
    between: Callable[[], None] = lambda: None,
) -> bool:
    """색인 작업 하나. 사본에는 넣을 때의 값을, 조각 표에는 문서를 잠근 뒤의 값을 쓴다. 그사이 값이
    바뀌었는지를 낸다."""
    rules.lock(connection, document)
    try:
        rules.mark(connection, document)
        put = value_now(connection, document)
        rows = rules.new_chunks(document, random.randrange(1 << 30), put, 4)
        rules.put_points(http, rows)
        between()
        with connection.transaction():
            written = value_now(connection, document, lock=True)
            number = rules.write_chunks(
                connection, document, [(*row[:4], written, *row[5:]) for row in rows]
            )
        rules.delete_others(http, document, [row[0] for row in rows])
        if written == put or not compare_values:
            rules.clear_mark(connection, document, number)
        return written != put
    finally:
        rules.unlock(connection, document)


def write_all(
    documents: Sequence[int],
    together: Barrier,
    met: "Synchronized[int]",
    *,
    compare_values: bool,
) -> None:
    connection, http = rules.connect(), rules.client(timeout=30)
    for document in documents:
        together.wait()
        changed = write_document(connection, http, document, compare_values=compare_values)
        with met.get_lock():
            met.value += changed


def change_all(documents: Sequence[int], together: Barrier) -> None:
    connection, http = rules.connect(), rules.client(timeout=30)
    for document in documents:
        together.wait()
        time.sleep(random.uniform(0, 0.01))
        change_value(connection, http, document, 1)


def write_and_change(*, compare_values: bool) -> int:
    """문서마다 쓰기와 바꾸기를 한 번씩 겹쳐 돌린다. 넣고 쓰는 사이에 값이 바뀐 문서의 수를
    낸다."""
    met = multiprocessing.Value("i", 0)
    running: list[multiprocessing.Process] = []
    for pair in range(PAIRS):
        documents = range(pair, DOCUMENTS, PAIRS)
        together = multiprocessing.Barrier(2)
        running += [
            multiprocessing.Process(
                target=write_all,
                args=(documents, together, met),
                kwargs={"compare_values": compare_values},
            ),
            multiprocessing.Process(target=change_all, args=(documents, together)),
        ]
    for process in running:
        process.start()
    for process in running:
        process.join()
        assert process.exitcode == 0
    return met.value


def prepare(connection: psycopg.Connection, http: httpx.Client) -> None:
    connection.execute(rules.SCHEMA)
    connection.execute("DROP TABLE IF EXISTS documents")
    connection.execute("CREATE TABLE documents (id int PRIMARY KEY, value int NOT NULL)")
    connection.execute(
        "INSERT INTO documents SELECT n, 0 FROM generate_series(0, %s) AS n", (DOCUMENTS - 1,)
    )
    rules.create_collection(http)


def state(connection: psycopg.Connection, http: httpx.Client) -> str:
    left = connection.execute("SELECT count(*) FROM marks").fetchone()
    assert left is not None
    seen = compare(connection, http).replace("그룹이 다름", "값이 다름")
    return f"{seen}, 남은 표시 {left[0]}"


def main() -> None:
    connection, http = rules.connect(), rules.client(timeout=30)
    other = rules.connect()
    for name, compare_values in (("번호만 본다", False), ("넣은 값과 쓴 값도 견준다", True)):
        print(f"[{name}]")
        prepare(connection, http)
        write_document(
            connection,
            http,
            0,
            compare_values=compare_values,
            between=lambda: change_value(other, http, 0, 1),
        )
        print("문서 하나를 넣은 뒤 값을 바꿈:", state(connection, http))
        rules.drain(connection, http)
        print("남은 표시를 비운 뒤:", state(connection, http))

        prepare(connection, http)
        met = write_and_change(compare_values=compare_values)
        print(f"문서 {DOCUMENTS}개를 쓰며 바꿈: 넣고 쓰는 사이에 값이 바뀐 문서 {met}개")
        rules.drain(connection, http)
        print("남은 표시를 비운 뒤:", state(connection, http), flush=True)


if __name__ == "__main__":
    main()
