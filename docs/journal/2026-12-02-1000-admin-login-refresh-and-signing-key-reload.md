# admin 05: 로그인 갱신과 서명 키 다시 읽기 · 2026-12-02

`next-session`이 낸 지시문으로 연 세션의 기록이다(Sonnet 5.5 / high). 시작 프롬프트는 `/implement .scratch/admin/issues/05-login-refresh-and-signing-key-reload.md`이고, 브랜치는 `feature/05-login-refresh-and-signing-key-reload`, 작업은 같은 이름의 워크트리다.

## 한 것

- 갱신 경로 `POST /api/v1/auth/refresh`(`operation_id` `refresh_login`)를 더했다. 쿠키의 갱신용 번호(`__Host-rag_rt`)만 보고 새 번호와 새 짧은 JWT를 쿠키 둘로 심는다. 짧은 JWT는 보지 않는다. 번호가 없거나 모르는 번호이거나, 그 로그인 한 건이 끊겼거나 쉬는 시간이나 총 시간이 지났거나, 계정이 비활성이거나 잠겼거나, 바꾼 옛 번호가 10초가 지나 다시 오면 401과 쿠키를 지우는 줄 둘이다. 권한 표에서는 로그인 없이 연다(`_PUBLIC_ONLY_COOKIE`).
- 번호는 한 번만 쓰고 바꾼다. 쓴 시각(`used_at`)은 처음 한 번만 적고(`mark_refresh_token_used`가 `used_at IS NULL`일 때만 쓴다), 10초는 그 처음 쓴 때부터 센다. 10초 안에 다시 온 요청(동시에 온 요청, 응답을 놓친 재시도)은 새 번호를 하나 더 받는다. 10초가 지나 다시 오면 그 로그인 한 건을 끊고 로그인 기록에 `refresh_reused`(계정, 접속 주소, 행위자 없음)를 적는다. 거절이 되풀이돼도 기록은 한 번이다.
- 새 번호의 쿠키 수명은 쉬는 시간과 총 시간의 남은 몫 가운데 작은 쪽이다(1초 밑으로는 내리지 않는다). 계정의 단계는 갱신할 때 계정에서 다시 읽는다.
- 같은 번호의 동시 갱신은 로그인 한 건의 줄(`login_sessions`)만 `FOR UPDATE`로 잠가 차례로 판정한다. 계정 줄은 잠그지 않는다(로그인이 계정 줄을 먼저 잠그고 로그인 줄을 다루므로 둘 다 잠그면 교착이 난다). 포트에는 `lock_refresh_target`, `mark_refresh_token_used`, `add_refresh_token`, `touch_login`을 더했다.
- 서명 키를 메모리에 쥐고 10초마다 다시 읽는 부품 `server/signing_key_cache.py`(`SigningKeyCache`)를 더했다. `rotate-signing-key`가 키를 바꾸면 도는 서버가 10초 안에 새 키를 쓴다(명령이 안내하던 문장이 이 티켓으로 참이 된다). 쿠키 요청을 판정할 때 마지막으로 읽은 지 10초가 지났으면 다시 읽고, 읽는 동안 온 요청은 모두 그 읽기를 기다려 그 결과로 판정한다. 읽기는 시작한 요청과 따로 돌아 그 요청이 끊겨도 멈추지 않는다. 5초(시험이 바꿔 넣는다) 안에 끝나지 않으면 실패로 끝내고 늦게 돌아온 결과는 받지 않는다. 실패하면(예외, 시간 초과, 저장된 키 없음) 기다린 요청은 메모리의 키로 판정하고 경고 로그를 한 줄 남긴다. 키의 값도 예외의 글도 싣지 않는다.
- 로그인 부품(`LoginRuntime`)은 서명 키 값 대신 이 부품을 쥔다. `app/login.py`의 `LoginServices.signing_keys`는 `SigningKeySource` 프로토콜(`async current()`)이고, 층 규칙(`app`은 어댑터를 부르지 않는다) 때문에 로그를 남기는 캐시는 `server/`에 두었다. `app/signing_key.py`에는 `SigningKeyReader` 형과 `stored_signing_key_reader`를 더했다.
- `create_app`과 `assemble_app`이 `signing_key_reader`와 `signing_key_reload_timeout`을 받는다. 서버를 uvicorn 스레드에 띄우는 시험이 가짜 읽기를 넣을 수 있게 하려는 것이다.
- `openapi.json`과 화면 API 코드를 다시 만들고 `OPERATION_COUNT`(31에서 32)와 `contract.test-d.ts`의 두 목록(오퍼레이션, 경로)에 더했다.
- 시험: `tests/server/test_cookie_refresh.py`(갱신 시나리오), `tests/server/test_signing_key_reload.py`(서버에 붙은 키 바꾸기와 시간 제한), `tests/server/test_signing_key_cache.py`(부품 단위 열한 시험), 어댑터 시험 넷(`tests/adapters/test_operator_store.py`), `tests/test_create_system_admin_command.py`의 비밀번호를 다시 정하면 이전 로그인의 갱신도 401이라는 시험 하나. 지원 코드는 `tests/support/login_world.py`의 `GatedSigningKeyReader`다.
- 변이 표 `.scratch/admin/probes/refresh_and_key_reload_mutations.toml`.

