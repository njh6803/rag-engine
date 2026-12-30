# adapter-connection-errors-untranslated: 새 PostgreSQL 어댑터가 연결 오류를 일시 실패로 번역하지 않아, 끊긴 동안 반영 반복이 쉬지 않고 오류 로그를 남길 뻔했다

**상태:** 열림
**어디로:** `tests/adapters/`(PostgreSQL 어댑터마다 닿지 않는 주소로 불러 `TransientFailure`가 오는지 보는 시험)
**승인:** 자체 승인 2026-12-30, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-29-2223-11-copy-loop-and-filling.md, ADR 불필요
