# cross-role-restore 프로브

backup-upgrade 명세(커밋 `a5c67ab`)는 "복원하는 서버의 역할이 같다"를 전제로 `pg_restore`에 주인 표시를 빼는 옵션을 주지 않았다. 그런데 업그레이드 시험은 릴리스가 만든 백업(데이터베이스 역할 `rag`)을 시험 데이터베이스(`compose.test.yml`과 CI의 역할 `rag_test`)에 복원한다. 명세 검토(2026-12-07, 티켓 단계)가 그 길이 되는지 보려고 임시 스크립트로 돌렸고, 티켓 단계 세션이 저장소로 옮겨 다시 돌렸다. 사용자는 이 결과를 보고 "주인 표시를 빼고 넣기"(`pg_restore --no-owner`)를 골랐다(일지 `docs/journal/2026-12-07-2220-backup-upgrade-tickets.md`).

같은 이미지로 컨테이너 둘(역할 `rag`, 역할 `rag_test`)을 띄우고, `rag` 쪽에서 표 하나(pgvector 칸 포함)를 뜬 덤프를 `rag_test` 쪽에 명세의 길(`public` 스키마를 지우고 다시 만드는 다섯 문장 + `pg_restore -f -`의 SQL을 `psql --single-transaction -v ON_ERROR_STOP=1`로)로 넣는다. (가) 옵션 없이, (나) `--no-owner`로 넣는다.

| 프로브 | 무엇을 재는지 | 어디가 근거로 드는지 | 다시 돌 때 필요한 것 | 잰 버전 |
|---|---|---|---|---|
| `run.py`(출력은 `run_out.txt`) | 위 (가)와 (나)에서 SQL의 `OWNER TO` 줄 수, `psql`의 종료 코드와 오류, 넣은 뒤 표의 행 수 | 명세 `.scratch/backup-upgrade/spec.md`의 "백업 파일"(뜨는 옵션), "복원"(넣는 옵션), "Testing Decisions"(업그레이드 시험) | Docker Engine, 데이터베이스 이미지를 받을 바깥 네트워크(처음 한 번). 컨테이너 둘을 띄우고 끝에 지운다. 호스트 포트는 열지 않는다 | Docker 클라이언트와 엔진의 판은 이 출력에 찍지 않았다(같은 PC에서 앞서 돈 `standalone-bundle`의 출력 6행은 29.9.2다), 이미지 `pgvector/pgvector:0.8.7-pg18-trixie@sha256:5895949d…bcd2`(출력 1행). 이 digest의 PostgreSQL 18.6과 pgvector 0.8.7은 `pg-tools-docker-exec`의 출력이 찍는다 |

## 다시 도는 법

```
uv run python .scratch/backup-upgrade/probes/cross-role-restore/run.py > .scratch/backup-upgrade/probes/cross-role-restore/run_out.txt
```

## 판정할 실행

`run_out.txt`는 2026-12-08에 저장소의 `run.py`로 돈 실행의 것이다(출력 파일이 마지막으로 고쳐진 때가 01:45:01Z인 것을 `ls -l --time-style=full-iso`로 손으로 봤다). 아래의 값은 모두 이 실행의 것이다. 스크립트와 출력에 남은 "명세 289~292행"은 커밋 `a5c67ab`의 명세다.

## 결과

- `rag_test` 쪽 클러스터에는 `rag`로 시작하는 역할이 `rag_test` 하나뿐이다(출력 5~9행).
- (가) 옵션 없이 만든 SQL에는 `ALTER TABLE public.probe_items OWNER TO rag;` 한 줄이 있고(출력 13행), `psql`이 `role "rag" does not exist`로 종료 코드 3을 내며 한 트랜잭션 전체가 되돌려져 표가 없다(출력 14~24행).
- (나) `--no-owner`로 만든 SQL에는 `OWNER TO` 줄이 없고(출력 26행), `psql`이 0으로 끝나며 표에 2행이 들어간다(출력 27~37행).

## 재지 않은 것

- 제품의 표(마이그레이션 판 `alembic_version`까지 21개)를 `--no-owner`로 넣었을 때 명세가 견주는 여덟 가지(표 목록, 행 수 등)가 같은지. 이 실행은 표 하나만 넣었다.
- 권한(`GRANT`·`REVOKE`) 줄. 이 스크립트는 `OWNER TO` 줄만 센다.

## 뒤에 시험으로 본 것(티켓 03의 구현)

위 둘은 프로브가 아니라 시험이 본다. 이 프로브의 출력이 아니므로 "쟀다"가 아니라 시험이 판정한다고 적는다. 데이터베이스를 뜨고 되돌리는 어댑터(`src/rag_engine/adapters/pg_tools.py`)의 시험이 마이그레이션을 마친 시험 데이터베이스(`alembic_version`까지 21개인 표에, 시험이 더 지은 표 하나를 더한 22개)를 `--no-owner`의 꼴로 되돌리고 명세의 여덟 항목을 견준다. 견주는 방식은 명세와 한 가지가 다르다. 일곱 항목은 그대로 견주고, 여덟째인 `\dn+ public`의 출력은 같은 정보(주인, 권한, 설명)를 `pg_namespace`에서 읽어 견준다. 글자 그대로의 `\dn+` 출력은 견주지 않는다. `uv run pytest tests/adapters/test_pg_tools_round_trip.py`가 이 PC에서 모두 통과한 것을 손으로 봤다.

- 빈 새 데이터베이스와 바뀐 같은 데이터베이스 둘 모두에서 확장, 표와 주인, 시퀀스, 색인의 정의, `public` 스키마의 주인과 권한과 설명, 표마다의 행 수와 내용, 구조만 뜬 덤프의 글이 처음과 같았다(`test_뜬_덤프로_빈_데이터베이스에_되돌리면_견준_항목이_처음과_같다`, `test_뜬_덤프로_바뀐_같은_데이터베이스에_되돌리면_처음과_같고_뒤에_만든_것은_사라진다`).
- 덤프를 `pg_restore --no-owner -f -`로 푼 SQL에 `OWNER TO` 줄과 `GRANT`·`REVOKE`로 시작하는 줄이 없었다(`test_푼_SQL에는_주인과_권한을_정하는_줄이_없다`). 권한 줄로 되돌리기가 실패하는 일은 이 시험 데이터베이스에서 없었고, 그래서 명세의 결정대로 `--no-acl`을 더하지 않았다.
- 이 시험은 뜨는 역할과 넣는 역할이 모두 `rag_test`인 한 서버에서 돌았다. 역할이 다른 서버에 제품의 표를 넣는 것은 이 시험이 보지 않았다. 그 일은 업그레이드 시험이 릴리스가 만든 덤프로 본다.
