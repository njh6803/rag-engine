# 전체 계획

규약(기능 하나에 디렉터리 하나, 프론티어, 계약 티켓, 상태 전이)은 `docs/agents/issue-tracker.md`의 전체 계획 절이 원천이다. 순서와 범위의 근거는 킥오프 입력 `.scratch/kickoff-input.md`(rag-engine 계획 제안, 2026-11-06)의 6절과 `docs/journal/`에 있다. 첫 슬라이스의 범위는 아래 목표 배치 뒤에 있다.

아래 기능 표와 프론티어는 도구가 기능 계획에서 만든다. 기능 계획 `.scratch/<slug>/plan.md`나 이 파일(`.scratch/plan-head.md`)을 고치고 `uv run python tools/plan_table.py`를 돈다. 기능의 상태는 손으로 적지 않고 기능 계획의 `끝` 줄과 티켓의 `Status:`에서 정해진다.

## 순서

core 다음은 release-image와 search-eval이다. 릴리스 번호를 고정한 이미지가 있어야 클라이언트가 실제 서버로 시험할 수 있기 때문이다. 이 차례를 정할 때는 공개 시연을 동기화와 관리자 페이지보다 먼저 열려는 까닭도 있었다. 2026-12-23에 공개 시연이 0.1 뒤로 가서 그 까닭은 없어졌지만(ADR 0020 이력 2026-12-23), search-eval, release-image, source-sync, admin이 이미 끝나 차례는 바뀌지 않는다. source-sync는 release-image 뒤에 서고, 뒤에 오는 행은 release-image가 정한 버전 태그와 단독 compose의 규칙으로 자기 몫(source-sync는 원천 폴더의 볼륨, admin은 관리자 페이지의 이미지)을 더한다. backup-upgrade와 diag-bundle은 원천 설정과 동기화 기록을 다루므로 source-sync 뒤에 선다. diag-bundle은 admin이 짓는 검색에 걸린 시간의 표도 읽으므로 admin 뒤에도 선다(ADR 0024). backup-upgrade도 관리자 페이지에 백업 화면을 더하므로 admin 뒤에 선다(ADR 0028).

release-image가 끝난 뒤로는 main이 움직일 때 지난 릴리스 뒤로 제품 변경이 있으면 CI가 릴리스를 내고, 정식 릴리스 0.1.0 전에는 출시 후보(`0.1.0-rc.N`)만 난다(ADR 0020). 첫 정식 릴리스는 release-0-1이 사용자의 승인을 받아 낸다. release-0-1이 서버에서 확인하고 내는 일은 release-image와 admin, group-kb, eval-screen, backup-upgrade, diag-bundle, qdrant-search, api-port-and-reader-token이 모두 끝나야 시작하고, 슬라이스 3의 기능은 release-0-1을 기다린다. 다만 release-0-1에는 이 기능들을 기다리지 않고 먼저 할 수 있는 티켓이 있다(연동 형식을 고치는 것, 작은 문제 셋, 백업 시험, 절차 문서). 프론티어의 표는 막는 기능이 모두 끝난 기능만 적어 이 티켓들이 나오지 않으므로 `.scratch/release-0-1/plan.md`에서 본다. 0.1.0에 실리는 것이 슬라이스 2까지와 맞게 하기 위해서다. group-kb(그룹과 지식베이스 관리)와 eval-screen(검색 평가 화면)은 admin 설계가 admin에서 갈라 낸 기능이고, admin, group-kb, eval-screen의 차례로 선다(ADR 0024). qdrant-search(검색을 Qdrant로 옮기는 기능. ADR 0046)는 2026-12-24에 더했고, 지식베이스를 여럿 두고 지우는 코드 위에 짓는 것이라 group-kb 뒤에 선다. api-port-and-reader-token(프로그램이 부르는 포트의 번호와 여는 주소를 설정으로 받고, 검색만 할 수 있는 토큰을 만드는 관리 명령을 더하는 기능. ADR 0014와 0020의 이력 2026-12-28)은 2026-12-28에 더했다. 다른 제품과 한 기계에 함께 띄우는 배포가 이 둘을 기다린다. qdrant-search도 기다리는 곳이 있다. agent-os의 제품 0.1(기한 2027-01-29)이 qdrant-search가 끝난 뒤에 나온 출시 후보를 담는다(`.scratch/qdrant-search/plan.md`의 "이 기능을 기다리는 곳").

