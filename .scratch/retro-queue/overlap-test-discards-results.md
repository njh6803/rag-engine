# overlap-test-discards-results: 겹치는 두 작업을 도는 시험이 결과를 버려, 한쪽이 오류로 끝나도 통과했다

**상태:** 열림
**어디로:** `.claude/rules/tests.md`(`return_exceptions=True`로 모은 겹치는 두 작업의 결과는 시험 본문에서 단언한다. 끝을 기다려 치우기만 하는 자리는 뺀다)
**승인:** 자체 승인 2026-12-30, 1회차(더하는 것이라 다섯 번째에 반영한다. 정리 작업의 시험이라 CodeRabbit이 잡았고 병합 전에 고쳤다), 일지 2026-12-29-2011-eval-12-baseline-and-comparison-api.md, ADR 불필요

시험이 실패를 삼키는 같은 갈래는 `assert-inside-worker-callback-swallowed`다.
