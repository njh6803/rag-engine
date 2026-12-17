# diag-bundle 02: 릴리스 정보 경로와 시스템 권한을 더하고 `--version`의 줄을 짓는 일을 서버 층으로 옮긴다 · 2026-12-14

`next-session` 지시문으로 연 새 세션의 기록이다(Sonnet 5.5 / high). 시작 프롬프트는 `/implement .scratch/diag-bundle/issues/02-release-info-route.md`이고, 브랜치는 `feature/02-release-info-route`, 작업은 워크트리 `02-release-info-route`에서 했다. 나란히 여는 세 티켓(01, 02, 03) 가운데 둘째라서 `tidy-checkouts`는 돌지 않았다(첫 세션의 몫).

## 한 일

- 주 체크아웃은 `dev`에서 깨끗했고 이 티켓의 브랜치나 자리를 쓰는 세션은 없었다(`git worktree list --porcelain`). `EnterWorktree`가 딴 `worktree-02-release-info-route`를 `feature/02-release-info-route`로 바꿨다. 그때 `HEAD`는 `origin/dev`와 같은 `08591a0`이었다.
- 서버 층에 `release_info.py`(릴리스 번호와 계약마다 이름·값의 짝, `--version`의 줄)와 `admin_release_api.py`(`GET /api/v1/admin/release`, `operation_id` `get_release_info`)를 더했다. `main.py`의 `version_lines`와 그것만 쓰던 상수 import 여섯은 지우고 서버 층 함수를 부른다. `--version`이 찍는 글자와 필수 설정 없이 도는 것은 그대로다(`tests/test_version_command.py`가 고치지 않고 초록).
- 새 권한 `manage_system`을 `CookieAccess`와 권한 표에 더했다. 쿠키 요청은 시스템 관리자만 지나가고, 관리자와 인증 토큰은 403, 로그인하지 않은 요청은 401이다.
- 계약 파일 `openapi.json`을 다시 내고(`tools/export_openapi.py`) 화면의 API 코드를 다시 만들었다(`pnpm -C web run generate:api-client`). 계약 시험의 경로 수를 58에서 59로, 화면 쪽 `contract.test-d.ts`에 오퍼레이션 이름과 경로와 응답의 두 스키마를 더했다.
- 권한을 풀이한 글 둘에 시스템 화면을 더했다: `permissions.py`의 머리 주석과 admin 명세(`.scratch/admin/spec.md`)의 권한 두 줄(187, 188행).
- 시험을 먼저 썼다. `tests/server/test_release_info.py`(데이터베이스 없이)와 `tests/server/test_admin_release.py`(실제 서버와 테스트 PostgreSQL)다. 시험을 쓸 때의 빨강은 모듈이 없어서였다. 그래서 변이를 더했다.

## 변이로 본 빨강

`.scratch/diag-bundle/probes/release_route_mutations.toml`의 변이 다섯을 `tools/mutate.py`로 돌려 모두 기대한 빨강을 봤다(기준선 5개 초록). 변이마다 어느 시험이 빨개졌는지: 관리자 쿠키에 권한을 열면 `test_관리자의_쿠키는_403이다`, 인증 토큰에 열면 `test_인증_토큰은_403이다`, 권한 표에서 줄을 빼면 시스템 관리자도 403이라 `test_시스템_관리자의_쿠키로_부르면_…`, 응답의 계약을 거꾸로 내면과 `--version`이 첫 줄을 빼면 `test_응답의_값과_차례가_version_명령의_출력과_같다`다. 표지는 시험이 값을 끼워 만든 실패 메시지라 시험 소스에 글자 그대로 없다(`--check`의 메아리 점검이 지났다). 셀프 리뷰가 `_allows_tier`의 목록을 상수 하나로 모은 뒤 변이 1번의 원문이 달라져 표를 고쳤고, 그 변이를 다시 돌려 확인했다(아래 커밋 단계의 변이표 고침).

## 검사

