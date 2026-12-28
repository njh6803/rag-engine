# core 23: 데이터베이스 주소의 모양이 틀려도 비밀번호가 오류 글에 보이지 않게 한다 · 2026-12-28

다른 세션이 넘긴 지시로 연 클라우드 세션이다(나란히 여는 2 중 1, 다른 하나는 eval-screen 22). 브랜치 `feature/23-bad-database-address-shows-password`는 `origin/dev`(`9ecddeb`)에서 시작했고 커밋 전에 `b15160a`까지 받았다. 함께 고친 파일은 없었다. 티켓은 `.scratch/core/issues/23-bad-database-address-shows-password.md`다. 이름의 시각은 컨테이너의 시각(UTC)이다.

## 구현

- **시험을 먼저 썼다.** `tests/test_database_address_password.py`가 가짜 비밀번호로 명령 열하나를 치고, 표준 출력과 표준 오류에 비밀번호의 조각이 낱말로 보이는지 본다. `tests/adapters/test_database_address.py`는 주소를 글자로 본다. 고치기 전 코드에서 두 파일을 함께 돌려 84건이 실패하고 70건이 통과했다(그 뒤에 시험을 더 넣어 지금의 건수와 다르다). 지금 통하는 비밀번호의 시험은 그때도 초록이었다.
- **고친 것.** 주소를 푸는 공통 판정을 `adapters/postgres/database_url.py`의 `read_database_url`에 두었다(처음에는 `migrate.py`에 두었고 셀프 리뷰 뒤 옮겼다). 엔진 쪽(`async_database_url`)과 백업 도구 쪽(`adapters/pg_tools.py`의 `_split_address`)이 모두 지난다. `main.py`의 `_serve`는 서명 키가 없다는 오류(`SigningKeyMissing`)만 서명 키의 글로 알린다.
- **평가 도구.** 공통 판정을 더하자 평가 도구가 운영자가 적은 적 없는 `RAG_DATABASE_URL`을 말했다. `tests/tools/test_search_eval_index.py`에 두 꼴을 더해 4건이 빨간 것을 본 뒤 `adapters/eval_environment.py`가 같은 함수를 쓰게 했다.
- **업그레이드 안내.** `/`로 시작하거나 `50999/DUMMY`처럼 첫 `/` 앞이 숫자뿐인 비밀번호에서는 전에 떠 있던 작업자가 이제 끝난다. 손대지 않으면 올린 뒤 동작이 멈추는 변경이라 `docs/constitution/operations.md`의 느낌표 기준대로 PR 제목에 느낌표를 붙이고 `docs/release-notes/upgrade/database-password-characters.md`를 썼다. 그 안내의 비밀번호 교체 차례를 배포용 compose로 밟아 보려던 명령은 세션의 자동 권한 검사가 막아 밟아 보지 않았다.
- 티켓의 판정보다 넓힌 것, 잡지 못하는 꼴, 고치지 않은 것은 티켓의 Comments에 적었다.
- 전체 pytest는 커밋의 pre-commit에 맡긴다. 관련 시험, `ruff`, `pyright`, `lint-imports`는 손으로 돌려 초록이다.

## 셀프 리뷰

`/code-review`. 기준 `b15160a`(`origin/dev`), 파일 12개(미추적 4개 포함), 커밋 0개. 두 축 모두 전체 pytest는 돌리지 않았다. 리뷰를 받을 때의 판정은 정규식 하나로 비밀번호 자리의 `@`를 찾는 것이었고 `migrate.py`에 있었다.

**표준 축 보고** (Critical 1, Major 3, Minor 4, Nit 3)
1. Critical. 주소에 데이터베이스 이름이 없거나 질의 값에 `@`가 있으면 `pa@ss/DUMMY`가 판정을 지나가고, `migrate`의 오류 추적 글에 `failed to resolve host 'ss'`가 보인다. 단독 compose의 주소는 해당하지 않는다.
2. Major. 업그레이드 안내의 "어느 명령이든 … 남기지 않습니다"에 반례가 있다.
3. Major. `pg_tools.py`의 "바르게 가르지 못하는 주소는 거절한다"에 반례가 있다(`pa@ss/DUMMY@db/rag?application_name=a@b`).
4. Major. 잡지 못하는 꼴의 목록에 1의 두 꼴이 빠졌다.
5. Minor. "모두 이 자리를 지난다"가 거짓이다. `notifications.py`와 `service_reach.py`는 지나지 않는다.
6. Minor. 전에 작업자가 뜨던 비밀번호에 `/`로 시작하는 꼴이 빠졌다.
7. Minor. 일지의 84건과 70건은 지금 한 파일의 건수와 맞지 않는다.
8. Minor. `api-port-and-reader-token` 명세 167행이 지금도 비밀번호가 보인다고 적는다.
9. Nit. "데이터베이스 이름에 `@`와 `/`가 차례로 든 주소는 거절된다"는 비밀번호가 있을 때만 맞다.
10. Nit(판단). 주소 판정이 `migrate.py`에 있어 다른 모듈이 마이그레이션 모듈을 import한다.
11. Nit(판단). `server/signing_key_cache.py`는 같은 "키 없음"을 여전히 `ConfigurationError`로 올린다.

