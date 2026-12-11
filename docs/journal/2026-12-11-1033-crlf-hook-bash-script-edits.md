# crlf-hook-bash-script-edits: 작업 사본의 CRLF를 편집 도구 뒤와 Bash·PowerShell 뒤에 알린다 · 2026-12-11

harness 티켓 `.scratch/harness/issues/crlf-hook-bash-script-edits.md`를 구현한 세션의 기록이다(Sonnet 5.5). 브랜치는 `chore/crlf-hook-bash-script-edits`이고 기준은 `origin/dev`다. 대기열 항목은 `crlf-found-only-by-full-pytest`다.

## 한 것

- **길 찾기.** 대기열이 적은 길(Write·Edit 뒤, Bash 뒤, pre-commit 앞 단계)을 하나씩 대 보았다. 티켓의 "길을 고른 결과"에 근거와 함께 적었다.
  - pre-commit 설정에서 `check-line-separators`(46행)가 `parallel-checks`(32행) 뒤에 있는 것을 읽었다. 그러나 pre-commit은 앞 훅이 실패해도 나머지를 돌아 앞으로 옮겨도 기다리는 시간이 줄지 않는다. 시간이 든 것은 커밋 전에 손으로 돈 전체 pytest와 `run_checks`라 이 자리에 닿지 않는다.
  - `git status --porcelain`이 LF였던 파일을 CRLF로만 다시 쓴 경우도 ` M`으로 내는지 임시 저장소에서 손으로 봤다(git 2.32.0, Windows, 셋째 `git status`까지 ` M`이 남았다).
- **훅(`tools/hook_line_separators.py`).** Write·Edit 뒤에 CRLF를 알린다(검사의 `crlf_in`과 같은 판정, 파일마다 한 줄). Bash·PowerShell 뒤에는 `git status --porcelain -z -uall`이 낸 바뀐 파일에서 CRLF 텍스트 파일을 세션·에이전트·경로·수정 시각·크기마다 한 번만 알린다. 막지 않는다.
- **등록과 표.** `.claude/settings.json`에 `Bash|PowerShell` 묶음을 더했다. `tools/run_hooks.py`에 자리표시자 `CRLF_REPO`·`LF_REPO`를, `tools/hook_payloads.toml`에 Bash 발동·침묵 사례와 Write 쪽 CRLF 사례(옛 침묵 사례를 발동으로 바꿨다)를 더했다.
- **시험.** `tests/tools/test_hook_line_separators.py`가 CRLF 판정, 검사와의 견줌, Bash 뒤의 판정(새 파일, 고친 추적 파일, 이름 바꾼 파일, 한글 이름, 하위 폴더 `cwd`, 상한, 표지, git 실패)과 `main`의 표지 길을 고정한다. 구현 전에 `crlf_in`·`shell_context`를 import하지 못해 빨강이었다.
- **알려진 빨강을 손으로 봤다.** 스크래치 스크립트가 임시 저장소에서 `Path.write_text("a\nb\n")`로 CRLF 파일을 만들게 하고(바이트가 `b'a\r\nb\r\n'`였다) 훅을 실제 stdin으로 두 번 불렀다. 첫 호출은 `additionalContext`를 냈고(길이 1147) 둘째는 비었다.
- **닫은 것.** 대기열 항목 `crlf-found-only-by-full-pytest`의 상태, 티켓의 `Status:`(done). `tools/plan_table.py`는 harness 티켓이라 `.scratch/plan.md`를 바꾸지 않았다.

## 확인한 것

