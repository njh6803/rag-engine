# admin 04: 쿠키 로그인과 요청 판정 · 2026-12-01

`admin-operator-account-schema`(03)를 병합한 뒤 `next-session`이 낸 지시문으로 연 세션의 기록이다(Sonnet 5.5 / high). 시작 프롬프트는 `/implement .scratch/admin/issues/04-cookie-login-and-request-checks.md`이고, 브랜치는 `feature/04-cookie-login-and-request-checks`, 작업은 같은 이름의 워크트리다. 나란히 도는 티켓은 07, 08, 09다. 이 기록의 "다음"까지 병합은 이 세션이 한다(범위 "PR과 병합까지").

## 한 것

- 요청 하나를 명세 "요청을 판정하는 차례"의 1~8로 가른다. `/health`는 판정 없이, `/mcp`는 인증 토큰만 본다. `Authorization` 머리가 있으면 토큰 요청이라 지금의 판정 그대로이고 쿠키도 요청 출처 검사도 보지 않는다. 머리가 없으면 쿠키 요청이라 요청 출처 검사(어기면 403 "이 요청의 출처를 받지 않습니다"), 공개 경로 넷, 쿠키 `__Host-rag_at`의 짧은 JWT 검증을 차례로 지난다. 로그인하지 않은 요청에는 없는 경로도 401이다(`server/auth.py`).
- 경로를 찾은 뒤의 권한은 라우터마다 건 의존성 `check_permission`이 `server/permissions.py`의 표로 판정한다(열쇠는 `operation_id`, 권한은 `operate`와 `manage_accounts`). 토큰 요청이 로그인·계정 경로를 부르면 토큰이 맞아도 문구 없는 403이다.
- 경로 넷을 더했다. `log_in`, `log_out`, `get_me`, `get_setup`(`server/auth_api.py`, 경로는 `/api/v1/auth/` 아래). 판정 차례는 `app/login.py`가 짓는다. 틀린 횟수를 견주기 전에 미리 세고, 비밀번호는 연결을 쥐지 않은 채 견주며, 줄을 바꾸지 않은 갈래도 가짜 해시와 한 번 견준다. 실패는 어느 갈래든 401 `unauthenticated`와 같은 문구다.
- 쿠키 둘(`login_cookies.py`), PyJWT 포트 `LoginTokenCodec`와 구현(`adapters/login_token_codec.py`), 해시 전용 스레드 넷(`adapters/threaded_password_hasher.py`), 앱 수명 주기에서 만들고 닫는 `LoginRuntime`(`server/login_runtime.py`)을 더했다. 서명 키가 없으면 `serve`가 "서명 키가 없다. `rag-engine migrate`를 먼저 돌린다"를 찍고 종료 코드 1이다(앱 수명 주기도 같은 판정을 한다).
- 유지 시간 셋(`RAG_LOGIN_TOKEN_MINUTES`, `RAG_LOGIN_IDLE_MINUTES`, `RAG_LOGIN_TOTAL_MINUTES`)의 범위와 순서를 설정이 판정한다. `.env.example`과 설치 안내에 적었다.
- 443의 프록시가 서버로 넘기는 모든 요청에서 `Cookie` 머리를 지운다(`proxy/site.conf`). 설치 안내에 자기 프록시를 쓰는 설치가 옮길 두 가지를 적었다.
- `create_app`이 시계와 해셔를 인자로 받고, `tests/conftest.py`의 `run_server`가 같은 이름으로 넘긴다.
- 서버의 경로가 넷 늘어 `openapi.json`과 화면의 API 코드를 다시 만들고 목록 수(`OPERATION_COUNT`, `contract.test-d.ts`)를 26에서 30으로 맞췄다.
- 계약에 인증 요구(`securitySchemes`, 401·403)를 싣지 않기로 했다. 까닭은 티켓 Comments에 있다.

## 셀프 리뷰 (`/code-review`, 기준 `origin/dev`)

