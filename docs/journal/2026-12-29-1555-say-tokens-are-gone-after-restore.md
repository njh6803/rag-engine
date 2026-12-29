# api-port-and-reader-token 03: 백업을 복원하면 새 토큰이 사라진다는 것과 다시 만드는 법을 그 자리에서 알린다 · 2026-12-29

- 이 세션은 open-session 이 보낸 꼴이 아니라 사람이 손으로 열어 지시문을 붙여 넣은 클라우드 세션이다(첫 줄이 시작 프롬프트가 아니라 `다음 작업:` 줄이다). 세션 정보의 `origin`이 `desktop_app`이고 부모 세션이 없다(`get_session`). 앞 세션의 open-session 이 열지 못했는지 쓰이지 않았는지는 모른다(`tools/hook_prompt_directive.py`의 "손으로 연 세션").

티켓은 `.scratch/api-port-and-reader-token/issues/03-say-tokens-are-gone-after-restore.md`, 브랜치는 `feature/03-say-tokens-are-gone-after-restore`(`origin/dev`의 `3ac91926`에서 땄다). 요청 범위는 PR과 병합까지이고, 헌법과 용어집의 글은 고치기 전에 사용자에게 보이고 승인받는다. 이 티켓은 둘 다 고치지 않는다. 시각은 한국 시각이다.

## 한 일

- 구현 전에 단언을 더해 실패를 봤다. `tests/test_backup_restore_command.py`는 "확인할 것"의 4번 줄이 없어 1 failed, `BackupsPage.test.tsx`는 넷째 항목의 글이 옛것이라 1 failed, 33 passed였다.
- 복원 명령의 4번과 5번, 백업 화면 "복원한 뒤 할 일"의 넷째를 명세 "백업을 복원한 뒤"의 글로 고쳤다.
- 설치 안내: 16절의 4번에 사라진다는 것과 명령을 더했고, 14절의 두 되돌리는 길에 각각 한 문단을 더했고, "확인할 것"이 16절과 "같습니다"라고 적은 문장을 다를 수 있다는 말로 고쳤다. 안내가 드는 릴리스 번호는 태그 `v0.1.0-rc.1`~`rc.6`을 `git grep`으로 대 봤다. 여섯 모두 `create-reader-token`이 없고 `"/tokens"` 경로는 있다.

## 비교용 사진

- 클라우드 컨테이너에서 세션 시작 훅이 띄운 Docker 데몬으로 돌렸다.
- 다시 찍기 전에 `pnpm -C web visual:admin -g "organisms-backupsview--"`를 돌렸다. 26개 가운데 `restore-open`과 `restore-without-backup`의 4개(폭 둘)만 실패하고 22개가 통과해, 이 컨테이너가 정답 사진을 그대로 다시 그리는 것으로 봤다.
- `pnpm -C web visual:admin:update -g "organisms-backupsview--restore-open|organisms-backupsview--restore-without-backup"`가 4 passed였고 바뀐 사진은 여덟 장이다(`git status --porcelain`). 네 장(`restore-open`의 320·1280 밝은 것, `restore-without-backup`의 320·1280 어두운 것)을 열어 더한 두 문장이 잘리지 않은 것을 봤다.

## 셀프 리뷰 (커밋 전)

범위: base `3ac91926f89199fb1acc33dcdbe6da26782ef932`, 커밋 0개, 고친 파일 6개(리뷰를 부를 때. 정답 사진은 그 뒤에 다시 찍었다), 미추적 1개(이 일지).

### 표준 축 (Critical 0, Major 0, Minor 0, Nit 4)

1. Nit. 이 일지의 옛 번호 인용 "(대기열 72)"은 대기열 폴더로 풀리지 않는다. 고쳤다. 그 말이 나온 자리(`tools/hook_prompt_directive.py`)를 가리킨다.
2. Nit. "사람이 손으로 열었다"의 근거가 첫 줄 모양뿐이다. 고쳤다. `get_session`의 `origin`과 부모 세션 없음을 더했다.
3. Nit. 설치 안내의 "관리자 페이지나 관리 API"에서 `0.1.0-rc.1`, `rc.2`에는 관리자 페이지가 없다. 남겼다. "이나"라 거짓이 아니고, 관리 API의 길이 함께 있다.
4. Nit. 새 단언을 더한 시험의 이름이 토큰 안내와 서명 키 안내를 드러내지 않는다. 남겼다. 티켓은 그 파일에 단언을 더하라고 하고, 시험을 따로 만들면 진짜 도구로 백업과 복원을 한 번 더 돌아야 한다.

