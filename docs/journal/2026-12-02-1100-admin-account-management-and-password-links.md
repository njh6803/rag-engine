# admin 06: 계정 관리, 비밀번호 링크, 내 비밀번호 바꾸기 · 2026-12-02

`next-session`이 낸 지시문으로 연 세션의 기록이다(Sonnet 5.5 / high). 시작 프롬프트는 `/implement .scratch/admin/issues/06-account-management-and-password-links.md`이고, 브랜치는 `feature/06-account-management-and-password-links`, 작업은 같은 이름의 워크트리다. 나란히 연 티켓은 10(화면 틀과 로그인 화면)이다.

## 한 것

- 경로 일곱을 더했다. 계정 관리 다섯은 `/api/v1/accounts` 아래(`list_accounts`, `create_account`, `create_password_link`, `set_account_active`, `unlock_account`)에 두고, 링크로 비밀번호 정하기(`set_password_by_link`, 로그인 없이 연다)와 내 비밀번호 바꾸기(`change_my_password`, 로그인만 하면 된다)는 `/api/v1/auth` 아래에 둔다. 관리 API의 `/api/v1/admin` 아래에 두지 않은 까닭은 443의 프록시가 그 아래를 통째로 넘기기 때문이다.
- 권한 표에는 계정 관리 다섯을 `manage_accounts`(인증 토큰은 403)로, 링크로 비밀번호 정하기를 공개(쿠키만)로, 비밀번호 바꾸기를 로그인만 하면 되는 줄로 더했다. 새 라우터를 요청 로그의 경로 템플릿 목록(`RestAssembly.routes`)에도 더했다.
- 링크의 토큰은 32바이트 난수를 URL에 쓰는 base64로 적은 글이다. 서버에는 SHA-256 해시, 계정, 만든 때, 기한(24시간), 쓴 때, 못 쓰게 한 때만 둔다. 링크를 다시 만들면 앞의 쓰지 않은 링크가 못 쓰게 되고, 계정을 비활성으로 바꾸면 쓰지 않은 링크가 모두 못 쓰게 된다.
- 링크로 비밀번호 정하기의 판정은 형식 → 링크(없거나 쓰였거나 기한이 지났거나 못 쓰게 한 것이면 404 `link_unusable`) → 비밀번호 규칙이다. 새 해시는 트랜잭션 밖에서 짓고, 저장 트랜잭션이 계정의 줄과 링크의 줄을 이 차례로 잠가 링크를 다시 판정한다. 같은 링크로 동시에 온 요청 둘은 하나만 성공한다. 성공하면 잠금과 틀린 횟수를 지우고 그 계정의 로그인을 모두 끊는다.
- 내 비밀번호 바꾸기의 판정은 형식 → 새 비밀번호의 규칙(틀린 횟수에 들지 않는다) → 잠김(409 `account_locked`) → 지금 비밀번호 견줌(틀린 횟수를 미리 하나 늘린다. 틀리면 422이고 어긴 칸은 `current_password`) → 저장이다. 견주는 사이 해시가 바뀌었으면(링크로 비밀번호가 정해졌으면) 아무것도 바꾸지 않고 같은 422다. 성공하면 바꾼 브라우저의 로그인만 남기고 그 계정의 다른 로그인을 모두 끊는다.
- 계정 목록은 시스템 관리자를 먼저, 나머지를 이름순(글자 코드 순서)으로 낸다. 비활성 계정도 든다. 상태(`active`, `disabled`, `password_unset`)는 계정 줄에서 이끌어 낸다. 시스템 관리자의 계정에 비활성으로 바꾸기나 링크 만들기를 하면 409 `account_protected`이고, 이 판정은 이미 그 상태인지보다 먼저다.
- 오류 코드 여섯(`account_not_found` 404, `account_already_exists` 409, `account_protected` 409, `account_disabled` 409, `account_locked` 409, `link_unusable` 404)을 Problem Details의 코드 집합에 더하고 머리 주석의 개수를 스물아홉에서 서른다섯으로 고쳤다.
- 로그인 기록의 종류 일곱(`account_created`, `account_disabled`, `account_enabled`, `link_created`, `password_set_by_link`, `password_changed`, `unlocked`)을 일마다 남긴다. 계정 칸에는 그 일을 당한 계정을, 행위자 칸에는 그 일을 한 계정을 적는다. 이미 그 상태라 바뀐 것이 없으면 적지 않는다.
- 포트(`OperatorStore`)에 `list_accounts`, `set_disabled_at`, `end_other_logins_of`, `add_password_link`, `get_password_link`, `lock_password_link`, `mark_password_link_used`, `revoke_unused_links_of`를 더하고 PostgreSQL 어댑터가 구현했다. 마이그레이션은 더하지 않았다(`password_links` 표는 0006이 이미 만들었다).
- `openapi.json`과 화면 API 코드를 다시 만들고 `contract.test-d.ts`의 두 목록(오퍼레이션, 경로)에 일곱을 더했다.
- 시험은 `tests/server/test_accounts_api.py`(계정 관리와 링크로 비밀번호 정하기), `tests/server/test_password_change.py`(내 비밀번호 바꾸기), `tests/adapters/test_operator_store_accounts.py`(어댑터), `tests/domain/test_operators.py`와 `test_errors.py`(도메인)다. 지원 코드는 `tests/support/login_world.py`의 `cookie_of`와 `logged_in_cookie`다.
- 변이 표 `.scratch/admin/probes/account_management_mutations.toml`.

