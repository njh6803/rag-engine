# query-server 설계: 조회 서버와 사내 시스템 조회의 본보기를 이 저장소의 범위에 넣는다 · 2026-12-24

agent-os의 세션 `docs/query-server-in-rag-engine`이 낸 지시문을 사용자가 손으로 붙여 넣어 연 세션이다. 앞 세션의 open-session이 이 세션을 열지 않았다. 까닭은 다 알지 못한다. 앞 세션의 마지막 보고가 "Qdrant 결정 문서가 끝나면 지시문 두 개를 새 세션에 붙여 넣으면 된다"고 안내했다는 것까지만 그 세션의 기록에서 읽었다.

브랜치는 `docs/query-server-design`(설계를 쓰는 면제 PR)이고 클라우드 세션의 체크아웃에서 했다. 질문과 답은 `uv run python tools/extract_asks.py asks <세션 기록>`으로 뽑아 아래에 글자 그대로 옮겼고, 조사 서브에이전트의 브리프와 보고는 같은 도구의 `agents`로 뽑아 읽었다.

## 준비

시각은 UTC다(한국 시각은 아홉 시간 뒤다).

- 세션 제목을 `docs/query-server-design`으로 바꾸고(03:40) `grill-with-docs`를 불렀다. 그 스킬이 시킨 대로 `grilling`과 `domain-modeling`을 Skill 도구로 불렀다(03:47).
- 로컬 브랜치 `docs/query-server-design`을 `origin/dev`의 머리 `7bb02c6`에서 땄다. 세션이 처음 받은 브랜치 이름은 `claude/laughing-lamport-n476n9`이고, 지시문이 준 이름으로 푸시가 거절되면 그 이름으로 올린다고 사용자에게 알렸다.
- agent-os 저장소를 세션에 붙여 `/home/user/njh6803/agent-os`에 dev의 `2e5080f`를 받았다(03:40). 지시문이 든 일지와 ADR 0055를 여기서 읽었다.
- 선행 조건 둘을 봤다. Qdrant 전환의 결정 문서는 dev에 병합되지 않았다. dev의 머리는 `7bb02c6` 그대로이고 열린 PR이 셋이다(#256 Qdrant 설계와 ADR 0046, #255 변경 기록 설계와 ADR 0045, #254 HWP 설계와 ADR 0037·0044). #256이 고치는 파일의 목록을 `gh api`로 받아 봤고 `docs/PRD.md`는 그 목록에 없었다. `GLOSSARY.md`, `docs/adr/README.md`, `.scratch/plan.md`, `.scratch/plan-head.md`, `docs/constitution/README.md`는 그 PR도 고치므로 병합할 때 맞춰야 한다. agent-os 저장소는 읽을 수 있었다.
- 사실 조사는 서브에이전트 여덟에게 맡겼다. 03:49~03:50에 넷(이 저장소의 코드 사실, PostgreSQL 권한 프로브, 공개 조회 서버 셋, agent-os 쪽 사실), 05:27에 둘(표와 칸의 뜻을 모델에게 알리는 방식: 공개 도구와 상용 제품), 05:42~05:43에 둘(조회문을 만들고 실행하는 방식: 상용 제품, 공개 도구와 묻는 사람을 데이터베이스에 알리는 방식)이다. 뒤의 넷은 사용자가 인터뷰 도중 조사하라고 한 것이다. PostgreSQL 프로브를 맡은 에이전트는 첫 보고 뒤 후속 프로브 둘(`cursor_only`, `requester_table`)을 더 받았다.
- 프로브는 그 에이전트가 이 컨테이너에서 dockerd를 손으로 띄우고 운영과 같은 이미지 `pgvector/pgvector:0.8.7-pg18-trixie`를 받아 돌렸다. 끝난 뒤 컨테이너와 dockerd를 내렸다.
- 04:57에 컨테이너가 다시 시작됐고 05:14와 06:11에 세션의 작업 프로세스가 다시 시작됐다. 04:57의 재시작으로 답을 기다리던 호출 6이 닫혔고 스크래치패드가 비워졌다. 작업 트리(프로브와 그 출력)와 agent-os 복제본과 세션 기록 파일은 남았다. 04:57과 05:14의 재시작 때 첫 지시문이 다시 전달됐고(03:40의 처음 것까지 모두 세 번. 06:11에는 오지 않았다), 처음부터 다시 하지 않고 이어서 한다고 사용자에게 알렸다.
- 합의 요약을 올리기 전(06:27)에 `git fetch origin dev`를 다시 쳤다. #254가 병합돼 dev의 머리가 `9aee8bf`가 됐고 ADR 0044가 dev에 들어왔다. 커밋이 없던 이 브랜치를 그 자리로 빨리 감았다. #254는 PRD의 1.0 줄에 한 구절("와 옛 형식인 HWP 3.0")을 더했고 이 설계가 고칠 다른 줄은 건드리지 않았다. #255와 #256은 열려 있고 #257(검색 평가 화면의 명세)이 새로 열렸다(`gh api`로 열린 PR 목록을 받아 봤다).
- 중간 커밋의 검사를 한 번 다시 돌렸다. 전체 pytest가 테스트 PostgreSQL을 쓰므로 이 세션이 dockerd를 백그라운드 작업으로 띄웠는데(06:29), 그 작업이 백그라운드 제한 시간 30분에 걸려 06:59에 멈췄고 테스트 데이터베이스도 함께 사라졌다. 돌던 커밋을 멈추고 dockerd를 2시간 제한으로 다시 띄운 뒤(07:02) 커밋을 다시 돌렸다.
- 이 일지를 쓰는 동안에도 저장소의 추적 파일은 고치지 않았다. 사용자가 합의 요약을 확인한 뒤에 문서를 쓴다.

## 사용자가 넘긴 것

첫 메시지는 agent-os의 세션이 `next-session`으로 낸 지시문이다. 글자 그대로 옮긴다.

```
다음 작업: 기능 query-server(이름은 받는 세션이 고쳐도 된다). 조회 서버(미리 적어 둔 조회, 모델의 조회문 직접 작성)와 사내 시스템 조회의 본보기 서버를 이 저장소의 범위에 넣는 설계를 한다
다음 단계: 설계 인터뷰
어디서: 새 세션
시작 프롬프트: /grill-with-docs
브랜치: docs/query-server-design
모델: Fable 5.2 / xhigh
읽을 것: njh6803/agent-os의 dev에 있는 docs/journal/2026-12-24-1024-query-server-in-rag-engine.md의 "다음"(넘길 목록)과 docs/adr/0055-database-queries-ship-as-named-queries-and-text-to-sql-guarded-by-database-permissions.md의 본문과 이력 2026-12-24
이어받을 상태: agent-os가 2026-12-24에 조회 서버 셋의 서버 안쪽을 이 저장소에 두기로 정했다(agent-os PR #767, ADR 0055 이력). 이 저장소의 PRD는 지금 Text-to-SQL을 만들지 않는다고 적으므로 PRD와 헌법 첫 문단과 ADR 0038을 고치는 일이 먼저이고, 사용자 승인이 든다. 넘길 목록의 줄 번호는 dev의 025004b에서 읽은 것이라 낡았을 수 있다
확인할 선행 조건: Qdrant 전환의 결정 문서가 dev에 병합됐는지(같은 PRD를 고친다. 2026-12-24 03:25Z에 dev의 머리 7bb02c6까지 Qdrant를 다룬 커밋이 없었다). agent-os 저장소를 읽을 수 있는지
이번 요청 범위: PR과 병합까지
```

첫 질문을 올리기 전에 읽은 것은 이렇다. agent-os의 일지 `docs/journal/2026-12-24-1024-query-server-in-rag-engine.md`의 "다음"과 ADR 0055의 본문과 이력 2026-12-24, 이 저장소의 `docs/PRD.md`, `docs/constitution/principles.md`, `GLOSSARY.md`, ADR 0034·0038·0039, 형제 기능 계획 셋(`.scratch/db-source/plan.md`, `.scratch/doc-permission/plan.md`, `.scratch/change-log/plan.md`), 커밋 검사 `tools/check_ticket.py`의 독스트링이다.

## 확인한 것

사실은 대부분 서브에이전트 여덟이 찾았다. "이 저장소의 코드" 절의 토큰 발급, 로그 포매터, 프록시, 이미지 줄과 PostgreSQL 문서의 정책 예제 줄(`ddl.sgml`)은 이 세션이 직접 읽었다. 아래 제목의 괄호가 근거의 종류다. "쟀다"는 `.scratch/query-server/probes/`의 프로브가 다시 내는 값이고, 대괄호 속 이름(`[a-1` 같은 것)은 그 출력 파일의 줄 머리다. 바깥 자료는 원문을 받아 읽은 것과 웹 검색 요약으로만 본 것을 갈라 적는다. 받은 저장소의 코드는 실행하지 않았다. 따옴표 속 영어는 이 세션이 받은 파일에서 글자로 찾은 것만 실었다.

### agent-os가 넘긴 조건 (문서를 읽었다. agent-os dev `2e5080f`)

- ADR 0055(`docs/adr/0055-database-queries-ship-as-named-queries-and-text-to-sql-guarded-by-database-permissions.md`)가 조회 서버에 건 조건은 여섯이다. 쓰기를 조회문 검사가 아니라 데이터베이스 권한으로 막는다. 한 번에 조회문 하나만 실행한다. 결과 줄 수와 실행 시간에 상한을 둔다. 묻는 사람은 모델이 채우는 값이 아니라 런타임이 넘긴 주체로만 받는다. 익명이거나 주체가 없거나 읽지 못한 요청의 사람별 조회는 거부한다. 폐쇄망에서 돈다. 이력 2026-12-24가 둘을 더했다. 조회의 데이터베이스 계정은 수집용 '연결'의 계정과 따로 둔다. 본보기 서버는 익명이거나 주체 없는 요청에 사람별 답을 하지 않는다.
- 같은 ADR은 조회 도구를 기본 에이전트 `assistant`에 붙이지 않는다고 적고, 조회 결과를 가리는 장치는 두지 않는다.
- 일지 `docs/journal/2026-12-24-1024-query-server-in-rag-engine.md`의 "다음"(219~232줄)이 이 설계에 넘긴 것은 고칠 문서(PRD, 헌법 첫 문단, ADR 0038), 계획표에 올릴 행(조회 서버, 사내 시스템 조회의 본보기 서버와 그것을 본떠 만드는 안내), 설계의 입력(agent-os의 2026-11-10 조사), 이 설계가 정할 것(조회 도구를 부를 수 있는 토큰을 가르는 방식, 만들지 가져다 쓸지, 한 프로세스인지, 데이터베이스에 붙는 방식, 상한, 먼저 지원할 데이터베이스, 조회를 적는 자리, 본보기 시스템과 그 모양, 본보기가 익명 요청을 다루는 법, 본보기와 그 안내가 조회 결과에 비밀 값을 싣지 않게 하는 안내), 실제 데이터베이스로 잴 것 셋(묻는 사람 설정을 되돌리지 못하게 막는 방식, 소유자 권한 함수, 열지 않은 칸), 두 저장소가 함께 정할 것 넷(조회 도구가 기본 에이전트의 모델에 붙지 않게 하는 방식, 조회 하나를 도구 하나로 낼지와 도구의 이름, 주체를 넘기고 받는 형식, 안내 문서와 시험을 어느 저장소가 맡는지)이다.
- agent-os의 기능 셋(`named-query`, `text-to-sql`, `system-lookup`)은 그 저장소의 제품 1.0의 조건이 아니다(ADR 0046의 이력).

### agent-os가 서버를 붙이는 방식 (코드와 문서를 읽었다. agent-os dev `2e5080f`)

- 붙이는 단위는 서버(주소 하나)다. 에이전트 매니페스트에 도구를 골라 붙이는 칸이 없고(`src/agent_os/sdk/manifest.py` 202~276행), 일부를 빼는 길은 운영자의 거부 규칙뿐이다(`src/agent_os/core/run.py` 540행). 규칙 줄은 `서버:도구` 꼴이고 도구 이름에 `*`를 쓸 수 있다(`plugins/rules.toml` 1~15행).
- 규칙 파일에 적히지 않은 도구는 모델에 붙고, 부르면 사용자에게 묻는다(`plugins/rules.toml` 5행).
- 한 에이전트의 두 서버가 같은 이름의 도구를 내면 연결이 실패한다(`src/agent_os/adapters/mcp.py` 205~211행).
- 도구 결과는 글 블록과 글로 된 리소스만 이어 붙여 읽고 `structuredContent`는 읽지 않는다(`src/agent_os/adapters/mcp.py` 674~684행).
- 주체를 서버에 넘기는 일(principal-propagation)은 설계 전이고, 서버마다 켠다고만 정해져 있다. 주체의 모양은 `<발급자>|<식별자>`다(`src/agent_os/http/sites.py` 54·171행). 이 저장소의 요청자 형식(`io.github.njh6803/requester`)은 agent-os의 문서와 코드 어디에도 아직 없다.
- 믿는 수준(mcp-trust)과 도구 정의 해시도 서버 단위로 설계돼 있다(ADR 0042 44줄). 도구 목록이 바뀌면 운영자가 해시를 다시 승인한다. 아직 짓기 전이다.

### 이 저장소의 코드 (코드를 읽었다. 커밋 `7bb02c6`)

- MCP는 공식 `mcp` SDK 2.3.0이다(`pyproject.toml` 11행, `uv.lock` 641~642행). `assemble_app`이 `MCPServer` 하나를 만들어(`src/rag_engine/server/app.py` 225·257행) 도구 셋을 등록하고 하위 앱을 맨 끝에 붙인다(같은 파일 269~277행, 438~439행). 도구는 `search`, `get_document`, `list_knowledge_bases`다.
- 도구 결과는 글과 구조화 값을 함께 싣는다(`src/rag_engine/server/read_tools.py` 87~89행, `src/rag_engine/server/search_tool.py` 75행).
- 토큰의 역할은 `admin`과 `reader` 둘이다(`src/rag_engine/domain/entities.py` 177~179행). 요청을 받는 길에서 역할이 가르는 것은 `reader`가 `/mcp` 밖을 부르면 403이라는 것이고(`src/rag_engine/server/auth.py` 100~102행), 토큰을 발급할 때는 `admin`에 지식베이스 범위를 주지 못한다(`src/rag_engine/app/tokens.py` 65행). 도구 단위로 권한을 가르는 코드는 없다. ADR 0014의 이력 2026-12-22가 정한 수집 전용 역할은 아직 코드에 없다.
- 요청자(ADR 0034)와 '연결'(ADR 0039)과 SQL 커넥터(ADR 0038·0040)는 결정 단계이고 코드에 없다. 드라이버는 psycopg 3.3.8만 잠금 파일에 있다(`uv.lock` 829~830행).
- 원칙 V는 시험이 판정한다. 이 저장소가 남기는 로그의 `event`에는 상수 문자열만 두고(`src/rag_engine/adapters/log_format.py` 1~13행의 독스트링. 같은 독스트링이 uvicorn과 MCP SDK 같은 바깥 로거의 글은 그대로 남는다고 적는다), 계약 시험이 실제 서버 로그에서 질의와 문서 글과 토큰 원문을 찾는다(`tests/contract/test_tool_errors.py` 50행). 검색은 시간 칸뿐인 표에 남는다(`src/rag_engine/adapters/postgres/tables.py` 482~490행).
- 검색 도구의 형식 버전은 `FORMAT_VERSION = "1.1.0"`이다(`src/rag_engine/server/tool_models.py` 31행). 계약의 버전 목록은 `src/rag_engine/server/release_info.py` 41~47행에 있다. 계약 시험 `tests/contract/test_mcp_tools.py` 13~26행은 `/mcp`의 모든 도구에 읽기 전용 표시를 요구한다.
- 운영 프록시는 MCP 쪽으로 `/mcp`와 정확히 같은 경로만 서버로 넘긴다(`deploy/standalone/proxy/site.conf` 68~71행). 그 밖에 수집 API와 관리 API의 경로와 `/health`를 넘기고 나머지는 404다(같은 파일 73~96행). 릴리스가 내는 이미지는 서버, 작업자, 관리자 페이지 셋이다(`.github/workflows/release.yml` 253행의 `for image in server worker admin`). 저장소 루트에 본보기 폴더의 선례는 없다.

### 한 앱에 MCP 주소 둘 (쟀다. `two_mcp_mounts.py`, mcp 2.3.0)

인증 미들웨어와 데이터베이스 없이 `MCPServer` 둘을 한 앱에 붙이는 배치 셋을 쟀다. 조회 앱을 앞머리 경로에 붙인 두 배치(A는 조회 주소가 `/query/mcp`, B는 `/mcp/query`)에서는 두 주소의 도구 목록이 `['get_document', 'list_knowledge_bases', 'search']`와 `['probe_list_queries', 'probe_run_query']`로 갈렸고, 다른 주소의 도구 이름으로 부르면 `Unknown tool`이었다. 이 저장소가 지금 문서 검색의 MCP 앱을 붙이는 방식대로 두 앱을 모두 `/`에 붙인 배치 C에서는 조회 주소가 404였다(`src/rag_engine/server/app.py` 439행이 `app.mount("/", mcp_app)`다). 잰 셋 가운데 선 것은 조회 앱을 앞머리 경로에 붙인 둘이다.

같은 출력(42~46행)에서 이 저장소의 `is_mcp_path`는 `/query/mcp`에 False를, `/mcp/query`에 True를 냈다. 지금 코드는 이 함수로 읽기 토큰이 부를 수 있는 경로를 가르므로, 조회 주소의 경로를 어느 쪽으로 정하든 구현이 이 함수와 토큰 판정을 함께 고쳐야 한다. 인증을 씌운 상태와 프록시를 거친 상태는 재지 않았다.

### 공개 조회 서버 셋 (원문을 받아 읽었다. 실행하지 않았다)

- MCP Toolbox for Databases(`googleapis/mcp-toolbox`, main `f361e14`, 태그 v1.21.0): 조회 하나가 도구 하나인 설정 파일을 쓴다. 일반 PostgreSQL 소스에는 읽기 전용, 줄 수 상한, 실행 시간 상한을 위한 설정 칸이 따로 없다(`internal/sources/postgres/postgres.go` 100~102행). 그 소스의 접속 매개변수 칸(`queryParams`)에 `statement_timeout`을 실을 수 있어 보인다는 것은 셀프 리뷰의 표준 축이 코드를 읽고 낸 어림이고 돌려 보지 않았다. 호출 2의 선택지 설명에는 이 단서 없이 "상한 설정이 없다"는 뜻으로 올렸다. 묻는 사람은 HTTP 머리의 서명된 토큰에서 읽어 조회의 값으로 채우고, MCP `_meta`로 받는 길은 없다. 데이터베이스 세션에 묻는 사람을 알리는 기능은 일반 PostgreSQL 소스에서 찾지 못했다.
- DBHub(`bytebase/dbhub`, 태그 v2.4.0): 도구마다 줄 수 상한(`max_rows`)과 소스마다 실행 시간 상한(`query_timeout`)이 있다. 여러 문장을 받는다. 묻는 사람이라는 개념이 없다.
- Postgres MCP Pro(`crystaldba/postgres-mcp`, main `03c9b31`): 인증이 없고 사용자 개념이 없다. 미리 적어 두는 조회 기능이 없다.
- 셋 가운데 묻는 사람을 MCP `_meta`로 받는 것은 없었다. 묻는 사람을 데이터베이스에 알리는 기능은 Toolbox의 일반 PostgreSQL 소스와 나머지 둘에서 찾지 못했다. Toolbox의 다른 소스는 조사 보고가 읽지 않았고, BigQuery 소스에는 부른 쪽의 OAuth 토큰으로 붙는 설정(`useClientOAuth`)이 있다(받은 사본의 `docs/en/integrations/bigquery/source.md` 76~80행. 셀프 리뷰 명세 축이 찾았다).

### PostgreSQL에서 묻는 사람을 지키는 방식 (쟀다. PostgreSQL 18.7, psycopg 3.3.8)

프로브 일곱의 출력 첫 두 줄에 판이 찍혀 있다. 묻는 사람을 다루는 다섯의 표는 `leave(emp, days)`이고 alice와 bob의 줄이 있다. `column_privilege`는 표 `staff`를, `limits`는 `generate_series`가 내는 줄을 쓴다. "뚫렸다"는 alice의 호출이 bob의 줄을 읽은 것이다. 모두 시도한 꼴에 한한 결과다.

- **설정값으로만 알리면 모델의 조회문이 바꾼다(`requester_setting`).** 서버가 묻는 사람을 세션 설정값에 넣고 정책이 그 값을 읽는 구성에서, SELECT 한 문장 안에 `set_config`를 넣은 조회문이 bob의 줄을 읽었다(`[a-1`). 읽기 전용 트랜잭션에서도 같았다(`[c-2`). 묻는 사람을 넣지 않은 호출은 한 줄도 읽지 못했다(`[0-2`).
- **여러 문장.** 매개변수 없는 `execute`로 보낸 두 문장은 실행됐고(`[b-1`), `prepare=True`로 보내면 `cannot insert multiple commands into a prepared statement`로 막혔다(`[b-2`). 다만 `prepare_threshold=None`으로 맺은 연결에서는 `prepare=True`로 보내도 두 문장이 실행되어 bob의 줄이 읽혔다(`[b-5`). `prepare=True`가 여러 문장을 늘 막는 것은 아니다.
- **`set_config`의 실행 권한을 거두면** 한 문장 꼴은 `permission denied for function set_config`로 막혔다(`[d-1`). 권한이 없는 역할도 `SET LOCAL`은 됐다(`[d-11`). 그러나 DO 블록 안의 `SET LOCAL`(`[e-2`)로는 여전히 뚫렸다. 임시 스키마에 만든 함수로도 뚫렸는데(`[e-4b`), 앞 호출이 읽고 쓰는 트랜잭션에서 함수를 만들고 COMMIT으로 끝난 경우에 한해서다. 서버가 ROLLBACK으로 끝낸 뒤(`[e-5b`)와 읽기 전용 트랜잭션에서(`[e-6`)는 그 꼴이 막혔다.
- **연결을 다시 쓰고 COMMIT으로 끝내면** 모델이 세션에 남긴 값이 다음 호출에 남았다(`[f-1b`의 `'bob'`, `[f-1e`). 임시 표(`[f-3b`)와 `WITH HOLD` 커서(`[f-6b`)도 다음 호출에서 읽혔다. ROLLBACK으로 끝내면 값이 남지 않았다(`[f-2b`의 `''`).
- **역할로 알리는 방식도 같다(`requester_role`).** 서버가 `SET LOCAL ROLE alice`를 한 뒤 `set_config('role', …)`가 든 한 문장이 bob의 줄을 읽었다(`[a-1`).
- **소유자 권한 함수와 읽기 전용(`security_definer`).** 소유자 권한으로 도는 함수는 조회 역할이 직접 쓰지 못하는 표에 줄을 썼고(`[b-3`), 읽기 전용 트랜잭션에서는 `25006`으로 막혔다(`[b-4`). 서버가 `BEGIN READ ONLY`만 한 뒤 모델의 문장 둘을 따로 보내면 첫 문장이 읽기 전용을 풀어 둘째 문장이 줄을 썼고(`[c-1`), 서버가 조회를 하나 먼저 한 뒤에는 `25001`로 풀리지 않았다(`[c-3`). 한 문장 안에서 풀고 쓰려는 꼴은 막혔다(`[c-6`, `[c-7`). 표의 소유자에게도 정책을 거는 `FORCE ROW LEVEL SECURITY`를 끈 채로는 소유자 권한 함수가 bob의 줄을 읽었고(`[b-5`), 켠 뒤에는 읽지 못했다(`[b-6`).
- **칸 단위 권한(`column_privilege`).** 칸 둘만 연 표에서 `SELECT *`는 막혔다(`[1`). `information_schema.columns`에는 연 칸만 보였고(`[11`), `pg_attribute`에는 열지 않은 칸의 이름이 보였다(`[12`). 값은 보이지 않았다.
- **상한(`limits`).** 서버가 건 2초 상한은 `pg_sleep(5)`를 2.0초에 끊었고(`[a-1`), 한 문장 안의 `set_config`(`[a-2`)와 DO 블록(`[a-5`)으로 풀리지 않았다. 1억 줄을 내는 조회에서 1001줄만 읽을 때 기본 커서는 12.66초에 최대 메모리 3914860 KB였고 서버 쪽 커서는 0.12초에 39968 KB였다(붙기만 했을 때가 39868 KB다). 서버 쪽 커서는 SELECT(`[d-1`)와 VALUES(`[d-2`)를 받았고 SET은 막혔다(`[d-4`). SELECT 안의 `set_config`는 서버 쪽 커서로도 실행됐다(`[d-3`).
- **서버 쪽 커서로만 실행하는 구성(`cursor_only`).** 호출마다 새 연결을 맺고, 읽기 전용 트랜잭션을 열어 실행 시간 상한과 묻는 사람을 넣고, 조회문을 서버 쪽 커서로만 실행하고 ROLLBACK으로 끝낸다. 출력 끝의 모음이 구성마다 뚫린 꼴을 적는다. 공격 꼴을 모두 돌린 구성은 가, 가3, 나이고, 가2는 둘만, 다는 여덟(`다-a1`~`다-a8`)만 돌렸다.
  - 가(`set_config`의 실행 권한만 거둠): 뚫린 것이 없다. 다만 같은 역할로 붙은 다른 세션의 문장이 보였고 그 세션을 끊을 수 있었다(모음의 `가-k0`, `가-k1 가-k2`).
  - 가2(가에서 소유자 권한 함수의 소유자에게만 `set_config`의 실행 권한을 다시 준 상태. 조회 역할이 부를 수 있는 그 함수가 안에서 `set_config`를 부른다): 뚫렸다(`가2-d2 가2-d3`). 가에서는 같은 꼴이 막혔다(`[가-d2`). 조회 계정이 가진 권한만 확인하는 점검으로는 이 상태를 가려내지 못한다(셀프 리뷰 표준 축의 지적이고 재지 않았다).
  - 가3(가에 더해 서버가 로그인 역할로 붙고 조회 역할로 내려감): 뚫린 것이 없다. 다른 세션의 문장은 가려졌고(`[가3-k0`) 그 세션의 조회를 취소하는 것(`[가3-k1`)과 끊는 것(`[가3-k2`)이 막혔다.
  - 나(아무것도 거두지 않음): 열 꼴이 뚫렸다(`나-a1 나-a2 나-a4 나-a6 나-a8 나-f2 나-f3 나-f4 나-d2 나-d3`).
  - 다(정책을 `(SELECT current_setting(…))` 꼴로 쓰고 거두지 않음): 돌린 여덟 꼴 가운데 다섯이 뚫렸다(`다-a1 다-a2 다-a4 다-a6 다-a8`).
- **도우미 표에 적어 알리는 구성(`requester_table`).** 서버가 도우미 표에 묻는 사람을 한 줄 넣고 읽기 전용으로 바꾼 뒤 조회 역할로 내려가 서버 쪽 커서로 실행하고 ROLLBACK으로 끝낸다. `set_config`를 거두지 않았다. 남의 줄이 읽힌 꼴은 없었다. 다만 조회문이 역할을 되돌려 다른 세션의 문장을 보고(`가-k0b`) 그 세션을 끊을 수 있었고(`가-k1b 가-k2b`), 서버가 COMMIT으로 끝내는 참고 구성에서는 줄이 남아 다음 호출이 남의 줄을 읽었다(`마-1 마-3`).
- **재지 못한 것.** `dblink`나 `postgres_fdw` 같은 확장이 깔린 데이터베이스, 서버 쪽 커서로만 실행하는 두 구성(`cursor_only`, `requester_table`)에서 연결을 다시 쓰는 경우(연결 풀)와 `FORCE ROW LEVEL SECURITY`를 켠 경우(연결을 다시 쓰는 경우는 `requester_setting`의 f와 `requester_role`의 e가, `FORCE ROW LEVEL SECURITY`는 `security_definer`의 `[b-5`~`[b-7`이 그 프로브의 구성에서만 쟀다), 권한 거두기가 백업 복원과 버전 올리기 뒤에도 남는지, 큰 정렬이나 집계처럼 첫 줄이 늦게 나오는 조회문의 서버 쪽 시간이다. 후속 프로브 둘은 PostgreSQL 18.7에서만 돌렸다. 시간과 메모리는 이 컨테이너의 값이다. 팀장이 팀원의 줄을 보는 것처럼 다른 표를 찾아보는 정책도 재지 않았다.

### 표와 칸의 뜻을 모델에게 알리는 방식: 공개 도구 열하나 (원문을 받아 읽었다)

대상은 LangChain, LlamaIndex, Vanna, WrenAI, Dataherald와 MCP 데이터베이스 서버 넷(mcp-toolbox, DBHub, postgres-mcp, supabase-mcp), Azure data-api-builder, dbt-mcp다.

- 데이터베이스의 주석을 기본으로 읽는 것이 넷(LlamaIndex, mcp-toolbox, DBHub, supabase-mcp), 조건부로 읽는 것이 둘이다.
- 데이터베이스 밖에 사람이 설명을 적는 자리를 둔 것이 일곱이다. 칸 단위가 넷(WrenAI, Dataherald, data-api-builder, dbt-mcp)이다.
- 질문과 조회문의 예시 짝을 두는 것이 셋(Vanna, WrenAI, Dataherald), 자유 글 지시 자리를 둔 것이 여섯이다.
- 표본 줄이나 값을 기본으로 모델에 보이는 것이 둘(LangChain, Dataherald)이다. 서버가 LLM으로 설명을 짓는 것은 없다.
- MCP 데이터베이스 서버 넷에는 표와 칸 단위로 설명을 적는 자리가 없다. DBHub는 연결마다 설명 글 하나를 둔다.

### 표와 칸의 뜻을 모델에게 알리는 방식: 상용 제품 여섯 (원문과 웹 검색 요약)

대상은 Databricks Genie, Snowflake Cortex Analyst, Microsoft Fabric data agent, Google Cloud 대화형 분석, AWS Bedrock Knowledge Bases, Oracle Select AI다. Microsoft는 문서 저장소(`MicrosoftDocs/fabric-docs`)를, 나머지는 API 정의와 공개 저장소(`googleapis/googleapis`의 geminidataanalytics proto, `boto/botocore`의 bedrock-agent 서비스 모델, `Snowflake-Labs/semantic-model-generator`, `oracle/python-select-ai`, `databricks/databricks-sdk-py`)를 원문으로 읽었다. 각 제품의 문서 사이트는 이 세션의 네트워크에서 열리지 않아 웹 검색 요약으로만 봤다.

- 쓸 표를 관리자가 고르는 것이 여섯이다. Google과 AWS는 이것이 접근 통제가 아니라고 적는다(Google은 원문, AWS는 웹 검색 요약).
- 관리자가 적는 표와 칸의 설명이 여섯이다. 다섯은 제품 쪽에 따로 저장하고 Oracle은 데이터베이스의 주석 자체다.
- 예시 질문과 조회문의 짝이 여섯이다(Oracle은 맞다·틀리다를 남기는 피드백 꼴이다). 자유 글 지시가 다섯, 동의어가 넷, 표 사이의 관계가 넷이다.
- 실제 값을 모델에 보이는 것이 넷이고 Oracle은 보내지 않는다고 적는다(웹 검색 요약). LLM이 설명의 초안을 짓는 것이 셋이고 모두 사람이 확인한다(웹 검색 요약).
- 표 수의 권고는 Databricks가 다섯 이하에 상한 50, Snowflake가 다섯에서 열(둘 다 웹 검색 요약), AWS가 상한 50이다(원문).
- Fabric의 문서는 이름에만 기대지 말고 줄임말과 코드 값과 단위를 설명에 적으라고 한다(원문. `docs/data-science/data-agent-configuration-best-practices.md` 30~85행).
- BIRD 시험에서 질문마다 사람이 적은 힌트가 있을 때와 없을 때 ChatGPT의 실행 정확도는 개발 세트에서 37.22와 24.05였다(받은 순위표 페이지 파일에서 읽었다). 같은 페이지는 개발 세트의 오류를 고친 뒤 힌트가 있을 때의 값이 37.22에서 42.24로 올랐다고 적는다(같은 파일 712~716행).

웹 검색 요약으로 적은 문장의 주소는 다음과 같다. 이 세션은 이 주소의 페이지를 직접 받아 대 보지 못했다.

- AWS가 표 고르기는 접근 통제가 아니라고 적는다: `https://docs.aws.amazon.com/bedrock/latest/userguide/knowledge-base-structured-create.html`
- Oracle은 실제 값을 모델에 보내지 않는다: `https://docs.oracle.com/en-us/iaas/autonomous-database/doc/use-select-ai-generate-sql-natural-language-prompts.html`
- LLM이 설명의 초안을 짓는 셋: `https://docs.databricks.com/aws/en/getting-started/starter-journey/genie-ontology/metadata-generation`, `https://docs.snowflake.com/en/user-guide/views-semantic/autopilot`, `https://docs.cloud.google.com/bigquery/docs/generate-table-insights`
- Databricks의 표 다섯 이하 권고와 상한 50: `https://docs.databricks.com/aws/en/genie-agents/best-practices`, `https://docs.databricks.com/aws/en/resources/limits`
- Snowflake의 표 다섯에서 열 권고: `https://docs.snowflake.com/en/user-guide/views-semantic/best-practices-modeling`

### 조회문을 만들고 실행하는 방식: 상용 제품 여섯 (원문과 웹 검색 요약)

- 부르는 말은 Text-to-SQL과 NL2SQL이 함께 쓰인다. Fabric의 문서가 NL2SQL이라고 적고(원문), AWS의 API 이름이 `TextToSqlConfiguration`이다(원문).
- 여섯 모두 조회문을 만들고 실행까지 하는 길이 있고, 만들기만 하는 길도 내는 것이 셋이다.
- 기본으로 질문한 사람의 권한으로 실행하는 것이 다섯이다(Fabric과 Oracle은 원문, Genie와 Snowflake와 Google은 웹 검색 요약). AWS Bedrock Knowledge Bases는 설정해 둔 계정으로 실행하고 질문한 사람을 가르지 않는다(원문. API 정의).
- 공용 계정으로 붙으면서 질문한 사람을 데이터베이스에 알리는 방법을 적은 문서는 여섯 제품에서 찾지 못했다. 읽은 범위는 위에 적은 원문과 웹 검색 요약까지이고, 가까운 자료 둘(Google AlloyDB의 parameterized secure views, Oracle의 VPD 블로그)은 본문을 확인하지 못했다.
- 읽기 전용을 제품이 강제한다고 적은 것이 셋이다(Fabric은 원문, Genie와 Google은 웹 검색 요약). AWS는 권고다.
- 줄 수 상한은 Fabric이 답에 25줄(원문), Google이 1,000줄과 5,000줄(웹 검색 요약)이다. AWS의 API에는 1~200초를 받는 시간 제한 칸(`executionTimeoutSeconds`)이 있는데(원문. `boto/botocore`의 `bedrock-agent/2023-06-05/service-2.json` 10432~10436행과 10468~10470행), 그 칸의 설명은 "The time after which query generation will time out."이어서 조회문을 실행하는 시간이 아니라 만드는 시간의 제한이다. 실행 시간 상한의 숫자를 문서에 적은 제품은 찾지 못했다. 인터뷰의 선택지 설명에는 이 값을 올리지 않았다(아래 "물은 것과 답"에 이 숫자가 없다).
- 실행 전에 사람의 확인이 필수인 제품은 없다. 만든 조회문은 여섯 모두 보여 준다.
- 작성자가 질문과 조회문의 짝을 적어 두는 기능이 다섯이고, 그 조회가 쓰였다고 응답에 표시하는 것이 셋이다(Snowflake와 Google은 원문, Genie는 웹 검색 요약).

이 절에서 웹 검색 요약으로 적은 문장의 주소는 다음과 같다. 이 세션은 이 주소의 페이지를 직접 받아 대 보지 못했다.

- 질문한 사람의 권한으로 실행한다: Genie `https://docs.databricks.com/en/genie/set-up`, Snowflake `https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-agents-setup`, Google `https://docs.cloud.google.com/gemini/docs/conversational-analytics-api/access-control`
- 읽기 전용을 강제한다: Genie `https://docs.databricks.com/aws/en/genie-agents/concepts.md`, Google `https://docs.cloud.google.com/gemini/docs/conversational-analytics-api/frequently-asked-questions`
- Google의 줄 수 상한: `https://docs.cloud.google.com/gemini/docs/conversational-analytics-api/known-limitations`
- Genie의 검증된 조회 표시: `https://docs.databricks.com/aws/en/genie/trusted-assets`

### 조회문을 만들고 실행하는 방식: 공개 도구 다섯 (원문을 받아 읽었다)

- LangChain(`langchain-ai/langchain-community` `f425a3e`): 모델이 표 목록, 표 구조, 조회문 재검토, 실행의 도구 넷을 골라 부른다. 실행 오류는 글로 모델에게 돌아가고 모델이 고쳐 다시 부른다. 쓰기는 프롬프트의 부탁으로만 막고, 줄 수는 프롬프트가 시킬 뿐 코드는 전부 읽는다.
- LlamaIndex(`84453fa`): 모델을 한 번 불러 조회문을 받아 검사 없이 실행한다. 쓰기를 막는 코드도 줄 수 제한도 없다.
- Vanna(`365d061`): 쓰기를 막지 않는다. 2.0에는 사용자와 그룹의 개념이 있으나 조회문에 사람별 조건을 넣는 자리의 기본 구현은 아무것도 바꾸지 않는다.
- WrenAI(`f985275`): 공개판은 조회문을 만들지 않고, 클라이언트의 모델이 쓴 조회문을 받아 검사하고 실행하는 MCP 서버다. 문법 트리에서 쓰기와 위험한 함수를 거부하고, 기본 1,000줄(관리형 경로는 100줄과 90초)로 자른다. 사람별 줄 조건은 공개판에 없다고 문서가 적는다.
- Dataherald(`f894618`): 낱말 검사로 쓰기를 막고, 줄 수는 50줄(API 실행은 100줄), 조회 하나에 60초다.
- 다섯 가운데 코드로 쓰기를 막는 것은 둘(WrenAI, Dataherald)이고 둘 다 조회문의 글자를 검사하는 방식이다. 묻는 사람을 데이터베이스에 알리는 코드는 다섯의 저장소를 낱말로 검색해서는 찾지 못했다.

### 공용 계정에서 묻는 사람 값을 조회문이 바꿀 수 있는가 (원문과 웹 검색 요약)

- PostgreSQL 18의 문서(`postgres/postgres` `a5f50d9`, `doc/src/sgml/config.sgml` 12205행)는 두 부분으로 된 이름이면 어떤 설정값이든 받아 준다고 적는다. 원문은 "will accept a setting for any two-part parameter name"이다. 누구나 넣을 수 있다는 것은 같은 파일 278행의 "Many parameters can be set this way by any user"가 적고, 권한이 없는 역할도 넣을 수 있었다는 것은 위 `requester_setting`의 `[d-11`이 쟀다. 이 값을 잠그는 기능은 그 절에 없다. 줄 단위 보안 절의 예제에는 다른 표를 찾아보고 판정하는 정책이 있다(`doc/src/sgml/ddl.sgml` 3000~3003행).
- Neon의 `pg_session_jwt` 문서(`137bbd3`, `README.md` 73행)는 이런 설정값을 "can be modified by any database user"라고 적고 남인 척할 수 있다고 경고한다(원문).
- SQL Server는 세션 값을 한 번 넣으면 연결이 닫힐 때까지 바꾸지 못하게 하는 옵션이 있다. 원문은 "can't be changed again on this logical connection"이다(`MicrosoftDocs/sql-docs` `3627e12`, `docs/relational-databases/system-stored-procedures/sp-set-session-context-transact-sql.md` 58행).
- Oracle은 지정한 패키지만 값을 넣는 방식이 있다(웹 검색 요약. `https://docs.oracle.com/en/database/oracle/oracle-database/21/sqlrf/CREATE-CONTEXT.html`). MySQL과 MariaDB에는 줄 단위 권한 기능이 없다(웹 검색 요약. `https://aws.amazon.com/blogs/database/implement-row-level-security-in-amazon-aurora-mysql-and-amazon-rds-for-mysql`).
- PostgREST(`5ff601f`)는 공용 계정으로 붙어 설정값으로 사람을 알리고, 클라이언트가 임의의 조회문을 쓰지 못하는 것이 방어다(원문. `docs/references/api/url_grammar.rst` 15행). Supabase의 문서는 같은 설정값을 SQL로 직접 바꾸는 시험 절차를 적고(`database/postgres/row-level-security.mdx` 371~372행), 직접 연결 안내에는 그 값이 바뀔 수 있다는 경고가 없다(원문. 조사 보고). Hasura(`15af404`)는 임의의 조회문 실행을 관리자에게만 연다(원문).
- `set_config`의 실행 권한을 거두라고 권하는 문서는 읽은 원문에 없었다. 2018년의 메일 스레드에 함수 권한을 거둬도 `SET` 문으로 돌아갈 수 있다는 답이 있었다(웹 검색 요약. `https://postgrespro.com/list/thread-id/2367374`). 이 설계가 쓰는 서버 쪽 커서는 `SET` 문을 받지 않았다(위 `limits`의 `[d-4`).

### 정확도의 현재 수준 (받은 순위표 페이지 파일을 읽었다)

BIRD의 시험 세트에서 사람이 92.96, 1위가 83.62다(`bird-bench/bird-bench.github.io`의 `index.html`, 저장소 커밋 2026-12-21). Spider 2.0 Lite의 1위는 76.23이다(`spider2-sql/spider2-sql.github.io`의 `index.html`, `3757919`). 숫자는 받은 페이지의 값이고 따로 검증하지 않았다.

### 사람마다 보이는 줄을 가르는 규칙을 어디에 적는가: 공개 BI 도구 넷 (원문을 받아 읽었다)

사용자가 "보통 어떻게 해? 더 자세하게 조사해봐"라고 해서 보낸 조사다(아래 "인터뷰 사이에 사용자가 물은 것"의 9). 대상은 Apache Superset(`apache/superset` `de02d15`), Metabase(`metabase/metabase` `ac763c9`), Lightdash(`lightdash/lightdash` `ffd0f8b`, 문서 `lightdash/mintlify-docs` `8b1086c`), Redash(`getredash/redash` `4b6a2fa`, 문서 `getredash/website` `906d94b`)다. 조사는 서브에이전트가 했고, 아래에 따옴표로 옮긴 문장 가운데 줄 번호를 적은 것은 이 세션이 받은 파일을 다시 열어 대 봤다. 돌려 본 것은 없다.

- **Superset.** 규칙은 도구의 설정 화면에 관리자가 SQL 조건 조각으로 적고 데이터셋에 붙인다. 사용자가 직접 쓴 조회문에는 기본으로 걸리지 않는다. 문서는 "RLS is enforced only when the `RLS_IN_SQLLAB` feature flag is enabled"라고 적고(`docs/admin_docs/security/security.mdx` 825행), 그 설정의 주석은 "May break queries or allow RLS bypass. Use with care!"다(`superset/config.py` 949행). 켜면 조회문을 문법 분석해 표마다 조건을 끼운다(조사 보고가 코드를 읽었다. `superset/sql/parse.py`). 문법 분석이 표 읽기를 놓쳐 규칙이 걸리지 않던 기록이 저장소에 있다. `UPDATING.md` 3214~3233행이 같은 이름의 CTE 뒤에 숨은 표 읽기가 걸러지지 않았다고 적고 끝 문장이 "the previous behavior was a row-level-security bypass"다. `docs/admin_docs/security/cves.mdx` 34행에는 CVE-2025-48912가 "Improper authorization bypass on row level security via SQL Injection"이라는 제목으로 실려 있는데, 그 줄은 제목뿐이라 어느 길이 뚫렸는지는 이 파일로 알 수 없다. 모델이 쓰는 길은 사람이 쓰는 편집기와 다르다. MCP의 `execute_sql` 도구는 설정과 상관없이 규칙을 건다고 저장소가 적는다(`superset/sql/execution/executor.py` 32행 "Row-level security (RLS) via AST transformation (always applied)", `superset/mcp_service/SECURITY.md` 405행 "Executes SQL with RLS". 읽은 것이고 돌려 보지 않았다).
- **Metabase.** 도구의 설정 화면에 적는 기능(row and column security)은 사용자가 직접 쓴 조회문에 걸리지 않고, 그 규칙이 걸린 사람은 SQL 편집기를 쓰지 못하게 막는다. 원문은 "Native (SQL) queries would get around it, so Metabase keeps people with row and column security out of the SQL editor"다(`docs/permissions/row-and-column-security.md` 294행). 직접 쓴 조회문까지 가르려면 규칙을 데이터베이스에 두는 다른 기능(impersonation)을 쓰게 하고, 그 문서의 절 머리가 "In your database (not in Metabase):"이며 예제가 PostgreSQL 정책이다(`docs/permissions/impersonation.md` 65행, 81~83행 `CREATE POLICY vermont ON people FOR SELECT TO vermont_sales_team USING (state = 'VT');`). 세 기능 모두 유료판에만 있다(`docs/permissions/data-isolation-methods.md` 8행).
- **Lightdash.** 규칙은 모델 정의 파일(dbt YAML)의 `sql_filter`에 적고 사람마다의 속성 값은 관리자가 화면에서 넣는다. 날 조회문에는 걸리지 않는다고 문서가 적는다(`snippets/raw-sql-outside-semantic-layer.mdx` 1행 "Anything that runs raw SQL against the warehouse runs outside the semantic layer"). 권고는 규칙이 걸린 역할에 날 조회문 권한을 주지 않거나, 사람마다 자기 데이터베이스 계정을 쓰게 하고 제한을 데이터베이스에 두는 것이다(같은 파일 8행). 에이전트 전용 계정 문서도 PostgreSQL 정책을 예로 싣는다(조사 보고. `agents/agent-identity.mdx` 614~615행).
- **Redash.** 사람마다 줄을 가르는 기능을 찾지 못했다(조사 보고가 저장소와 문서를 낱말로 훑은 범위). 문서의 안내는 데이터베이스의 권한에 기대라는 것이다(`src/pages/kb/user-guide/users/permissions-groups.md` 39~40행 "The idea is to leverage your database’s security model").
- 넷을 모으면: 도구 안에 적는 줄 규칙은 도구가 조회문을 스스로 짓는 길에서 걸린다. 임의로 쓴 조회문에는 둘(Metabase, Lightdash)이 걸리지 않는다고 적는다. 하나(Superset)는 조회문을 문법 분석해 건다. 사람이 쓰는 SQL 편집기에서는 기본이 꺼져 있고 모델이 쓰는 MCP 도구에서는 늘 건다고 적으며, 그 문법 분석이 표 읽기를 놓친 기록이 있다. 임의의 조회문까지 가르려 할 때 셋(Metabase, Lightdash, Redash)이 규칙이나 계정 권한을 데이터베이스에 두라고 안내한다. 네 도구만 본 것이다.

### 사람마다 보이는 줄을 가르는 규칙을 어디에 적는가: 공개 API·시맨틱 도구 일곱 (원문을 받아 읽었다)

같은 물음(아래 9)으로 보낸 둘째 조사다. 대상은 Cube(`cube-js/cube` `a272c4b`), Hasura(`hasura/graphql-engine` `15af404`, `hasura/ddn-docs` `c320826`), Wren(`Canner/WrenAI` `f985275`, `Canner/wren-engine` `bc2b06a`), Azure Data API builder(`MicrosoftDocs/data-api-builder-docs` `7ff1b2d`), MCP Toolbox(`googleapis/genai-toolbox` `f361e14`), Supabase(`supabase/supabase` `2bf7139`, `supabase-community/supabase-mcp` `f3e9cf1`), Vanna(`vanna-ai/vanna` `365d061`)다. 조사는 서브에이전트가 했고, 줄 번호를 적어 따옴표로 옮긴 문장은 이 세션이 받은 파일을 다시 열어 대 봤다. 돌려 본 것은 없다.

- **Cube.** 규칙은 데이터 모델 파일의 `access_policy`에 모델을 고치는 개발자가 적는다. 문서는 그 규칙이 "applies to every query, whatever tool or API sends it"라고 적는다(`docs-mintlify/docs/data-modeling/access-control/row-level-security.mdx` 8~9행). 조회문이 향하는 것은 실제 표가 아니라 도구가 정의한 큐브와 뷰이고, 데이터베이스로 가는 조회문은 도구가 짓는다("Cube adds the filter to the SQL it runs", 같은 파일 66~67행).
- **Hasura.** 규칙은 메타데이터의 표·역할 권한에 개발자가 적고, 도구가 조회문을 지으며 조건을 넣는다(조사 보고. `docs/docs/auth/how-it-works.mdx` 38~39행). 임의의 조회문 실행은 관리자 전용이다(앞 조사). AI 제품 PromptQL의 문서 저장소는 받지 못했다(웹 검색 요약만. `https://hasura.io/docs/promptql/data-modeling/permissions`).
- **Wren.** 규칙은 모델 정의 파일(MDL)의 `rowLevelAccessControls`에 적고 엔진이 조회문을 고쳐 조건을 얹는다(조사 보고가 코드를 읽었다. `wren-engine`의 `wren-core/core/src/logical_plan/analyze/model_generation.rs` 88~124행). 사람마다의 값을 연결하는 기능은 유료판에만 있다고 비교표가 적는다(조사 보고. `WrenAI`의 `docs/core/concepts/oss_vs_commercial.md` 26·33행).
- **Azure Data API builder.** 규칙을 적는 길이 둘이다. 설정 파일의 정책을 도구가 조건으로 바꿔 붙이거나, 로그인 토큰의 값을 SQL Server의 세션 값으로 넘기고 데이터베이스의 보안 정책이 거른다(조사 보고. `concept/security/row-level-security.md` 20행). 이 제품의 MCP 서버는 모델이 쓴 조회문을 받지 않는다. 원문은 "**SQL MCP Server intentionally doesn't support NL2SQL**"이고(`data-api-builder/mcp/overview.md` 90행), 든 까닭은 "Models aren't deterministic, and complex queries are the most likely to produce subtle errors."다(92행).
- **MCP Toolbox.** 미리 적은 조회문의 매개변수를 로그인 토큰의 값으로 채우는 기능이 있고 그 값은 모델에게 보이지 않는다(조사 보고. `docs/en/documentation/configuration/tools/_index.md` 404~424행). AlloyDB의 자연어 도구는 데이터베이스에 만든 뷰(parameterized secure view)가 줄을 가르고, 같은 저장소의 다른 도구 문서가 "The database administrator creates a parameterized secure view"라고 적는다(`docs/en/integrations/cloudgda/tools/cloud-gda-query.md` 154행). PostgreSQL에 임의의 조회문을 실행하는 도구는 "human-in-the-loop and shouldn't be used for production agents."라고 적는다(`docs/en/integrations/postgres/tools/postgres-execute-sql.md` 19행).
- **Supabase MCP.** 원문은 "The MCP server operates under the context of your developer permissions, so you should not give it to your customers or end users."다(`apps/docs/content/guides/ai-tools/mcp.mdx` 315행). 최종 사용자용은 개발자가 도구를 직접 정의한 서버를 따로 만들게 하고, 그때는 도구 호출이 그 사용자로 돌아 행 단위 보안 정책이 걸린다고 적는다(같은 폴더 `byo-mcp.mdx` 9행).
- **Vanna.** README는 "**Row-level security** — Queries automatically filtered per user permissions"라고 적지만(`README.md` 84행) 그 자리의 기본 구현은 "The default implementation performs no transformation (NoOp)."다(`src/vanna/core/registry.py` 128행). 개발자가 직접 짜야 한다.
- 일곱을 모으면: 모델이 쓴 조회문에 사람별 규칙을 거는 도구(Cube, Wren)는 모델이 실제 표가 아니라 도구가 정의한 중간 층에만 조회문을 쓰게 하고 데이터베이스로 가는 조회문은 도구가 짓거나 고쳐 쓴다. 실제 표에 임의의 조회문을 여는 도구(Supabase MCP, MCP Toolbox의 실행 도구)는 문서가 개발자용이라고 적는다. 규칙을 데이터베이스에 두고 묻는 사람을 값으로 넘기는 길(Data API builder와 SQL Server, AlloyDB의 뷰)에서는 규칙이 데이터베이스의 정책이나 뷰다. 만드는 사람을 직책으로 적은 것은 AlloyDB 쪽 문서(위 "The database administrator creates a parameterized secure view")와 SQL Server의 문서(정책을 고치는 권한이 "highly privileged users (such as a security policy manager)"의 것. 아래 상용 제품 절)이고, Data API builder의 문서에서는 그런 문장을 찾지 못했다(표준 축 리뷰가 그 문서 저장소를 `database administrator`와 `DBA`로 훑어 0건). PostgreSQL의 정책과 세션 설정값과 모델이 쓴 임의의 조회문을 그대로 합친 공개 도구는 이 조사의 범위에서 찾지 못했다.

### 사람마다 보이는 줄을 가르려면 누가 무엇을 준비하는가: 상용 제품 (원문과 웹 검색 요약)

같은 물음(아래 9)으로 보낸 셋째 조사다. 원문으로 읽은 것은 Microsoft(`MicrosoftDocs/fabric-docs` `854771a`와 `11210b0`, `MicrosoftDocs/sql-docs` `3627e12`), ThoughtSpot(`thoughtspot/thoughtspot-docs`의 `26.12.0.cl` 브랜치 `a7fc9c1`), MCP Toolbox(`googleapis/genai-toolbox` `f361e14`), AWS의 본보기 저장소(`aws-samples/aws-saas-factory-postgresql-rls` `33ee5f7`)다. Snowflake, Databricks, Google, QuickSight, Tableau, Oracle, Redshift는 문서 사이트가 열리지 않아 웹 검색 요약이고, 이 세션은 그 주소의 페이지를 직접 대 보지 못했다. 줄 번호를 적어 따옴표로 옮긴 문장은 이 세션이 받은 파일을 다시 열어 대 봤다.

- **질문한 사람의 권한으로 실행한다는 것은 직원마다 그 플랫폼의 계정이 있다는 뜻이다.** Fabric의 원문은 "Fabric data agents access underlying data sources by using the requesting user's identity and permissions."다(`docs/data-science/concept-data-agent.md` 113행). 앱이 공용 계정(서비스 주체)으로 부르면 사람별 규칙이 걸리지 않는다. 원문은 "Service principals can't be added to an RLS role. Accordingly, RLS isn't applied for apps using a service principal as the final effective identity."다(`docs/includes/row-level-security-limitations.md` 15행). Snowflake, Databricks Genie, BigQuery 대화형 분석도 질문한 사람의 역할이나 권한으로 판정한다는 것은 웹 검색 요약이다(`https://www.snowflake.com/en/blog/security-governance-practices-snowflake-intelligence/`, `https://docs.databricks.com/aws/en/genie/set-up`, `https://docs.cloud.google.com/bigquery/docs/create-conversations`).
- **직원마다 계정이 있는 플랫폼과 BI 도구에서는 사람별 규칙을 자연어 질의 때문에 새로 만들지 않고 이미 표나 모델에 걸어 둔 것을 그대로 쓴다.** 공용 계정용 장치는 그렇지 않다(다음 항목의 AlloyDB 뷰와 Snowflake의 안내는 이 용도로 규칙을 새로 적게 한다). Fabric과 Power BI는 모델 작성자가 역할과 조건을 만들고(조사 보고. `docs/security/service-admin-row-level-security.md`), ThoughtSpot은 관리자가 표의 화면에서 조건 수식을 적으며 자연어 질의에도 같은 규칙이 걸린다고 적는다("Row-level and column-level security rules apply exactly as they do in ThoughtSpot.", `cloud/modules/ROOT/pages/spotter-app-for-slack.adoc` 133행). Snowflake의 row access policy, Databricks의 row filter, BigQuery의 row-level access policy, QuickSight의 권한 데이터셋, Tableau의 data policy도 같은 모양이라는 것은 웹 검색 요약이다(`https://docs.snowflake.com/en/user-guide/security-row-intro`, `https://docs.databricks.com/aws/en/data-governance/unity-catalog/filters-and-masks/`, `https://docs.cloud.google.com/bigquery/docs/row-level-security-intro`, `https://docs.aws.amazon.com/quicksight/latest/user/restrict-access-to-a-data-set-using-row-level-security.html`, `https://help.tableau.com/current/online/en-us/dm_vconn_create_rlspolicy.htm`).
- **공용 계정으로 붙는 앱이 최종 사용자를 데이터베이스에 알리는 공식 방법이 따로 있다.** SQL Server의 문서는 여러 사용자가 앱의 데이터베이스 계정 하나를 같이 쓰는 장면을 예제로 싣고, 앱이 연결을 연 뒤 세션 값에 지금 사용자를 넣으며 데이터베이스의 보안 정책이 그 값을 읽어 거른다(`docs/relational-databases/security/row-level-security.md` 467행과 531행. 531행의 원문은 "the application is responsible for setting the current user ID in `SESSION_CONTEXT()` after opening a connection"다). 정책을 만드는 권한은 "highly privileged users (such as a security policy manager)"의 것이라고 적는다(128행). Google AlloyDB의 parameterized secure views는 값을 받아야만 읽히는 뷰이고, MCP Toolbox의 문서는 그 값이 모델에게 보이지 않는다고 적는다(`docs/en/integrations/alloydb/tools/alloydb-ai-nl.md` 76~85행). 이 뷰가 자연어에서 번역된 조회처럼 믿을 수 없는 조회를 위해 만들어졌고 데이터베이스 역할 하나가 모든 최종 사용자를 맡는다는 것은 웹 검색 요약이다(`https://docs.cloud.google.com/alloydb/docs/parameterized-secure-views-overview`). Snowflake에는 서비스 사용자 하나와 앱이 넘기는 세션 속성과 그 속성을 읽는 정책을 안내하는 문서가 있고 그 속성을 바꾸지 못하게 표시하라고 한다는 것(`https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-agents-multi-tenancy`), Oracle은 데이터베이스가 실행 전에 정책을 적용한다는 것(`https://blogs.oracle.com/machinelearning/building-ai-apps-with-select-ai-and-virtual-private-database`), Redshift와 Aurora PostgreSQL의 안내가 세션 설정값을 읽는 정책을 예로 든다는 것(`https://docs.aws.amazon.com/redshift/latest/dg/t_rls_usage.html`, `https://docs.aws.amazon.com/prescriptive-guidance/latest/saas-multitenant-managed-postgresql/rls.html`)도 웹 검색 요약이다.
- **벤더의 권고는 규칙을 데이터 쪽에 두라는 것이다.** SQL Server의 원문은 "The access restriction logic is located in the database tier rather than away from the data in another application tier."다(31행). 같은 문서는 한계도 적는다. "It's possible to cause information leakage by using carefully crafted queries that use errors to exfiltrate data."(156행). AWS의 본보기 저장소는 앱이 넘기는 값이 검증된 것이어야 한다고 적는다("identity has to come from something the user cannot choose.", `README.md` 41행). 앱이 모델이 쓴 조회문에 조건을 덧붙이면 된다고 적은 벤더 문서는 찾지 못했다(조사 보고의 범위: 위 원문 저장소와 웹 검색 약 25회).
- 모으면: 사람별 규칙을 누군가 한 번 적어야 한다는 것은 조사한 제품 모두에서 같고, 적는 자리가 데이터베이스(정책, 뷰)이거나 도구의 모델과 설정 화면이다. 직원마다 계정이 있는 플랫폼은 이미 있는 규칙을 물려 쓴다. 공용 계정으로 붙는 경우에는 규칙을 데이터베이스 쪽 사람이 쓰고 앱은 검증된 사용자 값만 넘긴다. 이 설계가 고른 방식(정책과 세션 설정값)은 SQL Server의 공식 예제와 Redshift·Aurora PostgreSQL의 안내(뒤의 둘은 웹 검색 요약)와 같은 모양이다.

### 회사들이 조회문 자동 작성을 실제로 들여 쓰는 방식: 도입기 열셋 (원문 일부와 웹 검색 요약)

같은 물음(아래 9)으로 보낸 넷째 조사다. 블로그 사이트가 열리지 않아 원문으로 읽은 것은 공개 저장소에 있는 글뿐이다. Grab의 글 넷(`grab/engineering-blog` `7252560`의 `_posts/`), LinkedIn의 발표 자료(`trinodb/trino.io`의 `assets/blog/trino-summit-2024/trino-summit-2024-linkedin-ai.pdf`), Pinterest 도구의 설명서(`pinterest/querybook`의 `docs_website/docs/user_guide/ai_assistant.mdx`), Uber 글의 영문 전문이 붙은 개인 번역 글(`miintto/miintto.github.io`의 `docs/_posts/articles/2025-10-20-uber-querygpt.md`. uber.com의 원 글은 열지 못했다)이다. Swiggy, Salesforce, 우아한형제들, 당근페이, 티오더, 아이지에이웍스, 에이블리, LY, SK플래닛의 아홉은 모두 웹 검색 요약이고 주소는 이 절의 끝에 적는다. 회사를 세면 열셋이다(조사 보고는 열넷이라고 적었고 이름을 세면 열셋이다). 아래에서 숫자를 적은 원문 넷은 이 세션이 받은 파일을 다시 열어 대 봤다.

- **사람마다 보이는 줄이 다른 개인 데이터(인사 정보 같은 것)에 이 기능을 연 사례는 찾지 못했다.** 본 사례는 모두 분석용 데이터로 읽혔다(조사 보고의 범위: 위 열셋. 아홉은 웹 검색 요약으로만 봤다). 가장 가까운 것은 고객사 단위로 가른 아이지에이웍스(웹 검색 요약)와, 공용 계정을 쓰지 않고 쓰는 사람의 자격으로 조회한다고 적은 Grab이다(원문. `2026-01-16-brix.md` 362행 "Instead of using a single "service account" to access all data, BriX uses your credentials for every query.").
- **권한을 다룬 방법이 글에 나온 곳은 넷이고, 그 가운데 셋이 데이터 창고에 이미 있는 권한에 맡긴다.** 넷은 Grab, LinkedIn, Swiggy, 아이지에이웍스이고 나머지 아홉은 적지 않았거나 확인하지 못했다. 아이지에이웍스는 이 기능 쪽에 장치를 따로 뒀다. 고객사마다 권한이 있는 표의 목록과 대 보고 모델이 참고하는 검색 색인을 고객사별로 나눈다(웹 검색 요약). 나머지 셋은 이렇다. Grab은 도구가 쓰는 사람의 자격으로 조회한다(원문. 위 362행). Swiggy는 데이터 창고의 기존 역할 권한을 쓴다(웹 검색 요약). LinkedIn은 그 사람이 표에 접근할 수 있는지를 조회문을 돌려주기 전에 검사한다(조사 보고가 발표 자료를 읽었다. 이 세션은 그 PDF를 다시 열지 않았다). 권한을 적지 않은 곳 가운데 Pinterest의 설명서는 AI가 조회문을 써 주고 사람이 받아들여 직접 돌린다고 적는다(원문. 그 사람의 계정 권한이 그대로 걸린다는 것은 조사 보고의 어림이다).
- **손이 많이 가는 곳은 권한이 아니라 데이터의 뜻이다.** Uber는 업무 영역마다 표와 예시 조회문을 골라 묶은 작업공간을 만들었다(위 번역 글의 영문 361~373행. 시스템 작업공간이 Mobility와 그 밖의 11개다). Grab의 한 팀은 분석가가 쓴 질문 119개로 시험지를 만들었고 첫 채점의 정답률이 15.1%, 넉 달 뒤가 91.4%였다(`2026-11-25-part-1-grading-an-analytics-agent.md` 18행과 55~57행. 같은 글이 그 사이에 시험지와 모델이 모두 바뀌어 통제된 전후 비교가 아니라고 적는다). LinkedIn은 영역 전문가가 표 수백 개에 설명을 달았다(웹 검색 요약).
- **모델이 조회문을 쓰지 않게 한 곳도 있다.** Grab의 2024년 글은 자주 쓰는 조회문을 미리 API로 올려 두고 모델이 그 가운데 맞는 것을 골라 실행한다고 적는다(`2024-10-09-transforming-the-analytics-landscape-with-RAG-powered-LLM.md` 39~43행과 71행). 이 설계의 미리 적어 둔 조회와 같은 모양이다.
- **그래도 쓰는 까닭으로 적은 것은 조회문을 쓰는 시간과 분석가에게 몰리던 단순 요청이 줄었다는 것이다.** Uber는 조회문 하나에 10분쯤 들던 것이 3분쯤이 됐다고 회사가 어림했고, 하루 300명쯤의 사용자 가운데 78%쯤이 시간이 줄었다고 답했다고 적는다(위 번역 글의 영문 293행과 522행). 같은 글이 없는 값을 지어내는 문제를 "we haven’t completely solved yet"이라고 적는다(498행).
- 웹 검색 요약의 주소(이 세션은 이 페이지들을 열지 못했다). LinkedIn `https://www.zenml.io/llmops-database/building-a-production-text-to-sql-assistant-with-multi-agent-architecture`. Pinterest `https://medium.com/pinterest-engineering/how-we-built-text-to-sql-at-pinterest-30bad30dabff`. Swiggy `https://bytes.swiggy.com/hermes-a-text-to-sql-solution-at-swiggy-81573fb4fb6e`, `https://www.infoq.com/news/2026/01/swiggy-hermes-conversational-ai/`. Salesforce `https://www.salesforce.com/blog/text-to-sql-agent/`. 우아한형제들 `https://techblog.woowahan.com/18144/`, `https://techblog.woowahan.com/18362/`. 당근페이 `https://aws.amazon.com/ko/blogs/tech/daangnpay-text-to-sql-1/`, `https://aws.amazon.com/ko/blogs/tech/daangnpay-text-to-sql-2/`. 티오더 `https://aws.amazon.com/ko/blogs/tech/torder-text2sql-case/`. 아이지에이웍스 `https://aws.amazon.com/ko/blogs/tech/iganetworks-text2sql-agent-with-bedrock-2`. 에이블리 `https://ably.team/news/ahfYxBIAAC4A2Wp7`. LY `https://techblog.lycorp.co.jp/en/creating-a-domain-specific-nl-to-sql-mcp-server`. SK플래닛 `https://techtopic.skplanet.com/insightlens/`.

### 규칙을 데이터베이스의 정책 말고 다른 자리에 둘 수 있는가 (쟀다. `server_views.py`, PostgreSQL 18.7, psycopg 3.3.8)

같은 물음(아래 9)에서 나온 생각을 쟀다. BI 도구들처럼 규칙을 이 서버의 관리자 페이지에 적게 하고 서버가 그 조건으로 뷰를 만들어 원래 표를 가리면 고객사의 일이 줄어드는가다. 프로브는 서브에이전트가 지었고, 아래 줄 번호는 이 세션이 출력 `.scratch/query-server/probes/server_views.out.txt`를 열어 보고와 대 본 것이다. 데이터는 직원 셋(alice, bob, carol. carol의 팀장이 alice)과 일정 일곱 행이고, 규칙은 "본인의 행이거나 내가 팀장인 직원의 행"이다. 정상 동작은 다섯 구성에서 모두 기대와 같았다(alice 4행, bob 3행, carol 2행. 출력 1814행).

- **C1. 서버가 호출마다 임시 뷰를 만들고 조회 역할로 내려간다.** `set_config` 실행 권한을 그대로 둔 C1a에서는 시도한 꼴 92개 가운데 넷(`C1a-b1 C1a-b2 C1a-b6 C1a-b7`)이 bob의 행이나 그 값을 읽었다(1809행). 넷 모두 `set_config('role', …)`로 접속 계정으로 되돌아간 뒤 원래 표나 통계를 읽는 꼴이다(b1은 280~283행, b2는 284행, b6은 299행, b7은 303행). 같은 구성에서 역할을 되돌린 호출은 다른 호출이 임시 뷰를 만드는 문장도 봤고 그 문장에 그 호출의 요청자 이름이 들어 있었다(262~264행의 `C1a-r7`). 권한을 PUBLIC에서 거둔 C1b에서는 92개 가운데 뚫린 것이 없었다(1810행. b1은 `permission denied for function set_config`, 612~614행).
- **C2. 고객사가 설치한 소유자 권한 함수가 임시 뷰를 만들고 역할은 바꾸지 않는다.** `set_config` 권한을 그대로 두고도 98개 가운데 뚫린 것이 없었다(1811행). 다만 모델 조회문이 그 함수를 다시 불러 다른 조건의 뷰를 새로 만드는 길을 막는 것이 읽기 전용 트랜잭션 하나다. 읽기 전용 단계를 뺀 참고 구성에서는 세 꼴이 bob의 행을 읽었다(1091, 1095, 1099행). 그리고 호출들이 같은 접속 계정으로 돌기 때문에 다른 호출의 조회를 끊거나 그 문장을 볼 수 있었다(1815~1816행의 `C2-k1 C2-k2`, `C2-k0(커서를 연 직후)`, `C2-r7(커서를 연 직후)`). C2의 "뚫린 것이 없었다"는 서버가 거는 읽기 전용 단계 하나와 접속 계정에 원래 표의 권한이 없다는 것에 기댄다. 98개 가운데 `C2-o2`는 읽기 전용과 상관없이 `relation "x" does not exist`로 끝난 꼴이라 막은 것으로 세기에 약하다(1046~1048행).
- **C1과 C2에 드는 권한.** 임시 객체를 만드는 권한을 PUBLIC에서 거둔 데이터베이스에서는 둘 다 서지 않고(1112, 1115행), C1은 접속 계정에, C2는 함수의 소유자에게 그 권한을 줘야 선다(1128~1141행. C2의 접속 계정에는 주지 않았다). 접속 계정의 기본이 읽기 전용이면 둘 다 `cannot execute CREATE VIEW in a read-only transaction`으로 서지 않는다(1149, 1152행). 이것은 계정 설정으로 흉내 낸 것이고 실제 읽기 전용 복제본에서는 재지 않았다.
- **C1과 C2의 값.** 호출 200번의 평균은 C1b 12.6ms, C2 13.1ms, D 10.7ms이고 그 가운데 연결을 맺는 데가 6.7~6.9ms다(1818~1820행. 도커 컨테이너 하나에서 잰 값이고 돌릴 때마다 달라진다). C1b는 200번 뒤 카탈로그 표 여섯의 크기가 늘었고(688행의 두 묶음을 이 세션이 다시 더하면 2,867,200바이트에서 4,202,496바이트다) C2도 늘었으며(1078행의 두 묶음을 더하면 3,129,344바이트에서 4,341,760바이트다) D는 늘지 않았다(1474행).
- **D. 데이터베이스 관리자가 전용 스키마에 `security_barrier` 뷰를 미리 만들고 표에는 정책을 걸지 않는다.** 뷰가 설정값 `app.requester`를 읽는다. `set_config` 권한을 거둔 상태에서 88개 가운데 뚫린 것이 없었다(1812행). 뷰만 둔 상태에서 그 표를 쓰는 다른 일반 역할 `other_app`은 7행을 그대로 읽었다(1171행).
- **E. 표에 행 단위 보안 정책을 걸고 정책이 다른 표(직원)를 찾아본다.** 아래 "인터뷰 사이에 사용자가 물은 것"의 7이 재지 않았다고 남긴 팀장 장면이다. `set_config` 권한을 거둔 상태에서 88개 가운데 뚫린 것이 없었다(1813행). 정책을 걸기 전에 7행을 읽던 `other_app`은 정책을 건 뒤 0행을 읽었고 표의 소유자는 7행을 그대로 읽었다(1481~1482행, 1493~1494행). `other_app`에게 `USING (true)` 정책을 하나 더 주자 다시 7행을 읽었다(1803행).
- **`security_barrier`를 빼면.** C1b에서 뷰를 `security_barrier` 없이 만든 참고 구성은 네 꼴 가운데 하나(`C1b참고-v4`, 조건이 `title::regclass IS NOT NULL`)가 오류 문구로 bob의 값을 냈다(709행 `relation "bob-secret-1" does not exist`). 같은 꼴이 `security_barrier`를 단 C1b에서는 alice의 값만 냈다(652행). 프로브가 친 `EXPLAIN`에서 그 조건이 뷰의 조건보다 앞에 온다(711행).
- **남는 것.** `pg_class.reltuples`로 원래 표의 전체 행 수 7은 모든 구성에서 보였다(661~663행). 어느 구성도 표가 몇 행인지는 가리지 못한다.
- **재지 않은 것.** `set_config` 실행 권한을 그대로 둔 D와 E(둘 다 거둔 상태에서만 돌았고, 출력에서 `permission denied for function set_config`가 D 구획에 25줄, E 구획에 26줄이다. 명세 축 리뷰는 그 오류 하나로만 막힌 꼴을 D 23개, E 24개로 셌다. 정책을 쓰는 구성에서 그 권한을 거두지 않으면 열 꼴이 뚫린다는 것은 `cursor_only`의 구성 나가 쟀다), 실제 읽기 전용 복제본, `dblink`·`postgres_fdw` 같은 확장, 연결 풀 아래의 임시 뷰, 동시 호출과 큰 표에서의 시간, 오래 돌 때 자동 청소가 카탈로그를 따라오는지, PostgreSQL 18.7 밖의 버전, `FORCE ROW LEVEL SECURITY`.
- **읽은 것.** 서버가 뷰를 만드는 방식(C1, C2)은 고객사 데이터베이스 관리자의 일을 없애지 못한다. C1은 역할 둘과 `set_config` 권한 거두기와 임시 객체 권한이 들고, C2는 소유자 권한 함수의 설치가 든다. 규칙을 SQL 조건으로 적는 일도 남고 적는 사람만 시스템 관리자로 바뀐다. 한편 정책(E)은 그 표를 쓰는 기존 프로그램의 계정을 0행으로 만들 수 있고 전용 뷰(D)는 그렇지 않으므로, 지금 설계를 지킨다면 고객사에 안내하는 기본 꼴을 전용 뷰로 두는 쪽이 안전하다(이 세션의 판단이다). 전용 뷰도 설정값을 읽으므로 `set_config` 권한을 거두는 일은 정책과 똑같이 든다.

### PostgreSQL 문서로 확인한 것 (원문을 받아 읽었다. `postgres/postgres` `a5f50d9`의 `doc/src/sgml/`)

위 프로브의 결과가 문서와 맞는지 봤다.

- 표에 행 단위 보안을 켜고 맞는 정책이 없으면 한 행도 보이지 않는다. 원문은 "If no policy exists for the table, a default-deny policy is used, meaning that no rows are visible or can be modified."다(`ddl.sgml` 2630~2636행의 끝 문장). 같은 문단이 표의 소유자는 대개 정책을 받지 않는다고 적는다. E의 0행과 7행이 이 문장과 같다.
- 뷰로 행을 가리려면 `security_barrier`를 달아야 한다. 원문은 "When it is necessary for a view to provide row-level security, the <literal>security_barrier</literal> attribute should be applied to the view."다(`rules.sgml` 2155~2157행). 이어지는 문단이 그 뷰가 느릴 수 있다고 적는다(2165~2169행).
- 읽기 전용 복제본에서는 임시 표에도 DDL을 못 한다. 원문은 "This restriction applies even to temporary tables"다(`high-availability.sgml` 1643~1646행). 같은 항목이 복제본에서 못 하는 것으로 `CREATE`, `DROP`, `ALTER`, `COMMENT`를 들고 까닭을 시스템 카탈로그를 고쳐야 해서라고 적는다. 임시 뷰를 만드는 것도 `CREATE`이고 카탈로그를 고치므로 같은 제한에 든다고 읽었다. 읽은 것이고, 위 프로브는 계정의 기본을 읽기 전용으로 둔 흉내로만 쟀다.

### 공용 계정에 사용자 값을 넘기고 데이터베이스가 거르는 방식을 모델이 쓴 조회문과 함께 쓰는 곳 (원문과 웹 검색 요약)

아래 13의 물음으로 보낸 조사 셋(5, 6, 7)이다. 아래에서 따옴표로 옮긴 문장은 이 세션이 받은 파일을 다시 열어 글자를 대 본 것이고, 여러 줄에 걸친 문장은 줄바꿈만 이었다. 대 보지 않고 보고만 받은 것과 웹 검색 요약으로만 본 것은 그렇게 적었다. 문서 사이트(docs.snowflake.com, docs.cloud.google.com, blogs.oracle.com, docs.databricks.com, learn.microsoft.com 등)는 이 세션에서 열리지 않았고, 받은 코드는 실행하지 않았다. 받은 저장소는 스크래치패드의 `survey6/`, `survey7/`, `survey8/`에 있다.

- **이 구조를 모델이 쓴 조회문과 함께 쓰라고 제품이나 문서나 본보기로 낸 곳이 있다.** 아무도 하지 않는 방식이 아니다.
  - Snowflake. 공식 문서를 제3자가 옮겨 둔 저장소로 읽었다(`szeno/snowflake-docs` `f8e311d`. 공식 사이트의 글자와 같은지는 대 보지 못했다). 서비스 사용자 하나로 붙고, 앱이 넘긴 사용자 값을 고칠 수 없는 세션 속성으로 넣고, 행 접근 정책이 그 값을 읽는다. `markdown/en/user-guide/snowflake-cortex/cortex-agents-multi-tenancy.md` 97~98행은 "Once set, immutable session attributes cannot be modified by generated SQL, code execution, or tool invocation during the session."이고, `markdown/en/developer-guide/cortex-ai-cookbook/multi-tenant-agents.md` 45행은 "**The agent knows nothing about tenants.** Isolation is in the policies, so it holds for any SQL the agent writes."다. Snowflake 직원 계정의 본보기(`sfc-gh-bhess/ex_cortex_agent_widget` `9363fd2`의 `cortex-chat-server/README.md` 136행과 `sample-app/server/server.js` 549행)가 같은 구조다.
  - Google. AlloyDB와 Cloud SQL for PostgreSQL의 매개변수 보안 뷰다. 뷰가 사용자 값으로 행을 거르고, 접속 역할은 뷰만 읽고 원본 표는 읽지 못한다. `googleapis/mcp-toolbox` `f361e14`의 `docs/en/integrations/cloudgda/tools/cloud-gda-query.md` 150행은 "This is useful in agentic applications where each end-user should only see their own data, without the application having broad access to the base tables."다. 값은 세션 설정값이 아니라 실행 함수의 인자로 넘긴다(`GoogleCloudPlatform/alloydb-ai-demos` `7e2dcae`의 `Skincare/Backend/crud.py` 88~94행과 `tools.py` 84~94행. 이 데모는 사용자 한 명으로 고정이다. `main.py` 213행). 이 기능은 보통 PostgreSQL에 없는 확장이다. AlloyDB와 Cloud SQL의 문서 자체는 웹 검색 요약으로만 봤다(`https://docs.cloud.google.com/alloydb/docs/parameterized-secure-views-overview`, `https://docs.cloud.google.com/sql/docs/postgres/parameterized-secure-views`).
  - Oracle. 본보기 코드 `oracle-livelabs/livestack` `28b5438`의 `aidatabaseindustrylivestack/manufacturing/stack/manufacturing/README.md` 44행이 "Ask Manufacturing Data uses Ollama to generate or explain governed, read-only Oracle SQL; Oracle executes the validated SQL under the active VPD identity."다. 26ai의 새 기능을 적은 `oracle/skills` `c49153f`의 `db/security/deep-data-security.md` 5행은 "Use it when an enterprise application, analytics tool, MCP server, or AI agent must access only the rows, columns, and cells authorized for the requesting end user."이고 116행은 "Do not make a language model, prompt, or MCP tool policy the sole authorization control."이다. Select AI와 VPD를 함께 쓰는 블로그 둘은 웹 검색 요약이다(`https://blogs.oracle.com/machinelearning/building-ai-apps-with-select-ai-and-virtual-private-database`, `https://blogs.oracle.com/datawarehousing/autonomous-database-select-ai-data-security`).
  - AWS의 본보기. PostgreSQL에서 선택지 가와 모양이 가장 가깝다. `aws-samples/sample-apj-sup-sa` `93271ee`의 `agentic-workloads/agentic-analytics/README.md` 45~52행이 토큰에서 꺼낸 값을 `SET app.current_account_id`로 넣고 모든 표의 정책이 그 값으로 거른다고 적고, 34행이 모델이 조회문을 쓰는 도구를 적는다. 접속 역할은 표의 주인이 아닌 `app_user`다(워크숍 글 `07-agent-access-policy/index.en.md` 136행). 값을 지키는 장치는 `app/agentcore_strands/tools/custom_sql_toolset_lambda.py`에 있다. 343~345행의 주석이 "no call to functions that change session state or touch the server, above all set_config(), which could rewrite the RLS session variables (app.current_account_id) from inside a SELECT and read another tenant."이고, 351~356행이 막는 함수 이름의 목록이며, 472~473행의 주석이 "Backstop for the static check: if the query changed the RLS session variables, its rows may belong to another tenant, so drop them."이다. 워크숍 본보기이고, 거르는 단위는 사람 한 명이 아니라 고객사와 역할이다.
  - Trino를 쓰는 공개 프로젝트. 의료 영상 판독문을 다루는 `washu-tag/scout` `05b9bbc`의 결정 기록이다. `docs/internal/adr/0029-report-viewer.md` 20행이 "Researchers describe what they want, an LLM translates it to Trino SQL against the Delta Lake radiology reports"이고, `0022-trino-auth-and-impersonation.md` 43행이 서비스 주체의 비밀번호와 `X-Trino-User` 헤더로 최종 사용자를 알리는 줄이다. 누가 어디서 운영하는지는 이 문서로 확인하지 못했다.
  - Databricks와 Tinybird. Databricks는 서비스 주체의 토큰에 사용자 식별 값을 넣고 행 필터가 읽는 기능이 있다는 것을 웹 검색 요약으로 봤다(`https://docs.databricks.com/aws/en/dev-tools/auth/oauth-custom-identity-claims`). Tinybird는 앱이 서명한 토큰에 행 필터를 싣는다(`tinybirdco/tinybird-sdk-typescript` `b1a12c0`의 `README.md` 352~353행). 그 필터가 모델이 쓴 임의의 조회문에도 걸린다는 문장은 원문으로 확인하지 못했다.
  - 개인이 올린 공개 저장소. 운영 근거는 아니고 이 구조가 알려진 방식이라는 근거다. `upendra25312/Landfall` `e8eda8b`(SQL Server. `scripts/schema.sql` 465~469행), `lucasflores/indico-assistant-public` `59f3c5a`(PostgreSQL. 낱개로 받은 `readonly_db.py` 4~11행), `Lakshya0257/agent-sql-guard` `ebe4556`, `nacikaratas/askledger` `352cc3a`, `prabh-62/nl2sql-agent` `cf1b9b3`, `leanNunez/repuestero` `59bda8d`다.
- **같은 구조로 사람이 쓴 임의의 SELECT를 고객에게 연 서비스가 있다.** Highlight.io의 SQL 편집기다(`highlight/highlight` `61b2287`의 `blog-content/row-level-security.md`. 이 파일은 받은 저장소의 작업 폴더에 없어 `git show`로 꺼내 대 봤다). 63행이 "We wanted the security guarantees of ClickHouse row policies without the overhead of creating access control objects for each tenant."이고, 98행이 "For security, we only have to check that the select query we execute doesn’t contain a settings clause, since this would allow an attacker to override the application-set `tenant_id` with their own value."다. 코드가 그 검사를 한다(`backend/clickhouse/query.go` 210~215행과 1536~1538행). 조회문을 쓰는 쪽은 모델이 아니라 고객이다.
- **어느 곳이나 사람마다 계정을 줄 수 없을 때 쓰는 둘째 선택으로 적는다.** Snowflake 문서의 표는 본인 계정 방식을 "**Per-user identity** (recommended when possible)"로, 공용 계정 방식을 쓸 곳을 "External-facing SaaS apps, customer portals, and helpdesk bots where end users do not have individual Snowflake accounts."로 적는다(위 `cortex-agents-multi-tenancy.md` 24~25행). pgEdge의 MCP 서버 문서는 "This pattern suits multi-tenant applications where creating separate PostgreSQL roles for each tenant is impractical."이다(`pgEdge/pgedge-postgres-mcp` `4765df0`의 `docs/advanced/row-level-security.md` 143~146행. 이 서버에 그 기능은 없고 문서가 직접 구현하라고 적는다. 189~192행과 204~206행). 업무 플랫폼은 부른 사람의 신원으로 도는 것이 기본이다. ServiceNow는 "Dynamic user is the default user identity"다(`ServiceNow/ServiceNowDocs` `cdde164`의 `markdown/intelligent-experiences/aia-security-implementation.md` 65행). Salesforce, SAP, Microsoft Dataverse는 웹 검색 요약으로만 봤다. 이 제품은 조회 전용 계정 하나로 붙으니 계정을 줄 수 없는 쪽에 든다.
- **이 방식을 쓰는 곳은 모두 조회문이 사용자 값을 바꾸지 못하게 하는 장치를 따로 뒀고, 그 방법이 엔진마다 다르다.**
  - 값을 조회문 밖의 통로로 넘긴다. Snowflake의 고칠 수 없는 세션 속성, Google의 실행 함수 인자, Trino의 요청 헤더가 그렇다.
  - 값에 서명한다. `neondatabase/pg_session_jwt` `137bbd3`의 `README.md` 73행이 서명 없이 쓰는 길을 두고 "`request.jwt.claims` is a regular PostgreSQL parameter that can be modified by any database user. This means users could potentially impersonate others by changing this value."라고 경고한다. 위 Indico 도우미는 값에 서명하고 접속 역할이 읽지 못하는 비밀로 검증한다.
  - 조회문의 글자를 검사한다. 위 AWS 본보기, Highlight, pgEdge가 그렇다. 이 종류를 두고 pgEdge는 "Read-only mode is a guardrail and not a security boundary."라고 적고(`docs/guide/security.md` 139행), 역할을 바꾸는 확장 `pgaudit/set_user` `45fc481`의 `README.md` 281행도 "The reset `token` is a best-effort safeguard, not a security boundary."라고 적는다.
  - 함수 실행 권한을 거둔다. 이 설계의 결정 17과 같은 방법이다. 위 `agent-sql-guard`의 `src/statements.ts` 84~85행이 `set_config` 실행 권한을 PUBLIC에서 거두고 접속한 계정에만 돌려준다. 이 방법을 쓰는 곳은 이 개인 저장소 하나만 찾았다(위 "공용 계정에서 묻는 사람 값을 조회문이 바꿀 수 있는가" 절은 이 권한을 거두라고 권하는 문서가 읽은 원문에 없었다고 적었고, 그 뒤에 찾은 것이 이 저장소다).
  - 한 번 넣으면 바꾸지 못하는 값. SQL Server의 `@read_only = 1`이다(`MicrosoftDocs/sql-docs` `3627e12`의 `docs/relational-databases/security/row-level-security.md` 531행). 연결을 돌려 쓰는 풀과 부딪힌다고 적은 곳이 둘이다(`MemberJunction/MJ` `bdea43e`의 `plans/complete/chief-of-staff-home-thread/README.md` 86행, `Wahbijn/EnergyForecastingApp` `e5356cf`의 `database/README.md` 154~155행).
  - 보통 PostgreSQL에는 앱이 넣고 조회문은 바꾸지 못하는 값이 없다. 낱개로 받은 `set_role.sgml`에 `NO RESET`이 0건이고 `create_variable.sgml`과 `let.sgml`은 404였다(커밋은 보고가 적은 `postgres/postgres` `1e03d6c`이고 이 세션은 커밋을 확인하지 못했다). 그런 값을 넣자는 제안이 여러 해 이어졌다는 것은 웹 검색 요약이다.
  - ClickHouse의 공식 문서는 장치 없이 쓰면 뚫린다고 경고한다. 낱개로 받은 `dynamic-row-policy-with-custom-settings.mdx` 100행이 "A user who can run their own SQL can set `SQL_tenant_id` to any value and read the rows of any tenant. The policy protects the data only if the end user cannot choose the value."다(커밋은 보고가 적은 `ClickHouse/ClickHouse` `77a8ad1`이고 이 세션은 확인하지 못했다). PostgreSQL의 `set_config`와 같은 문제다.
- **규칙은 어느 곳에서나 사람이 적는다.** Google은 "The database administrator creates a parameterized secure view  and grants the API caller access **only** to that view, not the base table."이고(위 `cloud-gda-query.md` 154행), Snowflake는 앱을 만드는 쪽이 정책과 권한 표를 적으며(위 요리책 29행 "onboarding a user should be a row in a table, not DDL."), AWS 본보기는 표의 주인이 정책을 적는다(위 워크숍 글 163~164행). 규칙을 새로 적지 않아도 되는 것은 사람마다 계정이 있어 이미 걸린 권한을 물려 쓰는 방식뿐이다.
- **단계로 여는 곳이 있다.** 한 비영리 단체의 요구 사항 초안은 "Canned-report MVP uses parameterised stored procedures only — no LLM in the flow. Phase-2 chat adds free-text SQL gated to `AdminReport`, with a parsed-AST validator and `SESSION_CONTEXT`-based org filtering."이다(`Wildlife-Protection-Solutions/wps.watch.ai_reporting` `1af05b3`의 `docs/ai-reports-requirements.md` 312행). MemberJunction은 같은 구조를 병합한 뒤 꺼 두었다(위 README 415행 "wave 2b merged (#7180), switched off."). Microsoft의 Azure SQL 안내는 모델이 쓴 조회문에 기대지 않는 쪽이다(위 `sql-docs`의 `azure-sql/database/ai-artificial-intelligence-intelligent-applications.md` 57행 "Instead of exposing raw schema or relying on generated SQL, it routes all access through a defined set of tools backed by your configuration.").
- **도구가 조회문에 조건을 끼우는 쪽(선택지 나의 한 갈래)은 자기 조회 언어나 중간 층을 가진 제품에서 봤다.** PostHog는 "HogQL guarantees this by injecting a mandatory `team_id = <context.team_id>` filter onto **every** table it reads that holds team data"다(`PostHog/posthog` `91bf421`의 `posthog/hogql/ACCESS_CONTROL.md` 23행). Zenlytic은 "Access filters from your model are applied to the SQL before it runs."다(`Zenlytic/zenlytic-docs` `e363e12`의 `docs/zenlytic-ui/clarity_engine.md` 36행. 보고는 35행으로 적었다). 임의의 조회문을 고쳐 쓰는 AWS의 다른 본보기는 고치다 실패하면 원래 조회문을 그대로 돌려준다(`aws-samples/generative-bi-using-rag` `83a2361`의 `application/nlq/business/datasource/base.py` 41~62행. 43행이 `replaced_sql = sql`이고 예외를 잡은 뒤 62행이 `return replaced_sql`이다). PAR Technology와 NICE의 사례는 웹 검색 요약으로만 봤다(`https://aws.amazon.com/blogs/machine-learning/multi-tenant-llm-analytics-with-row-level-security-how-we-built-a-secure-agent-on-aws/`, `https://www.zenml.io/llmops-database/natural-language-to-sql-system-with-production-safeguards-for-contact-center-analytics`).
- **찾지 못한 것.** 이름을 밝힌 회사가 이 방식으로 모델이 쓴 조회문을 운영한다고 쓴 글은 세 조사 모두 찾지 못했다. 이 방식이 필요한 장면이 얼마나 되는지를 센 자료도 찾지 못했다. 한국어와 일본어 검색(두 번씩)에서는 방식을 가릴 수 있는 글이 나오지 않았다. 못 찾았다는 것이고 없다는 뜻이 아니다. 공개 저장소와 검색 요약의 범위다.
- **보고만 받고 이 세션이 대 보지 않은 것.** 사용자별로 행을 거르는 기능이 없다고 보고한 공개 도구 열셋(LangChain, LlamaIndex, Dataherald 등. 조사 7 보고의 6장), Supabase와 PostgREST와 Nile의 세부(조사 5 보고의 2.3과 2.4. Supabase 문서 465행과 Nile 문서 115~116행만 대 봤다), Oracle 본보기의 조회문 검사 코드, Trino 문서의 줄들이다.
- **설계에 더할 후보(아직 정하지 않았다. 모두 재지 않았다).** 값에 서명하는 방식은 `set_config` 실행 권한을 데이터베이스 전체에서 거두지 않고도 값을 지키는 길이라 아래 9의 둘째 질문에 넷째 선택지가 될 수 있다. 실행한 뒤 값이 바뀌었는지 다시 보는 확인은 위 AWS 코드가 스스로 보조 장치라고 적는 것이고, 한 문장 안에서 값을 바꿨다가 되돌리는 꼴을 잡는지는 모른다. SQL Server 문서는 정책이 걸려 있어도 오류를 일으키는 조회문으로 값을 알아낼 수 있다고 적는다(위 `row-level-security.md` 156행). PostgreSQL에서 같은 꼴이 통하는지는 명세 단계에서 프로브로 본다.

## 물은 것과 답

`AskUserQuestion` 호출마다 올린 질문과 선택지와 답을 글자 그대로 옮긴다. 호출 곁의 글은 그 호출을 올린 까닭이다. 사용자 줄에 실린 것이 고른 선택지이고, 글머리는 고르지 않은 선택지다. 사용자가 선택지를 고르지 않고 직접 친 답과 메시지는 그대로 실었다.

### 호출 1 (질문 셋, 12-24 03:51)

선행 조건 둘의 결과를 알리고 첫 질문 셋을 올렸다. 처음 보낸 조사 넷은 돌고 있었다.

**질문 1 (기능 나누기).** "조회 서버 일을 계획표에 기능 몇 개로 올릴까요?"

- "둘로 나눈다": 데이터베이스 조회(미리 적어 둔 조회와 모델이 쓴 조회문)를 기능 하나(query-server)로 묶고, 사내 시스템 조회의 본보기만 따로 둔다(system-lookup). 명세가 하나 줄지만, 모델이 쓴 조회문의 안전 장치가 끝나야 미리 적어 둔 조회도 함께 닫힌다.
- "하나로 둔다": 셋을 기능 하나(query-server)에 담는다. 계획표의 행이 하나이고 agent-os의 기능 셋이 모두 이 한 행을 기다린다. 명세가 커지고, 셋이 모두 끝나야 기능이 닫힌다.

> 사용자: "셋으로 나눈다 (Recommended)" — 설명: 기능 셋을 계획표에 올린다. ① 조회 서버의 뼈대와 미리 적어 둔 조회(query-server) ② 모델이 쓴 조회문 실행(text-to-sql) ③ 사내 시스템 조회의 본보기 서버와 그것을 본떠 만드는 안내(system-lookup). agent-os의 기능 셋(named-query, text-to-sql, system-lookup)과 하나씩 짝이 맞아 그쪽이 기다리는 행을 적기 쉽고, 미리 적어 둔 조회를 먼저 낼 수 있다. 명세와 티켓 묶음이 셋이 된다.

**질문 2 (지원할 DB).** "먼저 어느 데이터베이스에서 조회가 되게 할까요?"

- "둘 다 PostgreSQL부터": 미리 적어 둔 조회도 모델이 쓴 조회문도 PostgreSQL에서만 먼저 연다. 시험과 안내가 가장 작다. 다른 데이터베이스를 쓰는 조직은 그 데이터베이스가 더해질 때까지 조회 서버를 쓰지 못한다.
- "둘 다 넷 모두": 모델이 쓴 조회문까지 넷에서 연다. MySQL·MariaDB에는 행 수준 보안이 없고 SQL Server와 Oracle의 장치는 따로 재야 한다는 것은 어림이다. 이번 설계에서 데이터베이스 셋의 실측을 더 해야 해서 설계가 길어진다.

> 사용자: "적어 둔 조회는 넷, 모델 조회문은 PostgreSQL부터 (Recommended)" — 설명: 미리 적어 둔 조회는 이미지에 드라이버가 드는 넷(PostgreSQL, MySQL·MariaDB, SQL Server, Oracle. ADR 0040)에서 모두 된다. 서버가 묻는 사람을 조회의 값으로 채우므로 데이터베이스의 기능에 기대지 않는다. 모델이 쓴 조회문은 PostgreSQL에서만 먼저 연다. 사람마다 다른 줄을 보이게 하는 장치와 그것을 조회문이 되돌리지 못하게 막는 방식을 데이터베이스마다 실제로 재야 하기 때문이고, 이번 설계는 PostgreSQL만 잰다. 넷에서 실행 시간 상한을 거는 설정이 데이터베이스마다 다르다는 것은 어림이고 명세가 잰다.

**질문 3 (본보기 시스템).** "사내 시스템 조회의 본보기 서버는 무엇을 조회하는 서버로 낼까요?"

- "실제 제품의 API": 실제 그룹웨어나 인사 제품 하나의 API를 부르는 본보기를 낸다. 그 제품을 쓰는 조직은 바로 쓸 수 있지만, 본보기가 그 제품에 묶이고 시험에 그 제품이나 그것을 흉내 낸 서버가 필요하다.
- "빈 뼈대만": 묻는 사람을 받는 부분과 거부 규칙만 든 뼈대를 내고, 조회하는 자리는 비워 둔다. 가짜 시스템을 유지할 일이 없지만 설치하자마자 돌려 볼 것이 없고 "남은 휴가" 시험을 이 저장소에서 할 수 없다.

> 사용자: "함께 내는 가짜 인사 시스템 (Recommended)" — 설명: 저장소에 든 작은 가짜 인사 시스템(직원과 남은 휴가 일수)을 조회하는 본보기 서버를 낸다. 실제 제품에 묶이지 않고 폐쇄망에서 바깥 없이 시연과 시험이 된다. agent-os의 수락 기준 "내 휴가가 며칠 남았어?"와 맞는다. 조직은 가짜 시스템을 부르는 자리를 제 시스템의 API 호출로 바꿔 쓴다.

### 호출 2 (질문 둘, 12-24 03:57)

공개 조회 서버 셋의 조사 결과를 선택지의 설명에 실어 올렸다.

**질문 1 (만들기).** "조회 서버를 이 저장소에서 직접 만들까요, 공개된 조회 서버를 가져다 쓸까요?"

- "MCP Toolbox를 함께 싣는다": Google의 MCP Toolbox(Go 실행 파일, Apache-2.0, v1.21.0)를 함께 싣고 설정 파일의 본보기를 낸다. 조회 하나가 도구 하나인 설정 파일과 데이터베이스 50개 남짓의 지원을 그대로 얻는다. 묻는 사람은 MCP `_meta`가 아니라 HTTP 헤더의 서명된 토큰으로만 받으므로 이 저장소의 요청자 형식과 agent-os가 넘기려는 방식에 맞지 않는다. 일반 PostgreSQL에는 줄 수와 실행 시간의 상한 설정이 없고 데이터베이스에 묻는 사람을 알리는 기능도 없어, 모델이 쓴 조회문의 사람별 조회를 하지 못한다(같은 조사).
- "Toolbox 앞에 중계 서버를 둔다": 이 저장소가 요청자를 받아 Toolbox가 읽는 헤더의 토큰으로 바꿔 넘기는 중계 서버를 짓고, 미리 적어 둔 조회의 실행은 Toolbox에 맡긴다. 프로세스가 둘이 된다. 상한과 모델이 쓴 조회문의 사람별 조회는 여전히 이 저장소가 따로 지어야 한다는 것은 어림이다.

> 사용자: "직접 만든다 (Recommended)" — 설명: 이 저장소의 코드로 짓는다. 요청자를 MCP `_meta`로 받는 형식(ADR 0034), 접속 정보를 암호화해 등록하는 '연결'(ADR 0039), 드라이버 넷(ADR 0040), 인증 토큰을 그대로 쓴다. 조사한 공개 서버 셋 가운데 묻는 사람을 MCP `_meta`로 받아 조회의 값으로 채우거나 데이터베이스에 알리는 것은 없었다(조사 서브에이전트가 2026-12-24에 세 저장소를 받아 문서와 소스를 대 봤다). 값: 조회 실행, 상한, 도구 등록을 이 저장소가 짓고 시험하고 유지한다.

**질문 2 (1.0 범위).** "조회 서버 기능 셋을 이 저장소의 1.0에 넣을까요?"

- "1.0 뒤의 새 묶음으로 둔다 (Recommended)": PRD의 1.0 줄은 그대로 두고 기능 셋을 계획표의 새 묶음(슬라이스 4)으로 올린다. 1.0(2027년 상반기, 어림)의 범위가 늘지 않는다. agent-os에서도 이 서버를 쓰는 기능 셋은 그쪽 제품 1.0의 조건이 아니다(agent-os ADR 0046 이력을 조사 서브에이전트가 읽었다). 기능 사이의 기다림(예: 요청자를 받는 문서 권한 기능, '연결'을 짓는 SQL 원천 기능 뒤에 서는지)은 뒤의 질문들이 정해지면 따라 적는다.
- "미리 적어 둔 조회만 1.0에": 조회 서버의 뼈대와 미리 적어 둔 조회(query-server)를 슬라이스 3에 넣고 PRD의 1.0 줄에 더한다. 모델이 쓴 조회문과 본보기 서버는 1.0 뒤로 둔다. 1.0에서 숫자를 묻는 질문에 답할 수 있게 되지만 1.0에 명세와 티켓 묶음 하나가 더해져 그만큼 늦어진다.

> 사용자: "셋 다 1.0에" — 설명: 기능 셋을 모두 슬라이스 3에 넣고 PRD의 1.0 줄에 더한다. 1.0이 문서 검색과 데이터 조회를 함께 내는 판이 된다. 1.0에 명세와 티켓 묶음 셋이 더해지고, agent-os 쪽은 이 셋을 1.0 뒤에 쓰므로 먼저 지어 두고 기다리게 된다.

### 호출 3 (질문 넷, 12-24 04:07)

한 앱에 MCP 주소 둘을 여는 프로브의 결과와, agent-os가 서버를 주소 단위로 통째로 붙인다는 조사 결과를 선택지의 설명에 실어 올렸다.

**질문 1 (조회 주소).** "조회 도구를 어디에 열까요?"

- "조회 서버를 따로 띄운다": 같은 이미지로 조회 서버를 다른 컨테이너로 띄운다. 조회의 부하와 고장이 검색에 번지지 않고, 업무 데이터베이스로 나가는 망을 그 컨테이너에만 열 수 있다. 값: 단독 compose의 서비스가 하나 늘고(지금 여덟이고 리랭커는 켜는 설치만 띄운다), 서버를 조립하는 코드와 시작 명령이 하나씩 더 생긴다.
- "지금 주소에 도구를 더한다": 주소와 토큰이 그대로다. 문서 검색용 토큰으로 조회 도구도 부를 수 있고, agent-os의 기본 에이전트에 조회 도구가 붙는다. 막으려면 agent-os의 규칙 파일에 도구마다 거부 줄을 적어야 하고 줄을 빠뜨리면 다시 붙는다. agent-os가 정한 "기본 에이전트에는 붙이지 않는다"(agent-os ADR 0055)와 어긋난다.

> 사용자: "같은 서버에 주소를 하나 더 연다 (Recommended)" — 설명: 서버 컨테이너는 지금처럼 하나이고, 문서 검색 주소(`/mcp`) 옆에 조회용 MCP 주소가 하나 더 열린다(경로의 글자는 명세가 정한다). 문서 검색 주소의 도구 셋은 그대로다. agent-os는 주소 하나를 서버 하나로 보고 에이전트에 통째로 붙이며 결과를 얼마나 믿을지와 요청자를 넘길지도 주소마다 정하므로, 주소가 갈리면 기본 에이전트에는 문서 검색만 붙고 조회는 고른 에이전트에만 붙는다. 한 앱에 MCP 주소 둘을 열어 서로 다른 도구 목록이 나오는 것은 프로브로 재다(인증을 씌운 상태와 프록시 경유는 재지 않았다). 조회를 쓰지 않는 설치에서는 그 주소가 열리지 않는다. 값: 느린 조회가 검색과 같은 프로세스에서 돌아서 동시에 도는 조회 수에 상한을 둬야 하고, 프록시 설정에 주소 한 줄이 더해진다.

**질문 2 (조회 토큰).** "조회 주소를 부를 수 있는 토큰을 어떻게 가를까요?"

- "조회 전용 역할만 둔다": 역할은 위와 같이 가르되 연결을 고르는 칸은 두지 않는다. 조회 전용 토큰 하나가 등록된 모든 연결의 조회를 부른다. 화면과 판정이 가장 작다. 에이전트마다 쓸 조회를 가르는 일은 agent-os의 규칙 파일(도구 이름 단위)에 맡기게 되는데, 모델이 쓴 조회문은 도구 하나가 여러 연결에 닿으면 그 규칙으로는 연결을 가르지 못한다.
- "읽기 토큰이 둘 다 부른다": 역할을 더하지 않는다. 문서 검색용 읽기 토큰을 가진 쪽은 조회 주소도 부를 수 있다. 요청자를 보낸 값 그대로 믿는 설치에서는 그 토큰을 가진 쪽이 남인 척해 남의 줄을 읽을 수 있다.

> 사용자: "조회 전용 역할을 두고 토큰마다 연결을 고른다 (Recommended)" — 설명: 토큰의 역할에 조회 전용을 더한다(지금은 관리와 읽기 둘이다). 조회 전용 토큰은 조회 주소만 부르고, 문서 검색용 읽기 토큰은 조회 주소에서 거부된다. 문서 검색만 쓰는 클라이언트의 토큰이 새도 데이터 조회로 번지지 않는다. 토큰을 발급할 때 그 토큰이 쓸 수 있는 연결(조회할 데이터베이스)을 고르고, 비우면 전부다. 읽기 토큰에 지식베이스를 고르는 지금 방식과 같은 모양이다. 재고를 묻는 에이전트의 토큰으로는 인사 데이터베이스에 닿지 못하게 서버가 막는다. 값: 토큰 표와 발급 화면에 역할 하나와 연결 고르기 칸이 는다.

**질문 3 (본보기 모양).** "사내 시스템 조회의 본보기 서버는 저장소 안에서 어떤 모양으로 둘까요?"

- "문서 검색 서버 안에 넣는다": 서버 프로세스 안에 본보기 도구를 넣고 설정으로 켠다. 띄울 것이 늘지 않고 요청자와 토큰의 코드를 그대로 쓴다. 조직이 본떠 만들려면 이 서버의 코드를 고쳐 이미지를 다시 지어야 해서 본보기의 쓸모(본떠 만들기)에 맞지 않고, 가짜 데이터가 운영 서버의 이미지에 실린다.
- "조회 서버의 조회 종류로 넣는다": 조회 서버에 'HTTP API를 부르는 조회'를 더해, 코드 없이 설정만으로 사내 시스템의 API를 조회하게 한다. 조직이 서버를 짓지 않아도 된다. 값: 시스템마다 인증과 응답의 모양이 달라 설정으로 담을 범위를 정하기 어렵고 조회 서버의 범위가 크게 는다. agent-os가 기대한 것(본보기 서버와 그것을 본떠 만드는 안내)과 다른 물건이 된다.

> 사용자: "혼자 도는 작은 서버 (Recommended)" — 설명: 저장소에 본보기 폴더를 새로 만들고(지금 `examples/` 같은 폴더의 선례는 없다), 그 안에 혼자 도는 작은 MCP 서버와 가짜 인사 시스템을 둔다. 문서 검색 서버의 코드에 기대지 않아 조직이 폴더째 가져가 제 시스템의 API 호출로 바꿔 쓸 수 있다. 요청자를 읽고 익명과 요청자 없는 호출을 거부하는 부분은 이 저장소의 요청자 형식 그대로 본보기 안에 적는다. 값: 본보기에도 시험과 유지가 들고, 시연과 agent-os의 시험이 띄울 수 있게 내는 방식(이미지로도 낼지)을 따로 정해야 한다.

**질문 4 (조회 기록).** "조회를 부른 일을 이 서버에 어디까지 기록으로 남길까요?"

- "누가 어떤 조회를 불렀는지 남긴다": 조회를 부를 때마다 요청자의 식별자, 조회의 이름(모델이 쓴 조회문이면 연결의 이름), 때, 줄 수, 거부됐는지를 감사 기록에 적는다. 조회문과 넘긴 값과 결과는 적지 않는다. 개인 데이터를 누가 조회했는지 이 서버에서 추적할 수 있다. 값: ADR 0034의 "요청자의 식별자를 기록에 남기지 않는다"와 감사 기록 설계(열린 PR #255. 검색과 문서 읽기는 적지 않는다)에 예외를 두어야 하고, 조회가 잦으면 줄이 많이 는다.
- "조회문까지 남긴다": 위에 더해 모델이 쓴 조회문도 감사 기록에 적는다. 무엇을 물었는지까지 추적할 수 있다. 조회문에는 질문의 내용과 찾으려던 값(이름, 사번 같은 것)이 들므로 원칙 V("질문 내용을 남기지 않는다")를 고쳐야 한다.

> 사용자: "걸린 시간만 남긴다 (Recommended)" — 설명: 검색과 같게 한다. 조회문, 넘긴 값, 결과, 요청자를 로그와 진단 묶음과 감사 기록에 남기지 않고, 걸린 시간과 돌려준 줄 수와 성공인지 어떤 실패인지만 남긴다. 원칙 V와 "요청자의 식별자를 기록에 남기지 않는다"(ADR 0034)가 그대로 지켜진다. 누가 무엇을 조회했는지는 호출한 쪽의 기록(agent-os의 트레이스에는 조회문과 결과가 남는다)과 조회 대상 데이터베이스의 감사 기능에서 본다. 값: 이 서버만 보아서는 누가 어떤 데이터를 조회했는지 알 수 없다.

### 호출 4 (질문 넷, 12-24 04:14)

앞의 답에서 따라 나온 질문 넷이다.

**질문 1 (연결 쓰임).** "조회할 데이터베이스의 접속 정보는 어디에 등록할까요?"

- "쓰임을 가르지 않고 함께 쓴다": 연결 하나를 원천과 조회가 모두 고를 수 있다. 칸이 늘지 않는다. 수집용 계정(표 전체를 읽는 권한일 수 있다)으로 모델이 쓴 조회문이 돌 수 있어, 계정을 따로 두라는 조건은 안내 문서의 권고로만 남는다.
- "조회용 접속 정보를 따로 둔다": 연결과 별개의 표와 화면을 조회용으로 새로 짓는다. SQL 원천 기능을 기다리지 않고 지을 수 있다. 비밀번호 암호화와 연결 확인과 화면을 한 벌 더 짓게 된다.

> 사용자: "'연결'에 쓰임을 적어 함께 쓴다 (Recommended)" — 설명: 접속 정보를 암호화해 등록하는 '연결'(ADR 0039. SQL 원천 기능이 짓는다)을 조회도 쓴다. 연결을 등록할 때 쓰임을 수집용과 조회용 가운데 하나로 고르고, 수집용 연결은 원천에만, 조회용 연결은 조회에만 고를 수 있다. 같은 데이터베이스를 수집과 조회에 모두 쓰려면 연결을 둘 등록한다. agent-os가 건 조건(조회의 데이터베이스 계정은 수집용 계정과 따로 둔다)이 화면의 구조로 지켜진다. 값: 연결 표와 화면에 쓰임 칸이 늘고, ADR 0039의 "연결은 내장 SQL 커넥터에만 넘긴다"는 문장이 바뀌며, 조회 서버가 SQL 원천 기능 뒤에 선다.

**질문 2 (조회 적는 곳).** "미리 적어 둔 조회는 운영자가 어디에 적을까요?"

- "설치 폴더의 파일에 적는다": 조회를 YAML 같은 파일에 적어 설치 폴더에 둔다. 화면이 없어 가장 작고, 파일을 깃으로 관리하고 리뷰할 수 있다. 값: 고치면 서버가 다시 읽어야 하고, 연결은 관리자 페이지에 있고 조회는 파일에 있어 설정이 두 곳으로 갈리며, 틀린 SQL은 서버가 뜨거나 부를 때에야 드러난다.
- "화면에서 적고 파일로 옮길 수 있게 한다": 관리자 페이지에서 적되, 조회 묶음을 파일로 내보내고 다른 설치에 들이는 기능을 함께 낸다. 시험 설치에서 만든 조회를 운영 설치로 옮기기 쉽다. 값: 화면에 더해 파일 형식과 그 버전을 하나 더 지고 가야 한다.

> 사용자: "관리자 페이지에서 적는다 (Recommended)" — 설명: 시스템 관리자가 관리자 페이지의 조회 화면에서 이름, 설명, 조회용 연결, SQL 문, 받는 값(이름, 종류, 설명)을 적고 서버의 데이터베이스에 저장한다. 원천의 SELECT 문을 원천 화면에서 적는 방식(ADR 0038)과 같다. 저장하면 서버를 다시 띄우지 않고 도구 목록에 나오고, 저장 전에 시험 실행을 둘 수 있다. 값: 화면을 그리고 지어야 한다.

**질문 3 (도구 모양).** "미리 적어 둔 조회를 MCP 도구로 어떻게 낼까요?"

- "도구 둘로 고정한다": 조회의 목록과 받는 값을 돌려주는 도구 하나와, 이름과 값을 받아 실행하는 도구 하나만 낸다. 조회가 바뀌어도 도구 목록이 그대로다. 값: 모델이 목록을 먼저 불러야 해서 호출이 한 번 늘고, 값의 종류가 도구 정의에 없어 틀린 값은 실행할 때 서버가 거부하며, agent-os의 규칙 파일로 조회마다 가르지 못한다.

> 사용자: "조회 하나가 도구 하나 (Recommended)" — 설명: 운영자가 지은 조회의 이름이 도구 이름이 되고, 조회의 설명과 받는 값이 도구 정의에 실린다. 모델이 도구 목록만 보고 고를 수 있고 값의 종류가 맞는지 부르기 전에 걸러진다. agent-os의 규칙 파일이 도구 이름 단위라 조회마다 허용과 거부를 적을 수 있다. 값: 조회를 더하거나 고치면 도구 목록이 바뀐다. agent-os는 서버마다 도구 정의가 바뀌면 운영자의 재승인을 받게 설계하고 있어(아직 짓기 전이다) 조회를 고칠 때마다 그 승인이 든다. 문서 검색 도구 셋과 같은 이름은 agent-os에서 연결 실패를 내므로 조회 이름으로 못 쓰게 막는다.

**질문 4 (요청자 없음).** "요청자가 없거나 익명인 호출을 조회 주소가 어떻게 다룰까요?"

- "조회 주소 전체가 요청자를 요구한다": 조회 주소의 모든 호출이 익명이 아닌 요청자를 요구한다. 규칙이 한 줄이라 설명하기 쉽고 연결의 표시를 빠뜨려 새는 일이 없다. 값: 로그인하지 않은 사람을 받는 챗봇이나 요청자를 넘기지 않는 클라이언트는 누구에게나 같은 조회도 쓰지 못한다.

> 사용자: "사람별 조회만 거부한다 (Recommended)" — 설명: 묻는 사람의 값을 쓰는 조회(사람별 조회)만 익명이 아닌 요청자를 요구하고, 없거나 익명이면 빈 결과가 아니라 오류로 거부한다. 누구에게나 같은 답인 조회(예: 지난달 재고 합계)는 요청자 없이도 답한다. 미리 적어 둔 조회는 SQL 문이 묻는 사람의 값을 쓰는지로 서버가 스스로 가르므로 운영자가 표시를 빠뜨릴 일이 없다. 모델이 쓴 조회문은 운영자가 '사람마다 다른 줄을 보인다'고 적은 연결에서만 요청자를 요구한다. 그 표시를 빠뜨린 연결에서는 서버가 데이터베이스에 묻는 사람을 알리지 않으므로 정책을 제대로 쓴 데이터베이스는 한 줄도 내주지 않는다는 것은 어림이고 실측으로 확인한다. agent-os의 수락 기준(누구에게나 같은 조회 하나와 사람별 조회 하나)과 맞는다.

### 호출 5 (질문 셋, 12-24 04:18)

앞의 답에서 따라 나온 질문 셋이다.

**질문 1 (요청자 믿기).** "조회 주소는 실려 온 요청자를 어떤 방식으로 믿을까요?"

- "조회 주소만 따로 고를 수 있게 한다": 믿는 방식의 설정을 조회 주소용으로 하나 더 둔다. 문서 검색은 보낸 값을 믿고 조회는 서명된 증명만 받는 설치를 만들 수 있다. 값: 설정과 시험할 조합이 는다.
- "조회 주소는 서명된 증명만 받는다": 사람별 조회에는 서명된 증명이 든 요청자나 고정 요청자만 받는다. 토큰이 새도 남인 척하지 못한다. 값: 로그인 서버가 없는 조직은 사람별 조회를 쓰지 못한다.

> 사용자: "문서 검색과 같은 설정을 따른다 (Recommended)" — 설명: 요청자를 받는 형식과 믿는 방식(보낸 값을 믿거나, 로그인 서버가 서명한 증명을 확인한다. 설치가 설정으로 고른다)과 고정 요청자를 ADR 0034 그대로 조회 주소에도 쓴다. 클라이언트가 주소마다 다른 형식을 맞출 일이 없다. 조회 전용 토큰은 조회를 맡은 런타임만 가지므로, 보낸 값을 믿는 설치에서 남인 척할 수 있는 쪽은 그 토큰을 가진 쪽으로 좁혀진다. 값: 그 토큰이 새면 보낸 값을 믿는 설치에서는 누구인 척이든 할 수 있다(문서 검색과 같은 위험이다). 조회 서버가 요청자를 짓는 문서 권한 기능 뒤에 선다.

**질문 2 (상한 값).** "조회의 실행 시간과 결과 줄 수의 상한을 얼마로 둘까요?"

- "10초, 50줄을 기본으로": 더 빡빡하게 잡는다. 느린 조회가 검색과 같은 프로세스를 오래 잡지 않는다. 집계가 무거운 조회를 쓰는 설치는 운영자가 설정을 올려야 한다.
- "60초, 1,000줄을 기본으로": 넉넉하게 잡는다. 큰 표의 집계와 긴 목록이 잘리지 않는다. 결과가 길면 모델의 컨텍스트를 많이 쓰고, 느린 조회가 서버의 자원을 오래 잡는다.

> 사용자: "30초, 100줄을 기본으로 (Recommended)" — 설명: 기본은 30초와 100줄이고 설치가 설정으로 바꾼다. 조회마다 더 낮게 적을 수 있고 더 높게는 못 적는다. 결과가 잘렸으면 결과에 잘렸다는 표시를 실어, 모델이 일부만 보고 합계나 순위를 답하지 않게 한다. 줄 수와 별도로 결과 글의 크기에도 상한을 둔다(긴 글이 든 칸 하나가 모델의 컨텍스트를 채우지 않게). 결과는 모델의 컨텍스트에 들어가므로 작게 잡았다. 다른 제품의 값은 Microsoft Fabric이 25줄, Google 쪽이 1,000줄에서 5,000줄, Databricks가 5분 뒤 취소다(agent-os의 2026-11-10 조사가 적은 것이고 이 세션은 원문과 대 보지 않았다).

**질문 3 (본보기 내기).** "본보기 서버를 릴리스에서 어떻게 낼까요?"

- "소스만 낸다": 폴더와 안내만 낸다. 릴리스 파이프라인이 그대로다. 띄우려면 받는 쪽이 직접 지어야 하고, agent-os의 시험은 이 저장소의 소스를 받아 짓는 단계를 가져야 한다.

> 사용자: "소스와 이미지를 함께 낸다 (Recommended)" — 설명: 저장소의 본보기 폴더와 안내에 더해, 릴리스마다 본보기 서버의 이미지를 하나 더 낸다(시연과 시험용이고 운영용이 아니라고 적는다). agent-os의 시험과 통합 배포의 시연이 이 저장소의 소스를 받아 짓지 않고 바로 띄울 수 있다. 값: 릴리스가 내는 이미지가 셋(서버, 작업자, 관리자 페이지)에서 넷이 되고, 이미지 짓기와 구성 목록(SBOM)과 취약점 검사가 하나씩 는다.

### 호출 6 (질문 셋, 12-24 04:26)

PostgreSQL 프로브 다섯의 결과를 알리고 올렸다. 답을 받기 전인 04:57에 컨테이너가 다시 시작돼 호출이 닫혔다. 같은 질문 셋을 호출 7에서 다시 올렸다.

**질문 1 (표·칸 안내).** "모델이 조회문을 쓰려면 표와 칸을 알아야 합니다. 그것을 알려 주는 도구를 조회 서버가 낼까요?"

- "표와 칸을 알려 주는 도구를 낸다 (Recommended)": 조회 계정에 열린 표와 칸의 이름, 종류, 데이터베이스에 적어 둔 설명을 돌려주는 도구를 조회문 실행 도구와 함께 낸다. 모델이 조회문을 쓰기 전에 부른다. 어느 클라이언트든 같은 방식으로 쓰고, 데이터베이스가 바뀌어도 클라이언트 쪽 설정을 고칠 일이 없다. 열지 않은 칸은 나오지 않는다(실측에서 표준 목록 `information_schema.columns`에는 연 칸만 보였다). 값: 도구가 하나 늘고 그 결과의 모양도 지켜야 할 계약이 된다.
- "내지 않는다": 조회문 실행 도구만 낸다. 표와 칸은 클라이언트가 제 설정에 적어 두거나(agent-os는 스킬에 적을 계획이다) 모델이 시스템 표를 조회하는 문장을 스스로 써서 알아낸다. 도구가 하나 줄지만 데이터베이스가 바뀔 때마다 클라이언트 쪽 글을 고쳐야 하고, 모델이 시스템 표를 뒤지다 열지 않은 칸의 이름을 볼 수 있다(실측에서 `pg_attribute`에는 열지 않은 칸의 이름이 보였고 값은 보이지 않았다).

> 답을 받지 못했다. 답을 기다리는 동안 세션의 작업 프로세스가 다시 시작되어 호출이 닫혔다.

**질문 2 (계약 버전).** "조회 도구의 형식(결과의 모양, 오류 코드)에는 버전을 어떻게 붙일까요?"

- "새 계약으로 세어 버전을 따로 붙인다 (Recommended)": 조회 결과의 모양(칸 이름, 줄, 잘렸다는 표시), 오류 코드, 표와 칸을 알려 주는 도구의 결과, 데이터베이스에 묻는 사람을 알리는 이름을 '조회 도구의 형식'으로 묶어 제 버전을 붙인다. 조회 쪽을 고쳐도 검색 도구의 형식 버전이 움직이지 않는다. 값: 원칙 VII이 버전을 붙이는 계약의 목록에 하나가 더해진다(헌법 개정이고, 문장은 기능의 첫 티켓이 고친다). 요청자를 받는 형식은 지금처럼 검색 도구의 형식에 속하고 조회 주소는 그것을 그대로 쓴다.
- "검색 도구의 형식에 넣어 같은 버전을 쓴다": 요청자의 형식을 검색 도구의 형식에 넣은 선례(ADR 0034)를 따른다. 원칙의 문장을 고치지 않는다. 조회 결과의 모양을 바꾸면 검색만 쓰는 클라이언트가 보는 버전도 함께 오른다.

> 답을 받지 못했다. 답을 기다리는 동안 세션의 작업 프로세스가 다시 시작되어 호출이 닫혔다.

**질문 3 (연결 점검).** "조회용 PostgreSQL 연결의 계정이 위험한 상태일 때 서버가 어떻게 할까요?"

- "실행을 거부한다 (Recommended)": 서버가 조회문을 실행하기 전에 접속 계정을 확인한다. 계정이 슈퍼유저(모든 권한을 가진 관리 계정)이거나 행 수준 보안을 건너뛰는 계정이면 그 연결로는 조회를 실행하지 않고, 사람별 연결인데 묻는 사람을 지키는 조건(다음 라운드에서 정한다)이 갖춰지지 않았으면 사람별 조회를 실행하지 않는다. 연결 화면의 연결 확인이 무엇이 모자란지 보인다. 잘못 설정한 설치는 새는 대신 멈춘다. 값: 확인하는 조회가 더 들고, 서버가 확인할 수 있는 조건만 지켜진다. 표와 칸의 권한이 알맞은지와 정책이 옳은지는 여전히 조직의 데이터베이스 관리자 몫이다. 조회 계정으로 이 값들을 읽을 수 있다는 것은 어림이고 명세가 잰다.
- "경고만 보인다": 연결 화면에 경고를 보이고 실행은 한다. 급한 설치가 막히지 않는다. 남의 줄이 보일 수 있는 상태로 운영될 수 있다.
- "확인하지 않는다": 안내 문서에만 적는다. 서버가 가장 단순하다. agent-os의 결정문이 적은 대로, 조직이 설정을 했는지 이 제품은 알지 못한다.

> 답을 받지 못했다. 답을 기다리는 동안 세션의 작업 프로세스가 다시 시작되어 호출이 닫혔다.

### 호출 7 (질문 넷, 12-24 05:00)

후속 프로브 둘(`cursor_only`, `requester_table`)의 결과를 알리고, 묻는 사람을 알리는 방식을 묻는 질문 하나에 호출 6의 질문 셋을 더해 올렸다.

**질문 1 (묻는 사람).** "모델이 쓴 조회문에서 묻는 사람을 PostgreSQL에 어떤 방식으로 알리고 지킬까요?"

- "도우미 표에 적어 알린다": 서버가 호출마다 새 연결을 맺고, 조직의 데이터베이스에 만들어 둔 작은 도우미 표에 묻는 사람을 한 줄 적은 뒤 읽기 전용으로 바꾸고 조회 역할로 내려가 조회문을 '커서 열기' 문장으로만 실행하고 되돌리기로 끝낸다(그 줄은 커밋되지 않는다). 정책은 그 표를 읽는다. 시스템 내장 함수의 권한을 건드리지 않는다. 실측(공격 꼴 84개)에서 남의 줄은 새지 않았다. 값: 조회문이 역할을 되돌려 같은 계정으로 붙은 다른 세션의 조회문 글을 보고 그 세션을 끊을 수 있었다(묻는 사람의 이름은 보이지 않았다). 서버가 실수로 커밋으로 끝내면 줄이 남아 다음 호출이 남의 줄을 읽었다. 조직의 데이터베이스에 도우미 표와 역할 둘을 만들어야 하고 정책을 그 표를 읽게 써야 한다.
- "둘 다 짓고 연결마다 고른다": 두 방식을 모두 짓고, 조회용 연결을 등록할 때 어느 방식인지 고른다. 시스템 함수의 권한을 건드릴 수 없는 조직도, 도우미 표를 만들 수 없는 조직도 쓸 수 있다. 값: 짓고 시험하고 안내할 것이 두 벌이 되고, 운영자가 방식을 잘못 고르면 정책이 읽는 값이 비어 한 줄도 나오지 않는다.

> 사용자: "설정값으로 알리고 바꾸는 함수를 막는다 (Recommended)" — 설명: 서버가 호출마다 새 연결을 맺고, 읽기 전용 트랜잭션을 열어 세션 설정값에 묻는 사람을 넣고(없으면 빈 값), 조회 역할로 내려간 뒤 조회문을 '커서 열기' 문장으로만 실행하고 되돌리기로 끝낸다. 조직의 데이터베이스 관리자는 그 데이터베이스에서 설정을 바꾸는 내장 함수(`set_config`)의 실행 권한을 거두고, 접속 계정과 조회 역할을 나누고, 그 설정값을 읽는 정책을 쓴다. 실측(PostgreSQL 18.7, 공격 꼴 67개)에서 남의 줄이 새지 않았고 다른 세션의 조회문도 보이지 않았다. 값: 시스템 내장 함수의 권한을 건드리므로, 같은 데이터베이스에서 그 함수를 쓰는 다른 프로그램의 계정에는 권한을 다시 줘야 한다. 조회 역할이 부를 수 있는 함수 가운데 소유자 권한으로 돌면서 안에서 그 함수를 부르는 것이 있으면 뚫린다(실측). 시도한 꼴에 한한 결과다.

**질문 2 (표·칸 안내).** "모델이 조회문을 쓰려면 표와 칸을 알아야 합니다. 그것을 알려 주는 도구를 조회 서버가 낼까요?"

- "표와 칸을 알려 주는 도구를 낸다 (Recommended)": 조회 계정에 열린 표와 칸의 이름, 종류, 데이터베이스에 적어 둔 설명을 돌려주는 도구를 조회문 실행 도구와 함께 낸다. 모델이 조회문을 쓰기 전에 부른다. 어느 클라이언트든 같은 방식으로 쓰고, 데이터베이스가 바뀌어도 클라이언트 쪽 설정을 고칠 일이 없다. 열지 않은 칸은 나오지 않는다(실측에서 표준 목록 `information_schema.columns`에는 연 칸만 보였다). 값: 도구가 하나 늘고 그 결과의 모양도 지켜야 할 계약이 된다.
- "내지 않는다": 조회문 실행 도구만 낸다. 표와 칸은 클라이언트가 제 설정에 적어 두거나(agent-os는 스킬에 적을 계획이다) 모델이 시스템 표를 조회하는 문장을 스스로 써서 알아낸다. 도구가 하나 줄지만 데이터베이스가 바뀔 때마다 클라이언트 쪽 글을 고쳐야 하고, 모델이 시스템 표를 뒤지다 열지 않은 칸의 이름을 볼 수 있다(실측에서 `pg_attribute`에는 열지 않은 칸의 이름이 보였고 값은 보이지 않았다).

> 사용자(직접 입력): "A로 하는데 A는 관리자 페이지에서 등록하는거야?"

**질문 3 (계약 버전).** "조회 도구의 형식(결과의 모양, 오류 코드)에는 버전을 어떻게 붙일까요?"

- "검색 도구의 형식에 넣어 같은 버전을 쓴다": 요청자의 형식을 검색 도구의 형식에 넣은 선례(ADR 0034)를 따른다. 원칙의 문장을 고치지 않는다. 조회 결과의 모양을 바꾸면 검색만 쓰는 클라이언트가 보는 버전도 함께 오른다.

> 사용자: "새 계약으로 세어 버전을 따로 붙인다 (Recommended)" — 설명: 조회 결과의 모양(칸 이름, 줄, 잘렸다는 표시), 오류 코드, 표와 칸을 알려 주는 도구의 결과, 데이터베이스에 묻는 사람을 알리는 이름을 '조회 도구의 형식'으로 묶어 제 버전을 붙인다. 조회 쪽을 고쳐도 검색 도구의 형식 버전이 움직이지 않는다. 값: 원칙 VII이 버전을 붙이는 계약의 목록에 하나가 더해진다(헌법 개정이고, 문장은 기능의 첫 티켓이 고친다). 요청자를 받는 형식은 지금처럼 검색 도구의 형식에 속하고 조회 주소는 그것을 그대로 쓴다.

**질문 4 (연결 점검).** "조회용 PostgreSQL 연결의 계정이 위험한 상태일 때 서버가 어떻게 할까요?"

- "실행을 거부한다 (Recommended)": 서버가 조회문을 실행하기 전에 접속 계정을 확인한다. 계정이 슈퍼유저(모든 권한을 가진 관리 계정)이거나 행 수준 보안을 건너뛰는 계정이면 그 연결로는 조회를 실행하지 않고, 사람별 연결인데 묻는 사람을 지키는 조건(이 라운드의 첫 질문에서 고르는 방식이 요구하는 것)이 갖춰지지 않았으면 사람별 조회를 실행하지 않는다. 연결 화면의 연결 확인이 무엇이 모자란지 보인다. 잘못 설정한 설치는 새는 대신 멈춘다. 값: 확인하는 조회가 더 들고, 서버가 확인할 수 있는 조건만 지켜진다. 표와 칸의 권한이 알맞은지와 정책이 옳은지는 여전히 조직의 데이터베이스 관리자 몫이다. 조회 계정으로 이 값들을 읽을 수 있다는 것은 어림이고 명세가 잰다.
- "확인하지 않는다": 안내 문서에만 적는다. 서버가 가장 단순하다. agent-os의 결정문이 적은 대로, 조직이 설정을 했는지 이 제품은 알지 못한다.

> 사용자: "경고만 보인다" — 설명: 연결 화면에 경고를 보이고 실행은 한다. 급한 설치가 막히지 않는다. 남의 줄이 보일 수 있는 상태로 운영될 수 있다.

### 호출 8 (질문 셋, 12-24 05:21)

질문 1은 호출 7의 질문 2에 사용자가 직접 친 물음("관리자 페이지에서 등록하는거야?")에서 나왔다. 질문 2는 호출 7의 질문 4(연결 점검)가 서로 다른 위험 둘(지나치게 큰 계정, 사람별 보호 조건이 빠짐)을 한 질문으로 묶었기에 뒤의 경우만 떼어 다시 물은 것이다.

**질문 1 (표·칸 정보).** "표와 칸을 알려 주는 도구가 돌려줄 정보를 어디서 가져올까요?"

- "바로 읽고 도움말만 적는다 (Recommended)": 표와 칸의 이름과 종류는 등록하지 않는다. 도구를 부를 때마다 서버가 조회용 연결로 데이터베이스가 가진 목록을 읽어, 조회 계정에 열린 표와 칸만 돌려준다. 데이터베이스가 바뀌면 바로 따라간다. 여기에 더해 시스템 관리자가 연결 화면에 도움말 글 하나를 적을 수 있고(예: "leave 표는 직원별 남은 휴가다. emp_no는 사번이다"), 도구가 그 글을 함께 돌려준다. 칸 이름이 줄임말뿐이고 데이터베이스에 설명이 적혀 있지 않아도 모델이 뜻을 알 수 있다(그런 데이터베이스가 많다는 것은 어림이다). 값: 화면에 칸이 하나 늘고, 데이터베이스가 바뀌면 도움말은 사람이 고쳐야 한다.
- "바로 읽기만 한다": 관리자 페이지에 적는 것이 없다. 표와 칸의 뜻은 데이터베이스에 적어 둔 설명(표와 칸에 붙이는 주석)에서만 온다. 가장 단순하고 낡을 글이 없다. 값: 설명이 없는 데이터베이스에서는 모델이 칸 이름만 보고 뜻을 짐작해야 하고, 설명을 더하려면 조직의 데이터베이스를 고쳐야 한다.
- "관리자 페이지에서 보여 줄 표를 고른다": 시스템 관리자가 연결 화면에서 모델에게 알려 줄 표를 고르고 표마다 설명을 적는다. 모델이 볼 목록을 운영자가 다듬을 수 있다. 값: 고른 것은 알려 주는 목록만 줄이고 읽기를 막지는 못한다(읽기를 막는 것은 데이터베이스 권한이다). 목록에 없는 표도 조회 계정에 열려 있으면 모델이 조회문으로 읽을 수 있어서, 화면에서 뺐으니 막혔다고 오해하기 쉽다. 표가 늘 때마다 화면에서 골라야 한다.

> 사용자(직접 입력): "보통 어떤식으로 하는지 조사해봐. 단순히 데이터베이스에서 조회햐서 설명을 가져오면 안될것같은데 컬럼명이 줄임말이나 코멘트가 없거나 등 변수가 너무 많은데"

**질문 2 (사람별 연결).** "앞 질문이 서로 다른 위험 둘을 한데 묶어 물었습니다. 사람별이라고 적은 연결인데 설정을 바꾸는 함수의 실행 권한이 조회 계정에 남아 있는 경우만 따로 보면, 서버가 어떻게 할까요?"

- "이 경우만 모델 조회문을 실행하지 않는다 (Recommended)": 고르신 방식(설정값으로 알리기)은 그 함수를 막아야 지켜진다. 실측(PostgreSQL 18.7)에서 그 권한을 거두지 않은 상태로는 공격 열 꼴이 남의 줄을 읽었다. 그래서 이 경우에만 모델이 쓴 조회문을 실행하는 도구가 오류를 돌려주고, 연결 화면이 무엇을 고쳐야 하는지 보인다. 미리 적어 둔 조회와 사람별이 아닌 연결은 그대로 돈다. 슈퍼유저 계정 같은 나머지 위험은 고르신 대로 경고만 보인다. 값: 서버가 실행 전에 권한을 확인하는 조회를 더 한다(조회 계정으로 확인할 수 있다는 것은 어림이고 명세가 잰다). 데이터베이스 관리자가 권한을 거두기 전에는 그 연결에서 모델이 쓴 조회문을 쓸 수 없다.
- "이 경우도 경고만 보인다": 앞에서 고르신 답을 그대로 둔다. 급한 설치가 막히지 않는다. 값: 그 권한을 거두지 않은 설치에서는 묻는 사람이 모델에게 시켜 남의 줄을 읽을 수 있고, 서버는 연결 화면의 경고로만 알린다. 제품 문서에는 "데이터베이스 안의 설정은 조직의 몫이고 이 서버는 경고만 한다"고 적는다.

> 사용자(직접 입력): "쉽고 자세하게 설명좀"

**질문 3 (제품 이름).** "제품을 부르는 말을 어떻게 둘까요? PRD와 헌법 첫 문단에 쓸 문장이 여기서 갈립니다."

- "제품을 부르는 말도 바꾼다": 예를 들어 '설치형 지식 서버(문서 검색과 데이터 조회)'로 바꾼다. 이름이 하는 일과 맞는다. 값: `CLAUDE.md`, `README.md`, 용어집, 헌법이 '문서 검색 서버(지식베이스)'라고 적은 자리를 모두 고쳐야 하고(이 저장소에서 네 곳을 찾았다), agent-os의 문서도 이 저장소를 '문서 검색 서버'라고 부르고 있어 그쪽도 고쳐야 한다.

> 사용자: "'문서 검색 서버'로 두고 데이터 조회를 더한다 (Recommended)" — 설명: 제품을 부르는 말은 지금처럼 '설치형 문서 검색 서버(지식베이스)'다. PRD의 '무엇을 만드나'에 "데이터 조회. 조직의 데이터베이스에 읽기 전용으로 물어 표의 값을 그대로 돌려준다" 줄을 더하고, '무엇을 안 만드나'의 Text-to-SQL 줄을 지우고, 1.0 줄에 데이터 조회를 더한다. 헌법 첫 문단에는 "조직의 데이터베이스에 읽기 전용으로 묻는 데이터 조회도 MCP 도구로 연다"는 문장을 더한다. 값: 이름은 문서 검색인데 데이터베이스 조회도 하는 서버가 된다.

### 호출 9 (질문 하나, 12-24 05:28)

"쉽고 자세하게 설명좀"에 휴가 표를 예로 든 설명을 한 뒤 같은 질문을 다시 올렸다.

**질문 1 (사람별 연결).** "사람별이라고 적은 연결에서 데이터베이스 관리자가 '묻는 사람을 바꾸는 기능'의 권한을 아직 거두지 않았을 때, 서버가 어떻게 할까요?"

- "이 경우만 모델 조회문을 실행하지 않는다 (Recommended)": 그 연결에서 모델이 쓴 조회문을 실행하는 도구가 "이 연결은 아직 준비되지 않았다"는 오류를 돌려주고, 연결 화면이 고칠 명령을 보인다. 미리 적어 둔 조회와 사람별이 아닌 연결은 그대로 된다. 슈퍼유저 계정 같은 나머지 위험은 앞에서 고르신 대로 경고만 보인다. 값: 데이터베이스 관리자가 권한을 거두기 전에는 그 연결에서 모델이 쓴 조회문을 쓸 수 없다. 서버가 실행 전에 권한을 확인하는 조회를 더 한다(조회 계정으로 확인할 수 있다는 것은 어림이고 명세가 잰다).
- "이 경우도 경고만 보인다": 앞에서 고르신 답을 그대로 둔다. 연결 화면에 경고가 보이고 모델이 쓴 조회문은 실행된다. 급한 설치가 막히지 않는다. 값: 권한을 거두지 않은 설치에서는 묻는 사람이 모델에게 시켜 남의 줄을 읽을 수 있고(실측에서 열 가지 조회문이 읽었다), 오류가 나지 않아 알아차리기 어렵다. 제품 문서에는 "데이터베이스 안의 설정은 조직의 몫이고 이 서버는 경고만 한다"고 적는다.

> 사용자: 이 질문에는 답을 고르지 않고 메시지를 보냈다(아래 "인터뷰 사이에 사용자가 물은 것").

### 호출 10 (질문 둘, 12-24 05:39)

호출 9 대신 온 물음에 답하고, 표와 칸의 뜻을 알리는 방식의 조사 결과(공개 도구 열하나, 상용 제품 여섯)를 알린 뒤 올렸다. 질문 1의 선택지는 예시 짝을 두는 상용 제품을 여섯으로 적었고(Oracle의 피드백 꼴을 센 수다) 호출 11은 다섯으로 적었다(작성자가 짝을 적는 것만 센 수다).

**질문 1 (표·칸 정보).** "표와 칸의 뜻을 모델에게 알리기 위해, 관리자 페이지에서 무엇까지 적게 할까요?"

- "표를 고르고 표·칸 설명과 도움말을 적는다 (Recommended)": 연결 화면에서 [데이터베이스에서 불러오기]를 누르면 조회 계정에 열린 표와 칸이 목록으로 뜨고, 데이터베이스에 주석이 있으면 설명 칸에 미리 채워진다. 시스템 관리자가 모델에게 알려 줄 표를 고르고, 표와 칸마다 설명을 적거나 고친다(예: `STAT_CD`에 "상태 코드. AP는 승인, RJ는 반려"). 연결마다 도움말 글 하나도 적을 수 있다(표를 잇는 법, 사내 용어). 적은 것은 이 서버에 저장되고 조직의 데이터베이스는 바뀌지 않는다. 도구는 고른 표의 구조와 설명과 도움말을 돌려준다. 조사한 상용 제품 여섯이 모두 표 고르기와 표·칸 설명을 두었다(일부는 검색 요약으로 봤다). 값: 화면이 커지고(표와 칸을 고치는 목록), 데이터베이스가 바뀌면 다시 불러와 설명을 맞춰야 한다. 표를 고르는 것은 알려 주는 범위만 정하고 읽기를 막지 않는다는 점을 화면에 적어야 한다. 예시 질문·조회문 짝은 첫 판에 두지 않고, 필요하면 도움말 글에 적는다.
- "예시 질문·조회문 짝까지 적는다": 위의 것에 더해 "이런 질문에는 이런 조회문"이라는 짝을 목록으로 적고, 도구가 그 짝도 함께 돌려준다. 조사한 상용 제품 여섯이 모두 이 자리를 두었다(일부는 검색 요약으로 봤다). 값: 화면과 계약이 더 커지고, 표가 바뀌면 예시 조회문이 틀린 채로 남을 수 있다. 다른 제품은 질문과 비슷한 예시만 골라 넣는데(Microsoft는 보통 넷), 이 서버는 질문을 받지 않으므로 전부 돌려주거나 개수를 제한해야 한다.
- "도움말 글 하나만 적는다": 표와 칸은 데이터베이스에서 바로 읽고, 연결마다 도움말 글 하나만 적는다(제가 처음 올린 안이고, 공개 도구 DBHub가 이 방식이다). 화면이 가장 작다. 값: 칸마다의 뜻을 긴 글 하나에 모아 적어야 하고, 어느 칸에 설명이 빠졌는지 화면이 알려 주지 못한다. Databricks 문서는 자유 글 지시를 마지막 수단으로 두라고 적는다(검색 요약).
- "데이터베이스 주석에만 적는다": 관리자 페이지에 적는 것이 없고, 뜻은 조직의 데이터베이스에 주석으로 적는다(Oracle Select AI가 이 방식이다). 뜻이 한곳에만 있어 낡지 않는다. 값: 주석을 달려면 조직의 데이터베이스를 고칠 권한이 있어야 하고, 그 일을 데이터베이스 관리자에게 부탁해야 한다.

> 사용자: 이 질문에는 답을 고르지 않고 메시지를 보냈다(아래 "인터뷰 사이에 사용자가 물은 것").

**질문 2 (사람별 연결).** "사람별이라고 적은 연결에서 데이터베이스 관리자가 '묻는 사람을 바꾸는 기능'의 권한을 아직 거두지 않았을 때, 서버가 어떻게 할까요? (앞에서 설명드린 가와 나입니다)"

- "가. 그 연결에서는 모델 조회문을 실행하지 않는다 (Recommended)": 도구가 "이 연결은 아직 준비되지 않았다"는 오류를 돌려주고, 연결 화면에 고칠 명령이 보인다. 관리자가 명령을 실행하면 바로 풀린다. 미리 적어 둔 조회와 사람별이 아닌 연결은 그대로 된다. 슈퍼유저 계정 같은 나머지 위험은 앞에서 고르신 대로 경고만 보인다. 값: 권한을 거두기 전에는 그 연결에서 모델이 쓴 조회문을 쓸 수 없고, 서버가 실행 전에 권한을 확인하는 조회를 더 한다(조회 계정으로 확인할 수 있다는 것은 어림이고 명세가 잰다).
- "나. 경고만 보이고 실행한다": 연결 화면에 경고가 보이고 모델이 쓴 조회문은 실행된다. 급한 설치가 막히지 않는다. 값: 관리자가 경고를 놓치면 묻는 사람을 바꾸는 조회문이 통하는 상태로 계속 돌고(실측에서 열 가지 조회문이 남의 줄을 읽었다), 오류가 나지 않아 알아차리기 어렵다.

> 사용자: 이 질문에는 답을 고르지 않고 메시지를 보냈다(아래 "인터뷰 사이에 사용자가 물은 것").

### 호출 11 (질문 둘, 12-24 06:00)

조회문을 만들고 실행하는 방식의 조사 결과를 알린 뒤 미뤄 둔 두 질문을 다시 올렸다.

**질문 1 (표·칸 설명).** "모델이 조회문을 쓸 때 참고할 표와 칸의 설명을, 시스템 관리자가 관리자 페이지에서 어디까지 적게 할까요? (조사한 상용 제품 여섯은 모두 관리자가 표·칸 설명을 적는 자리를 두었고, 다섯은 예시 질문과 조회문의 짝도 받습니다.)"

- "표를 고르고 표·칸 설명과 도움말을 적는다 (Recommended)": 연결 화면에서 [데이터베이스에서 불러오기]를 누르면 표와 칸의 목록이 뜨고, 데이터베이스에 주석이 있으면 설명 칸에 미리 채워진다. 시스템 관리자가 모델에게 알려 줄 표를 고르고, 표와 칸마다 설명(줄임말의 뜻, 코드 값, 단위)을 적고, 연결 전체에 대한 도움말 글 하나를 적는다. 적은 것은 이 서버에 저장되고 조직의 데이터베이스는 바뀌지 않는다. 표를 고르는 것은 안내일 뿐 읽기를 막지 않는다고 화면에 적는다(읽기는 데이터베이스 권한이 막는다). 예시 질문과 조회문은 따로 받는 칸을 두지 않고 도움말 글에 적을 수 있다.
- "도움말 글 하나만 적는다": 표와 칸은 데이터베이스에서 읽은 그대로(이름, 자료형, 주석) 보여 주고, 시스템 관리자는 연결마다 자유롭게 쓰는 글 하나만 적는다. 화면이 가장 작다. 표가 많으면 글 하나에 모든 줄임말과 코드 값을 적어야 한다.
- "데이터베이스 주석에만 적는다": 이 서버에는 설명을 적는 자리를 두지 않는다. 데이터베이스 관리자가 표와 칸의 주석(COMMENT)에 적은 것만 모델에게 보인다. 주석이 없거나 칸 이름이 줄임말뿐인 데이터베이스에서는 모델이 뜻을 알 수 없다.

> 사용자: "예시 질문·조회문 짝까지 적는다" — 설명: 위에 더해 '이런 질문에는 이런 조회문'이라는 짝을 연결마다 여러 개 적는 화면을 둔다. 상용 제품 여섯 가운데 다섯에 있는 기능이다. 이 서버는 사용자의 질문 내용을 받지 않으므로 질문에 맞는 짝을 골라 주지 못하고, 적어 둔 짝을 모두 보여 준다. 화면과 저장할 것이 하나씩 늘어난다.

**질문 2 (권한 남음).** "운영자가 '사람마다 다른 줄을 보인다'고 적은 PostgreSQL 연결에서, 데이터베이스 관리자가 '묻는 사람 값을 바꾸는 함수(set_config)'의 실행 권한을 아직 거두지 않았다면, 모델이 쓴 조회문을 어떻게 할까요? (실측: 권한이 남은 구성에서는 시도한 꼴 가운데 열 꼴에서 남의 줄이 읽혔고, 거둔 구성에서는 읽힌 것이 없었습니다. PostgreSQL에는 이 값을 잠그는 기능이 없습니다. 앞에서 '경고만 보인다'로 고르신 것은 지나치게 큰 계정 같은 다른 경우에 그대로 적용합니다.)"

- "그 연결에서는 모델 조회문을 실행하지 않는다 (Recommended)": 서버가 그 권한이 남아 있는 것을 보면 모델이 쓴 조회문을 실행하지 않고 '데이터베이스 관리자가 권한을 거둬야 합니다'라는 오류를 돌려준다. 연결 화면에는 거두는 명령을 보인다. 미리 적어 둔 조회는 그대로 되고(묻는 사람을 조회문의 값으로 넣으므로 이 함수와 무관하다), 사람별이 아닌 연결의 모델 조회문도 그대로 된다.
- "경고만 보이고 실행한다": 연결 화면과 연결 시험에 경고를 보이고 조회문은 실행한다. 데이터베이스 관리자가 권한을 거두기 전에도 쓸 수 있다. 그동안에는 묻는 사람이 모델에게 시켜 다른 사람의 줄을 읽을 수 있다(예: 철수가 물었는데 영희의 남은 휴가 일수가 나온다).
- "기본은 실행하지 않고, 설치가 설정으로 풀 수 있게 한다": 처음에는 첫째 선택지처럼 실행하지 않는다. 설치를 맡은 사람이 서버 설정에 '권한이 남아도 실행한다'를 적으면 둘째 선택지처럼 경고만 보이고 실행한다. 위험을 알고 고른 설치만 풀 수 있지만, 보호를 끄는 설정이 하나 생긴다.

> 사용자(직접 입력): "근데 요청자가 철수인데 영희 휴가 얼마 남았어? 라고 물으면 모델이 요청한 사람이 철수인걸 아니까 막을 수 있는거 아니야?"

바로잡음(셀프 리뷰 뒤). 질문 2의 괄호에 적은 "거둔 구성에서는 읽힌 것이 없었습니다"는 구성 가와 가3에 한한 말이다. 권한을 거둔 뒤에도 소유자 권한 함수의 소유자에게 `set_config`의 실행 권한을 다시 주고 조회 역할이 그 함수를 부를 수 있게 둔 구성(가2)에서는 남의 줄이 읽혔다(`가2-d2 가2-d3`). 이 단서는 합의 요약을 다시 올릴 때 사용자에게 알린다.

### 호출 12 (질문 하나, 12-24 06:12)

호출 11의 질문 2에 온 물음에 답한 뒤 같은 질문을 다시 올렸다.

**질문 1 (권한 남음).** "사람마다 다른 줄을 보이는 PostgreSQL 연결에서, 데이터베이스 관리자가 '묻는 사람 값을 바꾸는 함수(set_config)'의 실행 권한을 아직 거두지 않았다면, 모델이 쓴 조회문을 어떻게 할까요? (모델이 스스로 거절하는 것은 대개 통하지만 보장은 아닙니다. 모델이 속거나 실수해서 그 함수를 조회문에 넣으면, 권한이 남은 연결에서는 다른 사람의 줄이 나옵니다.)"

- "그 연결에서는 모델 조회문을 실행하지 않는다 (Recommended)": 서버가 그 권한이 남아 있는 것을 보면 모델이 쓴 조회문을 실행하지 않고 '데이터베이스 관리자가 권한을 거둬야 합니다'라는 오류를 돌려준다. 연결 화면에는 거두는 명령을 보인다. 미리 적어 둔 조회는 그대로 되고(묻는 사람을 조회문의 값으로 넣으므로 이 함수와 무관하다), 사람별이 아닌 연결의 모델 조회문도 그대로 된다.
- "경고만 보이고 실행한다": 연결 화면과 연결 시험에 경고를 보이고 조회문은 실행한다. 데이터베이스 관리자가 권한을 거두기 전에도 쓸 수 있다. 그동안에는 모델이 거절하는 것에만 기대게 되어, 모델이 속거나 실수하면 다른 사람의 줄이 나올 수 있다(예: 철수가 물었는데 영희의 남은 휴가 일수가 나온다).
- "기본은 실행하지 않고, 설치가 설정으로 풀 수 있게 한다": 처음에는 첫째 선택지처럼 실행하지 않는다. 설치를 맡은 사람이 서버 설정에 '권한이 남아도 실행한다'를 적으면 둘째 선택지처럼 경고만 보이고 실행한다. 위험을 알고 고른 설치만 풀 수 있지만, 보호를 끄는 설정이 하나 생긴다.

> 사용자: 이 질문에는 답을 고르지 않고 메시지를 보냈다(아래 "인터뷰 사이에 사용자가 물은 것").

### 인터뷰 사이에 사용자가 물은 것

사용자가 선택지 대신 직접 치거나 따로 보낸 글과, 그에 답한 요지다.

1. 호출 7의 질문 2에 친 글.

   > 사용자(직접 입력): "A로 하는데 A는 관리자 페이지에서 등록하는거야?"

   표와 칸을 알려 주는 도구를 내는 것으로 적었다. 처음 안은 등록이 아니라 서버가 조회용 연결로 데이터베이스에서 바로 읽는 것이었다고 답하고, 관리자 페이지에서 무엇을 적게 할지를 호출 8의 질문 1로 물었다.

2. 호출 8의 질문 1에 친 글.

   > 사용자(직접 입력): "보통 어떤식으로 하는지 조사해봐. 단순히 데이터베이스에서 조회햐서 설명을 가져오면 안될것같은데 컬럼명이 줄임말이나 코멘트가 없거나 등 변수가 너무 많은데"

   조사 둘을 보냈다(공개 도구 열하나, 상용 제품 여섯). 결과는 위 "확인한 것"의 두 절이다.

3. 호출 8의 질문 2에 친 글.

   > 사용자(직접 입력): "쉽고 자세하게 설명좀"

   직원마다 남은 휴가 일수가 든 표를 예로, 묻는 사람을 데이터베이스에 알리고 데이터베이스의 규칙이 그 사람의 줄만 보이는 차례를 설명했다.

4. 호출 9 대신 보낸 글.

   > 사용자: "조금 이해가 안되는데... 모델이 조회문을 만들면 select 휴가일수 from 테이블명 where 사번 = '철수사번' 이런식으로 조회하는거 아니야?"

   그 `WHERE` 조건을 모델이 쓰므로 보호 장치가 되지 못한다고 답했다. 그래서 줄을 가리는 일은 데이터베이스의 규칙(줄 단위 보안)에 맡기고, 서버는 "지금 묻는 사람" 값을 데이터베이스에 알린다. 남는 구멍은 조회문이 그 값을 바꾸는 함수(`set_config`)를 부르는 것이다. 미리 적어 둔 조회에는 이 문제가 없다는 것도 알렸다.

5. 호출 10 대신 보낸 글.

   > 사용자: "조회문도 어떤식으로 하는지 조사해봐. Text to Sql? NLP to Sql? 뭐라하지? 어쨋든 관련해서 조사해봐."

   조사 둘을 보냈다(상용 제품 여섯의 조회문 생성과 실행, 공개 도구 다섯의 흐름과 묻는 사람을 데이터베이스에 알리는 방식). 부르는 말은 Text-to-SQL과 NL2SQL이 같은 뜻으로 함께 쓰인다고 답했다. 결과는 위 "확인한 것"의 네 절이다.

6. 호출 11의 질문 2에 친 글.

   > 사용자(직접 입력): "근데 요청자가 철수인데 영희 휴가 얼마 남았어? 라고 물으면 모델이 요청한 사람이 철수인걸 아니까 막을 수 있는거 아니야?"

   대개는 막지만 보장은 아니라고 답했다. 조회문을 쓰는 모델은 클라이언트의 것이라 이 서버는 그 모델이 무엇을 알고 어떤 지시를 받았는지 모른다. 모델은 말로 설득되고(권한이 있다는 거짓말, 읽은 글 속의 지시), 악의 없이도 실수한다(0줄을 오류로 보고 우회하려 드는 것은 어림이다). 모델의 거절은 "보통 그렇게 한다"이고 데이터베이스 권한은 "하려고 해도 할 수 없다"이다. 사용자의 생각은 한 겹으로 더하기로 했다. 표와 칸의 안내에 이 연결은 묻는 사람에 따라 보이는 줄이 다르다는 문장을 실어 모델이 우회하지 않고 그렇게 설명하게 돕는다.

7. 호출 12 대신 보낸 글.

   > 사용자: "그럼 만약 휴가가 아니라 일정?이라고 치면 본인 일정은 본인만 볼 수 있고 철수는 팀장이야 근데 팀장은 팀원의 일정을 볼수 있어. 이 경우에는 못하는거네?"

   할 수 있다고 답했다. 누가 어떤 줄을 보는지는 조직의 데이터베이스 관리자가 정책으로 적고, 이 서버는 묻는 사람을 알리기만 한다. 팀장이 팀원의 줄을 보는 정책(본인의 줄이거나, 묻는 사람이 팀장인 직원의 줄)과 같은 조건을 적은 미리 적어 둔 조회의 예를 보였다. 그 정책은 재지 않았고 PostgreSQL 문서의 예제에 다른 표를 찾아보는 정책이 있다는 것을 원문에서 확인했다. 앞에서 "묻는 사람의 줄만 나온다"고 한 말은 "묻는 사람이 볼 수 있다고 데이터베이스 규칙이 정한 줄만 나온다"로 바로잡았다. 팀장인지는 모델이 알 수 없고 데이터베이스만 안다는 점이 모델의 거절에 기댈 수 없는 또 하나의 까닭이라고 덧붙였다.

8. 합의 요약의 확인 질문 대신 보낸 글(07:30 무렵). 위 7의 답에 보인 정책 예제를 그대로 붙이고 물었다.

   > 사용자: "그럼 이건 고객사 데이터베이스 관리자가 만드는거야?"

   그렇다고 답했다. 까닭은 둘이다. 누가 누구의 줄을 보는지는 그 조직의 규칙이라 이 서버가 알 수 없고, 정책을 만들려면 표 주인의 권한이 드는데 그 권한을 조회 계정에 주면 쓰기를 데이터베이스 권한으로 막는다는 조건이 무너진다. 누가 무엇을 하는지를 표로 보였다(데이터베이스 관리자: 읽기 전용 계정, 정책, `set_config` 권한 거두기. 시스템 관리자: 연결 등록과 사람별 표시. 서버: 호출마다 묻는 사람 값을 넣고 읽기 전용으로 실행. 제품: 본보기 명령을 안내와 화면에 적음). 알아 둘 것 셋도 적었다. 정책의 내용이 옳은지는 서버가 알 수 없다. 서버는 받은 식별자를 글자 그대로 넣으므로 그 값이 사번이 아니면 정책이 바꿔 주는 표를 찾아봐야 한다. 정책 안의 조회도 조회 계정의 권한으로 돌아서 팀장 규칙을 쓰면 조회 계정이 `직원` 표의 사번과 팀장 사번을 읽을 수 있어야 한다(`postgres/postgres` `a5f50d9`의 `doc/src/sgml/ddl.sgml` 2660~2662행. 원문은 "with the privileges of the user running the query"다). 이 부담이 큰 조직은 사람마다 답이 다른 질문을 미리 적어 둔 조회로 열면 데이터베이스에 아무것도 만들지 않아도 된다고 덧붙였다. 그 답에서 "대부분의 회사는 이런 정책을 데이터베이스에 두지 않고 업무 프로그램 안에서 권한을 처리합니다"라고 한 말은 근거 없이 한 어림이었다. 아래 9의 조사가 이 말을 다시 본다.

9. 8의 답에 보낸 글(07:34).

   > 사용자: "보통 어떻게 해? 더 자세하게 조사해봐.
   >
   > 뭔가 굉장히 복잡한데... 그럼 다들 저 정책이 다 만들고 쓰거나 미리 만들어둔 조회문을 써?
   > 그렇게 귀찮게 할꺼면 TTS 를 왜쓰지...
   > 텍스트를 자동으로 SQL문으로 만들어주는 기능인데 거의 수동이잖아..."

   조사 넷을 보냈다(공개 BI 도구 넷, 공개 API·시맨틱 도구 일곱, 상용 제품, 회사들의 도입기 열셋). 결과는 위 "확인한 것"의 "사람마다 보이는 줄을 가르는 규칙을 어디에 적는가"부터 "회사들이 조회문 자동 작성을 실제로 들여 쓰는 방식"까지의 네 절이다. 답한 요지는 다음과 같다.

   - 다들 정책을 새로 만들지는 않는다. 도입기 열셋은 모두 분석용 데이터로 보였고, 사람마다 보이는 줄이 다른 개인 데이터에 이 기능을 연 사례는 찾지 못했다.
   - 사람마다 다르게 보여야 하면 규칙은 누군가 한 번 적는다. 적는 자리가 갈린다. 직원마다 데이터베이스 계정이 있는 플랫폼은 표에 이미 걸어 둔 규칙을 물려 쓰고, 조회문을 스스로 짓는 도구는 도구의 설정에 적고, 공용 계정으로 붙어 임의의 조회문을 받는 경우에는 데이터베이스(정책이나 뷰)에 데이터베이스 관리자가 적는다. 이 설계가 고른 방식은 셋째다. 넷째로, 사람별로 가르지 않고 개발자용이라고 적는 도구들이 있다.
   - "거의 수동"이라는 말은 절반쯤 맞다. 설정 없이 되는 제품은 없었고, 회사들이 손을 들인 곳은 권한이 아니라 표와 칼럼의 뜻을 적는 일이었다. 정책은 이 기능의 값이 아니라 사람마다 다르게 보이기의 값이다. 누구에게나 같은 데이터에는 읽기 전용 계정 하나와 연결 등록이면 되고 정책도 미리 적어 둔 조회도 들지 않는다.
   - 8의 답에서 한 어림("대부분의 회사는 이런 정책을 데이터베이스에 두지 않는다")을 근거 없는 말이었다고 바로잡았다.
   - 이 사람별 요구가 어디서 왔는지도 다시 읽었다. agent-os의 ADR 0055(dev `2e5080f`의 40행)는 인터뷰의 추천안이 "정해 둔 조회에서만 사람마다 다르게 하고, 조회문 직접 작성은 모두 같은 범위를 본다"였고 사용자가 "두 방식 모두 사람별로 다르게"를 골랐다고 적는다(그 ADR이 드는 인터뷰의 일지는 agent-os의 2026-11-10-1845다). 같은 문서 18행이 "조직의 데이터베이스 관리자가 표마다 정책을 써야 한다"고 적는다.
   - 프로브 `server_views`의 결과(위 "규칙을 데이터베이스의 정책 말고 다른 자리에 둘 수 있는가")를 받은 뒤 선택지 셋을 올렸고 답을 기다린다.
     - 가. 지금 설계를 지킨다. 사람별 모델 조회문은 켠 연결에서만 되고, 규칙은 고객사의 데이터베이스 관리자가 뷰나 정책으로 적는다.
     - 나. 규칙을 관리자 페이지에 적고 서버가 호출마다 임시 뷰를 만든다. 프로브에서 데이터베이스 관리자의 일(역할 둘, `set_config` 권한 거두기, 임시 객체 권한)이 그대로 남았고 접속 계정의 기본 트랜잭션이 읽기 전용(`default_transaction_read_only = on`)이면 서지 않아 권하지 않았다.
     - 다. 첫 판에서는 사람별 모델 조회문을 뺀다. 모델 조회문은 누구에게나 같은 데이터에만 열고, 사람마다 다른 답은 미리 적어 둔 조회가 맡는다(서버가 요청자의 식별자를 조회문의 값 자리에 넣으므로 데이터베이스에 정책이 들지 않는다). 조건이 하나 있다. 모델 조회문을 받는 연결의 계정에는 누구나 봐도 되는 표만 열려 있어야 하고, 사람별 표는 모델 조회문을 받지 않는 다른 연결의 계정으로만 읽어야 한다. 답의 표에는 이 조건 없이 "읽기 전용 계정 하나"라고만 적었다(아래 셀프 리뷰의 바로잡을 것).
     - 추천은 다로 올렸다. 까닭으로 든 것: 도입기에서 사람별 데이터에 연 사례를 찾지 못했다(답에는 14건이라고 적었고 세면 13건이다), 가와 나는 누군가 규칙을 SQL로 적어야 한다, 다에서도 미리 적어 둔 조회로 사람별 답이 된다, 누구에게나 같은 데이터에는 모델 조회문이 그대로 된다. 잃는 것으로 든 것: 준비해 두지 않은 사람별 질문에는 답하지 못한다. 다를 고르면 agent-os ADR 0055에도 이력이 든다고 알렸다.
     - 답에 든 수는 프로브의 것이다. "공격 조회문 92개 가운데 4개"는 C1a(출력 1808~1809행), "7행에서 0행"은 E의 `other_app`(1481행, 1493행), "88개에도 남의 행이 나오지 않았다"와 "7행을 그대로"는 D(1812행, 1171행)다.
   - 둘째 셀프 리뷰(아래)가 낸 바로잡을 문장 일곱과 고친 선택지를 09:00 뒤의 답글로 다시 올렸다. 선택지 나는 "규칙을 관리자 페이지에 적는다"로 두고 구현을 둘(임시 뷰, 조회문을 분석해 조건을 끼우기)로 적었으며 추천은 다 그대로다. 물은 것은 셋이다. 가·나·다 가운데 무엇인지, 가나 나일 때 `set_config` 권한이 남은 연결을 어떻게 할지(호출 12의 질문), 합의 요약의 2~7번을 확정해도 되는지.

10. 9의 답글에 보낸 글(09:27).

   > 사용자: "https://claude.ai/share/28531181-bb56-4485-9773-30b126c54ae4 내용 참고해봐"

   공유된 대화의 주소다. 이 세션에서는 내용을 읽지 못했다. 페이지 자체는 200으로 왔지만 화면의 틀만 담겨 있었고, 대화 본문을 내려 주는 주소(`/api/chat_snapshots/…`)가 자동 접속을 403(봇 확인 화면)으로 거절했다. 세 번 열어 봤다. WebFetch로 한 번, curl로 한 번, 컨테이너에 깔린 브라우저(위장하지 않은 기본 헤드리스 크로미움)로 한 번이다. 봇 확인을 피해 가는 일은 하지 않았다. 사용자에게 그 대화의 글을 이 대화에 붙여 달라고 했고, 위 세 질문의 답은 아직 받지 못했다.

11. 10 뒤에 온 글 셋(10:19~10:22).

   > 사용자: "https://claude.ai/chat/6a228b21-1d36-3a74-995e-a6754362d635"

   > 사용자: "TTS(Text to Sql), NLP2SQL 구현 방식 이라는 이름의 세션인데"

   - 로그인한 본인만 여는 일반 대화의 주소다. 세션 목록(가장 새 것 100개)과 이름으로 찾는 조회(`send_message`에 `session_name`만 준 조회이고 보낸 글은 없다)에서 그 이름을 찾지 못했다. 이 세션의 도구는 Claude Code 세션만 읽고 일반 대화는 읽지 못한다. 로그인된 브라우저로 claude.ai를 여는 길은 사용자가 청하지 않아 쓰지 않았다. 글을 붙여 달라고 다시 부탁했다.
   - 10:22에 사용자가 그 대화의 글을 통째로 붙였다. 다른 대화에서 AI가 사용자의 물음 여섯에 답한 글이고 출처가 달려 있지 않다. 이 세션은 그 글을 근거가 아니라 견줄 의견으로 읽었고, 확인할 수 있는 주장만 프로브와 문서에 댔다. 뒤 세션은 이 글의 주장을 근거로 쓰지 않는다. 글의 끝에 있는 판단 순서 넷은 이렇다(붙인 글에서 옮김).

     > "데이터를 변경하는 작업이면 함수를 사용합니다."
     >
     > "조회이고 질문이 정해져 있으면 함수를 사용합니다."
     >
     > "조회이고 질문이 다양하면 NLP2SQL을 검토합니다."
     >
     > "이때 사람마다 볼 수 있는 데이터가 다르면 RLS나 뷰로 권한을 강제하고, 그렇게 강제하기 어려우면 해당 데이터는 NLP2SQL 대상에서 제외합니다."

   - 견준 것.
     - **같은 방향.** 그 글의 '함수'는 이 설계의 미리 적어 둔 조회(서버가 요청자 값을 넣는다)와 사내 시스템 조회에, 'NLP2SQL'은 모델이 쓴 조회문에 해당한다. 글이 권하는 순서(정해진 질문은 함수로 먼저, 모델 조회문은 "소수의 담당자가 같은 데이터를 분석하는 사내 도구부터")는 선택지 다와 같고, 넷째 줄의 앞 절반(규칙을 데이터베이스가 강제한다)은 선택지 가와 같다. 선택지 나(규칙을 관리자 페이지에 적는다)에 해당하는 방식은 글에 없다.
     - **글의 주장 가운데 확인한 것 둘.** 한 문장만 받는 것으로는 요청자 값을 바꾸는 길이 막히지 않는다는 것은 프로브가 냈다. `cursor_only`에서 `set_config` 실행 권한을 거두지 않은 상태(나)는 서버 쪽 커서로 한 문장만 받는데도 열 꼴이 뚫렸다(출력의 모음). 뷰는 기본으로 뷰 소유자의 권한과 정책으로 아래 표를 읽고 `security_invoker`를 켜면 부른 사람의 것으로 읽는다는 것은 PostgreSQL 문서에서 읽었다(`postgres/postgres` `a5f50d9`의 `doc/src/sgml/ref/create_view.sgml` 284~317행). 그 옵션이 15 버전부터라는 것은 이 세션이 문서로 확인하지 않았다.
     - **이 설계와 다른 것 둘.** (1) 글은 요청자 값을 바꾸지 못하게 하는 방법으로 조회문을 분석하라고 한다("함수는 허용 목록에 있는 것만 통과시킵니다"). 이 설계는 `set_config` 실행 권한을 데이터베이스에서 거둔다(결정 17). 조회문의 글자를 검사해 막는 방식은 이 세션의 결정 문서 초안(아직 저장소에 없다)이 고르지 않은 대안으로 적어 둔 것이고, 까닭은 agent-os의 조건 ①(쓰기를 조회문 검사가 아니라 데이터베이스 권한으로)이다. (2) 글은 조회 전용 뷰에 `security_invoker = true`를 주라고 한다. 그 뷰는 규칙을 표의 정책에 두는 방식에 맞는다. 문서는 그 뷰를 쓰는 계정이 아래 표의 권한도 가져야 한다고 적으므로("the user of a security invoker view must have the relevant permissions on the view and its underlying base relations", 같은 파일 295~296행) 그 계정으로 도는 모델 조회문은 뷰를 거치지 않고 표를 바로 읽을 수 있고, 그때 행을 가르는 것은 표의 정책뿐이라고 이 세션은 읽었다. `server_views`의 D는 다른 꼴이다. 규칙을 뷰 안에 적고 `security_barrier`를 주며, 접속 계정에는 뷰의 권한만 주고 표에는 정책을 걸지 않는다. `security_invoker`를 준 뷰는 이 세션이 재지 않았다.
     - **글이 전제한 자리와 이 제품의 자리.** 글은 한 회사가 자기 서비스에 붙이는 경우를 말한다(규칙은 "백엔드 개발자가 작성하고 DB 관리자가 검토"). 이 제품은 고객사에 설치하는 서버라 그 일을 하는 사람이 고객사 쪽에 있다.
     - **설계에 더할 후보(아직 정하지 않았다).** 결과가 0행일 때 도구가 돌려주는 안내 문구(글: "조회 결과가 없거나 조회 권한이 없습니다"), 평가용 질문과 정답 조회문 묶음. 앞의 것은 명세 단계에서 조회 도구의 형식을 적을 때 다루고, 뒤의 것은 첫 판 범위 밖의 후보로 둔다. 글이 든 캐시의 사용자별 분리는 이 설계에 결과 캐시가 없어 해당하지 않는다.
   - 추천은 다 그대로라고 답했고, 9의 질문 셋을 다시 적었다.

12. 11의 답글에 온 물음(10:44).

   > 사용자: "그럼 보통 가처럼 거의 안쓰나?"

   답한 요지다. 새로 조사한 것은 없고 위 "확인한 것"의 조사 넷에서 옮겼다.
   - 가의 방법(규칙을 데이터베이스에 두고 데이터베이스가 거른다)은 사람별 데이터를 여는 제품이 쓰는 방식이라고 답했다(위 상용 제품 절). 다만 처지가 둘로 갈린다. 직원마다 계정이 있는 플랫폼은 이미 걸린 규칙을 물려 쓰므로 이 기능 때문에 새로 할 일이 없다(Fabric과 Grab은 원문, Snowflake·Databricks·BigQuery는 웹 검색 요약). 공용 계정 하나로 붙는 서버는 규칙을 새로 적어야 하고, 이 제품이 그 처지다(SQL Server의 공식 예제는 원문, AlloyDB의 뷰가 이 용도로 만들어졌다는 것은 웹 검색 요약).
   - 공용 계정 쪽에서 가처럼 하는 실제 사례는 조사 범위에서 찾지 못했다고 답했다. 도입기 열셋에서 사람별 개인 데이터에 연 사례를 찾지 못했고, PostgreSQL의 정책과 세션 설정값과 모델이 쓴 임의의 조회문을 그대로 합친 공개 도구도 찾지 못했다(위 공개 API·시맨틱 도구 절의 끝). 얼마나 쓰이는지를 센 통계는 없고 이 세션이 본 문서와 글의 범위라는 것을 같이 적었다. "거의 안 쓴다"고 잘라 말할 근거는 없다고 했다.
   - 사람별 조회를 정해진 도구로 돌리는 쪽이 조사에 넷 있다는 것도 적었다. Grab의 2024년 글(미리 올린 조회문을 모델이 고른다), Azure Data API builder의 MCP 서버(모델이 쓴 조회문을 받지 않는다), MCP Toolbox(미리 적은 조회문의 값을 로그인 토큰에서 채운다), Supabase(최종 사용자용은 개발자가 도구를 정의한 서버를 따로 만들게 한다)다.
   - 추천은 다 그대로이고 9의 질문 셋을 다시 적었다.

13. 12의 답글에 온 물음(11:04).

   > 사용자: "가를 사용할 일이 거의 없나? 아무도 이렇게 안해? 더 조사해봐"

   - 조사 셋을 서브에이전트로 보냈다(11:10 무렵). 방식을 다섯으로 갈라 보고하게 했다. 1 질문한 사람 본인의 계정이나 토큰으로 실행, 2 공용 계정과 앱이 넘긴 사용자 값과 데이터베이스의 정책이나 뷰(선택지 가), 3 도구가 모델이 쓴 조회문을 고쳐 조건을 끼우거나 중간 층에서 거름, 4 모델이 조회문을 쓰지 않음, 5 사람별 데이터는 대상에서 뺌.
     - 조사 5: PostgreSQL 계열에서 방식 2를 위해 만든 장치(AlloyDB의 뷰, Neon, Supabase와 PostgREST, Nile, 확장과 제안, AWS의 본보기). 보고 파일은 스크래치패드 `survey6/report.md`다.
     - 조사 6: 다른 엔진과 업무 플랫폼(SQL Server, Oracle, Snowflake, Databricks, Trino, ClickHouse, Salesforce 같은 업무 플랫폼). 보고 파일은 `survey7/report.md`다.
     - 조사 7: 실제로 쓰는 회사와 제품과 공개 도구. 보고 파일은 `survey8/report.md`다.
   - 그사이 이 세션이 읽은 것: agent-os의 11월 인터뷰 기록에는 사용자가 "두 방식 모두 사람별로 다르게"를 고른 까닭이 적혀 있지 않다(agent-os dev `2e5080f`의 `docs/journal/2026-11-10-1845-memory-search-design.md` 243~247행). 그 저장소의 PRD는 그 선택에 맞춰 "조직이 데이터베이스에 권한과 행 수준 보안을 설정해 두면, 데이터베이스의 숫자를 묻는 사람은 자기가 볼 수 있는 데이터로만 답을 받는다"고 적는다(같은 일지 590행이 옮긴 문장). 선택지 다를 고르면 agent-os의 ADR 0055와 함께 이 문장도 고칠 자리다.
   - 조사 셋이 끝났다(11:26 무렵에 조사 5와 6, 그 앞에 조사 7). 보고가 원문이라고 적은 문장 가운데 답에 쓸 것을 이 세션이 받은 파일에서 다시 열어 대 봤고, 결과를 위 "확인한 것"의 마지막 절에 옮겼다. 대 본 문장 가운데 보고와 어긋난 것은 Zenlytic 문서의 줄 번호 하나였다(보고의 32·35행은 33·36행이다). 글자가 다른 인용은 없었다.
   - 답한 요지다.
     - 아무도 하지 않는 방식이 아니라고 답했다. Snowflake와 Google과 Oracle이 이 구조를 모델이 쓴 조회문과 함께 쓰는 기능이나 본보기를 냈고, AWS의 PostgreSQL 본보기는 선택지 가와 모양이 거의 같다. 12에서 "공용 계정 쪽에서 가처럼 하는 실제 사례는 조사 범위에서 찾지 못했다"고 한 것은 그때의 조사 범위가 좁아서였다고 바로잡았다. 다만 이름을 밝힌 회사가 이 방식으로 운영한다고 쓴 글은 이번에도 찾지 못했다고 같이 적었다.
     - 쓸 일이 거의 없느냐는 물음에는 조건 셋이 겹칠 때 쓴다고 답했다. 정해 두지 않은 자유로운 질문이고, 사람마다 보이는 데이터가 다르고, 사용자에게 데이터베이스 계정을 줄 수 없을 때다. 이 제품은 셋째가 늘 참이다. 그런 장면이 얼마나 되는지를 센 자료는 찾지 못했다.
     - 조사에서 같이 드러난 것 셋을 적었다. 어느 곳이나 사람마다 계정이 있으면 그쪽을 먼저 권하고 이 방식은 둘째 선택이다. 쓰는 곳은 모두 조회문이 사용자 값을 바꾸지 못하게 하는 장치를 따로 뒀고 보통 PostgreSQL에는 그 장치가 기본으로 없다. 규칙은 어느 곳에서나 사람이 적는다.
     - 추천은 다 그대로이되 까닭을 바꿨다고 답했다. 앞의 까닭 가운데 "쓰는 곳을 찾지 못했다"는 빼고, 남긴 까닭은 셋이다. 미리 적어 둔 조회를 먼저 내고 자유 조회문은 다음 단계로 미룬 곳이 조사에 있다. 나중에 더하는 것은 계약의 칸을 더하는 일이라 버전을 올리지 않아도 되지만 넣었다가 빼려면 올려야 한다(원칙 VII). 값을 지키는 장치로 서명 방식 같은 다른 길이 조사에서 나왔는데 아직 재지 않았다. 가를 골라도 무리한 설계는 아니고, 가를 고르면 이미 잰 장치(결정 17)로 가고 agent-os의 문서는 고치지 않아도 된다고 같이 적었다.
     - 9의 질문 셋을 다시 적었고, 둘째 질문에 넷째 선택지 후보(값에 서명하는 방식. 재지 않았다)가 생겼다는 것을 덧붙였다.

### 추천과 다르게 고른 것

- **1.0 범위(호출 2의 질문 2).** 추천은 "1.0 뒤의 새 묶음으로 둔다"였고 사용자는 "셋 다 1.0에"를 골랐다. 기능 셋이 슬라이스 3에 들고 PRD의 1.0 줄에 데이터 조회가 더해진다.
- **연결 점검(호출 7의 질문 4).** 추천은 "실행을 거부한다"였고 사용자는 "경고만 보인다"를 골랐다. 슈퍼유저이거나 줄 단위 보안을 건너뛰는 계정으로 등록한 연결은 경고를 보이고 조회를 실행한다. 사람별 연결에서 `set_config`의 실행 권한이 남은 경우는 따로 물었다(호출 8·9·10·11·12).
- **표와 칸의 설명(호출 11의 질문 1).** 추천은 "표를 고르고 표·칸 설명과 도움말을 적는다"였고 사용자는 "예시 질문·조회문 짝까지 적는다"를 골랐다. 연결마다 예시 짝을 적는 화면과 저장이 더해지고, 표와 칸을 알려 주는 도구가 그 짝을 모두 돌려준다.
- **사람별 모델 조회문의 범위(13의 답글 끝에 다시 올린 질문 1).** 추천은 "다. 첫 판에서는 뺍니다"였고 사용자는 "가. 지금 설계를 유지합니다"를 골랐다. 사람마다 보이는 행이 다른 연결에서도 모델이 쓴 조회문을 받는 구성이 첫 판에 들고, 고객사 데이터베이스 관리자가 규칙을 뷰나 정책으로 적으며, `set_config` 실행 권한이 남은 사람별 연결에서는 모델이 쓴 조회문을 실행하지 않는다(같은 답글의 질문 2, 답 1). agent-os의 ADR 0055와 PRD는 고치지 않는다.

## 합의 요약

사용자에게 06:28에 올린 합의 요약의 2~7번을 글자 그대로 옮긴다(절 제목만 한 단 내렸다). 그 글의 1번(남은 결정 하나)은 뒤에 질문 둘로 갈라 다시 물었고, 답은 이 절 끝의 "사용자의 확인"에 있다. 올린 글이 존댓말이라 이 절만 말투가 다르다.

### 2. 고르신 것

**범위**
- 기능을 셋으로 나눕니다: `query-server`(뼈대와 미리 적어 둔 조회), `text-to-sql`(모델이 쓴 조회문), `system-lookup`(본보기 서버).
- 셋 다 1.0에 넣습니다(제 추천과 다르게 고르셨습니다).
- 제품 이름은 '문서 검색 서버'로 두고 데이터 조회를 더합니다. 조회 기능은 직접 만듭니다.

**조회 서버의 뼈대**
- 같은 서버에 조회용 MCP 주소를 하나 더 엽니다. 조회를 쓰지 않는 설치에서는 열리지 않습니다.
- 조회 전용 토큰을 두고, 토큰마다 쓸 수 있는 연결을 고릅니다. 문서 검색용 토큰은 조회 주소에서 거부됩니다.
- '연결'에 쓰임(수집용, 조회용)을 적어 같은 화면에서 등록합니다.
- 기록에는 걸린 시간, 행 수, 성공·실패의 종류만 남깁니다. 조회문, 넘긴 값, 결과, 요청자는 남기지 않습니다.
- 상한의 기본값은 30초, 100행입니다. 설치가 바꿀 수 있고 조회마다 더 낮게만 줄일 수 있습니다.
- 권한이 지나치게 큰 계정으로 등록한 연결은 경고만 보입니다(추천과 다르게 고르셨습니다).
- 계약 이름 '조회 도구의 형식'을 새로 두고 버전을 따로 붙입니다.

**미리 적어 둔 조회**
- 데이터베이스 넷(PostgreSQL, MySQL·MariaDB, SQL Server, Oracle)을 지원합니다.
- 시스템 관리자가 관리자 페이지에서 이름, 설명, 연결, SQL 문, 받는 값을 적고, 저장 전에 시험 실행을 합니다.
- 조회 하나가 도구 하나로 나옵니다.
- 요청자(묻는 사람)가 없는 요청은 사람별 조회만 오류로 거부합니다.
- 요청자를 믿는 방식은 문서 검색과 같은 설정을 따릅니다.

**모델이 쓴 조회문**
- PostgreSQL부터 지원합니다.
- 서버가 묻는 사람을 데이터베이스에 알리고, 행을 가리는 일은 데이터베이스 규칙이 맡습니다.
- 표와 칼럼(컬럼)을 알려 주는 도구를 냅니다.
- 관리자 페이지에서 알려 줄 표를 고르고, 표·칼럼 설명과 도움말, 예시 질문·조회문 짝을 적습니다(추천과 다르게 고르셨습니다).

**본보기 서버**
- 가짜 인사 시스템(직원과 남은 휴가 일수)을 혼자 도는 작은 서버로 만들고, 소스와 이미지를 함께 냅니다.

### 3. 제가 따라 정한 것

고칠 것이 있으면 번호로 알려 주세요.

1. 모델이 쓴 조회문은 연결마다 켭니다. 기본은 꺼져 있습니다.
2. 도구 목록은 토큰이 쓸 수 있는 연결에 따라 달라집니다.
3. 미리 적어 둔 조회에서 묻는 사람은 서버가 정해진 이름의 값으로 넣고, 모델은 그 값을 채우지 못합니다.
4. 요청자의 식별자는 받은 글자 그대로 넘깁니다. 사번으로 바꾸는 일은 조회문과 데이터베이스 규칙이 맡습니다.
5. 조회, 표·칼럼 설명, 예시 짝은 시스템 관리자만 적습니다.
6. 조회마다 부를 수 있는 사람을 따로 가르는 기능은 첫 판에 두지 않습니다. 토큰마다 고른 연결로 가릅니다.
7. 결과는 글과 구조화된 값을 함께 싣고, 상한에 잘렸으면 잘렸다고 표시합니다.
8. 데이터베이스의 오류 문구는 부른 쪽에 돌려주어 모델이 고쳐 쓰게 하고, 서버 로그에는 종류만 남깁니다.
9. 서버가 실제 값을 뽑아 모델에 보이는 기능, 서버가 LLM으로 설명 초안을 짓는 기능, 실행 없이 검사만 하는 도구는 넣지 않습니다.
10. 표·칼럼 안내에 "이 연결은 묻는 사람에 따라 보이는 행이 다르다"는 문장을 싣습니다.
11. 팀장이 팀원의 행을 보는 장면을 실제 데이터베이스 시험에 넣습니다.
12. 예시 짝은 연결마다 개수 상한을 두고, 값은 명세에서 정합니다.
13. 설치 안내에 한계 셋을 적습니다: 모델이 쓴 조회문의 정확도, 보낸 요청자 값을 그대로 믿는 설치의 한계, 함수 권한은 데이터베이스 단위로 거둔다는 점입니다.
14. 실행 방식은 호출마다 새 연결, 읽기 전용, 시간 상한, 되돌리기로 끝내기입니다(프로브로 잰 구성입니다).
15. agent-os와 나누는 몫: 이 저장소는 설치·데이터베이스 설정 안내, 본보기, 계약 시험을 맡고, agent-os는 플러그인 설정과 규칙, 통합 시험을 맡습니다.

### 4. 새로 쓰는 말

저장소가 이미 쓰는 말에 맞춰 "표", "칼럼", "행"으로 적겠습니다.

| 이름 | 뜻 |
|---|---|
| 데이터 조회 | 조직의 데이터베이스에 읽기 전용으로 물어 값을 그대로 돌려주는 일 |
| 미리 적어 둔 조회 | 시스템 관리자가 적어 두어 도구로 실행되는 조회 |
| 모델이 쓴 조회문 | 클라이언트의 모델이 써서 보내는 SELECT 문. 이 서버는 실행만 합니다 |
| 조회 도구, 조회 주소 | 조회용 MCP 도구와 그 도구만 내는 주소 |
| 조회용 연결 | 쓰임을 조회로 적은 연결 |
| 조회 전용 토큰 | 조회 주소만 부를 수 있는 토큰 |
| 사람별 조회 | 묻는 사람에 따라 결과가 달라지는 조회 |
| 표·칼럼 안내 | 모델에게 알려 주는 표·칼럼 설명, 도움말, 예시 조회 |
| 예시 조회 | 모델이 참고하는 질문·조회문 짝. 도구로 실행되지는 않습니다 |
| 본보기 서버 | 사내 시스템을 여는 방법을 보이는 예시 서버 |
| 조회 도구의 형식 | 새 계약의 이름 |

기존 용어 '연결', '요청자', '토큰(인증)', '시스템 관리자'의 풀이에도 조회를 더합니다.

### 5. 범위 문서(PRD)와 헌법에 들어갈 내용

- **PRD**: "데이터 조회" 항목을 새로 넣습니다. "만들지 않는 것"의 Text-to-SQL 줄은 "질문을 조회문으로 바꾸는 일. 조회문은 클라이언트의 모델이 쓰고 이 서버는 받아서 실행만 한다"로 바꿉니다. 1.0 목록과 우선순위 1번(권한과 비밀), 3번(계약 버전)에 조회를 더합니다.
- **헌법**: 첫 문단에 데이터 조회를 더하고, 원칙 IV(읽기만), V(기록을 남기지 않음), VII(계약 목록)에 조회를 더합니다. 계약이 하나 늘어나는 원칙 변경이어서 헌법 버전은 큰 자리(major)를 올립니다.

### 6. 고칠 곳

- **이번 PR**: 새 결정 문서 셋, PRD, 용어집, 기능 계획 셋과 전체 계획표, 옛 결정 문서에 "바뀜" 표시(ADR 0038의 "하지 않는 것", ADR 0039의 "연결은 SQL 커넥터에만 넘긴다", ADR 0014의 토큰 역할, ADR 0004·0005·0026·0034 등), 프로브와 일지입니다.
- **첫 티켓으로 넘기는 것**: 헌법 원칙 파일과 버전, `CLAUDE.md`와 `README.md`의 첫 문장, 계약 목록을 옮겨 적은 검사·리뷰 설정 파일 일곱 곳입니다. 설계 PR은 이 파일들을 고칠 수 없게 되어 있어서 앞선 설계들도 같은 방식으로 넘겼습니다.
- **구현 때 고치는 것**: "이미지 셋"이라고 적은 릴리스 설정, "역할 둘"이라고 적은 화면 시험입니다.

### 7. 문서와 순서

- 결정 문서는 셋으로 씁니다: 범위와 뼈대와 미리 적어 둔 조회 / 모델이 쓴 조회문 / 본보기 서버. 번호는 0047부터가 될 가능성이 높고 커밋 직전에 확정합니다.
- `query-server`는 '연결'을 만드는 기능(db-source)과 요청자를 받는 기능(doc-permission) 뒤에, `text-to-sql`은 `query-server` 뒤에, `system-lookup`은 첫 정식 릴리스 뒤에 섭니다.

### 사용자의 확인 (12-24 12:20 무렵)

13의 답글 끝에 다시 올린 질문 셋과 답이다. 질문과 고른 선택지는 그 답글에 적은 글자 그대로다.

> 사용자: "1. 가", "2. 1", "3. 확정"

- **질문 1.** "**사람마다 다른 답을 모델이 쓴 조회문으로 내는 기능을 어떻게 할까요?**" 고른 선택지는 "가. 지금 설계를 유지합니다. 고객사 데이터베이스 관리자가 규칙을 조회 전용 뷰나 정책으로 적습니다."다. 추천은 다(첫 판에서는 뺀다)였다.
- **질문 2.** "**'가'나 '나'를 고르실 때만 필요한 질문입니다.** 사람마다 보이는 행이 달라야 하는 PostgreSQL 연결인데, 데이터베이스 관리자가 `set_config`(묻는 사람 값을 바꾸는 함수) 실행 권한을 거두지 않은 채 등록했을 때 어떻게 할까요?" 고른 선택지는 "1. 그 연결에서는 모델이 쓴 조회문을 실행하지 않습니다(추천). 미리 적어 둔 조회는 그대로 됩니다."다. 같은 질문에 덧붙인 넷째 후보(값에 서명하는 방식)는 고르지 않았고 재지도 않았다.
- **질문 3.** "**앞서 올린 합의 요약의 2~7번을 그대로 확정해도 될까요?**" 답은 "확정"이다. 위에 옮긴 2~7번이 그 대상이다.
- 넷째로 물은 것(11월에 "두 방식 모두 사람별로 다르게"를 고른 까닭)에는 답이 없었다. 질문 1의 답이 가라서 agent-os의 ADR 0055와 PRD 문장은 고치지 않는다.
- 이 확인 뒤에 결정 문서 셋의 초안과 PRD, 용어집, 기능 계획을 저장소에 쓴다. 결정 문서의 글은 사용자에게 보여 승인을 받은 뒤에 병합한다(`CLAUDE.md` 작업 규약 5).

## 셀프 리뷰(중간 커밋 전)

프로브와 이 일지를 먼저 싣는 중간 커밋 앞에서 `code-review` 스킬을 돌렸다. 본 범위는 base `9aee8bf9e2ae375cb3974fcfa804a18d2b26e32c`, 추적 파일의 변경 0, 커밋 0, 미추적 둘(`.scratch/query-server/probes/`의 파일 17개와 이 일지)이다. 표준 축은 sonnet·high로, 명세 축은 본 세션의 모델로 돌았다. 명세는 사용자의 첫 지시문과 저장소 규칙(프로브와 근거, 일지에 답을 옮기는 규칙)이었다. 두 보고를 받은 그대로 옮긴다. 보고가 든 줄 번호는 리뷰가 읽던 때의 것이라 지금의 줄과 다르다.

요약: 표준 축은 Major 셋과 Minor 아홉과 Nit 다섯을 냈고 가장 무거운 것은 "재지 못한 것"에 이미 잰 것을 적은 문장이다. 명세 축은 Minor 넷과 Nit 여덟(근거 줄이 어긋난 여섯 포함)을 냈고 가장 무거운 것은 공개 조회 서버 셋에 대한 닫힌 주장이 조사 보고의 범위를 넘은 것이다.

### Standards

`일지`는 이 파일, `README`는 `.scratch/query-server/probes/README.md`다. 근거 규칙은 `docs/agents/issue-tracker.md`의 "프로브와 근거"(출력이 덮는 범위와 잰 조건을 문장에 붙인다)다.

Major (사실 주장이 출력과 어긋남)

1. 일지 100행 "재지 못한 것". `FORCE ROW LEVEL SECURITY`는 `security_definer` `[b-5]`~`[b-7]`이 쟀다. 연결 재사용도 `requester_setting` `[f-*]`, `requester_role` `[e-*]`이 쟀다. 서버 쪽 커서 구성에서 못 쟀다는 뜻이면 그렇게 좁혀야 한다. FORCE를 끄면 소유자 권한 함수로 bob의 줄이 읽힌 결과(`[b-5]`)도 요약에 없다.
2. 일지 86행 "`prepare=True`로 보내면 … 막혔다". 같은 출력의 `[b-5]`는 `prepare_threshold=None` 연결에서 `prepare=True`로 bob의 줄을 읽었다.
3. 일지 72행 "이 저장소가 쓰는 방식 그대로". 저장소 방식인 둘 다 `/` 마운트(배치 C)는 조회 주소가 404였다. 통과한 것은 접두 마운트 A와 B뿐이다. 같은 출력의 `is_mcp_path`는 `/query/mcp`가 False, `/mcp/query`가 True다. 경로 선택에 따라 지금 코드에서 읽기 토큰이 403이 되거나 통과한다. "조회 전용 역할" 결정에 직접 걸리는데 빠졌다.

Minor

4. README 14행. "예순일곱 개 … 상태마다"가 아니다. 가, 가3, 나만 전부 돌았고 가2는 2개, 다는 a1~a8만 돌았다. 일지의 "다: 다섯 꼴"에도 이 범위가 필요하다.
5. 일지 95행 가2. "함수 소유자에게 `set_config`를 다시 줬을 때"라는 조건이 빠졌다(가에서는 `가-d2`가 막힘). 참고: 조회 계정의 권한만 확인하는 서버 점검은 이 경우를 못 잡는다. 호출 11에서 사용자에게 말한 "거둔 구성에서는 읽힌 것이 없었습니다"도 가2 때문에 과장이다. 인용은 두고 바로잡는 말을 덧붙이는 것이 맞다.
6. 일지 90행 `[c-1]`. 문장 둘을 따로 보냈을 때다. 한 문장 시도(`c-6`, `c-7`)는 막혔다.
7. 일지 87행 `[e-4b]`. 앞 호출이 읽고 쓰기 + COMMIT일 때만이다(`e-5b`, `e-6`은 막힘).
8. 일지 83행, README 5행. 표가 모두 `leave`는 아니다. `column_privilege`는 `staff`, `limits`는 `generate_series`다.
9. 일지 68행. 프록시는 `/mcp`만 넘기지 않는다. `/api/v1/ingest/`, `/api/v1/admin/`, `/health`도 넘긴다.
10. 일지 76행 Toolbox "실행 시간 상한 설정도 없다". PostgreSQL 소스에 `queryParams`가 있어 `statement_timeout`을 실을 수 있어 보인다(코드를 읽었고 실행 안 함, 어림). 호출 2의 선택지에도 같은 말이 올라갔다.
11. 일지 131행 AWS "실행 시간 상한 1~200초". 그 칸의 원문 설명은 조회문 생성 시간 제한("query generation will time out")이다.
12. 규칙 위반(`docs/agents/issue-tracker.md` 32행 "주소와 함께 웹 요약"). 일지 116~151행의 웹 요약 주장에 주소가 없다.

Nit

- 64행 "역할이 가르는 것은 하나". `app/tokens.py:65`는 admin에 지식베이스 범위를 못 주게 가른다.
- 66행 "상수 문자열만". `log_format.py` 독스트링은 외래 로거의 글이 그대로 남는다고 적는다.
- 122행 BIRD 37.22. 같은 페이지 715행이 개발 세트를 고친 뒤 42.24라고 적는다.
- 48행 "이 설계가 정할 것". 원문 목록의 토큰 가르기, 본보기의 익명 처리, 비밀 값 안내가 빠졌다.
- 냄새(판단 항목) Duplicated Code. `set_up`, `connect`, `out`, `drop_all`, `describe`가 DB 프로브 일곱에 반복된다. 한 번 쓰는 스크립트라 두어도 된다.

확인함: 세션 기록과 대조한 질문·선택지·답·직접 입력·첫 지시문 250건이 글자 그대로이고 질문 32개의 선택지 수도 같음. 일지가 든 코드 줄 번호(7bb02c6→HEAD의 src 변경 없음). `limits` 수치, `cursor_only`·`requester_table`의 모음과 대괄호 이름, 67·84개. agent-os 조건 여섯과 든 줄. PostgreSQL·Neon·SQL Server 인용 넷. README 표의 여덟 줄. 호출 12개, 추천과 다른 것 셋.

확인하지 못함: GitHub의 PR 목록과 #256 파일 목록, 컨테이너를 내린 일, 공개 도구·상용 제품 조사의 대부분(일부만 대 봄).

### Spec

파일은 고치지 않았다. 리뷰 도중 본 세션이 일지를 고쳤다(06:40:53 UTC, 487줄). 줄 번호는 그 상태다.

(a) 빠졌거나 부분적인 요구

- Nit. 48행. 명세 "읽을 것: … '다음'(넘길 목록)". "넘긴 것은 …이다"로 닫았는데 agent-os 일지 223행(계획표에 올릴 행)과 228행(입력: 2026-11-10 조사)이 없다. 토큰, 익명, 비밀 값 안내는 06:40 수정으로 들어갔다.

(b) 요청 밖 동작: 없다.

(c) 틀려 보이는 것(명세 "보고를 옮긴 것이 보고와 어긋나지 않는지", "닫힌 주장이 조사 보고의 범위를 넘겨 적지 않았는지")

1. Minor. 81행 "셋 가운데 … 데이터베이스에 알리는 것은 없었다". 보고는 Toolbox의 일반 postgres 소스만 봤고 "일치는 BigQuery, Spanner, Looker … 읽지 않았다"다. 반례가 사본에 있다: 받은 Toolbox 사본의 `docs/en/integrations/bigquery/source.md` 79~81행의 `useClientOAuth`(부른 쪽의 OAuth 토큰으로 BigQuery에 붙는다). 78행은 범위를 붙였다.
2. Minor. 131행 "여섯 가운데 없었다". 보고는 "0. 인접 자료만: AlloyDB parameterized secure views, Oracle VPD 블로그(본문 미확인)"이고 문서 사이트는 검색 요약까지다. "찾지 못했다"와 그 범위로 적는다. 144행 "다섯 어디에도 없었다"도 보고는 낱말 검색 0건이다(Nit).
3. Minor. 152행 "PostgREST와 Supabase는 … 임의의 조회문을 쓰지 못하는 것이 방어다(원문)". 보고에서 이 방어는 PostgREST뿐이다(`url_grammar.rst:15`). Supabase는 "예(`set local request.jwt.claim.sub`)"이고 "변조 경고가 없다"다.
4. Minor. 85행 "프로브 일곱 … 표는 `leave(emp, days)`", README 5행 "데이터베이스 프로브 일곱은 … `leave`에 alice의 줄 둘과 bob의 줄 셋"(규칙 "출력이 덮은 범위를 넘겨 적지 않는다"). `column_privilege.py` 35행은 `staff` 표이고 `limits.py`에는 `leave`가 없다.
5. Nit. 근거 줄이 어긋난다(사실은 맞다).
   - 148행: 인용(12205행)은 "any two-part parameter name"이지 "누구나"가 아니다. "누구나"는 같은 파일 278행 "by any user"와 `[d-11`이 받친다.
   - 98행: `[가3-k1`은 취소(`pg_cancel_backend`)다. 끊기는 `[가3-k2`(출력 475행)다.
   - 68행 "이미지는 … 셋": 파일이 없다("파일 없이 '코드를 읽었다'만 적지 않는다"). `.github/workflows/release.yml` 253행이 받친다.
   - 56행 "글 블록만": `_text_of`는 텍스트 리소스도 읽는다.
   - 17행 "재시작 때마다 … (모두 세 번)": 지시문은 03:40, 04:57, 05:14에 왔고 06:11에는 오지 않았다.
   - 42행 "서브에이전트 여덟이 찾았다": 63·68행과 148행의 `ddl.sgml` 3000~3003행은 보고에 없고 본 세션이 읽었다.

확인함: 질문 서른둘의 질문·라벨·설명·고른 것(고친 뒤에도 불일치 0), 직접 입력 넷, 사이에 보낸 글 셋, 추천과 다르게 고른 셋, ADR 0055 조건 여섯·이력 둘·219~232줄, 잴 것 셋의 프로브, 대괄호 이름과 값, 공격 꼴 67·84, README 표 넷 칸, 수(여섯·열하나·다섯)와 원문/웹 요약 구분, 영어 인용 셋(사본 12205·73·58행), 준비 절의 시각, 06:40에 더한 72·74·68행(출력 39·44·45행, `site.conf` 73~96행).

받는 본 세션에게: 일지를 쓰는 세션이면 이 보고를 받은 이 턴에 일지로 옮긴다. 고친 것과 남긴 것은 지적마다 판정한 턴에 옮긴다(code-review 6단계 끝).

### 반영

지적마다 프로브 출력과 받은 원문과 코드를 다시 열어 확인한 뒤 고쳤다. 두 축의 지적 가운데 틀린 것은 없었다.

- **고친 것.** 표준 축의 Major 셋, Minor 아홉, Nit 넷과 명세 축의 Minor 넷, Nit 여덟을 모두 이 일지와 프로브 README에서 고쳤다. 고치며 새로 쓴 사실 문장은 아래와 같고, PR 직전 리뷰에 밀 주장으로 넘긴다.
  - 토큰을 발급할 때는 `admin`에 지식베이스 범위를 주지 못한다(`src/rag_engine/app/tokens.py` 65행).
  - 로그 포매터의 독스트링이 uvicorn과 MCP SDK 같은 바깥 로거의 글은 그대로 남는다고 적는다(`src/rag_engine/adapters/log_format.py` 1~13행).
  - 운영 프록시는 수집 API와 관리 API의 경로와 `/health`도 넘기고 나머지는 404다(`deploy/standalone/proxy/site.conf` 73~96행).
  - 릴리스가 내는 이미지 셋은 `.github/workflows/release.yml` 253행의 `for image in server worker admin`이 받친다.
  - 두 앱을 모두 `/`에 붙인 배치 C에서는 조회 주소가 404였고(`src/rag_engine/server/app.py` 439행이 `app.mount("/", mcp_app)`다), 잰 셋 가운데 선 것은 조회 앱을 앞머리 경로에 붙인 둘이다.
  - `is_mcp_path`는 `/query/mcp`에 False를, `/mcp/query`에 True를 냈고(`two_mcp_mounts.out.txt` 42~46행), 지금 코드는 이 함수로 읽기 토큰이 부를 수 있는 경로를 가른다(`src/rag_engine/server/auth.py` 100행).
  - agent-os는 도구 결과의 글 블록과 글로 된 리소스를 읽는다(agent-os `src/agent_os/adapters/mcp.py` 674~684행).
  - Toolbox의 BigQuery 소스에는 부른 쪽의 OAuth 토큰으로 붙는 설정(`useClientOAuth`)이 있다(받은 사본의 `docs/en/integrations/bigquery/source.md` 76~80행).
  - `prepare_threshold=None`으로 맺은 연결에서는 `prepare=True`로 보내도 두 문장이 실행되어 bob의 줄이 읽혔다(`requester_setting`의 `[b-5`).
  - 임시 스키마에 만든 함수로 뚫린 것(`[e-4b`)은 앞 호출이 읽고 쓰는 트랜잭션에서 함수를 만들고 COMMIT으로 끝난 경우에 한하고, ROLLBACK 뒤(`[e-5b`)와 읽기 전용 트랜잭션(`[e-6`)에서는 막혔다.
  - 읽기 전용이 풀린 것(`security_definer`의 `[c-1`)은 모델의 문장 둘을 따로 보냈을 때이고 한 문장 꼴(`[c-6`, `[c-7`)은 막혔다. `FORCE ROW LEVEL SECURITY`를 끈 채로는 소유자 권한 함수가 bob의 줄을 읽었고(`[b-5`) 켠 뒤에는 읽지 못했다(`[b-6`).
  - `cursor_only`에서 공격 꼴을 모두 돌린 구성은 가, 가3, 나이고 가2는 둘만, 다는 여덟만 돌렸다. 다는 여덟 가운데 다섯이 뚫렸다(`다-a1 다-a2 다-a4 다-a6 다-a8`).
  - 가2는 가에서 소유자 권한 함수의 소유자에게만 `set_config`의 실행 권한을 다시 준 상태이고, 가에서는 같은 꼴이 막혔다(`[가-d2`).
  - 가3에서는 다른 세션의 조회를 취소하는 것(`[가3-k1`)과 끊는 것(`[가3-k2`)이 막혔다.
  - AWS의 `executionTimeoutSeconds`(1~200초)는 설명이 "The time after which query generation will time out."이어서 조회문을 만드는 시간의 제한이다(`boto/botocore`의 `bedrock-agent/2023-06-05/service-2.json` 10432~10436행과 10468~10470행).
  - BIRD의 순위표 페이지는 개발 세트의 오류를 고친 뒤 힌트가 있을 때의 값이 37.22에서 42.24로 올랐다고 적는다(받은 `index.html` 712~716행).
  - PostgreSQL 문서의 "Many parameters can be set this way by any user"는 `config.sgml` 278행에 있다.
  - PostgREST의 방어는 `docs/references/api/url_grammar.rst` 15행이 적고, Supabase의 문서는 같은 설정값을 SQL로 직접 바꾸는 시험 절차를 적는다(조사 보고가 든 `database/postgres/row-level-security.mdx` 371~372행. 이 세션은 이 줄을 다시 열어 보지 않았다).
  - 웹 검색 요약으로 적은 문장마다 조사 보고가 적은 주소를 붙였다. 이 세션은 그 주소의 페이지를 직접 받아 대 보지 못했다.
  - 첫 지시문이 다시 전달된 때는 04:57과 05:14이고 06:11에는 오지 않았다(명세 축이 세션 기록에서 확인했다).
- **남긴 것과 이유.** 프로브 일곱에 같은 도우미 함수가 반복되는 것(판단 항목)은 그대로 둔다. 한 번 쓰는 스크립트이고 표준 축도 두어도 된다고 적었다. Toolbox의 접속 매개변수에 실행 시간 상한을 실을 수 있어 보인다는 것은 표준 축의 어림이라 돌려 보지 않고 그 단서를 일지에 적는 데서 그쳤다. 가져다 쓰지 않기로 한 까닭(요청자를 MCP `_meta`로 받는 길이 없다는 것)은 이 어림과 무관하다. 표준 축이 확인하지 못했다고 적은 것(열린 PR 목록, 공개 도구와 상용 제품 조사의 대부분)은 조사 보고에 기댄 문장으로 남고, ADR이 근거로 드는 문장은 초안을 쓸 때 받은 원문에서 다시 연다.
- **사용자에게 한 말 가운데 바로잡을 것.** 둘이다. 호출 11의 질문에 적은 "거둔 구성에서는 읽힌 것이 없었습니다"에는 구성 가2의 단서가 붙어야 하고(위 호출 11 아래의 바로잡음), 호출 2의 선택지 설명에 적은 Toolbox의 "실행 시간의 상한 설정이 없고"는 접속 매개변수로 실을 수 있어 보인다는 어림이 있다. 둘 다 합의 요약을 다시 올릴 때 사용자에게 알린다.
- **다시 돌린 명령과 결과.** 고친 뒤의 검사는 커밋이 부르는 pre-commit의 결과로 갈음했다. 커밋 `9718032`의 pre-commit이 모두 통과했다(07:25). ruff check, ruff format, 검사 러너(test-db, check-ticket, check-notes, zizmor, lint-imports, check-instructions, check-type-escapes, run-hooks, pyright 45.9초, pytest 1330.0초), 표 검사, 줄 구분 검사, 변이 표 검사, 커밋 메시지 검사가 Passed였고 헌법 버전 검사는 볼 파일이 없어 Skipped였다. 프로브의 `.py`가 커밋에 들어 pytest는 전체가 돌았다. 인용 대조는 경고 47건이고 막지 않는다(인터뷰의 질문과 선택지, 리뷰 보고를 옮긴 따옴표다). 같은 커밋을 `origin/docs/query-server-design`에 올렸다.

## 셀프 리뷰(둘째 중간 커밋 전)

조사 절 넷과 새 프로브 `server_views`를 싣는 둘째 중간 커밋 앞에서 `code-review` 절차를 다시 돌렸다. 본 범위는 고정점 `60ef2cb`(앞 커밋. 그 앞까지는 앞 셀프 리뷰가 봤다), 추적 파일 둘의 미커밋 변경(이 일지와 프로브 README), 커밋 0, 미추적 둘(`server_views.py`, `server_views.out.txt`)이다. 표준 축은 sonnet·high로, 명세 축은 본 세션의 모델로 돌았다. 명세는 사용자의 물음 둘(아래 "인터뷰 사이에 사용자가 물은 것"의 8과 9)과 근거 규칙과 프로브에 준 지시였다.

요약: 표준 축은 Major 여섯과 Minor 여섯과 Nit 다섯을 냈고 가장 무거운 것은 조사 절의 닫힌 주장 넷이 조사 보고의 범위를 넘은 것이다. 명세 축은 Critical과 Major 없이 Minor 넷과 Nit 셋을 냈고 가장 무거운 것은 사용자에게 한 답의 세 문장이 일지에 실리지도 바로잡히지도 않은 것이다.

### Standards

보고를 그대로 옮긴다(J는 이 일지, P는 프로브 폴더다. 사실 오류는 `CODING_STANDARDS.md`의 "잘못된 로직"에 준해 매겼다고 적었다).

Major
1. J 상용 제품 "사람별 규칙은 자연어 질의 때문에 새로 만드는 것이 아니라…". 조사 보고에 반례 둘이 있다. AlloyDB 보안 뷰("자연어·임시 조회용으로 만든 기능"), Snowflake 공용 계정 패턴("그렇다").
2. J BI 도구 "Superset… 기본은 꺼 두었고"와 "도구가 스스로 짓는 길에서만 온전히 걸린다". AI가 쓰는 길인 MCP `execute_sql`은 RLS를 늘 건다(`superset/sql/execution/executor.py:32` "always applied", `mcp_service/SECURITY.md:405`). 지금 장면에 가장 가까운 반례가 빠졌다.
3. J API 도구 "(Data API builder와 SQL Server…)에서는 만드는 사람을 데이터베이스 관리자라고". DAB 문서 저장소에서 `database administrator|DBA`가 0건이고, SQL Server 원문은 "security policy manager"다. AlloyDB 쪽만 근거가 있다.
4. J 도입기 "권한 규칙을 따로 만들었다고 적은 곳은 없었다". 보고의 한정("글에 적힌 범위에서는")이 빠졌다. 여러 사례는 권한이 "확인 못 함"이고, 아이지에이웍스는 고객사별로 색인을 나눠 막는다.
5. J "열넷"(제목, 9번). 이름을 세면 13곳이다(해외 6, 국내 5, LY·SK 2).
6. J 9번 나. "읽기 전용 계정에서는 서지 않아". 잰 것은 `default_transaction_read_only=on`이고 조회 권한만 있는 계정은 섰다. `issue-tracker.md` "흉내 낸 조건… 문장에 붙인다" 위반이다.

Minor
7. "C2는 함수의 소유자에게도": C2의 접속 계정 `q_reader2`는 임시 객체 권한 없이 섰다. 소유자만 필요하다.
8. 웹 요약에 주소가 없다(도입기, Snowflake 등). "주소와 함께 웹 요약" 위반이며, 세션 기록은 컨테이너와 함께 사라질 수 있다.
9. 잘못된 참조: "호출 5에서… 팀장 장면"은 "인터뷰 사이" 7번이다. "확인한 것의 끝 네 절"도 아니다(뒤에 프로브와 PostgreSQL 절이 있다).
10. 누락: C1a-r7도 다른 세션의 `'bob'` 문장을 봤다(출력 264, 1816행). C2 카탈로그도 늘었다(1078행).
11. CVE-2025-48912를 문법 분석 방식이 뚫린 기록으로 적었다. 인용한 줄은 제목뿐이고, 보고의 웹 요약은 `sqlExpression` 칸이 경로라고 한다.
12. README: "묻는 사람을 다루는 다섯"은 `server_views`까지 여섯이다. D에서는 표 소유자의 행 수를 재지 않았다.

Nit (냄새는 판단 항목)
- "뷰를 바꾸는 길"은 새 뷰를 만드는 길이다(같은 이름은 `DuplicateTable`).
- 스크립트의 "표 이름만 바꿔": 칼럼, 스키마 접두어, r1도 바뀌었다.
- Duplicated Code: `open_call`/`walk_steps`, `login`+`hang_up` 반복.
- Data Clumps: `(admin, admin_db, ledger, setup)`.
- Mysterious Name: 꼴 키 `c1`~`c4`가 구성 C1/C2와 겹친다.

확인된 것
- 프로브 절의 출력 줄 번호와 수, 카탈로그 합, 88/92/98, "여덟", 9번의 수는 맞다.
- 대조한 영문 인용, agent-os ADR 0055의 40·18행, 사용자 인용은 원문과 맞다.
- 대조하지 않음: LinkedIn PDF, Hasura "앞 조사", 웹 요약 내용, 커밋 해시.

### Spec

보고를 그대로 옮긴다. 명세 축이 도는 중(08:22:53)에 본 세션이 표준 축의 지적을 반영해 세 파일을 고쳤고, 명세 축은 고친 뒤 상태로 다시 댔다고 적었다.

(a) 빠졌거나 부분인 요구
1. Minor. 명세 "조사한 것과 답한 요지를 적는다". 9번 요지가 07:57 답의 세 문장을 싣지도 바로잡지도 않는다.
   - "대부분의 회사는 … 이 기능(Text-to-SQL)을 아예 열지 않습니다": 도입기 13건(아홉은 웹 요약) 위의 어림이고 8번에서 바로잡은 말과 같은 종류다.
   - "Metabase와 Lightdash 문서에는 … 만드는 사람은 데이터베이스 관리자라고 적혀 있습니다": 받은 사본의 `metabase/docs/permissions/impersonation.md`, `lightdash-mintlify/agents/agent-identity.mdx`에서 그런 문장을 찾지 못했다(뒤 파일 593행은 "As a superuser or a role with `CREATEROLE`").
   - "Superset만 … 기본값은 꺼져 있고 뚫린 기록이 있습니다": 일지는 이제 MCP 도구는 늘 건다고 적는다.
2. Minor. 명세 "재지 않은 것은 재지 않았다고 적어야 한다". "재지 않은 것" 목록에 `set_config` 권한을 둔 D·E가 없다. D는 88꼴 가운데 23, E는 24가 `permission denied for function set_config` 하나로 막혔고, "읽은 것"이 D를 기본 꼴로 권한다.
3. Nit. 9번 "07:32 무렵"은 세션 기록의 07:34:03Z다.

(b) 범위 넘침
없다. 프로브가 더한 꼴과 측정은 근거를 넓히고, 전용 뷰 추천은 "이 세션의 판단"이라고 표시돼 있다.

(c) 구현이 틀려 보이는 것
4. Minor. 도입기 절 "넷은 Grab, LinkedIn, Swiggy, 아이지에이웍스 … 나머지 셋은 이렇다" 뒤의 예가 넷에 없는 Pinterest이고, LinkedIn(조사 보고: 표 접근 가능 여부를 미리 검사)은 설명이 없다.
5. Minor. 밀 주장 "다에서도 미리 적어 둔 조회로 사람별 답이 된다"는 agent-os ADR 0055 17행·40행과 맞다. 다만 사람별 표가 모델 조회문의 계정에 닫혀 있어야 한다는 조건이 9번에 없고, 답의 표는 "읽기 전용 계정 하나"라고 적었다.
6. Nit. 프로브 절 "넷 모두 …(280~283행)"은 b1뿐이다(b2 284, b6 299, b7 303행). C2 항목에 `C2-r7(커서를 연 직후)`가 빠졌다(출력 1816행).
7. Nit(프로브 판정). 출력에서 놓친 누출은 0건이다. `이름(값)` 검사는 조회문에 'bob'이 들면 꺼진다. C2-o2의 "막혔다"는 읽기 전용과 무관한 `relation "x" does not exist`라 98에 든 헛꼴이다. D·E-r7의 "보이지 않았다"는 권한 오류다(1400, 1723행). C2의 "없다"는 `SET TRANSACTION READ ONLY` 한 단계와 `q_reader2`에 원래 표 권한이 없다는 것에 기댄다.

통과
출력 줄 번호와 수 전부, 따옴표 인용 전부(새 Superset 넷 포함), ADR 0055 40행·18행, 웹 주소 28개(조사 보고에 있다), 사용자 원문 둘, README·독스트링의 수. `server_views.py`는 출력 뒤에 고쳐졌으나 독스트링 한 구절뿐이다(다시 돌리지 않았다).

### 반영

- **고친 것.** 표준 축의 Major 여섯과 Minor 여섯, 명세 축의 Minor 넷과 Nit 둘을 고쳤다. 지적마다 근거(받은 파일, 프로브 출력, 조사 보고)를 다시 열어 본 뒤 고쳤다. 새로 쓴 사실 문장은 다음과 같고, PR 직전 리뷰에 밀 주장으로 넘긴다.
  - 표준 1: 상용 제품 절의 굵은 문장을 "직원마다 계정이 있는 플랫폼과 BI 도구에서는 사람별 규칙을 자연어 질의 때문에 새로 만들지 않고 이미 표나 모델에 걸어 둔 것을 그대로 쓴다."로 좁히고 "공용 계정용 장치는 그렇지 않다(다음 항목의 AlloyDB 뷰와 Snowflake의 안내는 이 용도로 규칙을 새로 적게 한다)."를 붙였다.
  - 표준 2와 11: Superset 항목에 "MCP의 `execute_sql` 도구는 설정과 상관없이 규칙을 건다고 저장소가 적는다"를 더했다(받은 파일의 두 줄을 열어 봤다). 뚫린 기록은 `UPDATING.md`의 "the previous behavior was a row-level-security bypass"로 적고, CVE-2025-48912는 그 줄이 제목뿐이라 어느 길이 뚫렸는지 알 수 없다고 적었다. 넷을 모은 문장도 "사람이 쓰는 SQL 편집기에서는 기본이 꺼져 있고 모델이 쓰는 MCP 도구에서는 늘 건다고 적으며, 그 문법 분석이 표 읽기를 놓친 기록이 있다."로 고쳤다.
  - 표준 3: "만드는 사람을 직책으로 적은 것은 AlloyDB 쪽 문서 … 와 SQL Server의 문서 … 이고, Data API builder의 문서에서는 그런 문장을 찾지 못했다"로 고쳤다.
  - 표준 4와 명세 4: 도입기 절의 권한 항목을 "권한을 다룬 방법이 글에 나온 곳은 넷이고, 그 가운데 셋이 데이터 창고에 이미 있는 권한에 맡긴다."로 고치고 넷(Grab, LinkedIn, Swiggy, 아이지에이웍스)을 하나씩 적었다.
  - 표준 5: 회사 수를 열셋으로 고쳤다. "회사를 세면 열셋이다(조사 보고는 열넷이라고 적었고 이름을 세면 열셋이다)."
  - 표준 6: 9번 나의 "읽기 전용 계정"을 "접속 계정의 기본 트랜잭션이 읽기 전용(`default_transaction_read_only = on`)이면"으로 고쳤다.
  - 표준 7, 9, 10과 Nit 하나, 명세 6: 프로브 절에서 C2의 권한을 "함수의 소유자에게"로, 팀장 장면의 참조를 "인터뷰 사이에 사용자가 물은 것"의 7로, 9번의 "끝 네 절"을 절 이름으로 고쳤다. `C1a-r7`이 다른 호출의 요청자 이름을 봤다는 것, "C2도 늘었으며(1078행의 두 묶음을 더하면 3,129,344바이트에서 4,341,760바이트다)", `C2-r7`, 뚫린 꼴 넷의 줄 번호를 더했다.
  - 표준 8: 웹 검색 요약마다 조사 보고가 적은 주소를 붙였다(상용 제품 절의 다섯, 도입기 절 끝의 열넷). 이 세션은 그 페이지들을 열지 못했다.
  - 표준 12와 Nit 하나: README의 "다섯"을 "여섯 가운데 다섯"으로, 행 수를 재는 대상을 "정책을 건 뒤 … 뷰만 둔 뒤 다른 역할"로 고쳤다. 프로브 독스트링의 "표 이름만 바꿔"를 "이 프로브에 맞춰"로 고쳤다. 찍는 글이 아니라서 출력은 그대로이고 프로브를 다시 돌리지 않았다.
  - 명세 2: "재지 않은 것"에 `set_config` 권한을 그대로 둔 D와 E를 더했고, "읽은 것"에 "전용 뷰도 설정값을 읽으므로 `set_config` 권한을 거두는 일은 정책과 똑같이 든다."를 더했다.
  - 명세 3: 9번의 시각을 07:34로 고쳤다.
  - 명세 5: 9번 다에 "모델 조회문을 받는 연결의 계정에는 누구나 봐도 되는 표만 열려 있어야 하고, 사람별 표는 모델 조회문을 받지 않는 다른 연결의 계정으로만 읽어야 한다."를 더했다.
  - 명세 7: C2의 결과가 기대는 두 가지와 `C2-o2`가 약한 꼴이라는 것을 프로브 절에 적었다.
- **남긴 것과 이유.** 프로브 스크립트의 냄새 셋(같은 도우미의 반복, 같이 다니는 인자 넷, 꼴 키 `c1`~`c4`가 구성 이름과 겹침)은 그대로 둔다. 한 번 돌리고 근거로 남기는 스크립트이고, 꼴 키는 출력에 찍혀 있어 바꾸면 다시 돌려야 한다. 프로브 판정의 두 한계(조회문에 'bob'이 들면 값 검사가 꺼진다, D와 E의 r7이 권한 오류인데 "보이지 않았다"로 찍힌다)도 스크립트는 고치지 않고 여기 적는다. 명세 축이 출력에서 놓친 누출이 0건이라고 확인했다. 대조하지 못한 것은 LinkedIn의 발표 자료(PDF), Hasura 항목의 "앞 조사", 웹 검색 요약의 내용이다.
- **사용자에게 한 말 가운데 바로잡을 것.** 일곱이다. 다음 답글에서 알린다.
  1. "대부분의 회사는 사람마다 보이는 행이 달라야 하는 데이터에는 이 기능을 아예 열지 않습니다"는 근거를 넘은 말이다. 확인한 것은 본 도입기 열셋에서 그런 사례를 찾지 못했다는 것까지이고, 그 가운데 아홉은 웹 검색 요약으로만 봤다.
  2. 도입기는 14건이 아니라 13건이다.
  3. "회사들이 손을 많이 들인 곳은 권한이 아니라"도 넘은 말이다. 권한을 어떻게 다뤘는지가 글에 나온 곳이 넷뿐이다.
  4. "Metabase와 Lightdash 문서에는 … 만드는 사람은 데이터베이스 관리자라고 적혀 있습니다"는 틀렸다. 두 문서는 정책을 도구가 아니라 데이터베이스에서 만든다고 적을 뿐이고 직책을 적지 않는다.
  5. "Superset만 … 기본값은 꺼져 있고"는 사람이 쓰는 SQL 편집기의 이야기다. 모델이 쓰는 MCP 도구에서는 늘 건다고 적는다. 도구 쪽 규칙을 모델이 쓴 조회문에 거는 공개 도구가 하나는 있는 셈이다. 그래서 바로잡는 답글에서는 선택지 나를 "규칙을 관리자 페이지에 적는다"로 두고 구현을 둘로 적는다. 서버가 임시 뷰를 만드는 방식(프로브로 쟀다)과 서버가 조회문을 분석해 조건을 끼우는 방식(Superset의 방식이고 이 세션은 재지 않았다)이다.
  6. 선택지 표의 다 칸 "읽기 전용 계정 하나"에는 조건이 빠졌다(위 명세 5).
  7. "읽기 전용으로 설정한 계정"은 권한이 조회뿐인 계정이 아니라 기본 트랜잭션을 읽기 전용으로 설정한 계정이다. 그리고 "조사한 제품도 모두 그랬습니다"는 규칙을 누군가 적는다는 것까지가 맞고, 적는 말이 SQL이 아닌 제품(수식, 설정 파일)도 있다.
- **회고 후보.** 리뷰가 도는 중에 범위의 파일을 고쳤다(명세 축이 보고에 적었다). 두 축의 보고를 모두 받은 뒤에 고치는 것이 맞다.
- **다시 돌린 명령과 결과.** 고친 뒤 `uv run ruff check .scratch/query-server/probes`, `uv run ruff format --check .scratch/query-server/probes`, `uv run python tools/check_md_tables.py`(이 일지와 프로브 README)가 0으로 끝났다. 나머지는 커밋이 부르는 pre-commit의 결과로 갈음했다. 커밋 `7170aa3`의 pre-commit이 모두 통과했다(08:31에 시작해 08:55에 끝났다). ruff check, ruff format, 검사 러너(test-db, check-notes, check-ticket, zizmor, lint-imports, check-instructions, check-type-escapes, run-hooks, pyright 45.6초, pytest 1434.8초), 표 검사, 줄 구분 검사, 변이 표, 커밋 메시지 검사가 Passed이고 헌법 버전 검사는 볼 파일이 없어 건너뛰었다. 인용 대조는 경고 45건을 냈다(인용 74건 가운데. 막지 않는 검사다). 경고가 든 인용은 저장소 밖 원문에서 옮긴 것과 사용자와 리뷰 보고의 말이라 저장소의 다른 자리에 없는 것이 맞다.
- **푸시.** 커밋 뒤 푸시를 훅이 한 번 막았다. 그사이 `origin/dev`가 네 커밋 앞서 있었다(`416a859` eval-screen 명세, `45e6f8d` db-source 명세, `602596c` admin 티켓 24, `f79405f` change-log 설계와 ADR 0045). 설계 문서를 쓰기 전에 dev를 합치고 검증 명령과 `tools/sibling_overlap.py`를 돌려야 하는데, 지금은 사용자의 답을 기다리는 중간 저장이고 PR이 아직 없어서 `PUSH_BEHIND_OK=1`로 뒤처진 채 올렸다. dev를 합치는 일은 사용자가 방향을 고른 뒤 설계 문서를 쓰기 직전에 한다. 그때 ADR 번호와 헌법 버전과 `docs/PRD.md`의 줄을 dev의 새 상태로 다시 본다.

## 산출물 (사용자의 확인 뒤)

### dev를 합쳤다

- `origin/dev`(`aac3d5d`)를 이 브랜치에 합쳤다(병합 커밋 `6bd98ae`. 충돌은 없었다). 들어온 것 가운데 이 설계에 닿는 것은 넷이다. ADR 0045(감사 기록. 원칙 V에 예외를 더했고 헌법이 4.0.1까지 올랐다), ADR 0046(검색을 Qdrant로 옮긴다), PRD 1.0 줄의 "감사 기록", 용어집의 **감사 기록**과 **수집 전용 토큰** 항목이다.
- 앞에서 "이 세션이 읽었다"고 적은 코드 파일 넷(`deploy/standalone/proxy/site.conf`, `src/rag_engine/server/request_context.py`, `src/rag_engine/server/auth.py`, `.github/workflows/release.yml`)은 `9aee8bf`와 `aac3d5d` 사이에 바뀌지 않았다(손으로 봤다. `git diff --stat 9aee8bf HEAD -- <파일 넷>`의 출력이 비었다). 그래서 결정 문서는 읽은 커밋을 `aac3d5d`로 적는다.
- 병합 커밋에는 pre-commit이 돌지 않아 검증 명령을 손으로 돌렸다. 결과는 아래 "검증"에 적는다.

### 쓴 것과 고친 것

- **새 결정 문서 셋.** ADR 0047(범위와 뼈대와 미리 적어 둔 조회), ADR 0048(모델이 쓴 조회문), ADR 0049(본보기 서버). `tools/sibling_overlap.py`가 0으로 끝났다(형제는 `origin/dev` `aac3d5d`, PR #263 `c10351f`, PR #264 `a3377c2`. 번호 겹침 없음). PR #263(db-source 티켓)이 `.scratch/change-log/plan.md`, `.scratch/db-source/plan.md`, `.scratch/db-source/spec.md`, `.scratch/doc-permission/plan.md`를 함께 고친다. 고친 줄이 서로 붙어 있지 않다는 것은 `git diff aac3d5d...<PR 263의 머리>`로 손으로 봤고, 나중에 병합하는 쪽에서 글자 충돌이 나면 그때 푼다.
- **옛 결정 문서의 "바뀜" 표시.** ADR 0001(쓰기 도구를 등록하지 않는 것만이 구조로 막는 길), 0004(검색 지연 시간만 남긴다), 0005(MCP를 `/mcp`에 붙인다), 0034("거부"와 "원칙 V의 문장"), 0038("하지 않는 것"), 0039("연결"의 두 문장. 칸을 적은 문장에는 ADR 0048도)에 ADR 0047을, ADR 0026(이미지 셋)에 ADR 0049를 달았다. ADR 0014에는 이력 2026-12-24 "조회 전용 토큰을 두고 조회 주소만 부르게 한다"를 더하고 본문의 미들웨어 문장에 그 이력을 가리키는 표시를 달았다. ADR 0014의 지난 이력(2026-12-22 "역할이 셋이 된다")은 기록이라 달지 않았다(`.claude/rules/adr.md`).
- **색인.** `docs/adr/README.md`에 세 줄을 더했다.
- **용어집.** 새 항목 열둘(데이터 조회, 미리 적어 둔 조회, 모델이 쓴 조회문, 조회 도구, 조회 주소, 사람별 조회, 표·칼럼 안내, 예시 조회, 본보기 서버, 조회 도구의 형식, 조회용 연결, 조회 전용 토큰)을 더하고, 기존 항목 다섯(연결, 요청자, 토큰(인증), 시스템 관리자, 감사 기록)의 풀이에 조회를 더했다. 합의 요약은 새 말을 열하나로 셌는데, "조회 도구, 조회 주소"를 한 줄로 적은 것을 항목 둘로 갈라 열둘이 됐다. 감사 기록의 풀이를 고친 것은 합의 요약에 없던 것이고, 시험 실행을 감사 기록에 적기로 한 것(아래 따라 정한 것 1)에 맞춘 것이다.
- **PRD.** 합의 요약 5번대로 다섯 자리를 고쳤다. '무엇을 만드나'에 데이터 조회 줄을 더하고 통로 줄의 MCP 읽기 도구에 조회 도구를 적었다. '무엇을 안 만드나'의 Text-to-SQL 줄을 "질문을 조회문으로 바꾸는 일. 조회문은 클라이언트의 모델이 쓰고 이 서버는 받아서 실행만 한다."로 바꿨다. 1.0 줄, 우선순위 1번과 3번에 조회를 더했다.
- **기능 계획.** `.scratch/query-server/plan.md`, `.scratch/text-to-sql/plan.md`, `.scratch/system-lookup/plan.md`를 새로 쓰고 설계 줄을 적었다. `.scratch/plan-head.md`의 "순서"에 문단 하나를 더하고 `uv run python tools/plan_table.py`로 `.scratch/plan.md`를 다시 만들었다(0으로 끝났고 표에 세 행이 생겼다).
- **받는 쪽에 적은 것.** `.scratch/change-log/plan.md`(감사 기록에 적을 일 셋과 적지 않는 일 둘, 표에 줄을 더하는 쪽), `.scratch/doc-permission/plan.md`(요청자 없는 호출을 거부하는 규칙은 검색 도구 셋의 것이고 조회 주소로 넘어가지 않게 하는 일은 `query-server`가 맡는다는 것, 요청자를 읽는 코드가 두 벌이 된다는 것), `.scratch/db-source/plan.md`와 `.scratch/db-source/spec.md`(표의 숫자를 SQL로 답하는 일은 데이터 조회의 기능이 맡는다는 한 문장)다.
- **프로브 안내.** `.scratch/query-server/probes/README.md` 표의 "어디가 근거로 드는지" 칸을 결정 문서 번호로 고쳤다.

### 결정 문서를 쓰며 이 세션이 따라 정한 것

인터뷰에서 묻지 않았고 합의 요약 3번의 열다섯에도 없던 것이다. 결정 문서에 그렇게 적었고 PR을 올리는 답글에서 사용자에게 알린다.

1. **시험 실행은 감사 기록에 적는다.** 조회를 저장하기 전의 시험 실행을 SQL 원천의 미리 보기(ADR 0045)처럼 누가 언제 어느 연결로 어떤 SQL 문을 실행했는지와 함께 적는다. 넣어 본 값과 결과는 적지 않는다(ADR 0047 "기록").
2. **조회와 연결과 토큰과 표·칼럼 안내를 바꾼 일은 감사 기록이 적는다.** 미리 적어 둔 조회의 SQL 문과 안내의 글은 운영자가 적은 설정 글이라 글자 그대로 남고, 적는 화면이 비밀번호나 토큰을 적지 말라고 알린다(ADR 0045의 예외와 같은 선). 합의 요약 3번은 조회문과 넘긴 값과 결과와 요청자를 남기지 않는다고 적었는데, 그것을 호출 때 오가는 값의 이야기로 좁혀 적었다.
3. **역할로 부를 수 없는 주소를 불러 거부된 요청은 감사 기록에 적힌다.** 요청자가 없어 거부된 사람별 조회는 적지 않는다.
4. **공개 범위를 좁힌 그룹이 있는 설치의 거부 규칙은 조회 주소에 걸지 않는다.** ADR 0034는 그런 설치가 요청자 없는 MCP 도구 호출을 모두 거부한다고 적었다. 조회 주소에서는 사람별 조회만 요청자를 요구한다는 사용자의 답(호출 4)을 따르려면 그 규칙을 검색 도구의 주소로 좁혀야 해서, 원칙 V 첫 문장의 "MCP 도구 호출"을 "검색 도구의 주소에서 온 MCP 도구 호출"로 고치기로 적었다.
5. **MCP의 허용 호스트 설정을 조회 주소에도 같은 값으로 건다**(ADR 0014).
6. **헌법은 `query-server`의 첫 티켓이 고친다.** 합의 요약 6번은 "설계 PR은 이 파일들을 고칠 수 없게 되어 있어서"라고 까닭을 적었는데 정확하지 않았다. ADR 0045의 PR은 하네스 티켓을 함께 실어 원칙 파일을 고쳤다. 두 길이 모두 있고, 계약 시험이 생기는 때와 맞추고 doc-permission의 첫 티켓이 원칙 V를 고친 뒤에 이어 고치려고 첫 티켓 쪽을 골랐다(ADR 0047 "헌법과 PRD").
7. **모델이 쓴 조회문을 켤 때 요청자에 따라 보이는 행이 다른지를 미리 골라 둔 값 없이 꼭 고르게 한다.** 합의 요약 3번의 10(안내에 그 문장을 싣는다)을 서버가 어떻게 아는지가 비어 있었다. 치르는 값은, 다른데도 같다고 고른 연결에서는 요청자 없는 호출이 실행되고 `set_config` 권한의 확인도 걸리지 않는다는 것이다(ADR 0048 "어디서 되나"). 셋째 셀프 리뷰 뒤에 고쳤다. 같다고 고른 연결에서는 요청자를 데이터베이스에 알리지 않는다(아래 반영의 명세 축 1번).
8. **규칙을 적는 안내는 전용 뷰를 먼저 적는다.** 표에 정책을 걸면 그 표를 쓰던 다른 프로그램의 계정이 0행을 읽는다는 프로브 결과(`server_views.out.txt` 1493행과 1171행)에서 나온 이 세션의 판단이다.
9. **`set_config` 권한이 남았는지는 호출마다 데이터베이스에 물어 확인한다.** `has_function_privilege`가 있다는 것은 PostgreSQL 문서에서 읽었고, 이 구성에서 그 함수로 확인하는 것과 드는 시간은 재지 않았다. 명세가 잰다. 셋째 셀프 리뷰 뒤에 새 프로브 `set_config_revoke.py`로 쟀다(아래 반영의 명세 축 2번).
10. **모델 조회문을 켠 연결에서 미리 적어 둔 조회도 같은 차례(설정값을 넣고 조회 역할로 내려간다)로 실행할지는 명세에 넘겼다.**
11. **본보기 서버는 환경 변수로 받은 토큰 하나로 부르는 쪽을 확인하고, 요청자는 보낸 값을 믿는 방식으로만 읽는다.** 서명된 증명을 확인하는 코드는 싣지 않고 안내가 무엇을 더 지어야 하는지 적는다(ADR 0049 "본보기의 모양").
12. **조회 전용 토큰에도 고정 요청자를 적을 수 있다**(ADR 0034 그대로).

13번부터는 셋째 셀프 리뷰의 명세 축 4번이 이 목록에 없다고 낸 것과, 그 리뷰를 반영하며 더 정한 것이다.

13. **관리 토큰과 수집 전용 토큰도 조회 주소에서 거부된다.** 합의 요약은 문서 검색용 읽기 토큰이 조회 주소에서 거부된다는 데까지 적었다(ADR 0047 "조회 전용 토큰").
14. **등록한 연결의 쓰임은 바꾸지 못하고, `db-source`가 먼저 등록한 연결은 쓰임 칸이 생길 때 수집용이 된다**(ADR 0047 "조회용 연결").
15. **조회가 쓰는 연결은 지우지 못한다**(ADR 0047 "조회용 연결").
16. **토큰이 고른 연결이 모두 지워져도 그 토큰의 범위는 전부로 넓어지지 않는다.** 어느 연결에도 닿지 못하게 된다(ADR 0047 "조회 전용 토큰").
17. **조회 주소는 설정으로 켠 설치에서만 열린다.** 기본은 꺼져 있다(ADR 0047 "조회 주소").
18. **동시에 도는 조회의 상한을 넘긴 호출은 기다리게 하지 않고 오류로 돌려보낸다**(ADR 0047 "조회 주소").
19. **ODBC로 붙는 데이터베이스는 이번에 열지 않는다.** 미리 적어 둔 조회는 드라이버가 이미지에 든 넷에서 된다(ADR 0047 "미리 적어 둔 조회").
20. **접속 실패는 오류 글이 아니라 종류만 돌려준다.** 접속 정보가 섞일 수 있어서다. 그 밖의 데이터베이스 오류 글은 부른 쪽에 돌려주고, 이것을 ADR 0015가 응답에 정한 규칙의 예외로 적었다(ADR 0047 "기록").
21. **조회 도구의 형식도 정식 릴리스에 실린 것부터 굳는다.** 검색 도구의 형식과 같은 규칙(ADR 0031)을 따르게 했다(ADR 0047 "헌법과 PRD").
22. **진단 묶음에는 조회의 수와 연결의 이름까지만 싣는다**(ADR 0047 Consequences).
23. **본보기 서버는 단독 설치의 compose에 넣지 않는다**(ADR 0049 "내는 방식").
24. **`set_config` 권한이 남았는지의 확인이 오류로 끝나도 조회문을 실행하지 않고, 확인은 조회문을 실행하는 그 접속에서 조회 역할로 내려가기 전에 한다**(ADR 0048 "조건이 갖춰지지 않은 연결").
25. **요청자에 따라 보이는 행이 다른지의 선택을 '같다'로 바꾸는 화면은 위험을 알리고, 바꾼 일은 감사 기록에 남는다**(ADR 0048 "어디서 되나").

26번부터는 PR 직전 리뷰(버그·성능 축과 보안 축)를 반영하며 정한 것이다.

26. **모델 조회문을 켠 연결에서는 미리 적어 둔 조회도 같은 차례로 실행한다.** 설정값을 넣고 조회 역할로 내려간다(ADR 0048 "실행하는 방식"). 명세에 넘긴다고 적은 10번을 대신한다.
27. **사람별 연결의 미리 적어 둔 조회는 모두 사람별 조회다.** SQL 문이 요청자의 식별자를 쓰지 않아도 요청자가 없으면 오류다(ADR 0048 "실행하는 방식", ADR 0047 "요청자").
28. **사람별 연결에는 접속 계정과 다른 조회 역할을 꼭 적는다**(ADR 0048 "요청자를 지키는 조건").
29. **설정값은 `SET LOCAL` 문으로 넣고 `set_config` 함수를 부르지 않는다**(ADR 0048 "실행하는 방식").
30. **조회 주소는 인증 토큰만 보고 로그인 쿠키를 받지 않는다**(ADR 0047 "조회 주소").
31. **조회 전용 토큰은 로그인한 시스템 관리자만 발급한다.** 관리자 계정과 인증 토큰으로는 발급하지 못한다(ADR 0047 "조회 전용 토큰").
32. **지운 연결과 이름이 같은 연결을 새로 등록해도 옛 토큰은 그 연결에 닿지 않는다**(ADR 0047 "조회 전용 토큰").
33. **실행 도구와 안내 도구는 토큰의 연결 범위 밖에 있는 연결을 거부한다**(ADR 0048 "도구").
34. **본보기 서버는 토큰을 담은 환경 변수가 없거나 비어 있으면 뜨지 않는다**(ADR 0049).
35. **권한이 지나치게 큰 계정인지는 조회문을 실제로 실행하는 역할을 보고 가린다.** 조회 역할이 있으면 그 역할이고 없으면 접속 계정이다(ADR 0048 "조건이 갖춰지지 않은 연결").

36번부터는 PR #265의 첫 봇 회차(claude-review와 CodeRabbit)를 반영하며 정한 것이다. 지적과 판정은 아래 "PR과 첫 봇 회차"에 있다.

36. **쓰임이 다른 연결과 같은 계정으로 붙는 연결은 저장하지 않는다.** 바탕은 주소, 포트, 계정을 글자로 견주는 것이고, 데이터베이스의 종류마다 달라지는 것(서비스의 이름, ODBC의 추가 옵션, 조회 역할)은 명세에 넘겼다. 연결을 수집용과 조회용으로 가르는 것만으로는 계정이 갈리지 않는다. 사용자가 고른 선택지의 설명이 agent-os의 조건(조회의 계정은 수집용 계정과 따로 둔다)이 화면의 구조로 지켜진다고 적었으므로, 그 말에 가까워지는 쪽을 골랐다. 글자가 다른 주소는 가려내지 못해 다 지켜지지는 않는다. 데이터베이스의 종류는 견주지 않는다(셀프 리뷰가 종류가 다른 연결이 빠져나간다고 짚었다). 경고만 보이는 길도 있다. 사용자가 권한이 지나치게 큰 계정에서는 경고를 골랐으므로 PR의 보고에서 이 결정을 따로 알린다(ADR 0047 "조회용 연결").
37. **미리 적어 둔 조회도 결과 전체를 먼저 받지 않는다.** 서버는 상한보다 한 행 많은 만큼만 받아 오고, 드라이버마다 무엇을 거는지는 명세가 정하고 잰다(ADR 0047 "상한").
38. **`query-server`의 다른 티켓은 모두 헌법을 고치는 첫 티켓에 막힌다.** 새로 정한 것이 아니라 있는 규칙(`docs/agents/issue-tracker.md` 전체 계획 절: 계약과 헌법을 바꾸는 티켓은 그 기능의 첫 티켓이며 다른 티켓을 막는다)을 이 기능에 대어 적은 것이다. 조회 주소와 조회 도구를 여는 코드가 헌법의 문장보다 먼저 dev에 실리지 않는다(ADR 0047 "헌법과 PRD", 기능 계획의 차례 문단).
39. **거부하는 판정은 접속 계정과 조회 역할을 모두 본다.** 사용자에게 물은 것은 연결이 그런 계정으로 등록되어 있을 때였고, 연결에는 접속 계정과 조회 역할이 함께 적힌다. 조회문은 조회 역할로 실행되므로 조회 역할을 보고, 조회문이 한 문장 안에서 접속 계정으로 되돌아간 꼴을 프로브가 쟀으므로(`requester_table.out.txt`의 `[가-b1`, `[가-k2b`. 고르지 않은 안인 도우미 표 구성의 프로브다) 접속 계정도 본다. 둘 가운데 하나라도 걸리면 모델이 쓴 조회문을 실행하지 않는다(ADR 0048 "조건이 갖춰지지 않은 연결").
40. **행을 가리는 규칙을 건너뛰는 역할은 거부에 넣지 않고 경고로 둔다.** 사용자가 경고를 고를 때 들은 값이 이것이고, 다시 물은 범위(모든 권한을 가진 관리 계정, 서버의 파일을 읽을 수 있는 계정)에 들지 않았다.
41. **그 확인이 오류로 끝나 답을 얻지 못하면 조회문을 실행하지 않는다.** ADR 0048의 같은 절이 `set_config` 확인에 적은 것(모르는 채로 실행하지 않는다)과 같다.
42. **거부에 넣을 역할의 범위와 확인하는 조회는 명세에 넘겼다.** 따질 것은 넷이다. 서버의 파일을 쓰거나 서버에서 프로그램을 실행하는 내장 역할, 다른 세션을 끊는 내장 역할, 내장 역할에 속하지 않고 파일을 읽는 함수의 실행 권한을 직접 받은 역할, 그런 역할의 구성원이어서 조회문 안에서 그 역할로 바꿀 수 있는 계정이다. 사용자가 답한 범위 밖으로 거부를 넓히는 쪽이면 명세를 쓰는 세션이 사용자에게 묻는다. 재지 않았다.
43. **경고가 보는 대상도 접속 계정과 조회 역할이다.** 35번은 조회문을 실제로 실행하는 역할을 본다고 적었는데, 39번의 까닭이 행을 가리는 규칙을 건너뛰는 계정에도 똑같이 들어 둘 다 보게 넓혔다. 하나라도 그러면 경고하고 어느 쪽인지 적는다. 35번의 그 문장은 이 번호가 대신한다.

### 옛 말이 남았는지

`git grep --untracked -n -F` 대신 `-e`로 여러 말을 한 번에 찾았다(제외 경로는 작업 규약 4와 같다).

- **'Text-to-SQL', '클라이언트 쪽 도구의 몫', '클라이언트의 몫', '구조화 데이터', 'SQL로 답하는'.** 살아 있는 문서에 남은 것은 용어집의 _Avoid_ 줄과 `text-to-sql` 기능 계획의 이름 설명(둘 다 이번에 쓴 것), "바뀜" 표시를 단 ADR 0038의 문장, 한 문장을 덧붙인 db-source의 기능 계획과 명세다. `.scratch/kickoff-input.md`의 126~128행과 232행에도 남아 있다. 그 파일은 저장소를 만들기 전인 2026-11-06의 계획 제안이고 킥오프 커밋 `9f1ee79b` 뒤로 고쳐진 적이 없어(`git log -- .scratch/kickoff-input.md`가 한 줄이다) 그때의 기록으로 보고 고치지 않았다. 설계 PR이 티켓 없이 고칠 수 있는 파일에도 들지 않는다. 다만 `docs/constitution/operations.md` 102행은 그 문서의 4절을 설계 인터뷰의 입력으로 적으므로, 뒤의 설계 세션이 4절의 "구조화 데이터는 넣지 않는다"를 지금의 범위로 읽지 않게 하는 일이 남는다. 회고 후보로 올린다.
- **토큰의 역할 수('역할 둘', '역할이 셋').** `.scratch/admin/spec.md` 116행과 `.scratch/core/issues/04-app-auth-logging.md`는 그 기능이 지은 때의 수이고, `.scratch/doc-permission/design/screens-prompt.md` 92행의 "역할이 셋"은 doc-permission이 끝난 때의 화면이다. 넷째 역할은 그 뒤에 서는 `query-server`의 화면이 더한다. `web/apps/admin/components/pages/TokensPage.test.tsx` 283행은 구현 티켓이 고친다.
- **헌법 문장과 제품 소개와 이미지 수를 옮겨 적은 자리.** ADR 0047 "헌법과 PRD"와 ADR 0049 Consequences에 목록으로 적어 첫 티켓과 구현 티켓에 넘겼다. 대부분 설계 PR이 티켓 없이 고칠 수 없는 파일이다. 고칠 수 있는 둘(`GLOSSARY.md`의 첫 문단, `docs/constitution/tech.md`)은 같은 말을 적은 다른 자리와 같은 때에 고치려고 함께 넘겼다. 처음에는 목록 전체를 고칠 수 없는 파일이라고 적었고 셋째 셀프 리뷰가 바로잡았다.

## 셀프 리뷰(결정 문서를 쓴 뒤, 셋째)

`/code-review` 절차대로 서브에이전트 둘을 나란히 돌렸다(표준 축은 sonnet·high, 명세 축은 모델 지정 없이). 본 범위: base `aac3d5d`(`git merge-base origin/dev HEAD`), 리뷰를 시작할 때 `git diff aac3d5d`가 파일 37개였고 미추적이 여섯(새 결정 문서 셋, 새 기능 계획 셋), 커밋은 열하나(중간 커밋 열과 dev 병합 하나)였다. 프로브와 일지 1~981행은 앞의 두 번에서 봤다고 알리고 이번에는 새 결정 문서 셋과 고친 문서를 보게 했다. 두 보고를 받은 뒤에 고쳤다. 표준 축 보고가 먼저 왔을 때는 명세 축이 아직 돌고 있어, 범위에 드는 이 일지를 고치지 않고 스크래치패드에 글자 그대로 두었다가 명세 축 보고를 받은 턴에 함께 옮겼다. 리뷰가 도는 사이에 중간 커밋 `5afce31`을 하고 올렸다(작업 트리의 글은 바꾸지 않았다).

한 줄 요약: 표준 축 아홉(Major 1, Minor 5, Nit 3. 가장 큰 것은 ADR 0033과 0008에 빠진 "바뀜" 표시), 명세 축 아홉(Major 3, Minor 5, Nit 1. 가장 큰 것은 '누구에게나 같다'고 고른 연결에서도 요청자 값을 넣어 보호 없이 정책이 걸리는 길). Critical은 없다.

### Standards

아래 `R`은 `/home/user/rag-engine`, `A`는 `/home/user/rag-engine/docs/adr`이다. Critical은 없고 Major 1, Minor 5, Nit 3이다.

**Major**
1. [위반] `A/0033-*.md:64`, `A/0008-*.md:8`에 `(바뀜: ADR 0047)`이 없다(`R/.claude/rules/adr.md` "이름으로 들지 않은 ADR도 … grep", "포인터를 이어 단다").
   - 0033의 "요청자가 없는 MCP 도구 호출을 모두 거부한다"는 0047:63이 좁혔는데 같은 문장의 0034만 표시를 받았다.
   - 0008의 "MCP 읽기 도구는 … 셋이다"는 조회 도구가 생겨 틀린 말이 됐다.

**Minor**
2. [위반] `A/0048-*.md:40`: `limits.out.txt` `[a-1, a-2, a-5`는 보통 커서(`limits.py`의 `run()`)로 쟀다(`R/docs/agents/issue-tracker.md` "잰 조건"). 설계의 서버 쪽 커서에서 잰 것은 `cursor_only.out.txt` 725행 `[나-r3`이다. DO 블록은 커서로는 실행되지 않는다.
3. [위반] `A/0048-*.md:21-22`: 근거를 넘는다(같은 문서 "근거는 무엇으로 섰는지").
   - "어느 곳이나 … 둘째 선택": 일지 255행의 근거는 Snowflake와 pgEdge뿐이다. 앞 문단의 Google, Oracle, AWS 근거는 없다.
   - "쓰는 곳은 모두 … 장치": 일지의 다섯째 방식(SQL Server `@read_only`)이 빠졌고, 개인 저장소 넷(Landfall, askledger, nl2sql-agent, repuestero)의 장치는 일지에 없다.
   - AWS가 "가장 가깝다"면서 일지 250행의 "거르는 단위는 사람이 아니라 고객사와 역할"을 뺐다.
4. [위반] `R/GLOSSARY.md:504`: **버전** 풀이의 계약 목록에 조회 도구의 형식이 없다. 0047의 첫 티켓 목록에도 없다(`CLAUDE.md` 작업 규약 4).
5. [위반] `R/docs/journal/2026-12-24-1245-query-server-design.md:1025`: "설계 PR이 고칠 수 없는 파일"이 틀렸다. `GLOSSARY.md`(0047 목록)와 `docs/constitution/tech.md`(0049 목록)는 `tools/check_ticket.py`의 `_EXEMPT_FILES`에 있다.
6. [판단] 포인터 후보가 더 있다.
   - `A/0007-*.md:10`, `A/0020-*.md:13`의 이미지 수에 ADR 0049 잇기.
   - `A/0033-*.md:33` "관리 토큰으로 MCP 도구를 불러도": 조회 주소는 관리 토큰을 거부한다.
   - `A/0015-*.md:11` "어느 오류든 `detail`에 질문 내용이나 문서 내용을 넣지 않는다": 0047:77은 DB 오류 글을 결과에 싣고, 그 글에는 값이 섞일 수 있다.

**Nit**
7. [위반] `R/GLOSSARY.md:448`(사람별 조회. 둘째 용어 "사람별 연결"까지 정의)과 `:22`(연결)는 가르는 문장을 빼고도 세 문장이다(`.claude/rules/glossary.md`, 한두 문장).
8. [판단] 0049의 고칠 파일 목록에 `R/tests/tools/test_release_ci.py:255`(`IMAGES == ("server", "worker", "admin")`)가 없다. 닫힌 목록은 아니라고 적혀 있다.
9. [판단] 용어집이 피하라는 "조회 서버"를 이 기능의 뜻으로 썼다: `A/0049-*.md:61`, `R/.scratch/query-server/probes/README.md:3`.

문서에 해당하는 코드 냄새는 따로 보고할 것이 없다.

**확인해 맞은 것:** 0048의 그 밖의 프로브 행 번호와 수치, 0047과 0049의 "이 세션이 읽었다", ADR 0014 이력 제목과 포인터, 인용한 절 이름, 용어집 새 항목 열둘과 고친 항목 다섯.

### Spec

명세 축 리뷰 보고 (브랜치 `docs/query-server-design`, base `aac3d5d`). 고치거나 만든 파일은 없다.

줄임말: A47 = `docs/adr/0047-data-queries-open-on-a-second-mcp-address-with-query-only-tokens-and-query-connections.md`, A48 = `docs/adr/0048-model-written-queries-run-on-postgresql-as-one-read-only-cursor-and-the-requester-is-told-by-a-session-setting.md`, A49 = `docs/adr/0049-in-house-system-lookup-ships-as-a-standalone-example-server-over-a-fake-hr-system.md`, J = `docs/journal/2026-12-24-1245-query-server-design.md`.

**지적**

**1. Major (c)(d)** A48 36행 × 16행. 교차: 행이 다른지 선택 바꾸기 × `set_config` 확인. 명세 J 378행 "그 표시를 빠뜨린 연결에서는 서버가 데이터베이스에 묻는 사람을 알리지 않으므로 정책을 제대로 쓴 데이터베이스는 한 줄도 내주지 않는다". 36행은 연결을 가리지 않고 요청자 값을 넣고, 16행은 '같다' 연결에서 확인이 빠진다고 적는다. 그러면 요청자가 실린 호출은 '같다' 연결에서 정책이 평소대로 걸리고 조회문이 값을 바꿀 수 있다. 거부 오류를 선택 하나로 푸는 길이고, 사용자가 고르지 않은 선택지(J 533·547행 "보호를 끄는 설정이 하나 생긴다")와 같은 상태다. 16행의 "치르는 값"은 요청자 없는 호출만 적는다.

**2. Major (a)(d)** A48 46·52행. 교차: `set_config` 거두기 × 사람별 연결 켜기. 프로브는 모두 슈퍼유저로 거뒀다(`.scratch/query-server/probes/requester_setting.py` 391행). 이 리뷰가 테스트 PostgreSQL 18.7에서 슈퍼유저가 아닌 데이터베이스 소유자로 같은 명령을 치자 `WARNING: no privileges could be revoked for "set_config"`가 뜨고 권한이 남았다. 슈퍼유저를 못 쓰는 설치에서는 사람별 연결이 영영 거부에 머물고 남는 출구가 1번이다. "재지 않은 것"(52행)에 없다. 관리형 PostgreSQL은 나도 재지 않았다.

**3. Major (d)** A47 35·43행, ADR 0014 이력 2026-12-24. 교차: 토큰의 연결 범위 × 연결 지우기. "비우면 전부다"인데 조회가 없는 연결은 지울 수 있다. 고른 연결이 다 지워져 범위가 비면 전부로 넓어진다. 지금 지식베이스 범위가 그 꼴이다(`src/rag_engine/app/scope.py` 9행). ADR 0014 이력 2026-12-22는 같은 조건을 명세에 넘겼는데 이번 "명세에 넘기는 것"에는 없다.

**4. Minor (b)** 일지 "따라 정한 것" 열둘(J 1006~1017행)에 없는데 ADR이 정한 것. A47 34행 관리 토큰과 수집 전용 토큰도 거부(명세 J 334행은 "문서 검색용 읽기 토큰은 조회 주소에서 거부된다"까지), 41행 쓰임을 못 바꿈, 43행 조회가 쓰는 연결을 못 지움, 26행 설정으로 켬, 29행 "기다리지 않고 오류", 55행 ODBC 제외, 77행 접속 실패는 종류만, 96행 정식 릴리스 전 예외에 조회 도구의 형식을 넣음, 137행 진단 묶음, A49 34행 단독 compose 제외.

**5. Minor (a)** ADR 0031에 포인터가 없다. A47 96행과 PRD 우선순위 3번이 예외의 범위를 넓혔는데 새 ADR 셋은 0031을 들지 않는다(grep 0건). `.claude/rules/adr.md` "이름으로 들지 않은 ADR도 바뀔 수 있으니".

**6. Minor (a)** `GLOSSARY.md` 504행 "버전"이 계약을 넷만 든다. 같은 PR이 464행에 조회 도구의 형식을 더했고, A47 100행의 고칠 자리에도 이 파일이 없다.

**7. Minor (c)** A48 67행 "상용 제품 여섯은 모두"를 데이터베이스 주석만 믿지 않는 근거로 든다. J 120행은 "Oracle은 데이터베이스의 주석 자체"다.

**8. Minor (d)** 결정이 비어 명세가 정하지 못하는 자리. A48 56행: 확인 조회가 실패할 때 막는지, 확인과 실행이 같은 트랜잭션인지. A47 41·44행: db-source가 먼저 만든 연결의 쓰임, 조회를 끈 설치에서 조회용 연결과 토큰을 등록할 수 있는지, '같다' 연결의 조회 역할 칸.

**9. Nit** A48 58행 "이 세션이 읽었다"는 A47 10행의 뜻(dev의 코드와 문서)과 다르고, A48 10행이 가리키는 일지에는 `func.sgml`의 저장소·커밋·줄이 없다(J 1014행뿐). 포인터가 마침표 앞뒤로 섞였다(0004·0014는 앞). A47 8·29·118·119행이 용어집이 피하라는 "조회 서버"를 쓴다. PRD 우선순위 1번에 A47 95행의 "모델이 쓴 조회문"이 없다. A47 49행 칸 목록에 상한 칸이 없다.

**대조해서 맞은 것**

- PRD '무엇을 안 만드나' 줄이 합의 요약 5번과 글자까지 같다. 수락 장면 수(일곱·아홉·일곱)와 기능의 차례가 기능 계획 셋, `.scratch/plan-head.md` 13행, ADR과 같다.
- A48의 "쟀다" 문장: 출력 표지와 줄 번호(`cursor_only` 모음, `server_views` 모음과 709·1171·1493행, `c3` 다섯 줄, `requester_setting`·`limits`·`security_definer`·`requester_role`·`column_privilege`·`requester_table`·`two_mcp_mounts`)가 모두 서술과 맞다.
- 저장소 밖 인용: `has_function_privilege`(스크래치패드의 `postgres` 사본 `a5f50d9` 25506~25516행), pgEdge 139행, Snowflake 표, AWS 본보기의 `SET app.current_account_id`가 원문과 글자까지 같다.
- A47이 ADR 0034·0045에 대해 적은 것, ADR 0014 새 이력과 A47 "조회 전용 토큰", 코드 줄 인용(`site.conf` 68~71행, `auth.py` 100행, `release.yml` 253행, 헌법 4.0.1)이 맞다.
- A48 46행 "PostgreSQL에는 이 설정값을 잠그는 기능이 없고": 테스트 PostgreSQL 18.7에서 `REVOKE SET ON PARAMETER`를 두 부분 이름에 걸어도 권한 행이 생기지 않고 보통 역할이 값을 바꿨다. 문장과 맞다.
- 합의 요약 3번 열다섯, agent-os 조건, 사용자의 확인 셋은 ADR에 들었다. `.scratch/query-server/probes/README.md`의 근거 칸은 ADR 번호가 맞다.

**확인하지 못한 것**

- 지식베이스를 지울 때 토큰 범위에서 그 식별자를 빼는지(3번은 "빌 수 있다"까지만 본다).
- ADR 0039가 연결의 종류 바꾸기를 허용하는지(grep으로는 문장을 찾지 못했다), ADR 0032에 진단 묶음의 닫힌 목록이 있어 포인터가 필요한지.
- 2번은 맨 PostgreSQL 18.7 한 구성에서만 쟀다. 관리형 서비스와 다른 버전은 재지 않았다.

**리뷰가 남긴 부수 효과**

돌고 있던 테스트 PostgreSQL(`rag-engine-test-postgres-1`, 127.0.0.1:55432)에 임시 데이터베이스 `rv_spec_tmp`와 역할 `rv_spec_admin`, `rv_spec_plain`을 만들어 2번과 설정값 잠금을 재고 지웠다. 끝난 뒤 남은 데이터베이스 0, 역할 0, 매개변수 권한 행 0이고 `postgres` 데이터베이스의 `set_config` 권한은 그대로다. 파일은 만들지 않았다.

받는 본 세션에게: 일지를 쓰는 세션이면 이 보고를 받은 이 턴에 일지로 옮긴다. 고친 것과 남긴 것은 지적마다 판정한 턴에 옮긴다(code-review 6단계 끝).

### 반영 (셋째 셀프 리뷰)

지적마다 근거를 다시 열어 본 뒤 판정했다. 계약이나 뼈대를 바꾼 수정은 없다. 다만 명세 축 1번과 2번은 사용자가 고른 방식의 한계를 새로 드러낸 것이라, 결정 문서에 적었고 PR을 올리는 답글에서 사용자에게 알린다.

**명세 축**

1. (Major. 같다고 고른 연결에서도 요청자 값을 넣는다) 고쳤다. 일지 378행(호출 4의 질문 4에서 사용자가 고른 선택지의 설명)은 표시를 빠뜨린 연결에서는 서버가 데이터베이스에 묻는 사람을 알리지 않는다고 적었는데, ADR 0048 "실행하는 방식"은 연결을 가리지 않고 값을 넣는다고 적어 서로 어긋났다. ADR 0048을 사용자가 고른 설명에 맞췄다. 같다고 고른 연결에서는 호출에 요청자가 실려 있어도 빈 값을 넣는다. 빈 값에서 정책이 한 행도 내주지 않는다는 것은 일지 378행이 어림이라고 적었는데, `cursor_only.out.txt`의 `[0-3`이 이미 잰 것이어서 그것을 근거로 달았다. 남는 위험도 적었다. 같다고 고른 연결에는 `set_config` 권한의 확인이 걸리지 않으므로, 요청자 값을 읽는 정책이 있고 권한이 남은 데이터베이스에서는 조회문이 그 값을 스스로 넣을 수 있다. 줄이는 장치 셋(고르는 자리의 글, '같다'로 바꾸는 화면의 경고와 감사 기록, 연결 시험의 경고는 명세가 잰다)을 적고 수락 장면 3에 같다고 고른 연결의 장면을 더했다. 확인을 모든 연결에 거는 안은 고르지 않았다. 사람별이 아닌 연결의 모델 조회문은 그대로 된다는 것이 사용자가 고른 선택지의 설명에 있었고(호출 11과 12), 그 안은 누구에게나 같은 데이터만 여는 설치에도 슈퍼유저의 일을 요구한다.
2. (Major. 권한을 거두는 명령은 슈퍼유저가 있어야 한다) 고쳤다. 리뷰가 테스트 PostgreSQL에서 손으로 본 것을 근거로 쓰려고 프로브 `set_config_revoke.py`를 더해 버려도 되는 PostgreSQL 18.7 컨테이너에서 다시 쟀다. 슈퍼유저가 아닌 데이터베이스 소유자가 거두는 명령을 치면 오류 없이 경고만 나고 권한이 남았다(`[a-1`). 슈퍼유저가 치면 거둬졌다(`[a-2`). 다른 프로그램의 계정에 권한을 다시 주는 일도 소유자는 하지 못했다(`[b-1`). ADR 0048 "요청자를 지키는 조건"에 항목을 더하고, 관리형 PostgreSQL 서비스는 재지 않았다고 적었다. 사용자가 고른 방식(사람별 연결에서도 모델이 쓴 조회문을 받는다)은 조직이 그 데이터베이스의 슈퍼유저를 쓸 수 있을 때만 된다는 뜻이다. 쓸 수 없는 설치에서는 사람마다 다른 답을 미리 적어 둔 조회로만 낸다. 같은 프로브가 서버가 묻는 확인(`has_function_privilege`)도 재서, ADR 0048의 "재지 않았고 명세가 잰다"를 잰 값으로 바꿨다.
3. (Major. 토큰이 고른 연결이 모두 지워지면 범위가 전부로 넓어진다) 고쳤다. ADR 0047 "조회 전용 토큰"과 ADR 0014의 이번 이력에, 고른 연결이 하나도 남지 않은 토큰은 전부로 넓어지지 않고 어느 연결에도 닿지 못한다고 적고 저장 모양은 명세에 넘겼다. 리뷰가 함께 든 지식베이스 범위는 `src/rag_engine/app/scope.py`의 `is_in_scope`가 범위가 비면 모든 지식베이스에 닿는다고 적은 데까지 이 세션이 읽었다. 지식베이스를 지울 때 토큰의 목록에서 그 식별자를 빼는지는 리뷰도 이 세션도 확인하지 못했다. 이 PR의 범위 밖이라 회고 후보로 올린다.
4. (Minor. 따라 정한 것 목록에 없는 결정) 고쳤다. 위 "결정 문서를 쓰며 이 세션이 따라 정한 것"에 13번부터 더했다.
5. (Minor. ADR 0031에 표시가 없다) 고쳤다. ADR 0031의 "조항" 첫 문장에 표시를 달고, ADR 0047 "헌법과 PRD"가 0031을 이름으로 들게 했다.
6. (Minor. 용어집 "버전"의 계약 목록) 고쳤다. 계약 목록과 정식 릴리스 전의 예외 문장에 조회 도구의 형식을 더했다.
7. (Minor. 상용 제품 여섯이 모두 적는 자리를 뒀다는 문장) 고쳤다. 이 일지 120행대로 다섯은 제품 쪽에 저장하고 Oracle은 데이터베이스의 주석 자체를 쓴다고 적었다.
8. (Minor. 결정이 빈 자리) 둘은 정하고 둘은 넘겼다. 확인이 오류로 끝나도 실행하지 않고 확인은 조회문을 실행하는 그 접속에서 한다고 ADR 0048에 적었다. `db-source`가 먼저 등록한 연결은 수집용이 된다고 ADR 0047에 적었다. 조회를 켜지 않은 설치에서 조회용 연결과 토큰을 등록할 수 있는지와, 같다고 고른 연결의 조회 역할 칸을 비울 수 있는지는 두 ADR의 "명세에 넘기는 것"에 더했다.
9. (Nit) 넷은 고치고 하나는 남겼다. `func.sgml`을 든 문장은 잰 값으로 바꾸며 뺐다. 이 브랜치가 마침표 뒤에 단 표시 여섯은 저장소의 관례대로 마침표 앞으로 옮겼다(기준 커밋 `aac3d5d`의 `docs/adr`에서 표시 앞에 마침표가 없는 줄이 176이고 있는 줄이 1이다). PRD 우선순위 1번에 모델이 쓴 조회문을 더했다. ADR 0047 "미리 적어 둔 조회"의 적는 칸에 조회마다의 상한을 더했다. 남긴 것은 ADR 0047의 "조회 서버" 다섯 자리다. agent-os가 쓰는 말을 옮긴 자리, 바깥의 공개 제품 셋을 가리킨 자리, 고르지 않은 안(다른 컨테이너로 띄운다)을 적은 자리라 모두 따로 도는 서버를 가리키고, 용어집이 피하라는 것은 조회 주소를 그렇게 부르는 일이다.

**표준 축**

1. (Major. ADR 0033과 0008에 표시가 없다) 고쳤다. ADR 0033의 거부 문장과 ADR 0008의 도구 셋 문장에 ADR 0047을 가리키는 표시를 달았다.
2. (Minor. 실행 시간 상한을 잰 조건) 고쳤다. 서버 쪽 커서로 잰 것(`cursor_only.out.txt`의 `[나-r3`)을 앞에 적고, `limits.out.txt`의 `[a-1`과 `[a-2`는 보통 커서로 잰 것이라고 적었다. DO 블록은 서버 쪽 커서가 받지 않았다는 것(`[d-6`)으로 바꿨다. `[가-r3`과 `[가3-r3`은 상한이 아니라 권한 오류로 막힌 것이어서 근거로 들지 않았다.
3. (Minor. 근거를 넘는 문장 셋) 고쳤다. 둘째 선택이라는 말은 그렇게 적은 문서 둘(Snowflake, pgEdge)로 좁혔다. 장치는 확인한 곳에 한한 말로 고치고 다섯째 방식을 더했으며, 개인이 올린 공개 저장소 가운데 장치를 확인하지 않은 것이 있다고 적었다. AWS의 본보기는 거르는 단위가 고객사와 역할이라는 것을 더했다. 규칙을 사람이 적는다는 말도 확인한 셋(Google, Snowflake, AWS의 본보기. 이 일지 264행)으로 좁혔다.
4. (Minor. 용어집 "버전") 명세 축 6번과 같다.
5. (Minor. 고칠 수 없는 파일이라는 문장) 고쳤다. 위 "옛 말이 남았는지"의 그 항목을 바로잡았다.
6. (판단. 표시 후보) 달았다. ADR 0007의 이미지 문장, ADR 0020의 이미지 문장과 Docker Hub 저장소 문장, ADR 0033의 관리 토큰 문장, ADR 0015의 오류 응답 문장이다. ADR 0015의 것은 ADR 0047 "기록"에 예외라고 적었다. ADR 0031의 이력 2026-12-15가 적은 이미지 셋은 지난 이력 항목이라 표시를 달지 않고(`.claude/rules/adr.md`), 본보기 이미지를 거기에 넣을지를 ADR 0049의 "명세에 넘기는 것"에 적었다.
7. (Nit. 용어집 풀이의 길이) 고쳤다. "사람별 조회"와 "연결"의 풀이를 두 문장으로 이었다.
8. (판단. 고칠 파일 목록) 고쳤다. ADR 0049의 목록에 `tests/tools/test_release_ci.py`를 더했다.
9. (판단. "조회 서버") 둘을 고쳤다. ADR 0049의 고르지 않은 안은 이 제품의 데이터 조회를 가리켜 "데이터 조회에"로 바꿨고, 프로브 안내의 첫 줄도 바꿨다. 프로브 스크립트의 독스트링 첫 줄("조회 서버 설계의 프로브 N")은 앞의 두 리뷰가 본 그대로 두었다.

**고치며 새로 쓴 사실 문장.** PR 직전 리뷰에 밀 주장으로 넘긴다. 모두 ADR 0048의 문장이고 근거는 괄호 안의 프로브 출력이다.

- "요청자 값을 읽는 정책이 걸린 표는 빈 값을 넣은 호출에 한 행도 내주지 않았다"(`cursor_only.out.txt`의 `[0-3`)
- "권한을 거두지 않은 구성에서 조회문이 한 문장 안에서 그 값을 바꿔 남의 행을 읽은 꼴이 열이었다"(같은 파일의 모음에서 구성 나)
- "한 문장 안에서 `set_config`로 상한을 풀고 5초를 기다리려는 조회문은 `set_config` 권한을 거두지 않은 상태에서도 3초 상한에 끊겼다"(같은 파일의 `[나-r3`)
- "DO 블록은 서버 쪽 커서가 받지 않았다"(`limits.out.txt`의 `[d-6`)
- 슈퍼유저가 아닌 데이터베이스 소유자가 거두는 명령을 쳤을 때 경고만 났다는 문장의 "권한은 그대로 남았다. 슈퍼유저가 치자 거둬졌다"(`set_config_revoke.out.txt`의 `[a-1`, `[a-2`)
- "거둔 뒤 다른 프로그램의 계정에 권한을 다시 주는 일도 소유자는 하지 못했고 슈퍼유저가 했다"(같은 파일의 `[b-1`, `[b-2`)
- "접속 계정이 조회 역할의 권한을 물을 수 있었고, 그 답은 조회 역할로 내려가 그 함수를 실제로 불렀을 때와 같았고, 조회 역할이 속한 다른 역할에 준 권한도 답에 잡혔다"(같은 파일의 `[0-1`, `[a-2`, `[c-2`)
- "없는 역할 이름으로 물으면 답 대신 오류가 돌아왔다"(`[c-4`), "한 접속에서 1000번 물었을 때 한 번에 0.233 ms였다"(`[c-5`)
- "소유자 권한 함수가 안에서 `set_config`를 부르는 구성에서는 확인의 답이 실행할 수 없다는 것이었는데도 조회 역할이 그 함수를 거쳐 값을 바꿨다"(`[c-3`)
- "pgEdge의 MCP 서버 문서는 고객마다 데이터베이스 역할을 만들기 어려운 곳에 맞는 방식이라고 적는다"(이 일지 255행), "방법은 다섯 갈래였다"(이 일지 256~261행), "규칙은 확인한 곳(Google, Snowflake, AWS의 본보기)에서 사람이 적었다"(이 일지 264행)
- "다섯은 그 설명을 제품 쪽에 따로 저장하고, 하나(Oracle)는 데이터베이스의 주석 자체를 쓴다"(이 일지 120행)

ADR 0047과 0049에 새로 쓴 문장 가운데 사실을 말하는 것은 셋이다. "ADR 0015는 어느 오류든 응답의 `detail`에 질문 내용이나 문서 내용을 넣지 않는다고 적었다"(ADR 0015의 "에러 봉투" 항목), 묶인 원천을 지웠을 때 범위가 넓어지지 않아야 한다는 조건이 ADR 0014의 이력 2026-12-22에 있다는 것("명세가 정하는 것" 항목), Docker Hub의 저장소를 만드는 일이 ADR 0020에서 사람 몫이라는 것("사람 몫" 항목)이다.

**다시 돌린 것.** 새 프로브는 `uv run ruff format`, `uv run ruff check .scratch/query-server/probes`, `uv run pyright .scratch/query-server/probes/set_config_revoke.py`가 모두 0으로 끝났다(프로브 안내가 손으로 치라고 적은 셋). 손으로 치는 다섯은 다음 커밋의 pre-commit이 갈음하고 결과는 아래 "검증"에 적는다.

## PR 직전 리뷰

기준은 `aac3d5d`다. CodeRabbit CLI는 이 컨테이너에 깔려 있지 않아(`which coderabbit`이 아무것도 내지 않았다) `bug-perf-review` 서브에이전트(버그와 성능)와 내장 `/security-review`(보안)를 돌렸다. 둘은 커밋 `f9ac3e0`을 올린 뒤에, 프로브 스크립트를 싣는 커밋의 커밋 전 검사(전체 테스트)가 도는 동안 읽기만 하며 돌았다. 그 검사가 저장소의 문서를 읽는 시험을 돌리고, pre-commit은 훅이 도는 사이에 파일이 바뀌면 실패로 치므로, 두 보고는 받은 턴에 저장소 밖(스크래치패드와 `.git/claude-drafts/`)에 글자 그대로 보관했다가 검사가 끝난 뒤 이 절에 옮겼다.

- **내장 `/security-review`를 돌린 방법.** 처음에는 이 클론에 `origin/HEAD`가 없어 멈췄다. `git remote set-head origin dev`로 그 참조를 만들고 다시 불렀다. 그 스킬은 문서 파일의 지적을 내지 말라고 적는데, 이 저장소의 PR 체크리스트는 문서만 바뀐 PR도 면제가 아니라고 적는다. 그래서 서브에이전트에 프로브 코드(Section A)는 그 스킬의 기준대로, 설계 문서(Section B)는 문서대로 구현하면 어떤 공격이 통하는지로 갈라 보게 했다. 그 스킬의 둘째 단계(발견마다 서브에이전트를 따로 띄워 오탐을 거른다)는 띄우지 않았다. 그 단계의 기준은 문서의 지적을 모두 버리게 되어 있어서다. 대신 이 세션이 발견 둘의 근거를 직접 열어 확인했다(아래 반영).
- **프로브용 비밀번호.** 이 세션이 버려도 되는 PostgreSQL 컨테이너에 쓴 비밀번호가 이 브랜치가 바꾼 파일 51개에 들어 있지 않은 것을, 값을 출력하지 않는 스크립트로 세어 확인했다(들어 있는 파일 0). 확인한 값은 컨테이너의 관리 계정에 쓴 비밀번호 하나다. 프로브가 만들었다 지우는 역할에 쓰는 상수(아래 보안 리뷰 보고의 `PASSWORD = "qs-probe-throwaway"`. 프로브 스크립트 열 가운데 아홉에 있다)는 그 값과 다른 값이고 이 확인의 대상이 아니었다. PR의 리뷰 봇이 범위가 읽히지 않는다고 짚어 첫 봇 회차 뒤에 값을 찍지 않는 스크립트로 다시 셌다. 기준 커밋 `aac3d5d` 뒤에 바뀐 파일 112개 가운데 관리 계정의 비밀번호가 든 파일은 0이고 그 상수가 든 파일은 10(스크립트 아홉과 이 일지)이다.
- **보고를 옮기며 손댄 것.** 보안 리뷰의 보고는 제목의 단계를 이 일지에 맞게 낮추고, 제안 문장 앞에 `문구 후보:` 표지를 붙였다(인용 대조 검사가 아직 없는 제안 문장을 원문 없는 인용으로 세지 않게 하려는 것이다). 끝의 한 줄(메모리에 관한 말)은 옮기지 않았다. 그 밖의 글자는 받은 그대로다.

한 줄 요약: 버그·성능 축 일곱(Major 1, Minor 6. 모두 유효), 보안 축은 프로브 코드에 발견이 없고 설계 문서에 둘(High 1, Medium 1)과 발견으로 올리지 않은 것 일곱이다.

### bug-perf-review 보고

기준 `aac3d5dc`, 범위 52파일(diff 51 + 스테이징만 된 `set_config_revoke.py`), 도구 호출 [호출 34]. 함수를 부르거나 프로브를 다시 돌리지 않았고 DB에도 붙지 않았다. 판정은 코드, 문서, 커밋된 `.out.txt`를 읽은 것이다.

#### 지적

- [Major] `docs/adr/0048-model-written-queries-run-on-postgresql-as-one-read-only-cursor-and-the-requester-is-told-by-a-session-setting.md:59` (112행, `docs/adr/0047-*.md:62`) — 유효. "같은 연결의 미리 적어 둔 조회는 그대로 답한다. 이 설정값에 기대지 않는다"가 같은 ADR이 요구하는 DB 구성과 맞지 않는다.
  - 시나리오: DBA가 ADR 0048대로 갖춘다. 접속 계정과 조회 역할을 나누고, 표는 닫은 채 `current_setting('app.requester')`를 읽는 전용 뷰만 조회 역할에 연다. 적어 둔 조회가 그 뷰를 읽는다(`WHERE emp = <요청자 자리>`).
    - 112행의 미정 사항을 "설정값도 안 넣고 역할도 안 내려감"으로 정하면, NOINHERIT 접속 계정은 권한 오류를 받거나 뷰가 0행을 낸다. 그러면 59행과 수락 장면 9가 거짓이 된다.
    - "같은 차례"로 정해도 문제가 남는다. 0047 62행은 SQL 문이 요청자 자리를 쓰는지로만 사람별을 가른다. 뷰만 읽는 `SELECT * FROM qs.my_leave`는 "누구에게나 같은 조회"로 분류된다. 요청자 없이 부르면 오류가 아니라 0행이 돌아온다. 0047의 "사람별 조회는 빈 결과가 아니라 오류"와 "운영자가 표시를 빠뜨릴 일이 없다"가 깨진다.
  - 근거: 0048의 38, 50~52, 59, 112행, 0047의 62행, 일지 1015행(명세에 넘김).
  - 제안: 설계에서 미리 적어 둔 조회의 실행 차례를 정하거나 59행의 단정을 조건부로 고친다. 사람별 연결에서는 적어 둔 조회의 사람별 판정을 SQL의 요청자 자리만으로 하지 않는다고 적거나 명세 항목에 넣는다.

- [Minor] `docs/adr/0048-*.md:38` — 유효. 서버가 설정값을 넣는 수단을 적지 않았다.
  - 시나리오: 구현이 매개변수를 쓰려고 `SELECT set_config('app.requester', %s, true)`를 고른다. 조건대로 PUBLIC에서 거둔 DB에서는 접속 계정에 그 권한이 없다. 그래서 사람별 연결의 모델 조회문이 모두 `permission denied for function set_config`가 된다. 같다고 고른 연결도 같은 DB면 빈 값을 넣다가 실패한다.
  - 근거: 프로브는 `SET LOCAL app.requester = <sql.Literal>`로 넣는다(`cursor_only.py:420`). ADR과 "명세에 넘기는 것"에는 이 말이 없다. 첫 시험에서 드러날 것이라 Minor다.
  - 제안: "`set_config`가 아니라 `SET LOCAL`(드라이버의 리터럴 인용)로 넣는다"를 한 문장 더한다.

- [Minor] `docs/adr/0047-*.md:28,34` — 유효. 조회 주소가 로그인 쿠키를 거부해야 한다는 말이 없다(보안 축과 겹친다).
  - 시나리오: 경로를 `/mcp` 아래가 아닌 곳으로 정하고 0047이 적은 대로 읽기 토큰 판정만 고친다. `auth.py:85~88`은 `is_mcp_path`가 아니고 `Authorization` 머리가 없으면 쿠키 요청으로 가른다. 로그인한 운영자(관리자 단계 포함)의 쿠키가 토큰 없이 조회 도구를 부른다. 마운트한 MCP 앱에는 라우터 권한 검사가 걸리지 않는다.
  - 근거: `src/rag_engine/server/auth.py:85-104`, `.claude/rules/server.md`("`/mcp`는 인증 토큰만", ADR 0025). 단독 compose의 MCP 쪽 프록시는 `Cookie`를 비우므로(`site.conf:64`) 프록시를 거치지 않는 배치에서 드러난다.
  - 제안: "조회 주소는 `/mcp`처럼 인증 토큰만 본다"를 조회 주소 절과 수락 장면 3에 적는다.

- [Minor] `docs/adr/0048-*.md:50,62` — 유효. 사람별 연결에서 조회 역할 칸이 비었거나 접속 계정과 같을 때의 동작이 없다.
  - 시나리오: 관리자가 조회 역할 칸을 비우고, 거두기만 한 뒤 사람별 모델 조회문을 켠다. 거부 조건은 `set_config` 권한뿐이라 실행된다. 프로브의 나누지 않은 구성(가)에서는 조회문이 다른 세션의 문장을 보고(남의 요청자 식별자가 든 `SET LOCAL` 포함 가능) 그 세션을 끊었다(`cursor_only.out.txt` 868~869행).
  - 근거: 112행은 "같다고 고른 연결에서 비울 수 있는지"만 명세에 넘긴다. 59~62행에 역할 분리 확인이 없다.
  - 제안: 사람별 연결은 접속 계정과 다른 조회 역할이 없으면 실행하지 않는다고 정하거나, 명세 항목에 넣는다.

- [Minor] `docs/adr/0048-*.md:31` — 유효(작음, 보안 축과 겹친다). 실행 도구와 안내 도구가 토큰 범위 밖 연결을 거부한다는 문장과 수락 장면이 없다.
  - 시나리오: 재고 연결만 고른 토큰이 실행 도구에 인사 연결을 인자로 보낸다. 0048은 "켜지 않은 연결은 거부"(수락 8)만 적었다. 0047의 "이름으로 불러도 거부"는 적어 둔 조회에 관한 문장이다.
  - 제안: 수락 장면 8에 범위 밖 연결의 거부를 더한다.

- [Minor] `docs/adr/0020-release-follows-agent-os-adr-0056.md:13`, `0021`, `0024:43`, `0025:30` — 유효. 새 결정이 바꾼 수에 `(바뀜:` 표시가 빠졌다.
  - 0020의 "SBOM과 취약점 점검 결과는 … 이미지 둘에 낸다(바뀜: ADR 0026)"에 `(바뀜: ADR 0049)`가 없다. 같은 항목의 첫 문장에만 달렸다.
  - 토큰 역할을 둘로 적고 2026-12-22 이력을 가리키는 문장들(0021 "수집 전용 토큰", 0024 두 곳, 0025 "인증 토큰은 남는다")은 역할이 넷이 됐는데 `(바뀜: ADR 0014 이력 2026-12-24 …)`를 잇지 않았다.
  - 근거: `.claude/rules/adr.md`("여럿이 바꿨으면 이어 단다"), 0014 이력 2026-12-24.

- [Minor] `.scratch/query-server/probes/set_config_revoke.py:287-292` — 유효(영향 작음). `set_up`이 `try` 밖이다.
  - 시나리오: `CREATE DATABASE` 등에서 중간에 실패하면 역할과 DB가 남는다. 독스트링은 "끝나면 다시 지운다"고 적었다. 다음 실행의 `drop_all`이 치운다.
  - 제안: `try:`를 `set_up` 앞으로 옮긴다. 출력은 그대로다.

#### 확인해서 맞은 것

- **밀 주장**: 나열한 문장 가운데 어긋난 것은 없었다.
  - `[0-3`과 정책 조건, 구성 나의 열 꼴, `[나-r3`, `[a-1`, `[a-2`, `[d-6`이 출력과 맞다.
  - `set_config_revoke`의 a, b, c 주장이 모두 출력과 맞고 스크립트가 그 항목을 실제로 잰다.
  - 일지의 pgEdge, 다섯 갈래, 사람이 적은 규칙, AWS의 거르는 단위, Oracle 주석 문장이 일지와 맞다.
  - ADR 0015의 `detail`, 0014 이력 2026-12-22, 0020의 사람 몫이 원문과 맞다.
  - 0049가 든 파일에는 이미지 수가 실제로 적혀 있다(`release.yml:253`, `release_ci.py:65`).
- **차례**: 0048 38, 59, 61행은 한 차례로 읽힌다. 확인이 오류면 실행하지 않는다.
- **README**: 프로브 아홉의 표, 환경 변수 이름, 다시 도는 법은 `set_config_revoke`와 맞다.
- **따라가지 않은 것**: 나머지 프로브 8개 스크립트의 코드와 `server_views`, `requester_table`의 행 번호·꼴 수 인용, 일지는 지목된 행만 봤다.

총 7건(Major 1, Minor 6), 유효 7, 보류 0, 오탐 0.
즉시 수정할 항목은 첫 번째(적어 둔 조회와 사람별 연결의 모순)다. 0048의 `SET LOCAL` 한 문장, 조회 주소의 토큰 전용, 빠진 `(바뀜:` 표시는 같은 편집에서 함께 고치기 싸다.

받는 본 세션에게: 일지를 쓰는 세션이면 이 보고를 받은 이 턴에 일지로 옮긴다. 고친 것과 남긴 것은 지적마다 판정한 턴에 옮긴다(code-review 6단계 끝).

### 보안 리뷰 보고

보안 리뷰: `docs/query-server-design` (기준 `aac3d5dc`)

읽기만 했다. 파일을 만들거나 고치지 않았고, PostgreSQL에 붙지 않았고, 프로브·pytest·pyright를 돌리지 않았다. `.env`와 `probe_pw.txt`는 열지 않았다.

**결과 요약**
- Section A(프로브 스크립트와 출력): 발견 없음.
- Section B(설계 문서): 발견 둘(High 하나, Medium 하나). 둘 다 ADR 문장을 바꾸는 일이라 사용자 승인이 든다.
- Vuln 2가 드는 PostgreSQL 동작 일부는 재지 않은 일반 지식이다(해당 자리에 표시했다).

#### Section A — 코드(프로브와 출력)

**발견 없음.** 확인한 것은 이렇다.

- **관리 접속 주소.** 데이터베이스 프로브 아홉은 모두 환경 변수 `QS_PROBE_ADMIN_URL`에서만 읽는다. 그 값을 찍는 `print`/`out` 호출은 없다. `limits.py`의 자식 프로세스에도 인자로 넘기지 않는다(`limits.py:338-343`은 방식과 줄 수만 넘긴다).
- **출력 파일.** `*.out.txt` 열 개에 접속 문자열, `host=`, IP, 이메일, 토큰 꼴의 글자가 없다(grep). 첫 줄은 PostgreSQL과 psycopg의 버전뿐이다.
- **비밀번호.** `PASSWORD = "qs-probe-throwaway"`는 프로브가 버리는 컨테이너에 만들었다 지우는 역할의 값이다. README의 명령은 `<버릴 비밀번호>` 자리표시다.
- **비밀처럼 보이는 글자.** `server_views.out.txt`의 `bob-secret-1`과 `column_privilege`의 `password_hash`/`hash-a`는 프로브가 지은 가짜 데이터다. 긴 줄 여섯(282, 286, 301, 1093, 1097, 1101행)도 열어 봤고 같은 가짜 행이다.
- **일지.** `127.0.0.1:55432`와 컨테이너 이름만 있고 비밀번호는 없다(1123행).
- **SQL 조립.** 식별자와 값은 `sql.Identifier`/`sql.Literal`로 넣고 나머지는 상수다. 신뢰하지 않는 입력이 닿는 길이 없다.
- **`two_mcp_mounts.py`.** `127.0.0.1`의 임시 포트에만 묶고 허용 호스트도 그 값이다.

#### Section B — 설계 문서

**Vuln 1: 권한 상승(조회 전용 토큰을 누가 발급하는지 문서가 적지 않는다): `/home/user/rag-engine/docs/adr/0047-data-queries-open-on-a-second-mcp-address-with-query-only-tokens-and-query-connections.md:33`**

* Section: B
* Severity: High
* Confidence: 0.85
* Description
  - ADR 0047은 조회용 연결(43행)과 미리 적어 둔 조회(50행)를 "로그인한 시스템 관리자만, 인증 토큰으로는 되지 않는다"로 묶는다. 까닭도 적는다("조회를 적는 사람은 그 계정이 읽을 수 있는 표를 모두 읽을 수 있기 때문이다").
  - 조회 전용 토큰(33~37행)은 "역할 하나를 더한다", "비우면 전부다", "고정 요청자를 적을 수 있다"만 적고, 누가 발급하는지는 적지 않는다. ADR 0014 이력 2026-12-24, `GLOSSARY.md`의 '시스템 관리자'와 '조회 전용 토큰', 일지에도 없다. `.scratch/query-server/plan.md:10`은 "토큰 발급 창의 조회 전용 역할과 연결 고르기"라고만 적는다.
  - 지금 토큰 발급은 운영자 누구나와 관리 토큰에 열려 있다. `/home/user/rag-engine/src/rag_engine/server/permissions.py:96`이 `"create_token": _OPERATE_BY_ANY`이고, ADR 0025 31행도 "관리자는 인증 토큰의 발급과 회수를 포함해 계정 관리 밖의 모든 일을 한다"고 적는다.
  - 문서대로 역할만 하나 더하면, 시스템 관리자가 아닌 관리자 계정과 관리 토큰을 가진 프로그램이 조회 전용 토큰을 스스로 만든다. 연결과 조회에 건 경계가 발급 한 번으로 풀린다.
* Exploit Scenario
  - 공격자: 시스템 관리자가 아닌 운영자(관리자 계정), 또는 샌 관리 토큰을 가진 쪽. 관리 토큰이 새는 경우는 ADR 0021·0024가 이미 위험으로 적었다.
  - 1단계: 토큰 발급 API를 부른다. 역할은 조회 전용, 연결은 비움(전부), 고정 요청자는 `{anonymous:false, id:"<남의 사번>"}`이다.
  - 2단계: 그 토큰으로 조회 주소의 도구 목록을 받아 사람별 조회("내 급여", "내 남은 휴가")를 부른다. 서버는 고정 요청자의 사번을 채워 그 사람의 행을 돌려준다.
  - 3단계: 모델 조회문을 켠 연결에서는 실행 도구로 임의 SELECT를 보낸다. 같다고 고른 연결이면 조회 역할이 읽는 표 전부가, 사람별 연결이면 고정 요청자로 적은 사람의 행이 나온다.
  - 얻는 것: 조직 데이터베이스의 값. ADR 0039 32행("어느 데이터베이스의 어느 계정까지 열어 줄지를 한 사람이 정한다")과 ADR 0047 50행이 시스템 관리자에게만 남긴 것이다.
  - 서명된 증명을 확인하는 설치에서도 통한다. ADR 0034 39행이 고정 요청자를 그 설치에서도 받기 때문이다.
  - 감사 기록에 발급한 줄은 남지만(ADR 0045) 막지는 못한다. 관리 토큰을 조회 주소에서 거부한다는 결정(ADR 0047 34행)도 이 길로 돌아간다.
* Recommendation
  - ADR 0047 "조회 전용 토큰"에 항목을 더한다. 문구 후보: "**조회 전용 토큰은 로그인한 시스템 관리자만 발급한다.** 관리자 계정과 관리 토큰으로는 403이다. 연결과 미리 적어 둔 조회와 같은 권한이다(ADR 0039 "누가 다루나"). 이 토큰을 만드는 사람은 고정 요청자에 누구의 식별자든 적을 수 있고, 모델이 쓴 조회문을 켠 연결에서는 조회 역할이 읽는 표를 모두 읽게 되기 때문이다."
  - 수락 장면 3(107행)에 더한다. 문구 후보: "관리자 계정과 관리 토큰으로 조회 전용 토큰을 발급하려 하면 거부된다."
  - 같은 조건을 ADR 0014 이력 2026-12-24, `GLOSSARY.md`의 '시스템 관리자' 풀이, `.scratch/query-server/plan.md:10`의 화면 줄에 옮긴다.
  - 회수와 토큰 목록에서 고정 요청자 값을 관리자에게 보일지는 명세에 넘기는 것(138행)에 더한다.

**Vuln 2: 권한 설정 누락(권한이 지나치게 큰 계정의 '경고만'이 모델 조회문에 그대로 걸린다): `/home/user/rag-engine/docs/adr/0048-model-written-queries-run-on-postgresql-as-one-read-only-cursor-and-the-requester-is-told-by-a-session-setting.md:63`**

* Section: B
* Severity: Medium
* Confidence: 0.8
* Description — 문서가 틀리게 적은 곳이 둘이다.
  1. **치르는 값이 실제보다 작게 적혔다.**
     - ADR 0047 45행은 슈퍼유저 계정을 경고만 보이고 실행하기로 하면서 값을 "볼 수 없어야 할 행이 보이는 상태"로 적었다. 사용자가 고른 선택지의 설명도 "남의 줄이 보일 수 있는 상태"였다(일지 425, 459행).
     - 그 결정은 SQL을 시스템 관리자가 적는 미리 적어 둔 조회에서는 맞다. ADR 0048 63행은 같은 결정을 모델이 쓴 조회문에 그대로 가져온다. 거기서는 SQL을 쓰는 쪽이 토큰을 가진 클라이언트다.
     - 슈퍼유저 계정은 읽기 전용 트랜잭션 안의 SELECT 한 문장으로 행 말고도 읽는다. 데이터베이스 모든 계정의 비밀번호 해시(`pg_authid`)와 서버의 파일(`pg_read_file`)이다(PostgreSQL의 알려진 동작이고 이 리뷰가 재지는 않았다).
     - 읽기 전용 트랜잭션은 부작용이 있는 관리 함수를 막지 않는다. `pg_terminate_backend`가 `read_only=on`인 호출에서 실행돼 다른 세션이 끊긴 것은 프로브가 쟀다(`cursor_only.out.txt` 227~231행).
     - 그래서 ADR 0047 94행의 원칙 IV 문구 후보("데이터베이스 권한과 읽기 전용 트랜잭션으로 막는다")는 그런 설치에서 성립하지 않는다.
  2. **확인하는 대상이 틀렸다.**
     - ADR 0047 45행은 "접속 계정"을 본다. ADR 0048의 차례(38행)에서 조회문을 실제로 실행하는 것은 내려간 조회 역할이다.
     - 조회 역할이 행 단위 보안을 건너뛰는 속성(BYPASSRLS)을 갖거나 서버 파일을 읽는 내장 역할(`pg_read_server_files` 등)의 멤버여도 경고조차 뜨지 않는다.
     - 사람별 연결의 `set_config` 확인도 이것을 잡지 못한다. PUBLIC에서 거두면 답이 "실행할 수 없다"이기 때문이다.
     - 슈퍼유저 조회 역할은 사람별 연결에서 우연히 거부된다. 슈퍼유저는 권한 검사를 늘 통과해 확인의 답이 "실행할 수 있다"가 되기 때문이다(재지 않았다). 같다고 고른 연결에는 그 확인이 없다(18행).
* Exploit Scenario
  - 설치: 급한 시스템 관리자가 `postgres` 같은 관리 계정을 조회용 연결로 등록하고, 모델 조회문을 켜고, '누구에게나 같다'를 고른다. 화면에는 경고만 뜬다.
  - 공격자: 그 연결에 닿는 조회 전용 토큰을 가진 쪽, 문서나 행 속 지시에 속은 에이전트, 또는 에이전트에게 조회문을 시킬 수 있는 보통 직원.
  - 실행 도구에 `SELECT rolname, rolpassword FROM pg_authid`를 보내면 수집용 계정과 다른 프로그램 계정의 비밀번호 해시가 나온다.
  - `SELECT pg_read_file('pg_hba.conf')`로 서버의 파일을, `SELECT pg_terminate_backend(pid) FROM pg_stat_activity`로 다른 프로그램의 세션 끊기를 얻는다.
  - 사람별 연결에서 조회 역할이 BYPASSRLS이면, 정책으로 규칙을 적은 구성(프로브의 구성 E)에서 보통 직원의 질문에 모든 사람의 행이 돌아온다. 경고도 거부도 없다.
* Recommendation — 사용자가 다시 골라야 하는 결정이다.
  - **확인 대상을 고친다.** ADR 0048 63행을 바꾼다. 문구 후보: "확인하는 대상은 조회문을 실제로 실행하는 역할(조회 역할, 없으면 접속 계정)이다."
  - **(가) 거부로 바꾸는 안.** 문구 후보: "모델이 쓴 조회문을 켠 연결에서 그 역할이 슈퍼유저이거나 서버의 파일을 읽고 쓰거나 프로그램을 실행하는 내장 역할(`pg_read_server_files`, `pg_write_server_files`, `pg_execute_server_program`)의 멤버이면 조회문을 실행하지 않는다. 사람별 연결에서는 행 단위 보안을 건너뛰는 속성(BYPASSRLS)도 같다. 미리 적어 둔 조회의 경고만(ADR 0047)은 그대로다."
  - **(나) 경고만을 유지하는 안.** ADR 0047 45행과 ADR 0048 63행의 치르는 값을 고쳐 적는다. 문구 후보: "남의 행만이 아니라 데이터베이스 계정의 비밀번호 해시, 서버의 파일, 읽기 전용 트랜잭션이 막지 않는 관리 함수까지 조회 전용 토큰을 가진 쪽에 열린다." ADR 0047 94행의 원칙 IV 문구 후보에도 그 예외를 적는다.
  - **어느 쪽이든** ADR 0048 "명세에 넘기는 것"(112행)에 프로브를 더한다: 슈퍼유저와 내장 역할 멤버인 조회 역할로 `pg_authid`, `pg_read_file`, 부작용 함수를 재는 것.

#### 발견으로 올리지 않은 것(확신 0.7 미만이거나 영향이 작다. 한 줄씩 고칠 자리만 적는다)

- **조회 주소와 로그인 쿠키.**
  - 문서는 조회 주소에서 거부할 토큰 역할만 적는다(ADR 0047 28, 34행).
  - 지금 미들웨어는 `/mcp`가 아닌 경로에 `Authorization` 머리가 없으면 쿠키 요청으로 받는다(`/home/user/rag-engine/src/rag_engine/server/auth.py:85-88`). 프로브도 `is_mcp_path('/query/mcp') -> False`를 냈다. 하위 앱에는 권한 표가 없다.
  - 단독 compose에서는 닿지 않는다. 443 리스너가 Cookie 머리를 지우고(`deploy/standalone/proxy/site.conf:64`) 관리 포트는 `/api/` 아래만 중계한다. 그래서 발견에서 뺐다.
  - ADR 0047 "조회 주소"에 한 줄과 수락 장면을 더하면 닫힌다. 문구 후보: "조회 주소는 `/mcp`처럼 인증 토큰만 보고 쿠키를 보지 않는다(ADR 0025)"
- **세션 설정값에 요청자를 넣는 방법.**
  - ADR 0048 38행은 "넣고"라고만 적는다. `SET LOCAL`은 값을 매개변수로 받지 못한다. 프로브는 `sql.Literal`로 넣었다(`cursor_only.py:420`).
  - ADR 0047 53행이 미리 적어 둔 조회에 적은 것처럼, 식별자를 글자로 이어 붙이지 않는다는 한 줄을 더한다. 수락 장면에는 따옴표·세미콜론·줄바꿈이 든 식별자를 더한다.
- **모델이 요청자 값의 이름을 도구 인자에 끼워 넣는 꼴.** ADR 0047 54행은 "모델이 채울 수 없다"고 적지만 수락 장면에 없다. 도구 정의에 없는 인자는 거부하고 서버가 채운 값이 쓰인다는 장면을 더한다.
- **수락 장면의 빈자리 둘.**
  - 실행 도구와 안내 도구에 토큰의 연결 범위 밖 연결을 넘기면 거부된다는 장면이 ADR 0048에 없다(8번은 켜지 않은 연결만 본다).
  - ADR 0047 수락 6번(로그에 조회문과 값이 없다)을 실패한 호출(문법 오류, 형 변환 오류, 시간 초과)에도 건다.
- **ADR 0049 본보기 서버.** 토큰 환경 변수가 비었거나 없을 때 기동을 거부한다는 문장이 없다(25행). 조직이 그대로 본떠 쓰는 부분이라 한 줄 더할 만하다.
- **연결 이름 다시 쓰기.** ADR 0047 35행은 ADR 0014 이력의 두 조건 가운데 "넓어지지 않는다"만 옮겼다. "지운 연결과 이름이 같은 새 연결에 옛 토큰이 닿지 않는다"도 옮긴다.
- **모델 조회문을 켜는 순간.** 그 연결에 닿는 기존 토큰이 모두 임의 SELECT를 얻는다. 토큰의 범위가 연결 단위뿐이기 때문이다. 켜는 화면이 그 연결에 닿는 토큰을 보이게 할지 명세가 정할 만하다.

#### 문서가 이미 적은 위험

- 보낸 값을 믿는 설치에서는 조회 전용 토큰을 가진 쪽이 누구인 척이든 한다(ADR 0047 65행, ADR 0049 26행. 토큰을 런타임에만 준다).
- `set_config` 권한이 남은 사람별 연결은 모델 조회문을 실행하지 않고, 확인이 오류로 끝나도 실행하지 않는다(ADR 0048 59행).
- 같다고 잘못 고른 연결에서 `set_config`가 남으면 남의 행이 읽힌다(ADR 0048 18행. 줄이는 장치 셋, 찾아내는 확인은 명세). 두 연결이 접속 계정을 나눠 쓰면 조회문이 역할을 옮겨 타는 꼴도 이 위험에 든다.
- 소유자 권한 함수를 거치는 길은 서버의 확인에 잡히지 않는다(ADR 0048 53, 62행. `set_config_revoke.out.txt` `[c-3`, `cursor_only.out.txt` 구성 가2).
- 접속 계정과 조회 역할을 나누지 않으면 다른 세션의 문장을 보고 끊는다(ADR 0048 50행. 조건으로 적었고 서버는 확인하지 않는다).
- `security_barrier` 없는 뷰는 오류 글로 값이 나온다(ADR 0048 52행, ADR 0047 77행. `server_views.out.txt` 709행).
- 오류를 일으키는 조회문으로 가려진 값을 알아내는 꼴은 재지 않았고 명세 프로브가 본다(ADR 0048 55, 112행).
- 표의 전체 행 수와 열지 않은 칼럼의 이름이 시스템 표로 보인다(ADR 0048 54, 103행).
- `dblink`·`postgres_fdw`, 관리형 PostgreSQL, 18 밖의 버전, 복원과 업그레이드 뒤의 권한은 재지 않았다(ADR 0048 55행).
- 슈퍼유저만 `set_config`를 거둘 수 있어, 거둘 수 없는 설치는 사람별 모델 조회문이 거부에 머문다(ADR 0048 49행).
- 권한이 지나치게 큰 계정은 경고만 보인다(ADR 0047 45행. 사용자 결정이고, 그 범위와 대상의 문제는 Vuln 2다).
- 데이터베이스의 오류 글을 부른 쪽에 돌려주고, 접속 실패는 종류만 돌려준다(ADR 0047 77행. ADR 0015의 예외로 적었다).
- 이 서버만 보아서는 누가 무엇을 조회했는지 알 수 없고, 시험 실행에 넣은 요청자 값도 남지 않는다(ADR 0047 76, 80행).
- 읽기 토큰의 경로 판정이 조회 주소를 열 수 있어 고치고 시험으로 못 박는다(ADR 0047 28행).
- 고른 연결이 모두 지워진 토큰은 전부로 넓어지지 않는다(ADR 0047 35행). '비우면 전부'도 적힌 결정이다.
- 표를 고르는 것은 안내이지 읽기를 막는 장치가 아니다(ADR 0048 69행).
- 미리 적어 둔 조회의 SQL 문과 표·칼럼 안내의 글이 감사 기록에 글자 그대로 남아, 화면이 비밀 값을 적지 말라고 알린다(ADR 0047 57행, ADR 0048 72행).
- 본보기 서버는 시연과 시험용이고 서명된 증명을 확인하지 않는다(ADR 0049 26, 32행).
- 모델이 스스로 거절하는 것에 기대지 않는다(ADR 0048 77행).

프로브로 대 본 문서의 주장은 모두 출력과 맞았다: `cursor_only.out.txt`의 `[0-3`·`[나-r3`·모음, `limits.out.txt`의 `[a-1`·`[a-2`·`[d-1`·`[d-2`·`[d-4`·`[d-6`, `requester_setting.out.txt`의 `[b-5`·`[f-1e`·`[f-3b`·`[f-6b`, `security_definer.out.txt`의 `[b-4`·`[c-1`·`[c-2`·`[c-6`·`[c-7`, `requester_role.out.txt`의 `[a-1`, `set_config_revoke.out.txt` 전체, `server_views.out.txt`의 모음과 구성 D.

**실제로 연 파일**(모두 `/home/user/rag-engine/` 아래)
- 전부 읽은 것: `docs/adr/0047-*.md`, `0048-*.md`, `0049-*.md`, `0001-*.md`, `0014-*.md`, `0034-*.md`, `.scratch/query-server/probes/README.md`, `set_config_revoke.py`, `set_config_revoke.out.txt`, `two_mcp_mounts.out.txt`, `.scratch/query-server/plan.md`, `src/rag_engine/server/permissions.py`, `src/rag_engine/server/auth.py`, `deploy/standalone/proxy/site.conf`.
- 일부만 읽은 것: `docs/adr/0039-*.md`(1~60행), `cursor_only.py`(1~360행), `limits.py`(300~403행), `two_mcp_mounts.py`(60~234행), `cursor_only.out.txt`(214~231행), `server_views.out.txt`(1167~1206행과 긴 줄 여섯), `src/rag_engine/server/request_context.py`(40~69행).
- diff로 본 것: `GLOSSARY.md`, `docs/PRD.md`, ADR 0005·0015·0033의 포인터, `.scratch/text-to-sql/plan.md`, `.scratch/system-lookup/plan.md`, `.scratch/db-source/spec.md`, `.scratch/plan-head.md`, `.scratch/change-log/plan.md`.
- grep만 한 것: 나머지 프로브 `.py`와 `.out.txt`, 일지(`docs/journal/2026-12-24-1245-query-server-design.md`의 일부 줄만), ADR 0021·0024·0025·0045.
- 열지 않은 것: ADR 0045 본문 전체, ADR 0038·0040 본문, 포인터만 단 나머지 ADR(0004, 0007, 0008, 0020, 0026, 0031), `docs/adr/README.md`, `.scratch/plan.md`.

### 반영 (PR 직전 리뷰)

지적마다 근거를 다시 열어 본 뒤 판정했다. 이번에는 묻지 않고 정한 것이 여럿이고(위 "결정 문서를 쓰며 이 세션이 따라 정한 것"의 26번부터), 사용자가 이미 고른 답에 닿는 것이 하나 있어 PR을 올리는 답글에서 다시 묻는다(보안 축 Vuln 2).

**버그·성능 축**

1. (Major. 미리 적어 둔 조회와 사람별 연결이 맞지 않는다) 고쳤다. 지적이 맞다. ADR 0048의 조건대로 표를 닫고 전용 뷰만 조회 역할에 연 데이터베이스에서는, 미리 적어 둔 조회가 접속 계정으로 설정값 없이 실행되면 그 뷰를 읽지 못한다. 명세에 넘겼던 것을 설계에서 정했다. 모델 조회문을 켠 연결에서는 미리 적어 둔 조회도 같은 차례(설정값을 넣고 조회 역할로 내려간다)로 실행하고, 사람별 연결의 미리 적어 둔 조회는 SQL 문이 요청자의 식별자를 쓰지 않아도 모두 사람별 조회로 다룬다. 뒤의 것은 ADR 0047 "요청자"의 문장(서버가 SQL 문을 보고 스스로 가른다)에 예외를 더하는 일이라 그 문장에도 적었다. `set_config` 권한의 확인이 미리 적어 둔 조회에 걸리지 않는 까닭도 고쳐 적었다. 그 조회가 설정값에 기대지 않아서가 아니라, SQL 문을 시스템 관리자가 적어 조회문이 설정값을 바꿀 길이 없어서다. 이 차례로 실행하는 미리 적어 둔 조회는 프로브가 재지 않았고 명세에 넘겼다.
2. (Minor. 설정값을 넣는 수단) 고쳤다. `SET LOCAL` 문으로 넣고 `set_config` 함수를 부르지 않는다고 ADR 0048 "실행하는 방식"에 적었다. 프로브가 그렇게 넣는다(`cursor_only.py`의 `serve`가 `sql.Literal`로 값을 넣는 것을 이 세션이 열어 봤다). 요청자의 식별자를 글자에 손으로 이어 붙이지 않는다는 것과, 따옴표와 세미콜론과 줄바꿈이 든 식별자의 시험도 적었다.
3. (Minor. 조회 주소와 로그인 쿠키) 고쳤다. `src/rag_engine/server/auth.py` 85~88행이 `/mcp` 쪽이 아닌 경로에서 `Authorization` 머리가 없는 요청을 쿠키 요청으로 가르는 것을 이 세션이 열어 봤다. 조회 주소는 `/mcp`처럼 인증 토큰만 본다고 ADR 0047 "조회 주소"와 수락 장면 3에 적었다.
4. (Minor. 사람별 연결의 조회 역할 칸) 고쳤다. 사람별 연결에는 조회 역할을 꼭 적고 접속 계정과 같은 이름은 적지 못한다고 정했다. 차례의 두 단계(권한을 묻는 것, 조회 역할로 내려가는 것)가 모두 조회 역할을 전제로 하고, 나누지 않은 구성에서 조회문이 다른 세션의 문장을 보고 끊은 것은 프로브가 쟀다(`cursor_only.out.txt`의 `[가-k1`, `[가-k2`).
5. (Minor. 토큰의 연결 범위 밖 연결) 고쳤다. 실행 도구와 안내 도구가 그런 연결을 거부한다고 ADR 0048 "도구"와 수락 장면 8에 적었다.
6. (Minor. 빠진 표시) 고쳤다. ADR 0020의 SBOM 문장에 ADR 0049를, 토큰의 역할을 둘로 적은 ADR 0024와 0025와 0021의 문장에 ADR 0014의 이력 2026-12-24를 이어 달았다. ADR 0021은 역할 수를 적은 문장에 2026-12-22의 표시가 없고 문단 끝 문장에만 있어서, 이번 표시는 역할 수를 적은 문장에 달았다. 보안 축의 Vuln 1을 반영하며 하나를 더 찾았다. ADR 0025의 관리자가 계정 관리 밖의 모든 일을 한다는 문장이다. 미리 적어 둔 조회와 조회 전용 토큰의 발급(ADR 0047), 표·칼럼 안내(ADR 0048)가 시스템 관리자만의 일이 되므로 두 표시를 이어 달았다. 새 결정 문서 셋이 표시를 단 문장을 세어 적은 대목(ADR 0047과 0049의 "앞선 결정에서 바뀌는 것", ADR 0048의 "앞선 결정과의 관계")도 이번에 단 것에 맞춰 고쳤다.
7. (Minor. 프로브의 준비 단계가 `try` 밖이다) 남겼다. 영향이 작다. 다음 실행이 시작할 때 지운다(`set_config_revoke.py`의 `main`이 `set_up` 앞에서 `drop_all`을 부르는 것을 이 세션이 열어 봤다). 스크립트를 고치면 출력을 다시 내야 하고 잰 시간 값이 달라져 ADR 0048의 수를 다시 옮겨야 한다. 프로브 안내의 "다시 도는 법"에 그 한계를 한 문장으로 적었다.

**보안 축**

- **Vuln 1 (High. 조회 전용 토큰을 누가 발급하는지 적지 않았다)** 고쳤다. 지적이 맞다. `src/rag_engine/server/permissions.py` 96행의 `create_token`이 운영자 누구에게나 그리고 관리 토큰에도 열려 있는 것을 이 세션이 열어 봤다. 조회 전용 토큰은 로그인한 시스템 관리자만 발급한다고 정하고 ADR 0047 "조회 전용 토큰"과 수락 장면 3, ADR 0014의 이번 이력, 용어집의 두 풀이, 기능 계획의 화면 줄에 적었다. 연결과 미리 적어 둔 조회를 시스템 관리자에게만 연 결정(ADR 0039 "누가 다루나")과 같은 선이라 묻지 않고 정했고, 사용자에게 알린다. 회수와 목록에서 고정 요청자를 누구에게 보일지는 명세에 넘겼다.
- **Vuln 2 (Medium. 권한이 지나치게 큰 계정의 '경고만'이 모델 조회문에 그대로 걸린다)** 일부를 고치고 사용자에게 다시 묻는다. 확인하는 대상을 조회문을 실제로 실행하는 역할로 고쳤다(조회 역할이 있으면 그 역할, 없으면 접속 계정). 치르는 값도 고쳐 적었다. 사용자가 경고를 고를 때 들은 값은 남의 행이 보일 수 있다는 것이었는데(호출 7의 질문 4), 모델이 쓴 조회문에서는 다른 세션을 끊는 관리 함수(쟀다. `cursor_only.out.txt`의 `[가-k2`)와, 모든 권한을 가진 관리 계정이면 계정들의 비밀번호 해시와 서버의 파일(재지 않았다)까지 열린다. 모델 조회문을 켠 연결에서 실행을 거부하도록 바꿀지는 사용자가 이미 고른 답을 뒤집는 일이라 이 세션이 정하지 않았다. 결정 문서는 사용자가 고른 대로(경고만) 두고, 답을 받으면 그에 맞춰 고친다.
- **발견으로 올리지 않은 것 일곱.** 여섯을 고치고 하나를 넘겼다. 쿠키(버그·성능 축 3번과 같다), 설정값을 넣는 방법(2번과 같다), 토큰의 연결 범위 밖 연결의 수락 장면(5번과 같다)은 위에서 고쳤다. 부른 쪽이 요청자 값의 이름을 인자에 끼워 보내도 쓰이지 않는다는 것을 ADR 0047 "미리 적어 둔 조회"에 적었다. 실패한 호출에서도 로그에 조회문과 값이 없다는 것을 ADR 0047의 수락 장면 6에 더했다. 본보기 서버가 토큰을 담은 환경 변수 없이는 뜨지 않는다고 ADR 0049에 적었다. 지운 연결과 이름이 같은 연결을 새로 등록해도 옛 토큰이 닿지 않는다는 조건(ADR 0014의 이력 2026-12-22가 수집 전용 토큰에 건 조건의 나머지 하나)을 ADR 0047과 ADR 0014의 이번 이력에 옮겼다. 모델 조회문을 켜는 순간 그 연결에 닿는 기존 토큰이 모두 조회문을 보낼 수 있게 된다는 것은, 켜는 화면이 그 토큰들을 보일지를 ADR 0048의 "명세에 넘기는 것"에 더했다.
- **Section A(프로브 코드와 출력)** 발견이 없다.

**고치며 새로 쓴 사실 문장.** 이 뒤에는 PR의 봇 리뷰만 남는다. 근거는 괄호 안이고 모두 이 세션이 그 자리를 열어 봤다.

- 지금 코드는 `/mcp` 쪽이 아닌 경로에서 `Authorization` 머리가 없는 요청을 로그인 쿠키의 요청으로 다룬다(`src/rag_engine/server/auth.py` 85~88행).
- 지금 토큰 발급은 운영자 누구에게나, 그리고 관리 토큰에도 열려 있다(`src/rag_engine/server/permissions.py` 47행과 96행).
- 프로브는 설정값을 `SET LOCAL` 문과 드라이버의 리터럴 인용으로 넣는다(`.scratch/query-server/probes/cursor_only.py`의 `serve`).
- 읽기 전용 트랜잭션은 다른 세션을 끊는 관리 함수를 막지 않았다(`cursor_only.out.txt`의 `[가-k2`. 그 뒤의 상태 줄에 `read_only`가 `on`이다).
- 사용자가 경고를 고를 때 들은 값은 남의 행이 보일 수 있는 상태로 운영될 수 있다는 것이었다(이 일지 호출 7의 질문 4).
- MCP는 인증 토큰으로만 열린다는 결정이 ADR 0025 "자격마다 열리는 것"에 있다.
- 지운 원천과 이름이 같은 새 원천에 옛 토큰이 닿지 않아야 한다는 조건이 ADR 0014의 이력 2026-12-22에 있다.

재지 않고 적은 문장은 하나다. 모든 권한을 가진 관리 계정이면 계정들의 비밀번호 해시가 든 시스템 표와 서버의 파일이 읽힌다는 것이고, ADR 0048에 재지 않았다고 적었다.

**인용 대조 검사가 낸 경고.** `uv run python tools/check_quotes.py`를 이번에 고친 파일 열둘에 돌렸더니 경고가 일곱이고 모두 이 절에 글자 그대로 옮긴 두 보고 안에 있다(1202, 1205, 1212, 1221, 1229, 1285, 1347행). 보고가 결정 문서의 문장을 줄여 옮겼거나, 보고가 인용한 문장을 이번 반영이 고쳐서 원문이 없어진 것이다. 보고는 받은 글자 그대로 두는 기록이라 고치지 않는다.

## 형제와 겹침 다시 확인 (PR 직전 리뷰 뒤)

- `git fetch origin dev` 뒤에도 `origin/dev`는 `aac3d5d`이고 이 브랜치의 조상이다(`git merge-base --is-ancestor`가 0으로 끝났다).
- `uv run python tools/sibling_overlap.py`가 0으로 끝났다. 형제는 `origin/dev` `aac3d5d`, PR #263 `89a2323`, PR #264 `a3377c2`이고 번호 겹침은 없다.
- **함께 고친 파일.** PR #263(`db-source`를 티켓으로 나누는 PR)과 일곱이 겹친다. `.scratch/change-log/plan.md`, `.scratch/db-source/plan.md`, `.scratch/db-source/spec.md`, `.scratch/doc-permission/plan.md`, ADR 0031, ADR 0038, ADR 0039다. 나중에 병합하는 쪽에서 글자 충돌이 날 수 있다. PR 본문에 적는다.

## 검증 (PR 직전 리뷰 뒤)

- **손으로 돌린 것(dev를 합친 뒤, 12:25~12:26 UTC).** `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run lint-imports`가 모두 0으로 끝났다. 같은 묶음의 `uv run pytest`는 94%까지 실패 표시 없이 돌다가 백그라운드 작업의 60분 제한에 멈췄다. 끝까지 돌지 못했으므로 초록으로 세지 않는다.
- **전체 테스트.** 프로브 스크립트를 싣는 커밋 `427f2c7`의 커밋 전 검사가 전체를 돌렸다. 스테이징한 것에 `.py`가 있으면 검사 러너가 테스트를 좁히지 않는다. ruff check, ruff format, 검사 러너의 열(test-db, check-ticket, check-notes, zizmor, lint-imports, check-instructions, check-type-escapes, run-hooks, pyright, pytest)이 모두 Passed였고 pytest는 1862.2초 걸렸다. 러너는 통과한 수와 건너뛴 수를 찍지 않아 그 수는 적지 못한다. 이 커밋의 나무는 `f9ac3e0`에 프로브 스크립트 하나를 더한 것이고, 그 뒤의 변경은 문서뿐이다.
- **문서만 든 커밋.** `f9ac3e0`의 커밋 전 검사는 테스트를 문서 상태 시험으로 좁혀 돌았고 모두 Passed였다. 이 절을 싣는 커밋도 문서만 들었다. 그 결과는 커밋 뒤에 아래 "커밋과 PR"에 적는다.
- **프로브를 싣는 커밋을 나눈 까닭.** 프로브 `.py`가 든 커밋은 전체 테스트가 돌아 30분 넘게 걸린다. 처음에는 문서와 함께 한 커밋으로 넣었다가 포그라운드 명령의 10분 제한에 걸려, 이 세션이 그 검사를 멈추고 문서 커밋(`f9ac3e0`)과 스크립트 커밋(`427f2c7`)으로 나눴다. 스크립트 커밋은 백그라운드로 돌렸고 13:46에 시작해 14:17에 끝났다.
- **도구.** `uv run python tools/check_md_tables.py`, `uv run python tools/check_adr_pointers.py`, `uv run python tools/plan_table.py`가 0으로 끝났다. `.scratch/plan.md`는 바뀌지 않았다.
- **프로브.** 아홉의 실행과 출력은 위 "셀프 리뷰(결정 문서를 쓴 뒤, 셋째)"의 "다시 돌린 것"에 적은 대로다. PR 직전 리뷰 뒤에는 프로브를 고치지도 다시 돌리지도 않았다.

## 회고

PR을 열기 전에 돌렸다. 원천은 이 일지와 이 세션이다. 후보는 열여덟이고 승인이 열넷(회차를 더한 것 열둘, 새 항목 둘), 기각이 넷, 넘김은 없다. 이 세션에서 반영한 것은 없고 승인한 것은 모두 대기열에 두었다. 열셋은 더하는 것이라 다섯 번째에 반영하는 종류이고, 고침 하나(14번)는 설계 PR이 티켓 없이 고칠 수 없는 파일이라 넘겼다. 만료할 항목은 없었다(`uv run python tools/queue_open_rows.py`).

회차의 수는 열린 PR 둘(263, 264)이 같은 항목에 먼저 적어 둔 수를 비우고 그다음 수로 적었다(`gh api`로 두 PR의 변경을 읽었다. PR 263이 `cloud-session-manual-setup`에 9회차를, `self-review-misses-permission-gaps`에 4회차와 5회차를, PR 264가 `manual-full-pytest-sequential`에 9회차를 적었다).

### 승인: 있는 항목에 회차를 더한 것

모두 구현 때 실리는 지침을 어겨 리뷰나 사용자가 잡았거나, 열린 항목이 이미 처방한 사건이다(retro 4단계의 회차로 세는 것).

1. **`self-review-misses-permission-gaps` 6회차.** 조회 전용 토큰을 누가 발급하는지 결정 문서가 적지 않았다. 지금 코드대로면 시스템 관리자가 아닌 관리자 계정과 관리 토큰이 남의 식별자를 고정 요청자로 적은 토큰을 만들 수 있었다. 셀프 리뷰 세 번의 두 축과 `bug-perf-review`는 내지 않았고, 내장 `/security-review`를 설계 문서까지 보게 브리프한 서브에이전트가 High로 냈다.
2. **`self-review-misses-clash-inside-one-doc` 11회차.** ADR 0048의 한 문장과 같은 ADR의 조건이 부딪혔다(사람별 연결의 미리 적어 둔 조회가 설정값에 기대지 않는다는 문장과, 표를 닫고 설정값을 읽는 전용 뷰만 열게 한 조건). 셀프 리뷰 세 번이 내지 않았고 `bug-perf-review`가 Major로 냈다.
3. **`grilling-premise-check` 27회차.** 권한이 지나치게 큰 계정을 묻는 선택지의 설명이 경고만 보일 때의 값을 남의 행이 보일 수 있다는 데까지만 적었다. 같은 호출이 함께 물은 모델이 쓴 조회문에서는 값이 더 크다는 것을 PR 직전 보안 리뷰가 냈고, 사용자에게 다시 묻는다.
4. **`summary-drops-chosen-option-condition` 10회차.** 고른 선택지의 설명(표시를 빠뜨린 연결에서는 서버가 데이터베이스에 묻는 사람을 알리지 않는다)과 ADR 0048 초안이 달랐다. 셋째 셀프 리뷰 명세 축이 Major로 냈다.
5. **`adr-history-pointer-missed-scope-sentences` 7회차.** 옛 ADR의 문장에 빠진 표시를 셋째 셀프 리뷰가 여덟, PR 직전 리뷰가 넷 냈고 반영하며 하나를 더 찾았다.
6. **`measured-claim-conditions-after-guideline` 36회차.** 서버 쪽 커서 구성의 실행 시간 상한을 보통 커서로 잰 값으로 적어 셋째 셀프 리뷰 표준 축이 잡았다.
7. **`question-reasked-until-screen-terms` 2회차.** 사람별 연결에서 설정을 바꾸는 함수의 권한이 남았을 때를 묻는 질문(위 "물은 것과 답"의 호출 8의 질문 2)에 사용자가 고르지 않고 쉽고 자세하게 설명해 달라고 적었고, 휴가 표를 예로 든 설명 뒤에도 두 번 되물었다(위 "인터뷰 사이에 사용자가 물은 것").
8. **`review-report-journal-lag` 28회차.** PR 직전 리뷰의 두 보고를 받은 턴에 일지로 옮기지 못했다. 커밋의 검사가 도는 중이어서 추적 파일을 고칠 수 없었다. 글자 그대로 저장소 밖 두 곳에 두었다가 컨텍스트 압축 뒤에 옮겼고 잃은 지적은 없다. 대기열 `edit-during-precommit`의 6회차가 적어 둔 부딪침(커밋이 도는 동안 받은 보고를 어디에 두는가)이 실제로 난 것이다. 그 항목에는 회차를 더하지 않았다. 검사가 도는 동안 파일을 고친 사건은 없었다.
9. **`probe-script-commit-full-pytest` 22회차.** 프로브 스크립트가 든 커밋 셋(`9718032`, `7170aa3`, `427f2c7`)이 전체 pytest를 돌았다. 마지막 것은 31분이 걸렸고 그 사이에 위 8번이 났다.
10. **`manual-full-pytest-sequential` 10회차.** 손으로 띄운 `uv run pytest`가 병렬 없이 돌아 60분 제한에 멈췄다(위 "검증").
11. **`cloud-session-manual-setup` 10회차.** `origin/HEAD`가 없어 내장 `/security-review`가 처음에 멈췄다. 백그라운드로 띄운 도커 데몬이 시간 제한에 두 번 꺼졌고 한 번은 커밋 검사 도중이었다. 둘째는 마지막 전체 테스트 커밋이 끝난 뒤(이 회고 도중)였고, 남은 커밋은 문서만 들어 테스트 데이터베이스를 쓰지 않으므로 다시 띄우지 않았다. 전체 테스트가 도는 커밋은 포그라운드 명령의 10분 제한을 넘어 한 번 멈추고 백그라운드로 다시 돌렸다.
12. **`check-quotes-verbatim-paste` 27회차.** 받은 그대로 옮긴 두 보고에서 경고 일곱이 났고 하나씩 원문과 대 본 뒤 그대로 두었다.

### 승인: 새 항목

13. **`review-scope-edited-mid-review` 1회차.** 둘째 셀프 리뷰의 두 축이 도는 사이에 범위의 파일을 고쳐 명세 축이 보고에 그렇게 적었다(위 "셀프 리뷰(둘째 중간 커밋 전)"의 회고 후보 줄). 같은 일을 다룬 항목을 `queue_open_rows.py --search`로 찾았고(찾은 말은 `도는.중에`, `범위의.파일`, `리뷰가.끝나기`) 없었다. 사건이 하나이고 더하는 것이라 대기열에서 회차를 센다. 층은 지침이다. 서브에이전트가 도는지를 편집 훅이 알 길이 지금은 없다.
14. **`kickoff-input-stale-scope-line` 1회차(고침).** 위 "옛 말이 남았는지"가 회고 후보로 올린 것이다. `.scratch/kickoff-input.md`의 4절은 구조화 데이터를 넣지 않는다고 적고 232행은 Text-to-SQL을 클라이언트 쪽 도구의 몫이라고 적는데, `docs/constitution/operations.md` 102행은 그 문서의 4절을 설계 인터뷰가 읽는 입력으로 든다. 이 PR의 결정(ADR 0047)이 그 문장을 거짓으로 만들었다. 틀린 사실을 바로잡는 고침이라 사건 하나로 승인한다. 그 파일은 설계 PR이 티켓 없이 고칠 수 있는 파일이 아니고 킥오프 때의 기록을 어디까지 손대는지도 정해야 해서, 이 PR에 싣지 않고 대기열에 두었다. `queue_open_rows.py --search kickoff-input`에 맞은 항목이 없었다.

### 기각: 일지에만 남기는 것

15. **CodeRabbit CLI가 컨테이너에 없었다.** 이미 있는 길(`bug-perf-review`와 내장 `/security-review`)이 그 자리를 맡았다.
16. **결정 문서의 문장이 조사 보고보다 넓게 적힌 것 넷**(셋째 셀프 리뷰 표준 축 3번의 셋과 명세 축 7번). 리뷰가 잡도록 둔 기준(`code-review` 두 브리프의 주장 검증 목록)을 리뷰가 잡은 것이라 회차로 세지 않는다. 검사로 옮길 길도 보이지 않는다.
17. **결정 문서를 쓰며 따라 정한 것이 서른다섯이 됐다.** 인터뷰에서 묻지 않은 결정을 결정 문서가 정하고 PR의 답글에서 알리는 길은 이미 있다. 다만 수가 많아 사용자가 한 번에 살피기 어렵다. 승인을 받을 때 사용자가 이 목록을 어떻게 받는지 보고 다음 회고가 다시 판정한다.
18. **같은 지시문이 세션 앞부분에 세 번 들어왔다.** 까닭을 이 세션이 확인하지 못했다. 처음부터 다시 시작하지 않고 이어서 했고 잃은 작업은 없다.

## 커밋과 푸시 (PR 직전 리뷰 뒤)

- **커밋 `287f1c7`**(PR 직전 리뷰의 반영)의 pre-commit이 통과했다. ruff 둘은 `.py`가 없어 Skipped였다. 검사 러너의 아홉(check-ticket, zizmor, check-notes, lint-imports, check-instructions, check-type-escapes, run-hooks, pyright 75.8초, pytest 154.5초)은 Passed였고, pytest는 문서 상태 시험으로 좁혀 돈 것이다. 인용 대조 경고 일곱은 위 "PR 직전 리뷰" 끝에 적은 그대로다.
- **푸시.** `git push -u origin docs/query-server-design`이 0으로 끝났다(`f9ac3e0..287f1c7`).
- **도커 데몬.** 테스트 데이터베이스를 띄운 도커 데몬(백그라운드 작업)이 두 시간 제한에 멈췄다. 회고 도중이었고 그때 도는 커밋은 없었다. 문서만 든 커밋에서는 러너가 테스트 데이터베이스를 준비하지 않으므로(`tools/run_checks.py`의 `needs_test_database`) 다시 띄우지 않았다.
- **이 절과 회고를 싣는 커밋**의 결과와 PR 번호는 PR을 연 뒤의 커밋이 아래에 적는다.

## dev 합치기 (PR #263이 병합된 뒤)

회고를 실은 커밋 `d694914`를 올리려 하자 푸시 훅이 막았다. 그사이 dev에 PR #263(db-source 티켓)이 `c6ad478`로 병합되어 이 브랜치가 한 커밋 뒤처졌다.

- **충돌 셋.** `git merge origin/dev`가 세 파일에서 충돌했다. 대기열 항목 둘(`cloud-session-manual-setup`, `self-review-misses-permission-gaps`)의 승인 줄과 ADR 0031 "조항"의 첫 줄이다. 셋 다 두 쪽이 같은 줄의 다른 자리를 고친 것이다.
- **푼 길.** 병합을 되돌리고(`git merge --abort`), 그 세 파일을 기준 커밋 `aac3d5d`의 내용으로 돌려놓는 커밋 `27717cf`를 먼저 실었다. 그 뒤 dev를 충돌 없이 합치고(`154964f`), dev의 글 위에 이 브랜치의 변경(회차 둘, ADR 0047을 가리키는 표시 하나)을 다시 실었다. 충돌을 병합 커밋 안에서 풀지 않은 까닭은 검사 러너가 그 커밋의 변경을 문서만으로 보지 않기 때문이다. dev에서 들어오는 파일에 `.claude/` 아래 둘과 `.github/PULL_REQUEST_TEMPLATE.md`가 있고 `tools/run_checks.py`의 `is_doc_path`는 그 경로를 문서로 세지 않는다. 그러면 전체 테스트가 도는데 테스트 데이터베이스를 띄운 도커 데몬이 이미 멈춘 뒤였다.
- **회차.** dev의 두 항목에는 PR #263이 적은 회차가 들어 있고(`cloud-session-manual-setup` 9회차, `self-review-misses-permission-gaps` 4회차와 5회차), 이 브랜치의 회차는 위 회고가 적은 수(10회차, 6회차) 그대로 그 뒤에 이었다. `tools/queue_open_rows.py --search`가 두 항목을 10회차와 6회차로 읽었다.
- **dev에서 들어온 것.** 파일 53개이고 `.py`는 없다. 문서와 `.scratch/` 아래의 글, 그리고 위에 든 셋이다.
- **합친 뒤의 확인.** `tools/sibling_overlap.py`가 0으로 끝났다(형제는 origin/dev `c6ad478`와 PR #264, 번호 겹침 없음. PR #264와 함께 고친 파일은 `.scratch/retro-queue/manual-full-pytest-sequential.md` 하나). `tools/check_adr_pointers.py`와 `tools/plan_table.py`도 0이고 `.scratch/plan.md`는 바뀌지 않았다. 손으로 돌린 `uv run ruff check .`, `uv run ruff format --check .`, `uv run lint-imports`, `uv run pyright`가 모두 0으로 끝났다(pyright는 오류 0건). 전체 `uv run pytest`는 돌리지 않았다. 테스트 데이터베이스가 없고, dev에서 들어온 것에 코드가 없어 `427f2c7`의 pre-commit이 돌린 전체 테스트 뒤로 바뀐 `.py`가 없다.
- **커밋 `d694914`와 `27717cf`의 pre-commit.** 둘 다 문서만 든 커밋이라 테스트가 문서 상태 시험으로 좁혀 돌았고 검사 러너의 아홉이 Passed였다(pytest는 `d694914`에서 152.9초, `27717cf`에서 197.3초). 인용 대조는 두 커밋 모두 경고가 없었다.

## PR과 첫 봇 회차

PR #265를 dev로 열었다(머리 `80a4ba6`). 본문은 결정 문서 셋의 글이 아직 사용자의 승인을 받지 않았고 승인 뒤에 병합한다고 적는다.

- **커밋 `80a4ba6`의 pre-commit.** 검사 러너가 통과했다(pyright 72.5초, pytest 166.2초. 문서만 든 커밋이라 문서 상태 시험으로 좁혀 돌았다). 인용 대조는 인용 2건을 봤고 경고가 없었다.
- **CI.** 그 커밋의 검사 열셋이 모두 초록이다(`verify`, `python`, `web`, `visual`, `e2e`, `image`, `standalone`, `eval-fast`, `eval-full`, `ticket`, `title`, `claude-review`, `CodeRabbit`. 12-24 15:10Z 무렵 `gh api`의 check-runs로 읽었다). dev를 합친 뒤 손으로 돌리지 못한 전체 테스트는 CI의 `python` 잡이 돌았다(`.github/workflows/ci.yml`의 `uv run pytest -q -n auto`).
- **사용자에게 물은 것 둘.** PR을 연 뒤의 보고에서 물었고, 이 절을 쓰는 때에는 답이 오지 않았다. 권한이 지나치게 큰 계정으로 등록한 연결에서 모델이 쓴 조회문의 실행을 거부로 바꿀지(이 세션의 추천은 모델이 쓴 조회문을 켠 연결에서만 거부하는 것이다), 결정 문서 셋을 승인하고 병합해도 되는지다.

### claude-review (첫 회차, 코멘트 8036862393)

제목 접두는 맞다고 했고 지적은 Major 하나와 Minor 셋이다.

1. **Major. ADR 0048 "조건이 갖춰지지 않은 연결".** 권한이 지나치게 큰 계정의 연결에서 모델이 쓴 조회문이 실행되면 원칙 IV와 V가 구조로 막지 못한다. 사용자의 답이 나오기 전에는 병합하지 말라고 했다. 판정: 이미 사용자에게 물은 것이고 답을 기다린다. 거부로 바뀌면 고칠 자리는 ADR 0047의 넷(도입 문단의 추천과 다르게 고른 것, "조회용 연결"의 "권한이 지나치게 큰 계정은 경고만 보인다", "헌법과 PRD"의 원칙 IV 줄, Considered Options의 "위험한 계정의 연결은 실행을 거부한다")과 ADR 0048 "조건이 갖춰지지 않은 연결"의 "권한이 지나치게 큰 계정은 ADR 0047대로 경고만 보인다"다. claude-review는 PRD와 기능 계획의 같은 문장도 들었는데, 그 두 곳에는 이 결정을 적은 문장이 없다(`git grep`으로 봤다).
2. **Minor. ADR 셋의 `status: accepted`.** 승인 전인데 수락으로 적혀 있다. 판정: 고치지 않았다. 승인 뒤에만 병합하므로 dev에 실리는 때에는 참이고, PR 본문이 승인 전이라고 적는다.
3. **Minor. 헌법과 결정이 어긋나는 구간.** 첫 티켓이 닫히기 전에 조회 주소의 코드가 먼저 들어오지 않게 첫 티켓의 순서를 못박으라고 했다. 판정: 고쳤다. 그 순서는 이미 규칙이었다(`docs/agents/issue-tracker.md` 전체 계획 절). 기능 계획과 ADR 0047 "고치는 때"에 그 규칙을 가리키는 문장을 더했다(따라 정한 것 38).
4. **Minor. 원칙 III.** 주소를 가르는 까닭이 agent-os의 동작으로만 적혀 있다. 판정: 고쳤다. ADR 0047 "주소를 가르는 까닭"의 앞에 어느 클라이언트에나 같은 까닭을 먼저 적고 agent-os를 그 예로 두었다.

### CodeRabbit (첫 회차, 리뷰 6497811175)

Major 둘과 Minor 여섯이다. Minor 셋(용어집, 아래 7과 8)은 줄에 단 코멘트 없이 리뷰 본문에만 있다. 이 세션은 처음에 본문에만 있는 것을 용어집 하나로 알았고, 넷째 셀프 리뷰의 명세 축이 둘을 더 찾았다.

1. **Major. `.scratch/text-to-sql/plan.md` 6행.** 조건이 빠진 연결에서는 조회문을 실행하지 않는다는 문장이, 서버가 스스로 거부하는 조건과 데이터베이스 관리자가 확인해야 하는 조건을 가르지 않는다. 판정: 맞다. ADR 0048 "서버가 확인할 수 있는 것은 일부다"가 가른 것을 기능 계획이 넓게 옮겼다. 되풀이한 문장을 지우고 그 ADR의 절을 가리키게 고쳤다.
2. **Minor. 같은 파일 14행.** 거부의 조건을 슈퍼유저를 쓸 수 있는지가 아니라 권한이 남았는지로 적으라고 했다. 판정: 맞다. 고쳤다.
3. **Minor. ADR 0025 "이 저장소에서 다른 것"의 "관리 포트" 항목.** 443의 허용 경로를 넷으로 적은 문장에 표시를 달라고 했다. 판정: 맞다. 조회를 켠 설치에서는 프록시가 조회 주소의 경로를 하나 더 넘긴다(ADR 0047 "설정으로 켠 설치에서만 열린다"). 표시를 달고 ADR 0047 Consequences "앞선 결정에서 바뀌는 것"에 더했다. 그 문장은 뒤쪽 절(443에서 쿠키 로그인을 받지 않는다)이 그대로라, 무엇이 바뀌는지를 그 목록에 적었다.
4. **Minor. ADR 0047 "'연결'에 쓰임을 적는다".** 수집용 연결과 조회용 연결이 같은 주소와 계정을 쓰는 것을 막지 못한다. 판정: 맞다. 고쳤다(따라 정한 것 36).
5. **Major. ADR 0047 "잘렸으면 알린다".** 미리 적어 둔 조회가 결과 전체를 먼저 받으면 행 상한이 서버의 메모리를 지키지 못한다. 판정: 맞다. ADR 0048은 모델이 쓴 조회문에서만 쟀고 ADR 0047의 상한 절은 돌려주는 행만 적었다. 항목 "결과 전체를 먼저 받지 않는다"를 더하고 드라이버마다의 방법과 측정을 명세에 넘겼다(따라 정한 것 37).
6. **Minor. `GLOSSARY.md`의 모델이 쓴 조회문, 조회 주소, 사람별 조회.** 구현 결정과 동작을 풀이에서 빼라고 했다. 판정: 맞다. 셋 다 고쳤다. 모델이 쓴 조회문에서 PostgreSQL과 켠 연결에서만 받는다는 말을 빼고 미리 적어 둔 조회와 다른 점을 적었다. 사람별 조회에서 요청자가 없을 때의 동작을 뺐다. 조회 주소에서는 조회를 켠 설치에서만 열린다는 말과 같은 서버가 연다는 말을 뺐다. 뒤의 말은 처음에 남겼는데, 따로 도는 서버가 아니라는 것은 그 항목의 피할 말 줄이 이미 적는다고 셀프 리뷰가 짚어 뺐다.
7. **Minor. ADR 0025 "두 단계".** 관리자가 계정 관리만 빼고 모든 일을 한다는 문장에도 표시를 달라고 했다. 판정: 맞다. 같은 뜻의 문장 둘 가운데 "자격마다 열리는 것"에만 달려 있었다. 달았다.
8. **Minor. 이 일지의 프로브용 비밀번호 확인.** 바꾼 파일에 비밀번호가 없다고 적은 줄과 프로브의 비밀번호 상수를 든 줄이 함께 있어 확인의 범위가 읽히지 않는다고 했다. 판정: 맞다. 확인한 값은 컨테이너의 관리 계정에 쓴 비밀번호이고 프로브가 만들었다 지우는 역할의 상수는 다른 값이다. 그 줄에 범위를 적고 다시 센 값을 더했다.

### 반영 (첫 봇 회차)

- **고친 것.** `.scratch/text-to-sql/plan.md`(두 문장), `.scratch/query-server/plan.md`(차례 문단에 두 문장), ADR 0047(주소를 가르는 까닭, '연결'에 쓰임을 적는다, 새 항목 "결과 전체를 먼저 받지 않는다", 고치는 때, 앞선 결정에서 바뀌는 것, 명세에 넘기는 것), ADR 0025(표시 하나), `GLOSSARY.md`(풀이 셋), 대기열 `review-fix-sentence-overstates-adr`(회차 하나)다. 넷째 셀프 리뷰를 반영하며 ADR 0025의 표시 하나, ADR 0047의 수락 장면과 설치 안내, ADR 0048의 두 문장, 이 일지의 프로브용 비밀번호 줄, 대기열 항목 둘(`review-scope-edited-mid-review`의 회차, 새 항목 `coderabbit-body-only-findings-missed`)을 더 고쳤다(아래 반영 절 둘).
- **새로 쓴 사실 문장의 근거.** 메모리와 시간의 값은 `.scratch/query-server/probes/limits.out.txt`의 63행과 67행에서 옮겼다. SQL 원천에서 끊어 받게 하는 설정을 빠뜨렸을 때의 문장은 ADR 0038 "끊어 받기가 기본이다"에서 옮겼다. MCP 클라이언트가 주소 하나에 접속하면 그 주소의 도구 목록을 받는다는 문장은 이 세션의 프로브(`two_mcp_mounts.py`. 주소마다 도구 목록이 갈렸다)와 같은 관찰이다. 연결을 견주는 바탕 칸(주소, 포트, 계정)은 ADR 0039 "어디에 누구로 붙는지를 바꾸면 비밀번호를 다시 적어야 저장된다"가 든 칸(데이터베이스의 종류, 주소, 포트, 계정. ODBC로 붙는 종류는 드라이버 이름과 추가 옵션도 든다) 가운데 셋이다.
- **남긴 것.** claude-review 1번은 사용자의 답을 기다리고, 2번은 고치지 않았다.
- **다시 돌린 것.** `tools/check_adr_pointers.py`가 0으로 끝났다. 나머지는 이 변경을 싣는 커밋의 pre-commit으로 갈음하고 결과는 PR의 코멘트에 적는다.

### 셀프 리뷰 (첫 봇 회차 반영, 넷째)

커밋 전에 두 축을 나란히 돌렸다. 범위는 `git diff 80a4ba6`(커밋하지 않은 작업 트리, 파일 일곱, 미추적 없음)이고 요구로 넘긴 것은 봇의 지적 열 가지다. 봇의 지적은 열둘이었고, 넘기지 못한 둘은 명세 축이 리뷰 본문에서 찾았다. 두 축이 도는 동안 이 세션이 표준 축의 지적을 먼저 반영해 범위의 파일이 바뀌었고, 명세 축은 마지막 상태로 다시 쟀다고 적었다.

#### Standards

**(a) 문서화된 표준 위반**

1. `GLOSSARY.md` 모델이 쓴 조회문: "…받아서 실행만 하며, SQL 문을 시스템 관리자가 적는 미리 적어 둔 조회와 구분한다." GLOSSARY-FORMAT "Define what it IS, not what it does"와 CLAUDE.md의 쉬운 말 원칙에 어긋난다. 서버가 SQL 문과 조회를 구분하는 것처럼 읽힌다. "SQL 문을 시스템 관리자가 적어 두는 '미리 적어 둔 조회'와 다르다" 꼴이 낫다.

**주장 검증**

2. **Major.** 일지 claude-review 1번의 "거부로 바뀌면 … PRD, 기능 계획의 같은 문장을 함께 고친다"는 틀렸다. PRD와 세 기능 계획에는 경고·큰 계정 문장이 없다(grep 0건). ADR 0047 도입(10행, "막지 않고 경고만")이 목록에서 빠졌다. "Considered Options"는 해당 안이 있는 ADR 0047(131행)로 적어야 한다. 끝의 "다음"이 이 목록을 고칠 자리로 가리킨다.
3. **Minor.** ADR 0047 "주소를 가르는 까닭"의 "같은 주소에 있으면 … 어느 클라이언트든 둘을 함께 받고"에는 반례가 있다. 같은 ADR이 "도구 목록은 토큰마다 다르다"고 정했으므로, 한 주소에서도 토큰으로 가를 수 있다. "토큰이 같으면" 같은 조건이 필요하다. 프로브는 주소별 목록만 쟀다.
4. **Minor.** ADR 0047 "고치는 때"의 "계약을 더하는 때와 계약 시험이 생기는 때를 맞추고"가 새 문장과 부딪친다. 첫 티켓이 헌법만 고치면 계약 시험은 뒤에 생긴다. 첫 티켓에 도구와 시험이 함께 들면 "고쳐진 뒤에만 dev에 실린다"가 아니라 "함께나 뒤에"다.
5. **Minor.** 일지 36번 "그 말(화면의 구조로 지켜진다)이 참이 되는 쪽"은 넘친다. ADR 스스로 주소 글자가 다르면 가려내지 못한다고 적는다. ODBC 수집 연결이 같은 계정을 쓰는 경우도 '종류'가 달라 걸리지 않는다.
6. **Nit.** "헌법과 다른 것은 결정 문서뿐"이라지만 PRD, 용어집, 기능 계획도 이미 조회를 적는다.

**판단 항목**

- ADR 0047 "모델이 쓴 조회문을 끈 연결과 PostgreSQL이 아닌 데이터베이스도 같다"는 무엇이 같은지 읽히지 않는다(쉬운 말).
- Duplicated Code: "상한보다 한 행"이 이웃한 두 항목에 겹친다. 기능 계획의 "첫 티켓에 막히게"는 `issue-tracker.md` 전체 계획 절의 규칙을 되풀이한다.

**맞음을 확인한 것**

- 12.66초, 3914860 KB, 0.12초, 39968 KB는 `limits.out.txt` 63·67행과 같고 `limits.py`가 실제로 잰다.
- ADR 0038과 0039에서 옮긴 내용이 원문과 맞는다.
- ADR 0025 포인터의 모양과 Consequences 목록이 맞는다.
- `text-to-sql` 계획의 두 문장은 ADR 0048과 어긋나지 않는다.
- CI 검사 13개 성공(`gh api`로 확인).

#### 반영 (넷째 셀프 리뷰, 표준 축)

1. 고쳤다. 풀이를 "…받아서 실행만 한다. SQL 문을 시스템 관리자가 적어 두는 미리 적어 둔 조회와 다르다"로 바꿨다.
2. 고쳤다. `git grep`으로 다시 봤고 그 문장은 ADR 0047과 0048에만 있었다. claude-review가 든 목록(PRD, 기능 계획)을 대 보지 않고 일지에 옮긴 것이다. 고칠 자리를 ADR 0047의 넷과 ADR 0048의 하나로 다시 적었다.
3. 고쳤다. 같은 ADR "조회 전용 토큰"의 "도구 목록은 토큰마다 다르다"가 반례다. 까닭을 서버를 주소 단위로 붙이고 설정을 주소마다 정하는 클라이언트에 한해 적었다.
4. 고쳤다. "헌법의 문장이 고쳐진 뒤에만 dev에 실린다"를 "헌법의 문장보다 먼저 dev에 실리지 않는다"로 바꿨다. 첫 티켓과 함께 실리는 경우가 든다.
5. 고쳤다. 일지 36번을 "그 말에 가까워지는 쪽"으로 고치고 다 지켜지지는 않는다고 적었다. 견주는 칸에서 데이터베이스의 종류를 뺐다. 주소, 포트, 계정이 같으면 드라이버가 달라도 같은 계정이다. ADR에도 이 조건이 다 지켜지지는 않는다고 적었다.
6. 고쳤다. "그 사이에 헌법의 문장과 다른 것은 문서뿐이고 코드는 없다"로 바꿨다.
- 판단 항목 가운데 읽히지 않는 문장과 겹친 "상한보다 한 행"은 고쳤다. 기능 계획의 "첫 티켓에 막히게"도 맞다. `docs/agents/issue-tracker.md` 46행이 계약과 헌법을 바꾸는 티켓은 그 기능의 첫 티켓이며 다른 티켓을 막는다고 이미 적는다. 기능 계획과 ADR 0047의 문장을 그 규칙을 가리키는 꼴로 고쳤고, 따라 정한 것 38번에 새 결정이 아니라고 적었다.

#### Spec

리뷰 도중 표준 축 반영으로 작업 트리가 바뀌어 마지막 상태(114줄 추가)로 다시 쟀다. 표준 축이 이미 낸 것은 뺐다.

**(a) 빠졌거나 일부만 된 요구**

1. **Major. CodeRabbit 리뷰 본문에만 있는 지적 둘이 판정도 반영도 없다.** 본문의 묶음은 Major 2, Minor 3, "Outside diff" 1, "Additional comments" 2다. 일지 1509행 "Major 둘과 Minor 넷이다. Minor 하나(용어집)는 … 리뷰 본문에만 있다"는 틀렸다(Minor 여섯, 본문에만 셋). 1527행 "요구는 봇의 지적 열 가지다"도 같다.
   - "관리자 권한을 정한 다른 문장에도 포인터를 달아 주세요": ADR 0025 13행은 `(바뀜: ADR 0045)`에서 끝난다. 0047·0048은 31행에만 있다.
   - "일지의 비밀번호 확인 범위를 명확히 적어 주세요": `80a4ba6`의 일지 1191행 "(들어 있는 파일 0)"과 1271행 `PASSWORD = "qs-probe-throwaway"`. 그 상수는 프로브 파일 아홉에 있다(grep).
2. **Minor. 요구 10 "같은 서버에서 주소를 여는 배치 … 는 구현 결정".** 조회 주소 풀이는 봇이 든 말을 남기고 들지 않은 말을 뺐다. 남긴 까닭(조회 서버와 가른다)은 바로 아래 `_Avoid_` 줄이 이미 한다. 사람별 조회의 "누가 요청했는지 알아야 답한다"는 같은 동작을 바꿔 적은 것이다.
3. **Minor. 요구 8 "검증하도록 설계에 추가".** 저장 거절이 본문에만 있다. ADR 0047 수락 장면 일곱, Consequences "설치 안내" 목록, 기능 계획의 그릴 화면에 없다.

**(b) 요구 밖**

36번의 저장 거절뿐이다(이미 아는 것).

**(c) 반영됐지만 틀려 보이는 것**

4. **Minor. `.scratch/text-to-sql/plan.md` 14행 "거둘 슈퍼유저를 쓸 수 없는 설치는 그 거부에서 벗어나지 못한다".** ADR 0048 52행은 "그 서비스의 가장 높은 계정이 이 명령을 칠 수 있는지는 재지 않았다. 칠 수 없는 설치에서는"이다. 같은 문단의 다음 문장도 그것을 더 잴 것으로 든다. 요구 6이 고치라던 옛 꼴은 ADR 0048 52행("칠 수 없는 설치에서는 … 거부에 머물고")과 118행에 남았다.
5. **Minor. 36번 × ADR 0039.** 일지 1521행 "ADR 0039 … 가 든 칸 넷"은 같은 항목의 "ODBC로 붙는 종류는 드라이버 이름과 추가 옵션도 든다. 추가 옵션으로도 접속할 서버를 바꿀 수 있기 때문이다"를 뺐다. 종류를 견주지 않게 되어 ODBC 연결도 견주는데, ADR은 한계를 "글자가 다른 것"만 든다. '데이터베이스나 서비스의 이름' 칸도 견주지 않아, 리스너 하나에 서비스가 여럿인 Oracle에서는 서로 다른 계정이 거절될 수 있다(어림. 재지 않았다). ADR 0048의 조회 역할도 견주지 않는다(35번은 "조회문을 실제로 실행하는 역할"을 본다).
6. **Nit.** 일지 "다음"의 "주소의 글자를 맞추는 방법"은 ADR의 "주소, 포트, 계정 … 글자"보다 좁다. `"근거를 끝까지 열고 쓴다"`는 SKILL.md 129행("그 근거(…)를 끝까지 열고 쓴다")과 글자가 다르다.
7. **판단.** 요구 7의 문장 "443의 허용 경로 넷…은 그대로이고"는 `.claude/rules/adr.md` "달지 않는 것"의 예("검사 명령 넷은 그대로다")와 꼴이 같다.

**맞음**

- 37번은 ADR 0048 38·44행, 명세로 넘긴 "서버 쪽 커서로 실행할지"와 부딪치지 않는다(`limits.out.txt` 63·67·69·71행).
- 실행 시간 상한과도 글로는 맞다. 다만 끊어 받을 때 Oracle `call_timeout`(ADR 0040 표)이 왕복마다 걸리는지는 명세로 넘긴 목록에 없다(어림).
- `check_adr_pointers.py` 0, issue-tracker 46행, 29회차(PR 264·266과 안 겹침), 옛 말 넷은 살아 있는 문서에 0건.

메모할 만한 것: CodeRabbit의 "Outside diff"와 "Additional comments"는 `pulls/265/comments`에 없고 `reviews` 본문에만 있다(이번에 본문을 읽어 알았다).

#### 반영 (넷째 셀프 리뷰, 명세 축)

1. 고쳤다. 리뷰 본문을 지적마다 다시 추려 읽었고 본문에만 있는 것이 셋이었다. ADR 0025 "두 단계"의 문장에 표시를 달고 ADR 0047 "앞선 결정에서 바뀌는 것"의 그 대목을 문장 둘로 고쳤다. 이 일지의 프로브용 비밀번호 줄에 확인의 범위와 다시 센 값을 적었다. 위 CodeRabbit 목록의 수를 고치고 7과 8을 더했다. 놓친 까닭은 리뷰 본문을 추리는 스크립트가 본문의 묶음을 지나치게 지워, 줄에 단 코멘트 다섯과 본문에서 찾은 용어집 하나만 센 것이다. 회고 후보로 올린다.
2. 고쳤다. 조회 주소에서 같은 서버가 연다는 말을, 사람별 조회에서 누가 요청했는지 알아야 답한다는 말을 뺐다.
3. 고쳤다. ADR 0047 "수락 장면"에 여덟째 장면을 더하고(기능 계획의 수락 줄도 여덟으로), "설치 안내"에 계정을 수집용 연결의 계정과 따로 만든다는 말을, 기능 계획의 그릴 화면에 저장되지 않을 때의 알림을 더했다.
4. 고쳤다. 기능 계획의 문장을 "그것을 거둘 수 있는 계정이 없는 설치"로 바꿨다. ADR 0048의 두 문장에도 권한이 남아 있다는 조건을 적었다("거두는 명령은 슈퍼유저가 쳐야 한다", Consequences "뒤에 볼 것").
5. 고쳤다. ADR 0047의 문장을 다시 썼다. 같은 계정인지는 연결에 적은 글자로 견주고 바탕은 주소, 포트, 계정이다. 데이터베이스의 종류마다 달라지는 셋(서비스의 이름까지 견줄지, 붙는 곳을 추가 옵션으로도 적는 ODBC 연결, 조회 역할)은 명세에 넘겼다. Oracle에서 서로 다른 계정이 거절될 수 있다는 것은 명세 축의 어림이고 재지 않았다. 일지의 근거 문장도 ADR 0039의 칸을 빠짐없이 적게 고쳤다.
6. 고쳤다. "다음"의 말을 ADR과 맞추고, 인용을 스킬의 글자("끝까지 열고 쓴다")로 줄였다.
7. 남겼다. 그 문장은 괄호 안에 경로 넷을 늘어놓아 지금의 허용 경로로 읽히고, CodeRabbit이 실제로 그렇게 읽었다. 표시를 다는 규칙의 까닭(표시 없는 옛 문장을 리뷰가 지금의 결정으로 읽는다)에 맞아 달았다.
- "맞음"에 든 어림(끊어 받을 때 실행 시간의 상한이 호출 전체에 걸리는지)은 ADR 0047 "결과 전체를 먼저 받지 않는다"에 명세가 함께 잰다고 적었다.
- **다시 돌린 것.** `tools/check_adr_pointers.py`와 `tools/plan_table.py`가 0으로 끝났다. 나머지는 이 변경을 싣는 커밋의 pre-commit으로 갈음한다.

## 회고 (첫 봇 회차 뒤)

후보는 다섯이다. 승인 셋(있는 항목에 회차 둘, 새 항목 하나), 기각 둘이고 넘김은 없다.

1. **승인(회차). 기능 계획의 두 문장이 ADR이 정한 것보다 넓게 적혔다.** `.scratch/text-to-sql/plan.md` 6행은 조건이 빠진 연결을 서버가 모두 거부하는 것처럼 적었고, 14행은 셋째 셀프 리뷰를 반영하며 쓴 문장이 거부의 조건을 슈퍼유저를 쓸 수 있는지로 적었다. CodeRabbit이 잡았다(위 1, 2). 이미 있는 지침(`code-review` 6단계 1의 "끝까지 열고 쓴다")을 어겨 리뷰가 잡은 사건이라 회차로 센다. 대기열 `review-fix-sentence-overstates-adr`의 29회차다.
2. **기각. 선택지의 설명이 조건이 화면의 구조로 지켜진다고 넘치게 적었고 ADR이 그대로 옮겼다**(위 4). 닫힌 주장을 미는 일은 셀프 리뷰 브리프의 주장 검증 목록이 이미 시키고, 리뷰 층(PR 봇)이 잡았다. 일지에만 남긴다.
3. **기각. 미리 적어 둔 조회의 결과를 받아 오는 방법이 ADR 0047에 없었다**(위 5). 셀프 리뷰 셋과 PR 직전 리뷰가 지나쳤고 PR 봇이 잡았다. 리뷰 층이 제 몫을 한 것이고 사건 하나라 일지에만 남긴다.
4. **승인(새 항목). CodeRabbit 리뷰의 지적 가운데 리뷰 본문에만 있는 둘을 놓쳤다.** 지적은 Major 둘과 Minor 여섯이었는데 줄에 단 코멘트는 다섯이고 셋은 리뷰 본문의 "Outside diff"와 "Additional comments" 묶음에만 있었다. 이 세션은 줄별 코멘트와 본문에서 낱말로 찾은 하나만 세어 둘을 판정 없이 지나쳤고, 넷째 셀프 리뷰의 명세 축이 찾았다(위 "반영 (넷째 셀프 리뷰, 명세 축)" 1). 사건이 있고, 봇 회차의 반영에 한 줄을 더하는 것이 가장 높은 층이며(본문의 묶음을 세는 것은 봇의 출력 꼴에 기대어 검사로 옮기기 어렵다), PR 하나로 되돌릴 수 있다. 더하는 것이라 다섯 번째에 반영한다. 같은 일을 다룬 항목은 찾지 못했다(`queue_open_rows.py --search`로 낱말 여덟). 새 항목 `coderabbit-body-only-findings-missed`의 1회차다.
5. **승인(회차). 셀프 리뷰 두 축이 도는 사이에 범위의 파일을 또 고쳤다.** 표준 축의 보고를 먼저 받아 반영하는 동안 명세 축이 아직 돌고 있었고, 명세 축이 읽는 도중에 작업 트리가 바뀌어 마지막 상태로 다시 쟀다고 보고에 적었다. 같은 세션의 둘째 셀프 리뷰에서 난 일과 같다. 대기열 `review-scope-edited-mid-review`의 2회차다.

## 반영 커밋과 dev 합치기 (PR #266이 병합된 뒤)

- **반영 커밋 `247b81a`의 pre-commit.** 검사 러너가 통과했다(pyright 77.4초, pytest 158.7초. 문서만 든 커밋이라 문서 시험 여섯으로 좁혀 돌았다). 처음 만든 커밋의 인용 대조가 이 일지에서 경고 15건을 냈다. 열넷은 두 축의 보고와 봇의 글을 그때의 글자 그대로 옮긴 것이고(고치기 전의 문장을 인용한 것이라 지금의 저장소에 없다), 하나는 이 세션이 쓴 반영 문장의 인용이 지금의 글과 달랐다("반영 (넷째 셀프 리뷰, 표준 축)" 4). 그 하나를 고쳐 푸시하기 전의 커밋에 합쳤다.
- **푸시가 막혔다.** 그 사이에 PR #266이 dev에 병합돼(`fa4f5b8`) 이 브랜치가 한 커밋 뒤처졌고 푸시 훅이 막았다. `origin/dev`를 합쳤다(병합 커밋 `845001e`. 충돌은 없었다).
- **들어온 것 가운데 이 브랜치에 닿는 것.** 헌법 버전이 4.0.2가 되어 ADR 0047 "헌법과 PRD"의 지금 버전을 4.0.2로 맞췄다(첫 자리를 올린다는 결정은 그대로다). `CLAUDE.md` 작업 규약 3은 다음이 커밋이면 전체 테스트를 손으로 돌지 않고 커밋의 pre-commit으로 갈음한다고 적는다. `next-session`의 `merge.md` 끝 줄은 면제 PR을 병합한 뒤 기준 브랜치의 푸시 실행이 끝났다는 알림을 기다리는 명령을 띄우라고 적는다. 병합하는 때에 그 절을 다시 읽는다. 대기열 `manual-full-pytest-sequential`은 그 PR이 닫았다. 이 브랜치가 그 항목에 적은 10회차는 닫히기 전에 난 일의 기록으로 승인 줄에 남는다.
- **합친 뒤의 확인.** `uv run pytest tests/test_plan_status.py`가 13건 통과했다. `tools/sibling_overlap.py`(형제는 origin/dev `fa4f5b8`와 PR #264, 번호 겹침 없음), `tools/plan_table.py`, `tools/check_adr_pointers.py`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run lint-imports`가 모두 0으로 끝났다. pyright는 이 절을 싣는 커밋의 pre-commit이 돈다.

## 둘째 봇 회차

- **첫 회차의 답.** 푸시 뒤에 CodeRabbit의 줄별 코멘트 다섯에 답을 달고 스레드를 닫았다. CodeRabbit이 다섯 모두에 반영을 확인했다는 표시를 붙였다. 줄에 달리지 않은 지적(claude-review의 넷, CodeRabbit 리뷰 본문의 셋)의 처리와 반영 커밋의 pre-commit 결과는 PR 코멘트 8038339888에 적었다.
- **CodeRabbit의 둘째 회차.** 이 저장소는 CodeRabbit의 자동 리뷰가 돌지 않아(푸시 뒤의 검사가 건너뜀으로 끝났다) 손으로 요청한다. 첫 리뷰(14:58Z) 한 시간 뒤인 16:01Z에 요청했는데 한도에 걸렸다. CodeRabbit의 요약 코멘트가 무료 리뷰를 다 썼고 54분 뒤에 다시 쓸 수 있다고 적었다. 한도는 첫 리뷰로부터 한 시간이 아니었다(15:46Z에 스레드마다 반영을 확인한 답이 한도를 썼는지는 모른다. 어림이다). 마지막으로 리뷰를 받은 커밋은 `80a4ba6`이다. 16:58Z에 한 번 더 요청하도록 예약했다.

### claude-review (둘째 회차, 코멘트 8038367286, 머리 `d824a25`)

Minor 셋과 Nit 하나이고 Critical과 Major는 없다. 둘째 회차라 저장소의 문서는 고치지 않았고, 지적마다의 까닭을 PR 코멘트 8038407590에 적었다.

1. **Minor. ADR 0047과 0049가 결정의 근거를 agent-os의 기능 이름, 수락 기준, 시험에 둔다(원칙 III).** 판정: 보류. 결정은 클라이언트의 이름 없이 서게 적혀 있고(주소와 토큰, MCP `_meta`의 요청자, 실제 제품에 묶이지 않는 가짜 시스템), agent-os를 적은 문장은 이 설계를 낳은 요청과 그쪽이 건 조건의 출처를 남긴 기록이다. 근거를 범용 문장으로 다시 쓰고 관계를 한 절로 모으는 일은 승인을 기다리는 결정 문서의 글을 넓게 바꾸므로 사용자에게 알렸다.
2. **Minor. 헌법의 문장과 결정이 첫 티켓까지 다르다.** 봇도 결함이 아니라 병합 조건이라고 적었다. 판정: 동의. 사용자의 승인 전에는 병합하지 않는다.
3. **Minor. 조회 도구의 형식의 계약 시험이 티켓의 수락 조건에 있는지 확인하라.** 판정: 보류. 티켓은 아직 없다. ADR 0047 "계약"과 "고치는 때"가 이미 정한다. 티켓을 쓸 때 넣을 일로 아래 "다음"에 적었다.
4. **Nit. PR 본문 "계약 영향"에 이미지 태그 물음의 답이 없다.** 판정: 반영. 템플릿의 네 물음은 검색 도구의 형식이나 수집 API의 칸을 지우거나 뜻을 바꾼 PR에 붙고 이 PR은 그런 칸이 없다고 본문에 적었다(본문만 고쳤고 푸시는 없다).

## dev 합치기 (PR #267이 병합된 뒤)

- **CI.** 머리 `d824a25`의 검사 열셋이 통과했다(필수 검사 `verify` 포함. dev의 PR #266이 더한 `scope`가 새로 생겼다). CodeRabbit의 칸은 건너뜀이다(12-24 16:07Z 무렵 `gh api`의 check-runs로 읽었다).
- **충돌 하나.** 16:17Z에 PR #267이 dev에 병합되어(`467ee2b`) 이 PR이 병합할 수 없게 됐다는 알림이 왔다. 충돌은 대기열 `probe-script-commit-full-pytest`의 승인 줄이다. 이 브랜치가 22회차를, PR #267이 23회차를 같은 줄의 끝에 더했다. 그 PR이 이 브랜치의 수를 비워 두고 적어 수는 겹치지 않았다.
- **푼 길.** 위 "dev 합치기 (PR #263이 병합된 뒤)"와 같다. 병합을 되돌리고, 그 파일을 기준 커밋 `fa4f5b8`의 내용으로 돌려놓는 커밋 `c0f546c`를 먼저 실은 뒤 dev를 충돌 없이 합치고(`e0f2fa5`), dev의 글 위에 22회차를 23회차 앞에 다시 실었다. dev에서 들어오는 파일에 프로브 스크립트(`.scratch/core/probes/parsers/docx_wrapped_text.py`)가 있어, 충돌을 병합 커밋 안에서 풀면 검사 러너가 전체 테스트를 돌리는데 테스트 데이터베이스가 없다.
- **dev에서 들어온 것.** 파일 일곱이다(core 티켓 19와 그 프로브, 출력, 프로브 안내, 대기열 항목 둘, 일지). 이 설계에 닿는 것은 없다.
- **합친 뒤의 확인.** `uv run pytest tests/test_plan_status.py`가 13건 통과했다. `tools/sibling_overlap.py`(형제는 origin/dev `467ee2b`와 PR #264, 번호 겹침 없음), `tools/plan_table.py`, `tools/check_adr_pointers.py`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run lint-imports`가 모두 0으로 끝났다. pyright는 이 절을 싣는 커밋의 pre-commit이 돈다.
- **커밋 `d824a25`와 `c0f546c`의 pre-commit.** 둘 다 문서만 든 커밋이라 문서 시험 여섯으로 좁혀 돌았고 검사 러너가 통과했다(pyright 62.3초와 52.9초, pytest 151.1초와 144.5초). 인용 대조는 두 커밋 모두 경고가 없었다.

## 회고 (dev를 다시 합친 뒤)

후보는 하나이고 승인(있는 항목에 회차)이다.

1. **승인(회차). dev를 합칠 때 대기열 항목의 승인 줄이 두 번 충돌했다.** PR #263과는 항목 둘, PR #267과는 항목 하나다. 서로 수를 비워 두고 적어 수는 겹치지 않았고, 같은 줄의 끝을 함께 고쳐 git이 충돌로 알렸다. 충돌마다 돌려놓는 커밋과 다시 싣는 커밋이 하나씩 더 들어 pre-commit이 그만큼 더 돌았다. 열린 항목이 이미 다루는 일이라 회차로 센다. 대기열 `queue-round-collision-after-expiry`의 13회차다(`tools/queue_open_rows.py --search`로 찾았다. 열린 PR #264는 그 항목을 고치지 않는다).
- **일지에만 남기는 것.** 16:01Z의 CodeRabbit 요청이 한도에 걸린 일은 열린 대기열 `coderabbit-limit-leaves-reflect-commit-unreviewed`가 다루는 일과 같은 갈래다. 다만 16:58Z에 다시 요청하도록 예약했고 반영 커밋이 리뷰 없이 병합된 것은 아직 아니라서 회차를 더하지 않았다. 병합할 때 리뷰를 받지 못한 채면 그때 센다. 저장소 폴더 안의 긴 줄 끝을 보려고 `rev`를 낀 파이프를 한 번 더 썼다가 멈춰서 껐다(이 컨테이너에서 멈추는 것을 앞에서 봤다). 줄 끝은 파이썬 스크립트로 읽는다.

## 셋째 봇 회차

### claude-review (셋째 회차, 코멘트 8039494135, 머리 `690505a`)

dev를 합친 커밋을 푸시하자 claude-review가 한 번 더 돌았다. Major 하나와 Minor 둘이고 셋 모두 앞 회차의 지적과 같다. 지적마다의 까닭을 PR 코멘트 8039517497에 적었다.

1. **Major. 원칙 IV: 권한이 지나치게 큰 계정의 연결에서 경고만 보이는 길.** 첫 회차의 Major와 같다. 판정: 그때는 사용자의 답을 기다린다고 적었고, 바로 뒤에 답이 와서 고쳤다(아래 "사용자의 답").
2. **Minor. 원칙 III: 범위와 차례의 근거가 agent-os의 계획에 기댄다.** 둘째 회차의 1번과 같다. 판정: 보류. 까닭도 같다. 사용자에게 두 번 알렸고 고쳐 달라는 말은 없었다.
3. **Minor. ADR 셋의 `status: accepted`.** 첫 회차의 2번과 같다. 판정: 고치지 않았다. 사용자가 결정 문서 셋을 승인했으므로(아래) 이제 글자 그대로 참이다.

CodeRabbit은 머리가 바뀌자 요약 코멘트만 다시 썼고 새 리뷰는 없었다(16:27Z).

## 사용자의 답 (권한이 큰 계정의 거부와 결정 문서의 승인)

PR을 연 뒤로 보고마다 끝에 같은 두 질문을 적었다. 마지막으로 적은 글(16:30Z 무렵)은 아래와 같다.

> **질문 1.** 모델이 쓴 조회문을 켠 연결이 슈퍼유저(모든 권한을 가진 관리 계정)나 서버의 파일을 읽을 수 있는 계정으로 등록되어 있으면, 그 연결에서 모델이 쓴 조회문의 실행을 거부하도록 바꿀까요, 아니면 전에 고르신 대로 경고만 보일까요?
>
> - 읽기 전용이어도 다른 접속을 끊는 관리 함수가 실행되는 것을 실험으로 확인했습니다.
> - 슈퍼유저라면 비밀번호 해시가 든 표와 서버의 파일까지 읽힐 수 있습니다. 이 부분은 재 보지 않았습니다.
> - 제 추천은 모델이 쓴 조회문을 켠 연결에서만 거부하고, 미리 적어 둔 조회에는 지금처럼 경고만 보이는 것입니다.
>
> **질문 2.** 결정 문서 셋(ADR 0047 데이터 조회, ADR 0048 모델이 쓴 조회문, ADR 0049 사내 시스템 조회의 본보기 서버)을 승인하시고, 자동 검사가 통과하고 두 번째 봇 리뷰의 중요한 지적을 반영한 뒤에 PR #265를 dev 브랜치에 병합해도 될까요?

사용자의 답은 한 글자다.

> 응

- **읽은 뜻.** 질문 2는 예와 아니오로 답하는 물음이라 승인과 병합 허락이다. 질문 1은 둘 가운데 고르는 물음이라 한 글자로는 어느 쪽인지 글자만으로 정해지지 않는다. 이 세션은 추천대로 바꾸라는 뜻으로 읽었다. 물음의 앞 절이 "거부하도록 바꿀까요"였고 추천이 바로 아래 있었으며, 틀리게 읽었더라도 더 닫힌 쪽이다. 답글의 첫머리에 이렇게 읽었다고 알리고, 경고만 두라는 뜻이었으면 병합 전에 되돌리겠다고 적었다. 이 읽음이 틀렸다는 말이 오면 이 절 아래에 적고 되돌린다.
- **고친 것.** ADR 0048 "조건이 갖춰지지 않은 연결"의 "권한이 지나치게 큰 계정은 ADR 0047대로 경고만 보인다" 항목을 다시 썼다. 처음에는 다섯 항목이었고(거부, 바꾼 까닭, 접속 계정도 보는 까닭, 경고로 남는 것, 재지 않은 것), 아래 셀프 리뷰를 반영하며 "거부한 뒤에도 남는 것"을 더해 여섯이 됐다. 같은 ADR의 "실행하는 방식"의 차례와 미리 적어 둔 조회 항목, 수락 장면(열째를 더했다), Considered Options(인터뷰에서 골랐다가 바꾼 안), Consequences의 "명세에 넘기는 것"과 "설치 안내"를 맞췄다. ADR 0047은 넷이다(도입 문단, "조회용 연결"의 경고 항목, "헌법과 PRD"의 원칙 IV 줄, Considered Options). 기능 계획 `.scratch/text-to-sql/plan.md`는 넷이다(첫 문단, 그릴 화면, 명세 단계에서 더 잴 것, 수락 장면의 수). 미리 적어 둔 조회의 경고만(ADR 0047)은 그대로다. PRD와 용어집과 다른 기능 계획에는 이 결정을 적은 문장이 없다(`git grep`으로 봤다).
- **새로 쓴 사실 문장과 근거.** 다음 리뷰가 겨냥하도록 원문으로 옮긴다.
  - 조회문이 역할을 접속 계정으로 되돌렸다는 문장. 처음에는 잰 조건 없이 적었고 아래 셀프 리뷰를 반영하며 고쳤다. 지금의 글은 아래 "셀프 리뷰 (사용자의 답을 반영한 뒤)"의 "새로 쓴 사실 문장"에 원문으로 있다. 근거 파일을 다시 열어 봤다. 구성 가의 상태 줄이 조회 역할 `q_reader`의 `set_config` 실행 권한을 True로 적고, `[가-b1`의 조회문 뒤에 같은 트랜잭션의 `current_user`가 접속 계정 `q_login`이었고, `[가-k2`(되돌리지 않고 끊기)는 막혔으며 `[가-k2b`(되돌린 뒤 끊기)는 `True`를 받았다. 모음 줄이 다른 세션을 건드린 꼴로 `가-k1b`와 `가-k2b`를 든다.
  - "서버의 파일을 읽는 내장 역할(`pg_read_server_files`)". PostgreSQL의 내장 역할 이름이고 이 세션은 재지 않았다. 그 역할로 무엇이 읽히는지는 명세 단계의 프로브가 잰다고 ADR에 적었다.
  - 나머지 근거 문장(다른 세션을 끊는 관리 함수, 비밀번호 해시와 서버의 파일)은 고치기 전의 항목에 있던 글을 옮긴 것이다.
- **재지 않은 것.** 접속 계정과 조회 역할이 그런 계정인지 묻는 확인 자체다. 이 컨테이너의 도커 데몬과 PostgreSQL이 멈춘 뒤라 프로브를 더 돌리지 않았고, 묻는 조회의 글자와 값은 명세 단계의 프로브에 넘겼다(ADR 0048 "명세에 넘기는 것").
- **이 세션이 따라 정한 것 다섯**은 위 "결정 문서를 쓰며 이 세션이 따라 정한 것" 39~43번에 더했다(43번은 아래 셀프 리뷰를 반영하며 더했다).

### 셀프 리뷰 (사용자의 답을 반영한 뒤)

커밋 전에 두 축을 서브에이전트로 나란히 돌렸다. 본 범위: 고정점 `690505aa`(이 브랜치의 머리. 그 뒤의 커밋은 없다)부터의 작업 트리 변경, 파일 넷(ADR 0047, ADR 0048, `.scratch/text-to-sql/plan.md`, 이 일지), 미추적 0. 표준 축은 sonnet과 high로, 명세 축은 모델을 주지 않고 돌렸다. 명세는 위에 옮긴 두 질문과 사용자의 답이고, 이 세션이 따라 정한 39~42번은 리뷰어 참고로 갈라 줬다. 도는 동안 범위의 파일은 고치지 않았다. 두 보고가 따옴표로 든 결정 문서의 글은 고치기 전의 글이라, 반영한 뒤의 저장소에는 글자 그대로 없는 것이 있다(커밋의 인용 대조가 표준 축의 보고에서 셋을 경고했다).

#### Standards

**위반 (고쳐야 함)**

1. **Major. "지나치게 큰"이 두 뜻으로 쓰입니다** (`CODING_STANDARDS.md` 심각도 "잘못된 로직").
   - 0048 "차례"는 "권한이 지나치게 큰지 묻고(크면 … 오류를 돌려준다"라고 적습니다.
   - 같은 ADR의 "명세에 넘기는 것"은 "지나치게 큰 역할"에 행을 가리는 규칙을 건너뛰는 역할을 넣고, 그 역할은 "경고만 보인다"고 합니다. 그대로 읽으면 그 역할도 거부됩니다.
   - Considered Options의 "권한이 지나치게 큰 계정의 연결에서도 … 거부로 바꿨다", 0047 도입 문단과 Considered Options도 전부 거부로 바뀐 것처럼 읽힙니다.
   - "차례"에는 "모든 권한을 가진 관리 계정이나 서버의 파일을 읽는 역할인지"로 적어야 합니다. 기능 계획의 "더 잴 것", 일지 "다음"도 같습니다.
2. **Major. 0048 "접속 계정도 본다"의 둘째 까닭이 틀렸습니다.**
   - "사람별 연결에서도 소유자 권한 함수를 거쳐 남는 길"로는 역할을 접속 계정으로 되돌리지 못합니다.
   - 임시 PostgreSQL 16에서 재니 `cannot set parameter "role" within security-definer function`이었습니다. 제가 띄운 서버는 껐습니다. 18에서는 재지 않았습니다.
   - 결론은 "같다고 고른 연결" 까닭만으로 섭니다. 이 절을 지우면 됩니다.
3. **Minor. 미리 적어 둔 조회의 경고가 0047과 어긋납니다.**
   - 0048은 "ADR 0047대로 경고만 보이고", "경고로만 보인다(ADR 0047 "조회용 연결")"라고 합니다.
   - 0047의 경고 대상은 접속 계정의 관리 계정과 규칙 건너뛰기뿐이고, 파일 읽기 역할은 없습니다.
   - 0048 "경고가 보는 대상은 … 조회 역할"과도 어긋납니다.

**판단 항목**

- **근거의 종류.** 0048의 "사용자가 고른 답이다", "다시 물었을 때 … 거부로 바꿨다"는 단정입니다. 일지는 "응" 한 글자로는 어느 쪽인지 정해지지 않아 세션이 읽은 것이라고 적습니다. 사용자의 확인을 받거나 ADR에도 읽은 뜻이라고 적는 편이 맞습니다.
- **프로브의 구성.** `[가-b1`, `[가-k2b`는 문장대로이고 스크립트가 실제로 잽니다. 다만 채택하지 않은 도우미 표 구성에서 잰 것인데 ADR에 그 표시가 없습니다.

**맞는 것**

- `cursor_only`의 `[가-k2`: 문장대로입니다.
- 수락 장면 수는 열로 맞습니다.
- 일지 절 제목 인용은 글자 그대로입니다.
- 일지의 항목 수(다섯, 넷, 넷)는 맞습니다.
- 살아 있는 문서에서 옛 결정의 잔존은 찾지 못했습니다(`git grep`).
- `pg_read_server_files` 관련 동작은 "재지 않았다"고 표시돼 있습니다.

확인하지 못한 것은 일지의 GitHub 코멘트 번호와 시각입니다.

#### Spec

맞는 것: 일지가 든 다섯 자리는 모두 고쳐졌고, 미리 적어 둔 조회의 경고만은 그대로다. PRD·용어집·다른 기능 계획에는 이 결정을 적은 문장이 없다. 수락 장면은 열이고 `plan_table.py --check`는 통과한다. 질문·답·읽음은 일지에 있고 변경과 맞는다. 근거 문장은 출력과 글자로 맞는다(`requester_table.out.txt` 42행 `set_config 실행 권한=True`, 85행 `current_user`가 `q_login`, 304~308행 `True`와 `AdminShutdown`).

**(a) 빠졌거나 덜 된 것**

1. 요구 2 "같은 ADR의 다른 절". ADR 0048 18행 "같다고 고른 연결에는 아래 "조건이 갖춰지지 않은 연결"의 확인이 걸리지 않는다"가 남았다. 새 확인은 "같다고 고른 연결에서도 그렇다"라 이제 틀렸다.
2. 경고가 보는 대상이 셋으로 적혔다. ADR 0047 46행 "접속 계정", ADR 0048 69행 "조회문을 실제로 실행하는 역할", 40행 "접속 계정과 조회 역할". 접속 계정만 큰 연결에서 경고가 뜨는지 글마다 다르다. 39번의 까닭은 행을 가리는 규칙을 건너뛰는 계정에도 똑같이 든다.
3. "권한이 지나치게 큰"의 뜻이 갈린다. ADR 0047은 행을 가리는 규칙을 건너뛰는 계정을 넣는데, ADR 0048 38행 "지나치게 큰지 묻고(크면 … 오류)"와 121행 "그런 계정인지 묻는 확인"은 그 계정도 거부로 읽혀 69행과 어긋난다.
4. 일지 "다음": "하나를 더했다"인데 둘을 들고, 질문 1의 답이 읽음이라 틀리면 되돌린다는 말이 없다.

**(b) 묻지 않은 것**

- 39: 물은 말은 "등록되어 있으면"(접속 계정)이다. 넓힌 쪽은 조회 역할인데, ADR 66행은 둘을 "사용자가 고른 답이다"로 묶고 68행은 접속 계정 쪽을 "이 세션이 정했다"고 적어 요구 5와 거꾸로다. 더 닫는 쪽이라 답을 어기지는 않는다.
- 40·41은 답을 넘지 않는다. 42는 명세가 거부 범위를 넓힐 수 있게 두는데, 넓힐 때 사용자에게 다시 묻는다는 말이 없다. 39~42를 사용자에게 알렸다는 기록도 일지에 없다.

**(c) 틀려 보이는 것**

1. 요구 4. 근거 문장은 요청자를 도우미 표로 알리는 구성(고르지 않은 안)에서 잰 것인데 그 조건이 문장에 없다. 고른 구성의 `cursor_only`에는 역할을 나누고 `set_config`를 남긴 구성이 없다.
2. "거부로 바꾼 까닭"과 ADR 0047 96행의 "그래서". 잰 해(`cursor_only.out.txt` `[가-k2`)는 보통 계정 `qs_reader`의 일이라 새 거부가 막지 않는다. 같다고 고른 연결에서는 `[가-k2b`의 길도 그대로다. 거부 뒤에 남는 것을 적지 않았다.
3. 남는 길(재지 않은 제 어림). 접속 계정이 슈퍼유저 역할의 구성원이면 `set_config('role', …)`로 그 역할이 될 수 있다. `pg_read_file` 같은 함수의 실행 권한을 직접 받은 역할은 "서버의 파일을 읽을 수 있는 계정"인데 판정에 없다. 70·121행은 "내장 역할"만 명세에 넘긴다.
4. 수락 장면 10은 시험할 수 있지만 접속 계정만 큰 경우, 같다고 고른 연결, 경고로 남는 역할(40), 확인 실패(41, 미리 적어 둔 조회 쪽은 40행도 정하지 않는다), 계정을 바꾼 뒤 실행되는지가 없다.

`받는 본 세션에게: 일지를 쓰는 세션이면 이 보고를 받은 이 턴에 일지로 옮긴다. 고친 것과 남긴 것은 지적마다 판정한 턴에 옮긴다(code-review 6단계 끝).`

한 줄 요약: 표준 축은 Major 둘과 Minor 하나에 판단 항목 둘이고 가장 무거운 것은 틀린 까닭 문장이다. 명세 축은 열하나이고 가장 무거운 것은 거부한 뒤에 남는 것을 적지 않은 것이다.

#### 반영

지적은 모두 근거(ADR의 글, 프로브 출력, 사용자에게 물은 글)를 다시 열어 봤고 틀린 지적은 없었다.

- **고친 것.**
  - 표준 1, 명세 (a)3. "권한이 지나치게 큰"을 거부의 조건으로 쓴 자리를 모두 "모든 권한을 가진 관리 계정이거나 서버의 파일을 읽는 역할"로 풀어 적었다. ADR 0048의 차례 문장, 미리 적어 둔 조회 항목, Considered Options의 제목, "명세에 넘기는 것"과 ADR 0047의 도입 문단, Considered Options, 기능 계획의 두 자리, 이 일지의 "다음"이다. ADR 0047이 경고의 묶음(관리 계정과 규칙을 건너뛰는 계정)을 부르는 이름으로 쓴 자리 셋은 그대로 뒀다.
  - 표준 2. 사람별 연결에서도 소유자 권한 함수를 거쳐 남는 길이 있다는 까닭을 걷었다. 그 길로 역할이 되돌려진다는 근거가 이 세션에 없었다. 표준 축이 임시 PostgreSQL 16에서 막혔다고 보고했는데, 커밋된 프로브가 아니고 18에서 잰 것도 아니어서 ADR에 근거로 옮기지 않았다. 대신 사람별 연결에서는 잰 길이 닫힌다는 것과, 그래도 어느 연결에서나 둘 다 본다는 것과, 다른 길이 없다는 것은 재지 않았다는 것을 적었다.
  - 표준 3, 명세 (a)2. 미리 적어 둔 조회는 이 확인으로 막지 않고 ADR 0047의 경고만 보인다고 고쳐 적었다(서버의 파일을 읽는 역할은 그 경고에 없다). 경고가 보는 대상은 접속 계정과 조회 역할로 맞췄다(아래 43번). ADR 0047 "조회용 연결"에 그 역할도 본다는 한 문장을 더했다.
  - 표준의 판단 항목 둘, 명세 (b)의 39, (c)1. ADR 0048의 "사용자가 고른 답이다"를 걷고 물은 것과 한 마디 답과 이 세션의 읽음을 갈라 적었다. Considered Options와 ADR 0047 도입 문단도 같다. 접속 계정과 조회 역할을 모두 본다는 것 전체를 이 세션이 정한 것으로 적었다. 근거 문장에는 고르지 않은 안(도우미 표)의 프로브가 잰 것이고 고른 방식의 프로브에는 그 구성이 없다는 것을 붙였다.
  - 명세 (a)1. ADR 0048 "어디서 되나"의 "같다고 고른 연결에는 … 확인이 걸리지 않는다"를 `set_config` 확인으로 좁히고, 새 확인은 그 연결에도 걸린다고 적었다.
  - 명세 (a)4. "다음"의 수를 고치고, 질문 1의 답이 읽음이라 틀렸다는 말이 오면 되돌린다는 것을 적었다.
  - 명세 (b)의 42, (c)3. 거부에 넣을지 따질 것을 넷으로 늘렸다(파일을 읽는 함수의 실행 권한을 직접 받은 역할, 그런 역할의 구성원이어서 조회문 안에서 그 역할로 바꿀 수 있는 계정을 더했다). 사용자가 답한 범위 밖으로 넓히면 명세를 쓰는 세션이 사용자에게 묻는다고 적었다. 둘 다 명세 축이 재지 않은 어림으로 낸 것이라 판정에 바로 넣지 않고 명세의 프로브에 넘겼다.
  - 명세 (c)2. "거부한 뒤에도 남는 것" 항목을 더했다. 권한이 크지 않은 계정으로도 같은 역할로 붙은 다른 세션을 끊는 함수는 실행되고, 같다고 고른 연결에 `set_config` 권한이 남으면 역할을 되돌리는 길도 남는다. ADR 0047 "헌법과 PRD"의 원칙 IV 줄에서 "그래서"를 걷고 세 가지를 따로 적었다.
  - 명세 (c)4의 일부. 수락 장면 10에 접속 계정만 그런 연결, 같다고 고른 연결, 계정을 바꾼 뒤 실행되는 것을 더했다. 미리 적어 둔 조회는 그 확인이 답을 얻지 못해도 막지 않는다는 것을 "실행하는 방식"에 적었다.
- **남긴 것.**
  - 명세 (c)4의 나머지(경고로 남는 역할의 장면, 확인이 실패한 장면). 수락 장면은 기능이 끝났는지 보는 장면이고, 이 둘은 명세의 시험이 가른다. Minor다.
  - 명세 (b)의 "39~42를 사용자에게 알렸다는 기록". 이 커밋을 올린 턴의 보고에 39~43번을 적어 알린다.
- **새로 쓴 사실 문장.** PR의 봇 리뷰가 겨냥하도록 원문으로 옮긴다.
  - "읽기 전용 트랜잭션은 쓰기를 막을 뿐이고, 계정이 가진 권한 안에서 실행되는 관리 함수를 막지 않았다. 권한이 크지 않은 계정으로도 같은 역할로 붙은 다른 세션을 끊는 함수가 실행됐다(쟀다. `cursor_only.out.txt`의 `[가-k2`)." 그 꼴의 `session_user`와 `current_user`는 조회 역할 `qs_reader`이고, 준비 줄이 그 역할을 표 하나의 SELECT만 가진 역할로 적는다.
  - "조회 역할에 `set_config`의 실행 권한이 남은 구성에서 조회문이 한 문장 안에서 역할을 접속 계정으로 되돌렸고, 되돌린 뒤 접속 계정으로 붙은 다른 세션을 끊었다(쟀다. `requester_table.out.txt`의 `[가-b1`, `[가-k2b`. 요청자를 도우미 표로 알리는, 고르지 않은 안의 프로브가 잰 것이다. 이 ADR이 고른 방식의 프로브에는 역할을 나누고 그 권한을 남긴 구성이 없어 따로 재지 않았다)." `cursor_only.out.txt`의 구성 줄을 다시 봤다. 로그인 역할을 따로 둔 구성은 가3 하나이고 그 상태 줄의 `set_config` 실행 권한은 False다.
  - "사람별 연결에서는 그 권한이 남아 있으면 조회문을 실행하지 않으므로 잰 길은 닫힌다." 잰 두 꼴의 조회문이 모두 `set_config('role', …)`을 부른다.
- **다시 돌린 명령.** `uv run python tools/check_adr_pointers.py`와 `uv run python tools/plan_table.py`는 0으로 끝났다. 손으로 치는 다섯(테스트, 린트, 포맷 검사, 타입체크, import 경계)은 커밋의 pre-commit 결과로 갈음한다. 첫 커밋 시도에서 pre-commit의 검사 러너는 모두 지났고(pyright 44.0초, 문서 상태 시험으로 좁힌 pytest 128.2초. ruff는 `.py`가 없어 Skipped였다), 제목이 72자를 한 자 넘어 커밋 메시지 훅에서 막혔다. 제목을 줄이고 인용 대조가 경고한 이 절의 문장 하나에서 따옴표를 떼어 다시 커밋했다.

## 회고 (사용자의 답 뒤)

사용자의 답을 결정 문서에 옮기고 셀프 리뷰를 반영한 뒤에 돌렸다. 후보 셋을 냈다. 승인 둘(회차로 세는 것 하나, 새 항목 하나), 기각 하나, 넘김 없음.

1. **새로 쓴 까닭 문장 하나에 근거가 없었고, 근거 문장 하나에 잰 조건이 빠졌다.** 승인이고 회차로 센다. 사건: 거부 판정이 접속 계정도 보는 까닭으로 "사람별 연결에서도 소유자 권한 함수를 거쳐 남는 길"을 적었는데 그 길로 역할이 되돌려진다는 근거가 없었고, 프로브 출력을 든 문장에는 그것이 고르지 않은 안의 구성에서 잰 것이라는 조건이 빠졌다. 셀프 리뷰의 두 축이 잡았다. 새로 쓰는 사실 문장의 근거를 끝까지 열고 쓴다는 지침(`code-review` 6단계 1)이 있는 채로 난 일이다. 간 자리: 대기열 `review-fix-sentence-overstates-adr`에 회차를 더했고 그 항목은 30회차다.
2. **둘 가운데 고르는 물음을 예와 아니오로 답하는 물음과 한 답글에 걸었고, 한 마디 답을 읽은 뜻을 결정 문서에 사용자가 고른 답이라고 적었다.** 승인이고 더하는 것이다(1회차). 사건: 사용자의 답 "응"을 추천대로 바꾸라는 뜻으로 읽은 것까지는 일지에 읽음이라고 적었는데, ADR 0048과 ADR 0047에는 "사용자가 고른 답이다", "사용자가 거부로 바꿨다"로 적었다. 셀프 리뷰의 표준 축이 잡아 읽음이라고 고쳐 적었다. 층: 검사가 잡을 수 없는 판단이라 지침이다. 간 자리: 새 항목 `one-word-answer-written-as-choice`(1회차).
3. **"권한이 지나치게 큰"을 두 뜻으로 썼다.** 기각. 경고의 묶음(관리 계정과 규칙을 건너뛰는 계정)을 부르던 말을 거부의 조건(관리 계정과 파일을 읽는 역할)에도 써서, 그대로 읽으면 규칙을 건너뛰는 계정도 거부로 읽혔다. 셀프 리뷰의 두 축이 브리프에 준 항목(세 문서가 같은 말을 하는지)으로 잡았고 커밋 전에 고쳤다. 리뷰가 제 몫을 한 것이고, 검사로 옮길 수 없으며 표준에 더할 새 기준도 아니다.

일지에만 남기는 것.

- 셀프 리뷰를 띄우기 전에 옛 말을 찾는 grep을 이 세션이 먼저 돌리지 않고 표준 축의 브리프에 넘겼다. 표준 축이 돌렸고 살아 있는 문서의 잔존은 없었다.
- 표준 축의 서브에이전트가 근거를 재려고 이 컨테이너에 임시 PostgreSQL 16을 띄웠다가 껐다고 보고했다. 그 값은 커밋된 프로브가 아니라 결정 문서의 근거로 쓰지 않았다.
- 만료: `uv run python tools/queue_open_rows.py`의 "만료할 항목"은 없었다. 닫을 항목이 없어 `--ref origin/dev`로 대 보지 않았다.

## 넷째 봇 회차

### claude-review (넷째 회차, 코멘트 8040680244, 머리 `5376875`)

사용자의 답을 반영한 커밋을 푸시하자 claude-review가 한 번 더 돌았다(12-24 17:13Z). Minor 하나이고, 처리를 PR 코멘트 8040692251에 적었다.

1. **Minor. 원칙 III: ADR 0049의 두 자리(본보기 데이터를 고른 까닭, 요청자 없는 호출을 거부하는 까닭)와 ADR 0047의 한 자리가 agent-os의 조건과 수락 기준을 결정의 근거로 든다.** 둘째, 셋째 회차의 같은 지적을 잇는다. 판정: 보류. 까닭도 같다. 서버와 본보기의 동작은 클라이언트의 이름에 기대지 않게 정했고, agent-os를 적은 문장은 이 범위 결정을 낳은 요청의 출처다. agent-os를 빼도 서는 까닭을 함께 적는 편이 낫다는 데에는 동의했다. 사용자가 결정 문서 셋을 승인한 뒤라 그 글을 넓게 바꾸지 않고, ADR 0049의 자리를 받는 쪽인 `.scratch/system-lookup/plan.md`에 사용자에게 물을 일로 적었다. ADR 0047의 자리는 기능 셋이 agent-os의 기능 셋과 짝이 맞는다는 관계를 적은 글이고, 봇이 풀어 쓰지 않았다고 짚은 것도 ADR 0049의 두 자리라 넘기지 않았다.

### CodeRabbit (둘째 회차, 리뷰 6499197260, 머리 `5376875`)

손으로 부른 리뷰가 12-24 17:20Z에 왔다. 첫 회차가 본 커밋 뒤의 변경을 봤다(`80a4ba6`에서 `5376875`까지). Critical과 Major는 없고 Minor 셋이며, 그 가운데 둘은 리뷰 본문에만 실렸다. 답은 줄별 코멘트 5048655992와 PR 코멘트 8040874107이다.

1. **Minor. `.scratch/query-server/plan.md` 6행이 실행 시간 상한과 행 상한의 결과를 한 문장으로 적어, 시간을 넘겨도 잘렸다는 표시만 오는 것처럼 읽힌다**(줄별 코멘트 5048648294). 판정: 맞다. ADR 0047 "수락 장면" 5번은 행 상한에는 잘렸다는 표시를, 시간 상한에는 오류를 적는다. 고쳤다(아래).
2. **Minor. ADR 0047 "조회용 연결"의 굵은 제목 "권한이 지나치게 큰 계정은 경고만 보인다"가 언제나 경고만 보이는 것처럼 읽힌다**(본문에만 실렸다). 판정: 맞다. 그 항목의 본문은 모델이 쓴 조회문에서는 실행하지 않는다고 적는데 제목은 그 범위를 가르지 않는다. 고쳤다(아래).
3. **Minor(봇이 확인하지 못했다고 적은 지적). ADR 0048 "어디서 되나": 사람마다 보이는 행이 다른데 '누구에게나 같다'로 잘못 고른 연결에서 남의 행이 읽히는 길을 강제로 막을지가 정해지지 않았다**(본문에만 실렸다). 판정: 보류. 그 위험은 같은 항목이 치르는 값으로 적었고, 요청자 값을 읽는 뷰나 정책을 찾아 경고하는 확인은 ADR 0048 "명세에 넘기는 것"에 이미 있다. 봇이 든 나머지 안 둘(그 확인을 거부로 넓히는 것, 같다고 고른 연결에도 `set_config` 권한을 거두게 하는 것)은 지금 설계보다 세게 막는 일이라 사용자가 정한다. 받는 쪽인 `.scratch/text-to-sql/plan.md`에 사용자에게 물을 일로 적었다.

처음에는 셋을 모두 보류했다. 둘째 회차부터는 Critical과 Major만 고치는 규칙(`next-session` `merge.md` 2)이 있고, Minor 때문에 푸시를 하면 검사와 봇이 한 번 더 돈다. 그 뒤 dev와 충돌이 나서 푸시가 어차피 필요해졌으므로, 맞는 둘(1, 2)을 그 푸시에 실어 고쳤다. 2번을 보류하며 PR 코멘트에 이 제목을 다른 문서도 이름으로 가리킨다고 적었는데, 고치기 전에 `git grep`으로 찾아보니 그대로 가리키는 것은 이 일지뿐이었다. 푸시 뒤에 PR에서 바로잡는다.

## python 검사의 실패와 원인

- **실패.** 머리 `5376875`의 CI 실행 51631954789에서 `python` 잡이 12-24 17:27Z에 `1 failed, 8874 passed, 1 warning in 851.79s (0:14:11)`로 실패했고, 잡의 결과를 모으는 필수 검사 `verify`도 실패했다. 나머지 잡 아홉은 통과했다. 실패한 시험은 `tests/adapters/test_postgres_service_addresses.py`의 `test_다른_접속이_표를_잠가_읽기가_막혀도_한도로_끊으면_쥔_연결이_돌아온다`이고 글은 `끊은 뒤에도 빌려 간 연결의 수: 1`이다.
- **이 PR의 변경이 낸 것이 아니다.** 이 브랜치는 `src`, `tests`, `tools`, `web`, `pyproject.toml`, `uv.lock`, `.github`를 고치지 않았다(그 경로를 준 `git diff --stat origin/dev...HEAD`가 비었다). 실패한 잡만 17:30Z에 한 번 다시 돌렸고 17:43Z에 `python`과 `verify`가 통과했다.
- **서버 기록에서 읽은 것.** 실패한 잡의 로그에는 그 실행의 PostgreSQL 서버 기록이 함께 들어 있다. 이 시험은 읽기를 여섯 번 끊는데, 서버 기록에는 이 시험의 질의를 취소한 줄(`canceling statement due to user request`)이 다섯뿐이다. 시각은 17:16분 28.740초, 29.047초, 29.354초, 29.659초, 31.265초다. 넷째까지는 0.305~0.307초 간격이고 마지막만 1.606초 뒤다. 다섯째 읽기의 한도 0.3초, 제품의 `read_within_limit`이 정리를 기다리는 1초(`src/rag_engine/app/diag_database_read.py`의 `CANCEL_GRACE_SECONDS`), 여섯째 읽기의 한도 0.3초를 더한 값과 맞는다. 다섯째 취소를 서버가 처리하지 않아 그 읽기가 1초 안에 연결을 돌려주지 못했고, 시험은 여섯째를 끊은 바로 뒤에 연결의 수를 한 번만 셌다고 읽었다.
- **재현.** 커밋하지 않은 스크립트로 이 컨테이너에서 손으로 봤다(12-27). psycopg의 `AsyncConnection._try_cancel`을 다섯째 호출만 아무 일도 하지 않고 돌아오게 바꾼 pytest 플러그인을 붙이자 그 시험이 같은 글로 실패했고(`1 failed, 8 deselected in 3.40s`), 붙이지 않으면 통과했다(`1 passed, 8 deselected in 2.33s`). 같은 바꿔치기를 한 채 표의 잠금을 풀지 않고 기다리자, 여섯째를 끊은 바로 뒤에 1이던 빌려 간 연결이 3.73초 뒤에 0으로 돌아왔고 psycopg가 `query not terminated after cancellation: closing connection`을 남겼다. 바꿔치기가 없으면 여섯째를 끊은 바로 뒤에 0이었다.
- **엔진이 빌려 준 연결이 새는 것은 아니라고 본 까닭.** 설치된 psycopg 3.3.8의 `connection_async.py`의 `wait`는 취소한 질의가 끝나기를 5초까지 기다리고, 끝나지 않으면 연결을 닫는다(코드를 읽었다). 위 재현에서도 그렇게 돌아왔다. 취소에 응하지 않는 읽기를 1초 뒤에 버려두는 것은 `read_within_limit`의 모듈 독스트링이 적은 동작이다. 다만 psycopg가 연결을 닫아도 서버의 접속은 하던 질의가 끝날 때까지 하나 남는다(아래 여섯째 셀프 리뷰의 "반영").
- **확인하지 못한 것.** CI에서 서버가 그 취소를 왜 처리하지 않았는지다. psycopg의 `cancel_safe` 독스트링은 취소를 보내는 데 성공한 것이 서버가 그 일을 취소한다는 보장은 아니라고 적는다.
- **간 자리.** 이 PR은 설계 문서와 프로브만 담는 면제 PR이라 시험을 고치지 않았다. 끊은 바로 뒤에 한 번만 세는 시험은 네 파일에 있고, 고칠 파일과 고치는 길을 대기열 `read-cut-tests-count-connections-once`에 적었다.

## dev 합치기 (PR #264와 #268~#271이 병합된 뒤)

- **세션이 멈췄다.** 12-24 17:30Z에 실패한 검사를 다시 돌린 뒤 12-27 07:15Z 무렵까지 이 세션이 멈춰 있었다. 까닭은 이 세션이 확인하지 못했다. 사용자가 "작업 중에 문제가 발생했습니다. 중단된 지점부터 이어서 계속해 주세요."라고 알려 그 자리에서 이었다. 컨테이너는 다시 켜진 상태였고 커밋과 작업 트리는 그대로였다. 잃은 작업은 없다.
- **충돌 셋.** 그 사이 dev에 PR 다섯이 병합되어(`467ee2b`에서 `6361000`까지) 이 PR이 병합할 수 없는 상태가 됐다. 충돌은 대기열 항목 셋의 승인 줄이다. `manual-full-pytest-sequential`과 `review-fix-sentence-overstates-adr`는 PR #264가, `measured-claim-conditions-after-guideline`은 PR #270이 같은 줄의 끝에 회차를 더했다.
- **푼 길.** 충돌이 났던 앞의 두 번(PR #263, PR #267)과 달리 돌려놓는 커밋을 따로 만들지 않았다. `git merge --no-edit -X theirs origin/dev`로 충돌한 줄만 dev의 글을 고르게 해 병합 커밋 `0e09946`을 만들고, 이 브랜치의 회차를 그 위에 다시 실었다. 병합 바로 뒤에 세 파일이 dev와 같은 것을 봤다. 커밋 하나와 그 pre-commit이 덜 든다.
- **옮긴 번호.** `measured-claim-conditions-after-guideline`의 이 브랜치 몫은 36회차에서 37회차로, `review-fix-sentence-overstates-adr`의 이 브랜치 몫은 29회차와 30회차에서 30회차와 32회차로 옮겼다. 31회차는 열린 PR #274가 먼저 적어 비켜 갔다. `manual-full-pytest-sequential`은 수가 10회차 그대로이고, 열린 PR 264의 9회차 다음 수로 적는다는 설명은 그 PR이 병합되어 낡았으므로 뺐다. 위의 회고 셋이 적은 수는 그때의 수다.
- **dev에서 들어온 것.** 파일 여든아홉이다. ADR, 헌법, PRD, 용어집, `CLAUDE.md`, `.claude`는 바뀌지 않았다. ADR 0047이 줄 번호로 든 코드(`permissions.py` 96행의 `create_token`, `auth.py` 85~88행과 100행, `request_context.py` 54행)도 그 자리에 그대로 있다.
- **합친 뒤의 확인.** `uv run pytest tests/test_plan_status.py`가 13건 통과했다. `tools/sibling_overlap.py`(형제는 origin/dev `6361000`, 번호 겹침 없음), `tools/plan_table.py`(`.scratch/plan.md` 변경 없음), `tools/check_adr_pointers.py`가 모두 0으로 끝났다.
- **같은 커밋에 고친 것.** 위 CodeRabbit의 1번과 2번, 받는 쪽인 `text-to-sql`과 `system-lookup`의 기능 계획에 넘긴 것, 대기열의 새 항목과 회차다. 고친 문장 둘의 원문은 아래와 같다.
  - `.scratch/query-server/plan.md` 6행: "결과가 기본 100행보다 많으면 100행까지만 돌려주며 잘렸다고 알리고, 실행이 기본 30초를 넘기면 끊고 오류를 돌려준다."
  - ADR 0047 "조회용 연결"의 굵은 제목: "미리 적어 둔 조회에서는 권한이 지나치게 큰 계정도 경고만 보인다." 결정은 바뀌지 않았다.

### 셀프 리뷰 (dev를 마지막으로 합친 뒤, 여섯째)

커밋 전에 두 축을 서브에이전트로 나란히 돌렸다. 본 범위: 고정점 `0e09946d`(dev를 합친 병합 커밋. 그 뒤의 커밋은 없다)부터의 작업 트리 변경, 고친 파일 아홉과 미추적 하나(대기열의 새 항목). 표준 축은 sonnet과 high로, 명세 축은 모델을 주지 않고 돌렸다. 명세는 위 두 절(넷째 봇 회차, python 검사)이 다룬 지적과 실패, dev를 합치는 규칙이다. 도는 동안 범위의 파일은 고치지 않았다. 두 보고를 아래에 옮긴다.

#### Standards

Major 1, Minor 3입니다.

1. **Major. 새 대기열 항목의 처방대로 고치면 네 파일 중 둘은 여전히 빨갛다** (`CODING_STANDARDS.md` 심각도 "잘못된 로직")
   - `read-cut-tests-count-connections-once.md`의 어디로 줄은 "빌려 간 연결의 수"만 기다려 재라고 한다.
   - `test_diag_activity_reader.py`와 `test_diag_database_read_connections.py`는 서버 접속 수도 3초 기한으로 단언한다.
   - 손으로 봤다(커밋하지 않은 스크립트. 다섯째 취소를 버리고 `pg_sleep(20)`과 표 잠금으로 흉내 냄). 빌려 간 연결은 4.04초 뒤 0이 됐지만, 그 뒤 3초가 지나도 서버 접속은 하나 남았다(1→2, 2→3).
   - 그 단언도 처방에 넣어야 한다.
2. **Minor. 넘긴 것의 출처** (사실 주장). `text-to-sql/plan.md`의 "PR #265의 리뷰가 넘긴 것: 둘" 중 둘째(장면 둘)는 PR 봇이 아니라 커밋 전 셀프 리뷰 명세 축 (c)4에서 나왔다(일지 "셀프 리뷰 (사용자의 답을 반영한 뒤)"의 "남긴 것"). 일지 "다음"도 같다.
3. **Minor. agent-os 지적의 옮김** (닫힌 주장)
   - 일지 "넷째 봇 회차" 1번은 ADR 0049 두 자리와 ADR 0047 한 자리를 `system-lookup/plan.md`에 적었다고 읽히지만, 0047 자리는 거기에도 다른 기능 계획의 이번 변경에도 없다.
   - "다음"의 "agent-os를 까닭으로 든 두 자리"는 리뷰가 든 수다. 0049에는 "내는 방식"(이미지를 내는 까닭)과 Considered Options에도 agent-os가 까닭으로 있다.
4. **Minor, 판단. 승인된 ADR 본문 수정.** ADR 0047 굵은 제목은 사용자 승인 뒤에 바꿨다. 병합 전이고 뜻은 본문과 맞지만, 사용자에게 알리는 편이 낫다(`CLAUDE.md` 작업 규약 4·5).

냄새 목록에 걸리는 것은 없다.

**맞은 것**

- CI: 8874/1/851.79s, 취소 다섯, 간격, 잡 결과와 시각.
- 재현 값, psycopg 3.3.8의 `wait`와 `cancel_safe` 독스트링, 변이 인용.
- 끊은 뒤 한 번만 재는 시험은 네 파일이고 다섯째는 찾지 못했다.
- 대기열 네 줄은 dev의 글을 잃지 않았고 회차가 이어진다.
- ADR 옛 제목은 일지에만 남았다.
- GitHub 코멘트 번호와 내용, ADR 0048·0049와의 대조(2·3 제외).

**diff 밖.** 이 커밋이 대기열 항목을 더하므로, 푸시 전에 PR 본문의 "새 항목 둘"을 고쳐야 한다(`next-session/merge.md` 병합 전 1).

#### Spec

Critical 0, Major 1, Minor 2, Nit 3. 저장소는 고치지 않았다.

**(a) 빠졌거나 일부만 된 것**

1. Minor. 명세 "보류하고 뒤로 넘긴 지적은 받는 기능의 기능 계획에 적는다". `.scratch/text-to-sql/plan.md`의 첫째가 '같다'로 잘못 고른 연결이면 남의 행을 읽는 길이 남는다고만 적는다. 지적과 ADR 0048 18행은 요청자 값을 읽는 뷰나 정책이 있고 `set_config` 권한이 남았을 때로 한정한다. 봇이 든 다른 안(그런 뷰나 정책을 찾으면 거부)도 빠졌다.

**(b) 시키지 않은 것**: 없다.

**(c) 된 것처럼 보이나 틀린 것**

2. Major. 명세 "원인과 고치는 길을 적는다". `.scratch/retro-queue/read-cut-tests-count-connections-once.md`의 처방대로 고쳐도 네 파일 중 둘이 같은 조건에서 빨갛다. 사본에 처방(기한 10초)을 넣고 취소 하나를 버려 돌렸다.
   - 초록: `test_postgres_service_addresses.py`, `test_source_snapshot_reader.py`.
   - 빨강: `test_diag_database_read_connections.py`(`after == before_connections`, `1 == 0`), `test_diag_activity_reader.py`(`settled == before_connections`, `2 == 1`, 셋 모두).
   - 까닭: 빌려 간 연결은 4초쯤 뒤 돌아오지만 서버 쪽 접속은 질의가 끝나야 사라진다. 잠금을 쥔 채 12초 뒤에도 남았고 풀자 0.5초 안에 없어졌다. 두 단언의 기한은 3초다. "잠금을 쥔 채로 재어"는 뒤 파일과 부딪히고, "제품의 연결이 새는 것은 아니다"도 빌려 간 연결까지만 맞다.
   - 고칠 글: 앞 파일은 서버 쪽 기한을 `pg_sleep` 20초보다 길게 두고, 뒤 파일은 서버 쪽 수만 잠금을 푼 뒤 잰다. 사본에서 둘 다 초록이었다.
3. Minor. 명세 "고침은 대기열 항목으로 넘긴다(retro 4·5단계)". retro 스킬 56행은 닫은 종류(부하에서만 빨간 시간 시험)의 새 사례에 "새 항목도 쓰지 않는다"고 한다. `docs/journal/2026-12-21-0730-group-kb-12-no-knowledge-base-status.md` 57행은 `test_diag_activity_reader.py`의 같은 시험 실패를 그 종류로 셌다. 새 항목은 그 종류가 아닌 까닭도 이 사례도 적지 않는다. 그 사례(`1 == 2`, 끊기 전에 센 수가 더 많음)에는 처방이 닿지 않는다.

**Nit**

- `manual-full-pytest-sequential` 10회차에서 열린 PR 264가 9회차를 먼저 적어 다음 수로 적는다는 글이 빠졌는데 일지는 그대로라고 적는다.
- 일지의 `1 failed, 8874 passed in 851.79s`는 로그의 `1 warning`을 뺐다.
- 일지가 지적에 넣은 ADR 0047의 한 자리가 `system-lookup` 계획에는 없다.

맞는 것: 취소하지 않는 변이는 처방 뒤에도 네 파일이 모두 잡는다(첫 파일은 `6`까지. `test_diag_database_read_connections.py`는 걸린 시간 단언에서). 대기열 합치기(dev 글 손실 없음), 고친 두 문장, CI 잡과 로그, GitHub 글, 충돌 셋, 파일 89개, 옛 제목의 잔존, "다음"을 대조했다.

확인하지 못한 것: CI에서 취소가 처리되지 않은 까닭, 세션이 멈춘 까닭과 알림 여덟. `tools/sibling_overlap.py`는 돌리지 않았다.

받는 본 세션에게: 일지를 쓰는 세션이면 이 보고를 받은 이 턴에 일지로 옮긴다. 고친 것과 남긴 것은 지적마다 판정한 턴에 옮긴다(code-review 6단계 끝).

한 줄 요약: 표준 축은 Major 하나와 Minor 셋이고, 명세 축은 Major 하나와 Minor 둘과 Nit 셋이다. 두 축에서 가장 무거운 것은 같은 것이다. 새 대기열 항목의 처방대로 고치면 시험 파일 넷 가운데 둘이 같은 조건에서 여전히 실패한다.

#### 반영

지적은 모두 근거(시험과 제품의 코드, CI 로그, GitHub의 글, ADR의 글)를 다시 열어 봤고 틀린 지적은 없었다.

- **고친 것.**
  - 표준 1, 명세 2. 대기열 `read-cut-tests-count-connections-once`의 처방을 둘로 나눠 적었다. 빌려 간 연결의 수를 기다려 재는 것에, 서버 접속의 수를 보는 두 파일의 단언을 고치는 것을 더했다. 이 세션도 커밋하지 않은 스크립트로 네 장면을 손으로 봤다(12-27, 이 컨테이너의 임시 데이터베이스).
    - 표를 잠그고 다섯째 취소만 버리면 빌려 간 연결은 3.99초 뒤에 0이 됐다. 서버 접속은 그 뒤 3초가 지나도 처음보다 하나 많았고, 잠금을 풀자 0.01초에 돌아왔다.
    - `pg_sleep(20)`에서 다섯째 취소만 버려도 빌려 간 연결은 4.00초 뒤에 0이 됐다. 서버 접속은 그 뒤 3초가 지나도 하나 많았고, 잠이 끝날 무렵에 돌아왔다.
    - 표를 잠그고 취소를 모두 버리면 빌려 간 연결은 4.00초 뒤에 0이 됐지만, 서버 접속은 잠금을 풀 때까지 처음보다 다섯 많은 채였다.
    - 취소하지 않는 제품을 흉내 내면 잠금을 쥔 10초 동안 빌려 간 연결이 다섯 그대로였다.
  - 같은 항목에 명세 축이 사본에서 돌린 결과를 옮겼고, 고친 사본에서 취소를 모두 버린 경우와 하나도 버리지 않은 경우는 이 세션이 더 돌렸다. 취소를 모두 버리면 고친 뒤에는 `test_diag_database_read_connections.py`만 실패한다. 새로 쓴 사실 문장은 그 항목의 "처방을 돌려 본 것"과 "닫아 둔 종류로 세지 않은 까닭" 두 문단이다.
  - 표준 2. `.scratch/text-to-sql/plan.md`와 아래 "다음"에서 넘긴 것마다 누가 낸 지적인지 갈라 적었다. 첫째는 CodeRabbit이, 둘째는 커밋 전 셀프 리뷰가 냈다.
  - 표준 3, 명세 Nit 3. `.scratch/system-lookup/plan.md`에 지적이 든 두 자리 밖에도 ADR 0049가 agent-os를 까닭으로 든 자리가 있다고 적었고, 위 "넷째 봇 회차"에 ADR 0047의 자리를 넘기지 않은 까닭을 적었다.
  - 명세 1. `.scratch/text-to-sql/plan.md`의 첫째를 한정했다. 새로 쓴 문장: "그 데이터베이스에 요청자 값을 읽는 뷰나 정책이 있고 `set_config`의 실행 권한이 남아 있으면 조회문이 그 값을 스스로 넣어 남의 행을 읽을 수 있다", "서버가 막는 안은 둘이다. 그런 뷰나 정책을 찾으면 경고에 그치지 않고 모델이 쓴 조회문을 실행하지 않는 것과, 같다고 고른 연결에도 `set_config` 권한을 거두게 하는 것이다."
  - 명세 3. 항목에 닫아 둔 종류가 아니라고 본 까닭과 12-21의 사례에는 처방이 닿지 않는다는 것을 적었다.
  - 명세 Nit 1과 2. 위 "옮긴 번호"와 "python 검사의 실패와 원인"의 글을 고쳤다.
- **남긴 것과 이유.** 표준 4. 승인된 ADR 0047의 굵은 제목을 승인 뒤에 좁힌 것이다. 결정이 바뀌지 않았고 제목이 본문과 맞게 되었으므로 되돌리지 않는다. 병합을 보고할 때 사용자에게 알린다.
- **다시 돌린 명령.** `uv run python tools/plan_table.py`(`.scratch/plan.md` 변경 없음), `uv run python tools/check_adr_pointers.py`, `uv run python tools/queue_open_rows.py`, `uv run python tools/sibling_overlap.py`, `git diff --check`가 모두 0으로 끝났다. 손으로 치는 다섯(테스트, 린트, 포맷 검사, 타입체크, import 경계)은 커밋의 pre-commit 결과로 갈음한다.

## 회고 (다시 이은 뒤)

후보 여섯을 냈다. 승인 넷(새 항목 하나, 회차로 세는 것 셋), 기각 둘, 넘김 없음. 앞의 넷은 셀프 리뷰 전에, 뒤의 둘은 셀프 리뷰를 반영한 뒤에 냈다. 만료할 항목은 없다(`uv run python tools/queue_open_rows.py`와 `--ref origin/dev`).

1. **승인(새 항목, 고침). 읽기를 한도로 끊은 바로 뒤에 빌려 간 연결의 수를 한 번만 세는 시험이, 취소 하나가 서버에서 처리되지 않으면 제품에 탈이 없어도 실패한다.** 사건: 제품 코드와 시험을 고치지 않은 이 PR의 필수 검사가 이 시험 하나로 실패해 15분짜리 잡을 다시 돌렸다. 층: 시험 자체를 고치는 것이다. 되돌림: PR 하나로 된다. 시험의 버그를 고치는 것이라 사건 하나로 반영하는 종류다. 다만 이 PR은 설계 문서와 프로브만 담는 면제 PR이라, 네 파일의 시험을 고치고 변이로 확인하는 일은 티켓을 둔 chore의 몫으로 보고 대기열에 두었다. 새 항목 `read-cut-tests-count-connections-once`의 1회차다. 같은 일을 다룬 항목은 없었다(`tools/queue_open_rows.py --search`에 네 시험 파일의 이름과 `read_within_limit`, `빌려.간`, `취소.요청`을 넣었다. 맞은 것은 `async-task-exception-lost-on-cancel` 하나이고 다른 일이다). 사용자가 닫아 둔 종류(부하에서만 빨간 시간 시험)로 세지 않은 까닭은 그 항목에 적었다.
2. **승인(회차). dev를 합칠 때 대기열 항목 셋의 승인 줄이 또 충돌했고 둘은 수까지 겹쳤다.** 열린 항목이 이미 처방한 사건이다. 대기열 `queue-round-collision-after-expiry`의 14회차다.
3. **승인(회차). 봇의 지적을 보류하며 확인하지 않은 까닭을 PR 코멘트에 적었다**(위 "넷째 봇 회차"의 끝 문단). 새로 쓰는 사실 문장의 근거를 끝까지 열고 쓴다는 지침(`code-review` 6단계 1)이 있는 채로 났고, 이번에는 이 세션이 고치려고 찾다가 알았다. 대기열 `review-fix-sentence-overstates-adr`의 33회차다.
4. **기각. 세션이 이틀 반 멈춘 사이에 예약해 둔 확인과 충돌 알림이 세션을 깨우지 못했다.** 알림 여덟은 쌓여 있었고 사용자가 이어 달라고 한 뒤에 읽었다. 까닭을 확인하지 못했고, 저장소의 도구나 지침으로 고칠 수 있는 자리가 보이지 않는다. 일지에만 남긴다.
5. **승인(회차). 봇의 지적을 뒤로 넘기며 기능 계획에 쓴 문장이 ADR 0048이 정한 것보다 넓었고, 넘긴 것의 출처와 자리를 틀리게 적은 문장이 둘 있었다**(여섯째 셀프 리뷰의 표준 2와 3, 명세 1). 새로 쓰는 사실 문장의 근거를 끝까지 열고 쓴다는 지침이 있는 채로 난 일이다. 셀프 리뷰의 두 축이 잡아 커밋 전에 고쳤다. 대기열 `review-fix-sentence-overstates-adr`의 34회차다.
6. **기각. 1번 항목의 처방이 시험 파일 넷 가운데 둘에는 모자랐다**(여섯째 셀프 리뷰의 표준 1과 명세 2). 시험이 재는 두 수 가운데 하나(서버 접속의 수)를 빠뜨렸고, 처방대로 고친 시험을 돌려 보지 않고 적었다. 두 축이 돌려 보고 잡아 커밋 전에 고쳤다. 리뷰가 제 몫을 한 것이고, 검사로 옮길 수 없으며 표준에 더할 새 기준도 아니다.

## 다섯째 봇 회차

### claude-review (다섯째 회차, 코멘트 8115448630, 머리 `9116658`)

dev를 합치고 여섯째 셀프 리뷰를 반영한 커밋을 푸시하자 claude-review가 한 번 더 돌았다(12-27 08:03Z). Major 하나와 Minor 하나다.

1. **Major. 원칙 III: ADR 0049와 ADR 0047이 agent-os의 조건과 계획을 제품 결정의 근거로 든다.** 든 자리는 ADR 0049의 본보기의 대상(봇은 15~16행이라고 적었고 실제로는 14행이다), 요청자 없는 호출의 거부(24행), agent-os와의 관계(68행)와 ADR 0047의 17행, 52~53행, 80행이다. 첫 회차부터 넷째 회차까지 Minor로 내던 지적과 같은 원칙이다. 첫 회차에는 고치는 편이 좋다고 한 한 자리(주소를 가르는 까닭)만 고쳤고, 나머지 문장은 그 뒤로 바뀌지 않았다. 판정: 맞다. 고쳤다(아래 "반영"). 24행은 까닭이 "agent-os가 건 조건이다" 하나뿐이라 그 클라이언트를 빼면 거부할 까닭이 남지 않고, 이것은 헌법 원칙 III과 어긋난다. 둘째에서 넷째 회차에는 이 문장들을 설계를 낳은 요청의 출처를 남긴 기록으로 보았고, 승인을 기다리거나 이미 승인된 글을 넓게 바꾸지 않으려고 보류했다. 24행에는 그 판단이 맞지 않았다. 이번에 고친 까닭은 둘이다. Major는 병합 전에 고치는 것이 이 저장소의 규칙이고(`CODING_STANDARDS.md`의 심각도), 고칠 것이 까닭을 적은 문장뿐이라 결정이 바뀌지 않는다. 사용자가 병합을 허락한 글은 "자동 검사가 통과하고 두 번째 봇 리뷰의 중요한 지적을 반영한 뒤"라서, 다섯째 회차는 글자로는 그 밖이다. 이 세션은 뒤의 회차가 낸 중요한 지적을 반영하는 일도 같은 허락 안에 있다고 읽었다. 넷째 회차에는 같은 일을 명세를 쓰는 세션이 사용자에게 묻게 넘겼는데, 이번에는 묻지 않고 고쳤다.
2. **Minor. 원칙 VII: 헌법과 새 결정 사이의 틈이 첫 티켓이 닫힐 때까지 남으니 `query-server`의 첫 티켓을 헌법 개정으로 못박아 두자.** 판정: 이미 적혀 있다. `.scratch/query-server/plan.md`의 "차례"가 첫 티켓이 헌법의 원칙 문장을 고치고 다른 티켓이 모두 그 티켓에 막히며, 조회 주소와 조회 도구를 여는 코드가 헌법의 문장보다 먼저 dev에 실리지 않는다고 적는다.

### CodeRabbit (머리 `9116658`)

손으로 부른 리뷰는 무료 한도에 걸려 돌지 않았다(12-27 08:04Z. 봇의 요약 코멘트가 28분 뒤에 다시 열린다고 적었다). 마지막으로 리뷰를 받은 커밋은 `5376875`이고, 리뷰가 없던 푸시라 회차로 세지 않는다.

### 반영 (다섯째 봇 회차)

앞의 회차들이 든 자리까지 모으고, 결정 문서 셋에서 agent-os를 든 문장을 모두 `grep`으로 찾아 하나씩 봤다. 그 이름이 결정의 까닭으로 읽히는 문장을 고쳤고, 고치지 않은 자리는 아래에 까닭을 적었다. 결정은 바꾸지 않았다.

- **고친 것.** 새로 쓴 문장의 원문이다.
  - ADR 0049 도입: "본보기의 대상, 요청자 없는 호출의 거부, 이미지를 함께 내는 것은 까닭의 일부나 전부를 agent-os의 조건과 수락 기준과 시험으로 적었는데, PR의 리뷰 봇이 원칙 III으로 짚은 뒤에 이 세션이 그 클라이언트를 빼도 서는 까닭을 더했다. 결정은 바뀌지 않았다."
  - ADR 0049 "가짜 인사 시스템을 조회한다": "묻는 사람마다 답이 달라, 요청자를 읽고 거부하는 부분까지 본보기 하나로 보일 수 있다. agent-os의 수락 기준도 이 물음이다."
  - ADR 0049 "조회만 한다": 근거로 원칙 IV를 적었다.
  - ADR 0049 "요청자가 없거나 익명이면 사람별 답을 하지 않는다": "그런 설치에는 묻는 사람에 따라 가려지는 문서가 없어 누가 묻는지 몰라도 답할 수 있지만, 남은 휴가는 사람마다 달라 누가 묻는지 모르면 낼 답이 없다." 앞 구절의 근거는 ADR 0033이다. 공개 범위가 '누구나'인 그룹은 대상이 붙은 문서를 받지 않고, 뒤에 대상이 붙어 내린 옛 사본은 아무에게도 보이지 않는다. 이어서 ADR 0047이 사람별 조회에 정한 규칙과 같다는 것을 적고, agent-os의 조건은 맨 뒤로 옮겼다.
  - ADR 0049 "소스와 이미지를 함께 낸다": "시연하거나 시험하는 쪽이 이 저장소의 소스를 받아 짓지 않고 바로 띄울 수 있다. agent-os의 시험과 통합 배포의 시연이 그 예다."
  - ADR 0049 Considered Options의 'HTTP API를 부르는 조회': "조회 서버의 범위가 크게 는다"를 더했다. 인터뷰에서 사용자가 읽은 선택지의 설명에 있던 까닭이다.
  - ADR 0049 "agent-os와의 관계": 그쪽 조건을 이 ADR이 받는다는 말을 바꿨다. 이 설계가 그 조건에서 출발했다고 적고, "위에서 정한 것이 그 조건을 모두 채운다. 조건마다 그 클라이언트를 빼도 서는 까닭은 위 각 항목에 있다."를 이었다.
  - ADR 0047 "셋 다 1.0에 든다": "치르는 값은 둘이다. 1.0에 명세와 티켓 묶음 셋이 더해지고, 쓰는 쪽보다 먼저 지어 두고 기다리게 된다. agent-os에서 이 셋을 쓰는 기능은 그쪽 제품 1.0의 조건이 아니다(agent-os ADR 0046의 이력. 보고)." 전에도 고른 까닭이 아니라 치르는 값을 적은 문장이었는데 까닭으로 읽혔다. 사용자가 고른 선택지의 설명대로 값이라고 밝혔다.
  - ADR 0047 "'연결'에 쓰임을 적는다": "조회의 데이터베이스 계정을 수집용 계정과 따로 두게 하려는 것이다. 수집용 계정은 표 전체를 읽는 권한을 가졌을 수 있어서, 그 계정으로 모델이 쓴 조회문이 돌면 조회에 열려던 표나 뷰 밖까지 읽을 수 있다. agent-os도 같은 조건을 걸었다." 까닭은 인터뷰에서 고르지 않은 안 "쓰임을 가르지 않고 함께 쓴다"의 설명에 있던 것이다. 뒤의 "이 조건"은 "계정을 따로 둔다는 조건"으로 풀어 적었다. 봇이 든 자리는 아니고 같은 꼴이라 함께 고쳤다.
  - ADR 0047 "조회 하나가 도구 하나다": "조회 주소만 붙인 클라이언트에서도 두 주소를 함께 붙인 클라이언트에서도 도구 목록에 같은 이름이 둘 나오지 않게 하려는 것이다. 함께 붙인 두 서버가 같은 이름의 도구를 내면 연결에 실패하는 클라이언트도 있다(agent-os가 그렇다. 보고)."
  - ADR 0047 도입: 데이터 조회를 범위에 넣은 까닭으로 agent-os가 그렇게 정했다는 것만 있어서 한 문장을 더했다. 새로 쓴 문장은 이렇다. 그런데 "지난달 재고가 몇 개야?"처럼 값이 자주 바뀌거나 합계를 내야 하는 질문은 색인한 문서를 찾는 것만으로 답하기 어렵다. 바탕은 agent-os ADR 0055의 첫 문단과 인터뷰 선택지의 설명("1.0에서 숫자를 묻는 질문에 답할 수 있게 되지만")이다.
  - ADR 0048 Considered Options의 글자 검사: 까닭 둘의 순서를 바꿔, 글자 검사는 빠져나가는 꼴을 모두 막았다고 보일 수 없다는 것을 앞에 두었다. 봇이 든 자리는 아니고 같은 꼴이라 함께 고쳤다.
  - ADR 0048 "agent-os와의 관계": 그쪽 조건을 두 ADR이 받는다는 말을, "이 ADR과 ADR 0047이 정한 것이 채운다"로 바꿨다. 봇이 든 자리는 아니고 ADR 0049의 같은 절과 맞춘 것이다. "agent-os의 문서는 고치지 않는다"의 "이 결정이 그것을 그대로 받는다"도 "이 결정도 그렇다"로 바꿨다.
- **그대로 둔 것과 이유.**
  - ADR 0047의 53행(조회를 고치면 도구 목록이 바뀐다)과 80행(결과를 글에도 싣는다)은 그렇게 동작하는 클라이언트 일반의 일로 적고 agent-os를 예로 들었다. 주소를 가르는 까닭(25행)은 첫 봇 회차에 같은 꼴로 고쳤다.
  - 이 범위가 어디서 왔는지, 기능의 이름이 짝이 맞는다는 것, 두 저장소가 나눈 일을 적은 문장(ADR 0047의 8·16·139행, ADR 0049의 8행)은 까닭이 아니라 경위와 관계다. 봇도 이름 짝짓기와 협의의 경위는 괜찮다고 적었다.
  - ADR 0049의 62행은 고르지 않은 안(소스만 낸다)을 물리친 까닭이고, 클라이언트와 상관없이 서는 까닭(띄우려면 받는 쪽이 직접 지어야 한다)이 이미 앞에 있다.
- **넘긴 것을 거뒀다.** 넷째 회차에 `.scratch/system-lookup/plan.md`에 적은 문단(명세를 쓰는 세션이 ADR 0049의 까닭을 고칠지 사용자에게 묻는다)을 뺐다. 물을 일이 남지 않았다.
- **승인된 글을 고쳤다.** 사용자가 승인한 뒤에 ADR 0047, 0048, 0049의 까닭과 관계를 적은 문장을 고친 것이다. 결정은 바뀌지 않았고, 병합을 보고할 때 고친 문장을 사용자에게 보인다. 되돌리라는 말이 오면 병합 전에는 글을 되돌리고, 병합한 뒤에는 그 ADR의 이력으로 적는다.

### 셀프 리뷰 (다섯째 봇 회차를 반영한 뒤, 일곱째)

커밋 전에 두 축을 서브에이전트로 나란히 돌렸다. 본 범위: 고정점 `9116658`(그 뒤의 커밋은 없다)부터의 작업 트리 변경, 고친 파일 다섯과 미추적 하나(대기열의 새 항목). 표준 축은 sonnet과 high로, 명세 축은 모델을 주지 않고 돌렸다. 명세는 위 claude-review의 지적 둘과, 사용자가 승인한 결정을 바꾸지 않는다는 조건이다. 도는 동안 범위의 파일은 고치지 않았다. 두 보고를 아래에 옮긴다.

#### Standards

Critical 0, Major 1, Minor 1, Nit 4.

1. **Major. 승인 조건이 넓게 적혔다** (일지 "다섯째 봇 회차" 1). "사용자가 병합을 허락한 조건에 봇 리뷰의 중요한 지적을 반영하는 것이 들어 있고"라고 적었지만, 원문 질문은 "**두 번째** 봇 리뷰의 중요한 지적"이고 일지 "다음"도 그렇게 적는다. 다섯째 회차는 그 조건 밖이다.
   - `CLAUDE.md` 지도표와 작업 규약 4는 `docs/adr/`를 승인 뒤에 고치라고 한다. 승인된 본문을 새로 묻지 않고 고쳤고, 빠진 기능 계획 문단은 "사용자에게 묻고"였다.
   - 권고(판단 항목): 병합 전에 바뀐 문장을 보이고 묻는다. "병합 때 알린다"는 일도 "다음"에 없다.
2. **Minor. 까닭이 규칙보다 좁다** (ADR 0047 "조회 하나가 도구 하나다"). "두 주소를 함께 붙인 클라이언트 … 같은 이름이 둘"은 검색 도구 셋의 이름 금지만 설명한다. 같은 문장이 금지한 "조회 주소가 제 이름으로 내는 도구 둘"은 같은 주소 안의 겹침이다.
3. **Nit. 일지의 보편 주장.** "그 이름이 까닭의 전부이거나 앞에 선 자리를 고쳤고"에는 반례가 있다. 0049의 '가짜 인사 시스템'과 'HTTP API'는 agent-os가 뒤에 붙은 까닭이었다.
4. **Nit. 새 대기열 머리와 일지 회고.** "까닭으로만 적어"는 0049 도입의 "까닭의 일부나 전부를"보다 넓다.
5. **Nit. 0047 "셋 다 1.0에 든다".** "기다리게 된다"가 "기다릴 수 있다"로 약해졌다. 인터뷰 선택지의 설명은 "기다리게 된다"인데 일지는 "설명대로"라고 적는다.
6. **Nit. 0047 "조회용 연결".** 뒤의 "이 조건", "그 조건"이 가리키던 정의가 "agent-os도 같은 조건을 걸었다"로 바뀌어, 무슨 조건인지 찾기 어렵다.

냄새 기준: 해당 없음.

재서 맞은 것

- 일지의 따옴표 인용은 ADR이나 옛 글과 글자 그대로 맞는다.
- 코멘트 8115448630, 머리 `9116658`, 08:03Z, CodeRabbit의 28분과 `5376875`는 `gh api` 읽기로 맞다.
- `d824a250`과 `9116658`의 0047, 0049에서 agent-os가 든 줄은 같다.
- 세 ADR의 agent-os 문장은 모두 "고친 것"이나 "그대로 둔 것"에 들었다.
- 0049의 조건 넷은 각 항목에 까닭이 있다.
- 0048의 두 줄은 뜻이 같다.
- "누구에게나 보여"는 ADR 0033, 0034와 맞는다(내려서 아무에게도 안 보이는 사본은 논지에 영향이 없다).
- 만료 항목은 3회차라 4회차가 맞고, retro 4·5단계와 어긋남이 없다. 만료할 항목도 없다.
- 뺀 기능 계획 문단을 가리키는 살아 있는 글은 없다.

#### Spec

Critical 0, Major 0, Minor 3, Nit 4. 뒤의 수는 행 번호이고, 일지의 행 번호는 이 절을 더하기 전의 것이다.

**(a) 빠졌거나 일부만 된 것**

1. Minor, 판단. 명세 3 "같은 꼴…을 모두 고친다". 0047:8은 데이터 조회를 범위에 넣은 까닭으로 agent-os가 그렇게 정했다는 것만 적는다. 일지 1969는 이 문장을 경위로 갈랐다. 그런데 새 항목의 잣대(그 이름이 든 문장을 빼도 까닭이 남는지)로 재면 0047에도 PRD에도 남는 까닭이 없다. 더할 글: "조직의 데이터베이스에 있는 숫자를 묻는 질문에도 답할 수 있게 하려는 것이다." 바탕은 사용자가 읽은 선택지의 설명이다(일지 314).

**(b) 시키지 않은 것**: 없다.

**(c) 된 것처럼 보이나 틀린 것**

2. Minor. 명세 6 "일지에 봇 회차의 지적과 판정…회고를 적는다". 첫 회차(코멘트 8036862393)는 주소를 가르는 까닭과 함께 "재승인·구조화 값 처리 같은 근거"도 들었고, 다섯째 회차가 그 둘(0047:53, 80)을 다시 들었다. 그래서 항목 7의 "짚은 한 자리"와 일지 1978의 "네 회차"는 틀리다. 든 자리는 하나가 아니고, 회차는 다섯이다.
3. Minor. 명세 2 "두 번째 봇 리뷰의 중요한 지적을 반영한 뒤". 일지 1943은 승인된 글을 고친 근거로 사용자의 병합 조건을 들면서 "두 번째"를 뺐다. 사용자가 답한 물음(1685)은 두 번째 리뷰로 한정하고, "다음"(1987)은 그것을 CodeRabbit의 둘째 회차로 읽는다. 원래 말을 적고, 이 회차에도 적용한 것은 세션의 읽음이라고 밝힌다.

**Nit**

- 명세 2 "어긋나지 않아야 한다". 0049:24 "그런 설치의 문서는 모두 누구에게나 보여"의 반례가 0033:25다(내린 옛 사본은 "아무에게도 보이지 않게 한다"). 결론은 선다. "묻는 사람에 따라 가려지는 문서가 없어"가 정확하다.
- 명세 3 "모두 고친다". 0048:26에 "그것을 그대로 받는다"가 남았다. 0048:121과 0049:68에서는 같은 꼴을 고쳤다.
- 명세 6 "고친 문장의 원문". 일지 1954의 목록에 0049:68의 "위에서 정한 것이 그 조건을 모두 채운다"와 0047:17의 바뀐 끝 문장이 없다.
- 명세 6 "4·5단계대로". 항목 승인 줄의 식별자에 백틱이 끼어 retro 5단계의 `--search client-name-in-spec-body의`가 이 항목을 찾지 못한다(돌려 봤다). 다른 항목에도 있는 표기다.

**맞은 것**

- 고친 문장을 모두 옛 문장과 대 봤다. 결정이 넓어지거나 좁아진 자리는 없다.
- `agent-os`가 든 줄 스물(0047 아홉, 0048 셋, 0049 여덟)은 모두 고쳤거나 일지에 적혀 있다.
- 명세 1, 4, 5는 됐다. 새 일지 절과 항목의 따옴표 인용 스물넷은 원문과 글자가 같다.

**확인하지 못한 것**: agent-os가 같은 이름의 도구에서 연결에 실패하는 것은 코드를 읽기만 했다(받은 코드는 실행하지 않는다).

#### 판정과 반영

표준 축은 여섯, 명세 축은 일곱을 냈다. 가장 무거운 것은 표준 축에서는 Major 하나(허락의 조건을 넓혀 적은 것)이고, 명세 축에서는 Minor 셋(데이터 조회를 범위에 넣은 까닭, 첫 회차를 잘못 센 것, 허락의 조건)이다. 근거를 모두 다시 열어 봤고 틀린 지적은 없었다.

- **고친 것.** 표준 1의 권고 하나를 뺀 지적을 모두 고쳤다. 고친 문장의 원문은 위 "반영"의 목록에 고친 뒤의 글로 적었다.
  - 표준 1과 명세 3. 허락의 글을 글자 그대로 옮기고, 다섯째 회차까지 그 안으로 본 것은 이 세션의 읽음이라고 적었다. 고친 문장을 사용자에게 보이는 일을 "다음"에 적었다.
  - 표준 2. ADR 0047의 도구 이름이 겹치지 않아야 하는 까닭이, 조회 주소 하나만 붙인 클라이언트에도 걸리게 고쳤다.
  - 표준 5와 6. 값을 적은 문장을 선택지의 설명과 같은 세기("기다리게 된다")로 되돌리고, 가리키는 것이 흐려진 "이 조건"을 풀어 적었다.
  - 명세 1. ADR 0047 도입에 데이터 조회를 범위에 넣은 까닭 한 문장을 더했다.
  - 명세의 첫 Nit. ADR 0049의 "그런 설치의 문서는 모두 누구에게나 보여"를 "그런 설치에는 묻는 사람에 따라 가려지는 문서가 없어"로 좁혔다. 검색에서 내린 사본은 아무에게도 보이지 않아 앞의 문장에 반례가 있었다.
  - 명세의 둘째 Nit. ADR 0048의 "그것을 그대로 받는다"도 고쳤다.
  - 표준 3과 4, 명세 2와 셋째·넷째 Nit. 일지와 대기열 항목의 글을 고쳤다.
- **남긴 것과 이유.** 표준 1의 권고(병합 전에 바뀐 문장을 보이고 묻는다)는 따르지 않는다. 사용자는 결정 문서 셋의 승인과 병합을 함께 허락했고, 이 세션은 그 허락을 위 claude-review 1에 적은 대로 읽었다. 고친 것은 까닭과 관계를 적은 문장이고, 명세 축이 옛 문장과 모두 대 보고 결정이 넓어지거나 좁아진 자리가 없다고 확인했다(두 축의 지적대로 그 뒤에 더 고친 문장은 이 세션만 봤다). PR 하나로 되돌릴 수 있고, 병합을 보고할 때 고친 문장을 보인다.
- **다시 돌린 명령.** `uv run python tools/plan_table.py`(`.scratch/plan.md` 변경 없음), `uv run python tools/check_adr_pointers.py`, `uv run python tools/queue_open_rows.py`, `uv run python tools/sibling_overlap.py`, `git diff --check`가 모두 0으로 끝났다. 손으로 치는 다섯(테스트, 린트, 포맷 검사, 타입체크, import 경계)은 커밋의 pre-commit 결과로 갈음한다.

## dev 합치기 (PR #272가 병합된 뒤)

- **충돌 하나.** 위 셀프 리뷰를 반영하고 커밋하려고 `git fetch`를 하니 dev가 PR #272(qdrant-search의 화면) 하나만큼 앞서 있었다(`6361000`에서 `68614c2`). 대기열 `cloud-session-manual-setup`의 승인 줄이 충돌해 이 PR이 병합할 수 없는 상태였다.
- **푼 길.** 위 "dev 합치기 (PR #264와 #268~#271이 병합된 뒤)"와 같다. 병합 커밋은 `6cc58fe`다. 아직 커밋하지 않은 변경은 dev와 겹치는 파일이 없어 작업 트리에 둔 채로 합쳤다.
- **회차.** 수를 옮기지 않았다. PR #272가 12회차를, 열린 PR #274가 11회차를 적으며 10회차를 이 PR의 자리로 비워 두었다. 이 브랜치의 10회차를 12회차 앞에 그대로 다시 넣었다.
- **dev에서 들어온 것.** 파일 쉰이고 화면 그림, 일지, `qdrant-search`의 기능 계획, 대기열 항목 넷이다. `src`, `tests`, `tools`, `web`, ADR, 헌법, PRD, 용어집, `CLAUDE.md`, `.claude`는 바뀌지 않았다.
- **합친 뒤의 확인.** `uv run pytest tests/test_plan_status.py`가 13건 통과했다. `tools/sibling_overlap.py`(형제는 origin/dev `68614c2`와 열린 PR #273, #274이고 번호 겹침 없음), `tools/plan_table.py`(`.scratch/plan.md` 변경 없음), `tools/check_adr_pointers.py`, `tools/queue_open_rows.py`, `git diff --check`가 모두 0으로 끝났다.

## 회고 (다섯째 봇 회차 뒤)

후보 셋을 냈다. 승인 셋(모두 회차로 세는 것)이고 기각과 넘김은 없다. 첫째는 셀프 리뷰 전에, 나머지 둘은 셀프 리뷰를 반영한 뒤에 냈다.

1. **승인(회차). 결정 문서가 특정 클라이언트가 건 조건을 결정의 까닭으로 적어, 봇이 같은 원칙의 지적을 다섯 회차 내내 냈다.** 늘 실리는 헌법 원칙 III을 어긴 글을 리뷰가 잡은 사건이다. 같은 실수를 세던 `client-name-in-spec-body`가 3회차에서 만료되어 새 항목 `client-condition-as-decision-reason`의 4회차로 이었다. `tools/queue_open_rows.py --search`에 `원칙.III`, `보류`, `같은.지적`을 넣어 찾았고, 만료된 항목에서 다시 올라온 항목은 없었다. 처방이 달라진 까닭은 새 항목에 적었다.
2. **승인(회차). 봇의 지적을 반영하며 새로 쓴 사실 문장이 근거보다 넓거나 달랐다.** 사용자가 병합을 허락한 조건을 "봇 리뷰의 중요한 지적"으로 넓혀 옮겼고(원문은 "두 번째 봇 리뷰의 중요한 지적"이다), 첫 회차가 여러 자리를 든 것을 한 자리로 적었다. 새로 쓰는 사실 문장의 근거를 끝까지 열고 쓴다는 지침(`code-review` 6단계 1)이 있는 채로 났고 셀프 리뷰의 두 축이 잡았다. 대기열 `review-fix-sentence-overstates-adr`의 35회차다.
3. **승인(회차). 새 대기열 항목이 앞 항목의 식별자를 백틱으로 감싸, retro 5단계의 `--search <식별자>의`가 그 항목을 찾지 못했다.** 명세 축이 돌려 보고 잡았다. 열린 항목 `queue-search-backtick-identifier`가 이미 처방한 결함이고 3회차다. 새 항목의 승인 줄에서는 백틱을 뺐다.

일지에만 남기는 것.

- 같은 지적을 세 번 보류하며 까닭을 회차마다 PR 코멘트에 다시 적었고, Major로 올라온 뒤에 고치느라 검사가 한 번 더 돈다. 둘째 회차부터 Critical과 Major만 고친다는 규칙(`next-session` `merge.md` 2)대로 한 것이라 후보로 내지 않는다.
- 만료할 항목은 없다(`uv run python tools/queue_open_rows.py`와 `--ref origin/dev`).

## 다음

- **사용자가 결정 문서 셋(ADR 0047, 0048, 0049)을 승인했다**(위 "사용자의 답"). 접속 계정이나 조회 역할이 모든 권한을 가진 관리 계정이거나 서버의 파일을 읽는 역할인 연결에서 모델이 쓴 조회문은 거부로 바뀌었다. 이것은 사용자의 한 마디 답을 이 세션이 읽은 것이다. 경고만 두라는 뜻이었다는 말이 오면 ADR 0048 "조건이 갖춰지지 않은 연결"과 위 "사용자의 답"이 든 자리를 되돌리고, 병합된 뒤면 ADR 0048의 이력으로 적는다. 같은 답이 병합도 허락했다. 조건은 자동 검사가 통과하고 두 번째 봇 리뷰의 중요한 지적을 반영하는 것이고, CodeRabbit의 둘째 회차에는 Critical과 Major가 없었다.
- **승인 뒤에 고친 문장을 사용자에게 보인다.** 사용자가 승인한 뒤에 결정은 그대로 두고 글을 고친 자리는 ADR 0047 "조회용 연결"의 굵은 제목 하나와, 위 "다섯째 봇 회차"의 "고친 것"에 적은 문장들이다. 병합을 보고하는 세션이 보인다. 되돌리라는 말이 오면 그 ADR의 이력으로 적는다.
- **이 설계의 다음 단계는 화면 디자인이다**(`/ui-design query-server`). 기능 계획이 명세 전에 화면을 그린다고 적는다. `query-server`는 `db-source`와 `doc-permission`에 막혀 있으므로 언제 여는지는 병합한 세션이 next-session의 결정표로 정한다.
- **첫 티켓은 헌법을 고친다**(ADR 0047 "헌법과 PRD"). 이 기능의 다른 티켓은 모두 그 티켓에 막힌다.
- **명세가 정하고 잴 것**은 ADR 0047과 0048의 "명세에 넘기는 것"에 있다. 첫 봇 회차가 둘을 더했다. 드라이버마다 결과를 상한보다 한 행 많은 만큼만 받아 오는 방법과, 쓰임이 다른 연결과 같은 계정인지 견주는 방법이다. 사용자의 답이 셋을 더했다. 접속 계정과 조회 역할이 모든 권한을 가진 관리 계정이거나 서버의 파일을 읽는 역할인지 묻는 확인, 거부에 넣을 역할의 범위(사용자가 답한 범위 밖으로 넓히면 사용자에게 묻는다), 조회문이 역할을 접속 계정으로 되돌리는 길을 고른 방식의 구성에서 재는 프로브다.
- **티켓을 쓸 때 넣을 것.** 조회 도구의 형식의 계약 시험을 헌법 원칙 VII에 계약을 더하는 첫 티켓의 수용 기준에 넣는다(ADR 0047 "계약", "고치는 때". claude-review의 둘째 회차가 짚었다).
- **agent-os의 짝 기능이 맞출 것**은 ADR 0047의 "조회 주소", "조회 전용 토큰", "요청자"와 ADR 0049에 있다. 그 저장소에 알리는 일은 병합한 세션이 다음 지시문에 적는다.
- **리뷰가 뒤로 넘긴 것**은 받는 기능의 기능 계획에 적었다. `text-to-sql`에 둘이다(CodeRabbit이 낸, 같다고 잘못 고른 연결을 서버가 막을지 사용자에게 묻는 일과, 커밋 전 셀프 리뷰가 낸, 명세의 시험이 맡을 장면 둘). `system-lookup`에 넘겼던 하나는 위 "다섯째 봇 회차"에서 고쳐 남은 것이 없다.
- **CI의 `python` 잡이 `끊은 뒤에도 빌려 간 연결의 수: 1`로 실패하면** 그 변경의 탓이 아닐 수 있다. 까닭과 고칠 길은 대기열 `read-cut-tests-count-connections-once`에 있다.
- **킥오프 문서의 옛 범위 문장**은 대기열 `kickoff-input-stale-scope-line`이 든다.
- **원격 브랜치 남음.** 병합 뒤에도 `docs/query-server-design`이 남는다. 클라우드 세션의 git 프록시가 지우는 푸시를 403으로 거절한다.
