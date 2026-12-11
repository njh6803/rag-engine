# to-tickets-evidence-file-exception: 티켓에도 코드를 읽은 근거 파일을 적을 자리를 연다 · 2026-12-11

대기열 항목 `to-tickets-path-rule-vs-evidence-file`(`to-spec-path-rule-vs-evidence-citation`의 18회차)을 반영하는 harness 티켓의 기록이다(Sonnet 5.5, high). 티켓은 `.scratch/harness/issues/to-tickets-evidence-file-exception.md`, 브랜치는 `chore/to-tickets-evidence-file-exception`이다. 나란히 연 다섯 티켓 가운데 넷째다. 계기, 한 것, 검증, 셀프 리뷰를 차례로 둔다. 커밋 전 검사와 PR 절은 그때 이어 쓴다.

## 계기

next-session 지시문으로 연 새 세션이다. 요청 범위는 PR과 병합까지다. `tidy-checkouts`는 묶음의 첫 세션이 돌기로 해서 이 세션은 돌지 않았다. `EnterWorktree`로 새 워크트리에 들어가 워크트리의 임시 브랜치 이름을 `chore/to-tickets-evidence-file-exception`으로 바꿨다. 이때 HEAD는 `origin/dev` 끝(`71c703a`)과 같았다. `uv run python tools/sibling_overlap.py`는 번호 겹침도 함께 고친 파일도 없다고 냈다. 일지 파일 이름은 처음 `1018`로 지었으나, PR을 열기 전에 `origin/dev`를 합치자 같은 분의 일지(`implement-skill-journal-pointer`)가 있어 이 PR이 늦게 병합되는 쪽이라 `1019`로 바꿨다(`merge.md` 병합 전 3). 이름을 인용한 곳은 없었다.

## 한 것

- `.claude/skills/to-tickets/SKILL.md` 마지막 문단에, 티켓에서 코드를 읽었다고 적은 사실은 근거 파일을 읽은 커밋(설치한 라이브러리의 소스면 설치한 버전)과 함께 그 문장 곁에 적는다는 예외를 달았다. 자리는 대기열 400·30 인용 뒤, 프로토타입 조각 예외 앞이다. 규칙 원문은 옮기지 않고 `docs/agents/issue-tracker.md`의 프로브와 근거 절을 가리킨다.
- 같은 파일 첫머리 `프로젝트 사본` 주석의 경로 규칙 항목에 이 예외와 출처를 한 문장으로 이었다. 센티널 낱말과 "일곱을 더했다"는 그대로다(앞 티켓이 `to-spec`에서 한 방식과 같다).
- `.claude/agents/spec-reviewer.md` 질문 1에, Further Notes에는 코드를 읽은 근거 파일 목록도 읽은 커밋과 함께 든다는 말을 달았다. 그 목록의 근거 항목은 열어 둔 결정이 아니라 판정 대상에서 빼고, 목록의 파일은 적힌 커밋의 내용으로 본다(`git cat-file -e`로 실재를, `git show`로 적힌 사실을 받치는지를, 라이브러리는 설치한 버전의 소스로). 체크리스트 4의 Glob과 Grep은 지금 작업 트리를 보므로 경로 표기가 지금의 저장소와 맞는지만 본다. 이 말은 박히지 않으면 티켓에 넘겨도 된다는 문장 뒤에 둔다. 이 문장은 PR 봇 회차 뒤의 모양이고, 처음에는 실재를 체크리스트 4로 보게 했다(아래 "PR 봇 회차").
- 티켓을 썼고 대기열 항목의 상태를 닫힘으로 고쳤다. `uv run python tools/plan_table.py`는 전체 계획을 바꾸지 않았다.

## 검증

- `uv run python tools/check_instructions.py`: 출력 없이 통과(종료 0).
- `uv run python tools/plan_table.py --check`: 통과(종료 0).
- 전체 pytest와 나머지 검사는 커밋이 부르는 pre-commit의 검사 러너가 돈다. `.claude/` 아래를 고쳤으므로 러너가 문서 변경으로 세지 않고 전체 pytest로 간다(앞 일지 "커밋 전 검사"와 같다).

## 셀프 리뷰

`code-review` 스킬로 기준 `71c703a`(`origin/dev` 끝)에서 수정 2개 파일, 미추적 2개(티켓, 일지), 커밋 0개를 두 축으로 봤다. 표준 축은 sonnet·high, 명세 축은 본 세션의 모델이다. Critical과 Major는 없었다.

