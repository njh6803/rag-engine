# open-session-window-title: 인계 열기가 지금 앱의 창과 폴더를 다시 읽게 한다 · 2026-12-22

`tools/open_session.ps1`이 앱 창을 찾지 못해 새 세션을 열지 못하던 것을 고친 세션의 기록이다(Opus 5.6). 티켓은 `.scratch/harness/issues/open-session-window-title.md`, 브랜치는 `chore/open-session-window-title`다. 사용자가 설계 인터뷰 세션은 직접 열고 스크립트를 고쳐 달라고 했다.

## 한 일

- 앱의 `app.asar`(19.39161.7.0)를 읽어 창 제목이 `Claude` 또는 `<세션 제목> — Claude`임을 봤다. 스크립트는 `Claude`와 똑같은 제목만 찾고 있었다.
- agent-os의 두 고침을 옮겼다. 창 찾기는 열린 PR 748에서, 폴더 읽기는 병합된 PR 741에서 왔다. PR 748의 모델 이름 바꾸기는 형제 브랜치 `chore/default-models-5-6`의 일이라 옮기지 않았고, 주석의 홀로 쓰인 판은 이 저장소의 말인 버전으로 적었다.
- 시험은 agent-os의 파일을 통째로 옮기지 않고 두 고침의 몫만 다시 썼다. 사례 여럿을 pwsh 한 번에 넘겨, 앱을 만지는 함수는 가짜로 바꿔 메뉴의 열림과 접힘까지 본다.
- 일을 마친 뒤 `origin/dev`에 같은 고장의 대기열 항목 open-session-send-window-not-found가 들어와 있어, dev를 받고 티켓이 그 항목을 가리키게 한 뒤 닫았다.

## 번복

- 처음에 agent-os에도 고친 버전이 없다고 사용자에게 말했다. `dev`와 `main`만 본 말이었다. 사용자가 되물어 다시 찾으니 열린 PR 748에 고침이 있었다.

## 셀프 리뷰

`code-review` 스킬로 base `d64de408`에서 수정 1개 파일, 미추적 2개, 커밋 0개를 두 축으로 봤다. 표준 축은 sonnet·high, 명세 축은 본 세션의 모델이다. Critical은 없었고 명세 축에서 Major가 하나 나왔다.

**고친 것.**
- 명세 축 Major. `Read-ShownFoldersFromMenu`가 환경 메뉴 버튼의 상태를 읽지 못하면 접힌 것으로 쳐, 메뉴가 열린 채 폴더 경로를 돌려줄 수 있었다. `Test-Expanded`가 읽기 실패에도 거짓을 내기 때문이다. 읽지 못하면 던지는 `Get-ExpandState`를 두고 `Collapsed`라고 읽힌 때만 접힌 것으로 치게 했다. agent-os의 원본에도 있는 결함이라 두 저장소의 스크립트가 여기서 갈렸다.
- 명세 축 Minor. 켜진 폴더를 확실히 읽지 못한 까닭이 멈춤 문구에 실리지 않아 던지게 했고, 입력창이 바뀌어 멈출 때도 메뉴를 읽지 못한 까닭을 붙였다.
- 두 축 Minor. `open-session` 스킬이 지금 앱에서도 스크립트가 환경을 고른다고 적어, 고르지 못하고 멈춘다는 문장을 더했다. 지시문이 바뀌어 멈추는 갈래에 폴더를 읽는 사이도 넣었다.
- 표준 축 Minor. `tests/tools/test_hook_prompt_directive.py`의 독스트링이 가리키는 대조는 agent-os의 시험에 있어 그렇게 고쳤다. 옮기며 빠뜨린 손으로 돌렸다는 말을 주석에 되돌렸다.
- Nit. `param`의 까닭을 잘못 적은 주석, `Select-CheckedFolderPaths`의 주석, 티켓의 기준과 기록의 문구를 사실에 맞췄다.

**남긴 것과 이유.**
- `Find-FolderByName`이라는 이름(폴더가 아니라 이름이 같은 메뉴 요소를 찾는다). agent-os와 이름을 같게 두어 다음에 옮길 때 견주기 쉽게 했다.
- 환경 메뉴를 펼치고 접는 모양이 `Select-ComposerFolder`에도 있는 것. 그 함수는 지금 앱에서 항목을 찾지 못하는 길이라 그것을 고칠 때 함께 본다.
- 원문 글자를 맞대는 시험 둘. `Send-Prompt`와 `Invoke-Row`는 앱 없이 돌릴 수 없어 차례와 넘기는 값만 본다.
- 폴더를 확인한 뒤 보내기 전에 사람이 폴더를 바꾸는 틈. 전부터 있었고 스킬 4단계의 `cwd` 확인이 보낸 뒤에 잡는다.

