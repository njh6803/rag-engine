"""색인 버전마다 컬렉션을 하나씩 두면 메모리가 얼마나 드는지 잰다. 컬렉션마다 조각 100개를
넣는다."""

import random
import subprocess
import time

import httpx
import rules


def memory() -> str:
    text = subprocess.run(
        ["docker", "stats", "--no-stream", "--format", "{{.MemUsage}}", "sync-qd"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    return text.split("/")[0].strip()


def main() -> None:
    http = rules.client(timeout=60)
    for info in http.get("/collections").json()["result"]["collections"]:
        http.delete(f"/collections/{info['name']}")
    subprocess.run(["docker", "restart", "sync-qd"], check=True, capture_output=True)
    while True:
        try:
            if http.get("/readyz").is_success:
                break
        except httpx.HTTPError:
            pass
        time.sleep(0.2)
    print("컬렉션 0개:", memory(), flush=True)
    made = 0
    for target in (10, 50):
        began = time.perf_counter()
        while made < target:
            made += 1
            rules.COLLECTION = f"many_{made}"
            rules.create_collection(http)
            rules.put_points(http, rules.new_chunks(made, 1, 1, 100))
        took = time.perf_counter() - began
        print(f"컬렉션 {made}개: {memory()} (더 만드는 데 {took:.1f}초)", flush=True)
    began = time.perf_counter()
    for number in range(1, made + 1):
        http.delete(f"/collections/many_{number}").raise_for_status()
    print(f"컬렉션 {made}개를 모두 지우는 데 {time.perf_counter() - began:.1f}초")


if __name__ == "__main__":
    random.seed(1)
    main()