성립했다고 보고된 것: 태그 `rc.1`~`rc.6`의 `src`에 `create-reader-token`이 없음, "그려 둔 보드에 없다"(`bk.dc.html`, `bk-m.dc.html`), 볼륨 길이 복원 명령을 치지 않음, "서버는 멈춰 있어"(코드를 읽었고 실행하지 않았다고 했다).

### 명세 축 (Critical 0, Major 0, Minor 0, Nit 1)

빠진 요구와 요청하지 않은 동작은 없다고 했다. 4번, 5번, 화면 넷째의 글이 명세와 글자까지 같은 것을 코드로 비교했고, `rc.4`~`rc.6`의 복원 명령이 옛 4번, 5번을 찍는 것을 확인했다고 했다.

1. Nit. `0.1.0-rc.1`, `rc.2`에는 관리자 페이지가 없어 볼륨 되돌리기 문단의 "관리자 페이지나 관리 API" 가운데 관리 API만 된다(표준 축 3과 같다). 남겼다. 명세의 글을 따랐고 "이나"라 막히지 않는다.

판정 뒤에 제품의 글과 시험은 더 고치지 않았다.

## 확인 (커밋 전)

- `tests/test_backup_restore_command.py` 23 passed, `tests/tools/test_deploy_guide.py` 14 passed(안내의 문장 하나를 다듬기 전), `BackupsPage.test.tsx` 34 passed.
- `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run lint-imports`가 0으로 끝났다.
- `uv run python tools/sibling_overlap.py`는 0이었다. 설치 안내를 PR 305와 PR 312도 고친다(번호 겹침 없음).

## PR 직전 리뷰

`coderabbit` 명령이 이 컨테이너에 없어(`command -v coderabbit`이 1) `bug-perf-review` 서브에이전트(버그·성능)와 내장 `/security-review`(보안)로 갈음한다.

### 버그·성능 축 (`bug-perf-review`)

범위: 기준 `3ac91926`, 스테이지한 파일 15개(정답 사진 8장 포함). 지적 0건(유효 0, 오탐 0, 보류 0). pytest, pnpm, docker는 띄우지 않았다고 했다.

- 맞다고 보고된 것: `checklist_lines(None)`을 불러 4번, 5번이 명세의 글과 같음, `rc.1`~`rc.6`에 `create-reader-token` 없음, 들여 쓴 bash 블록도 안내 시험이 읽고 `-T`가 있음, 사진 두 장(`restore-open-320-dark`, `restore-without-backup-1280-light`)에서 더한 두 문장이 잘리지 않음. 리뷰를 마칠 때까지 `restore-open-1280-dark`와 `restore-without-backup-320-light`는 본 세션도 리뷰어도 열지 않았다. 그 뒤에 본 세션이 둘을 열어 여덟 장을 모두 봤고, 잘린 글은 없었다.
- 참고(지적 아님): 14절의 볼륨 되돌리기 길은 업그레이드한 뒤에 회수한 토큰과 막은 계정이 되살아나고 비밀번호가 돌아간다는 것도 알리지 않는다(리뷰어가 읽고 판단했고 실행하지 않았다). 이 티켓 전부터 없던 글이고 명세는 사라지는 토큰만 요구해 고치지 않았다. 별도 작업으로 제안했다.

### 보안 축 (내장 `/security-review`)

범위: 커밋 `e8fea1af` 하나. 서브에이전트 하나가 봤고 HIGH, MEDIUM 지적이 없어 오탐을 거르는 단계는 돌리지 않았다. 빌드, 시험, docker는 띄우지 않았다고 했다.

- 봤다고 한 것: 명령 글은 고정 문자열이라 끼워 넣을 입력이 없고, 화면 글도 고정 문자열이다. 동작과 인증은 바뀌지 않았다. 일지, 티켓, 시험, 커밋 메시지에 비밀이나 개인 정보가 없다. 사진 여덟 장에는 예시 값만 있다.
- 따져 보고 지적으로 내지 않은 것: 범위를 정했던 토큰을 `--replace`로 다시 만들면 모든 지식베이스를 보고 만료가 없는 토큰이 된다. `docker compose exec`를 칠 수 있는 운영자만 돌릴 수 있고, 글이 관리자 페이지에서 다시 발급하라고 알린다.

## 커밋

- `e8fea1af`. pre-commit이 모두 통과했다(pytest 1315.4초, 웹 검사 208.1초, pyright 41.6초). 헌법 버전 검사는 볼 파일이 없어 Skipped였다. 첫 시도는 제목이 72자를 넘어 훅이 거절해 줄였다.
- 커밋 뒤 `git fetch origin`을 쳤고 `origin/dev`는 그대로였다.

