"""문서를 계속 고치는 동안 그 문서를 계속 찾는다.

문서 하나(조각 6개)를 정한 시간 동안 쉬지 않고 새 개정으로 바꾸고, 검색하는 쪽 넷이 그 문서를 쉬지
않고 찾는다. 검색마다 셋을 센다. 문서가 아예 없음, 조각이 모자람, 두 개정이 섞임.
차례 둘(커밋한 뒤 사본에 넣기, 사본에 먼저 넣기)과, 확인에서 빠진 조각이 있으면 한 번 더 찾기를
견준다.

쓰는 법은 `probes/README.md`의 "맞추기 시험의 차례"에 있다(`run.sh up`으로 시험용 컨테이너를
먼저 띄운다).
"""

import sys
import threading
import time

import rules

SECONDS = 6
CHUNKS = 6
WORD = "문서1"


def run(*, first_in_copy: bool, search_again: bool) -> str:
    stop = threading.Event()
    counts = {"검색": 0, "없음": 0, "모자람": 0, "섞임": 0, "다시": 0}
    guard = threading.Lock()
    edits = [0]

    def editor() -> None:
        connection, http = rules.connect(), rules.client()
        edition = 1
        replace = rules.replace_first_in_copy if first_in_copy else rules.replace_after_commit
        while not stop.is_set():
            edition += 1
            replace(connection, http, 1, rules.new_chunks(1, edition, 1, CHUNKS))
            edits[0] += 1

    def searcher() -> None:
        connection, http = rules.connect(), rules.client()
        while not stop.is_set():
            found, dropped = rules.search_once(connection, http, WORD)
            again = 0
            while search_again and dropped and again < 1:
                found, dropped = rules.search_once(connection, http, WORD)
                again += 1
            with guard:
                counts["검색"] += 1
                counts["다시"] += again
                counts["없음"] += not found
                counts["모자람"] += 0 < len(found) < CHUNKS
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
        rules.replace_after_commit(
            connection, http, document, rules.new_chunks(document, 1, 1, CHUNKS)
        )
    for first_in_copy, search_again, name in (
        (False, False, "커밋한 뒤 사본에 넣기"),
        (True, False, "사본에 먼저 넣기"),
        (True, True, "사본에 먼저 넣기 + 빠진 조각이 있으면 한 번 더 찾기"),
    ):
        print(f"{name}: {run(first_in_copy=first_in_copy, search_again=search_again)}")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
