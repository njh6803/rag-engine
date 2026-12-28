"""Qdrant가 멈췄다 다시 뜨는 동안 무엇이라고 답하는지 본다.

컬렉션이 없다는 답(404)을 "검색 사본을 잃었다"로 읽어도 되는지 보려는 것이다. 다시 뜨는 도중에
있는 컬렉션을 없다고 답하면, 잃지 않은 사본을 처음부터 다시 채우게 된다. 조각이 든 컬렉션 하나를
두고 컨테이너를 두 가지 방법(다시 띄우기, 강제로 끄고 다시 띄우기)으로 껐다 켜면서 쉬지 않고 셋을
묻는다. 컬렉션의 상태, 조각의 수, 컬렉션의 목록이다.

쓰는 법: restart.py <컬렉션>
환경 변수: PROBE_QDRANT_URL, PROBE_QDRANT_CONTAINER
"""

import os
import subprocess
import sys
import threading
import time

import httpx

CONTAINER = os.environ["PROBE_QDRANT_CONTAINER"]
NAME = sys.argv[1]
WAYS = {
    "다시 띄우기": [["docker", "restart", CONTAINER]],
    "강제로 끄고 다시 띄우기": [
        ["docker", "kill", "--signal", "KILL", CONTAINER],
        ["docker", "start", CONTAINER],
    ],
}
http = httpx.Client(base_url=os.environ["PROBE_QDRANT_URL"], trust_env=False, timeout=5)


def ask() -> tuple[str, str, str]:
    """세 물음의 답을 짧은 글로 낸다."""
    try:
        state = str(http.get(f"/collections/{NAME}").status_code)
        counted = http.post(f"/collections/{NAME}/points/count", json={"exact": True})
        count = f"{counted.json()['result']['count']:,}개" if counted.is_success else "못 셈"
        listed = http.get("/collections").json()["result"]["collections"]
        there = "있음" if any(one["name"] == NAME for one in listed) else "없음"
    except httpx.HTTPError:
        return ("닿지 못함", "", "")
    return (state, count, f"목록에 {there}")


def main() -> None:
    for way, commands in WAYS.items():
        seen: list[tuple[float, tuple[str, str, str], int]] = []
        stop = threading.Event()
        began = time.perf_counter()

        def watch(seen=seen, stop=stop, began=began) -> None:
            while not stop.is_set():
                answer = ask()
                if seen and seen[-1][1] == answer:
                    seen[-1] = (*seen[-1][:2], seen[-1][2] + 1)
                else:
                    seen.append((time.perf_counter() - began, answer, 1))
                time.sleep(0.002)

        thread = threading.Thread(target=watch)
        thread.start()
        time.sleep(0.5)
        for command in commands:
            subprocess.run(command, check=True, capture_output=True)
        time.sleep(4)
        stop.set()
        thread.join()
        print(f"{way}")
        for at, answer, times in seen:
            print(f"  {at:.2f}초부터 {times:,}번: {' / '.join(part for part in answer if part)}")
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