**명세 축 보고** (Critical 0, Major 2, Minor 5, Nit 2)
1. Major. `pa@ss?DUMMY=z`는 단독 compose의 주소에서도 지나가 `worker`와 `backup restore`가 `질의 칸 DUMMY은(는)`을 찍고, `pa@127.0.0.1?DUMMY=z`는 `migrate`의 추적 글에 `invalid connection option "DUMMY"`가 뜬다.
2. Minor. `bootstrap-token`은 `pa/`, `pa#`, `pa?` 꼴로 치지 않는다.
3. Major(좁은 조건). 사용자 이름에 `@`가 그대로 들면(`me@corp:7?DUMMY@…`) `_split_address`를 지나간다.
4. Minor. 표준 축 1, 4와 같다. 5. Minor. 표준 축 6과 같다. 7. Minor. 표준 축 7과 같다. 8. Nit. 표준 축 5와 같다.
6. Minor. `_shown_pieces`의 낱말 경계가 한글 조사가 붙은 조각(`DUMMY은`)을 놓친다.
9. Nit. 앞머리가 `postgres://`인 주소는 설정 이름 없는 `ValueError`로 끝난다(값은 없다).
- 범위 넘침은 없다고 했다. 평가 도구를 고친 것과 느낌표도 맞는 판단으로 봤다. 무작위 비밀번호 30만 개에서 통하던 비밀번호를 새로 막는 입력은 없었다.

**고친 것** (두 축)
- 표준 1~4, 9와 명세 1, 4: 판정을 바꿨다. 비밀번호가 끝난 자리 뒤에 `@`가 또 있으면 거절하고, 질의 값의 `@`는 칸의 이름이 모두 libpq가 아는 것일 때만 받는다. 지적한 꼴을 시험에 먼저 더해 21건이 빨간 것을 본 뒤 고쳤다. 데이터베이스 이름에 `@`를 그대로 적은 주소는 이제 거절한다. 조각을 보이는 쪽보다 `%40`으로 고쳐 적게 하는 쪽을 골랐다(원칙 V).
- 명세 3: 두 쪽이 읽은 사용자 이름을 견준다. 사용자 이름이 비었을 때의 틈은 무작위 입력(커밋하지 않은 스크립트, 30만 개)이 찾아 시험에 더했다. 고친 뒤 같은 입력에서 잘못 읽은 주소, 새로 막은 비밀번호, 조각이 든 거절 글이 모두 0이었다(손으로 봤다).
- 표준 10: 판정을 `adapters/postgres/database_url.py`로 옮겼다. 표준 5~8, 명세 2와 6: 문장과 시험을 고쳤다.

**남긴 것**
- 표준 11: 서버의 수명 주기가 내는 오류이고 `_serve`의 갈래와 상관이 없어 그대로 둔다.
- 명세 9: 기존 시험(`tests/adapters/test_migrations.py`)이 `ValueError`를 고정해 두었고 글에 값이 없다.

## PR 직전 리뷰

CodeRabbit CLI가 이 컨테이너에 없어 `bug-perf-review`와 내장 `/security-review`가 대신했다.

**`bug-perf-review` 보고** (범위 14파일, 유효 3, 모두 Minor. 오탐 3, 보류 0)
1. Minor. `database_url.py`: 비밀번호를 질의 칸으로 적은 주소(`postgresql://db:5432/rag?user=rag&password=pa@DUMMY`)는 판정을 지나가 호스트가 `DUMMY`로 읽히는데 "못 보는 것"에 없다. 고치기 전에도 같은 동작이다. 추적 글까지 띄워 보지는 않았다.
2. Minor. 업그레이드 안내의 "숫자 바로 뒤에 `/`가 오는"은 실제보다 넓다. `ab7/x`와 `99999/x`에서는 전에도 작업자가 뜨지 않았다. 뜬 것은 첫 `/` 앞이 숫자뿐(65535 이하)이거나 비어 있는 꼴이다.
3. Minor. 시험의 `_shown_pieces`가 `pa%40DUMMY`의 뒷조각 `DUMMY`를 놓친다(조각을 `40DUMMY`로 가른다).
- 밀 주장 여섯은 위 셋을 빼면 맞았다. `%`가 든 비밀번호로 알림 듣기를 부르면 예외의 글에 비밀번호가 통째로 들지만, 로그 형식이 다른 패키지의 예외 글을 싣지 않아 로그에는 보이지 않는다고 확인했다.
- 오탐: import할 때 부르는 `pq.Conninfo.get_defaults()`(환경 변수가 틀려도 이름 50개를 냈다. 배포 이미지에서는 돌려 보지 않았다), 빈 포트나 깨진 대괄호가 다른 예외로 새는지, 성능.

