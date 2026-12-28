"""Qdrant에 닿는데 요청이 거절되는 때마다 무엇이라고 답하는지 본다.

디스크가 찬 것은 저장 폴더를 크기를 정한 메모리 디스크에 두어 흉내 낸다. 띄운 컨테이너는 끝나면
지운다.

쓰는 법: refusals.py
"""

import random
import subprocess
import time

import httpx

NAME, KEY, PORT, IMAGE = "probe-refusals", "probe-key", 16398, "qdrant/qdrant:v1.20.0-unprivileged"
MEBIBYTES, FILLER, DIMENSIONS, BATCH = 400, 240, 1024, 200
http = httpx.Client(
    base_url=f"http://127.0.0.1:{PORT}", headers={"api-key": KEY}, trust_env=False, timeout=30
)


def docker(*words: str) -> str:
    done = subprocess.run(["docker", *words], capture_output=True, text=True, check=False)
    return (done.stdout + done.stderr).strip()


def start() -> None:
    docker("rm", "-fv", NAME)
    options = [
        *("--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges"),
        *("--tmpfs", "/tmp", "--tmpfs", f"/qdrant/storage:size={MEBIBYTES}m,uid=1000,gid=1000"),
        *("-e", f"QDRANT__SERVICE__API_KEY={KEY}", "-e", "QDRANT__TELEMETRY_DISABLED=true"),
        *("-e", "QDRANT__STORAGE__SNAPSHOTS_PATH=/qdrant/storage/snapshots"),
        *("-e", "QDRANT__STORAGE__TEMP_PATH=/tmp"),
    ]
    docker("run", "-d", "--name", NAME, "-p", f"127.0.0.1:{PORT}:6333", *options, IMAGE)
    until = time.monotonic() + 30
    while time.monotonic() < until:
        try:
            if http.get("/readyz").status_code == 200:
                fill = f"head -c {FILLER}M /dev/zero > /qdrant/storage/filler"
                print(docker("exec", NAME, "bash", "-c", fill), end="")
                return
        except httpx.HTTPError:
            time.sleep(0.2)
    raise TimeoutError("Qdrant가 뜨지 않았다")


def show(label: str, answer: httpx.Response) -> None:
    print(f"{label}: {answer.status_code} {' '.join(answer.text.split())[:230]}", flush=True)


def points(size: int, count: int = 1) -> dict[str, object]:
    return {
        "points": [
            {"id": random.getrandbits(60), "vector": {"dense": [random.random()] * size}}
            for _ in range(count)
        ]
    }


def put(name: str, body: dict[str, object], **more: object) -> httpx.Response:
    return http.put(f"/collections/{name}/points", params={"wait": "true"}, json=body, **more)


def main() -> None:
    start()
    shape = {"vectors": {"dense": {"size": DIMENSIONS, "distance": "Cosine"}}}
    show("컬렉션을 만듦", http.put("/collections/one", json=shape))
    show("있는 이름으로 또 만듦", http.put("/collections/one", json=shape))
    show("키가 틀림", put("one", points(DIMENSIONS), headers={"api-key": "wrong"}))
    show("없는 컬렉션에 넣음", put("none", points(DIMENSIONS)))
    ask = {"query": [0.1] * DIMENSIONS, "using": "dense", "limit": 5}
    show("없는 컬렉션에 물음", http.post("/collections/none/points/query", json=ask))
    show("없는 컬렉션을 지움", http.delete("/collections/none"))
    show("벡터의 숫자 개수가 다름", put("one", points(8)))
    show("요청의 모양이 틀림", put("one", {"points": "x"}))
    put_ok = 0
    while (answer := put("one", points(DIMENSIONS, BATCH))).status_code == 200 and put_ok < 500:
        put_ok += 1
    show(
        f"디스크(남은 자리 {MEBIBYTES - FILLER}MiB)가 찰 때까지 넣음({put_ok * BATCH:,}개 뒤)",
        answer,
    )
    show("한 번 더 넣음", put("one", points(DIMENSIONS, BATCH)))
    show("그때의 검색", http.post("/collections/one/points/query", json=ask))
    show("그때의 지우기", http.post("/collections/one/points/delete", json={"points": [1]}))
    show("그때 새 컬렉션 만들기", http.put("/collections/two", json=shape))
    show("그때의 건강 확인", http.get("/readyz"))
    info = http.get("/collections/one").json().get("result", {})
    print(f"그때의 컬렉션 상태: {info.get('status')}, {info.get('optimizer_status')}")
    # 컨테이너를 그대로 둔 채, 처음에 자리만 차지하게 둔 파일을 지워 자리를 낸다.
    print(f"자리를 {FILLER}MiB 냄: {docker('exec', NAME, 'rm', '/qdrant/storage/filler') or '됨'}")
    show("자리를 낸 직후 다시 넣음", put("one", points(DIMENSIONS, BATCH)))
    show("자리를 낸 직후 지우기", http.post("/collections/one/points/delete", json={"points": [1]}))
    docker("rm", "-fv", NAME)


if __name__ == "__main__":
    main()