## 알게 된 것

- `Set-Cookie`를 지울 때와 심을 때가 같은 이름이라, 거절 응답(401)에는 지우는 줄 둘을 `rejected.headers.append`로 직접 붙여야 한다. 응답 객체의 `response` 인자는 `Response`를 따로 돌려줄 때 버려진다.
- 시험에서 `httpx`는 헤더 값을 ASCII로만 인코딩한다. 쿠키 값에 한글을 쓴 시험이 `UnicodeEncodeError`로 먼저 깨졌다. 서버가 아니라 시험 입력의 문제였다.
- 갱신 경로는 번호가 없으면 스스로 401을 낸다. 그래서 권한 표 시험의 공개 경로는 로그인 없이 401도 403도 아니라는 시험가 걸렸다. 그 401은 권한 검사가 아니라 이 경로의 판정이라 시험에서 갱신 경로만 따로 빼고(`_OWN_JUDGMENT_401`), 갱신 시험이 쿠키를 지우는 줄과 함께 그 401을 본다.

## 판단

- 서명 키 다시 읽기는 요청을 기다리게 한다. 기다리지 않고 메모리의 키로 판정하면 키를 바꾼 뒤 한동안 요청이 없다가 몰려온 요청이 읽는 동안 옛 키로 통해 "10초 안에 옛 키가 막힌다"는 기한이 없어진다.
- 시간 제한은 읽기를 취소하되 끝나기를 기다리지 않는다. 취소를 무시하는 읽기가 있어도 요청이 묶이지 않게 하려는 것이다. 늦게 돌아온 결과는 읽지 않는다.

## 검사

- 손으로 친 것: `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run lint-imports`, `pnpm -C web verify`가 모두 종료 코드 0이다(셀프 리뷰 반영 뒤에 다시 쳤다. pyright는 반영 중간에 낸 진단이 편집 사이의 값이었고 마지막 실행은 0이다).
- 시험: 새 시험(`test_cookie_refresh.py`, `test_signing_key_reload.py`, `test_signing_key_cache.py` 열둘, `test_login_cookies.py` 둘)과 고친 영역(`test_cookie_login.py`, `test_auth_scope.py`, `test_permission_table.py`, `test_openapi_contract.py`, `test_operator_store.py` 스물여섯, `test_create_system_admin_command.py`, `test_rotate_signing_key_command.py`)이 초록이다.
- 변이(`.scratch/admin/probes/refresh_and_key_reload_mutations.toml`): 열아홉 가운데 열아홉이 기대대로 빨강이다. 처음 돌린 열여섯 가운데 둘은 표지를 실제 출력을 보지 않고 적어 어긋났고(`CancelledError`는 시험 원문에 글자 그대로 있었다), 하나는 시간 제한을 없애면 시험이 끝나지 않아 도구가 오류로 세어 표에서 뺐다(까닭을 표 머리 주석에 적었다). 셀프 리뷰가 낸 시험 셋의 변이를 더해 다시 돌렸다.

## 셀프 리뷰

범위는 기준 브랜치(`origin/dev`)의 끝 `8a325b9`와 같은 `HEAD` 위의 미커밋 작업(수정 24개)과 미추적 파일 여섯(서명 키 부품과 시험 셋, 변이 표, 일지)이다. 커밋은 0개다. 표준 축은 sonnet·high, 명세 축은 본 세션 모델로 돌렸다. 두 축 모두 Critical·Major는 없었다.

고친 것:

