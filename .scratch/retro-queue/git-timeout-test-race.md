# git-timeout-test-race: 시간 초과를 내려고 git의 시간 제한을 0.0001초로 줄인 시험이, git이 먼저 끝나면 빨갛다

**상태:** 열림
**어디로:** `tests/tools/test_hook_push_behind_main.py`의 `test_dev의_유무를_조회하다_시간을_넘기면_재지_않는다`(실제 시간에 기대지 말고 `subprocess.run`이 `TimeoutExpired`를 던지게 바꾼다)
**승인:** 자체 승인 2026-12-22, 1회차(고침이라 추가 기준 횟수를 보지 않는다. 다음에 `tests/tools/`를 고치는 chore에 싣는다), 일지 2026-12-22-2042-default-models-5-6.md, ADR 불필요

[njh6803/rag-engine#231](https://github.com/njh6803/rag-engine/pull/231)의 CI `python` 작업(실행 51064202483)에서 `base_branch`가 None이 아니라 `dev`를 냈다. 그 커밋은 일지 한 파일만 고쳤고, 바로 앞 커밋의 `python` 작업은 다시 돌려 통과했다. 부하에서만 빨간 시간 시험(닫은 `token-expiry-test-load-margin`)과는 반대로, git이 빨라서 빨간 것이다.