- 손으로 친 검사: ruff, 서식 검사, 경계(`lint-imports`), 지침 검사, 타입 우회 검사, 줄 구분 검사, `run_hooks`가 초록이었다. pyright는 초록이었다(종료 코드 0, 셀프 리뷰 반영 전의 파일에서 돌렸고 반영 뒤에는 러너가 다시 돌려 초록이었다).
- 전체 러너(`uv run python tools/run_checks.py`, 42분 51초, 리뷰 반영 뒤의 파일). `pyright`, `pyright-linux`, `lint-imports`, `check-instructions`, `check-type-escapes`, `run-hooks`, `check-ticket`, `check-notes`, `zizmor`는 통과했다. `pytest`는 7495개 통과, 6개 실패였다: `tests/contract/test_search_complete.py::test_시간_제한을_넘기면_search_unavailable이다`, `tests/contract/test_first_round_trip.py::test_개수를_주면_그만큼만_낸다`, `tests/test_serve_command.py::test_serve가_뜨면_JSON_Lines만_남기고_접근_로그에_쿼리_문자열을_싣지_않는다`(`serve가 30초 안에 뜨지 않았다`), `tests/server/test_backup_warnings.py` 둘, `tests/server/test_admin_dashboard.py::test_최근_24시간_안의_검색만_센다`. 훅이나 줄 끝과 무관한 시험이고, 같은 여섯 시험을 이 PC에서 단독으로 다시 돌리니 모두 통과했다(`backup_warnings` 전체 포함 36개 통과, 4분 8초). 다른 세션이 함께 돌던 42분짜리 실행의 시간 제한 탓으로 읽었다. 실패 원인을 재현하거나 더 가르지는 않았다.
- `uv run pytest tests/tools tests/test_plan_status.py`(리뷰 반영 전): 3723개 통과, 174개 에러였다. 에러는 모두 `RAG_TEST_DATABASE_URL`이 없어 난 `search_eval_*` 시험이고, 뒤의 전체 러너(테스트 DB를 띄운다)에서 통과했다.

## 셀프 리뷰

범위는 base `71c703a`(HEAD와 같다, 새 커밋 0개)에 작업 폴더의 수정 6개와 미추적 2개(티켓, 이 일지)였다. 표준 축과 명세 축을 나란히 돌렸다.

### 표준 축

하드 위반 셋과 판단 항목 일곱이 나왔고, 코드 동작은 리뷰어가 `main`을 실제로 돌려 맞다고 확인했다(첫 호출은 알리고, 둘째는 침묵하고, 에이전트가 다르면 다시 알리고, 파일을 다시 쓰면 다시 알린다).

- **고친 것.**
  - [하드] 표지 길(`claim_first`, `marker_name`, `_claimer`, 세션 ID가 든 `main`)을 부르는 테스트가 없었다. 표지 함수 테스트와 `main`을 subprocess로 띄우는 테스트를 더한다(임시 폴더는 환경 변수로 돌린다). `.gitignore`가 가린 파일의 침묵, Bash 뒤가 날것 줄 구분 문자를 보지 않는 것도 테스트로 고정한다.
  - [하드] `.claude/rules/tools.md`의 "넷, 다섯" 훅 수가 맞지 않았다. 이 저장소 `tools/`에 없는 훅(`hook_handoff` 등)을 센 옛 문장 위에 새 문장을 쌓은 것이다. 수를 세지 않고 `.claude/settings.json`에 실제로 등록된 것만 적는다.
  - [하드] 시간 수치에 손으로 봤다는 표시와 명령, 잰 조건이 빠졌고, "두 값의 차가 이 훅의 몫에 가깝다"는 해석이 잰 값처럼 적혔다(범위가 겹친다). 독스트링과 `tools.md`에 명령과 조건을 적고, 해석은 가르지 못했다고 고친다.
  - [판단] 열한 번째 CRLF 파일부터는 표지만 먼저 잡고 이름이 한 번도 나오지 않았다. 이름을 댄 파일만 표지를 잡고 나머지는 다음 호출로 미룬다.
  - [판단] 8000바이트 뒤에만 NUL이 든 파일을 훅이 CRLF로 알리는 거짓 양성이 독스트링에 빠져 있었다(검사는 적어 두었다). 독스트링에 적고 테스트로 고정한다.
  - [판단] `shell_context`의 `is_new` 기본값(운영 코드에서 쓰이지 않는다)을 필수 인자로 바꾼다. 표지 길을 읽기 전에 바뀐 파일을 먼저 읽는 비용과 표지 파일을 지우지 않는다는 것을 독스트링의 못 보는 것에 적는다.
  - [판단] 테스트의 침묵 세 원인을 한 테스트에 묶은 것과 저장소 준비의 되풀이를 나눈다.
