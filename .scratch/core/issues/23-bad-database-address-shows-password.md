# 23: 데이터베이스 주소의 모양이 틀려도 비밀번호가 오류 글에 보이지 않는다

**What to build:** 운영자가 `.env`의 `POSTGRES_PASSWORD`에 `@`를 넣으면 데이터베이스 주소가 깨진다. 지금은 그때 여러 명령이 오류 추적 글을 내고, 그 글에 비밀번호의 일부가 그대로 보인다. 이 티켓이 끝나면 어느 명령이든 어느 설정의 모양이 틀렸는지만 알리고, 비밀번호를 비롯한 주소의 값은 보이지 않는다. 지금 통하는 비밀번호는 그대로 통한다.

**Blocked by:** 없음

**Status:** ready-for-agent

**앞 티켓:** 없다. api-port-and-reader-token의 티켓을 나누는 세션의 셀프 리뷰에서 명세 갈래가 냈다(일지 `docs/journal/2026-12-28-2028-api-port-and-reader-token-tickets.md` "셀프 리뷰"의 P3과 "PR 직전 리뷰"). 그 기능이 만든 문제가 아니고, 지금 있는 명령에 있다.

**본 것(코드는 커밋 `97ca015e`. 명령은 가짜 비밀번호와 닿지 않는 데이터베이스 주소로 손으로 돌렸고, 스크립트는 커밋하지 않았다):**

비밀번호에 든 글자마다 달랐다. `DUMMY`가 보이면 비밀번호의 일부가 보인 것이다.

| 비밀번호 | 무엇이 보였나 |
|---|---|
| `pa@DUMMY` | `migrate`, `rotate-signing-key`, `bootstrap-token`의 오류 추적 글에 `DUMMY@<호스트>`가 보였다. `serve`와 백업 명령 둘은 닿지 못했다는 글만 냈다. `worker`는 60초 동안 아무 글 없이 끝나지 않아 멈췄다 |
| `pa@ss:DUMMY` | `diag create`를 뺀 일곱(`migrate`, `serve`, `worker`, `backup list`, `backup create`, `rotate-signing-key`, `bootstrap-token`)의 오류 추적 글에 `DUMMY@<호스트>:<번호>`가 보였다 |
| `pa/DUMMY`, `pa#DUMMY` | `worker`의 오류 추적 글에 앞 글자 `pa`가 보였다 |
| `pa?DUMMY` | `worker`의 "설정 오류" 글에 `DUMMY@<호스트>`가 보였다 |
| `pa:DUMMY`, `pa%DUMMY`, `pa%40DUMMY` | 주소를 바르게 읽었다(주소를 푸는 두 코드에 넣어 봤고 명령은 돌리지 않았다) |

- 주소를 푸는 코드는 두 갈래다. 데이터베이스에 붙는 코드는 모두 `async_database_url`(`src/rag_engine/adapters/postgres/migrate.py`)을 지나 SQLAlchemy가 풀고, 백업 도구를 부르는 `PgTools`(`src/rag_engine/adapters/pg_tools.py`)는 파이썬의 `urlsplit`이 푼다. 작업자는 뜰 때 `PgTools`를 만든다.
- 두 갈래가 주소를 다르게 읽는다. `@`가 든 비밀번호는 `urlsplit`이 바르게 읽고 SQLAlchemy가 틀리게 읽는다. `/`, `#`, `?`가 든 비밀번호는 거꾸로다. 그래서 `/`, `#`, `?`가 든 설치는 `migrate`와 서버가 지금 뜰 것으로 보이고(어림. 실제 데이터베이스에는 붙이지 않았다) 작업자만 뜨지 않는다.
- 배포용 `deploy/standalone/compose.yaml`은 `POSTGRES_PASSWORD`를 그대로 주소에 끼운다. `.env.example`과 설치 안내는 비밀번호를 16진수로 만들라고 하므로, 안내를 따른 설치에서는 나지 않는다.
- `migrate`와 서버와 작업자의 표준 오류는 컨테이너의 로그에 남는다. 원칙 V는 연결 정보를 로그에 남기지 않는다고 정했다.

- [ ] 고치기 전에 실패하는 시험을 먼저 쓴다(원칙 I). 비밀번호 `pa@DUMMY`, `pa@ss:DUMMY`, `pa/DUMMY`, `pa#DUMMY`, `pa?DUMMY`마다 위 표의 명령을 쳐, 표준 출력과 표준 오류에 비밀번호의 어느 조각도 없는지 본다.
- [ ] SQLAlchemy가 주소를 풀지 못하거나 푼 호스트에 `@`가 남으면 모양이 틀린 주소로 본다. 그때는 `RAG_DATABASE_URL`이라는 이름만 든 설정 오류로 끝나고 오류 추적 글을 내지 않는다. `urlsplit`으로 가르지 않는다. `@`만 든 비밀번호를 바르다고 읽고, 지금 서버가 뜨는 비밀번호를 틀렸다고 읽기 때문이다.
- [ ] 이 판정은 주소를 푸는 공통 자리에 둔다. 설정을 읽는 `load_settings`에 두지 않는다. `diag create`, `diag list`, `diag delete`도 그 함수를 지나므로, 거기서 막으면 주소가 틀린 설치에서 진단 묶음을 만들지 못한다. 이 셋이 틀린 주소에서도 지금처럼 도는지 시험한다.
- [ ] `serve`가 틀린 주소를 서명 키가 없다는 글로 알리지 않는지 본다. 서버를 띄우기 전의 확인이 설정 오류를 모두 서명 키의 글로 바꾸기 때문이다(`src/rag_engine/main.py`의 `_serve`).
- [ ] `/`, `#`, `?`가 든 비밀번호로 지금 뜨는 `migrate`와 서버를 막지 않는다. 작업자는 지금처럼 뜨지 않아도 되고, 비밀번호의 조각이 없는 설정 오류로 끝난다. 작업자도 뜨게 만드는 일은 이 티켓에 들지 않는다.
- [ ] `:`, `%`가 든 비밀번호와, 주소에 쓸 수 있게 바꾼 글자(`%40` 같은 것)가 든 비밀번호는 지금처럼 통한다.
- [ ] 검사 넷(테스트, 린트·서식, 타입 검사, 경계)이 초록이다.
