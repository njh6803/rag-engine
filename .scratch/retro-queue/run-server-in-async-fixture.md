# run-server-in-async-fixture: `run_server`를 비동기 픽스처나 시험에서 바로 부르면 "Runner.run() cannot be called from a running event loop"로 실패한다

**상태:** 만료 2026-12-16
**어디로:** `tests/conftest.py`(`run_server` 독스트링에 "이벤트 루프가 도는 곳에서는 `await asyncio.to_thread(run_server, …)`로 부른다" 한 줄. 더하는 문장이라 다섯 번째에 반영한다. 더 나은 길은 `run_server`가 토큰 발급을 `run_in_selector_loop` 대신 스레드로 돌게 하는 고침이다)
**승인:** 자체 승인 2026-12-01, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-01-2344-admin-sync-cancel-and-progress.md, ADR 불필요

admin 07 세션에서 서버와 작업자를 한 데이터베이스에 붙이는 시험을 쓰다가, 비동기 픽스처 안에서 `run_server(database_url=…)`를 부르자 `issue_bootstrap_token`이 `run_in_selector_loop`를 부르며 `RuntimeError: Runner.run() cannot be called from a running event loop`가 났다. 독스트링은 이 제약을 말하지 않는다. `asyncio.to_thread(run_server, …)`로 해결했다. 또 토큰은 언제나 시드 데이터베이스에 나서, 다른 데이터베이스에 붙인 서버용 토큰은 `issue_bootstrap_token`으로 따로 내야 했다(독스트링에는 있다). 잃은 것은 시간이고 데이터는 아니다.
