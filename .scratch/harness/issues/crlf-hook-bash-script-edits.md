# crlf-hook-bash-script-edits: 작업 사본의 CRLF 줄 끝을 편집 도구 뒤와 Bash·PowerShell 뒤에 바로 알린다

**What to build:** 작업 사본에 CRLF 줄 끝이 든 텍스트 파일이 생겨도 지금은 59분(13회차는 24분)짜리 전체 pytest나 전체 `run_checks`의 끝에서야 알려졌다. 같은 검사(`uv run python tools/check_line_separators.py`)를 손으로 치면 몇 초에 끝난다. 앞 티켓 `env-traps-crlf-and-utf8`이 검사 쪽(커밋 전)을 만들었고, 이 티켓은 파일이 만들어진 바로 그 순간에 알리는 계기 훅을 만든다. 막지 않고 알리기만 한다(`.claude/rules/tools.md`의 계기 훅). 다섯 번째 반영 기준은 대기열 항목이 이미 채웠다(15회차).

**길을 고른 결과.** 대기열이 적은 길과 함께 본 다른 자리를 이 PR이 어떻게 정했는지다. 수는 모두 이 워크트리에서 손으로 봤다(Windows, git 2.32.0, 추적 파일 3238개, 2026-12-11. 커밋하지 않은 `Measure-Command`와 임시 저장소다).

- **Write·Edit 뒤(`hook_line_separators.py`): 한다.** 이 훅은 쓴 파일을 이미 읽고 있어 CRLF 판정을 더하는 비용이 없다. 열한 번째 회차처럼 원인을 가리지 못한 사건이 편집 도구가 원인일 때도 이 길이 알린다.
- **Bash·PowerShell 뒤: 한다.** 원인이 적힌 회차는 모두 Bash의 스크립트(`write_text`)나 리다이렉트이고, 파일 이름은 명령 글에 없어 명령을 읽어 낼 수 없다. 그래서 작업 사본에서 바뀐 파일을 찾는다.
  - 후보는 `git status --porcelain -z -uall`이 낸 파일이다. 전체 훑기는 버렸다. 한 번씩 손으로 본 값은 옵션 없는 `git status --porcelain` 63ms(훅이 실제로 부르는 `git -c core.fsmonitor=false status --porcelain -z -uall`은 세 번 다시 쟀더니 131~156ms), `git ls-files --eol -c -o --exclude-standard` 1804ms, 추적 파일 전부의 `os.stat` 222ms다. 부하가 다를 때 리뷰 서브에이전트가 같은 명령을 다시 보고 값이 달랐다고 알렸으므로(`git ls-files --eol`이 2~4초대, `os.stat` 전부가 약 0.4초), 값이 아니라 차례(`git status` ≪ `os.stat` 전부 ≪ `git ls-files --eol`)만 근거로 쓴다. `git status`를 `GIT_OPTIONAL_LOCKS=0`으로 불러 병렬 `git add`·`commit`과 색인 잠금이 부딪치지 않게 한다(선례는 `tools/tidy_checkouts.py`). `-c core.fsmonitor=false`도 붙인다. 저장소 설정의 `core.fsmonitor`가 정한 명령을 `git status`가 돌리는데, 이 훅은 승인 없이 모든 Bash·PowerShell 호출 뒤에 돌기 때문이다(PR 직전 리뷰가 낸 것이고, 설정에 그 명령을 둔 임시 저장소로 고치기 전에 표지 파일이 만들어지는 것을 시험으로 봤다). 같은 갈래로, `.gitattributes`가 고른 `filter.<이름>.clean`·`.process` 명령도 `git status`가 돌릴 수 있어(PR을 연 뒤 자동 보안 리뷰가 냈다), 호출마다 먼저 `git config --show-scope --list -z`로 local·worktree 범위의 그런 키를 보고 있거나 설정을 읽지 못하면 그 저장소에서는 침묵한다. 하위 모듈은 자기 설정으로 `git status`를 따로 돌리므로 `--ignore-submodules=all`로 보지 않는다. 알림의 파일 이름은 작업 폴더에서 온 글이라 백틱과 제어 문자를 지우고 120자로 줄인다.
  - LF인 파일을 CRLF로만 다시 쓴 경우(바꿀 글을 찾지 못한 치환 스크립트가 그렇다)도 `git status`가 ` M`으로 낸다(임시 저장소에서 `.gitattributes`가 `* text=auto eol=lf`일 때 손으로 봤다. 세 번 쳐도 ` M`이 남았다). 그래서 후보에서 빠지지 않는다.
  - 같은 파일을 호출마다 되풀이해 알리지 않도록 세션·에이전트·경로·수정 시각·크기가 같으면 한 번만 알린다(`hook_ui_design`의 표지 모양). 이름을 대는 것은 열 개까지이고 표지도 이름을 댄 파일만 잡아서, 나머지는 다음 호출이 이어 알린다(셀프 리뷰가 잡은 것이다. 처음에는 이름을 대지 못한 파일의 표지까지 잡아 그 파일이 영영 알려지지 않았다). 세션을 모르거나 표지를 쓰지 못하면 호출마다 알린다. 심볼릭 링크는 따라 읽지 않는다.