데이터 조회(조직의 데이터베이스에 읽기 전용으로 물어 표의 값을 그대로 돌려주는 일)의 기능 셋은 2026-12-24에 더했다(ADR 0047, 0048, 0049). query-server(시스템 관리자가 미리 적어 둔 조회를 MCP 조회 도구로 여는 기능)는 연결을 짓는 db-source와 요청자를 짓는 doc-permission 뒤에 서고, text-to-sql(클라이언트의 모델이 쓴 조회문을 받아 실행하는 기능)은 query-server 뒤에 선다. system-lookup(사내 시스템 조회의 본보기 서버)은 조회 주소와 연결에 기대지 않아 release-0-1만 기다린다. 셋 다 슬라이스 3이다.

맡을 기능을 아직 정하지 않은 일이 하나 있다. 이미지에 든 오픈소스의 라이선스 글을 모아 싣는 일이고, 0.1.0 뒤에 한다(`.scratch/release-0-1/spec.md`의 Out of Scope).

이정표는 `docs/PRD.md`의 성공의 정의가 원천이다. 0.1(2027-03 초 무렵)은 슬라이스 2까지이고 release-0-1이 정식 릴리스로 낸다. 공개 시연은 0.1을 낸 뒤에 정식 릴리스로 열고, 날짜도 그 뒤에 정한다. 공개 시연은 0.1의 조건이 아니고, 이 저장소에 공개 시연만을 위해 짓는 기능은 없다. 1.0(2027년 상반기, 어림)은 슬라이스 3까지다.

core부터 테스트는 Docker로 띄운 PostgreSQL(pgvector)이 있어야 돌고 없으면 실패하므로(`docs/constitution/tech.md` 테스트 칸), 검사 러너가 테스트 DB를 띄우는 변경은 core의 첫 티켓(core 01)이고 나머지 core 티켓은 그 티켓 뒤에 선다(설계 일지는 하네스 티켓으로 적었지만 2026-11-10 티켓 세션에서 사용자가 core 01로 골랐다. core 명세 Further Notes). 러너가 pytest를 always_run으로 돌리므로 그 변경 뒤에는 코드나 설정을 바꾸는 커밋(하네스 chore 포함)에 테스트 PostgreSQL과 Qdrant가 필요하다. 스테이징한 파일이 전부 문서인 커밋은 러너가 pytest를 데이터베이스를 쓰지 않는 시험 여섯으로 좁히고 서버를 띄우지 않는다(하네스 티켓 `docs-only-commit-narrow-pytest`와 `docs-only-six-state-tests`). 러너가 Docker로 띄우거나 `RAG_TEST_DATABASE_URL`과 `RAG_TEST_QDRANT_URL`이 이미 닿는 서버를 가리켜야 하므로, 둘 다 없는 클라우드 세션은 코드나 설정을 바꾸는 커밋을 할 수 없다. 이 분기는 core 01이 next-session 결정표 아래의 Docker 갈래로 더했다.

## 하네스 기능

하네스 기능의 기능 계획은 `**슬라이스:**` 줄이 없어 아래 표와 프론티어에 들지 않는다(`docs/agents/issue-tracker.md`의 전체 계획 절). 그래서 열린 하네스 기능을 여기 적고, 그 기능의 마지막 티켓을 닫는 커밋이 지운다. 티켓의 상태는 그 기능 폴더의 `issues/`에서 본다.

- 열린 하네스 기능이 없다.

## 목표 배치

슬라이스가 끝날 때마다 채워진다. 골격은 킥오프 7단계가 헌법(`docs/constitution/tech.md`)대로 세웠고, 현재 트리는 `README.md`다. 아래에서 슬라이스 표시가 없는 줄은 킥오프 골격에 이미 있다. 정하지 않은 배치는 그것을 정할 설계 인터뷰를 적는다.

