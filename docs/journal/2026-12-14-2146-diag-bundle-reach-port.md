# diag-bundle 03: 다른 서비스에 닿아 보는 포트와 어댑터, 닿지 못한 까닭의 갈래 여섯 · 2026-12-14

`diag-bundle` 티켓 15개를 나눈 세션이 `next-session`으로 낸 지시문으로 연 세션의 기록이다(Sonnet 5.5 / high). 시작 프롬프트는 `/implement .scratch/diag-bundle/issues/03-reach-port.md`이고, 브랜치는 `feature/03-reach-port`, 작업은 워크트리 `03-reach-port`에서 했다. 나란히 여는 세 티켓 가운데 셋째다. 준비, 한 일, 발견, 남은 것을 차례로 두고, 리뷰 뒤의 절은 일이 일어난 차례대로 덧붙인다.

## 준비

- 주 체크아웃(dev)에서 브랜치를 따지 않고 `EnterWorktree`(name `03-reach-port`)로 들어갔다. 도구가 딴 브랜치 `worktree-03-reach-port`의 `HEAD`가 `origin/dev`와 같은 `08591a0`이어서 `git branch -m feature/03-reach-port`로 이름만 바꿨다. 지시문대로 `tidy-checkouts`는 돌지 않았다(묶음의 첫 세션이 돈다).
- `uv sync`를 쳤다. 세션 제목을 브랜치 이름으로 바꿨다.
- 티켓은 `ready-for-agent`에서 `in-progress`로 바꿨다.

## 한 일

- 도메인 `domain/service_reach.py`: 닿지 못한 까닭의 갈래 여섯(`UnreachableReason`), 결과 값(`ReachResult`: 갈래, 호스트, 포트, 상태 코드), 한도 상수 5.0초. 포트 `ServiceReach`는 `domain/ports.py`에 두 메서드(`reach_http`, `reach_database`)로 뒀고, 한도는 키워드 인자다.
- 어댑터 `adapters/service_reach.py`의 `SocketServiceReach`. 한도는 `asyncio.timeout`으로 이름 풀기까지 바깥에서 건다. 이름 풀기는 호출마다 새로 띄운 daemon 스레드에서 돌고, 늦게 끝난 결과는 버린다. 셋째 단계는 푼 주소로 잇는다(HTTP는 호스트를 바꾸고 `Host`와 TLS 서버 이름은 원래 이름, 데이터베이스는 `hostaddr`).
- 시험: `tests/domain/test_service_reach.py` 6개, `tests/adapters/test_service_reach.py` 35개(로컬 소켓과 가짜 이름 풀기), `tests/adapters/test_service_reach_database.py` 14개(테스트 PostgreSQL). 로컬 서버와 가짜 이름 풀기는 `tests/support/local_services.py`로 뺐다. 개수는 셀프 리뷰를 반영한 뒤의 것이다. 첫 커밋(`fe17df7`)은 5·25·12개로 적었다(도메인 시험은 실제로는 그때도 6개였다).
- 변이 표 `.scratch/diag-bundle/probes/reach_port_mutations.toml`은 셀프 리뷰, PR 직전 리뷰, PR 봇 리뷰를 반영한 뒤 28개이고 모두 기대대로 빨강이었다(첫 커밋 때는 13개).
- 셀프 리뷰를 반영하며 어댑터를 고쳐 썼다. 작은 값 묶음 `_Target`, SSL 컨텍스트를 짓는 `tls_context`, 질의 인자를 먼저 넣는 `database_connection_arguments`가 바뀐 곳이다. 프로브 `.scratch/diag-bundle/probes/httpx-resolve/`를 더했다.

## 발견