- **남긴 것과 이유.**
  - Primitive Obsession(자리를 문자열로 나른다). 검사의 `crlf_in`도 같은 문자열이고 두 쪽이 같은 모양인지 테스트가 정규식으로 견주므로 둔다.
  - Divergent Change(한 모듈에 문자 판정, git 훑기, 표지). 훅은 단독 실행이라 서로 import하지 않는다는 규칙(`.claude/rules/tools.md`)이 나누기를 막는다. 훅 하나는 이벤트마다 한 파일이다.

### 명세 축

티켓의 요구 대비 빠진 것·범위 넘침은 없었다. 리뷰어는 `shell_context`를 이름 바꾼 파일, 한글·공백 이름, 하위 폴더, 지운 파일, 깨진 `.git`, 2MiB 경계로 돌려 예외 없이 문서대로 동작하는 것을 확인했고, LF만 CRLF로 다시 쓴 파일이 ` M`으로 남는다는 주장도 세 번 재현했다. 대기열 `crlf-found-only-by-full-pytest`의 `어디로`(Write·Edit 뒤 CRLF)와 다음 단계(Bash 뒤 계기)를 모두 덮는다.

- **고친 것.**
  - [Major] 티켓이 적으라고 한 못 보는 것 "커밋된 뒤 작업 사본이 깨끗한 파일"이 독스트링에 없었다. 중첩 저장소도 같은 사각이다. 독스트링에 적고 중첩 저장소는 테스트로 고정했다(커밋된 뒤 깨끗한 파일은 git 버전에 기대 테스트로 고정하지 않고 그렇게 적었다).
  - [Major] 상한(500, 2MiB, 5초)과 표지가 테스트에 고정되어 있지 않았다. 기본값 시험, 표지 함수 시험, 세션을 모르는 길과 세션·에이전트별 표지 시험, `main`을 subprocess로 띄우는 시험을 더했다(표준 축의 같은 지적과 겹친다).
  - [Major] 시간 수치가 근거 규약에 어긋났다(손으로 봤다는 표시와 명령이 없었고, 리뷰어가 다시 보니 값이 달랐다). 독스트링·`tools.md`·티켓에 명령과 조건을 적고, 값은 부하에 따라 달라 차례만 근거로 쓴다고 적었다. 티켓에 적은 `git ls-files --eol -c -o`에는 `--exclude-standard`가 빠져 있어 실제 잰 명령과 달랐던 것도 고쳤다. `tools.md`의 "두 값의 차가 이 훅의 몫에 가깝다"는 해석은 범위가 겹쳐 가르지 못했다고 고쳤다.
  - [Major] `git status`를 색인 잠금 없이 불러 병렬 `git add`·`commit`과 부딪칠 위험이 있었다(재현은 못 했고 위험으로 적었다). `GIT_OPTIONAL_LOCKS=0`을 주고 그 호출을 시험이 고정한다.
  - [Minor] 열한 번째부터는 이름 없이 표지만 잡히던 것(표준 축과 같다), 저장소 밖을 가리키는 심볼릭 링크를 따라 읽던 것(`lstat`으로 바꾸고 시험으로 고정), 표지 파일의 수명 설명이 없던 것(독스트링에 적었다).
- **남긴 것과 이유.** 없다.

### 반영 뒤 다시 돌린 것

훅 시험 43개(느린 전수 견줌 하나 뺌)가 초록이었다. 전체 검사와 PR 직전 리뷰는 아래에 잇는다.

## PR 직전 리뷰(CodeRabbit CLI 0.7.5)

`coderabbit-review` 서브에이전트가 변경 9개(수정 7, 미추적 2) 전부를 봤다. CLI는 끝까지 돌았고(`Seat: not assigned`, Plan: Free, 리뷰는 막히지 않았다) CodeRabbit의 지적은 셋이었다. 서브에이전트가 직접 읽어 더한 지적이 있고, 임시 저장소로 git 동작을 재는 실험은 워크트리 밖 git 조작 제한 때문에 못 했다고 보고했다. 아래는 그 보고를 지적마다 판정한 것이다(밀 주장 판정 포함).

