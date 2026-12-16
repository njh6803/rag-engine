# database-read-cancel 프로브

diag-bundle 티켓 06(`.scratch/diag-bundle/issues/06-migration-check-and-database-read-limit.md`)의 다섯째 체크박스("한도로 끊은 읽기가 쥐고 있던 연결은 돌려주거나 닫는다")의 판정을 받치려고 2026-12-16에 돌린 스크립트와 출력이다. 답이 늦는 읽기(`select pg_sleep(8)`)를 태스크로 돌리고 1초 뒤에 취소했을 때(회차 취소)와, 취소하지 않고 버려두었을 때(회차 버림)를 세 번씩 되풀이해, 엔진 풀이 빌려 준 연결의 수와 데이터베이스에서 그 질의를 돌리는 접속의 수를 잰다. 연결은 제품의 엔진 생성 함수(`rag_engine.adapters.postgres.engine.create_engine`)로 연다. 이 판정으로 데이터베이스 쪽의 한도(`statement_timeout`)는 걸지 않고 취소로 가기로 했다.

## 다시 도는 법

```powershell
$env:RAG_TEST_DATABASE_URL = "postgresql://rag_test:rag_test@127.0.0.1:55432/rag_test"
uv run python -I -X utf8 .scratch/diag-bundle/probes/database-read-cancel/run.py
```

테스트 PostgreSQL이 떠 있어야 한다(`docker compose -f compose.test.yml up -d --wait`). 바깥 네트워크는 쓰지 않는다. 15초쯤 걸린다(취소 세 회차와 버림 세 회차에 7초쯤, 버려둔 읽기가 끝나기를 기다리는 데 8초쯤이다. 서브에이전트가 돌린 두 번은 16초와 15초였다).

## 잰 버전

파이썬 3.12.10, SQLAlchemy 2.1.8, psycopg 3.3.8(출력 1행). Windows 10에서 돌렸다.

## 결과(출력 줄 번호)

- 취소한 읽기는 0.00~0.02초에 돌아왔고, 돌아온 뒤 빌려 간 연결은 0, 질의를 돌리는 접속은 0이었다(출력 2~4행).
- 취소하지 않고 버려둔 읽기는 빌려 간 연결과 질의를 돌리는 접속이 1, 2, 3으로 쌓였다(출력 5~7행).

## 재지 않은 것

- 읽기가 취소에 응하지 않고 버티는 경우. 제품의 `read_within_limit`은 정리를 기다리는 시간을 1초로 제한하고 그 뒤에는 버려두므로, 이 경우는 단위 시험이 가짜 읽기로 본다.
- 리눅스 서버. 개발 PC에서만 쟀다.