**고친 것.**
- 새 예외가 대기열 400 인용 앞에 끼어 바로 뒤 문장의 "그 경로"가 가리키는 말이 흐려졌다(표준 축 Should-fix). `to-spec`의 같은 문장이 한 순서대로 인용 뒤, 프로토타입 조각 예외 앞으로 옮겼다.
- 명세의 Further Notes 목록을 가리키기만 해도 된다는 허용은 원천 절(`issue-tracker.md`)에 없는 것이었다(표준 축 판단, 명세 축 Minor가 같은 자리를 짚었다). 원천 절은 이 티켓이 고치지 않고 나란히 도는 세션이 고치므로 허용을 지웠다. 같은 지적이 짚은, 파일 없이 코드를 읽었다고만 적으면 근거를 댄 것이 아니라는 되풀이 문장도 함께 지워 규칙 원문을 한 곳에 둔다.
- `spec-reviewer`의 제외 설명이 판정 문장("코드를 읽고 판정한다")과 그 결과 문장("박히면…") 사이에 끼어 흐름을 끊었다(표준 축 Nit). "박히지 않으면 티켓에 넘겨도 된다" 뒤로 옮겼다.
- 목록의 파일이 실재하는지만 보고 적힌 사실을 받치는지는 보지 않을 수 있었다(표준 축 갈래 밟기, 명세 축 Minor). "읽을 것"대로 코드를 열어 본다는 말과, 그 커밋에 실재하는지 본다는 말을 더했다.
- 목록 통째 제외는 목록 한 줄에 열어 둔 결정이 섞이면 놓친다(명세 축 Minor). "근거 항목"만 빼도록 좁혔다.
- 두 새 문장이 "읽은 커밋"만 말해 설치한 라이브러리의 소스(설치한 버전이 그 버전이다, `issue-tracker.md` 30행)를 덮지 못했다(명세 축 Minor). 괄호로 "설치한 라이브러리는 설치한 버전"을 더했다.
- 티켓의 고치는 곳과 수용 기준 첫째를 위 고침에 맞추고, 티켓 `Status:`를 done으로, 체크박스를 닫았다(명세 축이 짚은 상태 줄).

**남긴 것과 이유.** 없다. `to-spec` 65행도 "읽은 커밋"만 말한다는 지적(명세 축)은 이 티켓의 대상이 아니다. `issue-tracker.md` 30행이 원천으로 이미 설치한 버전을 말하고 `to-spec` 문장은 그 절을 가리키므로 읽는 쪽이 원천에서 푼다.

**다시 돌린 명령.** 고친 뒤 `uv run python tools/check_instructions.py`를 다시 돌렸다(종료 0). 나머지 검사는 커밋이 부르는 pre-commit의 검사 러너로 갈음하고 결과는 커밋 뒤에 적는다.

## 커밋 전 검사

이 커밋은 마크다운만 바꿨는데도 전체 pytest로 간다. 러너가 `.claude/` 아래를 문서로 세지 않기 때문이다(앞 일지와 같다).

- 첫 시도: `10 failed, 7461 passed in 2553.46s`(42분). 실패 가운데 확인한 것은 트레이스백에 `ReadTimeout`이 찍힌 계약·서버 시험들이다(`test_search_complete.py` 넷, `test_search_min_score.py`, `test_tool_errors.py`, `test_delete_restore.py`, `test_skipped_documents_api.py`, `test_permission_table.py`, `test_dashboard_backup_closing.py`). 출력에서 `ReadTimeout`은 35번 나왔고, 열 개 시험 하나하나의 트레이스백은 열어 보지 않았다. 마크다운만 바꾼 변경과 무관한 모양이다. 실패 직후 손으로 보니 CPU 사용률 100%, `claude` 프로세스 40개, `python` 프로세스 81개였다. 같은 PC의 앞 티켓 일지와 같은 모양이고, 부하 때문이라는 판단은 어림이다. 시험도 훅도 건드리지 않았다. 따옴표 인용 경고 3건(경고만 하고 막지 않는다)은 따옴표를 떼어 풀었다.
- 둘째 시도: `2 failed, 7469 passed in 2381.81s`(40분). 실패는 `tests/contract/test_reindex_switch.py`의 하나와 `tests/server/test_ingest_sources.py`의 하나이고, 트레이스백에 `ReadTimeout`이 찍혔다. 첫 시도와 다른 시험이다. 실패 직후 CPU 사용률은 90%였다. 그 두 시험만 손으로 따로 돌리니(`RAG_TEST_DATABASE_URL`을 준 `uv run pytest`) 둘 다 통과했다(97.5초). 시험도 훅도 건드리지 않았다.
- 셋째 시도: 앞 시도와 같은 내용에 일지만 더해 다시 쳤고, 모든 검사가 통과해 커밋 `c5d70dd`가 만들어졌다. 이 커밋은 시험을 건너뛰지 않았다. 실패한 시험을 되풀이해 통과하는 때를 골라 쳤다는 점은 앞 시도의 따로 돌려 본 확인(둘째 시도)에 기댄 것이고, 시도마다 실패하는 시험이 달라지는 것은 부하 때문이라는 어림과 맞는다.

## PR 직전 리뷰