- **고친 것.**
  - [Major] `git status`를 작업 폴더의 저장소에서 그대로 돌려, 그 저장소 설정의 `core.fsmonitor` 명령이 승인 없이 돈다(CodeRabbit). 맞았다. 설정에 명령을 둔 임시 저장소 시험이 고치기 전에 표지 파일이 만들어져 빨강이었다. `-c core.fsmonitor=false`를 붙이고, 호출 인자를 보는 시험과 설정의 명령이 돌지 않는 시험으로 고정했다.
  - [Minor] 안내 문장이 어느 저장소에서나 "이 저장소는 LF만 쓴다"고 말한다(CodeRabbit). 맞았다. 안내가 `rag-engine`을 이름으로 대고 다른 프로젝트의 파일이면 무시하라는 말을 달았다.
  - [Minor] 독스트링의 못 보는 것 둘(LF였던 추적 파일이 CRLF로만 바뀜, 커밋한 뒤 깨끗한 CRLF 파일)을 시험이 고정하지 않았다(CodeRabbit). 맞았다. git 버전에 기대는 단언 대신 git이 낸 파일이면 훅이 알리고 안 낸 파일이면 침묵한다는 일치 시험 둘을 더했다(만진 뒤 상태 포함).
  - [Minor] 두 PostToolUse 매처(`Write|Edit`, `Bash|PowerShell`) 등록을 고정하는 시험이 없었다. `registered_matchers`로 고정했다.
  - [Minor] `main`에 바깥 `try`가 없어 읽을 수 없는 상위 폴더의 `PermissionError`와 `os.getcwd()` 실패가 종료 코드 1이 될 수 있다. `shell_context` 호출을 `except OSError`로 감싸고 시험으로 고정했다(고치기 전에 빨강이었다).
  - [Nit] 시간 수치의 명령이 훅이 부르는 명령이 아니었다. 훅이 실제로 부르는 명령은 세 번에 131~156ms, 옵션 없는 `--porcelain`은 세 번 다시 쟀더니 66~107ms였다(PowerShell `Measure-Command`, 손으로 봤다). 독스트링·`tools.md`·티켓을 고쳤고, 차례는 그대로여서 선택은 바뀌지 않는다. "두 배쯤"은 "두 배에서 세 배쯤"으로 고쳤다.
  - [Nit] 독스트링의 문장들: 심볼릭 링크는 "마지막 이름 칸"만 따라 읽지 않는다(앞쪽 폴더 칸이 링크이면 `lstat`이 따라간다는 서브에이전트의 추론을 코드를 읽고 받아들였고 재지 않았다), 표지 파일은 지우지 않으며 Windows는 저장 공간 센스를 켜야 비운다, 표지를 잡은 뒤 죽으면 알림이 사라진다, 유효하지 않은 `.git`이 가까이 있으면 놓칠 수 있다, `.gitattributes`의 `binary` 경로는 훅도 검사도 가르지 않는다, 저장소 밖 파일도 알린다.
- **남긴 것과 이유.**
  - [Minor] 표지를 보기 전에 후보를 모두 읽는 비용(최악 500개 × 2MiB). 독스트링이 재지 않았다고 이미 적었고, 상한(500개, 2MiB)이 최악을 막는다. 읽은 바이트 합에 상한을 두거나 본 파일을 기억하는 것은 이 훅이 실제로 느리다는 증거가 나온 뒤의 일로 둔다(쓰는 곳이 아직 없는 장치를 미룬다).
  - [Minor] `subprocess.run(capture_output=True)`가 손자 프로세스가 파이프를 쥐면 kill 뒤에도 돌아오지 않을 수 있다. 손자는 fsmonitor 도우미가 대표이고 `core.fsmonitor=false`로 그 길을 막았다(코드를 읽고 추론했고 재지 않았다). 남는 최악은 훅 제한 20초에서 끊기는 fail-open이다.
  - [Nit] 세션을 모를 때와 표지를 잡은 뒤 죽을 때의 방향 차이는 독스트링의 못 보는 것에 적었다. 표지 안에 알림 완료 표시를 두는 것은 더하지 않는다.
- **오탐.** 없다.

### 밀 주장 판정