- httpx 비동기 클라이언트는 요청마다 이름을 기본 스레드 풀에서 다시 푼다. 푼 주소로 이으면 풀지 않는다. `https`는 확장 `sni_hostname`으로 원래 이름 검증이 된다. 첫 커밋은 이것을 커밋하지 않은 일회용 스크립트로 손으로 봤다고 적었고, 셀프 리뷰가 명령이 없다고 짚어 프로브 `.scratch/diag-bundle/probes/httpx-resolve/`로 커밋했다(출력 2행, 4행, 6~8행). 막는 법은 티켓의 `## Comments`에 있다. 명세로 되돌릴 것은 없다.
- `httpx.AsyncClient`는 만들 때 SSL 컨텍스트를 이벤트 루프 위에서 동기로 짓는다. 셀프 리뷰가 한 번에 0.58~0.77초라고 했고, 이 세션이 5회 평균 1.107초와 나중에 0.322초를 쟀다(명령은 티켓 `## Comments`). 그동안 루프가 돌지 못해 바깥 한도가 작은 한도에서 지켜지지 않았다. 아래 "셀프 리뷰: 명세 축" 1번이다.
- Windows에서는 연결 거부(`ConnectionRefusedError`)도 한 번에 2.3~2.7초 걸린다(손으로 봤다. `uv run python -I -X utf8 <일회용 스크립트>`로 빈 포트에 `asyncio.open_connection`을 세 주소에 쳤다. 스크립트는 저장소에 두지 않았다). 그래서 주소가 여럿인 시험의 첫 주소는 연결 거부가 아니라 범위 번호가 틀린 IPv6 글자(`fe80::1%999`)로 바로 실패하게 했다. 주소가 아닌 이름 글자(`not-an-address`)는 DNS까지 물어 2.3초가 걸렸고, `999.999.999.999`는 바로 실패했지만 리눅스에서 이름으로 풀려 DNS를 물을 수 있다고 어림해 쓰지 않았다(재지 않았다).
- httpx는 요청마다 주소 전체(사용자 이름과 비밀번호 포함)를 INFO 로그로 남긴다. 시험이 잡았고, 요청에 주소의 사용자 정보를 싣지 않게 고쳤다. 경로와 질의는 처음에 남을 수 있다고 적었으나 PR 봇 리뷰 뒤 점검이 보낸 요청에 한해 그 로그 줄을 거르게 고쳤다(아래 PR 봇 리뷰 절).
- `ruff --fix`가 `except Exception as error:` 뒤 람다가 쓰던 `error`의 `as error`를 지웠다. 람다는 `except`가 끝난 뒤에 돌아 이름이 사라지므로 `failure = error`로 따로 잡았다.
- 시험 안에서 `type: ignore`를 쓰려다 원칙 II가 막는 것을 알고 `setattr`로 바꿨다.

## 셀프 리뷰: 명세 축

범위는 기준 `08591a0`, 파일 10개, 커밋 1개(`fe17df7`), 미추적 0개다. 서브에이전트는 도메인과 HTTP 어댑터 시험 31개를 돌려 초록을 봤고, 테스트 PostgreSQL이 없어 데이터베이스 시험과 변이 도구는 돌리지 못했다고 보고했다(이 세션은 둘 다 돌려 초록과 13개 빨강을 봤다). 보고의 지적과 판정이다.

1. **Major. 한도가 이름 풀기까지 덮는 바깥 상한이 아니다.** `httpx.AsyncClient` 생성이 SSL 컨텍스트를 이벤트 루프 위에서 동기로 만든다. `http://`에도, `trust_env=False`여도 만들고 이 기계에서 한 번에 0.58~0.77초가 걸렸다고 했다. 루프가 막혀 `asyncio.timeout`도 못 끊고, `limit=0.4`인 첫 호출이 2.06초 만에 `timeout`을 냈다. 판정: 고친다. 근거는 보고의 수치를 이 세션이 다시 재서 확인한 뒤 적는다.
2. **Major. "소켓을 닫는다"를 재는 시험이 헛돈다.** `local_services.py`의 `closed`가 둘째 단계의 TCP 확인용 첫 연결이 닫힐 때 이미 켜진다. 소켓 닫기를 깨도 시험이 빨개지지 않고, 변이 표에도 그 변이가 없다. 판정: 고친다. 요청을 받은 연결만 `closed`를 켜게 하고, 한도가 지나도 소켓을 닫지 않는 변이를 표에 더한다.
3. **Minor. `trust_env=False`는 프록시만 끄지 않는다.** httpx 0.28.1의 `create_ssl_context`에서 `trust_env`가 `SSL_CERT_FILE`과 `SSL_CERT_DIR`도 끈다. 사설 CA를 환경 변수로 준 `https` 대상이 `other`가 된다. 판정: 고친다. 1번의 고침(SSL 컨텍스트를 따로 만들어 넘긴다)이 `trust_env` 기본값으로 만든 컨텍스트를 쓰게 해 함께 닫는다.
4. **Minor. 데이터베이스 주소의 질의 인자가 푼 주소를 덮는다.** `?hostaddr=9.9.9.9`나 `?host=/tmp`가 푼 주소와 TCP 확인한 주소를 바꾼다. 판정: 고친다. 질의 인자를 먼저 넣고 어댑터가 정하는 인자를 그 위에 둔다.
5. **Minor. 사실 오기.** 이 일지의 도메인 시험 개수가 5개인데 실제는 6개다. 판정: 고친다(마지막에 개수를 다시 센다).
6. **Minor. 근거 표기.** 티켓 `## Comments`의 "손으로 봤다"에 명령이 없다. 판정: 고친다. 일회용 스크립트를 프로브로 커밋해 다시 돌릴 수 있게 하고 출력과 README 줄을 둔다.
7. **구현 세션이 스스로 정한 둘에 대한 판정.** 주소 여럿을 차례로 연결하는 것은 명세와 어긋나지 않지만 명세 문장이 단수다. 첫 주소가 답 없이 멈추면 한도를 다 쓰고 둘째 주소를 시도하지 못한다. 판정: 남긴다. 어긋나는 장면이 한 호스트 이름이 여러 주소로 풀리면서 첫 주소만 죽어 있는 설치뿐이고, 그 경우 결과는 `timeout`이라 점검이 "확인 못 함" 쪽으로 기운다(거짓 정상은 아니다). 티켓 `## Comments`의 정한 것에 이 한계를 적는다. `trust_env=False`는 3번이다.

