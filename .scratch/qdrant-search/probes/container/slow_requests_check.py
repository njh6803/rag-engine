"""Qdrant의 "느린 요청 목록"(/profiler/slow_requests)에 느린 질문의 내용이 남는지 본다.

컨테이너가 쓸 수 있는 CPU를 조여 실제로 느린 질문을 만든 뒤 목록과 로그를 읽는다. 찾는 표시는 낱말
번호 777000111과 그룹 이름 marker-group이다. 컨테이너가 60초 안에 뜨지 않거나 도커 명령이 실패하면
멈추고, 어떻게 끝나든 컨테이너를 지운다.
"""

import json
import random
import subprocess
import time

import httpx

NAME = "qdrant-slow-check"
IMAGE = "qdrant/qdrant:v1.20.0-unprivileged"
MARKS = ("777000111", "marker-group", "0.123456")


def docker(*command: str) -> str:
    done = subprocess.run(["docker", *command], check=False, capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(f"docker {command[0]}: {done.stderr.strip()}")
    return done.stdout + done.stderr


def wait_until_ready(http: httpx.Client) -> None:
    until = time.monotonic() + 60
    last = "답이 없음"
    while time.monotonic() < until:
        try:
            answer = http.get("/readyz", timeout=2)
            if answer.is_success:
                return
            last = f"상태 {answer.status_code}"
        except httpx.HTTPError as error:
            last = repr(error)
        time.sleep(0.3)
    raise TimeoutError(f"Qdrant가 60초 안에 뜨지 않았다. 마지막으로 받은 것: {last}")


def main() -> None:
    docker("rm", "-fv", NAME)
    try:
        check()
    finally:
        docker("rm", "-fv", NAME)


def check() -> None:
    docker(
        *("run", "-d", "--name", NAME, "-p", "127.0.0.1:16398:6333", "--cpus", "4"),
        *("--tmpfs", "/qdrant/storage:uid=1000,gid=1000", "--tmpfs", "/tmp"),
        *("-e", "QDRANT__SERVICE__API_KEY=probe-key", "-e", "QDRANT__TELEMETRY_DISABLED=true"),
        *("-e", "QDRANT__STORAGE__SNAPSHOTS_PATH=/qdrant/storage/snapshots"),
        *("-e", "QDRANT__STORAGE__TEMP_PATH=/tmp", IMAGE),
    )
    http = httpx.Client(
        base_url="http://127.0.0.1:16398",
        headers={"api-key": "probe-key"},
        trust_env=False,
        timeout=60,
    )
    wait_until_ready(http)
    http.put(
        "/collections/chunks_probe",
        json={
            "vectors": {"dense": {"size": 256, "distance": "Cosine"}},
            "sparse_vectors": {"words": {"modifier": "idf"}},
        },
    ).raise_for_status()
    for start in range(0, 8000, 1000):
        points = [
            {
                "id": number,
                "vector": {
                    "dense": [random.random() for _ in range(256)],
                    "words": {"indices": [777000111, number + 1], "values": [1.0, 1.0]},
                },
                "payload": {"group": "marker-group"},
            }
            for number in range(start, start + 1000)
        ]
        http.put(
            "/collections/chunks_probe/points", params={"wait": "true"}, json={"points": points}
        ).raise_for_status()
    question = {
        "searches": [
            {
                "query": [0.123456, *[0.5] * 255],
                "using": "dense",
                "limit": 50,
                "params": {"exact": True},
                "filter": {"must": [{"key": "group", "match": {"value": "marker-group"}}]},
            },
            {"query": {"indices": [777000111], "values": [1.0]}, "using": "words", "limit": 50},
        ]
    }
    for cpus in ("4", "0.01"):
        docker("update", "--cpus", cpus, NAME)
        took = []
        try:
            for _ in range(4):
                began = time.perf_counter()
                http.post(
                    "/collections/chunks_probe/points/query/batch", json=question
                ).raise_for_status()
                took.append(time.perf_counter() - began)
        finally:
            docker("update", "--cpus", "4", NAME)
        time.sleep(1.5)
        listed = http.get("/profiler/slow_requests").json()["result"]["requests"]
        text = json.dumps(listed)
        found = [mark for mark in MARKS if mark in text]
        print(
            f"CPU {cpus}: 질문 네 번에 걸린 시간 {', '.join(f'{one:.2f}초' for one in took)}."
            f" 목록에 {len(listed)}건, 그 안에 든 표시 {found or '없음'}"
        )
        if listed:
            print("  목록 한 건:", text[:600])
    logs = docker("logs", NAME)
    marked = [mark for mark in MARKS if mark in logs]
    print(f"로그 {len(logs.splitlines())}줄, 표시가 든 것 {marked or '없음'}")


if __name__ == "__main__":
    main()
