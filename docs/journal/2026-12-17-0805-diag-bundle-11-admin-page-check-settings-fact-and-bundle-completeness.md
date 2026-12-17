# diag-bundle 11: 관리자 페이지 컨테이너 점검, 설정 칸, 묶음이 다 찼는지 · 2026-12-17

`diag-bundle` 티켓 묶음의 열한째 티켓(`.scratch/diag-bundle/issues/11-admin-page-check-settings-fact-and-bundle-completeness.md`)을 `/implement`로 구현한 세션의 기록이다(Sonnet 5.5 / high). 브랜치는 `feature/11-admin-page-check-settings-fact-and-bundle-completeness`이고 기준은 `origin/dev`다. 범위는 PR과 병합까지다.

## 준비

- 새 세션에서 `tidy-checkouts`를 먼저 돌고(주 체크아웃은 추적하지 않는 파일 `.claude/.scratch_s2.log` 때문에 당기지 못했고 6커밋 뒤처진 채였다) `EnterWorktree`로 워크트리에 들어가 브랜치를 티켓 이름에 맞췄다.
- 컨텍스트가 한 번 압축되어 중간부터는 요약을 이어받아 일했다.
- 이 PC에서 무거운 실행(전체 pytest, 전체 pre-commit, 변이 전체 실행)은 중재 세션(`커밋 실패 중재 처리`)에 슬롯을 받고 돈다. 전체 검사 러너는 슬롯을 받아 한 번 돌았다.

## 셀프 리뷰

범위는 기준 SHA `e127eec6`(= `origin/dev`), 수정 13개, 미추적 8곳, 커밋 0개다. 표준 축(sonnet·high)과 명세 축이 따로 봤다.

표준 축 보고(Major 1, Minor 3, 기준선 5):
- Major 1: `adapters/diag_settings.py`의 `_host_port`가 `httpx.InvalidURL`만 잡는다. `RAG_ADMIN_PAGE_URL=http://xn--a:1`은 설정이 받아 주는데 `diag_settings_report`가 `idna.InvalidCodepoint`(`UnicodeError`)로 터져 서버 조립과 `diag create`가 죽는다. 이 입력을 거는 시험도 없다.
- Minor 2: 새 변이 표가 `mutate.py --check`에서 종료 코드 2로 빨갛다. 변이 모두 `expect_output`이 없다(대기열 350).
- Minor 3: 티켓의 비밀 시험 칸은 `[x]`인데 운영자 계정의 비밀번호 해시를 묶음에서 심지 못한다. 또 `_settings_report()`는 표지 없는 손으로 만든 보고라 settings 칸에 표지를 심지 않는다.
- Minor 4: `test_원인_문장_표의_모든_코드가…`는 `ValueError`를 삼키고 아무 점검으로든 문장 하나만 지으면 통과한다.
- 기준선: `_admin_page_sentence`와 `_service_sentence`의 `bad_status` 검사 모양이 같다(Duplicated Code 후보). `_host_port('http://h:0')`이 `h:80`을 낸다. `_variable_name`이 `"RAG_"`를 박았다. `check_admin_page`는 설정에 `/login`이 붙어 있으면 `/login/login`으로 닿는다. `diag_settings_report(handling=...)`는 시험용 틈이다. `create_diag_bundle.py` 독스트링의 줄 바꿈이 짧게 끊겼다.
- 통과한 주장: 설정 46칸과 분류 3+2+41, 변이 23과 20, `RAG_SOURCES_DIR`의 값, `@`가 둘인 주소, 티켓 11의 미래형 문장 잔존 없음, 시험의 타입 우회 없음.

명세 축 보고(범위 넘침 없음):
- (a) 1: 비밀 시험이 표지 여섯 가지 가운데 운영자 계정의 비밀번호 해시를 심지 않았고 settings 칸에도 표지가 없다. 박스는 `[x]`다.
- (a) 2: 실제 서버 조립(`server/app.py`)과 명령(`diag_create_command.py`)이 `admin_page_url`과 `settings`를 넘기는지 보는 시험이 없다. 서버 시험과 명령 시험은 `admin_page`가 `not_configured`인 것만 본다.
- (a) 3: 변이 표가 `--check`에서 빨갛다(표지 없음, 어댑터 변경으로 한 변이의 원문이 0번). 표는 변이 25인데 Comment 8은 23이라고 적었다.
- (c) 1: 비밀 시험의 `reach` 변이 맵은 키가 실제 호출 주소와 맞지 않아 한 번도 적중하지 않는 죽은 코드다.
- (c) 2: 실행 차례 시험은 관리자 페이지와 임베딩의 차례만 본다. 마이그레이션 차례는 기존 시험이 본다(분산).
- (c) 3: `not_configured`의 `details`가 `{}`다. 임베딩의 같은 코드와 같은 선례다.
- (c) 4: Comment 2의 "묶음을 짓기 전에 한 번"은 서버에서는 조립 때 한 번이다.
- (c) 5: `RAG_SOURCES_DIR`가 비면 `value`가 `null`인데 실제 커넥터는 `/sources`를 쓴다(Comment 4가 알린 결정).
- 통과한 주장: 설정 분류 이름 대조, 원인 문장 셋의 글자, 결과 코드 22개, Comment 6이 든 시험 이름, 변이 20.

