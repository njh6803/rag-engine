# read-cut-tests-count-connections-once: 읽기를 한도로 끊은 바로 뒤에 빌려 간 연결의 수를 한 번만 재는 시험이, 취소 요청 하나가 서버에서 처리되지 않으면 제품에 탈이 없어도 빨갛다

**상태:** 열림
**어디로:** `tests/adapters/test_postgres_service_addresses.py`, `tests/adapters/test_diag_database_read_connections.py`, `tests/adapters/test_source_snapshot_reader.py`, `tests/adapters/test_diag_activity_reader.py`(네 파일을 함께 고친다. 첫째, 빌려 간 연결의 수는 끊기 전의 수로 돌아올 때까지 기한을 두고 되풀이해 잰다. 기한은 psycopg가 취소한 뒤 스스로 기다리는 5초보다 넉넉히 길게 두고, 표를 잠근 시험은 잠금을 쥔 채로 재어 잠금이 풀려 읽기가 저절로 끝난 것과 섞이지 않게 한다. 둘째, 서버 접속의 수도 보는 두 파일은 그 단언도 고친다. `test_diag_database_read_connections.py`는 기다리는 기한을 3초에서 `pg_sleep`의 20초보다 길게 늘리고, `test_diag_activity_reader.py`는 서버 접속의 수만 잠금을 푼 뒤에 잰다)
**승인:** 자체 승인 2026-12-27, 1회차(고침이라 사건 하나로 반영한다), 일지 2026-12-24-1245-query-server-design.md, 2026-12-29-2010-26-uncompressed-qdrant-answers.md(2회차: PR 330), 2026-12-30-1306-13-index-job-writes-copy-first.md(3회차: PR 341), ADR 불필요

제품 코드와 시험을 고치지 않은 PR 265의 CI `python` 잡이 시험 하나로 실패했다(8874개 통과. 실패한 잡만 한 번 다시 돌리자 통과했다). 실패한 시험은 `test_postgres_service_addresses.py`의 `test_다른_접속이_표를_잠가_읽기가_막혀도_한도로_끊으면_쥔_연결이_돌아온다`이고 글은 `끊은 뒤에도 빌려 간 연결의 수: 1`이다.

**까닭.** 이 시험은 읽기를 여섯 번 끊는데, 그 실행의 PostgreSQL 서버 기록에는 이 시험의 취소가 다섯뿐이다. 넷째 기록까지는 0.305~0.307초 간격이고 다섯째 기록은 넷째보다 1.606초 뒤다. 이것은 다섯째 읽기의 한도 0.3초, `read_within_limit`이 정리를 기다리는 1초(`CANCEL_GRACE_SECONDS`), 여섯째 읽기의 한도 0.3초를 더한 값과 맞는다. 다섯째 취소를 서버가 처리하지 않아 그 읽기가 1초 안에 연결을 돌려주지 못했고, 시험은 여섯째를 끊은 바로 뒤에 한 번만 셌다고 읽었다. 엔진이 빌려 준 연결이 새는 것은 아니다. 설치된 psycopg 3.3.8의 `connection_async.py`의 `wait`는 취소한 질의가 끝나기를 5초까지 기다리고, 그래도 끝나지 않으면 연결을 닫는다(코드를 읽었다). 다만 서버의 접속은 하던 질의가 끝날 때까지 하나 남는다(아래 "처방을 돌려 본 것").

**재현.** 2026-12-27에 커밋하지 않은 스크립트로 손으로 봤다. `psycopg.AsyncConnection._try_cancel`을 다섯째 호출만 아무 일도 하지 않고 돌아오게 바꾸는 pytest 플러그인을 `-p`로 붙이면 그 시험이 같은 글로 실패하고, 붙이지 않으면 통과한다. 같은 바꿔치기를 하고 표의 잠금을 쥔 채 기다리면, 여섯째를 끊은 바로 뒤에 1이던 수가 3.73초 뒤에 0으로 돌아왔다. CI에서 서버가 그 취소를 왜 처리하지 않았는지는 확인하지 못했다. psycopg의 `cancel_safe` 독스트링도 취소를 보내는 데 성공한 것이 서버가 그 일을 취소한다는 보장은 아니라고 적는다.

