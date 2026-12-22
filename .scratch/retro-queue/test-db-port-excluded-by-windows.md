# test-db-port-excluded-by-windows: 시험용 PostgreSQL의 기본 포트 55432가 Windows의 예약 포트 범위에 들어 컨테이너가 뜨지 않는다

**상태:** 열림
**어디로:** `compose.test.yml`의 포트 줄(환경 변수로 바꿀 수 있게 하고 기본값은 그대로 둔다)
**승인:** 자체 승인 2026-12-22, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-22-1547-group-kb-10-delete-knowledge-base.md, 2026-12-22-1941-open-session-window-title.md(2회차), ADR 불필요

이번에는 저장소를 고치지 않고 별도 compose 프로젝트를 다른 포트에 띄워 `RAG_TEST_DATABASE_URL`로 넘겼다. 예약 범위는 `netsh interface ipv4 show excludedportrange protocol=tcp`로 본다.
