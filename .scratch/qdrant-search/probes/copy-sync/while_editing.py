"""문서를 계속 고치는 동안 그 문서를 계속 찾는다.

문서 하나를 정한 시간 동안 쉬지 않고 새 개정으로 바꾸고, 검색하는 쪽 넷이 그 문서를 쉬지 않고
찾는다. 검색마다 셋을 센다. 문서가 아예 없음, 조각이 모자람, 두 개정이 섞임. 한 번에 받는 조각이
50개라, 문서의 조각이 그보다 많으면 고치는 동안 확인에서 빠질 조각이 50개를 모두 차지할 수 있다.
견주는 것은 넷이다. 커밋한 뒤 사본에 넣기, 사본에 먼저 넣기, 거기에 더해 빠진 조각이 있으면 같은
수로 한 번 더 찾기, 거기에 더해 맞는 조각이 찰 때까지 받는 수를 늘려 다시 찾기.

쓰는 법: while_editing.py [문서의 조각 수, 기본 6]. 차례는 `probes/README.md`의 "맞추기 시험의
차례"에 있다(`run.sh up`으로 시험용 컨테이너를 먼저 띄운다).
"""

import sys
import threading
import time
from collections.abc import Callable

import rules

SECONDS = 6
CHUNKS = int(sys.argv[1]) if len(sys.argv) > 1 else 6
WORD = "문서1"


def once(connection, http) -> tuple[rules.Found, int]:
    return rules.search_once(connection, http, WORD)[0], 0


def twice(connection, http) -> tuple[rules.Found, int]:
    found, dropped = rules.search_once(connection, http, WORD)
    if not dropped:
        return found, 0
    return rules.search_once(connection, http, WORD)[0], 1


def until_full(connection, http) -> tuple[rules.Found, int]:
    return rules.search_until_full(connection, http, WORD)


def run(replace: Callable[..., None], search: Callable[..., tuple[rules.Found, int]]) -> str:
    stop = threading.Event()
    counts = {"검색": 0, "없음": 0, "모자람": 0, "섞임": 0, "다시": 0}
    guard = threading.Lock()
    edits = [0]

    def editor() -> None:
        connection, http = rules.connect(), rules.client()
        edition = 1
        while not stop.is_set():
            edition += 1
            replace(connection, http, 1, rules.new_chunks(1, edition, 1, CHUNKS))
            edits[0] += 1

    def searcher() -> None:
        connection, http = rules.connect(), rules.client()
        while not stop.is_set():
            found, again = search(connection, http)
            with guard:
                counts["검색"] += 1
                counts["다시"] += again
                counts["없음"] += not found
                counts["모자람"] += 0 < len(found) < min(CHUNKS, rules.WANTED)
                counts["섞임"] += len({edition for edition, _ in found}) > 1

    threads = [
        threading.Thread(target=editor),
        *(threading.Thread(target=searcher) for _ in range(4)),
    ]
    for thread in threads:
        thread.start()
    time.sleep(SECONDS)
    stop.set()
    for thread in threads:
        thread.join()
    return f"고침 {edits[0]:>4}번, " + ", ".join(
        f"{name} {value}" for name, value in counts.items()
    )


def main() -> None:
    connection, http = rules.connect(), rules.client()
    connection.execute(rules.SCHEMA)
    rules.create_collection(http)
    for document in range(1, 301):
        rules.replace_after_commit(connection, http, document, rules.new_chunks(document, 1, 1, 6))
    print(f"# 고치는 문서의 조각 {CHUNKS}개")
    for name, replace, search in (
        ("커밋한 뒤 사본에 넣기", rules.replace_after_commit, once),
        ("사본에 먼저 넣기", rules.replace_first_in_copy, once),
        ("사본에 먼저 넣기 + 같은 수로 한 번 더 찾기", rules.replace_first_in_copy, twice),
        ("사본에 먼저 넣기 + 찰 때까지 늘려 찾기", rules.replace_first_in_copy, until_full),
    ):
        print(f"{name}: {run(replace, search)}", flush=True)


if __name__ == "__main__":
    main()
