# test-mutate-docstring-missing-probe: `tests/tools/test_mutate.py`의 `_쓰기를_막는다` 독스트링이 이 저장소에 없는 프로브를 근거로 든다

**상태:** 열림
**어디로:** `tests/tools/test_mutate.py`(`_쓰기를_막는다`의 독스트링. 없는 프로브 `.scratch/harness/probes/mutate_as_root.sh`를 가리키는 인용을 걷거나, 같은 것을 다시 내는 프로브를 이 저장소에 둔다)
**승인:** 자체 승인 2026-12-23, 1회차(고침이라 사건 하나로 반영한다. 시험 하나를 고치는 티켓의 범위 밖이라 그 세션에서 반영하지 않았다), 일지 2026-12-23-0055-rewrap-write-failure-test-as-root.md, ADR 불필요

rewrap-write-failure-test-as-root 세션의 셀프 리뷰 표준 축이 diff 밖에서 봤다. 그 독스트링은 "대기열 80, `.scratch/harness/probes/mutate_as_root.sh`"를 근거로 드는데, 그 파일은 이 저장소에 없고 번호로 된 대기열 인용도 이 저장소의 대기열로 풀리지 않는다(`.scratch/retro-queue/README.md` 인용을 푸는 규칙). agent-os에서 옮겨 온 글로 보이지만 확인하지는 못했다.
