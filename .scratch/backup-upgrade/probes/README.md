# backup-upgrade 프로브

backup-upgrade의 설계 인터뷰(2026-12-05)에서 ADR 0028의 근거로 쓰려고 돌린 스크립트와 그 출력이다. 서버·작업자 이미지에 PostgreSQL의 백업 도구(`pg_dump`, `pg_restore`)를 넣는 방법을 고르는 데 필요한 값을 쟀다. 측정은 개발 PC의 Windows Docker Desktop에서 했고 리눅스 서버에서 한 것이 아니다. 실제 서버·작업자 이미지가 아니라 그 이미지의 `runtime` 단계에서 가상 환경만 뺀 작은 이미지로, 제품의 표가 아니라 프로브가 지은 표 둘로 쟀다. 결과의 줄 번호와 재지 않은 것은 프로브 폴더의 `README.md`에 있다.

| 프로브 | 무엇을 재는지 | 어디가 근거로 드는지 | 다시 돌 때 필요한 것 | 잰 버전 |
|---|---|---|---|---|
| `pg-client-in-image/run.py`, `Dockerfile`(출력 `pg-client-in-image/run_out.txt`) | 데이터베이스 이미지에서 파일을 옮겨 오는 방법과 바탕 이미지의 Debian 저장소에서 까는 방법으로 지은 이미지에서 `pg_dump`와 `pg_restore`의 버전, 빠진 라이브러리, 옮길 파일의 목록, 이미지가 느는 크기. 옮겨 온 이미지를 운영과 같은 조건(사용자 번호 10001, 읽기 전용 루트)으로 돌려 뜨고 되돌리는 왕복(같은 서버, 빈 새 서버). 저장소에서 깐 도구가 18 서버를 뜰 때의 메시지 | ADR 0028 "만드는 쪽과 도구"의 "도구는 데이터베이스 이미지에서 옮겨 온다", Considered Options의 "백업 도구를 바탕 이미지의 패키지 저장소에서 깐다", Consequences의 "명세가 재거나 정하는 것"(`public` 스키마의 주인과 권한). 기능 계획 `.scratch/backup-upgrade/plan.md`의 "이 기능의 설계가 정한 것" | Docker Engine. 바깥 네트워크는 두 바탕 이미지와 Dockerfile 문법 이미지를 받을 때, 그리고 Debian 저장소에서 패키지를 받을 때 쓴다. 호스트 포트는 열지 않는다. 명령은 `uv run python .scratch/backup-upgrade/probes/pg-client-in-image/run.py` | Docker 클라이언트와 엔진 29.9.2, 바탕 이미지 `python:3.12-slim@sha256:5e2bdb1b…fa5b`, 데이터베이스 이미지 `pgvector/pgvector:0.8.7-pg18-trixie@sha256:5895949d…bcd2`, PostgreSQL 18.6, pgvector 0.8.7, Debian 13.7(출력 5행, 11행, 14행이 버전과 digest 전체를 찍는다) |
