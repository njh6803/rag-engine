# group-kb 프로브

group-kb(그룹과 지식베이스 관리)의 명세를 쓰며(2026-12-14) 근거로 쓰려고 돌린 스크립트와 그 출력이다. 프로브는 하나다. 측정은 개발 PC의 Windows Docker Desktop에서 했고 리눅스 서버에서 한 것이 아니다. 이 기능의 코드는 아직 없다. 그래서 재색인 시작, 벡터 색인을 만들고 지우는 일, 조각을 묶음으로 지우는 일만 제품의 코드를 불러 쟀고, 지식베이스에서 그룹을 빼는 일과 지식베이스를 삭제하는 일은 명세가 정하려는 차례를 SQL로 옮겨 쟀다. 결과의 줄 번호, 데이터의 구성, 알아 둘 것, 재지 않은 것은 프로브 폴더의 `README.md`에 있다.

| 프로브 | 무엇을 재는지 | 어디가 근거로 드는지 | 다시 돌 때 필요한 것 | 잰 버전 |
|---|---|---|---|---|
| `bulk-removal/run.py`(출력 `bulk-removal/run_out.txt`) | 실제 스키마에 문서와 조각을 규모 셋(조각 2만, 10만, 20만 개)으로 넣고 일곱 가지가 걸리는 시간을 잰다. 조각이 없는 새 색인 판의 벡터 색인 만들기, 지금의 재색인 시작, 빈 그룹 삭제, 지식베이스에서 그룹 하나를 요청 한 번(작업 단위 하나)으로 빼기, 지식베이스를 요청 한 번으로 삭제하기, 그때 벡터 색인을 지운 뒤 커밋하기 전에 다른 접속이 조각 표를 읽을 수 있는지, 벡터 색인을 작업 단위 밖에서 지우고 조각을 1,000개씩 묶어 지우기다 | 명세 `.scratch/group-kb/spec.md`의 "지식베이스의 생성과 수정", "지식베이스에 그룹을 넣고 빼기", "지식베이스 삭제", "맞추기 작업", Out of Scope의 재색인 시작 항목, ADR 0029 이력 2026-12-14, `.scratch/release-0-1/plan.md`의 "group-kb 명세가 넘긴 것" | Docker Engine, 이미지 `pgvector/pgvector:0.8.7-pg18-trixie`, 이 저장소의 `uv` 환경, 호스트 포트 하나(기본 55441. 127.0.0.1에만 연다). 그 이미지가 로컬에 있으면 바깥 네트워크를 쓰지 않는다. 없으면 `docker run`이 내려받는다. 컨테이너 `rag-groupkb-probe-<무작위 8자>`와 익명 볼륨을 만들고 끝나면 그 둘만 지운다. 명령은 `uv run python .scratch/group-kb/probes/bulk-removal/run.py` | Docker 클라이언트와 엔진 29.9.2(출력 3행), 이미지 id `sha256:51dcadca…0d0c`(출력 4행), 저장소 커밋 `c8019d57…fad1ac`(출력 6행), 스키마의 판 0007(출력 7행), PostgreSQL 18.6(출력 8행) |

`bulk-removal`은 이 세션이 짓고 돌렸다. 명세와 ADR이 근거로 드는 값은 이 세션이 출력 파일을 열어 줄 번호와 함께 확인했다.

티켓 14(2026-12-23)가 PR 리뷰의 지적을 확인하며 프로브 하나를 더했다. 위의 설명(코드가 아직 없다)은 `bulk-removal`의 것이다.

| 프로브 | 무엇을 재는지 | 어디가 근거로 드는지 | 다시 돌 때 필요한 것 | 잰 버전 |
|---|---|---|---|---|
| `embedding_model_swap/probe_test.py`(출력 `embedding_model_swap/run_out.txt`) | 문서를 색인한 뒤 임베딩 모델을 바꾸고 재색인하면 어떻게 끝나는지, 그 뒤 청킹 크기를 바꾸고 한 번 더 재색인하면 어떻게 끝나는지를 잰다. 임베딩 서버는 `TeiStub`이고, `migrate`가 지식베이스의 모델을 새 값으로 적는 일은 SQL로 흉내 냈다. 대기 시간은 시험의 시계를 옮겨 센 값이고 실제로 기다린 것이 아니다 | 설치 안내 18절, 티켓 14 | 테스트 PostgreSQL(`RAG_TEST_DATABASE_URL`). 파일을 `tests/app/test_zz_probe_model_swap.py`로 복사해 `uv run pytest tests/app/test_zz_probe_model_swap.py -n 0 -s`로 돌리고 지운다 | 저장소 커밋 `8ab3d2d2`, PostgreSQL 18(이미지 `pgvector/pgvector:0.8.7-pg18-trixie`), 개발 PC의 Windows |
