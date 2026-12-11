# probe-round-prior-state: 앞 회차가 바꾼 상태도 잰 조건이라는 글머리를 "프로브와 근거" 절에 더한다 · 2026-12-11

대기열 항목 `probe-round-inherits-prior-state`(22회차)를 반영하는 harness 티켓의 기록이다(Sonnet 5.5, high). 티켓은 `.scratch/harness/issues/probe-round-prior-state.md`, 브랜치는 `chore/probe-round-prior-state`이다. 나란히 연 다섯 티켓 가운데 하나이고 대상 파일이 서로 겹치지 않는다(`docs/agents/issue-tracker.md`는 이 세션만 고친다). 계기, 한 것, 검증, 셀프 리뷰를 차례로 두고, 커밋과 PR 직전 리뷰, PR 봇 회차, 회고, 다음은 이어 쓴다.

## 계기

next-session 지시문으로 연 새 세션이다. 요청 범위는 PR과 병합까지다. 주 체크아웃이 `origin/dev`보다 커밋 3개 뒤처져 있어(로컬 `3584c2d`, 원격 `71c703a`) `tidy-checkouts`를 먼저 돌아 루트를 당겼다. 병합된 로컬 브랜치 `worktree-install-guide-and-restore-scene` 하나를 지웠다. 그 뒤 `EnterWorktree`로 새 워크트리에 들어가 브랜치를 `chore/probe-round-prior-state`로 바꿨다. `uv run python tools/sibling_overlap.py`는 번호 겹침과 함께 고친 파일이 없다고 냈다.

## 한 것

- `docs/agents/issue-tracker.md`의 "프로브와 근거" 절에 글머리 하나를 더했다("잰 조건과 출력이 덮는 범위를 문장에 붙인다" 바로 뒤). 앞 회차가 서비스를 멈추거나 파일과 데이터를 바꾸고 되돌리지 않았으면 뒤 회차의 값은 그 상태 위에서 잰 것이라 그 상태도 잰 조건이라는 말이다. 문장을 쓰는 쪽은 값을 낸 회차 앞에 상태를 바꾼 회차가 있는지 보고 문장에 붙인다. 프로브를 짓는 쪽은 상태를 바꾼 회차의 끝에 되돌리거나, 되돌리지 않으면 뒤 회차의 출력에 그 상태를 찍는다.
- 글머리가 든 사례는 `.scratch/admin/probes/admin_port_relay/run.py` 1070~1071행(`stopped_round("server")` 다음에 다시 올리는 호출 없이 `stopped_round("admin", ...)`)이다. 코드를 읽었다는 표기로 파일과 읽은 커밋 `71c703a`를 함께 적었다.
- 검사로 옮길 길이 있는지 먼저 봤고 없다고 판단했다. 근거는 티켓에 적었다. 상태를 바꾼 회차와 값을 적은 문장을 잇는 표지가 글에 없고, 멈추는 명령을 찾는 검사는 뒷정리(`down -v`, `rm -f`)까지 잡는다.
- 티켓을 썼고 대기열 항목을 닫았다.

## 검증

- 손으로 돌린 검사: `uv run python tools/check_instructions.py`는 출력 없이 통과했고, `uv run python tools/plan_table.py --check`도 통과했다(전체 계획은 바뀌지 않는다). `uv run python tools/queue_open_rows.py --search probe-round-inherits-prior-state`가 닫은 항목을 읽어 `닫힘 22회차`로 냈다(닫힘 줄의 모양이 도구에 읽힌다).
- 잔존: `git grep --untracked -n -F "잰 조건" -- . ':!docs/journal' ':!.scratch/retro-queue'`가 이 티켓과 `docs/agents/issue-tracker.md`의 두 글머리만 냈다. 새 글머리를 베낀 사본은 없다.
- 티켓의 수치(13개 파일, 55곳, 15곳)는 Grep 도구로 `.scratch` 아래 프로브 파일(`*.py`, `*.mjs`, `*.sh`, `*.ps1`, `*.yaml`)에서 패턴을 쳐서 낸 손으로 본 값이다. `.scratch/release-image/probes/standalone/run.py`의 15곳은 열어서 대부분 뒷정리인 것을 봤고 나머지 12개 파일은 열지 않았다. 그래서 거짓 양성이 많을 것이라는 말은 어림이라고 티켓에 적었다.
- 전체 pytest는 돌리지 않았다. 문서만 바꾼 커밋이라 pre-commit의 검사 러너가 pytest를 문서 시험 여섯으로 좁혀 돌렸고(아래 커밋 절), 나머지 검사는 러너가 그대로 돌았다.

## 셀프 리뷰

`code-review` 스킬로 기준 `71c703a`(`origin/dev` 끝)에서 수정 2개 파일, 미추적 1개(티켓), 커밋 0개를 두 축으로 봤다. 표준 축은 sonnet·high, 명세 축은 본 세션의 모델이다.

