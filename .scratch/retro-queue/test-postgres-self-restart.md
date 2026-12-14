# test-postgres-self-restart: 테스트용 PostgreSQL이 전체 pytest 도중 스스로 다시 떠, 그때 준비 단계에 있던 시험 여덟이 연결이 끊겨 오류가 나고 커밋이 만들어지지 않았다

**상태:** 만료 2026-12-15
**어디로:** `compose.test.yml`(건강 확인이 남기는 자식 프로세스를 postgres가 거두지 않게 한다. `init: true`를 두는 길과 건강 확인을 셸 없이 띄우는 길 가운데 어느 쪽인지는 chore가 먼저 재현해 보고 정한다)
**승인:** 자체 승인 2026-11-30, 1회차(고침이라 추가 기준 횟수를 보지 않고 반영한다. 커밋이 만들어지지 않았을 뿐 잃은 작업이 없어 손상이 아니다), 일지 2026-11-28-1233-admin-spec.md, ADR 불필요

admin 명세 PR의 둘째 커밋 시도에서 났다. pre-commit의 `pytest`가 `5988 passed, 8 errors`로 끝났고, 오류 여덟은 모두 시험의 준비 단계에서 난 `server closed the connection unexpectedly`였다. 컨테이너 `rag-engine-test-postgres-1`의 로그에는 02:27:43 UTC에 `untracked child process (PID 51530) exited with exit code 2`와 `terminating any other active server processes`가 있고, 3초 뒤에 다시 연결을 받았다. 컨테이너 자체는 다시 뜨지 않았다. 시험을 고치지 않고 다시 돌린 셋째 시도에서 여덟이 모두 통과했다.

원인은 재현하지 않은 어림이다. `compose.test.yml`의 건강 확인은 1초마다 셸로 `pg_isready`를 띄운다. 그 프로세스가 고아가 되어 컨테이너의 1번 프로세스인 postgres에 붙고, 부하에서 응답 없음(종료 코드 2)으로 끝나자 postgres가 모르는 자식이 비정상으로 끝난 것으로 보고 모든 연결을 끊었다고 본다. 같은 로그에 종료 코드 0인 같은 줄은 2026-11-24부터 여러 번 있고 종료 코드 2는 이번이 처음이다. chore는 고치기 전에 이 어림을 먼저 재현해 확인한다.

부하에서만 빨간 시간 시험(`load-`로 시작하는 항목들. 사용자가 닫아 둔 종류다)과는 기제가 다르다. 그쪽은 시험의 시간 단언이 부하에 밀리는 것이고, 이쪽은 데이터베이스가 연결을 모두 끊는 것이다. 검사를 나란히 돌릴 때 메모리가 모자라는 대기열 concurrent-checks-exhaust-memory와도 다른 일이다.