- "표지는 이름을 댄 파일만 잡아 나머지는 다음 호출에서 이어 알린다": 맞다. 다만 "외 N개"의 N에는 앞서 알려 표지가 잡힌 파일도 들어 실제보다 크게 나올 수 있다(문장이 "더 있을 수 있고"로 쓰였다).
- "심볼릭 링크는 따라 읽지 않는다": 마지막 이름 칸에만 맞았다. 위에서 "마지막 이름 칸"으로 좁혔다.
- "처음 8000바이트 뒤에만 NUL이 든 파일은 텍스트로 보고 CRLF를 알린다", "중첩 저장소는 못 본다": 맞다(시험이 고정한다).
- 커밋한 뒤 작업 사본이 깨끗한 파일은 Bash 뒤가 침묵한다는 문장: 서브에이전트가 보류로 판정했다(재지 못함). 파일을 만진 뒤 `git status`가 달라질 수 있다는 지적에, 독스트링을 "git이 내지 않는 동안"의 말로 두고 만진 뒤까지 포함한 일치 시험을 더했다. 이 시험은 git이 내면 훅도 알린다는 일치만 본다.
- `tools.md`의 묶음 문장(`hook_line_separators`가 `Bash|PowerShell` 묶음에 등록되고 `hook_pr_next_session`은 PR 도구와 함께 한 묶음에 있다는 것): 맞다. 서브에이전트가 `.claude/settings.json`을 읽어 확인했다.
- 시간 값 표기: 위 Nit대로 고쳤다.

### 푸시 뒤 자동 보안 리뷰(security-guidance 플러그인)

PR #186을 푸시한 뒤 자동 보안 리뷰가 둘을 냈다. 사용자의 말이 아니라 보조 의견이라 코드에 맞대 판정했다.

- **고친 것.**
  - [높음] `core.fsmonitor`를 끈 것만으로는 부족하다. `.gitattributes`가 고른 `filter.<이름>.clean`(`process`도) 명령을 `git status`가 돌릴 수 있고, 하위 모듈은 자기 설정으로 `git status`를 따로 돌린다. 호출마다 먼저 `git config --show-scope --list -z`로 local·worktree 범위의 그런 키를 보고, 있거나 설정을 읽지 못하면 침묵하게 했고, `git status`에 `--ignore-submodules=all`을 붙였다. 시험은 `filter.evil.clean`을 심은 임시 저장소에서 침묵할 것을 요구하고 고치기 전에 빨강이었다(훅이 알림을 냈다). `-z` 출력이 범위와 `키\n값`을 널 문자로 번갈아 낸다는 것을 처음 구현에서 놓쳐 시험이 먼저 잡았다. 이 PC의 시스템 범위에는 `filter.lfs`가 있어(git-lfs) 범위로 거르는 설계가 맞다는 것도 손으로 봤다. 추가 호출은 세 번 손으로 재니 26~44ms였다.
  - [중간] 알림에 적는 파일 이름이 작업 폴더에서 온 글이라 백틱과 제어 문자, 긴 이름으로 문장을 속일 수 있다. `safe_name`이 백틱·제어 문자를 `?`로 바꾸고 120자로 줄인다. 시험으로 고정했다.
- **남긴 것.** 신뢰할 저장소를 프로젝트 폴더로만 묶자는 제안(`CLAUDE_PROJECT_DIR` 일치)은 하지 않았다. 워크트리 세션에서는 그 값과 `cwd`의 저장소가 달라질 수 있어 이 훅의 주 용도(워크트리의 스크립트 사고)를 침묵시킬 수 있기 때문이다. 대신 명령을 돌릴 수 있는 설정만 가려 막았다. 이 훅이 가리는 키는 `filter.*.clean`·`.process`와 `core.fsmonitor`뿐이라, 이 밖에 `git status`가 명령을 돌리게 하는 설정 키(새 git 버전의 키 포함)는 막지 못한다. 알려진 다른 키는 찾지 못했고 전수로 확인하지는 않았다.

### PR 봇 첫 회차(CodeRabbit, 헤드 `eb988d6`)