## 셀프 리뷰: 표준 축

같은 범위다. 서브에이전트는 원칙 II의 우회가 새 파일에 0건이고 HTTP 시험 25개를 10회 되풀이해 모두 통과했다고 보고했다. 보고의 지적과 판정이다.

1. **Major. `database_connection_arguments`의 질의 인자가 푼 주소를 덮는다.** `?hostaddr=6.6.6.6`이면 `hostaddr`가 그 값이고 `?host=evil&host=evil2`이면 `host`가 `evil2`다. 독스트링의 "푼 주소로 잇는다"와 "host는 설정의 이름 그대로"가 질의 인자가 있으면 거짓이다(명세 축 4번과 같은 지적이다). 판정: 고친다.
2. **Minor. 스레드 도우미 셋(`_call_in_thread`, `_post_to_loop`, `_start_thread`)이 `adapters/connectors/server_path.py`의 것과 거의 같다.** 다른 점은 스레드 이름과 `_as_failure`뿐이다. 판정: 남긴다. 공용 모듈로 뽑으면 이 티켓의 체크박스 밖인 서버 경로 커넥터와 그 시험을 건드리는 별도 변경이 되고, 이 티켓의 요구는 "서버 경로 커넥터가 파일 시스템 호출을 이렇게 돌린다"를 따르는 것이다(명세 Further Notes). 같은 정책을 두 곳에서 고쳐야 하는 일이 생기면 그때 뽑는다. 회고 후보로 올린다.
3. **Minor. 한 시험이 "이름을 풀면 안 된다"를 지키지 못한다.** `test_읽을_수_없는_주소는_other다`의 가짜가 `AssertionError`를 올리는데 `_reach`의 `except Exception`이 삼켜 `other`로 바꾼다. 검사를 지워도 초록이다. 판정: 고친다. 가짜가 부른 기록을 남기고 시험이 그 기록이 비었는지 본다.
4. **Minor. 시험 이름과 단언이 어긋난다.** `test_기본_포트는_스킴에서_읽고_Host에_포트를_붙이지_않는다`는 Host 머리를 보지 않고 항상 참인 `port not in (80, 443)`만 단언한다. 판정: 고친다. 가짜 이름 풀기가 받은 포트를 기록해 그 값을 단언하고 이름을 맞춘다(Host 쪽은 `request_parts` 시험이 따로 본다).
5. **Minor. 변이 표의 표지 열한 개가 `AssertionError`다.** 어느 단언이 빨개져도 찍혀 고른 시험의 빨강이라는 표지가 못 된다. 판정: 고친다. 변이가 낸 받은 값이 찍힐 때만 나오는 문구로 바꾼다.
6. **Minor. 문서에 적은 행동 둘에 시험도 변이도 없다.** `trust_env=False`(프록시를 읽지 않는다)와 주소가 여럿일 때 차례로 이어 보는 `_connect_to_any`다. 판정: 고친다.
7. **Minor. 시험의 하한 단언이 Windows에서 흔들린다.** `SMALL_LIMIT <= elapsed`가 시계 해상도(15.6ms) 때문에 150회 중 15회 일찍 끝났다(최소 0.390초). 판정: 고친다. 하한은 한도의 절반으로 둔다.
8. **Minor. 일지의 도메인 시험 개수 오기.** 5개가 아니라 6개다(명세 축 5번과 같다). 판정: 고친다.
9. **Nit. 독스트링의 일반화가 넓다.** psycopg 글에 사용자 이름이 든 것은 틀린 비밀번호의 경우였다. 판정: 고친다. 글에 주소가, 틀린 비밀번호 때는 사용자 이름도 들었다고 맞춘다.
10. **냄새(판단 항목).** `resolve_host, host, port`(와 `limit`)가 다섯 메서드를 줄줄이 따라가고 `resolve_host`와 `host`는 이름만으로 차이를 알 수 없다(Data Clumps, Mysterious Name). `reach_http`와 `reach_database`의 첫 `try`가 같은 모양이고, 예외를 낼 수 없는 `port` 계산까지 `Exception` 전체로 감싼다. 판정: 고친다. 작은 값 묶음 `_Target`으로 묶고 `try`는 주소를 읽는 호출 하나만 감싼다. 한 모듈에 HTTP 구성, 데이터베이스 구성, 스레드 도우미가 함께 있는 것(Divergent Change, 약함)은 남긴다. 셋 모두 "닿아 본다" 한 이유로 바뀌고, 쪼개면 모듈이 넷이 되어 값이 없다.

## 셀프 리뷰 반영

