# rag-engine 헌법 · 스택

의존성을 더하거나 스택을 바꿀 때 읽는다. 갈아 끼우는 데 큰 비용이 드는 의존성(데이터베이스, 벡터 저장소, 작업 대기열, 파서, 임베딩 모델, MCP SDK, LLM SDK, 웹 프레임워크)을 더하거나 바꾸면 ADR을 남긴다.

| 항목 | 값 |
|---|---|
| 언어 | Python 3.12 고정 (`requires-python = "==3.12.*"`) |
| 패키지 관리 | uv, 단일 패키지, src 레이아웃(`src/rag_engine/`) |
| 린트·포맷 | ruff |
| 타입 | pyright strict. 우회의 판정은 원칙 II |
| 테스트 | pytest. HTTP 표면은 `httpx`로 민다. 검색 도구의 형식은 공식 MCP SDK의 클라이언트로 HTTP 접속하는 계약 시험이 본다(원칙 VII). 테스트용 PostgreSQL은 Docker로 통일한다. CI는 `pgvector/pgvector:0.8.7-pg18-trixie` service container(운영과 같은 버전, ADR 0006), 로컬은 `compose.test.yml`의 같은 이미지이고, 테스트는 `RAG_TEST_DATABASE_URL`이 가리키는 데이터베이스를 쓰며 없으면 skip이 아니라 실패한다(원칙 I). 검사 러너(`tools/run_checks.py`)는 pytest를 돌리기 전에 서버가 안 보이면 `compose.test.yml`을 띄우고 준비를 기다리며, 띄운 컨테이너는 내리지 않고 남긴다. 손으로 치는 `uv run pytest`는 띄우지 않는다 |
| HTTP와 MCP | FastAPI와 uvicorn. REST(관리 API, 수집 API)와 MCP를 한 프로세스의 한 앱이 연다. MCP는 공식 SDK `mcp`(major 2로 묶는다)의 Streamable HTTP 앱을 `/mcp`에 붙인다. ADR 0005. 연결 방식은 설정 `RAG_MCP_STATELESS`(기본 true)와 `RAG_MCP_JSON_RESPONSE`(기본 false)로 고르고 기본은 세션 없음 + SSE 응답이다. 허용 호스트 설정은 필수다(ADR 0014). 파일 업로드는 `python-multipart` |
| 데이터베이스 | PostgreSQL 18. compose가 동봉한 것 하나만 지원하고(ADR 0002 이력 2026-11-09) 연결 문자열 하나만 받는다. 접근은 SQLAlchemy 2.1 Core 비동기(psycopg 3, greenlet), 마이그레이션은 alembic이고 `rag-engine migrate`가 돌린다. ADR 0011 |
| 벡터 저장소 | pgvector 0.8.x(자기 PostgreSQL)와 PostgreSQL 전문 검색. 한국어 형태소 분석은 앱의 kiwipiepy(Apache-2.0, 우리 스텁)가 하고 `to_tsvector('simple', …)`에 넣는다. 벡터와 키워드는 한 SQL에서 RRF로 합친다. ADR 0006 |
| 작업 대기열 | PostgreSQL 작업 표(SKIP LOCKED + LISTEN/NOTIFY). 작업자는 검색 서버와 다른 프로세스·이미지다. ADR 0009. 가져오는 원천의 일정(cron 다섯 칸)은 작업자가 대기열을 살피는 주기에 원천 행을 `FOR UPDATE SKIP LOCKED`로 잠그고 동기화 작업을 넣는 것으로 시작하고, 다음 실행 시각은 cronsim 2.8(BSD, `py.typed`)이 계산한다. 시간대는 설치 전체에 하나인 `RAG_SCHEDULE_TIMEZONE`(기본 `Asia/Seoul`)이다. ADR 0022 |
| 파서, 임베딩, 리랭커 | 파서는 pdfplumber(PDF), python-docx(DOCX), python-hwpx(HWPX, 1.0의 HWP 5.0도 같은 라이브러리). 설치형으로 재배포하므로 라이선스(특히 GPL과 AGPL 계열)를 원문으로 확인한 것만 들인다. PyMuPDF와 pyhwp는 AGPL이라 들이지 않는다. 임베딩과 리랭커는 설치 안의 TEI(text-embeddings-inference) 컨테이너가 돌리고(기본 임베딩 bge-m3, 리랭커 bge-reranker-v2-m3는 켜는 설치에서만) 서버·작업자 이미지에는 torch가 없다. 호출은 `/v1/embeddings`, `/tokenize`, `/rerank`. ADR 0010 |
| 관련성 판정(LLM) | 검색 평가의 관련성 판정에만 쓴다. Anthropic 공식 SDK `anthropic`(Apache-2.0, major 2로 묶는다)으로 Claude API를 부르고 모델은 설정값이다. 기본은 꺼짐이고 설치처가 끝점 주소, 모델, 키를 모두 설정해야 조립된다. 검색 요청을 처리하는 길에서는 부르지 않는다. ADR 0019 |
| 설정 | pydantic-settings. 환경 변수 `RAG_*`, `.env`, 비밀 파일. ADR 0015 |
| 관리자 페이지 | `web/` 아래 pnpm 워크스페이스에 Next로 짓고 Node 서버가 낸다. 스택은 agent-os ADR 0021을 따르고(pnpm 11, Node 24, TypeScript 5.9 strict, Next 16, React 19, Tailwind CSS 4) 화면 부품은 agent-os 것을 복사한다. ADR 0026. 사람은 PostgreSQL에 둔 운영자 계정으로 로그인하고 비밀번호는 `argon2-cffi`(MIT)의 Argon2id로 해시한다. 관리자 페이지는 프록시의 관리 포트(기본 8443)에서 열린다. ADR 0025. TypeScript의 타입 우회는 typescript-eslint가 판정한다. ADR 0027. `web/` 워크스페이스는 admin 01이 세웠고, 도구와 버전은 아래 세 행이 적는다 |
| 웹 워크스페이스 | `web/` 아래 pnpm 11.24.0 워크스페이스(`engines`로 Node 24에 고정한다). 앱 `web/apps/admin`(`@rag-engine/admin`)과 부품 `web/packages/ui`(`@rag-engine/ui`. agent-os에서 복사했고 출처와 고친 곳은 `web/packages/ui/COPIED_FROM.md`)다. 버전의 원천은 `web/pnpm-lock.yaml`이고 agent-os의 잠금에서 옮겼다. 앱 앞의 중계(`/api/`)는 Next 설정의 `rewrites` 하나이고 서버 주소는 환경 변수 `RAG_SERVER_URL`로 받아 앱을 지을 때 정해진다. ADR 0026 |
| 웹 스택 | TypeScript 5.9.3(Apache-2.0. typescript-eslint가 받는 범위라 `~5.9`로 묶는다), Next 16.3.6, React 19.3.0, Tailwind CSS 4.3.3, SWR 2.5.1, react-markdown 10.1.0, remark-gfm 4.0.1은 MIT. lucide-react 1.51.0은 ISC, 글꼴 `@fontsource/noto-sans-kr`와 `@fontsource/noto-sans-mono` 5.3.0은 OFL-1.1이다. 라이선스는 설치된 `package.json`에서 읽었다 |
| 웹 검사 | ESLint 10.11.0과 typescript-eslint 8.70.1(strictTypeChecked. 원칙 II의 화면 코드 판정자), Prettier 3.9.9, Vitest 5.0.2(jsdom 30.1.1), Testing Library(react 16.3.3, dom 10.4.2, user-event 14.6.7), MSW 3.0.0은 MIT. Storybook 10.6.1(MIT)과 Playwright 1.63.0(Apache-2.0)은 깔려 있지만 아직 돌지 않는다(사진 비교와 브라우저 시험은 admin 10이 연다). 손으로 치는 검사는 `pnpm -C web verify`다. 커밋 훅은 커밋에 `web/`이나 `openapi.json`이 들었을 때만 돌리고, CI의 `web` 잡은 늘 돈다 |
| 운영자 계정과 로그인 | 비밀번호는 `argon2-cffi` 25.1.0과 그 바인딩 `argon2-cffi-bindings` 26.2.0의 Argon2id로 해시하고(메모리 19456KiB, 반복 2, 병렬 1), 로그인 증표는 PyJWT 2.15.1로 서명하고 검증한다. 셋 모두 MIT이고 라이선스는 설치된 `dist-info`의 `LICENSE` 원문과 `METADATA`에서 읽었다. PyJWT는 `cryptography` 추가 의존 없이 선언한다(`mcp`가 끌어오므로 잠금 파일에는 남는다). 서명 키는 `signing_keys` 표의 32바이트 한 줄이고 `migrate`가 없을 때만 넣는다. 쿠키는 접근 `__Host-rag_at`과 갱신 `__Host-rag_rt` 둘이다. ADR 0025 |
| 관리 명령 | 표준 라이브러리 argparse. 범위는 서버 없이 해야 하는 것(`serve`, `worker`, `migrate`, `bootstrap-token`, `create-system-admin <이름>`, `rotate-signing-key`)과 `ingest <경로>`이고, 나머지 쓰기는 관리 API다. 명령은 REST와 같은 app 층 유스케이스를 부르고 같은 연결 문자열로 데이터베이스에 직접 붙는다(ADR 0007) |
| 컨테이너 | Docker 이미지. 서버와 작업자 이미지 둘(ADR 0007). 컨테이너는 root가 아닌 사용자로 돈다. 단독 compose의 기본 컨테이너는 프록시(nginx), 서버, 작업자, PostgreSQL, 임베딩 TEI 다섯이고 서버 앞에 한 번 도는 마이그레이션 서비스를 둔다. 리랭커 TEI는 켜는 설치가 프로필로 더한다. 밖으로 여는 포트는 프록시의 443 하나이고 프록시가 TLS를 끝낸다. 메모리 예산은 TEI 둘을 모두 띄운 설치의 32GB 기준(최소 16GB). 릴리스는 main이 움직이고 지난 릴리스 뒤로 제품 변경이 있을 때 CI가 내고, 이미지 둘을 Docker Hub의 `njh6803/rag-engine-server`와 `njh6803/rag-engine-worker`에 버전 태그로 올리며 이미지마다 SBOM과 취약점 점검 결과를 낸다. 보증하는 환경은 리눅스 x86-64의 Docker Engine과 Docker Compose다. ADR 0020. 릴리스의 차례와 실패한 릴리스를 다시 돌리는 절차는 `docs/constitution/operations.md`가 적는다 |
| 레지스트리 | 이미지 레지스트리는 Docker Hub이고 개인 계정 `njh6803` 아래 공개 저장소 둘(`rag-engine-server`, `rag-engine-worker`. 짓기 대상 `server`, `worker`와의 대응은 `deploy/images/docker-bake.hcl`이 정한다)에 릴리스마다 올린다. 이미지는 릴리스 워크플로(`release.yml`)가 `docker/bake-action`과 그 bake 설정으로 짓는다. 바탕 이미지와 단독 compose의 바깥 이미지(프록시 nginx, PostgreSQL, TEI)는 digest로 고정한다. ADR 0020 |
| 점검 도구 | 취약점 점검은 Grype 0.121.3, 소프트웨어 목록은 Syft 1.57.1이다. 공식 컨테이너 이미지를 digest로 고정해 러너에 실은 이미지의 `docker save` 파일에 돌린다(`release.yml`의 `env`). 점검 대상은 이 저장소가 짓는 이미지 둘뿐이고 바깥 이미지는 대상이 아니다. 고칠 수 있는 Critical이 있으면 노트 맨 위에 경고를 싣고 릴리스는 낸다. 두 도구의 버전은 agent-os가 2026-11-13에 고른 것을 옮겼고 이 저장소에서 다시 고르지 않았다. ADR 0020(agent-os ADR 0056 "취약점 점검"을 따른다) |
| 원격·CI | GitHub, GitHub Actions(ubuntu, uv). 로컬 훅과 같은 검사, 계약 시험, 화면 코드 검사(`web` 잡), 이미지 빌드가 돌고 필수 검사 `verify`가 결과를 모은다(`docs/constitution/operations.md`) |
| 로깅 | 표준 라이브러리 logging에 우리 포매터를 붙여 JSON Lines를 stdout으로 낸다(ADR 0015). 무엇을 남기지 않는지는 원칙 V |

파이썬 한 패키지를 유지하고 배포가 갈릴 때만 나눈다. 관리자 페이지는 웹 워크스페이스로 지으므로 파이썬(`src/`)과 노드(`web/`)의 루트를 나눈다(ADR 0026).