**`/security-review` 보고**: 새로 생긴 High·Medium 취약점은 없다. 거절 문구가 상수이고, 예외 사슬에 남은 원래 예외를 찍는 곳이 없고(`log_format`은 사슬을 걷지 않고 `_with_settings`는 `str(error)`만 찍는다), `_serve`의 좁힌 `except`로 서명 키 없이 뜨는 길이 없다고 봤다. 무작위 주소(25만 번씩 두 차례)에서 잘못 읽고 통과한 것은 알려진 한계인 `@…?user=` 꼴뿐이었다. 커밋 전이라 스킬이 싣는 diff가 비어 있었고, 하위 에이전트에게 기준 커밋과의 diff를 읽게 했다.

**고친 것**
- 1: 막지 않고 모듈 설명, 티켓, 업그레이드 안내의 "알아채지 못하는 꼴"에 적었다. 단독 compose의 주소가 비밀번호를 그 자리에 적지 않고, 막으면 `?password=`가 글자로 든 멀쩡한 비밀번호까지 거절한다.
- 2: 세 문서의 문장을 "첫 `/` 앞이 숫자뿐인"으로 좁혔다. 3: 조각을 `%`를 푼 글자에서도 찾게 했다.
- 첫 커밋의 검사가 도는 동안 리뷰가 끝나, 커밋을 5분쯤에서 멈추고 반영을 묶어 다시 커밋했다.

## 커밋 뒤 확인

- 커밋 `6add87b0`의 pre-commit이 전체 pytest까지 모두 통과했다(pytest 1,581초).
- 최종 코드로 실제 데이터베이스에 다시 붙여 봤다(커밋하지 않은 스크립트, 가짜 비밀번호 여덟, 명령 넷). `migrate`, `serve`, `rotate-signing-key`는 `pa@DUMMY`를 뺀 일곱에서 모두 통했고, 작업자는 `:`, `%`, `%40`에서 떴다. 작업자의 `/`, `#`, `?`와 `pa@DUMMY`의 네 명령은 조각 없는 설정 오류로 끝났다.
- 푸시 전에 `dev`를 두 번(`f289adca`, `c8441aaf`) 합쳤다. 충돌은 두 번 모두 대기열 항목의 승인 줄 하나였고 두 회차를 차례로 남겼다. 첫 합치기의 pre-commit도 전체 pytest까지 통과했다.

## PR 봇

PR 300. 첫 회차(`fa1710df`)에서 `claude-review`는 지적이 없었고 제목의 느낌표와 업그레이드 안내의 짝도 맞다고 했다. CodeRabbit은 무료 한도에 걸려 리뷰하지 않았고 51분 뒤에 다시 할 수 있다고 답했다. 그 사이 PR 299가 병합되어 대기열 승인 줄 둘이 또 충돌했고, `dev`(`466a7065`)를 합쳐 풀었다.

## 회고

후보 6개: 승인 3, 기각 3, 넘김 0. 만료할 대기열 항목은 없었다.

| 후보 | 판정과 근거 | 간 자리 |
|---|---|---|
| 클라우드 컨테이너에서 커밋 훅, `origin/HEAD`, Docker 데몬을 손으로 맞췄다 | 승인(회차) | 대기열 `cloud-session-manual-setup` 27회차 |
| 셀프 리뷰를 반영하며 새로 쓴 문장이 실제 조건보다 넓었다 | 승인(회차) | 대기열 `review-fix-sentence-overstates-adr` 50회차 |
| 커밋 검사와 CI를 기다리는 사이 `dev`가 전진해 대기열 승인 줄이 세 번 충돌했고, 그 가운데 두 번은 푼 커밋이 전체 pytest를 다시 돌았다 | 승인(회차) | 대기열 `queue-round-collision-after-expiry` 20회차 |
| 첫 판정이 단독 compose의 주소 모양에만 맞아, 데이터베이스 이름이 없는 주소와 질의 값에 `@`가 든 주소에서 샜다 | 기각: 리뷰가 제 몫을 했고 시험에 꼴을 더했다 | 일지만 |
| 커밋 전에 부른 `/security-review`의 diff가 비어 있었다 | 기각: 커밋 뒤에 돌리는 차례를 앞당겨 생겼고, 하위 에이전트에게 기준 커밋을 주어 풀렸다 | 일지만 |
| heredoc 본문이 40줄을 넘었다 | 기각: 있는 훅이 그 자리에서 막았다 | 일지만 |

## 다음

- PR 300의 CI가 초록이면 병합할지 사용자에게 묻는다(이 세션이 받은 끝난 모양은 "PR이 열려 CI를 통과한 상태"다).
- 작업자가 `/`, `#`, `?`가 든 비밀번호로도 뜨게 하는 일은 티켓의 범위 밖이라 남아 있다.
- 업그레이드 안내의 비밀번호 교체 차례는 밟아 보지 않았다. 릴리스 전에 한 번 밟아 본다.