- **고친 것.** 명세 축 1·2·3·4·5·6번과 표준 축 1·3·4·5·6·7·8·9·10번을 고쳤다. SSL 컨텍스트를 이벤트 루프가 아니라 따로 띄운 스레드에서 짓고(`tls_context`. `http`는 인증서를 읽지 않는 빈 컨텍스트), 환경 변수 `SSL_CERT_FILE`·`SSL_CERT_DIR`은 `https`에서 읽는다. 데이터베이스 접속 인자는 질의 인자를 먼저 넣고 `host`, `hostaddr`, `port`를 그 위에 둔다. 값 묶음은 `_Target`이고 주소를 읽는 호출만 `try`로 감싼다. 시험은 `closed`가 요청을 보낸 연결에서만 켜지게 하고 하한을 한도의 절반으로 두었으며, 삼켜지던 `AssertionError`를 기록으로 바꾸고, 기본 포트·프록시·주소 여럿·SSL 환경 변수·SSL 컨텍스트를 짓는 스레드를 보는 시험을 더했다. 변이 표는 13개에서 22개가 됐다(PR 직전 리뷰를 반영하며 3개를 더해 25개).
- **고치며 새로 쓴 사실 문장(원문, PR 직전 리뷰가 겨눌 것).**
  - `httpx.AsyncClient`가 만들 때 인증서 묶음을 읽어 SSL 컨텍스트를 동기로 짓는데 이 기계에서 한 번에 0.3~1.1초 걸려 루프가 그동안 `asyncio.timeout`도 못 돌렸다는 문장(어댑터 독스트링을 줄여 적었다. 근거는 티켓 `## Comments`의 명령으로 5회 평균 1.107초와 0.322초)
  - 클라이언트에 `trust_env=False`를 주면 프록시만이 아니라 이 환경 변수도 꺼지므로 SSL 컨텍스트를 따로 지어 넘긴다는 문장(티켓 `## Comments`. 근거는 httpx 0.28.1의 `create_ssl_context` 코드를 읽은 것이고, 시험 `test_https의_인증서_묶음은_환경_변수_SSL_CERT_FILE을_읽는다`가 `tls_context`가 그 변수를 읽는 것을 본다. `trust_env=False`로 만든 기본 클라이언트가 그 변수를 읽지 않는 것은 재지 않았다)
  - Windows에서는 연결 거부도 한 번에 2.3~2.7초 걸린다는 문장(위 발견. 근거는 세 주소를 쳐 본 손으로 본 값)
  - 소켓을 닫는지는 변이로 잡지 못하고, 까닭은 httpx가 취소된 요청의 연결을 스스로 닫아 어느 변이도 닫기를 빼지 못하기 때문이라는 문장(변이 표 머리. 근거는 이 세션이 httpx 코드를 읽은 것이고 변이로 재지 않았다)
- **남긴 것과 이유.** 명세 축 7번(주소 여럿일 때 첫 주소가 멈추면 한도를 다 쓴다)은 티켓 `## Comments`에 한계로 적었다. 표준 축 2번(스레드 도우미 셋이 `server_path.py`와 같다)은 공용으로 뽑으면 이 티켓 밖의 커넥터를 건드려 남겼고 회고 후보다. 표준 축 10번 가운데 한 모듈에 HTTP 구성·데이터베이스 구성·스레드 도우미가 있는 것은 셋 모두 "닿아 본다" 한 이유로 바뀌어 남겼다. 실제 TLS 연결로 200을 받는 시험은 `cryptography`가 선언한 의존성이 아니어서 없다.
- **다시 돌린 명령.** `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run lint-imports`(2 kept), `uv run python tools/check_type_escapes.py`가 모두 통과했다. 변이는 `PYTHONUTF8=1 RAG_TEST_DATABASE_URL=… uv run python tools/mutate.py .scratch/diag-bundle/probes/reach_port_mutations.toml`로 22개를 돌려 21개가 한 번에 기대대로 빨강이었고, 18번(`http도 인증서 묶음을 읽는다`)은 부하에 따라 먼저 빨개지는 시험이 달라 표지가 어긋나 그 변이의 `tests`를 시험 하나로 좁혔다(17·19번도 같게). 17~19번과 시험 시간 때문에 바꾼 15·16번을 다시 돌려 모두 기대대로 빨강이었다. `uv run python tools/run_checks.py`는 모든 검사(test-db, check-notes, lint-imports, check-ticket, zizmor, check-instructions, check-type-escapes, pyright, pyright-linux, run-hooks, pytest)가 통과했다. pytest는 다른 세션이 기계를 쓰던 때라 1487초 걸렸다. 커밋이 부르는 pre-commit의 결과는 커밋 뒤에 적는다.

## PR 직전 리뷰

기준 `08591a0`, 커밋 둘(`fe17df7`, `13b55cb`), 작업 사본은 깨끗했다. CodeRabbit CLI 0.7.5가 `--base 08591a0`로 끝까지 돌아 `review_completed`를 냈다(좌석은 `Seat: not assigned`, Free 요금제였지만 리뷰는 정상 종료했다). 지적 셋이고 Critical은 없다. 내장 보안 리뷰(`security-review`)는 확신도 8 이상의 취약점이 없다고 했다. 보고의 지적과 판정이다.