## 알게 된 것

- 권한 검사가 요청 본문의 형식 검사(422)보다 먼저다. 그래서 시스템 관리자가 아닌 관리자의 쿠키로 형식이 틀린 본문을 보내도 403이다. 이 순서를 시험이 못 박는다(`test_관리자의_쿠키는_계정_경로_다섯이_모두_403이고_본문의_형식도_보지_않는다`).
- 이 환경의 ruff는 한글을 폭 2로 센다(E501은 100). 글자 수로 가늠한 한글 줄이 여럿 넘쳤다. 시험 이름도 마찬가지다.

## 판단

- 경로의 이름은 소문자로 바꾸지 않고 규칙에 댄다(`AccountNameInPath`의 `pattern`). 본문의 이름은 영문 대문자를 소문자로 바꾼 뒤 규칙에 댄다. 경로 쪽은 어긴 이름이 다른 계정을 가리킬 길을 두지 않으려는 것이다.
- 링크 토큰의 주소는 서버가 조립하지 않고 토큰만 낸다. 화면이 자기 주소로 `#` 뒤에 붙인다(주소의 `#` 뒤는 서버 로그와 프록시 로그에 남지 않는다).

## 검사

- 손으로 친 것: `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run lint-imports`, `pnpm -C web verify`가 모두 종료 코드 0이다(셀프 리뷰 반영 뒤에 다시 쳤다. pyright가 편집 중간에 낸 진단은 편집 사이의 값이었고 마지막 실행은 0이다).
- 검사 러너(`uv run python tools/run_checks.py`)를 한 번 끝까지 돌렸다. 시험 6453건 가운데 3건이 빨강이었고 모두 이 변경이 바꾼 값을 따라가지 않은 옛 단언이었다. `test_openapi_contract.py`의 `OPERATION_COUNT`(34에서 41) 둘과, 링크로 비밀번호 정하기의 경로가 아직 없어 404라고 가정한 `test_cookie_login.py`의 시험 하나(이제 본문이 없으면 422)다. 고친 뒤 두 파일이 초록이다.
- 첫 커밋 시도의 pre-commit 검사 러너가 1290초 걸려(평소 약 770초) 시험 1건이 빨강이었다. `test_admin_pull_source_stuck_calls.py::test_권한_오류도_끊긴_폴더와_같은_응답이다`의 응답 시간 단언이 3.015초로 한도 3.0초를 넘었다. 이 변경이 건드리지 않은 파일이고(`git diff origin/dev`가 비었다) 그 파일만 홀로 돌리면 열세 건이 모두 초록이다(71초). 다른 세션이 같은 기계에서 돌아 부하가 겹친 흔들림으로 보고 단언은 고치지 않고 같은 내용으로 다시 커밋했다.
- 변이(`.scratch/admin/probes/account_management_mutations.toml`): 열아홉 가운데 열아홉이 기대대로 빨강이다. 처음 돌린 열일곱 가운데 셋(비활성으로 바꿀 때 쓰지 않은 링크를 못 쓰게 하기, 틀린 횟수도 잠금도 없는 계정의 잠금 풀기, 저장 전 링크 다시 판정)이 초록으로 남아 시험을 더했다. 마지막은 계정의 줄을 다른 연결로 잡아 두고 요청이 줄 잠금에서 기다릴 때 링크를 못 쓰게 바꾸는 시험이다. 셀프 리뷰가 낸 둘(요청 로그의 경로 목록, 기한의 시각 경계)의 변이를 더해 그 둘만 돌렸다.

## 셀프 리뷰

