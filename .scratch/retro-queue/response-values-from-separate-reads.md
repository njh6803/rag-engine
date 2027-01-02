# response-values-from-separate-reads: 한 응답의 두 값을 따로 읽어, 그 사이에 바뀌면 계약 설명과 어긋난 응답이 나갔다

**상태:** 열림
**어디로:** `CODING_STANDARDS.md`(판단 한 줄. 칸의 설명이 다른 칸의 값을 전제하면("이 실행이 기준이면 null"), 두 값을 다른 SELECT에서 읽는 자리는 사이에 커밋이 끼는 경우를 본다. 다섯 번째에 retro가 더할 때)
**승인:** 자체 승인 2026-12-30, 1회차(더하는 것이라 다섯 번째에 반영한다. 셀프 리뷰 두 축과 PR 직전 리뷰를 지나 CodeRabbit이 잡았다. 읽는 자리가 함수 둘로 갈려 글자 패턴의 검사로는 잡기 어렵다), 2회차(2026-12-30, 같은 PR의 짝 목록 `has_baseline`, CodeRabbit 둘째 회차라 보류), 일지 2026-12-29-2011-eval-12-baseline-and-comparison-api.md, 2026-12-31-0842-14-switch-waits-for-copy.md(3회차), ADR 불필요, 2026-12-31-2312-eval-25-candidates.md(4회차. 뒤 조회가 앞 조회의 줄에 짝이 있다고 전제해 500이 났다. 표준 줄은 이 꼴도 담는다)
