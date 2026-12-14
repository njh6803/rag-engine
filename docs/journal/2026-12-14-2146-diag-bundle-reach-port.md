# diag-bundle 03: 다른 서비스에 닿아 보는 포트와 어댑터, 닿지 못한 까닭의 갈래 여섯 · 2026-12-14

`diag-bundle` 티켓 15개를 나눈 세션이 `next-session`으로 낸 지시문으로 연 세션의 기록이다(Sonnet 5.5 / high). 시작 프롬프트는 `/implement .scratch/diag-bundle/issues/03-reach-port.md`이고, 브랜치는 `feature/03-reach-port`, 작업은 워크트리 `03-reach-port`에서 했다. 나란히 여는 세 티켓 가운데 셋째다. 준비, 한 일, 발견, 남은 것을 차례로 두고, 리뷰 뒤의 절은 일이 일어난 차례대로 덧붙인다.

## 준비

- 주 체크아웃(dev)에서 브랜치를 따지 않고 `EnterWorktree`(name `03-reach-port`)로 들어갔다. 도구가 딴 브랜치 `worktree-03-reach-port`의 `HEAD`가 `origin/dev`와 같은 `08591a0`이어서 `git branch -m feature/03-reach-port`로 이름만 바꿨다. 지시문대로 `tidy-checkouts`는 돌지 않았다(묶음의 첫 세션이 돈다).
- `uv sync`를 쳤다. 세션 제목을 브랜치 이름으로 바꿨다.
- 티켓은 `ready-for-agent`에서 `in-progress`로 바꿨다.

## 한 일

- 도메인 `domain/service_reach.py`: 닿지 못한 까닭의 갈래 여섯(`UnreachableReason`), 결과 값(`ReachResult`: 갈래, 호스트, 포트, 상태 코드), 한도 상수 5.0초. 포트 `ServiceReach`는 `domain/ports.py`에 두 메서드(`reach_http`, `reach_database`)로 뒀고, 한도는 키워드 인자다.
- 어댑터 `adapters/service_reach.py`의 `SocketServiceReach`. 한도는 `asyncio.timeout`으로 이름 풀기까지 바깥에서 건다. 이름 풀기는 호출마다 새로 띄운 daemon 스레드에서 돌고, 늦게 끝난 결과는 버린다. 셋째 단계는 푼 주소로 잇는다(HTTP는 호스트를 바꾸고 `Host`와 TLS 서버 이름은 원래 이름, 데이터베이스는 `hostaddr`).
- 시험: `tests/domain/test_service_reach.py` 5개, `tests/adapters/test_service_reach.py` 25개(로컬 소켓과 가짜 이름 풀기), `tests/adapters/test_service_reach_database.py` 12개(테스트 PostgreSQL). 로컬 서버와 가짜 이름 풀기는 `tests/support/local_services.py`로 뺐다.
- 변이 표 `.scratch/diag-bundle/probes/reach_port_mutations.toml`의 13개가 모두 기대대로 빨강이었다.

## 발견

- httpx 비동기 클라이언트는 요청마다 이름을 기본 스레드 풀에서 다시 푼다. 푼 주소로 이으면 풀지 않는다. `https`는 확장 `sni_hostname`으로 원래 이름 검증이 된다. 손으로 본 값과 막는 법은 티켓의 `## Comments`에 적었다. 명세로 되돌릴 것은 없다.
- httpx는 요청마다 주소 전체(사용자 이름과 비밀번호 포함)를 INFO 로그로 남긴다. 시험이 잡았고, 요청에 주소의 사용자 정보를 싣지 않게 고쳤다. 경로와 질의는 httpx 로그에 남을 수 있다.
- `ruff --fix`가 `except Exception as error:` 뒤 람다가 쓰던 `error`의 `as error`를 지웠다. 람다는 `except`가 끝난 뒤에 돌아 이름이 사라지므로 `failure = error`로 따로 잡았다.
- 시험 안에서 `type: ignore`를 쓰려다 원칙 II가 막는 것을 알고 `setattr`로 바꿨다.

## 남은 것

- 아직 이 부품을 부르는 점검은 없다(점검을 짓는 뒤 티켓이 받는다).
- 실제 TLS 연결 시험은 두지 않았다. `cryptography`가 선언한 의존성이 아니기 때문이다. `https` 경로는 요청 인자를 만드는 함수의 시험과 손으로 본 값으로 받쳤다.