**처방을 돌려 본 것.** 2026-12-27에 네 시험 파일을 저장소 밖의 사본에서 고쳐, 시험마다 취소를 골라 버리는 플러그인과 함께 손으로 돌렸다(커밋하지 않았다).
- 취소 하나를 버리고 첫째만 고치면 `test_postgres_service_addresses.py`와 `test_source_snapshot_reader.py`는 통과하고, 나머지 둘은 서버 접속의 수에서 실패했다. psycopg가 연결을 닫아도 서버는 하던 질의가 끝날 때까지 그 접속을 쥐고 있어서, 잠금이 풀리거나 `pg_sleep`이 끝나야 사라진다.
- 둘째까지 고치면 그 둘도 통과했다. 취소를 버리지 않으면 고친 시험이 기다리지 않고 바로 통과했다.
- 읽기를 취소하지 않게 바꾼 제품 코드에서는 첫째를 고친 네 파일이 모두 실패했다. `test_postgres_service_addresses.py`의 글은 `끊은 뒤에도 빌려 간 연결의 수: 6`이고, `test_diag_database_read_connections.py`는 걸린 시간의 단언에서 먼저 실패했다.
- 취소를 모두 버리면(취소가 아예 듣지 않는 경우) 둘 다 고친 뒤에는 `test_diag_database_read_connections.py`만 실패했다(걸린 시간의 단언). 나머지 셋은 통과했다.

**고칠 때 볼 것.** 첫 시험은 `.scratch/diag-bundle/probes/diag_service_mutations.toml`의 변이 "한도가 지나도 주소 읽기를 취소하지 않는다"를 잡는 시험이다. 고친 뒤에 변이 도구로 그 변이를 다시 돌린다(위에서는 사본의 제품 코드를 손으로 바꿔 봤다). 읽기를 취소한 뒤 정리를 기다리는지는 이 네 파일이 아니라 단위 시험 `tests/app/test_diag_database_read.py`가 보므로(`diag_migration_mutations.toml`의 변이 "취소한 읽기의 정리를 기다리지 않는다"가 그 시험을 부른다), 네 파일이 기다려 재게 되어도 그 확인은 남는다.

**닫아 둔 종류로 세지 않은 까닭.** 부하에서만 빨간 시간 시험의 종류(닫힌 항목 `token-expiry-test-load-margin`. 사용자가 2026-11-15에 다시 열지 않기로 했다)와는 기제가 다르다. 실패한 단언은 시간이 아니라 연결의 수이고, 취소 하나를 버리면 부하가 없어도 같은 글로 실패한다. CI에서 그 취소가 처리되지 않은 데에 부하가 끼었는지는 모른다. `test_diag_activity_reader.py`의 같은 시험이 `assert 1 == 2`로 실패한 적이 있는데(일지 2026-12-21-0730-group-kb-12-no-knowledge-base-status.md. 그 일지는 닫아 둔 종류로 셌다), 끊기 전에 센 서버 접속이 더 많았던 일이라 이 처방이 닿지 않는다.

2회차(PR 330): 제품 코드에서 Qdrant 어댑터만 고친 PR의 CI 실행 52632930336에서 `python` 잡이 같은 시험과 같은 글로 실패했다(10,255개 통과). 그 실행의 PostgreSQL 서버 기록에도 이 시험의 취소가 여섯이 아니라 다섯이다. 첫째와 둘째 기록의 간격이 1.987초이고 나머지는 0.304~0.308초다(잡 기록을 읽었다). 이번에는 둘째 취소가 처리되지 않은 것으로 어림한다. 같은 커밋을 로컬에서 돌린 전체 검사는 통과했다.