범위는 `origin/dev`와의 merge-base 이후의 수정 파일 29개, 미추적 파일 15개(이 일지 초안 포함), 새 커밋 0개다(작업이 모두 커밋 전이다). 표준 축은 sonnet·high 서브에이전트, 명세 축은 세션의 모델을 따르는 서브에이전트가 맡았고 둘 다 Critical·Major는 내지 않았다.

### 표준 축의 지적과 판정

- Minor, `Permission.token` 불리언 칸이 `CODING_STANDARDS.md`의 열거 우선 항목에 걸린다. **남긴다.** 상태가 둘뿐이고(토큰 요청으로 열리는가) 표의 한 줄이 한눈에 읽힌다. 셋째 상태가 생기는 날 열거로 바꾼다.
- Minor, 용어가 "증표", "로그인 표", "짧은 JWT"로 갈린다. **절반 고쳤다.** `.env.example`과 설치 안내를 "로그인 증표"로 맞췄다. 용어집에 "짧은 JWT", "갱신용 번호", "로그인 한 건" 항목이 없는 것은 용어집 개정이라 사용자 승인이 먼저다(지도표). 남기고 "다음"에 적었다.
- Minor, `README.md`의 `app/`·`server/` 목록에 새 파일이 빠졌다. **고쳤다.**
- Nit, 로그아웃 401과 `/mcp` 쿠키 401 시험이 상태 코드만 본다. 해셔 시험의 `pytest.raises(RuntimeError)`가 까닭을 안 본다. **남긴다.** 뒤의 것만 까닭이 없고 앞의 것은 문구 하나로 같은 응답이라 상태 코드가 곧 판정이다.
- Nit, `AuthMiddleware._admit_*`가 응답을 보내면서 bool도 돌려준다. **남긴다.** 응답을 보냈는지를 호출한 쪽이 알아야 해서다.
- 냄새, 공개 경로를 `PUBLIC_ENDPOINTS`와 `CookieAccess.PUBLIC`이 따로 안다. `/api/v1/auth` 접두와 `{"WWW-Authenticate": "Bearer"}`가 두 곳에 있다. **남긴다.** 앞의 둘은 `test_permission_table.py`가 서로 맞는지 막고, 뒤의 둘은 한 줄이다.
- 냄새, `_admit_cookie_request`가 `codec.verify(...)`를 직접 묶는다(Feature Envy). **남긴다.** 미들웨어가 판정 차례의 한 단계를 맡는 것이 명세의 배치다.
- Minor, `login_runtime.start()`가 실패하면 `engine.dispose()`와 `embedders.aclose()`를 건너뛴다. **고쳤다.** 수명 주기를 바깥 `try/finally` 하나로 감싸 정리가 항상 돈다.

### 명세 축의 지적과 판정