1. **Minor. 설정 주소의 질의 값이 httpx의 INFO 로그 줄에 남을 수 있다**(CodeRabbit은 Major로 냈다). 판정: 남긴다. 사실이다. 어댑터는 요청의 사용자 정보만 지우고 경로와 질의는 요청에 필요해서 싣는다. 티켓 `## Comments`가 이미 한계로 적었다. 임베딩 서버, 리랭커, 관리자 주소에 질의 토큰을 두는 설치는 지금 없고 점검 주소는 설정 값이다. 질의에 비밀을 두지 않는다는 전제는 점검을 짓는 뒤 티켓(설정 주소를 읽는 쪽)이 받는다. 이 판정은 PR 봇 리뷰 뒤 뒤집혔다(아래 PR 봇 리뷰 절).
2. **Minor. 포트 0이 기본 포트로 바뀐다.** `parsed.port or default`가 `http://h:0/`의 포트 0을 80으로 읽어 둘째 단계는 80에 잇는데 셋째 단계 요청은 포트 0을 그대로 쓰고 결과의 `port`도 80이 된다(보고가 `httpx.URL('http://h:0/x').port`가 0인 것을 직접 확인했다). 데이터베이스 쪽도 같은 모양(`parsed.port or 5432`)이다. 판정: 고친다. 포트가 없는 때(`None`)만 기본값을 쓰고, 시험과 변이를 더한다.
3. **Minor. 주소의 질의 인자를 전부 libpq에 넘기므로 SQLAlchemy 전용 인자가 있으면 libpq가 `invalid connection option`으로 실패해 `rejected`로 분류될 수 있다.** 판정: 남긴다. 제품의 서버가 같은 주소의 질의 인자를 그대로 psycopg 접속에 넘기므로(보고도 설정이 실제로 그런 인자를 쓰는지는 확인하지 못했다고 적었다) 점검이 서버와 다른 접속 인자를 쓰지 않는 것이 맞다. 그런 설정이 생기면 서버 접속이 먼저 실패한다.

겨눈 다섯 항목(SSL 컨텍스트 주장, `trust_env=False` 주장, 질의 인자 순서, 늦게 끝난 스레드, `_Target`과 예외 범위)은 모두 이상이 없다고 했고, 보고는 `httpx` 0.28.1과 `psycopg` 3.3.8의 설치된 소스를 읽어 확인했다고 적었다.

- **PR 직전 리뷰를 반영한 고침.** 지적 2(포트 0)를 고쳤다. 어댑터에 `_port_or`(포트가 `None`일 때만 기본값)를 두고 HTTP와 데이터베이스의 포트 읽기 셋(`reach_http`, `reach_database`, `database_connection_arguments`)이 쓴다. 시험은 HTTP와 데이터베이스에 `test_주소에_적은_포트_0은_기본_포트로_바꾸지_않고_그대로_쓴다`를 하나씩 더했고, 변이 셋(23~25번)이 기대대로 빨강이었다. 지적 1과 3은 위 이유로 남겼다. 이 고침 뒤 다시 돌린 명령은 ruff 서식과 린트, pyright, 새 시험과 변이 23~25번이다. 전체 검사 러너는 커밋이 부르는 pre-commit이 돌렸다. 첫 시도는 pytest의 서버 시험 둘(`tests/server/test_dashboard_backup_closing.py`)이 `httpx.ReadTimeout`으로 빨개 커밋이 만들어지지 않았다(7585개 통과, 2개 실패). 이 변경은 서버를 건드리지 않았고 그 파일만 홀로 돌리면 3개가 통과했다(120초). 같은 커밋을 다시 시도하자 모든 검사가 통과해 커밋 53136a4가 만들어졌다. 이 부하 실패는 열린 대기열 항목 server-test-readtimeout-under-load에 5회차로 적었다. 그 뒤 origin/dev(PR 194)를 이 브랜치에 합쳤다. 충돌은 없었고 `uv run python tools/plan_table.py`로 `.scratch/plan.md`를 다시 만들어도 바뀐 것이 없었으며 `tests/test_plan_status.py`가 13개 모두 통과했다.

## PR 봇 리뷰(첫 회차)

PR 195의 마지막 푸시 `db30a42`에 CodeRabbit이 리뷰했고(요청 코멘트 뒤 `Review completed`) claude-review는 지적이 없다고 했다. 검사는 모두 통과했다. CodeRabbit의 인라인 지적은 넷(Critical 1, Major 1, Minor 2)이고 인라인이 아닌 참고가 하나 더 있었다. 판정이다.