- 표준 축 Minor, 서명 키 부품의 규칙 "마지막으로 읽은 시각은 읽기를 시작한 시각이다(뜰 때의 첫 읽기도 같다)"를 밟는 시험이 없었다. 시각을 읽기가 끝난 뒤로 옮겨도 초록이었을 것이다. 시험 둘(`test_읽기_시각은_읽기를_시작한_때이고_끝난_때가_아니다`, `test_뜰_때의_읽기_시각도_읽기를_시작한_때다`)과 변이 둘(다시 읽기의 시각을 끝난 때로 적는다, 뜰 때의 시각을 끝난 때로 적는다)을 더했다.
- 표준 축 Minor, "읽기에 취소를 알린다"를 단언하는 시험이 없었다. 가짜 읽기가 취소 알림을 세게 하고(`cancel_notices`) 시험(`test_한도를_넘긴_읽기에는_취소를_알린다`)과 변이(취소를 알리지 않는다)를 더했다. 이 변이를 만들다가 시간 초과 갈래와 `finally`가 같은 취소와 뒤처리를 겹쳐 한다는 것을 알았다. 시간 초과 갈래의 겹치는 두 줄을 걷고 `finally` 한 곳만 남겼다.
- 표준 축 Minor, 서버 시험의 읽기 한도 0.5초는 실제 데이터베이스 읽기를 그 안에 끝내야 해서 빠듯했다(`.claude/rules/tests.md`의 시간 단언 기준). 2.0초로 올리고 까닭을 시험에 적었다.
- 표준 축 Minor(Mysterious Name), `_judge_refresh`가 판정만이 아니라 번호 바꾸기까지 한다. `_judge_and_rotate_refresh`로 바꾸고 독스트링에 적었다.
- 표준 축 Nit, `auth_api.py`의 갱신 경로 `except` 안에 거절 응답을 짓는 로직이 쌓였다. `_rejected_refresh`로 빼고, 로그인과 갱신이 똑같이 하던 쿠키 심는 반복(중복 냄새 Minor)도 `_plant_session_cookies`로 모았다.
- 표준 축 Nit, `login_cookies.session_cookie_lines`의 독스트링과 README `app/` 줄에 갱신과 `stored_signing_key_reader`가 빠졌다. 고쳤다.
- 표준 축 Nit, `SigningKeyCache._read`가 위임뿐인 이유(`create_task`가 코루틴을 요구한다)를 주석에 적었다. 시험 이름 "5초를_넘기면"은 실제 값이 0.05초라 "한도를_넘기면"으로 바꿨다.
- 명세 축 (범위 넘침), `session_cookie_lines`의 `Max-Age` 바닥(`max(1, …)`)을 직접 보는 시험이 없었다. 바닥은 갱신이 총 시간의 남은 몫을 쿠키 수명으로 낼 때 0이 되면 브라우저가 번호를 심자마자 지우는 일을 막으려는 방어이고 로그인에도 같은 값이 쓰인다. 명세에 있는 동작은 아니지만 남기고, 시험 `tests/server/test_login_cookies.py`와 변이를 더했다.
- 명세 축 (d), 갱신이 번호를 바꿔 커밋한 뒤에 서명 키를 기다리면(최대 5초) 그 사이 요청이 끊길 때 번호만 바뀌고 새 쿠키가 닿지 않는다. 10초 뒤의 재시도는 재사용으로 로그인이 끊긴다. `refresh_login`이 서명 키를 번호를 바꾸기 전에 받아 두게 고쳤다.

남긴 것과 이유:

- 표준 축 Minor(중복), `_cookie_of`·`_logged_in` 도우미가 `test_cookie_refresh.py`, `test_signing_key_reload.py`, `test_cookie_login.py`에 복제돼 있다. 세 파일이 쓰는 모양이 조금씩 달라(쿠키 머리를 내는 쪽, 접속하는 쪽) 한 곳으로 모으면 인자가 늘고, 이 PR이 04의 시험 파일까지 고치게 된다. 다음에 같은 도우미를 하나 더 쓰는 티켓이 모은다.
- 표준 축 Nit, `app.py`의 `signing_key_reload_timeout`이 `None`일 때 기본값을 한 번 더 적은 조건식이다. 시험이 값을 바꿔 넣는 자리는 `None`이 "주지 않음"이라서 기본값이 필요하고, 부품 생성자가 기본값을 가진 것은 부품이 홀로 쓰일 때를 위해서다. 두 곳이 같은 상수(`DEFAULT_RELOAD_TIMEOUT_SECONDS`)를 가리키므로 값이 갈릴 수는 없다.
- 명세 축 (a) 부분, 티켓의 다시 읽기가 실패하면 경고 로그가 남는 것과 "시작한 요청을 끊어도 기다리던 요청은 그 결과로 판정"을 서버를 통하는 시험은 보지 않고 부품 단위 시험만 본다. 티켓이 ①(서버) 안에서 보라고 한 것은 아니고, 로그는 부품이 남기므로 부품 단위가 그 자리다.
- 명세 축 (d), 키를 바꾸는 순간 다시 읽기 앞 10초 안의 갱신은 옛 키로 서명한 짧은 JWT를 낸다. 다음 다시 읽기 뒤 그 JWT는 401이 되고 화면이 한 번 더 갱신한다. 막히는 전환은 없고 10초 이내다. 명세가 "10초 안에 옛 키가 막힌다"고 한 기한과 같은 창이다.