- 끝 전체: `uv run ruff check .`과 `uv run ruff format --check .`는 초록, `uv run python tools/run_checks.py`는 7542 passed에 1 failed(아래), `lint-imports`와 `pyright`(리눅스 설정 포함)는 Passed, `pnpm -C web verify`는 58개 파일 1691개 시험이 초록이다.
- 실패 하나: `tests/server/test_permission_table.py::test_표대로_인증_토큰은_토큰을_허용한_줄만_열고_나머지는_403이다`가 전체 러너에서 `httpx.ReadTimeout`으로 빨갰다. 이 변경 뒤 두 번(DB 시험 묶음 138초, 러너 31분 4초). 둘 다 같은 자리였다. 시험이 오퍼레이션을 계약 파일의 차례로 토큰으로 부르는데 `list_groups` 다음인 `get_dashboard`가 끝나기 전에 5초 제한을 넘었다(그 앞 실행의 서버 로그에 대시보드 요청이 11,398ms로 찍혀 있다). 그 시험만 홀로 돌리면 초록이었고(26초), 그 파일 전체도 8개 초록이었다(76초). 이 PC에 다른 세션이 여럿 돌던 때다. 대시보드 코드는 이 변경이 건드리지 않았다. 대기열 `load-readtimeout-flake`(전체 시험을 병렬로 돌릴 때 서버 시험이 `ReadTimeout`으로 빨갛고 홀로 돌리면 초록이다)와 같은 종류의 새 사례로 보지만, 원인(대시보드가 왜 부하에서 11초까지 느려지는지)은 재지 않았다. 이 PR에서 시험을 고치지 않는다.

## 셀프 리뷰

범위: base `08591a0`, 변경 파일 11개, 커밋 0개, 미추적 6개(`admin_release_api.py`, `release_info.py`, 새 시험 둘, 변이 파일, 이 일지). 표준 축은 sonnet·high, 명세 축은 이 세션의 모델이다.

### 표준 축 보고(하드 위반 없음)

고친 것:
- `.scratch/admin/spec.md` 187행이 diag-bundle 명세 "권한"의 말이라며 따옴표로 인용한 문구는 그 명세에 글자 그대로 없었다(그 명세 397행은 "시스템 화면을 더한다"는 지시뿐이다). 인용 부호를 빼고, 명세 권한 절이 시스템 화면(진단 묶음과 릴리스 정보)을 더하게 했고 diag-bundle 티켓 02가 더했다는 설명으로 고쳤다.
- 같은 명세 188행의 "권한의 이름은 둘이다 … 셋이 됐다"에 `manage_system`이 더해 넷이 됐다는 표시를 더했다(살아 있는 문서의 옛 수).
- `release_info.py` 독스트링의 "원칙 VII이 드는 계약"은 원칙 VII에 변환 인터페이스가 든 것과 어긋났다. `src`에는 커넥터와 파서의 버전 상수만 있고 변환 인터페이스의 것은 없다(`TRANSFORM` 등으로 grep, 0건). 싣는 것은 버전을 정한 코드가 있는 다섯이고 변환 인터페이스는 아직 없어 싣지 않는다고 적었다. 이 문장은 `main.py`에서 옮겨 온 것이라 이번에 생긴 거짓은 아니다.
- `permissions.py`의 `get_release_info` 줄 주석이 진단 묶음에 계정 이름과 접속 주소가 든다는 사실을 이 경로의 이유로 들었다. 이 경로는 계정 이름을 내지 않는다. 명세 "권한"의 이유(권한의 이름이 하는 일을 가리키게 하고, 뒤에 백업만 맡는 단계가 생겨도 로그인 기록이 든 묶음이 딸려 가지 않게, 릴리스 정보는 쓰는 곳이 시스템 화면 하나뿐)로 고쳤다.
- Repeated Switches(판단): 시스템 관리자만 지나는 권한의 목록이 `_allows_tier`의 튜플에 있었고 시험에도 둘 있다. 소스의 것은 상수 `_SYSTEM_ADMIN_ONLY`(frozenset) 하나로 모아 `_allows_tier`가 쓰게 했다. 시험의 독립된 사본 둘(`_SYSTEM_ADMIN_ONLY`, 401 시험의 집합)은 소스와 따로 둬야 소스가 빠뜨린 것을 잡으므로 그대로 둔다. 같은 지적을 배경 보안 리뷰도 냈는데, 그 지적은 변이 1번이 `MANAGE_SYSTEM`을 일부러 뺀 순간의 파일을 본 것이라 실제 코드에는 해당하지 않았다(그때도 `test_관리자의_쿠키는_403이다`가 그 변이를 빨강으로 잡았다).
- 시험 중복: `test_release_info.py`의 글자 고정 목록(`test_version_command.py`, `tests/tools/test_release.py`의 `CONTRACT`와 세 벌)은 가짜 `ReleaseInfo`로 `version_lines`만 보는 시험으로 줄였다. 이름만 말하고 한 칸만 보던 시험은 지웠다. "설치된 패키지의 번호" 시험은 항진명제(구현이 곧 `release_number()`)라 `marker_release_number`를 쓰게 바꿨다. `test_admin_release`의 첫 시험은 이름이 말하는 값을 보도록 첫 계약 한 줄의 이름과 값을 단언에 더했다.