이 세션의 CodeRabbit 플러그인 연결이 인증을 요구해 CLI는 돌려 보지 않았고, `bug-perf-review` 에이전트와 내장 `/security-review`가 같은 축을 봤다. 범위는 기준 `71c703a`에서 `c5d70dd`까지 마크다운 다섯 파일이다. `/security-review`는 지적이 없었다(모두 지침과 기록 문서라 실행되는 코드가 없다). 에이전트에는 이 변경이 새로 쓴 사실 문장 여섯을 밀 주장으로 넘겼다(새 SKILL.md 문장과 원천 절의 일치, 새 예외의 자리, `spec-reviewer` 새 문장의 흐름과 체크리스트 4의 내용, 센티널과 "일곱을 더했다"의 수, 앞 티켓이 이미 고쳤다는 말, 일지의 시험 수치). 여섯이 모두 버텼다. 일지의 둘째 시도 수치는 그 출력 파일이 없어 에이전트가 확인하지 못했다(내가 그 시험 둘을 따로 돌려 본 값이다). Critical과 Major는 없었다.

**남긴 것과 이유.**
- `.claude/agents/spec-reviewer.md` 질문 1의 새 문장이 목록의 파일이 그 커밋에 실재하는지를 체크리스트 4로 보라고 하는데, 체크리스트 4의 Glob과 Grep은 현재 작업 트리를 본다(Minor). 읽은 커밋 이후 파일이 옮겨지거나 지워졌으면 있던 파일을 없다고 내거나, 그 커밋에 없던 파일을 통과시킬 수 있다. 맞는 지적이다. 고치려면 `.claude/` 아래를 다시 건드려 전체 pytest를 한 번 더 통과해야 하고(앞 두 시도가 부하로 막혔다), 검토자가 Bash로 `git cat-file -e <커밋>:<경로>`를 쓸 수 있어 어긋난 결과가 드물다. 그래서 이 PR에는 싣지 않고, PR 봇 회차가 `.claude/` 아래를 또 고치게 하면 그 커밋에 함께 싣는다. 한 줄 후보: 그 커밋에 실재하는지는 `git cat-file -e <커밋>:<경로>`(라이브러리는 설치본 경로)로, 경로 표기는 체크리스트 4로 본다.
- `to-tickets`의 새 예외 앞 "다만"이 바로 앞의 역사 서술 문장에 붙어 읽힌다(에이전트가 오탐으로 거르고 동작 영향이 없다고 판정한 것). 위 Minor와 같은 커밋에 문구를 다듬을 수 있으면 그때 함께 다듬는다.

## PR 봇 회차

PR #184를 연 뒤 `@coderabbitai review`로 CodeRabbit을 불렀다. 헤드 `0558e50`에서 `wait_ci`가 CodeRabbit(Finished)과 claude-review를 포함해 모든 검사가 통과했다고 냈다. 두 봇의 첫 회차다. Critical과 Major는 없었다.

**고친 것(첫 회차의 Minor와 Nit을 지적마다 판단했다).**
- CodeRabbit Minor 둘과 claude-review Minor 하나가 같은 문장을 짚었다. `spec-reviewer` 질문 1의 새 문장이 읽은 커밋에 실재하는지를 체크리스트 4로 보게 하는데 그 도구는 지금 작업 트리를 본다는 것이고(PR 직전 `bug-perf-review`의 Minor와 같다), 적힌 사실을 받치는지를 연다고 할 때도 어느 판을 여는지 말하지 않는다는 것이다. 위 "PR 직전 리뷰"에서는 전체 pytest 한 번을 더 치르는 비용 때문에 남기고 봇 회차에 함께 싣기로 했는데, 세 곳이 같은 문장을 짚어 고치는 쪽으로 판단했다. 새 문장을 목록의 파일은 적힌 커밋의 내용으로 본다는 말로 바꿨다. 실재는 `git cat-file -e <커밋>:<경로>`로, 사실을 받치는지는 `git show <커밋>:<경로>`로, 설치한 라이브러리는 설치한 버전의 소스로 보고, 체크리스트 4는 경로 표기가 지금의 저장소와 맞는지만 본다.
- claude-review Nit: `to-tickets`의 새 문장 앞 "다만"이 바로 앞의 대기열 400·30 인용 문장에 붙어 읽힌다(위 PR 직전 리뷰에서 남긴 것과 같다). "경로 규칙의 예외:"로 시작하도록 바꿨다.
- 티켓의 고치는 곳 2를 위 고침에 맞췄다.

**새로 쓴 사실 문장(손으로 봤다).** `spec-reviewer` 질문 1에 든 git 명령의 동작을 손으로 쳐 봤다. `git cat-file -e HEAD:.claude/agents/spec-reviewer.md`는 종료 0이었고, 없는 파일이나 그 커밋에 없던 파일(`71c703a`에 없던 이 티켓 파일)은 종료 128이었다. `git show 71c703a:.claude/skills/to-tickets/SKILL.md`는 옛 판의 내용을 냈고 새 문구 "경로 규칙의 예외"는 거기 없었다. 고친 뒤 `uv run python tools/check_instructions.py`는 통과했다(종료 0).