- 티켓 14 `[x]`인데 병합 직전 맞춤 결과 줄이 없다. **병합 직전에 채운다.** 지금은 `origin/dev`가 그대로라 맞출 것이 없다. 결과 줄은 티켓 Comments에 적는다.
- 가짜 해셔가 견줌에서 멈추는 장치가 없어, 견주는 사이 해시가 바뀌거나 계정이 꺼지면 아무것도 바꾸지 않고 401이라는 명세의 판정을 본 시험이 없다. **고쳤다.** `RecordingHasher`에 `hold()`·`release()`·`entered`를 더하고 시험 셋을 썼다(견주는 동안 줄 잠금을 쥐지 않는다, 해시가 바뀌면 401, 계정이 꺼지면 401).
- 1분·2분 잠금을 DB 줄이 아니라 밖에서 보이는 응답으로 보라는 지적. **고쳤다.** 61초 뒤 204, 여섯째 틀림 뒤 61초 401, 다시 61초 뒤 204를 시계를 당겨 본다.
- `locked` 줄의 접속 주소와 계정 칸을 본 시험이 없다. **고쳤다.** `X-Forwarded-For`를 실은 로그인 다섯 번, 성공, 로그아웃의 기록을 순서까지 맞춰 본다.
- `RAG_LOGIN_TOTAL_MINUTES`가 쉬는 시간보다 짧은 경우의 `serve` 시험이 없다. **고쳤다.** 매개변수 하나를 더했다.
- `serve`가 표가 없을 때도 "서명 키가 없다"를 찍고, DB에 닿지 못하면 추적 출력으로 죽는다. **고쳤다.** 표가 없으면 `migrate`를 먼저 돌리라고 안내하고, DB에 닿지 못하면 "데이터베이스에 닿지 못해 서버를 띄우지 않는다"를 찍고 종료 코드 1이다.
- `/openapi.json`과 `/docs`에는 `check_permission`이 걸리지 않는다. **남긴다.** 명세 139행이 두 경로는 어느 프록시 포트로도 서버에 닿지 않는다고 정했다(서버를 직접 부르는 길만 열려 있다). 토큰 요청에서도 이전부터 같은 상태다.
- 접속 주소 "IP로 읽힐 때만"이 `fe80::1%<script>`로 깨진다. **고쳤다.** 범위 식별자가 붙은 값은 비운다(시험 매개변수 `fe80::1%eth0` → 비움).
- 티켓 Comments의 까닭 (2)가 틀렸다. **고쳤다.** 401을 내는 곳과 403을 내는 곳을 사실대로 적었다.
- `principal.py` 독스트링이 부족하다. **고쳤다.** 공개 경로는 쿠키가 있어도 요청자를 두지 않는다고 적었다(`auth.py`가 공개면 쿠키를 읽기 전에 지난다).
- 설치 안내 "아래 둘"인데 항목이 셋이다. **고쳤다.** 앞의 둘은 꼭, 셋째는 접속 주소를 믿으려는 설치만 옮긴다고 적었다.
- 상태 교차(명세가 침묵한 자리). 같은 브라우저에서 새 로그인이 앞 건을 끊지 않아 앞 건이 쉬는 시간까지 산다. 로그아웃과 로그인이 겹치면 끝난 로그인 지우기가 로그아웃한 건을 지워 옛 JWT의 로그아웃이 204이고 `logged_out`이 한 줄 더 남는다. 로그인의 2단계와 5단계는 다른 트랜잭션이라 그 사이에 서버가 끊기면 틀린 횟수가 남는다. **남긴다.** 셋 다 영영 막히는 자리는 아니다(잠금은 1시간이 상한이고 성공과 비밀번호 다시 정하기가 횟수를 지운다). 앞의 둘은 로그인 한 건 관리의 설계라 "다음"에 적었다.

### 표준 축의 주장 검증 가운데 고친 문장

- "로그인하지 않은 요청에는 없는 경로도 401" 거짓이었다. 출처 검사를 어긴 요청은 없는 경로도 403이고, 공개 넷 가운데 아직 없는 둘(`refresh`, `set-password`)은 404다. `auth.py` 머리, 일지, 티켓 첫 항목을 고치고 시험(교차 출처 요청, 없는 공개 경로)을 더했다.
- `app/login.py` 6번 "기록은 결과가 정해진 뒤에 적는다"는 `locked`에서 틀렸다. 독스트링을 고치고, 잠금을 거는 다섯째 시도가 맞는 비밀번호일 때 `locked`와 `login_succeeded`가 둘 다 남는 것을 시험이 본다. 잠금이 풀린 뒤 여섯째 시도도 같은 모양이다(이 시험을 쓰다 내 기대 목록이 틀린 것을 실제 기록으로 확인했다).
- `log_in` 독스트링의 "어느 갈래로 실패하든 401"은 본문 칸이 형식에 어긋나면 422라서 틀렸다. 고쳤다.
- 티켓 Comments의 "손으로도 같은 판정이다"는 손으로 본 기록이 아니었다. `list_tokens`를 `ghost_operation`으로 바꿔 실제로 돌리고 그 출력을 적었다.

## 고친 것 / 남긴 것

위 두 절이 지적마다 판정을 적은 것이다. 고친 것은 모두 같은 변경에 있고, 남긴 것의 이유는 각 줄에 있다.