범위는 기준 브랜치(`origin/dev`)와의 갈림점 `63f0606`과 같은 `HEAD` 위의 미커밋 작업(수정 19개)과 미추적 파일 여덟(`app/accounts.py`, `app/passwords.py`, `server/account_api.py`, 시험 셋, 변이 표, 일지)이다. 커밋은 0개다. 표준 축은 sonnet·high, 명세 축은 본 세션 모델로 돌렸다. 두 축 모두 Critical·Major는 없었다.

고친 것:

- 명세 축 (a), 요청 로그의 경로 틀을 지키는 시험이 없었다. `RestAssembly.routes`에서 `*account_router.routes`를 지워도 초록이었다. `test_request_logging.py`에 시험(`test_계정_경로도_템플릿으로_남고_계정_이름은_남지_않는다`)과 변이를 더했다.
- 명세 축 (c)와 표준 축 Minor, `auth_api.py` 머리 독스트링이 "다섯"과 "판정 차례는 `app.login`이 정한다"로 남아 있었다. 일곱과 `app.passwords`로 고쳤다.
- 표준 축 Minor, README의 구조 절이 새 모듈 셋을 싣지 않았다. 고쳤다.
- 표준 축 Minor, `account_api.py`의 `link_expires_at` 설명이 "링크를 쓸 수 있는 마지막 때"였는데 `PasswordLink.is_usable`은 `now < expires_at`라 그 시각 자체는 쓸 수 없다. 설명을 "이 시각부터 못 쓴다"로 고치고 시각 자체를 보는 시험(`test_기한의_시각_자체부터_링크는_쓸_수_없다`)과 변이를 더했다.
- 표준 축 Minor, 잠금 대기를 보는 시험이 `pg_stat_activity`를 데이터베이스로 거르지 않아 병렬로 도는 다른 작업자의 대기에도 통과할 수 있었다. `datname = current_database()`를 더했다.
- 표준 축 Minor, `app/accounts.py` 머리 독스트링이 "잠기지 않은 계정의 잠금 풀기는 적지 않는다"였는데 코드는 틀린 횟수가 있으면 잠기지 않았어도 `unlocked`를 적는다. "틀린 횟수도 잠금도 없는 계정"으로 고쳤다.
- 표준 축 Minor, 실패의 까닭을 보지 않고 상태 번호만 보던 시험 둘을 고쳤다. 계정 경로의 401(이제 `unauthenticated` 코드까지)과 비밀번호 바꾸기 본문 형식의 422(이제 어긴 칸 둘까지)다.
- 표준 축 Nit, `_count_current_password_attempt`가 세고 쓰고 해시까지 돌려주는데 이름이 반환을 숨겼다. `_count_attempt_and_take_hash`로 바꿨다. "관리자 계정"(용어집 피할 말)을 "관리자의 계정"으로, 시험 주석의 "직접 읽는 시험은 어댑터와 로그인 기록을 보는 시험뿐"(반례가 있었다)을 걷었고, `account_api.py` 머리의 "넘기는 일만 한다"에 `active` 값으로 가르는 일을 더했다.
- 표준 축 Minor, 변이 표 머리의 "규칙 하나하나"가 과장이었다. "주요 규칙"으로 고치고 덮지 못한 것을 적었다.

남긴 것과 이유:

