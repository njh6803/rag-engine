# rag-engine

MCP를 쓰는 어떤 클라이언트에서도 쓸 수 있는 설치형 문서 검색 서버(지식베이스)다. 여러 원천에서 문서를 수집하고 색인해서, 근거 위치와 갱신일이 붙은 검색 결과를 MCP 읽기 도구로 돌려준다. 답을 생성하지는 않는다. 제품 의도와 성공의 정의는 [docs/PRD.md](docs/PRD.md)에 있다.

HTTP 서버가 `/health`(인증 밖), 토큰으로 닫힌 MCP 끝점(`/mcp`, 읽기 도구 `list_knowledge_bases`·`search`·`get_document`), 토큰 관리 API, 수집 API를 연다. 서버에 올려 쓰는 운영자는 릴리스의 배포 파일 묶음(`rag-engine-<번호>.tar.gz`)을 풀고 그 안의 설치 안내([deploy/standalone/README.md](deploy/standalone/README.md))를 따른다. 묶음을 풀기부터 첫 토큰, 문서 넣기, MCP 검색, 폐쇄망 설치, 업그레이드까지 거기 있다. 기능의 순서와 범위는 [.scratch/plan.md](.scratch/plan.md)에 있다.

이 저장소의 권리는 만든 사람(GitHub 계정 njh6803)에게 있고, 쓰려면 허락을 받아야 한다. 자세한 것은 [LICENSE](LICENSE)에 있다.

## 릴리스 번호

이 서버의 릴리스 번호는 semver다(`pyproject.toml`의 `version`). 첫 릴리스 0.1 전에는 `0.0.0`이다. 헌법의 버전은 따로이고 [docs/constitution/README.md](docs/constitution/README.md)에 있다.

## 개발

```bash
uv sync
uv run pre-commit install
pnpm -C web install              # 처음 한 번. Node 24 와 pnpm 11 이 필요하다(pnpm 은 `corepack enable pnpm` 으로 켠다)
pnpm -C web run fetch:pdfjs      # 처음 한 번. 문서 화면의 원본 탭이 쓰는 PDF 뷰어(pdf.js)를 받아 푼다. 버전과 sha256 이 고정돼 있고 푼 파일은 커밋하지 않는다
```

아래 둘은 끝나지 않고 계속 도는 서버이므로 터미널을 나눠 하나씩 친다.

```bash
uv run rag-engine serve          # http://127.0.0.1:8000/health, MCP 는 http://127.0.0.1:8000/mcp (토큰 필요)
pnpm -C web --filter @rag-engine/admin dev   # 관리자 페이지 http://127.0.0.1:3000 (http://localhost:3000 도 된다)
```

`serve`는 환경 변수 `RAG_DATABASE_URL`, `RAG_DATA_DIR`, `RAG_BACKUP_DIR`, `RAG_ALLOWED_HOSTS`, `RAG_QDRANT_URL`, `RAG_QDRANT_API_KEY` 여섯이 없으면 종료 코드 1로 끝난다(`.env`에 적어도 된다). `RAG_QDRANT_URL`이 `http` 주소면 키와 검색 벡터가 암호화되지 않은 채 네트워크를 지난다. `RAG_BACKUP_DIR`이 가리키는 폴더는 미리 만들어 쓸 수 있게 해 둔다(없거나 쓸 수 없으면 `serve`와 `worker`가 종료 코드 1로 끝난다. `migrate`는 만들지도 보지도 않는다). 처음에는 `rag-engine migrate`로 스키마를 올리고 `rag-engine bootstrap-token`으로 첫 admin 토큰을 받는다. 검색만 할 수 있는 읽기 토큰은 `rag-engine create-reader-token <이름>`으로 만들고, 같은 이름의 것을 바꾸려면 `--replace`를 붙인다(표준 출력은 토큰 한 줄이다). 관리자 페이지에 로그인할 첫 계정은 `rag-engine create-system-admin <이름>`으로 만들고(비밀번호는 터미널에서 두 번 묻고, 이미 있으면 같은 이름에 한해 비밀번호를 다시 정한다), 로그인 증표의 서명 키를 바꾸려면 `rag-engine rotate-signing-key`를 쓴다. 서버 없이 파일이나 폴더를 넣으려면 `rag-engine ingest <경로> [--group 그룹의 UUID] [--wait] [--timeout 초]`를 쓴다(`--wait`는 색인이 끝나고 검색 사본에 반영될 때까지 기다리며, 작업자와 Qdrant가 따로 떠 있어야 끝난다).