## 다시 돌린 것

- `uv run ruff format .`, `uv run ruff check .`, `uv run pyright`, `uv run lint-imports`: 모두 종료 코드 0이다.
- 쿠키 로그인과 `serve` 시험: 52건 중 51건 통과, 1건 실패였고 실패는 내 기대 목록의 오류였다(`locked`가 잠금을 다시 거는 여섯째 시도에도 남는다). 목록을 고쳤다.
- 전체 `uv run pytest`: 6254건 가운데 2건 실패였다. 하나는 `log_in` 독스트링을 고친 뒤 `openapi.json`을 다시 내보내지 않은 것(`tools/export_openapi.py`와 `pnpm -C web run generate:api-client`로 다시 만들었다), 하나는 티켓 파일의 줄 끝이 CRLF로 저장된 것(LF로 되돌렸다). 두 시험과 권한 표, 설치 안내 시험을 다시 돌려 62건 모두 통과했다. 전체 시험은 이 고침 뒤에 한 번 더 돌리지 않았고, 커밋의 pre-commit이 돈다.
- PR 직전 리뷰를 반영한 뒤(설치 안내 시험 보강, 독스트링 한 문단): `ruff check`, `ruff format`, `pyright`, `lint-imports` 모두 종료 코드 0이고, 설치 안내 시험과 쿠키 로그인 시험 56건이 통과했다.
- `pnpm -C web verify`: 통과(단위 시험 575건).
- PR의 CI에서 `image` 잡이 빨강이었다. 까닭은 이 PR이 `serve`가 뜨기 전에 데이터베이스에 닿아 서명 키를 보게 한 것이다. 잡은 가짜 연결 주소(`postgresql://ci:ci@127.0.0.1:5432/ci`)로 서버를 띄우고 있었고, 서버가 "데이터베이스에 닿지 못해 서버를 띄우지 않는다"를 찍고 종료 코드 1로 끝나 `/health`가 답하지 못했다. 로컬 검사에는 이 잡이 없어 CI에서야 드러났다. `ci.yml`의 `image` 잡이 PostgreSQL 컨테이너(python 잡의 서비스와 같은 이미지)를 같은 도커 네트워크에 띄우고, 서버 이미지의 `rag-engine migrate`를 먼저 돌린 뒤 서버를 띄우게 고쳤다(묶음의 compose와 같은 순서). 같은 파일의 "엔진은 첫 질의 때 연결한다"는 옛 주석도 지웠다. 이 고침은 `zizmor`와 `ci.yml`을 읽는 시험 395건이 통과했지만 잡이 한 번 더 빨강이었다. `migrate`가 기본 지식베이스를 기록하려고 `RAG_DEFAULT_EMBEDDING_URL`을 요구했기 때문이다(`bootstrap.py`의 `migrate_database`가 스키마를 올리기 전에 `default_knowledge_base()`를 부른다). 이 잡은 임베딩 서버를 띄우지 않으므로 주소만 적어 주었다. 잡 자체는 CI에서 확인한다.
- 경고 하나: PyJWT가 HS512 시험의 32바이트 키에 `InsecureKeyLengthWarning`을 낸다. 서버의 HS256 서명 키는 아니다(허용하지 않는 알고리즘을 거절하는 시험이 쓰는 키다).

## PR 직전 리뷰에 밀 주장

반영하며 새로 쓴 사실 문장이다. 다음 층이 이 문장들을 겨냥한다.