남긴 것:
- 라우터 안의 함수 이름 `release_info`가 모듈 이름과 같아 읽기 헷갈린다는 Mysterious Name(Nit). FastAPI가 함수 이름으로 계약 파일의 `summary`를 짓기 때문에 이름을 바꾸면 `openapi.json`과 화면의 API 코드를 다시 내야 하고, 선례의 짧은 이름(`dashboard`)과도 같은 꼴이라 남긴다.
- `_MANAGE_SYSTEM_COOKIE` 상수가 하나 더 느는 것(Nit). 선례(`_MANAGE_BACKUPS_COOKIE`)를 따른 것이다.
- `test_admin_release._version_output`이 `test_version_command._run_version`과 같은 꼴이라는 Duplicated Code. 두 시험 파일이 서로의 비공개 함수를 import하지 않는 것이 저장소의 관례라 남긴다. 처음부터 한 곳에 모을 이유가 생기면 `tests/support/`로 올린다.
- 403과 401 시험이 상태 코드만 단언한다는 것. 선례(`test_admin_backups.py`)도 같고, 이 경로의 실패 응답은 401과 403 상태뿐이라(티켓: "실패 응답이 없다") 본문 단언이 없다.

### 명세 축 보고(빠진 것과 범위 넘침 없음)

체크박스 여덟 항목을 하나씩 대조해 (a) 빠진 것과 (b) 범위 넘침이 없다고 했고, `main(["--version"])`의 출력과 `version_lines(read_release_info())`가 같은 것, 응답의 칸과 차례가 그 출력과 같은 것, 151개 시험 초록, `lint-imports`의 계약 둘 유지를 직접 돌려 확인했다. 지적은 셋이다.
- 고친 것: `permissions.py` 줄 주석의 이유가 명세 "권한"의 이유와 달랐다(위 표준 축과 같은 지적).
- 고친 것: 변이 파일의 머리 주석이 "코드를 깨뜨려 빨강을 본다"고 쓰는데 돌린 결과가 어디에도 없었다. 위 "변이로 본 빨강"에 결과를 옮겼다.
- 고친 것: `test_계약의_이름은_한국어_그대로이고_값은_글이다`가 첫 이름 하나만 보고 `test_계약은_이름과_값의_짝으로…`와 겹쳤다(표준 축과 같은 지적). 지웠다.
- 보고가 검증하지 못했다고 적은 것(MCP 도구 목록 불변, `pnpm -C web verify`, DB 시험 전체)은 이 세션이 돌렸다. MCP 도구 목록은 러너의 `tests/contract/`가 초록이었고, 웹 검증과 DB 시험은 위 "검사"에 있다.

### 밀 주장(PR 직전 리뷰의 브리프에 나열할 이번에 새로 쓴 사실 문장)