관리자 페이지(`web/apps/admin`)는 `/api/` 아래로 온 요청을 서버로 그대로 넘긴다(중계). 넘기는 서버 주소는 환경 변수 `RAG_SERVER_URL`(기본 `http://127.0.0.1:8000`)이고, 앱을 지을 때 정해지므로(`next build`) 주소를 바꾸려면 다시 짓는다. 개발 서버(`dev`)는 빌드가 없어 띄울 때 준 값을 쓴다. 화면 코드의 검사(만든 API 코드가 계약 파일 `openapi.json`과 같은지, 린트, 서식, 타입 검사, 단위 시험, tsconfig 검사)는 `pnpm -C web verify` 하나로 돈다.

검증 명령은 `CLAUDE.md`의 검증 명령 칸이 원천이다. 테스트는 Docker로 띄운 PostgreSQL과 Qdrant(`compose.test.yml`)가 필요하다. 커밋 훅의 검사 러너(`uv run python tools/run_checks.py`)가 없으면 띄우고, 손으로 `uv run pytest`를 칠 때는 먼저 띄운다.

```bash
docker compose -f compose.test.yml up -d --wait
```

```bash
RAG_TEST_DATABASE_URL=postgresql://rag_test:rag_test@127.0.0.1:55432/rag_test \
RAG_TEST_QDRANT_URL=http://127.0.0.1:56333 RAG_TEST_QDRANT_API_KEY=rag-test-qdrant-key uv run pytest
```

PowerShell에서는 이렇게 친다.

```powershell
$env:RAG_TEST_DATABASE_URL = "postgresql://rag_test:rag_test@127.0.0.1:55432/rag_test"
$env:RAG_TEST_QDRANT_URL = "http://127.0.0.1:56333"
$env:RAG_TEST_QDRANT_API_KEY = "rag-test-qdrant-key"
uv run pytest
```

컨테이너 이미지(개발자가 이미지를 짓고 한 컨테이너를 띄워 보는 명령이다. 운영자가 서버 한 대에 PostgreSQL, Qdrant, 임베딩 서버, 프록시와 함께 올리는 법은 배포 파일 묶음의 [설치 안내](deploy/standalone/README.md)에 있다):

```bash
VERSION=0.0.1-rc.1 TAG=dev NAMESPACE=local \
  docker buildx bake -f deploy/images/docker-bake.hcl --load
docker run --rm -p 8000:8000 \
  -e RAG_DATABASE_URL=postgresql://사용자:비밀번호@호스트:5432/rag \
  -e RAG_DATA_DIR=/data -e RAG_BACKUP_DIR=/backups -e RAG_ALLOWED_HOSTS=localhost \
  -e RAG_QDRANT_URL=http://호스트:6333 -e RAG_QDRANT_API_KEY=비밀키 local/rag-engine-server:dev
docker run --rm local/rag-engine-server:dev rag-engine --version
```

서버와 작업자 이미지는 대상 플랫폼이 `linux/amd64`일 때만 짓는다. 백업 도구의 라이브러리를 `/usr/lib/x86_64-linux-gnu/`의 고정 경로에서 복사하므로 대상이 arm64이면 복사 단계에서 실패한다. arm64가 기본인 호스트에서는 `--set "*.platform=linux/amd64"`를 줘서 짓는다.

`bake`가 서버 이미지(`rag-engine-server`)와 작업자 이미지(`rag-engine-worker`)와 관리자 페이지 이미지(`rag-engine-admin`)를 한 번에 짓는다. 서버와 작업자 이미지는 내용물이 같고 시작 명령만 다르다. 관리자 페이지 이미지는 Node를 바탕으로 `admin.Dockerfile`이 따로 짓는다. `VERSION`은 이미지에 들어가는 릴리스 번호이고 `X.Y.Z`나 `X.Y.Z-rc.N` 꼴이어야 한다.

## 트리

