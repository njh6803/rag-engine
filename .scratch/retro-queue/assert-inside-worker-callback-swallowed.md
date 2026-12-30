# assert-inside-worker-callback-swallowed: 작업자가 도는 중에 끼어드는 함수 안의 `assert`를 작업자가 삼켜, 새 시험이 구현 전 코드에서도 통과했다

**상태:** 열림
**어디로:** `.claude/rules/tests.md`(시험이 대역에 끼워 넣은 함수 안에서는 단언하지 않고, 본 값을 모아 시험 본문에서 단언하라는 한 줄)
**승인:** 자체 승인 2026-12-28, 1회차(더하는 것이라 다섯 번째에 반영한다. 빨강 확인에서 잡아 병합되지는 않았다), 일지 2026-12-28-1642-reindex-keeps-old-chunks.md, 2026-12-30-1306-13-index-job-writes-copy-first.md(2회차), ADR 불필요

시험이 실패를 삼키는 같은 갈래는 `overlap-test-discards-results`다.