1. `release_info.py` 독스트링: "싣는 것은 원칙 VII이 드는 계약 가운데 버전을 정한 코드가 있는 다섯이다. 변환 인터페이스는 버전을 정한 코드가 아직 없어 싣지 않는다."
2. `permissions.py`의 `get_release_info` 줄 주석: "권한의 이름이 하는 일을 가리키게 하고, 뒤에 백업만 맡는 단계가 생겨도 로그인 기록이 든 진단 묶음이 딸려 가지 않게 백업의 권한에 얹지 않는다. 릴리스 정보도 쓰는 곳이 시스템 화면 하나뿐이라 같은 권한이다."
3. `permissions.py` 머리 주석: "권한의 이름은 넷이다"와 네 이름의 풀이.
4. `.scratch/admin/spec.md` 187행의 끝 설명(diag-bundle 명세 권한 절이 시스템 화면, 곧 진단 묶음과 릴리스 정보를 더하게 해 diag-bundle 티켓 02가 더했다)과 188행의 끝 설명(같은 절이 `manage_system`을 더해 권한이 넷이 됐다).
5. `_SYSTEM_ADMIN_ONLY` 주석: "새 권한을 더하면 여기에 넣는다(빠뜨리면 관리자도 지난다)".
6. 변이 파일 머리 주석: "표지는 시험이 값을 끼워 만든 실패 메시지라 시험의 소스에 글자 그대로 있지 않다".

### 다시 돌린 것

- `uv run ruff format src tests`와 `uv run ruff check .`: 초록.
- 변이 1번(원문이 바뀐 것): `--check`로 원문 다섯이 한 번씩 있는 것을 보고 그 변이를 다시 돌려 기대대로 빨강(`test_관리자의_쿠키는_403이다`).
- 반영으로 바뀐 코드의 시험: `test_release_info.py`, `test_admin_release.py`, `test_permission_table.py`, `test_openapi_contract.py`, `test_version_command.py`, `tests/tools/test_release.py` 163개 초록(3분 0초). 앞서 전체 러너에서 두 번 빨갰던 토큰 시험도 이 묶음에서는 초록이었다.
- 타입 검사(`pyright`)와 경계(`lint-imports`)와 전체 시험은 커밋이 부르는 pre-commit의 러너로 갈음한다. 반영 전 전체 러너의 `lint-imports`, `pyright`, `pyright-linux`는 Passed였다. 결과는 커밋 뒤 PR 본문에 적는다.
- `uv run python tools/sibling_overlap.py`: 이 브랜치의 새 번호 없음, 번호 겹침 없음, 형제가 쓴 가장 높은 헌법 버전은 2.0.10이다.
- 티켓을 `done`으로 바꿔 `uv run python tools/plan_table.py`로 `.scratch/plan.md`를 다시 냈다. 기능의 마지막 티켓이 아니라서 기능 계획의 `끝` 줄과 기능 단락은 더하지 않았다. 마이그레이션도 재색인도 계약 버전 올림도 없어(경로 하나를 같은 버전 `v1`에 더했다) 업그레이드 원고와 PR 제목의 느낌표도 없다.

## 커밋 단계