**PR 직전 리뷰에 밀 주장(이 반영으로 새로 쓴 문장).**
- 티켓: agent-os의 코드는 환경 메뉴 버튼의 상태를 읽지 못하면 메뉴가 접힌 것으로 쳤다.
- 스킬: 앱 7.37095.0.0부터는 환경 항목이 라디오 버튼이 아니라 체크 상자라 스크립트가 고르지 못하고 멈춘다.
- 스크립트 주석: 켜진 폴더를 확실히 읽지 못하면 까닭과 함께 던지고 빈 배열을 돌려주지 않는다.

## PR 직전 리뷰

CodeRabbit CLI 0.7.5를 `coderabbit-review` 서브에이전트로 돌렸다(기준 d2674a71, 커밋하지 않은 변경 일곱 파일). 리뷰가 끝까지 돌았고(`review_completed`), `auth status`는 `Plan: Free`, `Seat: not assigned`였다. 지적은 하나이고 유효했다.

- 고친 것(Minor. CLI는 major로 냈고, 앱이 그 상태를 내는 것을 본 적이 없어 서브에이전트가 낮췄다): `Read-FolderMenuItems`가 체크 상자의 상태가 켜짐도 꺼짐도 아니면(Indeterminate) 꺼진 것으로 적었다. 켜졌는지 모르는 항목이 있으면 멈춘다는 판정을 이 상태만 빠져나갔다. 상태를 항목으로 바꾸는 `New-FolderMenuItem`을 떼어 내, 꺼졌다고 읽힌 것만 꺼진 항목으로 치게 했다. 새 시험이 고치기 전에 이 상태에서 빨간 것을 봤다.
- 보지 못한 몫: 리뷰가 도는 동안 적은 회고의 대기열 파일 둘(`sibling-repo-fix-search-skips-open-prs`, `test-db-port-excluded-by-windows`)과 이 지적을 고친 줄은 CLI가 보지 않았다. 다시 돌리지 않았다.

## 검증

- 새 시험 파일은 옮기기 전에 여섯이 모두 빨갰고 지금은 아홉이 초록이다. 스크립트를 일곱 갈래로 망가뜨려 저마다 시험이 빨개지는 것을 커밋하지 않은 변이 표로 손으로 봤다.
- `uv run python tools/run_checks.py`를 `d64de408` 위에서 돌려 모두 Passed였다(pytest 1210.3초. 중재 세션의 슬롯 안에서 돌렸다). dev를 받은 뒤의 전체 검사는 커밋의 pre-commit이 갈음한다.
- 실제 앱에서는 읽기만 했다. 고친 `Get-ClaudeWindow`가 창 하나를 찾았고 `Invoke-Row`는 없는 행 이름에 `row-missing`을 냈다.
- 실제 앱에서 `-Action send`는 돌리지 않았다. 돌리면 화면이 새 세션으로 넘어가는데 사용자가 같은 앱에서 인터뷰를 보고 있었다.
- 시험 데이터베이스의 기본 포트 55432가 Windows 예약 범위에 들어 45433에 따로 띄웠다.

## 회고

후보 다섯, 승인 2, 기각 3, 넘김 0. 만료할 항목은 없었다(`uv run python tools/queue_open_rows.py`와 `--ref origin/dev` 둘 다 없음을 냈다).

- 승인(더하는 것, 1회차로 대기열에 둔다): agent-os의 `dev`와 `main`만 보고 고친 버전이 없다고 사용자에게 말했다. 고침은 열린 PR에 있었다. 간 자리는 대기열 `sibling-repo-fix-search-skips-open-prs`(1회차)다.
- 승인(열린 항목이 이미 처방한 사건): 시험 데이터베이스의 기본 포트가 Windows 예약 범위에 들어 다른 포트로 따로 띄웠다. 간 자리는 대기열 `test-db-port-excluded-by-windows`(2회차)다.
- 기각(리뷰가 제 몫을 한 것): 메뉴의 상태를 읽지 못한 것을 접힌 것으로 치던 결함을 셀프 리뷰 명세 축이 잡아 커밋 전에 고쳤다.
- 기각(이미 있는 훅이 그 자리에서 막은 것): 40줄을 넘는 heredoc과 다른 체크아웃을 향한 git 명령이 막혀, 파일로 쓰고 이 작업 폴더에서 다시 쳤다.
- 기각(도구가 그 자리에서 알린 것): 변이 표의 확인 문구가 시험 원문과 겹치거나 출력에 없어 `tools/mutate.py`가 세 번 거부했다. 문구만 고쳐 다시 돌렸다.
