# web-page-test-asserts-before-second-read: 화면 시험이 첫 읽기로 선 상자만 기다리고, 따로 읽는 둘째 응답이 와야 그려지는 줄을 바로 단언한다

**상태:** 열림
**어디로:** `CODING_STANDARDS.md`(다섯 번째 반복에서 retro가 더할 때. 화면 시험은 단언이 기대는 모든 읽기의 결과가 그려지길 기다린 뒤 단언한다. chore 에서 먼저 검사로 옮길 수 있는지 본다)
**승인:** 자체 승인 2026-12-29, documents-page-count-test-races-list-fetch의 19회차(더하는 것), 일지 2026-12-29-0613-remaining-misses-and-kept-index-notice.md, ADR 불필요

qdrant-search 04의 대시보드 시험 하나가 백업 경고만으로 선 "확인 필요" 상자를 기다린 뒤, 지식베이스 목록이 와야 서는 줄까지 두 줄을 단언했다. CodeRabbit이 찾았고 지식베이스 응답을 늦춰 실패를 재현한 뒤 고쳤다. 앞 항목의 18회차는 시험 하나가 CI에서 거듭 빨개진 수다. 잘못 쓴 시험의 수로는 이번이 두 번째다.