```
src/rag_engine/
  main.py      관리 명령(argparse). `rag-engine serve` 가 HTTP 서버를 띄우고 `rag-engine worker` 가 수집 작업자를 띄우며 `rag-engine migrate` 가 스키마를 올려 기본 레코드를 보장하며 `rag-engine bootstrap-token` 이 첫 admin 토큰을 내며 `rag-engine create-reader-token` 이 검색만 할 수 있는 토큰을 만들거나 바꾸며 `rag-engine create-system-admin` 이 시스템 관리자 계정을 만들거나 비밀번호를 다시 정하며 `rag-engine rotate-signing-key` 가 로그인 증표의 서명 키를 바꾸며 `rag-engine ingest` 가 파일이나 폴더를 서버 없이 수집하며 `rag-engine --version` 이 릴리스 번호와 계약 버전을 설정 없이 찍는다
  server/      FastAPI 앱(app.py)과 출력 모델. /health 와 MCP Streamable HTTP(/mcp)를 한 앱이 연다(ADR 0005). 요청 판정은 auth.py(인증 미들웨어. 토큰 요청과 쿠키 요청, 요청 출처 검사)와 permissions.py(경로마다 필요한 권한 표), 로그인, 갱신, 비밀번호 정하기와 바꾸기 경로는 auth_api.py, 계정 관리 경로는 account_api.py, 쿠키는 login_cookies.py, 서명 키를 메모리에 쥐고 10초마다 다시 읽는 일은 signing_key_cache.py, 판정한 요청자를 scope에 두고 읽는 일은 principal.py, 앱이 뜰 때 만들고 내릴 때 닫는 로그인 부품은 login_runtime.py가 맡는다.
               MCP 출력 모델(tool_models.py), 수집 API 모델(ingest_models.py), Problem Details(problems.py, problem_response.py),
               요청 문맥 미들웨어(request_context.py: 요청 ID, 로그), 인증 미들웨어(auth.py), 토큰 관리 API(token_api.py), 수집 API(ingest_api.py), 수집·관리 API 경로의 버전(api_version.py), 작업·문서 조회 API(admin_api.py)와 그 응답 모델(admin_models.py)
  worker/      작업자. assembly.py(조립과 상시 작업자 `run_worker`), processing.py(작업 하나의 처리와 작업 담당 기록 연장, `run_once`), service.py(`LISTEN`·폴링·동시 처리로 도는 `serve`), signals.py(종료 신호)
  adapters/    포트의 구현. settings.py(설정 객체), log_format.py(JSON Lines·text 로그 포매터), index_elements.py(색인 버전 요소), release_number.py(설치된 패키지의 릴리스 번호), blob_store.py(로컬 폴더 원본 저장소), backup_folder_check.py(백업 폴더가 있고 쓸 수 있는지 보는 확인), tei.py(임베딩 서버 어댑터), kiwi.py(키워드 토큰과 문장 분리), chunking.py(구조 우선 청킹), utf8_offsets.py(바이트 오프셋 변환), postgres/ 에 표 정의(tables.py), alembic 버전(migrations/. 0001 첫 버전, 0002 작업 표의 진행 중 작업 색인, 0003 지식베이스의 최소 점수, 0004 원천과 동기화의 스키마, 0006 운영자 계정과 로그인의 표, 0007 백업 예약의 표와 백업 작업 종류), password_hasher.py(Argon2id 비밀번호 해시), threaded_password_hasher.py(해시 전용 스레드 넷), login_token_codec.py(PyJWT 짧은 로그인 증표), postgres/operator_store.py(운영자 계정, 서명 키, 로그인 기록 저장), connectors/ 에 커넥터 레지스트리(registry.py. entry point 그룹 `rag_engine.connectors`)와 서버 경로 커넥터(server_path.py. 부모 폴더 `RAG_SOURCES_DIR` 아래 하위 폴더 하나를 읽는다), 작업 단위와 Catalog·DocumentStore·JobQueue·VectorIndex·TokenStore 어댑터, migrate 와 bootstrap-token 의 조립(bootstrap.py), ingest 명령의 조립(ingest_command.py), 평가 세트 묶음의 경로 판정(bundle_paths.py)·읽기(eval_set_reader.py)·파일 판정(eval_bundle_files.py)·`validate` 조립(eval_validate.py), 평가 전용 환경과 설정 객체(eval_environment.py), 평가 데이터베이스 판정(eval_database.py), `index` 조립(eval_index.py), 묶음의 내용 해시(eval_bundle_hash.py), `run` 조립(eval_run.py), `run`과 `inspect`가 함께 지나는 준비와 조립(eval_assembly.py), `inspect` 조립(eval_inspect.py), 판정 파일의 읽기·쓰기(eval_judgments_file.py), 판정기의 설정(judge_settings.py)과 Claude 판정기(claude_judge.py), `judge` 조립(eval_judge.py)
  app/         유스케이스. default_records.py(migrate 의 기본 레코드 보장), signing_key.py(로그인 증표의 서명 키 보장과 교체, 저장된 키를 읽는 `stored_signing_key_reader`), login.py(로그인, 갱신, 로그아웃, 첫 계정 확인), accounts.py(계정 목록, 만들기, 비밀번호 링크 만들기, 비활성으로 바꾸기와 되돌리기, 잠금 풀기), passwords.py(링크로 비밀번호 정하기, 내 비밀번호 바꾸기), system_admin.py(시스템 관리자 계정 만들기와 비밀번호 다시 정하기), tokens.py(토큰 발급·인증·폐기), ingest.py(수집: 원본 저장, 문서 행과 작업 넣기), admin_queries.py(작업·문서 조회), await_documents.py(`ingest --wait`의 기다림), document_outcome.py(문서의 색인 실패 판정), check_eval_set.py(평가 세트 묶음의 목록 판정), check_eval_database.py(평가 데이터베이스의 소속과 현재 버전의 요소 판정), check_indexed_documents.py(`validate --indexed`의 색인 판정), eval_passages.py(글귀의 본문 판정), eval_metrics.py(적중 판정과 지표), eval_run.py(단계별 순위. 빠른 실행은 합친 뒤까지, 전체 실행은 리랭크 뒤까지), eval_score_distribution.py(리랭크 점수의 분포), eval_judgments.py(판정할 쌍 고르기, 판정, `llm` 숫자), eval_report.py(보고서의 칸과 표), eval_stages.py(평가 단계), eval_misses.py(놓친 질의의 탈락 지점과 낱말 겹침), eval_breakdown.py(유형 표지와 필터 질의의 지표, 놓친 질의의 수), eval_inspect.py(`inspect`의 값과 글), eval_copy.py(`index` 끝의 검색 사본 새로 채우기와 평가 전의 다 채웠는지 판정)
  domain/      엔티티, 포트 Protocol, 예외와 오류 코드, 파서 인터페이스, 커넥터 인터페이스(connectors.py), 색인에 넣는 글을 짓는 함수(index_text.py), 형식 판정(media_types.py), 평가 세트 묶음의 값(eval_set.py), 운영자 계정의 값과 이름·비밀번호 규칙(operators.py). 서드파티는 uuid6만 쓴다(금지 목록은 pyproject.toml의 import-linter 계약)
typings/       서드파티 타입 스텁. kiwipiepy에 py.typed가 없어 쓰는 면만 적었다(ADR 0006)
tests/
  contract/    MCP 계약 시험. 공식 SDK 클라이언트로 HTTP 접속해 도구 목록을 본다
  domain/      도메인 값 객체, 오류 코드, 파서·커넥터 인터페이스, 형식 판정의 시험
  server/      출력 모델, Problem Details, 인증, 토큰 관리 API, 수집 API, 요청 ID와 로그, MCP 연결 방식 설정의 시험. 실제 uvicorn 서버에 HTTP로 접속한다
  adapters/    설정, 색인 버전 요소, 작업 단위와 Catalog·DocumentStore·JobQueue·VectorIndex 어댑터, 로컬 원본 저장소, alembic 첫 버전이 만드는 색인 형식, TEI 어댑터, Kiwi 키워드, 구조 우선 청킹, 오프셋 변환의 시험. 일부는 테스트 PostgreSQL이 필요하다
  app/         유스케이스(토큰 발급·인증·폐기, 수집의 동시 수집과 원본 정리)의 시험. 테스트 PostgreSQL이 필요하다
  support/     시험이 끼우는 부품. TEI 스텁 서버(tei_stub.py)와 글자 수로 세는 가짜 토큰 세기(token_meters.py), 레지스트리 시험이 entry point로 가리키는 가짜 커넥터(fake_connectors.py)
  records.py   시험이 쓰는 문서 행 공장 `make_document`와 원천·그룹 심기 `seed_source_and_group`
  conftest.py  테스트 PostgreSQL의 템플릿 데이터베이스(기본 레코드가 든 복제본 `seeded_database_url`), 스키마만 올린 빈 데이터베이스의 엔진 `engine`, 설정 객체 공장 `make_settings`,
               실제 uvicorn 서버를 띄우는 `run_server`와 `server`, 서버 로그를 읽는 `log_capture`
  harness.py   시험이 함께 쓰는 값 객체(`RunningServer`, `LogCapture`)와 보조 함수. 시험은 `conftest`를 직접 import하지 않고 여기서 가져온다
  tools/       하네스 도구의 시험과 검색 평가 도구(`validate`, `index`)의 시험. `index`의 시험은 테스트 PostgreSQL과 Qdrant가 필요하다
  standalone/  단독 compose 시험. 묶음의 compose를 Docker로 실제로 띄워 본다(느리고 Docker와 모델 폴더가 필요하고 호스트의 443, 8443, 9443이 비어 있어야 한다. 모델 폴더의 경로는 환경 변수로 준다. 브라우저 시험이 브라우저로 관리 포트를 밟으므로 Node 24와 pnpm과 Playwright의 Chromium도 필요하다)
deploy/images/ 검색 서버와 작업자와 관리자 페이지의 이미지. Dockerfile 하나(단계 `server`, `worker`)와 관리자 페이지의 `admin.Dockerfile`과 각각의 무시 파일, 셋을 한 번에 짓는 bake 설정(docker-bake.hcl)
deploy/standalone/ 배포 파일 묶음의 원천. 단독 compose(compose.yaml. 프록시, 서버, 작업자, 관리자 페이지, PostgreSQL, Qdrant, 임베딩 서버), 프록시 설정(proxy/. API 포트와 관리 포트 리스너), 환경 변수 틀(.env.example), 인증서와 모델 폴더의 설명(tls/README.txt, models/README.txt), 운영자의 설치 안내(README.md), 맨 위 `LICENSE`의 사본(LICENSE)
web/           관리자 페이지의 pnpm 워크스페이스(ADR 0026). `apps/admin`이 Next 앱(`@rag-engine/admin`)이고 `packages/ui`가 agent-os에서 복사한 화면 부품(`@rag-engine/ui`, 출처는 `COPIED_FROM.md`)이다. 검사는 `pnpm -C web verify`
compose.test.yml  테스트용 PostgreSQL(pgvector, 운영과 같은 이미지 버전)과 Qdrant. 검사 러너가 없으면 띄운다
compose.eval.yml  검색 평가 전용 PostgreSQL(데이터베이스 이름 rag_eval), Qdrant, 임베딩 TEI. 머리 주석이 평가 전용 환경 변수 여섯과 `judge`의 판정기 설정 셋의 값을 적는다
evals/         검색 평가 재료. `public-docs/`가 공공 문서 묶음(문서 파일 `documents/`, 문서 목록 `documents.json`, 머리 `eval-set.json`, 구성 `config.json`, 기대 근거 `evidence.jsonl`, 질의 목록 `queries-human.jsonl`과 `queries-keyword.jsonl`, 임베딩과 리랭크 점수의 기록 `records/`)이다. 문서마다 출처와 이용 조건을 목록에 적는다
tools/         훅, 검사, 검사 러너, 검색 평가 도구(search_eval.py. `validate`가 묶음의 형식과 목록을 보고 `--indexed`가 색인 상태와 글귀를 보며, `index`가 묶음을 평가 전용 데이터베이스에 색인하고 검색 사본을 새로 채우며, `run --through fused`가 벡터만·키워드만·합친 뒤 세 단계의 지표를, `run --through rerank`가 리랭크 뒤 단계와 리랭크 점수의 분포까지 더해 `report.json`과 `report.md`로 쓰고, 보고서는 놓친 질의의 탈락 지점과 낱말 겹침, 유형 표지와 필터 질의의 지표, 사람 판정의 수도 싣는다. `judge`가 마지막 단계의 상위 10개 조각을 Claude로 판정해 `judgments.jsonl`에 쌓고 `run`이 그 파일로 보고서의 `llm` 숫자를 센다. `inspect`가 질의 하나의 글과 단계별 상위 조각을 표준 출력에 찍고, `index`와 `run`과 `inspect`와 `judge`는 `--config <파일>`로 다른 구성을 받는다. `index`와 `run`의 `--records read|write|off`가 모델이 계산한 임베딩과 리랭크 점수를 묶음의 `records/`에 저장해 다시 쓴다. `compare --gate fast|full`이 보고서를 묶음의 기준 보고서와 견줘 하락폭을 넘거나 견줄 수 없으면 실패한다). 규약은 .claude/rules/tools.md
docs/          헌법, ADR, PRD, 에이전트 문서, 일지
.scratch/      로컬 마크다운 이슈 트래커(기능 계획, 티켓, 회고 대기열)
```

