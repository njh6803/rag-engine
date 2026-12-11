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
- 전체 pytest와 나머지 검사는 커밋이 부르는 pre-commit의 검사 러너가 돈다.

## 셀프 리뷰

`code-review` 스킬로 기준 `71c703a`(`origin/dev` 끝)에서 수정 2개 파일, 미추적 1개(티켓), 커밋 0개를 두 축으로 봤다. 표준 축은 sonnet·high, 명세 축은 본 세션의 모델이다.

### 표준 축

하드 위반은 없었다. 티켓 서식, 대기열 항목의 닫힘 꼴, `queue_open_rows.py`가 닫힘 22회차로 읽는 것, `check_instructions.py` 통과, 잔존(`잰 조건`에서 새 글머리, 앞 글머리, 티켓만 걸린다)을 모두 확인했다. 밀 주장 (가)~(다)는 맞았다. 사례의 두 호출은 1070행과 1071행이고, 이 파일에서 서비스를 올리는 `compose("up"`은 1089행 하나뿐이며 `start`, `restart`, `unpause`는 없다. 패턴을 다시 치니 13개 파일 55곳, `standalone/run.py` 15곳이었다. 그 15곳 가운데 뒷정리는 약 9곳이고 단계 이름이 두 곳, 일부러 서버를 멈추는 장면이 넷이다.

**고친 것.**
- 티켓 7행의 "1070~1089행 사이에 다시 올리는 호출이 없다"가 1089행의 `compose("up"`과 부딪쳐 반례처럼 보였다. "1070행과 1071행의 두 호출 사이"로 줄이고 `compose("up"`은 1089행 하나뿐이고 시작 전에 한 번 돈다는 말을 더했다.

**남긴 것과 이유.**
- 없음.

### 명세 축

Critical·Major는 없었다. 밀 주장 (가)는 맞았다(`run.py` 1070·1071행, 두 호출 사이와 `measure` 안에 다시 올리는 호출이 없고 `compose("up"`은 1089행 `bring_up` 하나뿐이다. `run_out.txt`는 U1 상태 500, U2 상태 504). (나)의 수도 맞았고, 두 근거는 대체로 성립한다고 봤다. 다만 "뒷정리가 대부분"은 열어 본 한 파일의 인상이고 `backup-upgrade/probes/standalone-bundle/run.py`의 `stop server` 다섯 곳은 진짜 상태 변경이라, 글자로 못 가린다는 결론은 타당하되 거짓 양성만 있는 것은 아니다. 새 글머리는 두 쪽을 모두 담았고 앞 글머리의 말을 옮기지 않았다. 범위 넘침은 없었다.

**고친 것.**
- 티켓의 "문장을 쓰는 쪽보다 앞선 자리이므로 이 문장을 먼저 둔다"가 글머리의 실제 순서(문장을 쓰는 쪽이 먼저)와 어긋났다(Minor). 글머리가 그 점을 적는다는 말로 고쳤다.
- 22회차 사건이 새 글머리의 범위 밖이라는 말이 티켓과 닫힘 줄 어디에도 없었다(Minor). 티켓의 "바꾸지 않는 것"과 닫힘 줄에, 그 사건은 앞 글머리의 몫이라고 적었다.
- 티켓의 "1070~1089행"은 표준 축이 먼저 짚은 것과 같은 지적이라 위에서 고쳤다.

**남긴 것과 이유.**
- 티켓의 "`stopped_round`는 `compose stop`만 부른다"가 `docker inspect`와 요청 한 번도 부른다는 지적. 둘 다 상태를 바꾸지 않아 뜻이 같아서 두었다. 이 서술은 티켓에서 "상태를 바꾸는 호출은 `compose stop`뿐"의 뜻으로 읽힌다.
