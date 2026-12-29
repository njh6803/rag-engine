# git-timeout-test-race: 시간 초과를 내려고 git의 시간 제한을 0.0001초로 줄인 시험이, git이 먼저 끝나면 빨갛다

**상태:** 열림
**어디로:** `tests/tools/test_hook_push_behind_main.py`의 `test_dev의_유무를_조회하다_시간을_넘기면_재지_않는다`(실제 시간에 기대지 말고 `subprocess.run`이 `TimeoutExpired`를 던지게 바꾼다)
**승인:** 자체 승인 2026-12-22, 1회차(고침이라 추가 기준 횟수를 보지 않는다. 다음에 `tests/tools/`를 고치는 chore에 싣는다), 일지 2026-12-22-2042-default-models-5-6.md, 2026-12-27-1455-core-19-docx-wrapped-text.md(2회차: PR 268. 머리 `9de409aa`의 CI 실행 51722862934 첫 시도에서 `python` 잡이 같은 시험(`dev 조회가 시간을 넘긴 뒤 고른 기준: dev`)으로 빨갰다. 시험 8,917개 가운데 이 하나만 실패했고 실패한 잡만 다시 돌렸다. 이 줄을 더한 세션이 `gh run view --attempt 1 --log-failed`를 직접 읽었다), 2026-12-29-0019-eval-09-run-evaluation-on-worker.md(3회차: 클라우드 컨테이너의 커밋 전 전체 실행에서 같은 시험이 `dev 조회가 시간을 넘긴 뒤 고른 기준: dev`로 빨갰다), 2026-12-29-1243-08-search-copy-port-and-adapter.md(4회차: PR 301. CI 실행 52414252317 첫 시도에서 `python` 잡이 같은 시험으로 빨갰고 시험 9,723개 가운데 이 하나만 실패했다. 다시 돌린 시도는 통과했다), 2026-12-29-1759-real-install-scene-and-feature-note.md(5회차: PR 319. CI 실행 52511168059 첫 시도에서 `python` 잡이 같은 시험으로 빨갰고 시험 9,985개 가운데 이 하나만 실패했다), ADR 불필요

[njh6803/rag-engine#231](https://github.com/njh6803/rag-engine/pull/231)의 CI `python` 작업(실행 51064202483)에서 `base_branch`가 None이 아니라 `dev`를 냈다. 그 커밋은 일지 한 파일만 고쳤고, 바로 앞 커밋의 `python` 작업은 다시 돌려 통과했다. 부하에서만 빨간 시간 시험(닫은 `token-expiry-test-load-margin`)과는 반대로, git이 빨라서 빨간 것이다.
