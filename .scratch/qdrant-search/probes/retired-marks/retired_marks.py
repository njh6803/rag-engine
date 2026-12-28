"""색인 버전이 물러나는 순간에 조각을 쓰던 작업이 그 버전에 반영 대기 표시를 남기는지 본다.

버전 하나를 물러나게 하는 쪽과 그 버전에 표시를 남기는 쪽 넷을 한꺼번에 돌리는 일을 되풀이하고,
물러난 버전에 남은 표시를 센다. 물러나게 하는 쪽은 버전을 물러난 버전으로 고친 뒤 같은
트랜잭션에서 그 버전의 표시를 지운다. 표시를 남기는 쪽의 규칙 둘을 견준다.

- 잠그지 않음: 버전이 살아 있는지 읽고 나서 표시를 넣는다.
- 버전의 행을 잠금: 살아 있는 버전의 행을 함께 읽는 잠금(`FOR SHARE`)으로 잡으며 표시를 넣는다.

쓰는 법: retired_marks.py
환경 변수: PROBE_DATABASE_URL(빈 데이터베이스)
"""

import os
import random
import threading
import time

import psycopg

DATABASE = os.environ["PROBE_DATABASE_URL"]
ROUNDS, WRITERS = 1500, 4
SCHEMA = """
DROP TABLE IF EXISTS versions, marks;
DROP SEQUENCE IF EXISTS mark_numbers;
CREATE SEQUENCE mark_numbers;
CREATE TABLE versions (id int PRIMARY KEY, status text NOT NULL);
CREATE TABLE marks (document_id int, version_id int, number bigint NOT NULL,
  PRIMARY KEY (document_id, version_id));
"""
INSERT = "INSERT INTO marks SELECT %s, id, nextval('mark_numbers') FROM versions WHERE id = %s"
LOCKED = INSERT + " AND status = 'live' FOR SHARE"


def without_lock(connection: psycopg.Connection, document: int, version: int) -> int:
    row = connection.execute("SELECT status FROM versions WHERE id = %s", (version,)).fetchone()
    assert row is not None
    if row[0] != "live":
        return 0
    return connection.execute(INSERT, (document, version)).rowcount


def with_lock(connection: psycopg.Connection, document: int, version: int) -> int:
    return connection.execute(LOCKED, (document, version)).rowcount


RULES = {"잠그지 않음": without_lock, "버전의 행을 잠금": with_lock}


def pause(seconds: float) -> None:
    time.sleep(random.random() * seconds)


def main() -> None:
    with psycopg.connect(DATABASE, autocommit=True) as watcher:
        for name, rule in RULES.items():
            watcher.execute(SCHEMA)
            watcher.execute(
                "INSERT INTO versions SELECT v, 'live' FROM generate_series(1, %s) v", (ROUNDS,)
            )
            gate = threading.Barrier(WRITERS + 1)
            written = [0] * WRITERS

            def write(at: int, rule=rule, gate=gate, written=written) -> None:
                with psycopg.connect(DATABASE, autocommit=True) as connection:
                    for version in range(1, ROUNDS + 1):
                        gate.wait()
                        pause(0.003)
                        with connection.transaction():
                            written[at] += rule(connection, at, version)
                            pause(0.002)

            threads = [threading.Thread(target=write, args=(at,)) for at in range(WRITERS)]
            for thread in threads:
                thread.start()
            with psycopg.connect(DATABASE, autocommit=True) as connection:
                for version in range(1, ROUNDS + 1):
                    gate.wait()
                    pause(0.004)
                    with connection.transaction():
                        connection.execute(
                            "UPDATE versions SET status = 'retired' WHERE id = %s", (version,)
                        )
                        connection.execute("DELETE FROM marks WHERE version_id = %s", (version,))
            for thread in threads:
                thread.join()
            left = watcher.execute("SELECT count(*) FROM marks").fetchone()
            assert left is not None
            tried = ROUNDS * WRITERS
            print(
                f"{name}: 버전 {ROUNDS:,}개를 물렸다. 표시를 남기려 한 {tried:,}번 가운데"
                f" {sum(written):,}번은 살아 있을 때라 남겼고 {tried - sum(written):,}번은 이미"
                f" 물러나 남기지 않았다. 다 끝난 뒤 물러난 버전에 남은 표시 {left[0]:,}개",
                flush=True,
            )


if __name__ == "__main__":
    main()