- 첫 커밋 시도가 pre-commit의 `mutation tables`(`tools/mutate.py --staged`)에서 빨갰다. `_allows_tier`를 `_SYSTEM_ADMIN_ONLY` 상수로 고치며 옛 튜플 줄(`if access in (CookieAccess.MANAGE_ACCOUNTS, CookieAccess.MANAGE_BACKUPS):`)이 사라져, 같은 파일을 가리키던 backup-upgrade의 변이표 `.scratch/backup-upgrade/probes/list_delete_mutations.toml`의 변이 "백업 경로를 관리자 쿠키에 연다"가 원문을 못 찾았다. 그 변이의 원문과 바꿀 글을 새 상수 줄(`MANAGE_BACKUPS`만 집합에서 빼는 꼴)로 고쳤다. 같은 파일을 가리키는 다른 표 셋(`account_management_mutations`, `search_test_mutations`, `schedule_api_mutations`)은 `--check`로 원문이 한 번씩 있는 것을 봤다.
- 그 변이를 직접 돌려 보니 기대대로 빨강이었지만 표지 `(200, 204)`가 출력에 없었다. 실제 출력은 `(200, 204, 202)`였다. 표를 쓴 뒤 백업 만들기 경로가 더해져 시험이 세 번째 값을 단언하게 된 것이라 이번 변경이 만든 어긋남이 아니고 그 전부터 있었다(`--staged`는 돌려 보지 않고 원문과 표지의 모양만 본다). 이 변이를 건드린 김에 표지를 `(200, 204, 202)`로 맞추고 다시 돌려 표지까지 맞는 기대 빨강을 봤다. 테스트 DB 주소를 환경변수로 주어야 기준선이 초록이다(`RAG_TEST_DATABASE_URL`).
- 커밋 `fc7405f`가 pre-commit 전체를 지났다: `ruff check`, `ruff format`, 병렬 검사(`lint-imports`, `pyright`, `pyright-linux`, `check-instructions`, `check-type-escapes`, `run-hooks`, `web`, `pytest` 1715.8초), 표와 줄 구분자 검사, `mutation tables`, 커밋 메시지. 앞서 두 번 빨갰던 토큰 시험도 이 전체 러너에서 초록이었다(부하가 낮았던 때다. 흔들림 자체는 그대로 대기열 `load-readtimeout-flake`의 몫이다). 인용 대조 경고 4건은 이 일지의 따옴표 인용이 원문과 글자 그대로 같지 않아서였고, 따옴표를 떼어 고쳤다.

## PR 직전 리뷰

CodeRabbit CLI(0.7.5)를 `coderabbit review --agent --include-untracked --base origin/dev`로 돌렸다(`Plan: Free`, `Seat: not assigned`인데도 `review_completed`로 끝났다). 범위는 19개 파일이다. 지적은 하나였고 오탐이다.

- 오탐: `main.py` 95행의 `--version`이 설정이 없는 이미지에서 깨질 수 있다는 Major 지적. `read_release_info()`와 `version_lines()`는 설정을 읽지 않고 상수와 `release_number()`만 부른다. 하위 에이전트가 환경변수를 비운 셸에서 `uv run rag-engine --version`을 쳐 6줄과 종료 코드 0을 보았고, `tests/test_version_command.py`가 `RAG_*`와 `.env`를 지운 환경에서 같은 것을 이미 검증한다.
- 고친 것 없음, 남긴 것 없음. 이 리뷰는 `/code-review`의 밀 주장 목록을 넘기지 못한다(CLI에 그 인자가 없다). 위 6개 밀 주장은 이 PR의 Claude Code Review 봇이 보는 몫으로 남는다.

## 회고

이 일지와 이 세션을 읽었다(`uv run python tools/sibling_overlap.py --journal`의 경로). 낸 후보는 여섯이고 승인 3, 기각 3, 넘김 0이다. 넘긴 것이 없어 사용자에게 묻지 않았다. 만료할 항목은 없었다(`tools/queue_open_rows.py`). 이 PR은 기능 PR이라 승인한 셋은 모두 반영하지 않고 대기열에 둔다.

### 승인

1. 변이표 검사가 느린 러너 뒤에 돈다. 사건은 이 세션의 첫 커밋 시도다. 전체 pytest가 든 `parallel-checks`가 1902.9초를 돈 뒤에야 `mutation tables`가 앞 기능 변이표의 원문이 0번이라며 막았다. 셀프 리뷰 반영으로 `_allows_tier`의 튜플을 상수 하나로 모은 것이 원인이다. 층은 훅 순서다. 몇 초 안에 끝나는 검사를 앞에 두면 실패가 30분 일찍 온다. 이미 있는 열린 항목이 같은 처방을 들고 있어 `precommit-mutations-after-tests`의 14회차로 센다(회차 5 이상이라 chore 배치 조건은 이미 찼다. 같은 일을 표지 쪽에서 푸는 항목은 `mutate-check-new-table-marker-quality`다).
2. 일지의 따옴표 인용이 글자 그대로가 아니다. 사건은 첫 커밋의 인용 대조 경고 4건이다. 명세의 문장에서 괄호 설명을 빼거나 안쪽 따옴표를 바꿔 옮긴 것이 셋이고 고치기 전 주석의 문장이 하나였다. 경고는 푸시 전에 따옴표를 떼는 것으로 풀었다. 열린 `check-quotes-verbatim-paste`의 20회차로 센다.
3. 서버 시험의 `ReadTimeout`. 사건은 전체 러너에서 `tests/server/test_permission_table.py`의 토큰 시험이 두 번 빨간 것이다(위 검사 절). 앞 항목 셋(`load-readtimeout-flake`, `load-time-assertion-margins`, `load-sensitive-time-tests`)은 2026-11-30에 만료돼 있었고 다시 올라온 열린 항목은 없었다. 가장 큰 회차 3에 하나를 더해 새 항목 `server-test-readtimeout-under-load`를 4회차로 썼다. 여러 곳에서 나는 같은 결함이라 사례를 고치지 않고 종류 전체를 한 곳에서 고치는 처방이다. 혼자 다시 돌려 지나가면 막지 않는 길은 게이트를 느슨하게 하므로 택하지 않았다. 되돌림은 PR 하나다.