### 표준 축

하드 위반은 없었다. 티켓 서식, 대기열 항목의 닫힘 꼴, `queue_open_rows.py`가 닫힘 22회차로 읽는 것, `check_instructions.py` 통과, 잔존(`잰 조건`에서 새 글머리, 앞 글머리, 티켓만 걸린다)을 모두 확인했다. 밀 주장 (가)~(다)는 맞았다. 사례의 두 호출은 1070행과 1071행이고, 이 파일에서 서비스를 올리는 `compose("up"`은 1089행 하나뿐이며 `start`, `restart`, `unpause`는 없다. 패턴을 다시 치니 13개 파일 55곳, `standalone/run.py` 15곳이었다. 그 15곳 가운데 뒷정리는 약 9곳이고 단계 이름이 두 곳, 일부러 서버나 프록시를 멈추는 곳이 셋이고 주석이 하나다.

**고친 것.**
- 티켓 7행에 적었던 1070행부터 1089행 사이에 다시 올리는 호출이 없다는 말이 1089행의 `compose("up"`과 부딪쳐 반례처럼 보였다. "1070행과 1071행의 두 호출 사이"로 줄이고 `compose("up"`은 1089행 하나뿐이고 시작 전에 한 번 돈다는 말을 더했다.

**남긴 것과 이유.**
- 없음.

### 명세 축

Critical·Major는 없었다. 밀 주장 (가)는 맞았다(`run.py` 1070·1071행, 두 호출 사이와 `measure` 안에 다시 올리는 호출이 없고 `compose("up"`은 1089행 `bring_up` 하나뿐이다. `run_out.txt`는 U1 상태 500, U2 상태 504). (나)의 수도 맞았고, 두 근거는 대체로 성립한다고 봤다. 다만 "뒷정리가 대부분"은 열어 본 한 파일의 인상이고 `backup-upgrade/probes/standalone-bundle/run.py`의 서버를 멈추는 `stop` 호출 다섯 곳은 진짜 상태 변경이라, 글자로 못 가린다는 결론은 타당하되 거짓 양성만 있는 것은 아니다. 새 글머리는 두 쪽을 모두 담았고 앞 글머리의 말을 옮기지 않았다. 범위 넘침은 없었다.

**고친 것.**
- 티켓에 적었던 문장을 쓰는 쪽보다 앞선 자리이므로 이 문장을 먼저 둔다는 말이 글머리의 실제 순서(문장을 쓰는 쪽이 먼저)와 어긋났다(Minor). 글머리가 그 점을 적는다는 말로 고쳤다.
- 22회차 사건이 새 글머리의 범위 밖이라는 말이 티켓과 닫힘 줄 어디에도 없었다(Minor). 티켓의 "바꾸지 않는 것"과 닫힘 줄에, 그 사건은 앞 글머리의 몫이라고 적었다.
- 티켓의 "1070~1089행"은 표준 축이 먼저 짚은 것과 같은 지적이라 위에서 고쳤다.

**남긴 것과 이유.**
- 티켓이 `stopped_round`는 `compose stop`만 부른다고 적은 것이 `docker inspect`와 요청 한 번도 부른다는 지적. 둘 다 상태를 바꾸지 않아 뜻이 같다고 보고 두었다가, 다음 PR 직전 리뷰가 그 뜻이 티켓 본문에 없다고 짚어 고쳤다(아래 PR 직전 리뷰 절).

## 커밋

커밋 `192a194`(제목 "chore: 앞 회차가 바꾼 상태도 잰 조건이라는 지침을 더한다 (harness probe-round-prior-state)")가 들어갔다. 첫 시도는 제목이 80자라 commit-msg 훅이 pre-commit 검사 전에 막았고, 줄여서 다시 쳤다. pre-commit의 검사 러너가 모두 통과했다(문서 시험 여섯으로 좁힌 pytest 포함). 인용 대조는 경고 4건을 냈다. 모두 셀프 리뷰가 고치기 전의 옛 티켓 문구를 일지가 따옴표로 옮긴 곳이라, 아래 후속 커밋에서 따옴표를 떼고 풀어 썼다.

## PR 직전 리뷰

CodeRabbit CLI는 이 계정에서 쓰지 못해 `bug-perf-review`(밀 주장 일곱을 브리프에 넣었다)와 내장 `/security-review`로 갈음했다.

- `/security-review`: 발견 없음. 바뀐 파일이 모두 마크다운이고 실행되는 코드, 워크플로, 설정, 권한이 바뀌지 않았다.
- `bug-perf-review`: Critical·Major 없음, Minor 셋. 밀 주장 일곱은 모두 맞았다(사례의 행 번호, 수치 13개 파일 55곳과 15곳, 닫힘 줄이 `queue_open_rows.py`에 읽히는 것, 체크박스 일곱, 일지의 서술, 저장소 안의 어긋나는 문장 없음, 따옴표 인용).

