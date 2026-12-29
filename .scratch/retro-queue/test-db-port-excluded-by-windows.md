# test-db-port-excluded-by-windows: 시험용 PostgreSQL의 기본 포트 55432가 Windows의 예약 포트 범위에 들어 컨테이너가 뜨지 않는다

**상태:** 열림
**어디로:** `compose.test.yml`의 포트 줄(환경 변수로 바꿀 수 있게 하고 기본값은 그대로 둔다)
**승인:** 자체 승인 2026-12-22, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-22-1547-group-kb-10-delete-knowledge-base.md, 2026-12-22-1941-open-session-window-title.md(2회차), 2026-12-22-2042-default-models-5-6.md(3회차), 2026-12-23-0004-group-kb-11-move-source-group.md(4회차), 2026-12-23-0822-public-demo-after-0-1.md(5회차: 같은 부팅의 예약 범위 55424~55523이다. 실패하기 전에 45434에 따로 띄웠다), 2026-12-23-1429-group-kb-14-install-guide-and-acceptance.md(6회차, 2026-12-23: e2e, 변이 확인, 커밋에서 세 번 45433에 임시 컨테이너를 따로 띄웠다), 2026-12-23-0552-doc-freshness-screens.md(7회차: 같은 예약 범위라 45532에 따로 띄웠다), 2026-12-23-1610-db-source-design.md(8회차), 2026-12-24-0758-db-source-screens.md(9회차: 같은 예약 범위라 55632에 따로 띄웠다), 2026-12-24-0900-hwp-binary-design.md(10회차), 2026-12-24-1602-final-failure-ticket.md(11회차: 같은 예약 범위라 45434에 따로 띄웠다), 2026-12-24-1830-final-failure.md(12회차: 같은 예약 범위라 45436에 따로 띄웠다), 2026-12-27-1455-core-19-docx-wrapped-text.md(13회차, 2026-12-27: 예약 범위 55424~55523이라 45419에 따로 띄웠다), 2026-12-27-1544-eval-01-document-ratio.md(14회차: 같은 예약 범위라 45431에 따로 띄웠다), 2026-12-28-1331-tidy-recreatable-pdfjs-and-installed-results.md(15회차: 같은 예약 범위라 45433에 따로 띄웠다), 2026-12-28-1615-07-qdrant-container-and-settings.md(16회차: 같은 예약 범위라 45436에 따로 띄웠다), 2026-12-28-2317-api-port-and-bind-in-env.md(17회차, 2026-12-29: 예약 범위 55424~55523이라 첫 커밋 시도가 실패했고 45433에 따로 띄웠다), ADR 불필요

이번에는 저장소를 고치지 않고 별도 compose 프로젝트를 다른 포트에 띄워 `RAG_TEST_DATABASE_URL`로 넘겼다. 예약 범위는 `netsh interface ipv4 show excludedportrange protocol=tcp`로 본다.

`test-db` 가 실패해도 러너는 나머지 검사를 돌리므로(`tools/run_checks.py` 독스트링), 3회차에서는 pytest가 328.9초를 더 쓴 뒤에 커밋이 실패했다.