## PR 직전 리뷰

`coderabbit-review` 에이전트가 CodeRabbit CLI를 돌려 끝까지 마쳤다(`--base origin/dev`, 파일 31개, 지적 4건). 지난 티켓들에서 자동 모드 분류기가 막던 길이 이번에는 열렸다. 그래서 대체 둘(`bug-perf-review`, 내장 `/security-review`)은 돌리지 않았다. 참고로 로컬 `origin/dev`가 이 브랜치의 갈림점보다 앞서(09가 병합됐다) 에이전트가 기준이 어긋날 수 있다고 알렸지만, 본 파일 목록은 이 티켓의 변경뿐이었다.

고친 것:

- [Minor, 유효] `_judge_and_rotate_refresh`가 판정 시각을 줄을 잠그기 전에 읽었다. 잠금을 기다린 요청이 앞 요청이 적은 쓴 시각보다 이른 시각으로 판정하면 10초 유예가 기다린 시간만큼 느슨해지고 새 번호의 시각이 앞 요청보다 이르게 적힐 수 있다. 잠근 뒤에 읽게 옮겼다.
- [Minor, 유효] 어댑터의 동시성 시험에서 `seen_by_second == []` 단언이 깨지면 첫 요청이 풀리지 않아 연결이 매달린다. 해제와 `gather`를 `try/finally`로 묶었다.

남긴 것과 이유:

- [오탐] 키를 다시 읽다 실패하면 옛 키를 쓰지 말고 인증을 중단하라는 지적(`auth.py`). 명세 "서명 키와 로그인을 끊는 일"과 티켓이 실패하면 메모리의 키로 판정하고 경고를 남기는 것으로 정했다. 실패가 이어지는 동안 옛 JWT가 통하는 것도 명세에 적혀 있다.
- [오탐] 번호를 쓴 것으로 적은 뒤 키 읽기가 실패하면 번호도 못 쓰게 되느냐는 질문. `refresh_login`이 서명 키를 번호를 바꾸기 전에 받아 두고, `SigningKeyCache.current()`는 다시 읽기가 실패해도 예외 없이 메모리의 키를 돌려준다.

에이전트가 코드와 대 본 밀 주장 다섯(쓴 시각 한 번과 10초, 로그인 한 건의 줄만 잠금, 서명 키 부품의 규칙, 서명 키를 번호 전에 받음, `Max-Age` 바닥)은 모두 코드와 맞았다.

반영 중 새로 쓴 사실 문장(다음 리뷰에 밀 주장):

- 한 줄 후보: 갱신은 판정 시각을 로그인 한 건의 줄을 잠근 뒤에 읽는다.
- 한 줄 후보: 갱신은 서명 키를 번호를 바꾸기 전에 받아 둔다. 키를 기다리다 요청이 끊겨도 번호는 바뀌지 않는다.
- 한 줄 후보: `SigningKeyCache`는 시간 초과로 끝난 읽기의 취소를 `finally` 한 곳에서 알린다.

## PR 봇 회차

PR 138(머리 f40eb4c)에서 검사 열하나가 모두 초록이었다. `claude-review`는 지적 없음이고, CodeRabbit은 `@coderabbitai review` 요청 코멘트가 분류기에 막히지 않고 올라가 한 번 돌아 Minor 둘을 냈다. 첫 회차라 둘 다 코드로 대 보고 판정했다.

고친 것:

- [Minor, 유효] `tests/adapters/test_operator_store.py`의 같은 번호 동시 잠금 시험은 첫 작업이 잠금을 잡기 전에 DB 예외로 죽으면 `first_holds`가 영영 서지 않아 시험이 끝나지 않았다. 첫 작업과 신호 중 먼저 끝나는 쪽을 기다리고, 잠금 전에 죽었으면 둘째를 취소해 첫 작업의 예외가 그대로 올라오게 했다. 첫 작업을 잠금 앞에서 죽게 바꿔 돌려 0.84초 만에 진짜 예외로 빨강이 되는 것을 봤고 바로 되돌렸다.