1. `deploy/standalone/README.md`: "묶음의 설정은 `proxy_set_header X-Forwarded-For $remote_addr;`입니다", "서버는 이 머리에 값이 하나이고 IP 주소로 읽힐 때만 … 남깁니다", "Docker Desktop을 쓰거나 … 그 장치의 주소가 적힙니다", "리눅스 설치본에서 … 재지 않았습니다".
2. `server/auth_api.py` `remote_address_of`: 쉼표, 복수 머리, 포트, 대괄호, 빈 값, 범위 식별자가 붙은 IPv6는 모두 비운다.
3. `server/principal.py` 독스트링: `/health`와 공개 경로 넷은 쿠키가 있어도 요청자를 두지 않는다.
4. 티켓 Comments의 까닭 (2): 401과 403을 내는 곳의 구분.
5. `app/login.py` 독스트링 6번과 `tests/server/test_cookie_login.py`의 주석: 잠금을 거는 시도가 맞는 비밀번호이면 `locked`가 `login_succeeded` 앞에 남는다.
6. `main.py` `_serve`: 서명 키가 없을 때, 표가 없을 때, DB에 닿지 못할 때의 세 안내와 종료 코드 1.

## PR 직전 리뷰 (`coderabbit-review`, CLI 0.7.5)

`Seat: not assigned`, `Plan: Free`였지만 리뷰는 `review_completed`로 끝까지 돌았다. 원천은 `origin/dev`, 미추적 파일을 포함했다. CodeRabbit이 8건을 냈고 Critical·Major는 없다. 서브에이전트는 브리프에 실은 일곱 주장(위 여섯에 쿠키 속성과 JWT 알고리즘을 더했다)을 직접 대 보았고 모두 맞았다(`remote_address_of`는 프로브를 돌려 `fe80::1%eth0`, `01.2.3.4`, `1.2.3.4%x` 등이 모두 비는 것을 봤다. `site.conf`는 nginx를 띄워 보지는 않았다).

- Minor, 해시 전용 스레드 넷 앞의 대기열에 길이 한도가 없다. 인증 없이 열린 로그인에 비밀번호를 1024자까지 쏟아부으면 대기열과 메모리가 늘고 정상 로그인이 그 뒤에서 기다린다. **남긴다.** 로그인은 443에 열리지 않고 관리 포트에서만 열리며, 명세가 이 기능은 429를 내지 않는다고 정했다(오류 코드 절). 한도를 두려면 거절 응답을 정해야 해서 명세를 건드린다. "다음"에 적는다.
- Minor, 줄을 바꾸는 갈래만 견주기 전에 쓰기 한 번(`set_failures`와 커밋)을 해서 계정이 있고 활성인지가 응답 시간으로 조금 드러날 수 있다(서브에이전트가 코드를 읽고 한 판단이고 재지는 않았다). **독스트링에 받아들인다고 적었다.** 견줌 뒤에 횟수를 쓰게 바꾸면 "미리 센다"는 설계(같은 계정의 동시 시도를 센다)와 부딪힌다. 명세도 시간으로 판정하는 시험을 두지 않기로 했다.
- Minor, 설치 안내 시험(`쿠키와_로그인_경로_어긋남`)이 표본 경로 여섯만 봐서 8443 블록에 `location = /api/v1/auth/logout` 같은 정확 일치 location이 더해져도 못 잡는다. **고쳤다.** 서버로 넘기는 location 전체를 보고 `/api/v1/auth`나 `/api/v1/accounts` 아래면 문제로 센다. 변이(`정합_변이`)에 그 location을 더하는 항목을 더해 잡는 것을 봤다.
- Minor, `rotate-signing-key`의 "10초 안에" 안내는 티켓 05 전까지 거짓이다. **이미 "다음"에 적었다.** CodeRabbit의 세 건이 모두 같은 이야기다.
- 오탐 셋. `openapi.json`의 검증 오류가 비밀번호를 되울린다는 지적(`validation_issue_of`가 `loc`, `type`, `msg`만 옮긴다), 재로그인 때 `refresh_tokens`가 안 지워진다는 지적(0006 마이그레이션에서 `refresh_tokens.session_id`가 `ON DELETE CASCADE`다), 쿠키 요청이 `authenticated_token`에서 터진다는 지적(그 함수는 토큰만 보는 `/mcp` 도구에서만 불린다).

## PR 봇 리뷰 (claude-review, CodeRabbit)