- 표준 축 Minor(중복), `cookie_of`·`logged_in_cookie`가 `tests/support/login_world.py`에 더해져 있는데, 05가 넘긴 대로 옛 사본(`test_cookie_login.py`, `test_cookie_refresh.py`, `test_permission_table.py`, `test_signing_key_reload.py`)을 이 도우미로 바꾸지는 않았다. 사본마다 쿠키 머리를 내는 쪽과 접속하는 쪽이 달라 04와 05의 시험 파일 넷을 건드려야 하고, 이 PR의 범위를 넘는다. 새 도우미는 이제 있으므로 다음에 그 파일을 고치는 티켓이 옮긴다.
- 표준 축 Minor(중복), `_count_attempt_and_take_hash`가 `login.py`의 `_count_attempt`와 틀린 횟수 세기를 되풀이한다. 둘은 계정이 없거나 비활성일 때의 갈래(로그인은 가짜 해시로 견줘 같은 글자의 401을 내고, 바꾸기는 바로 401)가 달라 한 함수로 합치면 갈래 인자가 늘어난다. 지금은 두 곳이고 세 번째가 생기면 합친다.
- 표준 축 Minor(중복), 잠금 대기를 기다리는 시험 도우미(`_wait_until_a_request_waits_for_a_lock`)가 `tests/support/reindex.py`와 `tests/app/test_job_retry.py`의 `lock_waiters`에 이은 세 번째 사본이다. 앞의 둘은 비동기 엔진을 받고 이 PR의 것은 동기 psycopg 연결로 읽어 그대로 합치지 못한다. 조회에 `datname = current_database()`는 맞췄다.
- 표준 축 Nit, `(actor, remote_address)`가 유스케이스 다섯과 `_record`를 함께 다니는 것(Data Clumps)과 `LoginServices` 전체를 받는 것은 `login.py`와 같은 모양이라 그대로 둔다.
- 명세 축 (b), 계정을 만들 때 `account_created`와 `link_created`를 함께 남기는 것, 이미 그 상태일 때 기록을 남기지 않는 것, 목록의 `locked_until`을 지난 잠금이면 비우는 것, 링크 토큰 본문의 `max_length=256`은 명세가 침묵한 판단이다. 앞의 둘은 모듈 독스트링과 이 일지에 적었고 시험이 못 박는다. 뒤의 둘은 거짓을 만들지 않는 방어다.
- 명세 축 (d) 11, 쓰지 않은 링크가 남은 계정이 내 비밀번호 바꾸기로 비밀번호를 바꿔도 그 링크는 24시간 안이면 그대로 쓸 수 있다. 명세는 "다시 만들면"과 "비활성"만 링크를 막는다. 결함이라고 보지 않지만 사용자가 정할 일이라 `## 다음`에 물음으로 남긴다.
- 명세 축 (c) 7, 티켓의 체크박스는 고치지 않았다. 04는 `[x]`로 채웠고 05와 07~09는 `Status`만 바꿨다. 저장소에 기준이 둘이라 가장 가까운 05를 따랐다.
- 표준 축 변이 표지가 열아홉 모두 `AssertionError`다. 05 표도 그렇게 적었고 도구가 시험 원문에 그 글자가 없을 때만 받는다. 표지를 더 좁히려면 변이마다 실패 출력을 읽어 적어야 하고, 지금은 어긋남 없이 모두 기대대로 빨갛다.

## PR 직전 리뷰

`coderabbit-review` 에이전트가 CodeRabbit CLI(0.7.5)를 `--base origin/dev`로 끝까지 돌렸다(종료 코드 0, 파일 28개를 모두 봤고 `Too many files` 거절은 없었다). 지적은 1건이고 오탐이다.

남긴 것과 이유:

- [오탐, Major로 냄] `auth_api.py`의 링크로 비밀번호 정하기가 계정 줄을 잠근 뒤 링크 줄을 잠그고 같은 트랜잭션에서 링크를 다시 판정하라는 지적. `app/passwords.py`의 `set_password_by_link`가 이미 그렇게 한다(`lock_account` 다음에 `lock_password_link`, 그 뒤 `is_usable(now)`로 다시 판정하고 통과해야 `reset_password`, `mark_password_link_used`, `end_logins_of`, 로그인 기록 차례). 링크를 다시 만들거나 계정을 비활성으로 바꾸는 `app/accounts.py`도 계정 줄을 먼저 잠가 차례가 같다. 같은 링크의 동시 사용(`test_같은_링크로_비밀번호_정하기를_동시에_둘_보내면_…`)과 저장을 기다리는 사이 링크를 못 쓰게 하는 시험(`test_저장을_기다리는_사이_링크를_못_쓰게_하면_…`)이 닫는다. 지적이 가리킨 줄은 `app.passwords`를 부르는 한 줄이라 판정이 그 층에 있다.

보안, 동시성, 권한 갈래에서 CLI가 낸 것은 위 하나뿐이다. 반영으로 새로 쓴 사실 문장은 없다.

## 회고

후보 다섯, 승인 0, 기각 5, 넘김 0이다. retro 스킬이 4단계로 판정했다.

