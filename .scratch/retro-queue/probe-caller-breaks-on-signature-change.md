# probe-caller-breaks-on-signature-change: 함수의 인자를 바꾼 뒤, 커밋된 프로브가 옛 인자로 부르는 것을 어떤 검사도 알리지 않았다

**상태:** 열림
**어디로:** `tools/run_checks.py`(바꾼 함수를 부르는 프로브까지 타입을 보는 검사를 chore가 본다. `pyproject.toml`의 pyright `include`에는 `.scratch/`가 없다. 옛 프로브가 그 검사를 지나는지부터 잰다)
**승인:** 자체 승인 2026-12-30, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-30-0231-16-eval-tool-fills-qdrant.md, 2026-12-31, 일지 2026-12-31-1915-19-drop-postgres-search-indexes.md(2회차: `VectorIndex`의 메서드를 지우자 그것을 부르는 옛 프로브가 깨졌고 CodeRabbit이 냈다), ADR 불필요 3회차 2027-01-01, 일지 2027-01-01-1727-24-scenes-remeasure-and-feature-note.md(지운 `create_version_index`를 부르는 옛 측정 스크립트가 돌지 않았다). 4회차 2027-01-01, 일지 2027-01-01-2302-final-contract-sweep-and-release-notes.md(`SearchDeps`에 인자 `search_copy`가 늘어 프로브 `contract-sweep`이 돌지 않았다).
