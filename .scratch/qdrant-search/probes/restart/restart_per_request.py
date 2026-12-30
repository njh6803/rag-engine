"""Qdrant가 다시 뜨는 동안의 답을 요청마다 상태 번호로 적는다(qdrant-search 11).

앞의 `restart.py`는 요청 셋을 한 묶음으로 적어, 도중에 끊긴 묶음에서 끝난 요청의 상태 번호가 남지
않았다. 여기서는 요청마다 상태 번호를 적고, 사본을 잃었다고 읽는 자리인 넣기와 지우기도 함께 묻는다.
컨테이너를 두 가지 방법(다시 띄우기, 강제로 끄고 다시 띄우기)으로 방법마다 `ROUNDS`번씩 껐다 켠다.

쓰는 법: restart_per_request.py <컬렉션>
환경 변수: PROBE_QDRANT_URL, PROBE_QDRANT_API_KEY, PROBE_QDRANT_CONTAINER
"""

import os
import subprocess
import sys
import threading
import time
import uuid
from collections import Counter
from collections.abc import Callable

import httpx

CONTAINER = os.environ["PROBE_QDRANT_CONTAINER"]
NAME = sys.argv[1]
ROUNDS = 3
WAYS = {
    "다시 띄우기": [["docker", "restart", CONTAINER]],
    "강제로 끄고 다시 띄우기": [
        ["docker", "kill", "--signal", "KILL", CONTAINER],
        ["docker", "start", CONTAINER],
    ],
}
http = httpx.Client(
    base_url=os.environ["PROBE_QDRANT_URL"],
    headers={"api-key": os.environ["PROBE_QDRANT_API_KEY"]},
    trust_env=False,
    timeout=5,
)
# 재는 동안 넣고 지우는 점. 있던 조각은 건드리지 않는다.
POINT = str(uuid.uuid4())


def info() -> httpx.Response:
    return http.get(f"/collections/{NAME}")


def count() -> httpx.Response:
    return http.post(f"/collections/{NAME}/points/count", json={"exact": True})


def listing() -> httpx.Response:
    return http.get("/collections")


def upsert() -> httpx.Response:
    point = {
        "id": POINT,
        "vector": {"dense": [0.001] * 1024, "words": {"indices": [1], "values": [1.0]}},
        "payload": {"document": POINT},
    }
    return http.put(f"/collections/{NAME}/points?wait=true", json={"points": [point]})


def delete() -> httpx.Response:
    condition = {"must": [{"key": "document", "match": {"value": POINT}}]}
    return http.post(f"/collections/{NAME}/points/delete?wait=true", json={"filter": condition})


REQUESTS: dict[str, Callable[[], httpx.Response]] = {
    "컬렉션 정보": info,
    "조각 수": count,
    "목록": listing,
    "넣기": upsert,
    "지우기": delete,
}


def answer(kind: str) -> str:
    """요청 하나의 답. 상태 번호에, 200이면 읽은 값을 붙인다."""
    try:
        response = REQUESTS[kind]()
    except httpx.HTTPError as error:
        return f"닿지 못함({type(error).__name__})"
    if not response.is_success:
        return str(response.status_code)
    result = response.json()["result"]
    if kind == "조각 수":
        return f"200 {result['count'] // 100 * 100:,}개 남짓"
    if kind == "목록":
        there = any(one["name"] == NAME for one in result["collections"])
        return f"200 목록에 {'있음' if there else '없음'}"
    if kind in ("넣기", "지우기"):
        return f"200 {result['status']}"
    return "200"


def watch(
    seen: dict[str, list[tuple[float, str, int]]], stop: threading.Event, began: float
) -> None:
    while not stop.is_set():
        for kind in REQUESTS:
            got = answer(kind)
            runs = seen[kind]
            if runs and runs[-1][1] == got:
                runs[-1] = (runs[-1][0], got, runs[-1][2] + 1)
            else:
                runs.append((time.perf_counter() - began, got, 1))
        time.sleep(0.002)


def wait_until_ready() -> None:
    while answer("컬렉션 정보") != "200":
        time.sleep(0.1)


def main() -> None:
    totals: Counter[str] = Counter()
    for way, commands in WAYS.items():
        for round_number in range(1, ROUNDS + 1):
            wait_until_ready()
            seen: dict[str, list[tuple[float, str, int]]] = {kind: [] for kind in REQUESTS}
            stop = threading.Event()
            thread = threading.Thread(target=watch, args=(seen, stop, time.perf_counter()))
            thread.start()
            time.sleep(0.5)
            for command in commands:
                subprocess.run(command, check=True, capture_output=True)
            time.sleep(6)
            stop.set()
            thread.join()
            print(f"{way} {round_number}번째")
            for kind, runs in seen.items():
                line = ", ".join(f"{at:.2f}초부터 {got} {times:,}번" for at, got, times in runs)
                print(f"  {kind}: {line}")
                for _, got, times in runs:
                    totals[got] += times
    wait_until_ready()
    print("답마다 모두")
    for got, times in sorted(totals.items()):
        print(f"  {got}: {times:,}번")
    print(f"404를 받은 요청: {totals['404']}번")
    print(
        subprocess.run(
            ["docker", "inspect", "--format", "{{.Config.Image}}", CONTAINER],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
    )


if __name__ == "__main__":
    main()