**고친 것.**
- 일지 명세 축 절의 `stop server` 다섯 곳이 실제와 달랐다. `backup-upgrade/probes/standalone-bundle/run.py`에서 `stop server`는 1047, 1213, 1345, 1511행 네 곳이고, `stop postgres`(1241행)와 서비스 이름 없는 `stop`(1514행)이 따로 있다. 서버를 멈추는 호출로 세면 다섯이라 "서버를 멈추는 `stop` 호출 다섯 곳"으로 고쳤다.
- 일지 표준 축 절의 일부러 서버를 멈추는 장면이 넷이라는 말이 주석(727행의 `docker kill`)을 센 값이었다. 서버나 프록시를 멈추는 곳은 704, 742, 773행의 셋이라 "셋이고 주석이 하나다"로 고쳤다.
- 티켓 3행의 `stopped_round`는 `compose stop`만 부른다는 말이 `docker inspect`와 admin 포트 GET도 부르는 사실과 어긋났다. 상태를 바꾸는 호출은 `compose stop`뿐이라는 뜻을 티켓 본문에 직접 적었다. 셀프 리뷰에서 이 서술을 뜻이 같다고 남겼던 판정을 이 지적이 뒤집었다.
- 인용 대조 경고 넷은 옛 문구를 따옴표로 옮긴 일지의 줄이었다. 따옴표를 떼고 옛 티켓에 적었던 문구라는 점을 풀어 썼다.

**남긴 것과 이유.**
- 티켓 3행이 서버도 멈춰 있었다는 조건이 빠졌다고 과거형으로 적은 것이 `.scratch/admin/spec.md`가 이미 고쳐진 지금과 어긋나 보인다는 지적(오탐으로 판정). 티켓의 "이번에 바꾸지 않는 것"이 그 명세 문장이 이미 봇 리뷰에 잡혀 고쳐졌다고 밝히고 있다.

## PR 봇 회차

PR 182를 연 뒤 첫 회차(머리 `ddf59be`)의 결과다. `tools/wait_ci.py 182`가 모든 검사가 통과했고 CodeRabbit이 끝났다고 냈다.

- claude-review: 지적 없음. 바뀐 파일이 마크다운 넷뿐이라 경계, MCP 도구, 계약, 플러그인 자리, 클라이언트 의존을 건드리지 않았다고 PR 코멘트에 적었다.
- CodeRabbit(`@coderabbitai review`로 요청): 인라인 지적 하나(Minor). 일지 검증 절이 전체 pytest가 돈다고 적었으나 문서만 바꾼 커밋은 pytest를 문서 시험 여섯으로 좁혀 돈다(`.pre-commit-config.yaml`), 같은 일지 커밋 절의 기록과도 다르다는 지적이다. 맞아서 고쳤다(위 검증 절의 마지막 줄).
- CI: `python`, `web`, `visual`, `e2e`, `image`, `standalone`, `eval-fast`, `eval-full`, `ticket`, `title`, `verify`가 통과했다.

## 회고

후보가 없다. 이 세션에서 일어난 일을 셋으로 갈라 봤다.

- 커밋 제목이 80자라 `PreToolUse` 훅이 pre-commit 전에 막았다. 훅이 설계대로 돈 것이고 잃은 것이 없다(고침 하나는 사건 하나이고 회차를 세지 않는다).
- 셀프 리뷰에서 티켓의 서술 하나를 뜻이 같다고 남겼다가 PR 직전 리뷰가 뒤집었다. 지적을 남기는 판정이 한 번 틀린 사건이고, 같은 꼴이 되풀이된 기록을 이 세션에서는 찾지 않았다. 회차를 세지 않고 일지에만 남긴다.
- 인용 대조 경고 4건은 일지가 고치기 전의 옛 문구를 따옴표로 옮긴 것이었다. 훅이 경고만 하는 설계대로였고, 풀어 쓰면 풀린다.

## 다음

- 이 티켓의 처방은 지침 글머리 하나다. 이 지침 뒤에도 앞 회차가 바꾼 상태를 붙이지 않은 문장이 나면 그때 retro가 훅 후보로 올릴지 정한다.
- 항목 `probe-round-inherits-prior-state`는 닫았다. 그 승인 줄의 22회차 사건(출력이 덮는 범위를 넘겨 적은 꼴)은 앞 글머리 "잰 조건과 출력이 덮는 범위를 문장에 붙인다"의 몫으로 남겼고, 새 지침을 더하지 않았다. 같은 꼴이 또 나면 그때 retro가 회차를 센다.
- 나란히 연 나머지 티켓 넷(`implement-skill-journal-pointer`, `mutate-check-new-table-markers`, `to-tickets-evidence-file-exception`, `crlf-hook-bash-script-edits`)은 각자의 세션이 맡는다.
