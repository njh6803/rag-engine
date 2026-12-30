# 2026-12-30 harness git-timeout-test-race: git이 먼저 끝나면 빨개지는 시험을 고친다

사용자 요청은 "`test_dev의_유무를_조회하다_시간을_넘기면_재지_않는다`가 가끔 실패한다. 고쳐 달라"이고, 대기열 `git-timeout-test-race`를 닫는 데까지다. PR은 사용자가 요청할 때만 연다. 클라우드 세션이라 `next-session` `cloud.md`대로 워크트리를 만들지 않고 `origin/dev`(`f8648f2e`)에서 `chore/git-timeout-test-race`를 땄다.

## 고치며 정한 것

- 시험이 `subprocess.run`을 바꿔 `TimeoutExpired`를 던진다. git을 띄우지 않으므로 임시 저장소를 만드는 준비도 뺐다.
- 결과가 None인 것만 보면, 바꿔치기가 듣지 않아 없는 폴더에서 git이 실패해도 초록이다. 그래서 던진 호출이 `origin/dev`를 묻는 명령이고 제한 시간이 `GIT_TIMEOUT`인 것도 단언한다.

## 검사

- CI 로그를 `gh api …/actions/jobs/163071336255/logs`로 받아 읽었다: `1 failed, 10384 passed`이고 실패한 것은 이 시험 하나다.
- `uv run pytest tests/tools/test_hook_push_behind_main.py`: 80 passed. `ruff check`(고친 파일), `ruff format --check .`, `pyright`(고친 파일)가 통과했다.
- 훅을 일부러 망가뜨린 변이 둘(시간 초과를 "absent"로 읽기, "unknown" 갈래 지우기)에서 시험이 빨갰다. 스크래치패드의 임시 표로 `tools/mutate.py`를 돌려 손으로 봤고, 커밋한 표는 없다.

## 셀프 리뷰

고정점 `f8648f2e`, 커밋 0개. 띄울 때의 범위는 고친 파일 2개와 미추적 2개다.

### 표준 축(Critical 0, Major 0, Minor 0, Nit 3)

1. [Nit, 판단] `assert seen == [(query, GIT_TIMEOUT)]`가 git 인자 전체를 고정해, 같은 행동을 `show-ref`로 구현해도 빨개진다.
2. [Nit, 겹침] 새 `stuck` 가짜가 `test_git이_시간을_넘기면_실패로_센다`의 것과 거의 같다.
3. [Nit] 새 주석의 둘째 문장(git이 먼저 끝나는 경우)에, 그것이 버린 방식의 얘기라는 조건이 빠졌다.

### 명세 축(지적 0건)

범위 밖 참고로, `quiet_git` 독스트링이 없는 `push_behind_hook_mutations.toml`을 가리킨다고 알렸다(아래 회고).

### 반영

- 고친 것: 표준 3. 주석을 "제한을 짧게 줄이면 git 이 먼저 끝나 시간 초과가 나지 않을 수 있어, 예외를 직접 던진다."로 바꿨다.
- 남긴 것: 표준 1은 티켓의 수용 기준("dev 조회에 `GIT_TIMEOUT`이 걸리는 것")을 그 단언이 직접 잰다. 표준 2는 두 곳뿐이라 빼내지 않았다.
- 다시 돌린 것: 손으로 치는 검사는 커밋의 pre-commit으로 갈음한다.

## 커밋

- 커밋 `05c4fbd9`. pre-commit이 막은 것 없이 끝났다. `ruff check`, `ruff format`, 러너의 pytest 1624.9초, pyright, lint-imports, check-instructions, run-hooks가 Passed이고, 헌법 버전 검사는 고친 헌법 파일이 없어 Skipped였다.
- 인용 대조가 이 일지의 두 줄에 경고를 냈다(막지 않는다). 셀프 리뷰 절의 것은 따옴표를 풀었다. 첫머리의 것은 사용자의 말이라 저장소에 원문이 없다.
- 커밋 메시지의 첫 제목은 73자라 `hook_bash_commit_msg`가 검사를 돌리기 전에 막았고, 줄여서 다시 커밋했다.

이 절을 싣는 후속 커밋의 셀프 리뷰(`05c4fbd9` 뒤의 일지 diff만): 표준 축은 지적 0건, 명세 축은 Nit 1건(위 검사 목록에 `ruff` 둘이 빠졌다)이고 고쳤다.

## PR 직전 리뷰

사용자가 PR을 요청해 `origin/dev`(`f8648f2e`, 그대로)를 base로 `b2497b08`까지의 커밋 둘을 봤다. CodeRabbit CLI는 이 컨테이너에 없어(`which coderabbit cr`가 아무것도 내지 않았다) `coderabbit-review` 대신 `bug-perf-review`와 내장 `/security-review`를 돌렸다.

- `bug-perf-review`: 지적 0건. 참고로, `test_origin에_dev가_있으면_작업_브랜치는_dev에_견준다`의 주석도 경로 없이 "변이 표"를 근거로 든다고 알렸다. 바뀌지 않은 줄이라 고치지 않고 대기열 `push-behind-mutation-table-path-missing`의 어디로 줄에 더했다.
- `/security-review`: 보고할 취약점 0건.
- 이 절을 싣는 커밋은 리뷰 반영이라 전체 셀프 리뷰를 다시 돌리지 않았다(`code-review` 6단계 5).

## PR 반영과 병합

[njh6803/rag-engine#340](https://github.com/njh6803/rag-engine/pull/340)을 `dev`로 열었다. PR을 지켜보고 지적을 반영한 뒤 `dev`에 병합할지 묻자 사용자가 "응"이라고 답했다.

- CI: 머리 `63dacda5`에서 `verify`와 그 잡이 모두 통과했다.
- `claude-review`: 지적 0건.
- CodeRabbit: 요청이 무료 한도에 걸려(`Review limit reached`) 리뷰가 없었다. 일지만 실은 이 커밋을 푸시하고 한도가 풀린 뒤 한 번 더 요청한다.

## 회고

낸 후보 1건. 승인 1, 기각 0, 넘김 0. 새 대기열 항목 1개, 회차를 더한 항목은 없다. 만료할 항목도 없다(`queue_open_rows.py`와 `--ref origin/dev` 둘 다).

1. 없는 변이 표를 근거로 가리키는 두 문장. 승인: 사건(이 세션이 그 표를 열려다 없었다), 층(틀린 경로의 고침), 되돌림(PR 하나). 간 자리: 대기열 `push-behind-mutation-table-path-missing`, 1회차. 이 티켓은 훅 코드를 고치지 않기로 해서 반영하지 않았다.

## 다음

- [njh6803/rag-engine#340](https://github.com/njh6803/rag-engine/pull/340)을 `dev`에 병합하고 `dev`의 푸시 실행을 확인한 뒤 다음 작업의 지시문을 낸다. 뒤로 넘긴 봇 지적은 없다.
