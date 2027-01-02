# timing-assert-tests-red-on-dev: 0.3초짜리 작업 기한을 실제 시계로 재는 시험 하나 때문에 병합 뒤 dev의 CI가 빨갰다

**상태:** 열림
**어디로:** `.claude/rules/tests.md`(시간을 재는 시험의 종류 전체를 없애는 고침 하나를 정한다. 사례 하나씩 고치지 않는다. 게이트를 느슨하게 하는 길은 사용자에게 넘긴다)
**승인:** 자체 승인 2026-12-29, load-time-assertion-margins의 4회차(여러 곳에서 나는 같은 결함), 일지 2026-12-29-1902-eval-11-store-and-erase-result-texts.md, ADR 불필요 5회차 2026-12-30, 일지 2026-12-31-0000-eval-14-result-screen.md(pre-commit의 전체 실행 부하에서 `test_한_줄에_겹친_목록_표식이_선형이다`가 1.29초로 상한 1.0초를 넘었고 홀로 돌리면 지나갔다). 6회차 2026-12-31, 일지 2026-12-31-1402-18-switch-search-to-qdrant.md(새로 쓴 검색 시간 시험의 `sql_ms < 200`이 PR의 CI 부하에서 878ms로 빨갰다. 단계의 합과 전체를 견주는 단언으로 바꿨다). 7회차 2026-12-31, 일지 2026-12-31-1915-20-dashboard-qdrant-status-and-filling.md.