### 기각

- 앞 기능 변이표의 낡은 표지. 표지가 백업 만들기 경로가 더해지기 전의 값이어서 직접 돌려 보고서야 알았다. 이 변경이 만든 어긋남이 아니고 이 PR에서 고쳤다. 어긋남을 훅이 알려면 변이를 돌려야 해서 커밋마다 시험 묶음을 다시 돌리는 값이 든다. 사건이 하나이고 고쳐서 닫혔다.
- 워크트리 가드가 git 명령과 리다이렉트를 합친 복합 명령을 거부한 것. 앱 가드가 그 자리에서 알렸고 단순 명령으로 바꿔 지나갔다.
- 주석을 다시 감싸는 도구가 문장 끝 괄호 앞에 공백을 넣은 것. 손으로 고쳤고 재현 입력을 남기지 않아 사건으로 세지 못한다. 같은 일이 다시 나면 그때 입력을 남겨 올린다.

### 세지 않은 것

- 이 일지를 싣는 커밋도 문서만 바뀌었는데 pre-commit이 전체 pytest를 돈다. 대기열 `probe-script-commit-full-pytest`가 같은 일을 다루지만 이 세션에서는 그 비용이 아직 나지 않아 회차를 더하지 않았다.

## 다음

- **이 티켓(02)은 PR 병합으로 닫힌다.** 병합한 뒤 나란히 돈 01(진단 묶음 폴더와 설정)과 03(접속 확인 포트)의 병합 상태를 `.scratch/plan.md`와 `git log origin/dev`로 본다. 04는 01을, 05는 02·03·04를 기다린다(일지 `2026-12-14-1839-diag-bundle-tickets.md`의 "티켓" 절 표).
- **이 티켓이 05에 넘기는 것.** 05의 묶음 생성은 `rag_engine.server.release_info`의 `version_lines(read_release_info())`를 인자로 받아 `release` 칸에 싣는다(티켓 02 첫 항목). 이 함수는 서버 층이라 05도 서버 층이다.
- **이 티켓이 다음 티켓에 넘기는 것.** 뒤에 진단 묶음 경로를 더하는 티켓은 `permissions.py`의 표에 `manage_system`으로 줄을 더하고, 새 권한을 더할 때는 `_SYSTEM_ADMIN_ONLY` 집합에도 넣는다(빠뜨리면 관리자도 지난다. 시험 쪽 독립 사본 `test_permission_table.py`의 `_SYSTEM_ADMIN_ONLY`가 그 빠짐을 잡는다).
- **대기열.** 회고가 둘의 회차를 더하고 하나를 새로 썼다(위 회고 절). `precommit-mutations-after-tests`는 14회차, `check-quotes-verbatim-paste`는 20회차이고, 새 항목 `server-test-readtimeout-under-load`는 만료한 `load-readtimeout-flake`에서 이어 4회차다. 셋 모두 하네스나 시험 묶음을 바꾸는 일이라 이 기능의 PR에 싣지 않고 chore 배치로 둔다(chore는 기능의 마지막 티켓 뒤에 연다).