- [기각] 잠금 대기를 기다리는 시험 도우미(`pg_stat_activity` 조회)를 세 번째로 복제했다(`tests/support/reindex.py`, `tests/app/test_job_retry.py`, 이 PR의 `test_accounts_api.py`). 표준 축이 낸 Minor이고 리뷰가 제 몫을 한 사건이다(4단계 회차 셈에서 뺀다). 자동 검사로 옮길 수 없고(같은 꼴의 쿼리를 문자열로 가를 수 없다), 표준에 더할 새 판단 기준도 아니다(`CODING_STANDARDS.md`에 중복 항목이 이미 있다). 기존 둘은 비동기 엔진용이고 이 PR의 것은 동기 연결용이라 그대로 합치지 못한다. 셋째가 아니라 한 곳으로 모을 때 그 도우미를 `tests/support/`에 두는 일은 그 파일을 다음에 고치는 티켓의 몫이다.
- [기각] 검사 러너의 시험 한 건(`test_admin_pull_source_stuck_calls.py`의 응답 시간 단언)이 부하에서 3.015초로 한도 3.0초를 넘었다. 부하 시간 시험 종류는 2026-11-15에 사용자가 닫힌 채로 두기로 한 것이라(새 사례는 일지에만 적는다) 항목을 잇지 않는다. 위 `## 검사`가 그 사례다.
- [기각] 이 변경이 경로를 일곱 더해 `OPERATION_COUNT`(34 → 41)와 "링크로 비밀번호 정하기 경로가 아직 없어 404다"라고 적은 옛 시험이 어긋났다. 검사 러너의 전체 시험이 그 자리에서 잡았고 고침은 한 번에 끝났다(4단계 기각의 첫째 조건. 이미 있는 검사가 잡았다).
- [기각] 변이 표지로 쓴 글이 시험 원문에 글자 그대로 들어(시험에 `raise AssertionError`를 쓴 탓) 변이 도구가 표를 거부했다. 도구가 그 자리에서 알렸고 `pytest.fail`로 바꿔 끝났다(같은 조건).
- [기각] 두 축의 보고를 받은 그 턴에 일지로 옮기지 못하고 몇 턴 뒤에 한꺼번에 옮겼다(`review-report-journal-lag`의 지침을 어긴 꼴이다). 그 사이 컨텍스트 압축이 끼지 않아 잃은 것이 없다. 그 항목은 압축 뒤 요약에서 일지를 다시 지은 사건을 센다(15회차). 사건이 없어 회차를 더하지 않는다(4단계 기각의 둘째 조건).

만료: 열린 항목 55개 가운데 만료할 항목은 없었다(`origin/dev` 기준으로도 같다).

## 다음

- 이 일(티켓 06)은 PR로 올라간다. 형제 티켓 10(화면 틀과 로그인 화면)이 같은 `app.py`·`openapi.json`·`test_openapi_contract.py`·`web/.../generated/openapi.ts`를 고치는 중이라(`tools/sibling_overlap.py`가 알렸다) 나중에 병합하는 쪽이 `OPERATION_COUNT`(이 PR이 34에서 41)와 `contract.test-d.ts`의 두 목록, 생성물에서 글자 충돌을 만날 수 있다. 그때는 두 쪽의 오퍼레이션을 모두 더하고 `openapi.json`과 화면 API 코드를 다시 만든다(자동 합침 결과가 서버가 내는 것과 같은지는 `tests/server/test_openapi_contract.py`와 `pnpm -C web verify`가 본다).
- 다음 티켓 11(계정과 비밀번호 화면)이 이 경로 일곱을 부른다. 계약은 이렇다. 계정 만들기와 링크 만들기는 201과 `{name, link_token, link_expires_at}`이고 토큰은 그 응답에만 나온다(화면이 `#` 뒤에 붙여 주소를 조립한다). 링크로 비밀번호 정하기는 204이고 자동으로 로그인시키지 않는다. 링크가 쓸 수 없으면 404 `link_unusable`이다. 내 비밀번호 바꾸기는 지금 비밀번호가 틀리면 401이 아니라 422(어긴 칸 `current_password`)이고 잠겼으면 409 `account_locked`다.
- 사용자에게 묻는다. 쓰지 않은 링크가 남은 계정이 내 비밀번호 바꾸기로 비밀번호를 바꿔도 그 링크는 24시간 안이면 그대로 쓸 수 있다. 명세는 "다시 만들면"과 "비활성"만 링크를 막는다. 비밀번호를 바꾸는 순간 쓰지 않은 링크도 막을지는 명세를 고칠 일이라 이 티켓은 명세대로 두었다.
- 시험 도우미 `cookie_of`·`logged_in_cookie`가 `tests/support/login_world.py`에 생겼다. 04와 05의 시험 파일 넷에 복제된 옛 사본을 이것으로 바꾸는 일은 그 파일을 다음에 고치는 티켓이 맡는다.
- 검사 러너의 시험 한 건(`test_admin_pull_source_stuck_calls.py`의 응답 시간 단언)이 부하가 겹치면 한도 3.0초를 넘는다. 이번에 한 번 봤다(3.015초). 단언은 그대로 두었다. 같은 건이 다시 빨개지면 한도를 고치는 후보다.

(PR 뒤에 채운다.)