1. **Critical. 요청 주소의 질의 토큰이 httpx의 INFO 로그에 실린다.** 판정: 고친다. PR 직전 리뷰에서 Minor로 보고 남긴 것과 같은 지적이다. 이번에는 시험으로 재 보았다. 막이 없을 때 로그에 `HTTP Request: GET http://127.0.0.1:<포트>/marker-path-9?token=marker-token-9` 줄이 남아 시험이 빨갰고, 제품의 로그 수준이 INFO라 기본 설정에서 실린다(`configure_logging`이 루트를 INFO로 둔다). 처음 쓴 시험은 한글 표지를 써서 헛돌았다(httpx가 주소를 퍼센트 인코딩해 남겨 한글 표지가 로그에 있어도 못 찾았다). ASCII 표지로 바꾸고서야 빨강이 됐다. 고침은 어댑터의 막 `_DropLogWhileProbing`이다. `httpx` 로거에 한 번 달고, 점검이 요청을 보내는 동안(`ContextVar`가 참)에 나온 줄만 버린다. 변이 26~28번이 본다.
2. **Major. psycopg가 접속 실패의 글을 DEBUG로 남겨 사용자 이름이 실린다.** 판정: 남긴다. 소스에 그 줄이 있는 것은 사실이다. 그러나 루트 로거를 DEBUG로 올려도 psycopg 로거의 수준이 WARNING이라 찍히지 않았고(손으로 봤다. 상세는 티켓 `## Comments`), 사용자 이름까지만 실리고 비밀번호는 글에 들지 않으며, 제품의 모든 psycopg 연결이 같은 줄을 남기므로 이 포트가 더한 길이 아니다. 헌법 원칙 V가 적은 것은 질문 내용, 연결 정보(비밀번호, 토큰), 원본 문서의 내용이다. 로깅 설정에서 한 번에 다룰 일이라 회고 후보로 올린다. 보고가 말한 대로 기존 시험(`test_사용자_이름과_비밀번호와_psycopg의_글은_돌려주지도_로그에_남기지도_않는다`)이 DEBUG에서도 통과한다.
3. **Minor. 시험의 `url.port` 단언이 포트 없는 시험 주소를 거부한다.** 판정: 고친다. 포트가 `None`일 때만 5432로 읽고 적은 포트는 0이어도 둔다.
4. **Minor. 가짜 이름 풀기가 `db.reach.test`를 고정된 `127.0.0.1`로 푼다.** 판정: 고친다. 시험 주소의 실제 호스트 주소로 푼다.
5. **참고(검증되지 않았다고 표시됐다). 주소 본문과 질의에 호스트를 둘 다 적으면 제품의 SQLAlchemy는 질의의 호스트를 쓴다.** 판정: 남긴다. 사실이다(`_psycopg_common.py`의 `opts.update(url.query)`를 코드로 읽었다). 그러나 흔치 않은 꼴이고 맞추려면 호스트와 포트를 읽는 규칙을 제품 엔진과 같게 다시 짜야 해 이 티켓의 범위를 넘는다. 티켓 `## Comments`에 한계로 적었다.

- **고치며 새로 쓴 사실 문장(원문).** 막이 점검이 요청을 보내는 동안에 같은 작업(task)에서 나온 httpx 로그 줄만 버리고 점검 밖의 httpx 호출은 그대로 둔다는 문장(어댑터 독스트링과 티켓. 시험 `test_점검이_아닌_httpx_요청_로그는_막지_않는다`가 본다). psycopg 로거의 수준이 WARNING이라 루트를 DEBUG로 올려도 접속 실패 줄이 찍히지 않았다는 문장(손으로 본 것이고 스크립트는 커밋하지 않았다).
- **다시 돌린 명령.** `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run lint-imports`, `uv run python tools/check_type_escapes.py`가 통과했고, 서비스 닿기 시험 세 파일 55개(도메인 6, HTTP 35, 데이터베이스 14)가 통과했다. 변이 표는 28개를 모두 돌렸고 7번만 어긋났다. 새 막이 사용자 정보가 든 httpx 로그 줄까지 거르므로 그 변이는 로그 단언이 아니라 요청 머리의 `Authorization` 단언에서 빨개졌고(여전히 빨강이다), 표지를 그 머리 값으로 바꿔 7번만 다시 돌려 기대대로 빨강이었다. 전체 검사 러너는 커밋이 부르는 pre-commit이 돌리고 그 결과는 커밋 뒤에 적는다.

## 남은 것

- psycopg가 접속 실패의 글을 DEBUG로 남기는 줄은 제품의 모든 접속이 같다. 운영자가 `psycopg` 로거만 따로 DEBUG로 올리면 사용자 이름이 로그에 실린다. 로깅 설정에서 한 번에 다룰 회고 후보다(PR 봇 리뷰 판정 2).
- 주소의 본문과 질의에 호스트를 둘 다 적은 데이터베이스 주소는 점검과 제품이 다른 서버를 가리킬 수 있다. 점검을 짓는 뒤 티켓이 설정의 데이터베이스 주소를 읽을 때 알아야 한다(PR 봇 리뷰 판정 5).

