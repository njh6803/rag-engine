# httpx-resolve 프로브

diag-bundle 티켓 03(`.scratch/diag-bundle/issues/03-reach-port.md`)의 여섯째 체크박스("HTTP 단계의 요청도 이름을 다시 푸는지 본다")의 판정을 받치려고 2026-12-14에 돌린 스크립트와 출력이다. 닿아 보는 어댑터가 쓰는 비동기 HTTP 클라이언트(httpx)가 호스트 이름을 다시 푸는지, 푼 주소로 이으면 다시 풀지 않는지, `https`에서 TLS 서버 이름(SNI)과 인증서 검증을 원래 이름으로 할 수 있는지를 잰다. 제품의 코드는 부르지 않고 httpx만 쓴다.

## 다시 도는 법

```powershell
uv run python -I -X utf8 .scratch/diag-bundle/probes/httpx-resolve/run.py
```

로컬 소켓만 쓴다. 바깥 네트워크와 Docker는 필요 없다. 1초 안에 끝난다. 일회용 인증서를 만들려고 `cryptography`를 쓰는데 이 저장소가 선언한 의존성이 아니라 다른 의존성이 끌고 온 것이라 `uv sync` 뒤에 들어 있다. 제품 코드와 시험은 이 패키지를 쓰지 않는다.

## 잰 버전

Windows 10, 파이썬 3.12.10, httpx 0.28.1(출력 9행). 저장소 커밋 `fe17df7`의 작업 사본에서 돌렸다.

## 결과(출력 줄 번호)

- 이름 `localhost`로 보낸 요청은 `socket.getaddrinfo`를 한 번 불렀고 부른 스레드의 이름은 `asyncio_0`이다(출력 2행). 이벤트 루프의 기본 스레드 풀이다. 그래서 이름을 첫 단계에서 풀어도 HTTP 클라이언트가 이름을 다시 풀면 `asyncio.Runner`가 그 일을 기다린다.
- 푼 주소 `127.0.0.1`로 보내고 `Host` 머리만 `localhost:<포트>`로 준 요청은 `getaddrinfo`를 부르지 않았다(출력 4행).
- `https`에서 푼 주소로 이을 때 확장 `sni_hostname`을 원래 이름(`svc.reach.test`)으로 주면 200이고, 주지 않으면 `httpx.ConnectError`다(출력 6~7행). 서버가 본 SNI는 `svc.reach.test`와 `None` 둘이다(출력 8행).

## 재지 않은 것

- 어댑터를 거친 요청은 재지 않았다. 어댑터는 시험(`tests/adapters/test_service_reach.py`)이 본다. 시험 `test_이름을_푼_주소로_잇고_요청_머리의_Host는_원래_이름으로_둔다`가 푼 주소로 이어 `Host`를 원래 이름으로 두는 것을, 요청 인자를 만드는 함수 `request_parts`의 시험이 `https`의 `sni_hostname`을 본다.
- 제품 어댑터의 `https` 요청이 실제 TLS 연결로 200을 받는지는 어느 시험도 재지 않는다(`cryptography`가 선언한 의존성이 아니기 때문이다).
- Linux와 Docker 안의 파이썬은 재지 않았다.