- **pre-commit의 앞 단계: 이번에 바꾸지 않는다.** 설정에서 `check-line-separators`(46행)는 `parallel-checks`(32행) 뒤라 커밋 때도 11분 남짓 뒤에야 나온다. 그러나 pre-commit은 앞 훅이 실패해도 나머지를 돌려(`fail_fast`가 없다) 앞으로 옮겨도 기다리는 시간은 줄지 않는다. 시간이 든 것은 커밋 전에 손으로 돈 전체 pytest와 `run_checks`였고 거기에는 이 자리가 닿지 않는다. `fail_fast`를 켜는 것은 `ruff-format`이 파일을 고쳐 실패한 뒤의 훅까지 건너뛰게 하는 별개의 결정이라 손대지 않는다.
- **`run_checks`의 `CHECKS`에 더하기: 이번에 바꾸지 않는다.** 끝난 차례로 한 줄씩 찍으므로 몇 초 만에 빨강이 보일 수 있으나, 백그라운드로 돌리면 끝나야 읽어서 이번 사건의 59분을 줄이지 못한다.

**바꾸는 것.**
- `tools/hook_line_separators.py`: (1) Write·Edit 뒤에 CRLF 줄 끝이 든 파일을 알린다(`tools/check_line_separators.py`의 `crlf_in`과 같은 모양: 첫 CRLF의 줄·열과 CRLF 줄 수, 되돌리는 법). (2) Bash·PowerShell 뒤에 위 후보 파일을 읽어 CRLF가 든 텍스트 파일을 알린다. 텍스트 판정(처음 8000바이트에 NUL 없음, UTF-8로 읽힘)은 검사와 같다. 후보는 500개, 파일은 2MiB까지만 읽는다.
- `.claude/settings.json`: 이 훅을 `Bash|PowerShell`이 든 PostToolUse 묶음에 더한다(`tools/run_hooks.py`의 `REGISTRATION` 모양).
- `tools/hook_payloads.toml`, `tools/run_hooks.py`: Bash 발동·침묵 사례(CRLF 파일이 든 임시 저장소와 없는 저장소)와 Write·Edit의 CRLF 사례. 이 훅이 이미 있는 침묵 사례 `crlf.md`는 발동으로 바뀐다.
- `tests/tools/test_hook_line_separators.py`: 아래 수용 기준이 빨강에서 시작한다.
- `.claude/rules/tools.md`: Bash·PowerShell의 PostToolUse 훅 수와 이 훅의 시간 항목, 이 훅의 독스트링의 `못 보는 것`.

**못 보는 것(독스트링에도 적는다).** `git status`가 모르는 것(`.gitignore`가 가린 파일, 중첩 저장소 안의 파일, 커밋된 뒤 작업 사본이 깨끗한 파일), 후보 500개를 넘는 몫, 2MiB를 넘는 파일, 명령이 도는 동안 만들어졌다 지워진 파일, git 저장소가 아닌 자리의 명령, 이 훅이 돌기 전에 다른 세션이 만든 CRLF(세션마다 한 번 알린다), 처음 8000바이트 뒤에만 NUL이 든 파일(훅은 텍스트로 보고 알린다), 표지를 보기 전에 후보를 모두 읽는 비용(재지 않았다)과 지우지 않는 표지 파일. 커밋된 뒤 깨끗한 파일과 LF→CRLF만 바뀐 파일의 `git status` 판정은 git 버전에 기대므로 테스트가 고정하지 않는다(이 PC의 git 2.32.0에서 손으로 봤다).

**대기열:** crlf-found-only-by-full-pytest

**Status:** done

- [x] `hook_line_separators.context_for`가 Write·Edit한 파일의 CRLF를 알리고(첫 자리와 줄 수), 홀로 선 CR과 같은 파일에 함께 있어도 서로 가리지 않는다. 이진 파일과 UTF-8이 아닌 파일은 침묵한다. 빨강에서 시작했다
- [x] Bash·PowerShell 뒤의 판정이 `git status`의 새 파일·수정 파일 가운데 CRLF 텍스트 파일만 알리고, LF만 든 수정 파일·CRLF가 든 이진 파일·git 저장소가 아닌 `cwd`·지운 파일에는 침묵한다. 같은 세션에서 같은 파일을 두 번 알리지 않고 그 파일을 다시 쓰면(수정 시각이 바뀌면) 다시 알린다. 빨강에서 시작했다
- [x] 훅이 git을 부르는 곳마다 시간 제한이 있고(`tools/check_instructions.py`가 판정한다), 실패하면 아무것도 알리지 않는다(fail-open)
- [x] `.claude/settings.json` 등록이 `tools/run_hooks.py`의 모양이고 `uv run python tools/run_hooks.py`가 초록이다(Bash 발동 사례와 침묵 사례 포함)
- [x] 검사와 훅이 CRLF를 같은 모양으로 말한다(훅 시험이 `check_line_separators.crlf_in`과 견준다)
- [x] 알려진 빨강을 손으로 본다: Bash 스크립트가 `write_text`로 CRLF 파일을 만들게 한 임시 저장소에서 훅 명령을 돌려 `additionalContext`가 나온다
- [x] `.claude/rules/tools.md`의 훅 수와 시간 항목이 새 등록과 맞다(`uv run python tools/check_instructions.py` 초록). Bash 훅의 시간은 래퍼를 거쳐 잰 값을 적는다
- [x] `uv run pytest tests/tools`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run lint-imports`가 초록이다
- [x] 대기열 항목 `crlf-found-only-by-full-pytest`가 닫힘으로 바뀌고 닫힘 줄에 한 것과 남긴 것이 적혀 있다
- [x] 일지가 있고 셀프 리뷰 결과를 담는다