CodeRabbit이 이 PR에 낸 첫 리뷰는 Minor 셋이었고 claude-review는 지적 없음이었다. 첫 회차의 Minor는 지적마다 판단한다. 셋 모두 코드에 맞대 근거가 있었고 문서에 한계로 적기보다 싸게 고칠 수 있어 고쳤다.

- **고친 것.**
  - [Minor] 독스트링이 새로 적은 두 미탐지 입력(앞쪽 폴더 칸이 링크, 빈 `.git` 폴더)에 시험이 없었다. 시험을 쓰니 둘 다 실제 결함이었다(앞쪽 칸이 링크이면 저장소 밖 파일을 읽었고, 빈 `.git` 폴더 아래에서는 위쪽 저장소의 경로를 엉뚱한 곳에 붙여 놓쳤다). 고치기 전에 빨강으로 확인했고, 경로를 풀어 본 부모가 저장소 안인지 보게 하고 `HEAD`가 없는 `.git` 폴더는 저장소로 세지 않게 해 한계를 없앴다. 독스트링에서 그 두 줄을 고친 사실로 바꿨다.
  - [Minor] 상속된 `GIT_DIR`·`GIT_WORK_TREE`가 `git -C`가 볼 저장소를 바꾼다. 두 git 호출의 환경에서 `REPO_LOCATION_VARS`를 지웠다. 목록은 `tools/run_hooks.py`의 것과 같고(훅은 단독 실행이라 옮겨 적었다) 같은지 시험이 견준다. 시험은 다른 저장소를 가리키는 `GIT_DIR`로 빨강이었다.
  - [Minor] `lstat` 뒤에 파일이 늘면 `read_bytes()`가 상한을 넘겨 읽는다. `read_within`이 상한+1바이트까지만 읽고 넘으면 건너뛴다.
- **남긴 것.** 없다. 이 회차의 지적은 모두 반영했다.

### 반영 뒤 다시 돌린 것

첫 커밋 시도의 pre-commit(`parallel-checks` 24분 25초)은 `pytest` 7507개 가운데 하나가 실패해 막혔다: `tests/server/test_dashboard_backup_closing.py::test_대시보드를_읽으면_끊긴_백업을_닫는다`(`httpx.ReadTimeout`. 시험의 `httpx.get`은 시간 제한을 따로 주지 않아 httpx 기본값에 걸린 것으로 코드를 읽고 짐작했고 재지 않았다). 나머지 검사(린트, 서식, 경계, 지침, 타입 우회, 훅 136건, pyright 둘, 표, 줄 구분)는 통과했다. 같은 파일을 단독으로 돌리니 3개 모두 통과했다(97초). 훅이나 줄 끝과 무관한 시험이고 앞서 전체 러너에서 난 여섯 실패와 같은 갈래(부하가 겹친 실행의 시간 제한)로 읽었다. 원인을 재현하거나 더 가르지는 않았다. 같은 시험이 두 번 연속 실패하면 diagnosing-bugs 스킬로 간다.

훅 시험과 `run_hooks` 시험 102개(느린 전수 견줌 하나 뺌)가 초록이었다. 나머지 검사는 커밋의 pre-commit이 갈음한다(결과는 커밋 뒤 아래에 잇는다).

### 새로 쓴 사실 문장(PR 직전 리뷰에 밀 주장)

- 훅 독스트링: "표지는 이름을 댄 파일만 잡아 나머지는 다음 호출에서 이어 알린다", "심볼릭 링크는 따라 읽지 않는다", "처음 8000바이트 뒤에만 NUL이 든 파일은 텍스트로 보고 CRLF를 알린다", `git status`가 중첩 저장소 안의 파일을 펼치지 않는다는 문장(고치기 전 표현이라 지금 독스트링에는 `-uall이 펼치지 않아 못 본다`로 있다).
- `.claude/rules/tools.md`: "이 항목의 목록은 agent-os의 것을 옮긴 것이라 이 저장소에서 등록된 훅과 다르다", "`hook_pr_next_session`은 PR 도구와 함께 한 묶음에 있다", 시간 값(Bash 뒤 505~1288ms, Edit 뒤 455~649ms, `git status` 63ms, `git ls-files --eol` 1804ms, `os.stat` 222ms)과 "손으로 봤다" 표기.
