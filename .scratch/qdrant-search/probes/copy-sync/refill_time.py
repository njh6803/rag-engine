"""실제 크기의 벡터(1,024개 숫자)로, 모든 문서에 표시를 하고 문서마다 하나씩 다시 채우는
시간을 잰다.

문서 500개에 조각 20개씩, 모두 10,000개다. 한 프로세스가 차례로 채울 때와 넷이 나눠 채울 때를
견준다.
"""

import multiprocessing
import time

import rules
from break_things import compare
from lose_copy import mark_all

DOCUMENTS, CHUNKS = 500, 20


def helper() -> None:
    connection, http = rules.connect(), rules.client(timeout=60)
    while True:
        waiting = connection.execute(
            "SELECT document_id FROM marks ORDER BY random() LIMIT 20"
        ).fetchall()
        if not waiting:
            return
        for (document,) in waiting:
            rules.apply_mark(connection, http, document)


def main() -> None:
    connection, http = rules.connect(), rules.client(timeout=60)
    connection.execute(rules.SCHEMA)
    # 난수 벡터를 문서마다 새로 만들지 않고 데이터베이스가 만들게 해 준비 시간을 줄인다.
    connection.execute(
        "INSERT INTO chunks SELECT gen_random_uuid(), d, 0, o, mod(d, 4),"
        " ARRAY['공통', '문서' || d], (SELECT array_agg((random() - 0.5)::real)"
        " FROM generate_series(1, %s) WHERE d + o >= 0)"
        " FROM generate_series(1, %s) AS d, generate_series(1, %s) AS o",
        (rules.DIMENSIONS, DOCUMENTS, CHUNKS),
    )
    for workers in (1, 4):
        rules.create_collection(http)
        mark_all(connection)
        began = time.perf_counter()
        helpers = [multiprocessing.Process(target=helper) for _ in range(workers)]
        for process in helpers:
            process.start()
        for process in helpers:
            process.join()
        took = time.perf_counter() - began
        failed = [process.exitcode for process in helpers if process.exitcode != 0]
        if failed:
            raise RuntimeError(f"채우던 프로세스가 실패했다. 종료 코드 {failed}")
        total = DOCUMENTS * CHUNKS
        print(
            f"{workers}개 프로세스: 조각 {total:,}개를 {took:.1f}초(초당 {total / took:.0f}개)."
            f" {compare(connection, http)}",
            flush=True,
        )


if __name__ == "__main__":
    main()