- Windows에서 `asyncio.run`의 기본 이벤트 루프(Proactor)로 데이터베이스 점검을 부르면 psycopg가 비동기 접속을 거부하고(`InterfaceError`), 어댑터는 그것을 `rejected`로 가른다. 서버가 아니라 관리 명령에서 부를 때 이 부품을 `asyncio.Runner(loop_factory=asyncio.SelectorEventLoop)` 안에서 돌려야 한다. 이 저장소의 관례가 그 꼴이다(손으로 봤고 스크립트는 커밋하지 않았다).
- 아직 이 부품을 부르는 점검은 없다(점검을 짓는 뒤 티켓이 받는다).
- 실제 TLS 연결 시험은 두지 않았다. `cryptography`가 선언한 의존성이 아니기 때문이다. `https` 경로는 요청 인자를 만드는 함수의 시험과 손으로 본 값으로 받쳤다.

## 회고

이 일지와 이 세션을 읽었다(`uv run python tools/sibling_overlap.py --journal`의 경로). 낸 후보는 아홉이고 승인 4, 기각 5, 넘김 0이다. 넘긴 것이 없어 사용자에게 묻지 않았다. 만료할 항목은 없었다(이 작업 사본의 `tools/queue_open_rows.py`는 세 항목을 냈지만 `git fetch origin` 뒤 `--ref origin/dev`로 돌리면 없음이어서, 이미 다른 PR이 닫았으므로 두 출력에 모두 든 항목이 없다). 이 PR은 기능 PR이라 승인한 넷은 모두 반영하지 않고 대기열에 둔다.

### 승인

1. 리뷰 지적을 재현 없이 보류했다가 PR 봇이 Critical로 다시 냈다. 사건은 PR 직전 리뷰가 짚은 httpx 로그의 질의 값이다. 이 세션이 지금 부르는 점검이 없다는 이유로 Minor로 남겼고, 봇의 첫 회차가 같은 자리를 Critical로 다시 냈다. 재 보니 제품의 로그 수준이 INFO라 줄이 실제로 남았다. 층은 지침이다(기계로 가를 수 없다). `code-review` 스킬 6단계 2에 같은 뜻의 문장이 있어 새 문장을 더하지 않고 두 리뷰 에이전트의 트리아지 기준에도 옮기는 처방이다. 찾기에 걸린 항목은 `triage-write-path-without-repro`(만료, 1회차), `triage-dismissed-crossing`(닫힘, 1회차), 열린 `triage-handoff-skips-finding-case`(2회차)이고 처방이 달라 새 항목 `triage-hold-without-repro`를 3회차로 썼다. 열린 항목과 서로 가리킨다.
2. CodeRabbit이 반영 커밋을 리뷰하지 않았다. 사건은 첫 회차의 Critical을 반영한 `de4ec50`에 `@coderabbitai review`를 남겼지만 24분 동안 답이 없던 것이다. 마지막으로 본 커밋은 `db30a42`이다. claude-review는 `de4ec50`에 지적이 없었다. 열린 `coderabbit-limit-leaves-reflect-commit-unreviewed`의 7회차로 센다(origin/dev를 합치기 전에는 6회차였고, 합칠 때 PR 193이 더한 6회차 뒤에 이어 7회차로 고쳤다. 회차 5 이상이라 chore 배치 조건은 이미 찼다).
3. 서버 시험의 `ReadTimeout`. 사건은 세 번째 커밋을 부른 pre-commit의 pytest에서 `tests/server/test_dashboard_backup_closing.py`의 시험 둘이 빨개 커밋이 만들어지지 않은 것이다(7585개 통과, 2개 실패). 그 파일만 홀로 돌리면 통과했고 같은 커밋을 다시 시도해 만들어졌다. 열린 `server-test-readtimeout-under-load`의 5회차로 센다. 같은 세션의 둘째 사건이 origin/dev를 합친 커밋에서 났다. 문서만 바뀐 병합 커밋의 pre-commit이 pytest 2714초 끝에 16개 실패와 1개 오류(7580개 통과)로 막았고, 실패는 `tests/server/`와 `tests/contract/`의 시험들이었다. 출력에서 사유를 읽은 것은 `httpx.ReadTimeout` 셋과 시간 단언 하나(`3.31 < 3.0`, `test_admin_source_folders.py`)이고 나머지는 사유를 읽지 않았다. 같은 세션의 반복이라 회차는 더하지 않고 항목 본문에만 적었다. 이 PC에서 다른 세션이 여럿 돌고 있었다. 여러 곳에서 나는 같은 결함이라 사례를 고치지 않고 종류 전체를 한 곳에서 고치는 처방이다.
4. 릴리스 정보 시험이 서버의 요청 로그 줄을 `--version` 출력으로 읽었다. 사건은 origin/dev를 합친 푸시(`bef51c6`)의 CI `python` 잡이다. `tests/server/test_admin_release.py::test_응답의_값과_차례가_version_명령의_출력과_같다`가 빨갰고(7594개 통과, 1개 실패), 실패 메시지의 첫 줄이 `rag_engine.server.http`의 `http_request` 로그(경로 `/api/v1/admin/release`)였다. 실패한 잡만 다시 돌리자 통과했다. 원인은 시험이 응답을 받은 뒤 `capsys.readouterr()`로 비우고 `main(["--version"])`을 도는데, 같은 프로세스의 서버가 요청 로그를 응답 뒤에 늦게 남기면 그 줄이 명령 출력 앞에 섞인다는 것으로 보인다. 이것은 실패 출력으로 읽은 추정이고 재현하지 않았다. 이 시험은 앞 티켓(02)이 만들었고 이 PR이 건드리지 않았다. 새 항목 `admin-release-test-log-line-race`를 1회차로 썼다. 고침(시험의 도우미를 명령이 찍은 줄만 읽게 한다)이라 사건 하나로 반영할 수 있지만, 이 PR의 티켓 범위 밖이어서 chore에 둔다.

