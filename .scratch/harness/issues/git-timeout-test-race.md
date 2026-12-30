# git-timeout-test-race: git이 먼저 끝나면 빨개지는 시간 초과 시험을 실제 시간에 기대지 않게 고친다

**What to build:** `tests/tools/test_hook_push_behind_main.py`의 `test_dev의_유무를_조회하다_시간을_넘기면_재지_않는다`는 git의 시간 제한을 0.0001초로 줄여 조회가 시간을 넘기게 한다. git이 그보다 먼저 끝나면 `dev`가 나와 시험이 빨개진다. `subprocess.run`이 `TimeoutExpired`를 던지게 바꿔, git의 속도와 상관없이 같은 결과가 나오게 한다. 시험이 확인하는 것은 그대로다. `origin/dev`가 있는지 조회하다 시간을 넘기면 main으로 재지 않고 None이다.

**하지 않는 것.** 훅 코드(`tools/hook_push_behind_main.py`)는 고치지 않는다.

**대기열:** git-timeout-test-race

**Status:** done

- [x] 시험이 git을 띄우지 않고 시간 초과를 낸다
- [x] 시험이 dev 조회에 `GIT_TIMEOUT`이 걸리는 것과 결과가 None인 것을 본다
- [x] 조회 실패를 "dev 없음"으로 읽게 훅을 바꾸면 이 시험이 빨개진다
- [x] 대기열 항목에 새 회차를 더하고 닫는다
