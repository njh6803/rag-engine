# hung-test-without-traceback: 전체 시험의 작업 프로세스 하나가 끝없이 기다려, 어느 줄에서 멈췄는지 모른 채 프로세스를 죽여야 했다

**상태:** 열림
**어디로:** `pyproject.toml`(pytest의 `faulthandler_timeout`을 두면 의존성을 더하지 않고 멈춘 시험의 호출 스택이 찍힌다. 값은 가장 느린 시험보다 넉넉히 둔다)
**승인:** 자체 승인 2026-12-31, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-31-1402-18-switch-search-to-qdrant.md, ADR 불필요