- claude-review가 푸시마다 같은 Major를 냈다. 제목에 느낌표가 없다는 지적이다. `operations.md`의 느낌표의 기준이 설정에 배포 파일 묶음에서 운영자가 고친 파일을 넣고, 이 PR의 설치 안내가 자기 프록시를 쓰는 설치에 설정 이동을 요구하므로 맞는 지적이다. PR 본문이 리뷰어의 판단을 따르겠다고 적었으므로 따랐다. 제목에 느낌표를 붙이고 업그레이드 원고 `docs/release-notes/upgrade/cookie-login-and-request-checks.md`를 더했다. 같은 리뷰의 둘째 근거(서명 키가 없으면 서버가 멈춘다)는 묶음의 compose가 `migrate`를 앞세우므로 묶음에는 해당이 없지만, 서버를 직접 띄우는 설치를 위해 원고에 한 문장으로 적었다.
- claude-review의 Nit(`main.py`가 `SQLAlchemyError`를 직접 잡는다)는 막을 것이 아니라고 리뷰어가 적었고, 다음에 손댈 때 `ensure_signing_key_present`가 도메인 예외로 올리게 하면 된다. 이번에는 고치지 않았다.
- CodeRabbit(첫 회차) Major: 해시 대기열의 길이 한도. 앞선 PR 직전 리뷰에서 남기기로 한 것과 같고 명세 결정이라 남겼다(PR 본문 "남긴 위험"). Minor: `rotate-signing-key` 안내가 없는 재읽기를 말한다는 지적은 티켓 05가 병합되기 전의 알려진 어긋남이다(PR 본문 "남긴 위험"). Minor: 권한 표 전수 시험이 허용 줄의 5xx를 통과시킨다는 지적은 맞아서 고쳤다(`_is_denied_or_broken`이 401, 403에 5xx를 더해 센다).
- CI의 `image` 잡이 이 PR의 시작 판정 때문에 빨강이었고, `ci.yml`을 고쳐 해결했다(위 "다시 돌린 것").

## 다음

- 티켓 05(서명 키 다시 읽기)가 병합되기 전에는 `rotate-signing-key`가 찍는 "10초 안에 새 키" 안내가 거짓이다. 서버가 서명 키를 앱이 뜰 때 한 번만 읽기 때문이다. 05가 병합되면 그 문장이 맞아진다. 05보다 앞서 릴리스하면 안내를 고친다.
- 새 로그인은 같은 브라우저의 앞 로그인 한 건을 끊지 않는다. 쿠키가 덮여 앞 건은 쓸 사람 없이 쉬는 시간까지 살아 있다. 로그아웃과 로그인이 겹치면 끝난 로그인 지우기가 로그아웃한 건을 지워, 그 건의 옛 짧은 JWT로 부른 로그아웃이 204이고 `logged_out`이 한 줄 더 남는다. 앞의 것을 어떻게 할지는 갱신과 로그인 한 건 관리를 짓는 티켓(`refresh`, 비밀번호 바꾸기)이 정한다.
- 용어집에 "짧은 JWT", "갱신용 번호", "로그인 한 건" 항목이 없다. 용어집 개정이라 사용자 승인 뒤에 domain-modeling으로 더한다.
- 공개 경로 넷 가운데 `refresh`와 `set-password`는 아직 경로가 없어 404다. 경로를 짓는 티켓이 `PERMISSIONS`와 `PUBLIC_ENDPOINTS`에 줄을 더하고 이 티켓의 "없는 공개 경로" 시험을 경로가 있는 시험으로 바꾼다.
- 티켓 07, 09가 나란히 돈다. 나중에 병합하는 쪽이 `origin/dev`를 합친 뒤 권한 표에 상대의 경로를 더하고 `openapi.json`, API 코드, `OPERATION_COUNT`(지금 30)를 다시 맞춘다.
- 해시 대기열에 길이 한도가 없다. 한도를 둘 때는 넘친 요청에 무엇을 돌려줄지(401, 503)가 명세 결정이다. 관리 포트의 로그인이 쏟아붓기에 노출되는 설치가 생기면 다시 본다.
