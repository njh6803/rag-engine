# 23: 데이터베이스 주소의 모양이 틀려도 비밀번호가 오류 글에 보이지 않는다

**What to build:** 운영자가 `.env`의 `POSTGRES_PASSWORD`에 `@`와 `:` 같은 글자를 넣으면 데이터베이스 주소가 깨진다. 지금은 그때 명령이 오류 추적 글을 내고, 그 끝줄에 비밀번호의 일부가 그대로 보인다. 이 티켓이 끝나면 어느 명령이든 어느 설정의 모양이 틀렸는지만 알리고, 비밀번호를 비롯한 주소의 값은 보이지 않는다.

**Blocked by:** 없음

**Status:** ready-for-agent

**앞 티켓:** 없다. api-port-and-reader-token의 티켓을 나누는 세션의 셀프 리뷰에서 명세 갈래가 냈다(일지 `docs/journal/2026-12-28-2028-api-port-and-reader-token-tickets.md` "셀프 리뷰"의 P3). 그 기능이 만든 문제가 아니고, 지금 있는 명령에 모두 있다.

**본 것(커밋 `97ca015e`에서 가짜 비밀번호로 명령을 손으로 돌렸다. 스크립트는 커밋하지 않았다):**

1. 비밀번호가 `pa@ss:DUMMYPART`이면 `migrate`, `serve`, `worker`, `backup list`, `backup create`, `rotate-signing-key`, `bootstrap-token`이 모두 종료 코드 1로 끝나고, 표준 오류의 끝줄이 `ValueError: invalid literal for int() with base 10: 'DUMMYPART@127.0.0.1:1'`이었다. `diag create`는 이 글자를 내지 않았다.
2. 비밀번호가 `pa/DUMMYPART`이면 `worker`의 끝줄이 `ValueError: Port could not be cast to integer value as 'pa'`였다. `/` 앞의 글자가 보인다. 다른 명령에는 `/` 뒤의 글자가 보이지 않았고, 앞의 글자가 보이는지는 세지 않았다.
3. 배포용 `deploy/standalone/compose.yaml`은 `POSTGRES_PASSWORD`를 그대로 주소에 끼운다(코드를 읽었다). `.env.example`과 설치 안내는 비밀번호를 16진수로 만들라고 하므로, 안내를 따른 설치에서는 나지 않는다.
4. `migrate`와 서버와 작업자의 표준 오류는 컨테이너의 로그에 남는다. 원칙 V는 연결 정보를 로그에 남기지 않는다고 정했다.

설정을 읽는 `load_settings`(`src/rag_engine/adapters/settings.py`)는 다른 설정의 값이 틀리면 칸의 이름과 오류의 종류만 알린다. 데이터베이스 주소는 글자이기만 하면 받아들이므로 여기서 걸리지 않고, 뒤에서 주소를 푸는 코드가 값을 실은 예외를 낸다(코드를 읽었다).

- [ ] 고치기 전에 실패하는 시험을 먼저 쓴다(원칙 I). 위 1과 2의 비밀번호로 명령을 쳐, 표준 출력과 표준 오류에 비밀번호의 어느 조각도 없고 오류 추적 글도 없는지 본다.
- [ ] 주소의 모양이 틀리면 설정을 읽는 자리에서 `RAG_DATABASE_URL`이라는 이름만 든 설정 오류로 끝난다. 명령마다 따로 막지 않는다.
- [ ] 주소에 쓸 수 있게 바꾼 글자(`%40` 같은 것)가 든 비밀번호는 지금처럼 통한다. 지금 통하던 주소가 막히지 않는지 본다.
- [ ] 진단 묶음을 만드는 `diag create`는 지금처럼 돈다. 이 명령은 주소가 틀린 설치에서도 묶음을 만들어야 하기 때문이다.
- [ ] 검사 넷(테스트, 린트·서식, 타입 검사, 경계)이 초록이다.
