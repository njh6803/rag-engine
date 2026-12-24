"""작업자와 Qdrant를 일부러 죽이면서 문서를 고치고, 지우고, 그룹을 옮긴다. 끝나고 둘을 대
본다.

작업자 프로세스 여섯이 문서 200개를 마구 바꾼다. 그동안 아무 작업자나 골라 강제로 죽이고(SIGKILL)
다시 띄우며, 가운데에 Qdrant 컨테이너를 강제로 죽였다가 다시 띄운다. 검색하는 쪽 둘은 끝까지
찾으면서 지운 문서나 옮긴 그룹의 조각이 결과에 드는지 본다. 끝에 남은 표시를 비우고 PostgreSQL과
Qdrant의 조각을 하나씩 대 본다.
"""

import multiprocessing
import os
import random
import signal
import subprocess
import threading
import time

import httpx
import psycopg
import rules

DOCUMENTS = 200
WORKERS = 6
SECONDS = 24


def move_group(
    connection: psycopg.Connection, http: httpx.Client, document: int, group: int
) -> None:
    with connection.transaction():
        rules.mark(connection, document)
        connection.execute(
            "UPDATE chunks SET group_id = %s WHERE document_id = %s", (group, document)
        )
    try:
        rules.apply_mark(connection, http, document)
    except httpx.HTTPError:
        pass


def remove(connection: psycopg.Connection, http: httpx.Client, document: int) -> None:
    rules.write_chunks(connection, document, [])
    try:
        rules.apply_mark(connection, http, document)
    except httpx.HTTPError:
        pass


def worker(seed: int) -> None:
    random.seed(seed)
    connection, http = rules.connect(), rules.client(timeout=2)
    while True:
        document = random.randrange(DOCUMENTS)
        kind = random.random()
        if kind < 0.6:
            rows = rules.new_chunks(
                document, random.randrange(1 << 30), random.randrange(4), random.randrange(1, 9)
            )
            rules.replace_first_in_copy(connection, http, document, rows)
        elif kind < 0.8:
            move_group(connection, http, document, random.randrange(4))
        elif kind < 0.9:
            remove(connection, http, document)
        else:
            waiting = connection.execute(
                "SELECT document_id FROM marks ORDER BY number LIMIT 5"
            ).fetchall()
            for (left,) in waiting:
                try:
                    rules.apply_mark(connection, http, left)
                except httpx.HTTPError:
                    break


def searcher(stop: threading.Event, seen: dict[str, int]) -> None:
    """그룹 0만 볼 수 있는 사람으로 찾는다. 확인하는 문장이 그룹과 지금 있는 조각을 다시 본다."""
    connection, http = rules.connect(), rules.client(timeout=2)
    while not stop.is_set():
        try:
            answer = http.post(
                f"/collections/{rules.COLLECTION}/points/query",
                json={
                    "query": {"indices": [rules.word_number("공통")], "values": [1.0]},
                    "using": "words",
                    "limit": 50,
                    "filter": {"must": [{"key": "group", "match": {"value": 0}}]},
                },
            )
            answer.raise_for_status()
        except httpx.HTTPError:
            seen["Qdrant가 멈춰 오류로 답한 검색"] += 1
            time.sleep(0.05)
            continue
        ids = [point["id"] for point in answer.json()["result"]["points"]]
        kept = connection.execute(
            "SELECT count(*) FROM chunks WHERE id = ANY(%s::uuid[]) AND group_id = 0", (ids,)
        ).fetchone()
        assert kept is not None
        seen["답한 검색"] += 1
        seen["확인에서 빠진 조각"] += len(ids) - kept[0]


def docker(*words: str) -> None:
    subprocess.run(["docker", *words], check=True, capture_output=True)


def wait_ready() -> float:
    began = time.perf_counter()
    http = rules.client(timeout=1)
    while True:
        try:
            if http.get("/readyz").is_success:
                return time.perf_counter() - began
        except httpx.HTTPError:
            pass
        time.sleep(0.05)


def compare(connection: psycopg.Connection, http: httpx.Client) -> str:
    original, copy = rules.original_content(connection), rules.copy_content(http)
    missing = original.keys() - copy.keys()
    extra = copy.keys() - original.keys()
    moved = [key for key in original.keys() & copy.keys() if original[key] != copy[key]]
    return (
        f"원본 {len(original)}개, 사본 {len(copy)}개, 사본에 없음 {len(missing)},"
        f" 사본에만 있음 {len(extra)}, 그룹이 다름 {len(moved)}"
    )


def main() -> None:
    connection, http = rules.connect(), rules.client()
    connection.execute(rules.SCHEMA)
    rules.create_collection(http)
    for document in range(DOCUMENTS):
        rules.write_chunks(connection, document, rules.new_chunks(document, 0, document % 4, 4))
    rules.drain(connection, http)
    print("시작:", compare(connection, http), flush=True)

    seeds = iter(range(1, 10_000))
    running = [multiprocessing.Process(target=worker, args=(next(seeds),)) for _ in range(WORKERS)]
    for process in running:
        process.start()
    stop = threading.Event()
    seen = {"답한 검색": 0, "Qdrant가 멈춰 오류로 답한 검색": 0, "확인에서 빠진 조각": 0}
    searchers = [threading.Thread(target=searcher, args=(stop, seen)) for _ in range(2)]
    for thread in searchers:
        thread.start()

    killed = 0
    began = time.perf_counter()
    down_at, up_at = SECONDS / 3, SECONDS * 2 / 3
    state = "돌고 있음"
    while (now := time.perf_counter() - began) < SECONDS:
        time.sleep(random.uniform(0.05, 0.3))
        victim = random.randrange(WORKERS)
        process = running[victim]
        assert process.pid is not None
        os.kill(process.pid, signal.SIGKILL)
        process.join()
        killed += 1
        running[victim] = multiprocessing.Process(target=worker, args=(next(seeds),))
        running[victim].start()
        if state == "돌고 있음" and now > down_at:
            docker("kill", "sync-qd")
            state = "멈춤"
        elif state == "멈춤" and now > up_at:
            left = connection.execute("SELECT count(*) FROM marks").fetchone()
            docker("start", "sync-qd")
            took = wait_ready()
            assert left is not None
            print(
                f"Qdrant를 {up_at - down_at:.0f}초 멈춰 둔 동안 밀린 문서 {left[0]}개,"
                f" 다시 띄운 뒤 {took:.1f}초에 응답",
                flush=True,
            )
            state = "다시 돌고 있음"
    for process in running:
        assert process.pid is not None
        os.kill(process.pid, signal.SIGKILL)
        process.join()
    stop.set()
    for thread in searchers:
        thread.join()
    left = connection.execute("SELECT count(*) FROM marks").fetchone()
    assert left is not None
    print(f"작업자를 {killed + WORKERS}번 강제로 죽임. 남은 표시 {left[0]}개", flush=True)
    print("남은 표시를 비우기 전:", compare(connection, http), flush=True)
    began = time.perf_counter()
    rules.drain(connection, http)
    print(f"남은 표시를 비운 뒤({time.perf_counter() - began:.1f}초):", compare(connection, http))
    print("검색:", ", ".join(f"{name} {value}" for name, value in seen.items()))


if __name__ == "__main__":
    main()