받는 본 세션에게: 일지를 쓰는 세션이면 이 보고를 받은 이 턴에 일지로 옮긴다. 고친 것과 남긴 것은 지적마다 판정한 턴에 옮긴다(code-review 6단계 끝).

### 셀프 리뷰 반영

고친 것:
- Major 1: `_host_port`가 `parsed.host`를 읽는 자리까지 `try`에 넣고 `UnicodeError`도 잡아 읽히지 않는 주소는 `null`로 내린다. `http://xn--a:1` 시험을 먼저 더해 빨강을 보고 고쳤다. 기준선이 짚은 포트 0도 `http://h:0`이 `h:0`을 싣게 고쳤다.
- 변이 표: 25건 모두에 `expect_output`을 달았다. 표지는 변이가 낸 받은 값의 diff 줄이다(대기열 417, 517). `--check` 초록, 실제 실행은 25건 모두 "기대 빨강, 결과 빨강"이다. 티켓 Comment 8을 25로 고쳤다.
- 비밀 시험: 표지를 심은 실제 `Settings`를 `diag_settings_report`에 통과시켜 settings 칸에 표지가 실제로 닿는지 본다. `reach`의 죽은 변이 맵은 버렸다.
- 배선 시험: 서버 시험(`run_server(admin_page_url=...)`로 점검이 `/login`에 닿고 settings 칸이 실린다)과 명령 시험(환경 변수 두 개가 점검과 칸으로 간다)을 더했다.
- 티켓 Comment 2·5·6·8, 새 Comment 10, `create_diag_bundle.py` 독스트링의 줄 바꿈.

남긴 것과 이유:
- 표준 Minor 4(원인 문장 표 시험이 `ValueError`를 삼킨다): `cause_sentence`가 코드와 점검이 맞지 않으면 `ValueError`를 내므로 모든 점검을 돌며 맞는 쌍만 모으는 시험의 모양이다. 문장이 하나도 없으면 그 코드는 떨어진다.
- 운영자 계정의 해시는 이 시험이 심지 않는다. 티켓 10의 어댑터 시험이 본다(Comment 6에 적었다).
- 표준 기준선의 `_variable_name`의 `"RAG_"`와 `bad_status` 검사 모양의 중복은 판단 항목이고 두 번째 반복이 아니라 대기열에서 센다. `diag_settings_report(handling=...)`는 분류 목록의 빠뜨림을 시험하려는 틈이다.
- 명세 (c)2·3·5: 마이그레이션 차례는 기존 시험이 본다. `not_configured`의 `details={}`는 임베딩과 같은 선례다. `RAG_SOURCES_DIR`가 비면 `null`인 것은 Comment 4가 알린 결정이다.

PR 직전 리뷰에 밀 주장(원문): `_host_port` 독스트링의 "주소로 읽히지 않으면 `None`", 티켓 Comment 5("`http://xn--a:1`은 … 읽히지 않는 주소로 내려 `null`로 둔다. 포트를 `0`으로 적은 주소는 … `0` 그대로 싣게 고쳤다"), Comment 6("비밀 시험은 표지를 실제 설정 어댑터에 통과시켜 settings 칸으로 보낸다"), Comment 8("변이 25 … `--check`도 초록"), Comment 10.

다시 돌린 명령: `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`(0건), `uv run lint-imports`(2 kept), `tests/test_diag_create_command.py` 34건 통과, 관련 시험(설정 분류, 완전성, 관리자 페이지 점검, 서버 생성)은 앞서 통과했다. 전체 pytest와 변이 전체는 커밋 뒤 pre-commit이 돈다.

## PR 직전 리뷰

범위는 `origin/dev` 이후의 커밋 `e33b9373` 하나다. CodeRabbit 축(0.7.5, 좌석 없음, 무료 계획)과 보안 축(`/security-review`)을 따로 돌렸다.

보안 축: 발견 없음. 주소 파싱과 호스트 판정(`@`가 둘이거나 첫 `/`·`?`·`#` 뒤에 있으면 호스트를 비운다), 설정 분류(비밀이 들 수 있는 둘은 싣지 않고 주소 셋은 호스트와 포트만 싣는다), 요청 위조와 로그를 따라가 보았고 확신도 8 이상인 것은 없었다.

