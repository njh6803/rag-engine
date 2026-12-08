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

- 제품의 표 21개와 마이그레이션 판(`alembic_version`)을 `--no-owner`로 넣었을 때 명세가 견주는 여덟 가지(표 목록, 행 수 등)가 같은지. 이 실행은 표 하나만 넣었다. 복원 어댑터 티켓이 제품의 표로 다시 잰다.
- 권한(`GRANT`·`REVOKE`) 줄. 이 스크립트는 `OWNER TO` 줄만 센다. 명세는 `--no-acl`을 더하지 않고, 복원 어댑터 티켓의 다시 재기가 권한 줄로 실패하는지도 함께 본다.
