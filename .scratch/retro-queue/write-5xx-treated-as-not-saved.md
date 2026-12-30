# write-5xx-treated-as-not-saved: 되풀이하면 두 벌이 되는 쓰기 요청의 화면이 답을 받지 못한 때에만 저장됐을 수 있다고 알리고, 서버의 5xx는 저장하지 않은 실패로 보였다

**상태:** 열림
**어디로:** `CODING_STANDARDS.md`(다섯 번째 반복에서 retro가 더할 때)
**승인:** 자체 승인 2026-12-29, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-29-1847-eval-08-csv-screens.md, ADR 불필요

eval-screen 08의 CSV 덧붙이기 화면에서 PR 봇 CodeRabbit이 잡았다. 저장을 마친 COMMIT의 답을 잃으면 서버는 Problem Details가 있는 500을 낼 수 있다. 셀프 리뷰 두 축과 `bug-perf-review`는 잡지 못했다.