CodeRabbit 축: Minor 셋, 모두 유효했다.
- `check_admin_page`는 설정 주소 뒤에 `/login`을 글자로 이어 붙인다. 주소에 질의나 조각이 있으면(`http://admin:3000?x=1`) 그 뒤에 붙고 이미 `/login`으로 끝나면 `/login/login`이 된다. 셀프 리뷰 기준선이 짚은 것과 같은 뿌리다. 판정은 남긴다. 08이 이월한 후보("주소의 쿼리·조각")와 같은 일이고, 설정에는 주소만 적는다는 약속을 모듈 독스트링에 밝혔다.
- `_host_port` 독스트링이 스킴 제한(`http`와 `https`만)과 포트 범위(적힌 그대로 싣는다)를 말하지 않았다. 고쳤다. IPv6(`http://[::1]:8`이 `::1:8`)의 대괄호는 남긴다. 설정이 받는 주소는 호스트 이름이 보통이고 판정이 빈 글자로 닫혀 비밀은 새지 않는다.
- 일지에 `/login/login`이 없었다. 위 첫 건과 한 묶음으로 적었다.

고친 새 사실 문장(밀 주장): `diag_admin_page.py` 독스트링의 "주소는 끝의 `/`만 떼고 `/login`을 글자로 이어 붙인다. 그래서 주소에 질의나 조각이 있거나 이미 `/login`으로 끝나면 …", `_host_port` 독스트링의 "스킴이 `http`나 `https`가 아니거나 … 포트는 적힌 그대로 싣고(`0`이나 65535를 넘는 값도 거르지 않는다)".

## 한 일

- 관리자 페이지 컨테이너 점검(`app/diag_admin_page.py`), 설정 분류 어댑터(`adapters/diag_settings.py`), 도메인의 설정 보고(`domain/diag_settings.py`), 결과 코드 `admin_page_unreachable`과 원인 문장 셋.
- 묶음에 점검 일곱, 사실 칸 일곱을 정해진 차례로 싣고 묶음 완전성 시험(닫힌 목록 22, 원인 문장 표, 실행 차례, 비밀 시험)을 더했다.
- 서버 조립과 명령이 `admin_page_url`과 분류한 설정을 묶음 유스케이스에 넘긴다.
- 변이 표 `diag_admin_page_mutations.toml` 25건과 `diag_create_mutations.toml`의 원문 보정.

## 검증

- 커밋 `e33b9373`의 pre-commit이 모두 통과했다(pytest 970초, pyright, pyright-linux, run-hooks, 변이 표 `--staged`).
- 변이 25건은 모두 "기대 빨강, 결과 빨강"이고 `diag_create` 표 20건도 빨강이다.
- PR 직전 리뷰의 독스트링 고침(소스 두 파일)은 주석뿐이라 두 번째 커밋의 pre-commit이 갈음한다.

## 회고

- 새 규칙이나 훅 후보는 없다. 같은 실수의 다섯 번째도 손상도 아니다.
- 되풀이로 센 것: 변이 표의 `expect_output` 표지를 시험 원문이나 pytest가 풀어 쓴 `assert` 줄로 고르면 `--check`가 거부한다(대기열 417, 517의 반복. 이번에도 여러 번 걸렸다). 표지는 변이가 낸 받은 값의 diff 줄로 고른다.
- 설정 주소 파싱은 `parsed.host`를 읽을 때 변환(IDNA)이 일어나 `try` 안에서 읽어야 한다. 코드에 주석으로 남겼다.

## 다음

- 15번 티켓(`ready-for-agent`)이 11을 기다렸다. 이 티켓이 병합되면 15를 시작한다.
- 이월 후보(받는 티켓은 아직 없고 이 일지가 기록이다): 주소의 질의·조각과 `/login`으로 끝난 주소가 `/login` 결합에서 어긋나는 것, 건강 확인의 동시 수, 명세 "층과 의존성"의 이음매 수 문장.
- IPv6 주소의 `<호스트>:<포트>`가 대괄호를 잃는다. 설정이 IPv6를 받게 될 때 다시 본다.
- 비 UTF-8 경로가 묶음 생성 전체를 죽인다(PR 봇 첫 회차 Minor). Linux에서 `RAG_SOURCES_DIR` 같은 경로 설정에 비 UTF-8 바이트가 있으면 `os.environ`이 surrogateescape 글자를 내고, `render_bundle`(`app/create_diag_bundle.py`)의 UTF-8 인코딩이 `UnicodeEncodeError`를 낸다. 원천 칸이 싣는 경로도 같은 위험이라 직렬화 공통 지점에서 고치는 별도 작은 변경으로 한다(surrogate만 `\udcXX`로 쓰고 정상 한글은 그대로).
- `reach_http`(`adapters/service_reach.py`)가 `.host`를 읽는 자리가 `try` 밖이라 `http://xn--a:1` 같은 주소는 `UnicodeError`가 새어 나가 점검이 `internal_error`가 된다(PR 봇 첫 회차 Minor). 임베딩·리랭커·관리자 페이지 점검이 함께 쓰는 포트라 호출자 모두를 시험하는 별도 작은 변경으로 한다(변환 실패는 `OTHER`).