아직 없는 것은 [.scratch/plan.md](.scratch/plan.md)의 목표 배치에 있다. 그 글의 원천은 손 파일 `.scratch/plan-head.md`다.

## 원천 표

사실 하나에 원천 하나. 다른 문서는 이 원천을 가리키기만 하고 요약하지 않는다. 두 곳이 다르면 원천이 맞고 나머지가 버그다.

| 사실 | 원천 | 비고 |
|---|---|---|
| 원칙과 거버넌스 | `docs/constitution/principles.md` | `CLAUDE.md`가 임포트 |
| 스택과 의존성의 결정 | `docs/constitution/tech.md` | 구현은 `pyproject.toml`과 `deploy/images/Dockerfile`. 둘이 다르면 구현을 맞추거나 ADR |
| 검증·운영 규약 | `docs/constitution/operations.md` | 검증 명령은 `CLAUDE.md`, 실행은 `.pre-commit-config.yaml`(커밋마다 도는 검사는 그것이 부르는 `tools/run_checks.py`의 `CHECKS`)과 `.github/workflows/ci.yml`. 명령이 바뀌면 넷 다. 워크플로 감사의 설정은 `.github/zizmor.yml` |
| 제품 의도와 성공의 정의 | `docs/PRD.md` | |
| 용어 | `GLOSSARY.md` | 피할 말 포함. 첫 용어가 정해질 때 생긴다 |
| 결정과 이유 | `docs/adr/`, 색인 `docs/adr/README.md` | 헌법과 rules는 번호로 인용만 |
| 판단 기준(리뷰) | `CODING_STANDARDS.md` | 더할지는 retro 스킬 4단계가 판정 |
| 리뷰 파이프라인(누가 언제 무엇을) | `docs/constitution/operations.md` | 봇 설정은 `.coderabbit.yaml`과 `.github/workflows/claude-code-review.yml`. 기준은 CODING_STANDARDS |
| 디렉터리별 규칙 | `.claude/rules/*.md` | 해당 파일을 Read 도구로 열 때만 실림 |
| 지침의 로드 시점 표 | `CLAUDE.md` 교정 루프 절 | |
| 훅과 검사의 등록 | `.claude/settings.json`, `.pre-commit-config.yaml` | 훅·검사의 규약은 `.claude/rules/tools.md` |
| 현재 구조 | 코드 | 이 README의 트리는 안내 |
| 미래 배치 | `.scratch/plan-head.md` | 손으로 쓴다. `.scratch/plan.md`의 머리에 그대로 붙는다 |
| 기능 순서, 슬라이스, 막는 기능, 상태 | 기능 계획 `.scratch/<slug>/plan.md`와 그 폴더의 티켓 | `.scratch/plan.md`는 `uv run python tools/plan_table.py`가 만든 생성 파일이라 손으로 고치지 않는다. 제품 기능만. 하네스 티켓의 상태는 티켓의 `Status:` |
| 기능 계획, 명세, 티켓 | `.scratch/<slug>/` | harness 티켓은 `.scratch/harness/issues/`. 규약은 `docs/agents/issue-tracker.md` |
| 회고가 낸 미반영 후보 | `.scratch/retro-queue/` | 모양과 규칙은 그 폴더의 `README.md` |
| 킥오프의 입력과 진행 | `.scratch/kickoff-input.md`, `.scratch/kickoff.md` | 킥오프 뒤에는 기록이다 |
| 용어집의 이름을 agent-os의 결정에 맞추는 일의 입력 | `.scratch/glossary-names-input.md` | 사용자가 붙여 넣은 지시문의 원문이다. 받은 글 그대로의 기록이라 고치지 않는다 |
| 설치된 스킬과 해시 | `skills-lock.json` | |