남긴 것과 이유:

- [Minor, 보류] `tests/server/test_signing_key_reload.py`의 고정 0.3초 대기는 네 요청이 모두 읽기에 합류했음을 보장하지 않는다. 요청이 0.3초 넘게 늦으면 이 시험은 회귀를 놓치고 초록일 수 있다(거짓 빨강은 없다). 같은 회귀(도는 읽기를 기다리지 않고 메모리의 키로 판정)는 `test_signing_key_cache.py`가 시간 대기 없이 판정하고, 변이 표의 해당 변이는 두 파일 모두에서 빨강이다. 서버 시험에 합류를 알 관찰 지점을 넣으려면 시험만을 위한 장치를 제품 코드에 더해야 해서 지금은 더하지 않는다.

## 회고

후보 둘, 승인 0, 기각 2, 넘김 0이다. retro 스킬이 4단계로 판정했다.

- [기각] 변이 표지를 실제 출력을 보지 않고 추측으로 적어 둘이 표지 없음으로 어긋났다. 도구가 그 자리에서 알려 한 번에 고쳤으므로 이미 있는 검사가 잡은 것이다(4단계 기각의 첫째 조건). 대기열의 `mutate-check-new-table-marker-quality`는 이름 없는 `--check`가 커밋에서야 표지를 거부하는 사건이라 이 사건과 다르고, 회차를 더하지 않는다.
- [기각] 시간 제한을 없애는 변이는 시험이 끝나지 않는 것으로만 빨강이 드러나 도구가 오류로 센다. 잃은 작업도 틀린 판정도 없고 표 머리 주석에 사실로 적었다. 사건이 없다(4단계 기각의 둘째 조건).

만료: `key-visible-in-user-terminal`, `last-ticket-end-line-unchecked`, `terminal-command-shell-syntax`(승인 줄의 가장 늦은 날짜 2026-11-17)를 `origin/dev` 기준으로도 대어 두 출력에 모두 든 것을 만료로 닫았다.

PR 봇 회차의 고친 것 하나와 보류 하나는 위 `## PR 봇 회차`에 있다. 보류한 서버 시험의 고정 대기는 사건이 아니라 거짓 초록의 여지라서 후보로 올리지 않았다.

## 다음

- 이 일(티켓 05)은 PR로 올라간다. 09(PR 137)가 먼저 병합되어 `origin/dev`를 합쳤다. 충돌은 `app.py`의 import 두 줄(서명 키 읽기와 폴더 목록)과 `OPERATION_COUNT`뿐이었다. 갱신(1)과 09의 둘(`list_groups`, `list_source_folders`)이 더해져 34이고, `openapi.json`과 화면 API 코드는 자동 합침 결과가 서버가 내는 것과 같아 다시 낼 때 바뀌지 않았다. 타입 검사, 계약·권한 표·갱신·서명 키·09의 폴더 목록 시험, 웹 검사가 초록이다.
- `rag-engine rotate-signing-key`가 안내하는 "10초 안에 옛 키가 막힌다"는 이 티켓으로 참이 됐다(명령과 그 시험은 04가 이미 그 문장으로 적었다).
- 서버를 띄우는 시험 픽스처가 서명 키 부품 때문에 기동 때 키를 읽는다. 스키마만 올린 데이터베이스에 서버를 붙이는 새 픽스처는 서버를 띄우기 전에 `ensure_signing_key`를 불러야 한다(07이 `pipeline`에서 한 것과 같다).
- 세 시험 파일에 복제된 `_cookie_of`·`_logged_in` 도우미는 다음에 같은 도우미를 하나 더 쓰는 티켓이 `tests/support/login_world.py`로 모은다.
- 서버 시험 `test_요청_없이_10초를_넘긴_뒤_몰려온_요청은_…`의 고정 0.3초 대기는 거짓 초록의 여지가 남아 있다(PR 봇 회차의 보류 항목). 같은 회귀는 캐시 단위 시험이 시간 없이 판정한다. 서버 시험을 더 손볼 일이 생기면 합류를 알 방법을 그때 같이 정한다.
- 갱신을 화면이 부르는 일(만료 앞에서 자동으로 갱신하고 401이면 로그인 화면으로 가는 일)은 화면 티켓의 몫이다. 이 티켓이 연 계약은 204와 쿠키 둘, 거절이면 401과 쿠키를 지우는 줄 둘이다.
