# vacuous-all-over-empty-results: `all(...)` 단언이 빈 목록에서 참이라, 지켜야 할 것이 모두 사라져도 시험이 통과했다

**상태:** 열림
**어디로:** `CODING_STANDARDS.md`(다섯 번째 반복에서 retro가 더할 때. 모은 결과를 `all(...)`로 보는 시험은 그 결과가 비지 않았다는 단언을 함께 둔다)
**승인:** 자체 승인 2026-12-31, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-31-1402-18-switch-search-to-qdrant.md, ADR 불필요

장면 시험이라 PR의 CodeRabbit이 잡았고 병합 전에 고쳤다. 시험이 실패를 삼키는 같은 갈래는 `overlap-test-discards-results`와 `assert-inside-worker-callback-swallowed`다.