### 기각

- 로그 줄을 걸러내는 시험이 한글 표지 때문에 헛돌았던 것. 막이 없을 때 시험이 빨개야 한다는 먼저 빨강 규칙이 그 자리에서 잡았고, 시험을 ASCII 표지로 바꿔 빨강을 본 뒤에야 고침을 썼다. 닫힌 `test-log-filter-vacuous`가 같은 부류를 다루고(승인 때 1회차, 지금은 만료) 이 세션에서는 막은 것이 규칙이라 회차를 더하지 않는다.
- 스레드 도우미 셋이 `adapters/connectors/server_path.py`와 같은 꼴인 것. 표준 축이 이미 냈고 이 티켓 밖의 커넥터를 건드리는 일이라 남겼다(위 셀프 리뷰 반영의 남긴 것). 사건이 아니라 중복 하나이고 공용으로 뽑는 일은 다른 설계 결정이다.
- psycopg가 접속 실패의 글을 DEBUG로 남겨 사용자 이름이 실릴 수 있는 것. 하네스를 고치는 일이 아니라 제품의 로깅 설정을 다루는 제품 후속이어서 위 남은 것에 적었다.
- Windows의 Proactor 이벤트 루프가 데이터베이스 점검을 `rejected`로 가르는 것. 이 저장소 관례가 막고 점검을 부르는 뒤 티켓이 받을 몫이라 위 남은 것에 적었다.
- 변이 7번의 표지가 새 막 때문에 어긋난 것. 변이 표를 전부 다시 돌리는 것으로 그 자리에서 잡았다.

## 다음

- **이 티켓(03)은 PR 195의 병합으로 닫힌다.** 병합한 뒤 `.scratch/plan.md`와 `git log origin/dev`로 나란히 돈 01(진단 묶음 폴더와 설정), 02(릴리스 정보 경로), 03의 병합 상태를 본다. 04는 01을, 05는 02·03·04를 기다린다(일지 `2026-12-14-1839-diag-bundle-tickets.md`의 "티켓" 절 표).
- **이 티켓이 05에 넘기는 것.** 05(묶음 생성과 데이터베이스 점검)는 이 부품 `ServiceReach`를 포트로 받아 부른다(05의 수용 기준 첫 항목). 두 가지를 알고 시작한다. 하나는 위 남은 것의 둘이다. 설정의 데이터베이스 주소를 읽을 때 본문과 질의에 호스트를 둘 다 적은 꼴은 제품 엔진과 읽는 곳이 다르고, 점검의 질의에 비밀이 든 주소는 어댑터의 막이 로그 줄을 걸러 주지만 주소 자체를 묶음에 싣지 않는 것은 05의 몫이다. 다른 하나는 관리 명령이 이 부품을 `asyncio.Runner(loop_factory=asyncio.SelectorEventLoop)` 안에서 돌려야 한다는 점이다(위 남은 것의 Windows 항목).
- **PR 봇.** CodeRabbit은 `de4ec50`과 그 뒤 푸시 `bef51c6`을 리뷰하지 않았다(마지막으로 본 커밋 `db30a42`). `@coderabbitai review`를 두 번(17:57Z, 20:12Z) 남겼고 두 번째 뒤 10분을 기다렸지만 답이 없었다. 검사 `CodeRabbit`은 `Review skipped: manual review required for this OSS repository`였다. claude-review는 `bef51c6`을 포함해 두 푸시 모두 지적이 없었다. 병합할 때 PR 댓글에 그 사실을 남긴다.
- **대기열.** 회고가 네 항목을 만들거나 키웠다(위 회고 절). 새 항목 `triage-hold-without-repro`는 3회차, `admin-release-test-log-line-race`는 1회차이고, `coderabbit-limit-leaves-reflect-commit-unreviewed`는 7회차, `server-test-readtimeout-under-load`는 5회차다. 넷 모두 하네스나 시험 묶음을 바꾸는 일이라 이 기능의 PR에 싣지 않고 chore 배치로 둔다(chore는 기능의 마지막 티켓 뒤에 연다).
