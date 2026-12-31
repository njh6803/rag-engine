# async-task-exception-lost-on-cancel: 읽기를 태스크로 돌리는 코드가 바깥 취소와 읽기의 오류 종료가 겹치는 갈래에서 읽기의 오류를 아무도 회수하지 않아, 예외의 글이 asyncio 로그로 샌다

**상태:** 만료 2026-12-31
**어디로:** `CODING_STANDARDS.md`(판단 기준 한 줄. 태스크를 만들어 기다리는 코드는 바깥 취소와 태스크의 오류 종료가 겹치는 갈래까지 밟아, 태스크의 예외를 회수하는 자리(`add_done_callback`)를 만든 직후에 둔다. 자동 검사로 옮길 수 없는 판단이라 다섯 번째에 반영한다)
**승인:** 자체 승인 2026-12-16, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-16-0900-diag-bundle-06-migration-check-and-database-read-limit.md, ADR 불필요

diag-bundle 06 구현에서 `read_within_limit`이 한도 뒤에 취소한 읽기에만 `_discard`(예외 회수) 콜백을 달았다. 읽기가 오류로 끝난 바로 그 순간 바깥이 취소되면 그 분기를 건너뛰어, 드라이버 오류의 글(호스트나 사용자 이름이 들 수 있다)이 `Task exception was never retrieved`로 asyncio 로그에 실렸다. 셀프 리뷰 두 축은 놓쳤고 PR 직전 CodeRabbit 리뷰 에이전트가 스크래치 스크립트로 재현해 Major로 냈다. 시험을 먼저 써서 빨강을 본 뒤 콜백을 읽기를 만든 직후로 옮겼다. 잃은 것은 없고 커밋 전에 잡았다. 전체 asyncio 시험에서 이 로그를 실패로 만드는 검사(`conftest.py`의 예외 처리기)는 이 갈래가 드러나는 시험이 있어야만 잡아서 후보로 올리지 않았다.