```
src/rag_engine/
  main.py                  관리 명령(argparse). serve → server. core 가 worker, migrate, bootstrap-token, ingest <경로> 를 더한다(ADR 0007·0011·0014). admin 03 이 create-system-admin, rotate-signing-key 를 더한다(ADR 0025)
  server/                  create_app() 하나가 FastAPI 앱을 조립한다(app.py). /health, REST(/api/v1/admin, /api/v1/ingest, ADR 0015), MCP 하위 앱(/mcp, ADR 0005). 조립만 하고 유스케이스는 app 에. MCP 출력 모델과 format_version(tool_models.py), 수집 API 모델(ingest_models.py), Problem Details(problems.py)는 core 02 가 둔다
  worker/                  슬라이스 1. 작업자 조립. 작업 대기열에서 작업을 꺼내 수집 파이프라인을 돈다(ADR 0009). server 와 독립 형제다
  adapters/                슬라이스 1. PostgreSQL(SQLAlchemy·alembic·pgvector·Kiwi), TEI, 파서, 커넥터, 작업 대기열, 파일 저장소(ADR 0006·0010·0011·0013). 표 정의와 alembic 첫 버전은 adapters/postgres 에 core 02 가 둔다
  app/                     슬라이스 1. 유스케이스(수집, 동기화, 검색, 재색인, 삭제, 토큰). 포트만 부른다
  domain/                  슬라이스 1. 엔티티, 포트 Protocol, 예외와 오류 코드, 파서 인터페이스(ADR 0007·0008·0012). core 02 가 계약을 둔다. 층의 경계는 import-linter 계약
tests/contract/            MCP 계약 시험. core 가 검색 도구의 형식(format_version, ADR 0015)과 쓰기 도구 없음을 더한다(원칙 VII, ADR 0001)
compose.eval.yml           슬라이스 2. 검색 평가 전용 PostgreSQL(데이터베이스 이름 rag_eval)과 Qdrant, 임베딩 TEI(--max-batch-tokens 4096). 머리 주석이 평가 전용 환경 변수 여섯의 값을 적는다(search-eval 03)
compose.test.yml           슬라이스 1. 테스트 PostgreSQL(pgvector/pgvector:0.8.7-pg18-trixie, 운영과 같은 버전)과 Qdrant(v1.20.0, 단독 compose와 같은 digest). 검사 러너가 없으면 띄운다(core 01)
evals/public-docs/         슬라이스 2. 검색 평가의 공공 문서 묶음. 문서 파일 폴더 `documents/`, 문서 목록 `documents.json`, 머리 `eval-set.json`, 구성 `config.json`(search-eval 09). 기대 근거 `evidence.jsonl`, 질의 목록 `queries-human.jsonl`과 `queries-keyword.jsonl`, 추론 기록 `records/`(search-eval 10)
tools/search_eval.py       슬라이스 2. 검색 평가 도구의 명령줄 입구(search-eval 02). 인자 해석과 조립만 하고 묶음의 읽기·쓰기는 adapters, 값과 판정은 domain·app 에 둔다. search-eval 03이 `index`와 `validate --indexed`를, 04가 `run --through fused`를 더했고, 나머지 하위 명령은 05 이후가 더한다
deploy/images/             이미지 짓기. Dockerfile 하나와 bake 설정(`docker-bake.hcl`)으로 서버와 작업자 둘을, `admin.Dockerfile`로 관리자 페이지 하나를 짓는다(ADR 0007, 0026, release-image 01, admin 21). 슬라이스 2의 release-image 가 버전 태그, 단독 compose(프록시, 서버, 작업자, PostgreSQL, Qdrant, 임베딩 TEI. 리랭커 TEI는 켜는 설치의 프로필, ADR 0010 이력 2026-11-17. 프록시와 밖으로 여는 포트는 ADR 0020), SBOM과 CVE 스캔을 더한다
web/                       슬라이스 2. 관리자 페이지의 pnpm 워크스페이스(Next). 관리자 페이지 앱 하나와 agent-os에서 복사한 화면 부품 패키지 하나를 두고 파이썬과 루트를 나눈다(ADR 0026, tech.md). 안에 `apps/admin`(관리자 페이지 앱, `@rag-engine/admin`)과 `packages/ui`(복사한 화면 부품, `@rag-engine/ui`)가 있다. admin 의 web 뼈대 티켓이 세웠고, 앱 안의 폴더 배치는 admin 명세와 뒤 티켓이 정한다
```

첫 슬라이스: 표본 문서 폴더를 관리 API로 수집하면 서버가 PDF, DOCX, HWPX를 파싱, 청킹, 임베딩해 색인을 만들고, MCP 클라이언트가 같은 서버의 `/mcp`(Streamable HTTP)로 접속해 검색 도구를 부르면 근거 위치와 갱신일이 붙은 조각을 받는다. MCP 도구 목록에는 쓰기 도구가 없고, 수집 중에도 검색이 응답한다. 첫 슬라이스가 끝나기 전에는 만들지 않는 것: 원천과 동기화(커넥터 플러그인, 주기 실행, 정리 작업), 관리자 페이지, 이미지와 단독 compose, 스캔본 OCR과 HWP 5.0 바이너리, 문서 권한으로 거르는 검색(칸은 처음부터 두고 채우기만 한다), 답 생성.