## PR 봇 회차

PR은 njh6803/rag-engine#313이다. 머리 `60e18852`에서 CI의 검사가 모두 통과했다(`verify`, `visual`, `standalone`, `eval-full` 포함). claude-review는 "지적 없음"이었다. CodeRabbit 첫 회차는 Minor 셋을 냈고, 셋 다 고치지 않고 스레드에 까닭을 답했다.

1. 같은 이름의 토큰이 있으면 `--replace`가 그것까지 회수한다는 것을 먼저 알리라. 백업할 때 살아 있던 토큰과 백업 뒤에 발급해 함께 쓰던 토큰의 이름이 같을 때만 일어난다. `create-reader-token`으로는 그런 둘을 만들 수 없고 관리자 페이지나 관리 API로 발급했을 때 생긴다. 설치 안내 5절이 프로그램마다 다른 이름을 쓰라고 적고, 명령이 회수한 개수와 영향을 찍는다. "확인할 것" 4번은 명세가 글자 그대로 정한 글이라, 더할지는 사용자에게 알리고 맡긴다.
2. 빈칸이 있는 이름은 따옴표로 감싸라고 적으라. 따옴표 없이 치면 종료 코드 2로 끝나고 아무것도 바뀌지 않는다. `<이름>` 꼴은 설치 안내 5절에 이미 있는 꼴이다.
3. `rc.1`, `rc.2`에는 관리 API만 안내하라. "관리자 페이지나 관리 API"라 관리 API의 길이 남는다(셀프 리뷰에서 본 것과 같다).

## 회고

후보 7개다. 승인 1(새 대기열 항목이고 이 세션에서 반영한 것은 없다), 기각 6, 넘김 0이다.

- 승인(새 항목). `web-single-test-run-from-package-dir` 1회차: `web/apps/admin`에서 `vitest`를 쳐 34개가 모두 실패했다. `web/`에서 `pnpm -C web exec vitest run <경로>`로 다시 돌렸다.
- 기각. `python3`을 직접 불렀다. 훅이 그 자리에서 막았다.
- 기각. Bash에서 `cd web`을 쳤다. 훅이 그 자리에서 막았다.
- 기각. `.env`가 걸리는 Grep 제외 무늬를 썼다. 훅이 그 자리에서 막았고 `git grep`으로 했다.
- 기각. 커밋 제목이 72자를 넘었다. 훅이 그 자리에서 막았다.
- 기각. 클라우드에서 `set_session_title`의 `self`가 거부됐다. 훅이 넣는 안내(`tools/hook_prompt_directive.py`의 `TITLE_FALLBACK`)가 세션 ID를 넘기라고 이미 적는다.
- 기각. 일지의 옛 번호 인용이 대기열 폴더로 풀리지 않았다. 셀프 리뷰가 커밋 전에 잡았다.

만료: 만료할 항목이 없었다(`tools/queue_open_rows.py`, `--ref origin/dev` 둘 다).

## 다음

- 이 티켓으로 04(`.scratch/api-port-and-reader-token/issues/04-real-install-scene-and-feature-note.md`)가 풀린다. 01, 02, 03이 모두 `done`이다. 04가 기능의 마지막 티켓이라 `끝` 줄과 기능 단락은 거기서 쓴다.
- 04는 설치 구성을 실제로 띄워 검색까지 본다. 그 시험은 가짜가 아닌 임베딩 서버를 쓰고(`tests/standalone/test_standalone_compose.py` 머리 설명), 클라우드 컨테이너에서는 `ghcr.io`의 그 이미지를 2026-12-29에 받지 못했다(대신 쓰는 이미지로 띄우면 검색은 볼 수 없다). 그래서 04는 Docker가 켜진 개발 기계에서 연다.
- 릴리스 안내에 따로 적을 업그레이드 절차는 없다(데이터베이스 모양과 계약 파일이 그대로다).
- 사용자가 정할 것: 복원 안내("확인할 것" 4번과 설치 안내 16절)에 "같은 이름의 읽기 토큰도 회수된다"는 경고를 더할지. 더하려면 명세의 글을 먼저 고친다.
- 티켓 밖의 일: 설치 안내 14절의 볼륨을 되돌리는 길은 회수한 토큰과 막은 계정이 되살아나고 비밀번호가 돌아간다는 것을 알리지 않는다. 별도 작업으로 제안해 두었다.

