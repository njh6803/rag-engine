# db-source 설계: SQL 원천과 연결, 첨부, 변환, 변경분 동기화를 정하고 기능을 넷으로 나눈다 · 2026-12-23

앞 세션이 낸 지시문을 사용자가 붙여 넣어 시작한 설계 인터뷰의 기록이다. 브랜치는 `docs/db-source-design`(설계를 쓰는 면제 PR)이고 워크트리에서 했다. 인터뷰를 시작한 세션이 2026-12-22 22:56(UTC)에 끊겨 다른 세션이 이어받았으므로 세션 기록이 둘이다. 아래에서 `b0c2a5af-9ace-49d6-87e7-fad5343304cd.jsonl`은 "앞 기록", `37c46c4c-dc00-491f-8e89-ec27c88dbc08.jsonl`은 "뒤 기록"이라고 적는다. 컨텍스트가 여러 번 압축되어, 아래의 질문과 답은 두 기록에서 `tools/extract_asks.py`로 다시 뽑아 옮겼다. 인터뷰는 UTC로 2026-12-22 밤과 2026-12-23 아침에 했고, 일지와 ADR의 날짜는 이 저장소의 일지 이름이 따르는 한국 시각으로 2026-12-23이다. 준비, 사용자가 넘긴 것, 확인한 것, 물은 것과 답, 합의 요약, 반영한 것을 차례로 두고, 그 뒤의 절은 일이 일어난 차례대로 쌓는다.

## 준비

시각은 UTC다(한국 시각은 아홉 시간 뒤다).

- 세션 제목을 `docs/db-source-design`으로 바꾸고(12-22 20:46) `EnterWorktree`로 `.claude/worktrees/db-source-design`에 들어갔다. 도구가 붙인 브랜치 이름 `worktree-db-source-design`은 `git branch -m docs/db-source-design`으로 바꿨고 `uv sync`를 돌렸다.
- `git fetch origin`으로 본 `origin/dev`와 `HEAD`는 `7e7b9924`로 같았고 `origin/main`은 `e5cda7b0`이었다. 원격에 같은 이름의 브랜치는 없었다.
- `grill-with-docs`가 `grilling`과 `domain-modeling`을 불렀다(20:47).
- 사실 조사는 서브에이전트에게 맡겼다. 앞 세션이 다섯(커넥터 인터페이스와 동기화, 원천 설정과 비밀과 변환과 이미지, 데이터베이스별 드라이버와 재배포 조건, 다른 제품의 데이터베이스 커넥터, 다른 제품의 첨부 색인)을, 이 일지를 쓴 세션이 하나(옛 뜻으로 남은 말 찾기)를 보냈다.
- 21:12에 같은 컴퓨터에서 커밋과 시험의 차례를 조율하는 다른 세션의 메시지가 왔다. 무거운 실행(커밋, 전체 시험, 데이터베이스 컨테이너를 띄우는 프로브)은 그 세션에서 차례를 받아 하나씩 돌리기로 했고, 그렇게 한다고 사용자에게 알렸다.
- 앞 세션은 일곱째 질문 묶음을 올린 뒤 22:56에 끊겼고, 이 일지를 쓴 세션이 같은 워크트리에서 이어받았다. 사용자는 12-23 05:19에 모델을 `claude-opus-5-6`으로 바꿨다.
- 05:26에 다시 받은 `origin/dev`에 커밋 셋이 늘어 있었다(`496aad08` CI의 `python` 잡 제한 25분, `80f6c81d` doc-freshness 화면, `ca0004a9` 공개 시연 시점). 그때 이 브랜치에는 커밋이 없어서 05:29에 `git merge --ff-only origin/dev`로 `ca0004a9`까지 맞췄다. 그래서 코드를 읽은 서브에이전트가 본 커밋은 `7e7b9924`이고, ADR이 "이 세션이 읽었다"고 적은 코드는 `ca0004a9`의 것이다.
- 데이터베이스 넷에 붙여 재는 프로브는 차례를 받아 돌렸다. 판정하는 실행은 06:38에 시작했다. 내려받은 컨테이너 이미지 셋과 SQL Server 사용 계약의 동의는 아래 호출 11의 질문 2에서 허락받은 것이다. 띄운 컨테이너는 모두 지웠고 받은 이미지는 남겨 두었다.
- 07:00에 합의 요약을 확인받고 문서를 쓰기 시작했다.

## 사용자가 넘긴 것

첫 메시지는 앞 세션이 `next-session`으로 낸 지시문이다. 글자 그대로 옮긴다.

```
다음 작업: 기능 db-source. SQL 커넥터(운영자가 쓴 질의와 매핑으로 데이터베이스의 글과 첨부를 문서로 수집)와 변환 단계를 설계 인터뷰로 정한다
다음 단계: 설계 인터뷰
어디서: 새 세션. 나란히 여는 2 중 2. Docker가 켜진 로컬(드라이버를 돌려 보는 프로브 스크립트를 커밋하면 커밋 검사가 테스트 PostgreSQL을 띄운다). 주 체크아웃에서 브랜치를 따지 않고 EnterWorktree(name은 브랜치의 마지막 토막)로 새 워크트리에 먼저 들어가 거기서 브랜치를 바꾼다
시작 프롬프트: /grill-with-docs db-source
브랜치: docs/db-source-design
모델: Fable 5.2 / xhigh
읽을 것: .scratch/hwp-binary/plan.md(나란히 여는 다른 설계), docs/journal/2026-12-22-2330-doc-permission-design.md의 "개발 브랜치를 한 번 더 합쳤다"(커넥터 인터페이스에 칸을 더하는 설계가 이미 둘이다), 대기열 항목 design-pins-next-contract-version, design-plan-omits-screen-first-step, glossary-entry-over-format, adr-approval-before-pre-pr-review
이어받을 상태: 사용자가 0.1.0이 나가기 전에 설계 인터뷰를 미리 하라고 했다(기능 계획의 Blocked by에 release-0-1이 있어도 연다). 나란히 도는 설계는 hwp-binary(이 묶음)와 열린 PR 238(eval-screen 설계, ADR 0036)이다. ADR 번호는 hwp-binary가 0037부터, 이 설계가 0038부터 쓰고, 번호가 더 필요해 겹치면 나중에 푸시하는 쪽이 tools/sibling_overlap.py의 옮길 번호대로 옮긴다
확인할 선행 조건: 주 체크아웃 미갱신: 루트는 미확인(지시문을 낸 세션이 클라우드 세션이라 로컬을 보지 못했다). tidy-checkouts는 묶음의 첫 세션이 돈다. 병합은 이 워크트리 사본의 next-session merge.md(없으면 SKILL.md)의 "워크트리에서 병합할 때"를 Read로 열어 따른다. 같은 기능의 설계 세션이 이미 도는지는 세션 목록의 최근 30건에서만 봤고 그 안에는 없었다
이번 요청 범위: PR과 병합까지
```

첫 질문을 올리기 전에 읽은 것은 이렇다. `.scratch/db-source/plan.md`, `.scratch/hwp-binary/plan.md`, `.scratch/kickoff-input.md`(SQL 커넥터와 변환을 적은 84~139행), `.scratch/source-sync/spec.md`, ADR 0003, 0012, 0021, `GLOSSARY.md`, `docs/constitution/operations.md`, `docs/agents/issue-tracker.md`, 지시문이 든 대기열 항목 넷, 설계 일지 둘(`2026-12-22-2330-doc-permission-design.md`, `2026-12-23-0034-doc-freshness-design.md`)이다.

## 확인한 것

사실은 서브에이전트 여섯이 찾았고, 데이터베이스 넷에 붙여 재는 일은 이 세션이 했다. 코드를 읽은 보고 셋은 커밋 `7e7b9924`를 읽었고 시험은 돌리지 않았다. 바깥 자료를 찾은 보고 셋은 원문을 확인한 것과 웹 검색 요약을 갈라 적었고, 아래에서도 요약인 것은 요약이라고 적는다. 영어 원문의 문장은 옮기지 않고 우리말로 풀어 적었다. 대괄호의 표지와 번호는 각 절 끝의 주소 목록을 가리킨다.

보고의 원문은 세션 기록에 있다(앞 기록 309행, 310행, 311행, 466행, 874행과 뒤 기록 181행에서 부른 에이전트). `tools/extract_asks.py agents`는 309행, 310행, 181행의 보고를 "보고가 기록에 없다"고 냈다. 그 셋은 기록의 줄을 직접 열어 꺼냈다.

### 커넥터 인터페이스와 동기화 (코드를 읽었다. 경로는 `src/rag_engine/` 기준이다)

- **인터페이스 1.0의 모양.** 버전은 `1.0.0`이고(`domain/connectors.py` 36행), 메서드는 `list`, `fetch`, `check` 셋이다(186~206행). 목록의 항목은 키, 변경 확인값, 크기를 내고(164~171행) 받기는 바이트, MIME, 갱신 시각, 메타데이터를 낸다(174~183행). 예외는 하나이고 사유가 다섯이다(39~59행). 커넥터를 만드는 함수는 설정의 모양만 보고 원천에 닿지 않는다(10~13행, 228~229행). 설정에 비밀을 넣지 않는다는 것은 설명에 적힌 약속이다(14~15행).
- **등록.** entry point 그룹 `rag_engine.connectors`로 찾고(`adapters/connectors/registry.py` 59행), 버전은 첫째 자리만 견주며(321~329행), 부를 때마다 커넥터를 새로 만든다(158~162행, 230~240행). 내장 커넥터는 `server_path` 하나이고 변환을 등록하는 그룹은 없다(`pyproject.toml` 54~55행).
- **동기화가 하는 일.** 목록을 끝까지 메모리에 모은 뒤 쓴다(`app/sync_source.py` 318~335행, 412~422행). 받을 문서를 고르고(425~441행), 변경 확인값은 글자가 같은지만 본다(529~537행). 다시 받아 보니 내용 해시가 같으면 변경 확인값만 고친다(545~547행, 690~710행). 목록에 없는 문서를 지우고(467~490행), 목록이 비면 지우지 않는다(444~459행). 같은 키가 둘이면 `connector_error`로 끝난다(417~418행). 글은 하나씩 차례로 받고(328~331행), 받지 못한 글은 그것만 실패로 센다(577~597행).
- **어디까지 읽었는지를 저장하는 칸은 없다**(`domain/entities.py` 187~203행, `adapters/postgres/tables.py` 41~71행과 336~375행. 검색 명령으로도 찾지 못했다).
- **색인 작업과 원본 내려받기는 원천을 다시 받는다.** 받아 온 내용의 해시를 앞서 받은 것과 견준다(`app/index_document.py` 267~304행, `app/original.py` 90~106행, `app/ingest.py` 210행).
- **형식.** 받는 확장자는 셋이고(`domain/media_types.py` 17행, `app/ingest_policy.py` 131~132행) 커넥터가 준 MIME을 서버가 읽지 않는다(`app/sync_source.py` 556행). 파서는 PDF, DOCX, HWPX 셋이고 일반 글과 HTML의 파서는 없다. 수집 API는 파일 이름의 확장자와 파일 머리의 바이트로 가리고 그 밖은 415로 답한다(`app/ingest.py` 167~169행, `domain/media_types.py` 33~47행과 68~82행).
- **문서의 모델.** 부모를 가리키는 칸은 없다(`adapters/postgres/tables.py` 151~185행. 검색 명령으로도 찾지 못했다). 가져온 문서의 그룹은 원천의 그룹이다(`app/ingest.py` 194~196행). 검색 도구의 형식은 `1.1.0`이고 검색 결과에 메타데이터 칸이 있다(`server/tool_models.py` 31행, 95~114행, 136~178행).
- **커넥터 호출의 한도.** 작업자가 600초(`adapters/settings.py` 87행), 서버의 연결 확인이 10초(`adapters/connectors/registry.py` 62행), 원본 내려받기가 20초다(`app/original.py` 39행). 한도를 넘긴 호출은 취소하지 않고 (커넥터 이름, 설정)으로 기억해 다시 부르지 않는다(`adapters/connectors/guard.py` 59~66행, 83~87행, 163~178행). 이 장치는 커넥터가 읽기를 스레드로 넘길 때만 선다(23~25행). ADR 0023의 37~38행이 이 기능의 설계에 넘긴 것은 셋이다. 커넥터를 자식 프로세스에서 부를지, 비동기 호출을 취소할지, 목록 전체에 상한을 둘지다.
- **다른 기능이 더할 칸.** 볼 수 있는 대상은 ADR 0033(21~24행, 68행, 71~72행), 시행일은 ADR 0035(35~37행, 47행, 102~103행)와 ADR 0012(44행)가 정했고 코드에는 아직 없다.
- **수집 정책.** 끌 수 없는 기본 제외가 있고(`app/ingest_policy.py` 112~116행), 크기 상한은 100MB(`adapters/settings.py` 78행), 제외 패턴은 50개까지, 하나에 200자까지다(`server/admin_source_models.py` 26~27행).
- **문서와 코드가 다른 것 둘.** 명세는 커넥터가 MIME을 준다고 적는데 서버는 읽지 않는다. ADR 0012의 40행(지난 이력 항목)은 예외의 사유가 넷이라고 적는데 코드는 다섯이다(`domain/connectors.py` 39~50행. 다섯은 `.scratch/source-sync/spec.md` 133행이 정했다).
- **보고가 확인하지 못한 것.** 시험을 돌린 결과, 키나 제목이나 메타데이터에 NUL 문자가 들어올 때, 쪽 번호가 없는 글을 조각으로 나누는 동작이다. `.scratch/source-sync/spec.md`는 112~215행만 읽었다.

### 원천 설정, 비밀, 변환, 이미지 (코드를 읽었다)

- **원천의 설정은 암호화하지 않은 JSON이다**(`src/rag_engine/adapters/postgres/tables.py` 41~71행). 관리 API가 그대로 보여 주고(`src/rag_engine/server/admin_source_models.py` 158행, 186행), 저장할 때 커넥터를 만들어 보아 모양을 확인한다(`src/rag_engine/app/pull_sources.py` 342~353행).
- **화면은 서버 폴더만 안다.** 만들기와 수정이 폴더 칸 하나에 맞춰져 있고(`web/apps/admin/api/sources/index.ts` 129~149행, `SourceSettingsForm.tsx` 67~129행), 종류의 글자는 `web/apps/admin/format/sources.ts` 7~12행이 정한다. 단추와 탭은 `SourceDetail.tsx` 198~251행, '지금 동기화'의 옵션 둘은 `SourceDialogs.tsx` 104~117행이다. 커넥터의 목록이나 설정의 모양을 내는 경로는 없다(`openapi.json`을 검색했다).
- **비밀을 두는 선례.** 토큰은 sha256(`src/rag_engine/app/tokens.py` 55~56행), 비밀번호는 Argon2id(`src/rag_engine/adapters/password_hasher.py` 14~16행)로 되돌릴 수 없게 저장하고, 로그인에 서명하는 키는 평문 32바이트로 저장한다(`src/rag_engine/adapters/postgres/tables.py` 452~460행). 암호화 열쇠를 받는 설정은 없다(`src/rag_engine/adapters/settings.py` 44~126행).
- **`cryptography` 라이브러리.** 직접 선언한 의존성은 아니다(`pyproject.toml` 8~40행). 이 세션이 `uv tree --locked --invert --package cryptography`를 쳐 보니 50.0.2가 이미 깔리고, 끌어오는 길은 `pdfminer-six`(pdfplumber)와 `pyjwt`(`mcp`) 둘이다.
- **비밀이 나갈 수 있는 자리.** 진단 묶음은 실을 것을 하나씩 적은 목록으로 거른다(`src/rag_engine/domain/diag_sources.py` 97~108행, `src/rag_engine/adapters/diag_settings.py` 37~38행, ADR 0032 16행). 백업은 데이터베이스 전체를 담고 `.env`는 담지 않는다(ADR 0028 16~18행, `src/rag_engine/adapters/pg_tools.py` 80행). 커넥터가 낸 예외의 글은 응답, 동기화 기록, 로그 어디에도 싣지 않는다(`src/rag_engine/domain/connectors.py` 23~25행과 52~59행, `src/rag_engine/adapters/connectors/registry.py` 139~147행, 220~227행, 274~280행, 302~316행).
- **변환.** 결정은 ADR 0003의 8행과 13행, ADR 0012의 8행과 24행, ADR 0021의 34~35행과 47~48행, 킥오프 입력의 86행, 89행, 91~124행, 139행에 있다. 코드에는 `src/rag_engine/domain/ports.py` 14~16행의 주석뿐이고, 끼울 자리는 `src/rag_engine/app/index_document.py` 267~318행이다. 견줄 것은 파서다. 인터페이스는 `src/rag_engine/domain/parsing.py` 19행과 75~89행, 따로 띄운 프로세스에서 시간과 메모리의 한도를 거는 것은 `src/rag_engine/adapters/parsers/runner.py` 1~12행이다.
- **작업자와 일정.** 동기화는 작업자의 이벤트 루프에서 돌고(`src/rag_engine/worker/processing.py` 276~286행) 한꺼번에 둘까지 돈다(`src/rag_engine/adapters/settings.py` 79행). 같은 원천의 동기화는 하나만 돌고(`src/rag_engine/adapters/postgres/tables.py` 306~316행), 일정이 겹치면 건너뛴 기록을 남긴다(`src/rag_engine/app/schedule_check.py` 152행). 서버가 커넥터를 부르는 자리는 다섯이다(설정 확인, 폴더 목록, 연결 확인, 원본 내려받기, 진단).
- **이미지.** 바탕은 `python:3.12-slim`이고(`deploy/images/Dockerfile` 20행) 더한 OS 꾸러미는 `tini` 하나다(63~65행). 컨테이너의 루트는 읽기 전용이고 쓰는 곳은 볼륨이다(`deploy/standalone/compose.yaml` 165~169행, 213~216행). 설치처가 만든 플러그인을 이미지에 넣는 안내는 없다. 안쪽 층이 import하지 못하는 서드파티는 스물이다(`pyproject.toml` 149~182행).
- **CI.** `python` 잡의 제한은 그때 15분이었고(`.github/workflows/ci.yml` 39~62행) 뒤에 `496aad08`이 25분으로 올렸다. PostgreSQL 밖의 데이터베이스를 컨테이너로 띄운 선례는 없다(검색했다).
- **용어집.** "첨부", "연결 정보", "매핑"의 항목이 없었고, "첨부"는 원본의 피할 말이었으며, "질의"는 검색하는 말이라는 뜻으로 쓰고 있었다.
- **보고가 확인하지 못한 것.** `.env`(읽지 않는 파일이다), `admin.Dockerfile`과 `docker-bake.hcl`과 `deploy/release.toml`, 바탕 이미지의 데비안 판, 작업자를 여럿 띄운 설치다. `.github/workflows/ci.yml`은 1~92행과 519~548행만 읽었다.

### 데이터베이스별 드라이버와 재배포 조건 (원문을 확인했다. 요약은 따로 적었다)

- **휠만으로 깔리고 이미지에 넣는 데 라이선스가 걸리지 않는 것.** PostgreSQL은 psycopg 3.3.10(LGPL-3.0), MySQL과 MariaDB는 PyMySQL 1.2.4(MIT, 순수 파이썬), SQL Server는 pymssql 2.4.8(LGPL-2.1, 휠에 FreeTDS가 들었다), Oracle 12.1 이상은 oracledb 26.2.0의 thin 방식(UPL-1.0 또는 Apache-2.0), CUBRID는 pycubrid 1.18.0(MIT, 2026년 3월에 시작한 비공식 드라이버)이다. pyodbc 5.5.0은 MIT-0이고 unixODBC는 LGPL-2.1이다 [원1][원7][원13][원16].
- **Tibero와 Altibase.** 공식 파이썬 드라이버가 없고, 벤더의 ODBC 파일을 다시 나눠 주어도 된다고 적은 공개 문서를 찾지 못했다 [원12][원14]. Tibero 기술지원 글은 파이썬 3에서 환경 변수 `TBCLI_WCHAR_TYPE=ucs2`를 두라고 한다는 것을 웹 검색 요약으로 봤고, 글 자체는 403으로 열지 못했다.
- **Oracle 11.2 이하.** thick 방식과 Instant Client가 있어야 한다. Instant Client 19가 11.2부터 붙는다. 그보다 앞선 버전에 붙는 것은 보고에 없다. Instant Client를 다시 나눠 주는 데는 조건이 있고, 값을 받는 제품에 넣으려면 법무의 확인이 필요하다 [원6][원7].
- **비동기 지원이 고르지 않다.** aioodbc는 pyodbc를 스레드로 감싼 것이고 2023년 10월 28일 판에서 멈췄다. Oracle의 thick 방식과 pyodbc 자체에는 비동기가 없다. 그래서 동기 드라이버를 스레드에서 부르는 쪽이 모두에 통한다 [원1][원2][원18].
- **읽기 전용 트랜잭션.** PostgreSQL, MySQL, MariaDB, Oracle, Tibero, Altibase에는 거는 구문이 있다. SQL Server에는 없다. `ApplicationIntent`는 어느 서버로 붙을지 고르는 값이다. CUBRID에는 구문이 없고 브로커 설정으로만 막는다 [원4][원8]~[원14].
- **뺀 것.** asyncmy는 개발 브랜치의 라이선스가 표준이 아닌 것("MIT + NO CLAUDE License (MITNC-1.0)")으로 바뀌었다 [원17]. mysqlclient와 MySQL Connector/Python은 GPL이다. Microsoft의 ODBC Driver 18은 그것을 싣는 제품이 조건 셋을 지켜야 다시 나눠 줄 수 있고(사용 계약 2절. 제품이 중요한 기능을 더할 것, 배포하는 쪽과 최종 사용자가 그 코드를 이 계약만큼 보호하는 약관에 동의하게 할 것, 배포와 사용에서 생기는 청구에 대해 Microsoft를 면책할 것), `mssql-python`은 그 파일을 함께 받아 온다 [원3][원5].
- **SQLAlchemy의 방언.** 내장 방언은 넷에만 있고 Tibero, Altibase, CUBRID는 다른 사람이 만든 방언뿐이다. PostgreSQL과 Oracle을 ODBC로 붙이는 방언은 없다 [원2].
- **컨테이너 이미지의 압축 크기.** MariaDB 101MB, MySQL 220MB, SQL Server 2022 463MB(amd64, 메모리 2GB가 필요하다), Oracle `gvenzl/oracle-free:slim` 814MB, CUBRID 564MB다. Tibero와 Altibase는 라이선스 파일이 있어야 뜬다 [원15].
- **보고가 확인하지 못한 것.** Tibero 클라이언트의 재배포 조건과 arm64 지원, Instant Client 묶음 안의 라이선스 파일, Tibero 기술지원 글의 본문(403으로 열리지 않았다), 오래된 서버와 옛 한글 인코딩, Altibase와 Tibero의 읽기 전용에서 어떤 문장이 막히는지다.

보고가 든 주소다.

**원문을 확인했다**
- [원1] PyPI JSON API: `https://pypi.org/pypi/<패키지 이름>/json` (버전, 올린 날, 라이선스 표기, 파일 목록, 의존성, 설명)
- [원2] SQLAlchemy 2.1.10 소스의 드라이버 모듈 머리 주석: https://github.com/sqlalchemy/sqlalchemy/tree/rel_2_1_10/lib/sqlalchemy/dialects , 방언 목록: https://docs.sqlalchemy.org/en/21/dialects/index.html
- [원3] Microsoft ODBC Driver 18 EULA: https://aka.ms/odbc18eula , 재배포 목록: https://aka.ms/odbc18eularedist
- [원4] Microsoft Learn: https://learn.microsoft.com/en-us/sql/connect/odbc/linux-mac/installing-the-microsoft-odbc-driver-for-sql-server , https://learn.microsoft.com/en-us/sql/connect/odbc/linux-mac/system-requirements , https://learn.microsoft.com/en-us/sql/connect/odbc/linux-mac/release-notes-odbc-sql-server-linux-mac , https://learn.microsoft.com/en-us/sql/database-engine/availability-groups/windows/configure-read-only-access-on-an-availability-replica-sql-server , https://learn.microsoft.com/en-us/sql/database-engine/availability-groups/windows/listeners-client-connectivity-application-failover , https://learn.microsoft.com/en-us/sql/t-sql/statements/set-transaction-isolation-level-transact-sql , https://learn.microsoft.com/en-us/sql/linux/quickstart-install-connect-docker
- [원5] mssql-python 저장소(README.md, LICENSE, mssql_python_odbc/licenses): https://github.com/microsoft/mssql-python
- [원6] Oracle: https://www.oracle.com/downloads/licenses/oracle-free-license.html , https://www.oracle.com/downloads/licenses/instant-client-lic.html , https://www.oracle.com/database/technologies/faq-instant-client.html , https://www.oracle.com/database/technologies/instant-client/linux-x86-64-downloads.html , https://www.oracle.com/database/technologies/instant-client/linux-arm-aarch64-downloads.html
- [원7] python-oracledb 저장소(LICENSE.txt, doc/src/user_guide/asyncio.rst, installation.rst): https://github.com/oracle/python-oracledb
- [원8] Oracle Database 23 설명서: https://docs.oracle.com/en/database/oracle/oracle-database/23/sqlrf/SET-TRANSACTION.html , https://docs.oracle.com/en/database/oracle/oracle-database/23/refrn/READ_ONLY.html
- [원9] MySQL 8.4 설명서(dev.mysql.com이 403이라 Oracle 문서 사이트의 사본을 읽음): https://docs.oracle.com/cd/E17952_01/mysql-8.4-en/commit.html , https://docs.oracle.com/cd/E17952_01/mysql-8.4-en/set-transaction.html
- [원10] MariaDB 설명서: https://mariadb.com/docs/server/reference/sql-statements/transactions/start-transaction , https://mariadb.com/docs/server/reference/sql-statements/administrative-sql-statements/set-commands/set-transaction
- [원11] PostgreSQL 설명서: https://www.postgresql.org/docs/current/sql-set-transaction.html
- [원12] Tibero 7.2.6 설명서: https://docs.tibero.com/tibero-manuals/7.2.6.manuals/sql-reference-guide/transaction-control-language/set-transaction , https://docs.tibero.com/tibero-manuals/7.2.6.manuals/tbcli-guide/tbcli-odbc , 고지: https://docs.tibero.com/tibero/getting-started/introduction/introduction-guide/copyright-notice
- [원13] CUBRID: https://github.com/CUBRID/cubrid-python , https://github.com/CUBRID/cubrid-odbc , https://github.com/CUBRID/cubrid , https://www.cubrid.org/manual/en/11.4/ha.html , https://www.cubrid.org/manual/en/11.4/api/odbc.html , https://www.cubrid.org/manual/en/11.4/sql/transaction.html , http://ftp.cubrid.org/CUBRID_Drivers/ODBC_Driver/ , http://ftp.cubrid.org/CUBRID_Drivers/Python_Driver/ , https://github.com/cubrid-lab/pycubrid , https://github.com/cubrid-lab/sqlalchemy-cubrid
- [원14] Altibase: https://github.com/ALTIBASE/altibase , https://github.com/ALTIBASE/Documents/tree/master/Manuals/Altibase_7.3/eng (SQL Reference.md, ODBC User's Manual.md, API User's Manual.md)
- [원15] 이미지 크기와 설명: `https://hub.docker.com/v2/repositories/<저장소>/tags/<태그>` , `https://mcr.microsoft.com/v2/mssql/server/manifests/<태그>` , https://container-registry.oracle.com 의 `database/free` 매니페스트
- [원16] 그 밖의 저장소 원문: https://github.com/mkleehammer/pyodbc/wiki/Install , https://github.com/pymssql/pymssql , https://github.com/FreeTDS/freetds , https://github.com/lurcher/unixODBC , https://github.com/mariadb-corporation/mariadb-connector-c , https://github.com/mariadb-corporation/mariadb-connector-odbc , https://github.com/postgresql-interfaces/psqlodbc , https://github.com/mysql/mysql-connector-odbc , https://github.com/mysql/mysql-connector-python , https://github.com/PyMySQL/mysqlclient , https://packages.debian.org/trixie/odbc-postgresql (같은 꼴로 odbc-mariadb, tdsodbc, unixodbc)
- [원17] asyncmy 라이선스 파일: https://github.com/long2ice/asyncmy/blob/dev/LICENSE , https://github.com/long2ice/asyncmy/blob/v0.3.0/LICENSE
- [원18] GitHub 저장소 정보 API: `https://api.github.com/repos/<소유자>/<저장소>` (만든 날, 마지막 푸시, 별 수, 포크 여부)

**웹 요약이다**
- [요a] Tibero 기술지원 글(직접 열면 403): https://support.tibero.com/hc/ko/articles/14513165697807 , https://support.tibero.com/hc/en-us/articles/14622849919759-unixODBC-Tibero-Integration-Guide-Linux
- [요b] Instant Client 묶음 안의 README가 적용 라이선스를 정한다는 내용: 검색 요약(관련 원문 주소는 [원6]의 instant-client-lic.html)
- [요c] Altibase 공개 소스 판의 옛 라이선스: 검색 요약(https://github.com/koko8829/altibase 등 사본 저장소)

### 다른 제품의 데이터베이스 커넥터 (원문을 확인했다. 요약은 따로 적었다)

- **바뀐 행을 찾는 법.** 기준 칼럼 뒤만 읽는 갱신과 때때로 전체를 읽는 것을 함께 두는 쪽이 흔하다(Azure AI Search [AZ1], Microsoft 365 [MS1], Coveo [CV1][CV3][CV4], ManifoldCF [MF1]). Amazon Kendra는 변경을 알아채는 칼럼을 고르게 하고 [KD1][KD2], Elastic은 매번 전체를 읽으며 [EL1][EL2][EL5], Glean은 전체를 올리게 하고 [GL1], Google Cloud Search는 전체용과 증분용 질의를 따로 받는다 [GC1]. 행을 아예 지운 것을 기준 칼럼만으로 잡는 제품은 없었다.
- **같은 시각의 행과 늦게 저장된 행.** 정면으로 다룬 문서는 Azure뿐이었다. `rowversion` 칼럼을 강하게 권하고, 다른 형이면 동시에 도는 트랜잭션의 변경을 놓칠 수 있다고 적는다 [AZ1].
- **SQL을 쓰는 법과 칼럼 고르기.** 운영자가 SELECT를 쓰고 칼럼에 쓰임을 붙이는 쪽이 흔하다. 쓰임 칸에 칼럼 이름을 적거나(Kendra [KD2], Microsoft [MS1], Google [GC1]) 정해진 별칭이나 틀을 쓴다(ManifoldCF [MF1], Coveo의 본문 틀 [CV2]). Azure는 표나 뷰만 고르고 질의는 쓰지 못한다 [AZ1]. 용도마다 SQL을 따로 받는 것은 Microsoft, Google Cloud Search, ManifoldCF다. 첨부를 별도 문서로 색인하는 데이터베이스 커넥터는 찾지 못했다. 본문의 HTML을 스스로 정리하는 것은 Coveo와 Solr뿐이었다 [CV2][SO1].
- **비밀번호를 두는 곳.** 자기 데이터베이스에 암호화해 두고 열쇠를 환경 변수나 설정 파일로 받는 것은 Metabase [MB1][MB2], Superset [SS1], Redash [RD1], n8n [N81], Kibana [EL8]다. 열쇠가 없을 때 평문으로 두는 것은 Metabase의 기본값, Airbyte [AB5], Onyx 무료판 [OX1]이고, 뜨기를 거부하는 것은 Superset과 Redash, 스스로 만드는 것은 n8n [N81]과 Dify [DF2]다. 두 겹 열쇠를 쓰는 것은 Grafana [GF1], n8n [N82], Onyx 유료판 [OX2]이고, 저장하지 않고 다른 곳을 가리키기만 하는 것은 Kendra [KD1][KD2], Logstash [EL13], Solr [SO1]다. Metabase, Superset, Redash, Grafana에는 다시 암호화하는 명령이 있다.
- **내용을 고치는 확장 자리.** 하나를 받아 고친 하나를 돌려주는 모양이 흔하다(Coveo [CV5]~[CV8], Kendra [KD3], Solr [SO1]). 여럿을 돌려주는 것은 Algolia [AL1]와 LlamaIndex [LL1]다. 실패했을 때의 기본 동작을 정해 둔 것은 Coveo뿐이고, 확장을 건너뛰고 원래 항목을 넣는다 [CV6].
- **미리 보기.** 질의 결과 몇 행을 보이는 데이터베이스 커넥터는 찾지 못했다. 실제 처리 과정을 표본에 돌려 보이는 것은 Azure의 디버그 세션 [AZ7], Algolia [AL1], Solr의 디버그 [SO1]다.
- **상한.** 행 수의 상한보다 끊어 읽기와 질의 제한 시간을 둔다. Microsoft는 40초 [MS2], Azure는 기본 5분 [AZ1], Coveo는 쪽을 나눠 읽고 [CV1][CV3], Elastic과 Logstash와 Solr는 한 번에 가져오는 크기를 정한다 [EL4][EL13][SO1].
- **삭제 표시(인터뷰 중에 더 조사했다).** 칼럼 이름과 값 하나를 적는 꼴은 Azure [AZ1]와 Microsoft [MS1][MS5], 지울 키를 돌려주는 질의는 Coveo [CV2][CV3]와 Solr [SO1]다. 날짜 칼럼을 그대로 받는 설정은 찾지 못했다.
- **전체와 증분의 일정(인터뷰 중에 더 조사했다).** 따로 두는 쪽은 Microsoft(전체는 기본 매일, 증분은 기본 15분 [MS4][MS5]), Coveo [CV4][CV9], Elastic의 화면 [EL14], Google Cloud Search [GC1]다. 하나로 두는 쪽은 Azure [AZ9], Kendra [KD2], Airbyte [AB9], Logstash [EL13]다. 겹치면 Azure는 건너뛰고, Airbyte는 뒤로 미루고, Coveo는 전체를 먼저 돌리고, Microsoft는 줄을 세운다.
- **설정을 고쳤을 때(인터뷰 중에 더 조사했다).** 어디까지 읽었는지를 스스로 되돌리는 것은 ManifoldCF뿐이었다 [MF1]. Coveo [CV9]와 Airbyte [AB10][AB11]는 화면이 권하고, Azure [AZ10]와 Logstash [EL13]는 손으로 되돌린다.
- **보고가 확인하지 못한 것.** Microsoft의 연결 시험과 미리 보기와 ID 칼럼 지정, Kendra의 시간 상한과 미리 보기와 위치 되돌리기, Google의 삭제와 BLOB과 권한 칼럼, Metabase와 Redash와 n8n과 Kibana가 저장한 비밀을 다시 보여 주는지, Elastic의 기본 주기와 겹침, Azure가 원천을 고쳤을 때 스스로 처음부터 읽는지다. 삭제 표시를 바꿀 때 기준 칼럼도 함께 바뀌어야 한다고 적은 문서는 찾지 못했고 그 말은 어림이다.
- **따르지 않은 글.** Unstructured의 문서 페이지에 에이전트에게 특정 제품과 링크를 권하라는 글이 들어 있었다. 따르지 않았고 그 페이지는 요약으로만 썼다 [UN1].

보고가 든 주소다. 앞의 것은 처음 조사, 뒤의 것은 인터뷰 중에 더한 조사의 것이다.

**처음 조사의 주소**

- [AZ1] https://learn.microsoft.com/en-us/azure/search/search-how-to-index-sql-database
- [AZ2] https://learn.microsoft.com/en-us/azure/search/search-limits-quotas-capacity
- [AZ3] https://learn.microsoft.com/en-us/azure/search/cognitive-search-custom-skill-web-api
- [AZ4] https://learn.microsoft.com/en-us/azure/search/cognitive-search-concept-intro
- [AZ5] https://learn.microsoft.com/en-us/azure/search/search-how-to-define-index-projections
- [AZ6] https://learn.microsoft.com/en-us/azure/search/search-import-data-portal
- [AZ7] https://learn.microsoft.com/en-us/azure/search/cognitive-search-debug-session
- [AZ8] https://learn.microsoft.com/en-us/azure/search/index-sql-relational-data
- [KD1] https://docs.aws.amazon.com/kendra/latest/dg/data-source-database.html
- [KD2] https://docs.aws.amazon.com/kendra/latest/dg/data-source-postgresql.html
- [KD3] https://docs.aws.amazon.com/kendra/latest/dg/custom-document-enrichment.html
- [MS1] https://learn.microsoft.com/en-us/microsoft-365/copilot/connectors/mssql-deployment
- [MS2] https://learn.microsoft.com/en-us/microsoft-365/copilot/connectors/mssql-overview
- [CV1] https://docs.coveo.com/coveo-platform/index-content/connector-directory/database-source/index.md
- [CV2] https://docs.coveo.com/coveo-platform/index-content/connector-directory/database-source/database-source-xml-configuration-reference.md
- [CV3] https://docs.coveo.com/coveo-platform/index-content/connector-directory/database-source/xml-configuration-further-customization.md
- [CV4] https://docs.coveo.com/coveo-platform/index-content/manage-sources/source-updates/refresh-rescan-and-rebuild.md
- [CV5] https://docs.coveo.com/coveo-platform/index-content/indexing-pipeline-extensions/indexing-pipeline-extension-overview.md
- [CV6] https://docs.coveo.com/coveo-platform/index-content/indexing-pipeline-extensions/extensions-api/indexing-pipeline-extension-actiononerror.md
- [CV7] https://docs.coveo.com/coveo-platform/index-content/indexing-pipeline-extensions/extensions-api/document-object-python-api-reference.md
- [CV8] https://docs.coveo.com/coveo-platform/index-content/indexing-pipeline-extensions/coveo-indexing-pipeline.md
- [MF1] https://manifoldcf.apache.org/release/release-2.26/en_US/end-user-documentation.html
- [EL1] https://www.elastic.co/docs/reference/search-connectors/es-connectors-postgresql
- [EL2] https://www.elastic.co/docs/reference/search-connectors/es-connectors-mysql
- [EL3] https://www.elastic.co/docs/reference/search-connectors/es-connectors-ms-sql
- [EL4] https://www.elastic.co/docs/reference/search-connectors/es-connectors-oracle
- [EL5] https://www.elastic.co/docs/reference/search-connectors/content-syncs
- [EL6] https://www.elastic.co/docs/reference/search-connectors/es-sync-rules
- [EL7] https://www.elastic.co/docs/reference/search-connectors/es-connectors-security
- [EL8] https://www.elastic.co/docs/deploy-manage/security/secure-saved-objects
- [EL9] https://www.elastic.co/docs/manage-data/ingest/transform-enrich/ingest-pipelines
- [EL10] https://www.elastic.co/docs/reference/ingest-processor/drop-processor
- [EL11] https://www.elastic.co/docs/solutions/search/search-pipelines
- [EL12] https://www.elastic.co/blog/how-to-keep-elasticsearch-synchronized-with-a-relational-database-using-logstash
- [EL13] https://www.elastic.co/docs/reference/logstash/plugins/plugins-inputs-jdbc
- [AB1] https://raw.githubusercontent.com/airbytehq/airbyte/master/docs/platform/using-airbyte/core-concepts/sync-modes/incremental-append-deduped.md
- [AB2] https://raw.githubusercontent.com/airbytehq/airbyte/master/docs/integrations/sources/postgres.md
- [AB3] https://raw.githubusercontent.com/airbytehq/airbyte/master/docs/integrations/sources/postgres/postgres-troubleshooting.md
- [AB4] https://raw.githubusercontent.com/airbytehq/airbyte/master/docs/platform/understanding-airbyte/cdc.md
- [AB5] https://raw.githubusercontent.com/airbytehq/airbyte/master/docs/platform/deploying-airbyte/integrations/secrets.md
- [AB6] https://raw.githubusercontent.com/airbytehq/airbyte/master/docs/platform/connector-development/connector-specification-reference.md
- [AB7] https://raw.githubusercontent.com/airbytehq/airbyte/master/docs/platform/using-airbyte/mappings.md
- [AB8] https://raw.githubusercontent.com/airbytehq/airbyte/master/docs/platform/understanding-airbyte/airbyte-protocol.md
- [GC1] https://developers.google.com/workspace/cloud-search/docs/guides/database-connector
- [GL1] https://developers.glean.com/api-info/indexing/documents/bulk-indexing
- [GL2] https://developers.glean.com/api-info/indexing/datasource/test-datasource
- [SO1] https://solr.apache.org/guide/8_11/uploading-structured-data-store-data-with-the-data-import-handler.html
- [AL1] https://www.algolia.com/doc/guides/sending-and-managing-data/send-and-update-your-data/how-to/transform-your-data
- [LL1] https://developers.llamaindex.ai/python/framework/module_guides/loading/ingestion_pipeline/transformations/
- [UN1] https://docs.unstructured.io/open-source/ingestion/overview
- [MB1] https://raw.githubusercontent.com/metabase/metabase/master/docs/databases/encrypting-details-at-rest.md
- [MB2] https://raw.githubusercontent.com/metabase/metabase/master/docs/configuring-metabase/environment-variables.md
- [SS1] https://raw.githubusercontent.com/apache/superset/master/docs/admin_docs/configuration/configuring-superset.mdx
- [GF1] https://raw.githubusercontent.com/grafana/grafana/main/docs/sources/setup-grafana/configure-security/configure-database-encryption/_index.md
- [GF2] https://raw.githubusercontent.com/grafana/grafana/main/docs/sources/setup-grafana/configure-grafana/_index.md
- [GF3] https://grafana.com/developers/plugin-tools/how-to-guides/data-source-plugins/add-authentication-for-data-source-plugins
- [RD1] https://redash.io/help/open-source/admin-guide/secrets/
- [N81] https://docs.n8n.io/hosting/configuration/configuration-examples/encryption-key/
- [N82] https://docs.n8n.io/deploy/host-n8n/configure-n8n/security/rotate-encryption-keys
- [OX1] https://raw.githubusercontent.com/onyx-dot-app/onyx/main/backend/onyx/utils/encryption.py
- [OX2] https://raw.githubusercontent.com/onyx-dot-app/onyx/main/backend/ee/onyx/utils/encryption.py
- [DF1] https://docs.dify.ai/en/self-host/troubleshooting/common-issues
- [DF2] https://docs.dify.ai/en/self-host/configuration/environments

**인터뷰 중에 더한 조사의 주소** (나머지 표지는 위 목록에 있다)

- [AZ9] https://learn.microsoft.com/en-us/azure/search/search-howto-schedule-indexers
- [AZ10] https://learn.microsoft.com/en-us/azure/search/search-howto-run-reset-indexers
- [MS3] https://learn.microsoft.com/en-us/microsoft-365/copilot/connectors/deployment-overview
- [MS4] https://learn.microsoft.com/en-us/microsoft-365/copilot/connectors/manage-connector
- [MS5] https://learn.microsoft.com/en-us/microsoft-365/copilot/connectors/oraclesql-connector
- [CV9] https://docs.coveo.com/coveo-platform/index-content/manage-sources/source-updates/index.md
- [EL14] https://www.elastic.co/docs/reference/search-connectors/connectors-ui-in-kibana
- [AB9] https://raw.githubusercontent.com/airbytehq/airbyte/master/docs/platform/using-airbyte/core-concepts/sync-schedules.md
- [AB10] https://raw.githubusercontent.com/airbytehq/airbyte/master/docs/platform/operator-guides/refreshes.md
- [AB11] https://raw.githubusercontent.com/airbytehq/airbyte/master/docs/platform/operator-guides/clear.md

### 다른 제품의 첨부 색인 (원문을 확인했다. 번호는 이 절 끝의 목록이다)

- **따로 색인하는 쪽이 다수다.** 위키, 이슈, 메일의 커넥터는 첨부 하나를 검색 결과 하나로 따로 색인한다(Coveo 1~5, Elastic 7·8, Amazon 10~13, Glean 14~16, ManifoldCF 21, Onyx의 본문 밖 첨부 18·19). 본문에 합치는 것은 Microsoft의 Confluence 커넥터이고, 같은 회사의 Jira 커넥터는 첨부를 색인하지 않는다(9). Azure AI Search의 Blob 인덱서는 메일 파일을 문서 하나로 색인한다(22).
- **관계를 적는 자리.** 대개 메타데이터다. 정식 칸은 Coveo(글 아래에 접어 보이는 칸 셋과 부모의 메타데이터 복사, 1·4)와 Google Cloud Search(`containerName`, 17)뿐이었다.
- **부모를 지울 때.** 자식도 지운다고 적은 곳은 Google과, 조건을 붙인 Azure의 색인 투영(24)뿐이었다.
- **크기와 권한.** 크기 상한은 10MB에서 64MB였다. Glean의 Salesforce 파일은 여러 글에 딸리면 볼 수 있는 사람을 합집합으로 계산한다(14).
- **보고가 확인하지 못한 것.** Coveo의 SharePoint와 메일, Elastic의 SharePoint와 Outlook과 Salesforce, Glean의 Jira, ManifoldCF의 SharePoint, Kendra의 문서 넷이다. docs.onyx.app과 docs.coveo.com의 페이지에 `llms.txt`를 안내하는 줄이 있었으나 따르지 않았다.

보고가 든 주소다.

1. https://docs.coveo.com/en/2107/
2. https://docs.coveo.com/en/1530/ , https://docs.coveo.com/en/1655/
3. https://docs.coveo.com/en/1052/
4. https://docs.coveo.com/en/2718/ , https://docs.coveo.com/en/1884/
5. https://docs.coveo.com/en/57/
6. https://docs.coveo.com/en/171/
7. https://www.elastic.co/docs/reference/search-connectors/es-connectors-confluence
8. https://github.com/elastic/connectors/tree/main/app/connectors_service/connectors/sources (atlassian/confluence/datasource.py, atlassian/jira/datasource.py, servicenow/datasource.py)
9. https://learn.microsoft.com/en-us/microsoft-365/copilot/connectors/confluence-cloud-overview , 같은 경로의 jira-cloud-overview , servicenow-knowledge-overview
10. https://docs.aws.amazon.com/amazonq/latest/qbusiness-ug/connector-doc-crawl.html
11. https://docs.aws.amazon.com/kendra/latest/dg/data-source-v2-confluence.html
12. https://docs.aws.amazon.com/amazonq/latest/qbusiness-ug/confluence-cloud-field-mappings.html
13. https://docs.aws.amazon.com/amazonq/latest/qbusiness-ug/confluence-cloud-user-management.html
14. https://docs.glean.com/connectors/native/salesforce/salesforce-index-attachment
15. https://docs.glean.com/connectors/native/confluence/about
16. https://github.com/gleanwork/open-api/blob/main/overlayed_specs/glean-indexing-api-specs.yaml (DocumentDefinition)
17. https://developers.google.com/workspace/cloud-search/docs/reference/rest/v1/indexing.datasources.items
18. https://github.com/onyx-dot-app/onyx/blob/main/backend/onyx/connectors/confluence/connector.py
19. https://docs.onyx.app/admins/connectors/official/confluence
20. https://docs.onyx.app/admins/connectors/official/jira
21. https://github.com/apache/manifoldcf/tree/trunk/connectors (email의 EmailConnector.java, confluence-v6의 ConfluenceRepositoryConnector.java), https://manifoldcf.apache.org/release/release-2.28/en_US/end-user-documentation.html
22. https://learn.microsoft.com/en-us/azure/search/search-how-to-index-azure-blob-storage
23. https://learn.microsoft.com/en-us/azure/search/search-how-to-index-sharepoint-online
24. https://learn.microsoft.com/en-us/azure/search/search-how-to-define-index-projections

### 옛 뜻으로 남은 말 (코드와 문서를 읽었다. 합의 요약을 올리기 전에 찾았다)

- **원본을 내는 코드.** `src/rag_engine/app/original.py` 77행은 밀어 넣는 원천인지로 갈라, 변환을 켠 가져오는 원천은 저장본이 있어도 원천을 다시 읽는다. `transform-step`이 고칠 자리로 그 계획에 적었다.
- **앞선 ADR.** ADR 0021의 47행이 고르지 않은 변환의 모양을 이번에 골랐고, ADR 0022의 26행이 새 일정의 규칙과 어긋난다. 찾은 자리는 아래 "반영한 것"의 포인터가 되었다.
- **헌법의 비밀 값 문장.** `docs/constitution/operations.md` 99행은 비밀 값을 `.env`나 설치 환경의 비밀 저장소에만 둔다고 적는다. 이 저장소에 두는 개발용 값의 규칙으로 읽어 고치지 않기로 했고, 합의 요약 11절에서 확인받았다.
- **보고의 한계.** 많이 걸린 말(첨부 92줄, db-source 40줄, 연결 문자열 31줄)은 한 줄씩 다 읽지 않았다고 적었다. 문서를 쓴 뒤 이 세션이 다시 찾은 결과는 아래 "옛 말 잔존"에 있다.

### 데이터베이스 넷에 붙여 잰 것

스크립트와 출력과 판정은 `.scratch/db-source/probes/sql-drivers/`에 있고(`README.md`가 판정, `run_out.txt`가 출력), 요지는 아래 합의 요약 6절과 같다. 인터뷰의 선택지에 어림으로 적은 것 셋이 재 보니 달랐고, 합의 요약에서 바로잡아 확인받았다.

### 목록 하나가 한 시점의 모습인지 (셀프 리뷰를 기다리며 확인했다. 서브에이전트가 공식 문서의 원문을 읽었다)

SELECT 하나를 몇 분에 걸쳐 끊어 받는 동안 다른 사람이 같은 표를 고치면 그 목록이 어떻게 되는지를 물었다.

- **PostgreSQL.** SQL 문이 시작된 때의 모습을 끝까지 본다. 전문을 읽었다. https://www.postgresql.org/docs/current/transaction-iso.html
- **MariaDB와 MySQL의 InnoDB 표.** 처음 격리 수준(REPEATABLE READ)에서는 첫 읽기가 만든 때의 모습을 끝까지 보고, 그 뒤에 저장된 다른 사람의 변경은 보이지 않는다. InnoDB가 아닌 표는 확인하지 않았다. 두 문서의 전문을 읽었다. https://mariadb.com/docs/server/reference/sql-statements/administrative-sql-statements/set-commands/set-transaction , https://dev.mysql.com/doc/refman/8.4/en/innodb-consistent-read.html
- **Oracle.** SQL 문이 열린 때의 모습을 끝까지 본다. 오래 도는 조회는 데이터베이스가 옛 내용을 지우면 "snapshot too old" 오류로 끝날 수 있다. 앞의 39,900자쯤을 읽었고 이 내용은 그 안에 있다. https://docs.oracle.com/en/database/oracle/oracle-database/26/cncpt/data-concurrency-and-consistency.html
- **SQL Server.** 처음 격리 수준(READ COMMITTED)에서는 데이터베이스의 설정 `READ_COMMITTED_SNAPSHOT`에 따라 다르다. 켜져 있으면 SQL 문이 시작된 때의 모습을 본다. 꺼져 있으면, 색인을 훑는 동안 다른 사람이 그 색인의 키 칼럼을 바꾼 행이 두 번 나오거나 아예 나오지 않을 수 있다. 꺼진 것이 SQL Server와 Azure SQL Managed Instance의 처음 값이고, 켜진 것이 Azure SQL Database의 처음 값이다. 키 칼럼이 바뀌지 않는 수정과 색인이 없는 표에서도 그런지는 읽은 데까지에서 찾지 못했다. 앞의 39,851자를 읽었고 이 내용은 그 안에 있다. https://learn.microsoft.com/en-us/sql/relational-databases/sql-server-transaction-locking-and-row-versioning-guide?view=sql-server-ver17

### 지우기 전에 다시 확인하는 선례 (승인 화면을 올리기 전에 확인했다)

SQL Server의 목록을 어떻게 다룰지 묻기 전에, 목록에서 보이지 않는 항목을 다른 제품이 바로 지우는지를 웹에서 찾았다. 앞의 셋은 서브에이전트가 원문을 읽었고 마지막은 웹 검색 요약이다.

- **다시 물어보고 지운다: StackOne의 데이터 동기화.** 동기화가 더 찾지 못한 레코드를 ID로 한 번 더 읽어, 없거나 동기화의 범위를 벗어났을 때만 삭제로 알린다. 레코드마다 호출이 하나씩 든다. ID로 하나를 읽을 수 있는 커넥터에만 이 설정이 나타난다. 처음부터 켜져 있는지는 적혀 있지 않다. 전문을 읽었다. https://www.stackone.com/changelog/data-sync-verify-deletions/
- **여러 번 확인하고 지운다: SharePoint Server 2010의 검색.** 파일이 없거나 접근이 거부된 항목은 그 오류가 연속 30번을 넘고 첫 오류에서 720시간이 지나야 지운다(둘 다 처음 값). 전문을 읽었다. https://learn.microsoft.com/en-us/archive/blogs/tothesharepoint/managing-crawl-deletion-policies-for-sharepoint-server-2010
- **따로 다루지 않는다: Fivetran의 SQL Server 커넥터.** SQL Server의 처음 격리 수준(READ COMMITTED)으로 읽고, 한 트랜잭션에서 SELECT를 두 번 돌리지 않으므로 다시 읽은 결과가 달라지는 일은 생길 수 없다고 적는다. SELECT 하나가 색인을 훑는 동안 행이 빠지거나 두 번 나오는 경우(앞 절의 SQL Server)는 읽은 데까지에서 찾지 못했고, `READ_COMMITTED_SNAPSHOT`을 켜라는 안내도 없었다. 75,014자 가운데 앞의 39,934자를 읽었다. https://fivetran.com/docs/connectors/databases/sql-server
- **데이터베이스의 설정을 권한다: Google Cloud Data Fusion의 복제.** 스냅숏 격리를 이미 켜 둔 SQL Server에서는 그것으로 읽으라고 권한다. 웹 검색 요약이고 원문을 읽지 않았다. https://docs.cloud.google.com/data-fusion/docs/concepts/replication-isolation-levels

### 데이터베이스의 오류 글을 보이는 선례 (웹 검색 요약이고 원문을 끝까지 읽지 않았다)

- Metabase(https://www.metabase.com/docs/latest/troubleshooting-guide/error-message)와 Superset(https://superset.apache.org/docs/using-superset/issue-codes)은 SQL을 쓰는 화면에 그대로 보인다.
- Azure AI Search(https://learn.microsoft.com/azure/search/search-indexer-troubleshooting)는 실행 기록에 남긴다.
- OWASP(https://cheatsheetseries.owasp.org/cheatsheets/Error_Handling_Cheat_Sheet.html)는 일반 이용자에게 보이지 말고 서버의 로그에 남기라고 권한다.

## 물은 것과 답

질문은 `AskUserQuestion`으로 올렸다. 호출은 열두 번이고 질문은 서른아홉이다(넷, 넷, 둘, 셋, 셋, 넷, 넷, 넷, 셋, 넷, 둘, 둘). 일곱째 호출의 넷은 답을 받기 전에 세션이 끊겨 거절로 남았고 여덟째에 다시 올렸으므로, 답을 받은 질문은 서른다섯이다. 질문 글과 선택지의 라벨과 설명은 두 기록에서 `tools/extract_asks.py asks`로 꺼내 글자 그대로 옮겼고, 사용자가 고른 것은 `> 사용자:` 줄에 적는다. 설명은 이 세션이 쓴 글이다. 고른 선택지의 설명은 인용 줄에만 적는다. 시각은 UTC다.

앞의 호출에서 쓴 말 가운데 뒤에 이름이 바뀐 것이 있다. "전체 대조"는 전체 동기화, "빠른 갱신"은 변경분 동기화가 되었고(호출 10의 질문 1), "페이징"은 "쪽을 나눠 받기", "매핑"은 "칼럼 고르기"로 적기로 했다.

### 호출 1 (질문 넷, 12-22 21:18)

호출 곁의 본문에는 조사 넷 가운데 셋이 돌아와 드라이버와 상관없는 질문부터 올린다는 말, 확인한 사실 넷(동기화는 목록 전체를 내고 어디까지 읽었는지 저장하는 자리가 없다, 내용이 같으면 변경 확인값만 고친다, 받는 형식은 확장자 셋이고 일반 글과 HTML의 파서가 없다, 문서에 부모와 자식의 칸이 없고 검색 결과에는 메타데이터 칸이 있다), 변경 확인값과 기준 칼럼의 풀이, 첨부를 별도 문서로 색인하는 데이터베이스 커넥터를 찾지 못했다는 선례, 커밋과 시험의 차례를 조율하는 세션을 따르겠다는 알림을 적었다.

**질문 1 (바뀐 글 찾기).** "SQL 원천에서 그사이 바뀌거나 지워진 글을 어떻게 알아낼까요?"

- "매번 목록 전체를 대조 (Recommended)": 동기화 때마다 글의 ID와 변경 확인값만 전부 읽어 앞서 받은 값과 견주고, 달라진 글만 본문을 다시 받습니다. 목록에서 사라진 글은 지워진 것으로 봅니다. 지금 커넥터 인터페이스 그대로여서 서버의 동기화를 고치지 않고, 원천에서 행을 아예 지운 경우도 놓치지 않습니다. Elastic의 데이터베이스 커넥터, Glean, Coveo의 전체 훑기가 이 방식입니다. 값: 글이 수십만에서 수백만 건이면 동기화 때마다 ID 전체를 읽습니다(본문은 읽지 않습니다).
- "기준 칼럼 뒤만 읽기도 함께": 평소에는 갱신 시각 같은 기준 칼럼이 지난 동기화보다 뒤인 글만 읽고, 따로 정한 주기로 목록 전체를 대조합니다. Azure AI Search, Microsoft, Coveo가 이 둘을 함께 둡니다. 큰 표에서 평소 동기화가 가볍습니다. 값: 커넥터 인터페이스에 메서드를 더하고(ADR 0012가 나중에 더할 수 있다고 적어 둔 것입니다) 원천마다 어디까지 읽었는지를 저장해야 합니다. 같은 시각에 바뀐 글과 늦게 커밋된 글을 놓치는 문제(Azure 문서는 rowversion이 아니면 놓칠 수 있다고 적습니다)와, 지운 글을 전체 대조 때까지 모르는 문제도 함께 풀어야 합니다.

> 사용자(직접 입력): "2가지 방식 다 지원하는건 안되나?"

**질문 2 (변경 확인값).** "글이 바뀌었는지 가리는 값(변경 확인값)을 SQL 원천에서는 무엇으로 만들까요?"

- "언제나 행 전체": 기준 칼럼을 받지 않고, 동기화 때마다 모든 글의 모든 칼럼을 읽어 해시를 만듭니다. 설정이 가장 단순하고 놓치는 변경이 없습니다. 값: 글이 많고 본문이 길수록 동기화 때마다 원천 데이터베이스가 표 전체를 본문까지 읽습니다.
- "기준 칼럼만": 운영자가 기준 칼럼을 반드시 고르고 그 값만 확인값으로 씁니다. Amazon Kendra의 변경 감지 칼럼이 이 방식입니다. 동기화가 가장 가볍습니다. 값: 기준 칼럼이 없는 표는 원천으로 만들 수 없고, 권한이나 시행일 칼럼만 바뀐 글은 기준 칼럼도 함께 바뀌어야만 반영됩니다.

> 사용자: "기준 칼럼, 없으면 행 전체 (Recommended)" — 설명: 운영자가 갱신 시각이나 rowversion 같은 기준 칼럼을 고르면, 그 값에 제목·메타데이터·시행일·볼 수 있는 대상 칼럼의 값을 묶어 확인값을 만듭니다(본문은 읽지 않습니다). 기준 칼럼을 고르지 않은 원천은 동기화 때마다 본문까지 모든 칼럼을 읽어 해시(내용이 조금이라도 다르면 달라지는 짧은 값)를 만듭니다. 기준 칼럼이 없는 표도 받을 수 있고, 권한이나 시행일만 바뀐 글도 잡습니다. 값: 기준 칼럼을 고른 원천에서, 기준 칼럼은 그대로 둔 채 본문만 바꾼 글은 '모두 다시 읽기'를 켠 동기화가 돌 때까지 반영되지 않습니다.

**질문 3 (본문 HTML).** "게시글 본문에 섞인 HTML은 누가 읽을까요?"

- "서버가 HTML을 읽는다 (Recommended)": 원천을 만들 때 본문이 일반 글인지 HTML인지 고르고, 서버에 두 형식을 읽는 파서를 더합니다. HTML 본문의 제목, 문단, 표, 목록이 구조대로 조각이 되고 태그는 색인되지 않습니다. 변환 플러그인을 깔지 않아도 웹 편집기로 쓴 게시글을 바로 수집합니다. Coveo가 본문의 형식을 지정받아 스스로 변환하는 방식과 같습니다. 변환 플러그인의 예시는 설치처마다 다른 정리(예: 본문마다 붙는 정해진 머리말이나 서명 영역 지우기)로 냅니다. 값: 파서 둘을 짓고 시험해야 합니다.

> 사용자: "예시 플러그인이 정리한다" — 설명: 기능 계획에 적힌 대로입니다. 서버는 본문을 일반 글로만 읽고, HTML 태그를 떼는 일은 제품이 함께 내는 변환 플러그인 예시가 맡습니다. Solr가 HTML을 떼는 변환기를 따로 두는 방식과 같습니다. 서버가 짓는 파서가 하나로 줄어듭니다. 값: 본문이 HTML인 설치는 그 플러그인을 켜야 하고, 켜지 않으면 태그가 글과 함께 색인됩니다. 표의 행과 열은 글로 풀려 구조가 사라집니다.

**질문 4 (첨부 문서).** "게시글에 딸린 첨부 파일을 문서로 어떻게 둘까요?"

- "별도 문서, 관계는 메타데이터 (Recommended)": 첨부 파일마다 문서 하나를 만들고, 키를 '글의 키/첨부 이름' 꼴로 지으며, 메타데이터에 부모 글의 키와 제목을 싣습니다. 첨부는 글의 메타데이터를 물려받고, 글이 목록에서 사라지면 첨부도 함께 사라져 지워집니다. 검색 결과에는 이미 메타데이터 칸이 있어 검색 도구의 형식과 색인 형식을 바꾸지 않습니다. 첨부의 쪽 번호가 근거 위치로 그대로 남습니다. 값: 관리자 페이지의 문서 목록에서 글과 첨부가 따로따로 줄로 보이고, 클라이언트는 메타데이터를 읽어야 어느 글의 첨부인지 압니다.
- "별도 문서, 관계를 정식 칸으로": 첨부 파일마다 문서 하나를 만드는 것은 같고, 문서에 부모 문서를 가리키는 칸을 새로 둡니다. 검색 결과와 문서 조회에 부모 글을 가리키는 칸이 나가고, 관리자 페이지에서 글 아래에 첨부를 묶어 보일 수 있습니다. 값: 문서 표, 검색 도구의 형식, 관리 API에 칸이 늘고(칸을 더하는 것이라 버전의 가운데 자리를 올립니다) 화면과 시험이 함께 늘어납니다.
- "글 본문에 이어 붙여 한 문서": 첨부에서 뽑은 글을 게시글 본문 뒤에 붙여 문서 하나로 만듭니다. Coveo와 Azure AI Search가 이 방식이고, 검색 결과가 글 하나로 모입니다. 값: 지금 수집은 문서 하나를 한 가지 형식의 바이트로 받아 파서 하나가 읽으므로, 형식이 다른 첨부(PDF, HWPX)를 한 문서에 합치려면 수집의 차례를 크게 고쳐야 합니다. 근거 위치의 쪽 번호도 어느 파일의 쪽인지 가를 수 없게 됩니다.

> 사용자(직접 입력): "보통 어떤식으로 해?"

질문 1의 답은 둘 다 지원할 수 없느냐는 되물음이다. 둘째 선택지가 바로 그 안이었는데 라벨이 그렇게 읽히지 않았다. 호출 2의 질문 1에서 라벨을 "둘 다 짓는다"로 고쳐 다시 물었다. 질문 4의 답은 보통 어떻게 하는지 되물은 것이다. 첨부를 다루는 다른 제품의 조사를 서브에이전트에게 맡기고 호출 3의 질문 2에서 다시 물었다.

### 호출 2 (질문 넷, 12-22 21:36)

호출 곁의 본문에는 앞의 되물음에 대한 답(둘 다 지을 수 있다), 처음에 하나만 추천한 까닭(기준 칼럼을 고르면 전체 대조도 본문을 읽지 않는다. 100만 건의 목록은 27초쯤에 메모리 250MB쯤이다. `.scratch/source-sync/probes/endless-list/probe_out_linux.txt`의 1초에 37,527건과 항목 하나에 252바이트로 셈했고, 원천 데이터베이스가 SELECT를 도는 시간은 재지 않았다), 서버의 파서는 일반 글 하나만 더한다는 말, 첨부는 조사한 뒤 다시 올린다는 말, BLOB과 암호화 열쇠와 변환 플러그인의 풀이, 비밀번호는 저장한 뒤 화면과 응답과 진단 묶음과 로그에 싣지 않는다는 말을 적었다.

**질문 1 (바뀐 글 찾기).** "바뀐 글을 찾는 두 방식(매번 목록 전체를 대조, 기준 칼럼이 지난번보다 뒤인 글만 읽기) 가운데 이 기능에서 어디까지 지을까요?"

- "전체 대조만 짓고 빠른 갱신은 미룬다 (Recommended)": 이 기능은 동기화 때마다 글의 ID와 변경 확인값을 전부 읽어 견주는 방식 하나만 짓습니다. 본문은 바뀐 글만 받습니다. 기준 칼럼 뒤만 읽는 빠른 갱신은 커넥터 인터페이스에 더할 자리만 남겨 두고(ADR 0012가 이미 적어 둔 자리입니다), 표가 커서 동기화가 무겁다는 설치가 나오면 따로 짓습니다. 글 100만 건에서 서버가 목록을 받는 데 27초쯤, 메모리 250MB쯤입니다(앞 기능의 프로브가 잰 값으로 셈했고, 원천 데이터베이스가 SELECT를 도는 시간은 재지 않았습니다). 값: 수백만 건이 넘는 표는 동기화 한 번이 무거워 주기를 길게 잡아야 합니다.
- "둘 다 짓는다": 전체 대조를 기본으로 두고, 운영자가 원천 설정에서 빠른 갱신을 켜면 평소 동기화는 기준 칼럼이 지난번보다 뒤인 글만 읽습니다. 전체 대조는 따로 정한 일정(예: 매일 밤)으로 돌아 지워진 글과 놓친 글을 잡습니다. 킥오프 입력이 적은 모습이고 Azure AI Search, Microsoft, Coveo가 둘을 함께 둡니다. 값: 커넥터 인터페이스에 메서드를 하나 더하고(둘째 자리를 올립니다), 원천마다 어디까지 읽었는지를 저장하며, 원천의 일정이 둘이 되고 동기화 화면과 기록에도 두 종류의 구분이 생깁니다. 지운 글은 전체 대조가 돌 때까지 검색에 남습니다. 같은 시각에 바뀐 글과 늦게 커밋된 글을 놓치지 않도록 지난번보다 조금 앞에서부터 겹쳐 읽는 장치도 지어야 합니다.

> 사용자(직접 입력): "B로 하는데 삭제된 글도 기준칼럼이 있으면 빠른 갱신이 가능한거 아니야? 예를 들어 삭제 날짜 칼럼이라던지 삭제 여부 칼럼이라던지. 그리고 스케줄러에서 동기화를 할 때 전체 갱신인지 증분 갱신인지? 조사 더 해봐. 아니면 뭐가 나은지 너가 생각해서 알려줘"

**질문 2 (첨부 종류).** "게시글의 첨부를 어디에서 읽어 오는 것까지 이 기능에서 지을까요? (첨부 표를 따로 읽는 1:N 첨부는 어느 쪽을 고르셔도 짓습니다.)"

- "파일 경로와 BLOB (Recommended)": 첨부 칼럼에 파일 경로가 든 경우와 파일 내용 자체가 든 경우(BLOB)를 받습니다. 경로는 서버 폴더 원천과 같은 방식으로, 서버에 붙인 폴더(기본 /sources) 아래에서만 읽습니다. BLOB은 글을 읽는 그 데이터베이스 연결로 읽습니다. 둘 다 새 접속 통로가 생기지 않습니다. URL로 내려받는 첨부는 미룹니다. 값: BLOB을 읽는 방식이 DBMS마다 달라 DBMS마다 시험이 늘고, 크기 상한(기본 100MB)을 넘는 첨부는 건너뜁니다.
- "파일 경로만": 기능 계획의 수락 기준에 적힌 만큼만 짓습니다. BLOB과 URL은 요구가 생기면 더합니다. 값: 첨부를 데이터베이스 안에 넣어 두는 설치는 첨부를 수집하지 못합니다.

> 사용자: "파일 경로, BLOB, URL 모두" — 설명: 킥오프 입력의 표에 있던 셋을 모두 짓습니다. URL은 서버가 사내 시스템에 HTTP로 접속해 내려받습니다. 값: 내려받을 때 쓰는 인증 정보(토큰)를 따로 보관해야 하고, 행에 적힌 주소가 서버를 엉뚱한 내부 주소에 접속하게 만들지 못하도록 허용할 주소 목록이 필요하며, 내려받기의 시간·크기 제한과 바뀌었는지 확인하는 방법도 정해야 합니다.

**질문 3 (비밀번호 보관).** "SQL 원천에 붙을 때 쓰는 데이터베이스 비밀번호를 어떻게 보관할까요?"

- "암호화해 저장, 열쇠는 서버가 만든다": 서버가 처음 뜰 때 열쇠를 스스로 만들어 데이터 볼륨에 파일로 둡니다. 설치 단계가 늘지 않습니다. n8n과 Dify가 이 방식입니다. 값: 열쇠가 서버의 데이터와 같은 볼륨에 있어, 볼륨이나 그것을 담은 백업이 통째로 새면 비밀번호도 함께 풀립니다. 데이터베이스만 따로 샌 경우만 막습니다. 열쇠 파일을 백업에 담을지도 정해야 합니다.
- "저장하지 않고 이름만 적는다": 비밀번호는 운영자가 .env에 직접 적고, 원천 설정에는 그 값의 이름만 적습니다. 데이터베이스와 백업에 비밀번호가 아예 없고 암호화 코드와 열쇠도 필요 없습니다. Amazon Kendra와 Logstash가 이런 식입니다. 값: 화면에서 비밀번호를 넣을 수 없고, SQL 원천을 더하거나 비밀번호를 바꿀 때마다 .env를 고치고 서버와 작업자를 다시 띄워야 합니다. 킥오프 입력의 '암호화해서 저장한다'와 다릅니다.
- "암호화 없이 저장": 원천 설정에 그대로 저장하고 화면과 응답에서만 가립니다. 가장 단순하고, 이 서버의 서명 키가 지금 이렇게 저장됩니다(ADR 0028에서 백업에 그대로 담기로 하셨습니다). Airbyte의 기본값과 Onyx 무료판이 이 방식입니다. 값: 백업 파일이나 데이터베이스가 새면 고객사 데이터베이스의 비밀번호가 그대로 드러납니다. 서명 키는 이 서버의 로그인만 지어낼 수 있지만 이 비밀번호는 다른 시스템의 문을 엽니다. 킥오프 입력의 '암호화해서 저장한다'와 다릅니다.

> 사용자: "암호화해 저장, 열쇠는 .env에 (Recommended)" — 설명: 운영자가 화면에서 비밀번호를 넣으면 서버가 암호화해 데이터베이스에 저장합니다. 열쇠는 운영자가 설치할 때 명령으로 만들어 .env에 둡니다. 백업 파일은 .env를 담지 않으므로 백업이나 데이터베이스가 새도 비밀번호는 새지 않습니다. 열쇠를 넣지 않은 설치는 그대로 돌고 SQL 원천을 만들 때만 열쇠를 먼저 넣으라는 안내를 받습니다. Metabase, Superset, Redash, Kibana가 이 방식입니다. 값: 설치 단계가 하나 늘고, .env를 잃으면 비밀번호를 다시 넣어야 하며, 열쇠를 바꾸는 명령도 지어야 합니다.

**질문 4 (변환 모양).** "변환 플러그인이 받는 것과 돌려주는 것의 모양을 어떻게 정할까요?"

- "하나를 받아 여럿까지": 킥오프 입력의 표현대로 변환이 문서 여럿을 돌려줄 수 있습니다. 행 하나를 여러 문서로 나누는 규칙을 변환에 담을 수 있습니다. Algolia와 LlamaIndex가 이 모양입니다. 값: 커넥터의 목록에 없는 문서가 생기므로 서버가 '원천의 항목 하나에서 나온 문서들'을 따로 기억해야 하고, 변환이 내는 문서 수가 줄면 남은 문서를 지우는 규칙과 원본 내려받기가 무엇을 내줄지도 정해야 합니다. 동기화를 그만큼 고칩니다.

> 사용자: "하나를 받아 하나, 또는 넣지 않기 (Recommended)" — 설명: 변환은 커넥터가 읽은 항목 하나(내용, 형식, 제목과 메타데이터)를 받아 고친 항목 하나를 돌려주거나 '넣지 않는다'고 답합니다. 문서의 수와 키가 커넥터의 목록과 늘 같아서, 목록을 대조해 지운 글을 찾고 다시 받을 때 내용을 대조하는 지금 동기화가 그대로 섭니다. HTML 정리, 암호화된 첨부 풀기, 문서관리시스템에서 첨부 내려받기는 이 모양으로 됩니다. Coveo, Amazon Kendra, Solr가 이 모양입니다. 값: 킥오프 입력의 예시 가운데 '행 하나를 여러 문서로 나누기'는 변환으로 못 하고, 운영자가 SQL에서 행을 나눠 내야 합니다.

질문 1의 답은 둘 다 짓는다(B)로 읽었다. 함께 물은 둘(삭제 날짜나 삭제 여부 칼럼이 있으면 지운 글도 바로 알 수 있지 않느냐, 일정이 돌 때 전체인지 증분인지)은 선례를 더 조사해 호출 3의 본문에서 답하고 호출 4에서 물었다.

### 호출 3 (질문 둘, 12-22 22:00)

질문 1은 호출 2의 질문 4를 다시 물은 것이다. 사용자가 답을 고른 뒤 둘 다 지원할 수 없는지 물었다(아래 "인터뷰 사이에 사용자가 물은 것").

호출 곁의 본문에는 호출 2에서 고른 것 넷의 정리와 답 넷을 적었다. 첫째, 삭제 표시 칼럼이 있으면 지운 글을 바로 안다. 앞의 설명("지운 글은 전체 대조가 돌 때까지 검색에 남습니다")이 너무 넓었다고 바로잡고, 경우 셋(표시만 하고 행을 남김, 행을 아예 지움, 조건에서 빠짐)을 표로 갈랐다. 표시를 바꿀 때 기준 칼럼도 함께 바뀌어야 하고, 빼야 할 글은 WHERE가 아니라 표시 칼럼으로 내야 한다. 둘째, 일정을 둘로 두자고 제안하고 까닭과 다른 길 둘을 적었다. 겹치면 전체 대조가 기다린다. 셋째, 변환이 여럿을 돌려주는 것은 둘 다 지원할 수 있으나 그 값은 서버의 동기화가 치른다. 넷째, 첨부의 선례다.

**질문 1 (변환 모양).** "변환 플러그인이 문서를 여럿 돌려주는 것까지 이 기능에서 지을까요?"

- "하나까지만 짓고 여럿은 나중에 더한다 (Recommended)": 이 기능의 변환은 읽은 항목 하나를 받아 고친 항목 하나를 돌려주거나 '넣지 않는다'고 답합니다. 여럿을 돌려주는 것은 그것이 필요한 설치가 나오면 인터페이스에 메서드를 하나 더해 엽니다. 더하는 것이라 그때 이미 만든 플러그인은 고치지 않아도 됩니다. 그동안 '행 하나를 여러 문서로 나누기'는 운영자가 SQL에서 행을 나눠 내거나 설치처가 커넥터 플러그인을 만들어 할 수 있습니다. HTML 정리, 암호화된 첨부 풀기, 문서관리시스템에서 첨부 내려받기는 이 모양으로 됩니다. Coveo, Amazon Kendra, Solr가 이 모양입니다. 값: 나누는 규칙을 변환 플러그인 하나에 담을 수는 없습니다.
- "모양만 여럿으로 내고 서버는 하나까지 받는다": 플러그인은 처음부터 문서의 목록을 돌려주는 모양으로 쓰고, 서버는 이번에는 둘 이상이 오면 그 항목을 실패로 기록합니다. 나중에 여럿을 열 때 인터페이스는 그대로 두고 서버만 고칩니다. 값: 인터페이스가 약속한 것과 실제 동작이 달라 플러그인을 만드는 사람이 헷갈리고, 여럿을 받을 때 필요한 칸(문서마다의 키 등)을 쓰는 곳 없이 지금 정해야 해서 나중에 맞지 않을 수 있습니다.

> 사용자: "지금 여럿까지 짓는다" — 설명: 변환이 문서를 0개, 1개, 여러 개 돌려줄 수 있습니다. 하나만 돌려주는 플러그인도 그대로 쓸 수 있어 두 모양을 다 지원하는 안입니다. Algolia와 LlamaIndex가 이 모양입니다. 값: 서버의 동기화를 크게 고칩니다. 커넥터의 목록에 없는 문서가 생기므로 '원천의 항목 하나에서 나온 문서들'을 기억하는 칸을 더하고, 변환이 내는 문서 수가 줄면 남은 문서를 지우는 규칙, 다시 받을 때 내용을 대조하는 기준, 원본 내려받기가 무엇을 내줄지를 새로 정해야 합니다. 지금 이것을 쓸 설치는 정해져 있지 않습니다.

**질문 2 (첨부 문서).** "게시글의 첨부를 문서로 어떻게 두고, 글과의 관계를 어디에 적을까요?"

- "별도 문서, 관계는 메타데이터에 (Recommended)": 첨부 하나가 문서 하나가 되고, 첨부 문서의 메타데이터에 부모 글의 키와 제목을 적습니다. 글의 메타데이터와 볼 수 있는 대상은 커넥터가 첨부에 복사하고, 글이 지워지면 커넥터의 목록에서 첨부도 함께 빠져 지워집니다. 검색 결과에는 메타데이터 칸이 이미 있어 계약을 바꾸지 않습니다. Elastic, Amazon, Onyx, ManifoldCF가 이 방식입니다. 값: 관리자 화면의 문서 목록에 글과 첨부가 따로 한 줄씩 보이고, 글과 첨부를 묶어 보려면 클라이언트가 메타데이터를 읽어야 합니다. 빠른 갱신에서는 살아 있는 글에서 첨부만 뺀 경우를 바로 알지 못하고 전체 대조가 돌 때 지웁니다. 나중에 정식 칸을 더하는 것은 막히지 않습니다.
- "글 본문에 합쳐 한 문서": 첨부에서 뽑은 글을 게시글 본문 뒤에 이어 붙여 문서 하나로 색인합니다. 검색 결과가 늘 게시글 단위로 나옵니다. Microsoft의 Confluence 커넥터와 Azure AI Search가 이 방식입니다. 값: 킥오프 입력의 '첨부는 행의 자식 문서로 둔다'와 다릅니다. 형식이 다른 파일 여럿을 한 문서로 읽도록 수집 차례를 크게 고쳐야 하고, 검색 결과가 어느 첨부의 몇 쪽인지 가리키기 어려우며, 첨부 하나만 바뀌어도 글 전체를 다시 색인합니다.

> 사용자: "별도 문서, 관계를 정식 칸으로" — 설명: 문서에 '부모 문서' 칸을 새로 두고 커넥터가 첨부마다 부모 글을 알려 줍니다. 글이 바뀌거나 지워지면 서버가 그 글의 첨부를 바로 맞추고(빠른 갱신에서도), 관리자 화면이 글 아래에 첨부를 묶어 보이며, 검색 결과와 문서 조회에도 부모 문서 칸이 실립니다. Coveo와 Google Cloud Search가 이 방식입니다. 값: 커넥터 인터페이스와 검색 도구 형식에 칸이 늘어 둘 다 둘째 자리를 올리고, 문서 표와 동기화와 문서 화면을 고칩니다. 화면을 다시 그려야 합니다.

### 호출 4 (질문 셋, 12-22 22:12)

호출 곁의 본문에는 삭제 표시와 일정의 선례(더 조사한 것), ADR 0023이 이 설계에 넘긴 물음의 배경, 기능을 나눌지는 끝에 묻겠다는 말, 그리고 문서에 칸 둘(어느 항목에서 나왔는지, 부모 문서)을 두겠다는 말을 적었다. 그 두 칸은 합의 요약과 ADR 0041에서 '부모 문서' 칸 하나와 관계의 종류 둘(첨부, 나뉜 문서)로 합쳤다.

**질문 1 (동기화 일정).** "빠른 갱신을 켠 원천에서, 일정이 돌 때 전체 대조와 빠른 갱신을 어떻게 나눠 돌릴까요?"

- "일정은 하나, 전체 대조는 손으로": 빠른 갱신을 켠 원천의 일정은 늘 빠른 갱신만 돌고, 전체 대조는 운영자가 '지금 동기화'에서 손으로 돌립니다. 화면과 일정이 지금 그대로입니다. Azure AI Search, Amazon Kendra, Airbyte, Logstash가 이런 식입니다. 값: 행을 아예 지운 글과 빠른 갱신이 놓친 글은 운영자가 전체 대조를 돌릴 때까지 검색에 남습니다. '원천에서 지운 문서는 색인에서도 지운다'는 원칙을 운영자의 손에 맡기게 됩니다.
- "일정은 하나, 하루 한 번은 전체 대조": 일정은 하나만 두고, 마지막 전체 대조가 하루를 넘긴 뒤의 첫 회차를 서버가 스스로 전체 대조로 돌립니다. 화면이 단순하고 지운 글이 하루 안에 정리됩니다. 값: 무거운 전체 대조가 도는 시각을 운영자가 정하지 못해 업무 시간에 돌 수 있습니다. 조사한 제품 가운데 이 방식은 없었습니다.

> 사용자: "일정을 둘로 둔다 (Recommended)" — 설명: 지금 있는 일정은 뜻을 그대로 두어 전체 대조 일정으로 쓰고, 빠른 갱신을 켠 원천에만 빠른 갱신 일정을 하나 더 둡니다(예: 빠른 갱신은 10분마다, 전체 대조는 매일 새벽 3시). 두 일정이 겹치면 전체 대조를 건너뛰지 않고 앞 동기화가 끝난 뒤에 돌립니다. '지금 동기화' 단추에서는 전체 대조와 빠른 갱신 가운데 고르고, 동기화 기록에 회차의 종류가 남습니다. Microsoft, Coveo, Elastic, Google Cloud Search가 이 방식입니다. 값: 원천 화면에 일정 칸이 둘이 되고, 일정 확인과 동기화 기록을 고칩니다.

**질문 2 (삭제 표시).** "원천에서 지워진 글(삭제 표시만 하고 행은 남긴 글)을 운영자가 매핑에서 어떻게 알려 주게 할까요?"

- "삭제 표시 칼럼과 값 (Recommended)": 매핑에 칼럼 이름과 '지워졌음을 뜻하는 값'을 적습니다(예: DEL_YN 칼럼이 Y). 빠른 갱신과 전체 대조 모두에서 그 값인 행의 문서를 지웁니다. 삭제 날짜 칼럼이나 '비공개로 바뀐 글'은 운영자가 SQL에서 표시 칼럼으로 바꿔 냅니다(예: 삭제 날짜가 있으면 1). Azure AI Search와 Microsoft가 이 방식입니다. 값: 삭제 기록을 다른 표에 남기는 원천은 SQL에서 그 표를 이어 붙여야 해서 SQL이 길어집니다.
- "지울 글의 ID를 내는 SQL 문을 따로": 글을 읽는 SQL 문과 별도로, 지울 글의 ID를 돌려주는 SQL 문을 하나 더 적습니다. 삭제 날짜 조건이나 삭제 기록 표를 그대로 쓸 수 있습니다. Coveo와 Solr가 이 방식입니다. 값: 운영자가 쓰는 SQL 문이 하나 늘고, '지난번에 어디까지 읽었는지'를 그 SQL 문에 넣는 자리표 규칙을 따로 정해야 합니다.

> 사용자: "둘 다 짓는다" — 설명: 삭제 표시 칼럼과 값도 받고, 지울 글의 ID를 내는 SQL 문도 받습니다. 원천의 모양에 맞는 쪽을 운영자가 고릅니다. 값: 매핑 화면과 미리 보기, 시험이 두 길을 모두 다뤄야 하고, 둘을 함께 적었을 때의 규칙도 정해야 합니다.

**질문 3 (막힘과 상한).** "돌아오지 않는 SQL과 끝없이 긴 목록을 어떻게 막을까요?"

- "SQL 제한 시간과 목록 상한 (Recommended)": SQL 커넥터가 접속과 SQL 문마다 제한 시간을 드라이버에 걸어 스스로 돌아오게 하고, 서버는 동기화 한 번이 받는 목록의 항목 수에 상한(설정)을 둡니다. 상한을 넘으면 그 동기화를 실패로 끝내고 아무것도 지우지 않습니다. 한도를 넘긴 호출을 끝내지 않고 기억해 두는 지금 장치는 그대로 둡니다. 다른 제품들도 행 수보다 SQL 제한 시간을 둡니다(Microsoft 40초, Azure 5분). 값: 상한보다 큰 표는 운영자가 설정을 올려야 수집됩니다. 드라이버의 제한 시간이 듣지 않는 막힘은 지금처럼 서버를 다시 띄울 때까지 그 원천을 막습니다. 드라이버마다 제한 시간이 실제로 듣는지는 프로브로 확인합니다(지금은 어림입니다).
- "커넥터를 따로 띄운 프로세스에서 부른다": 앞 기능이 고르지 않았던 방식입니다. 커넥터 호출을 별도 프로세스에서 하고, 한도를 넘기면 그 프로세스를 끝냅니다. 제한 시간이 듣지 않는 막힘도 끝낼 수 있습니다. 값: 설치처가 만든 커넥터를 포함해 모든 커넥터의 호출 방식이 바뀌고, 호출마다 프로세스를 띄우고 결과를 넘기는 비용이 들며, ADR 0023의 결정을 고칩니다. 목록 상한은 따로 정해야 합니다.
- "둘 다 짓는다": SQL 제한 시간과 목록 상한을 두고, 커넥터 호출도 따로 띄운 프로세스로 옮깁니다. 막힘을 두 겹으로 막습니다. 값: 위 두 선택지의 값을 모두 치릅니다.

> 사용자(직접 입력): "만약 SQL문 조회가 10만건이면 한번에 10만건을 조회해서 처리하는거야? 아니면 페이징 처리를 해서 분할로 하는거야?"

질문 3의 답은 10만 건을 한 번에 조회하느냐, 쪽을 나눠 받느냐는 물음이다. 답하고 호출 5의 질문 1에서 목록을 받는 방법을 따로 물었으며, 막힘과 상한은 호출 5의 질문 3에서 다시 물었다.

### 호출 5 (질문 셋, 12-22 22:20)

호출 곁의 본문에는 10만 건 물음의 답(목록은 SQL 문 하나를 1,000행쯤씩 끊어 받고 ID와 변경 확인값 10만 쌍은 25MB쯤이며, 본문은 바뀐 글만 한 건씩 받는다)과, 목록을 받는 두 길과 SQL을 쓰는 두 길의 선례와 함정을 적었다. 함정은 프로브로 확인하겠다고 적었다.

**질문 1 (목록 받기).** "목록(글의 ID와 변경 확인값)을 원천 데이터베이스에서 어떻게 받을까요?"

- "SQL 문 하나를 끊어서 받는다 (Recommended)": SQL 문은 한 번 실행하고 결과를 1,000행쯤씩 끊어서 받습니다. 한꺼번에 메모리에 올리지 않습니다. 운영자의 SQL을 그대로 쓰고, 한 시점의 목록을 받아 '목록에 없는 글은 지운다'가 안전합니다. Solr, Elastic, Logstash의 가져오는 크기 설정이 이 방식입니다. 값: 목록을 다 받을 때까지 원천 데이터베이스에 읽기 하나가 열려 있고(100만 건이면 수십 초에서 몇 분으로 어림합니다), SQL 제한 시간이 목록 전체에 걸립니다. 드라이버마다 끊어 받는 설정이 달라 프로브로 확인합니다.
- "쪽마다 SQL 문을 따로 실행한다(페이징)": ID 순으로 정렬해 1,000건씩, 지난 쪽의 마지막 ID 다음부터 다시 조회합니다. SQL 문 하나하나가 짧게 끝나 원천 데이터베이스에 긴 읽기를 걸어 두지 않고, 제한 시간을 쪽마다 걸 수 있습니다. Microsoft와 Coveo가 이 방식입니다. 값: ID가 정렬할 수 있는 칼럼이어야 하고, 조인이나 뷰가 무거우면 쪽마다 다시 계산해 전체로는 더 느려질 수 있으며, 쪽 사이에 바뀐 데이터가 섞여 한 시점의 목록이 아닙니다.

> 사용자: "둘 다 짓는다" — 설명: 끊어서 받기를 기본으로 두고, 원천 설정에서 페이징을 켤 수 있게 합니다. 값: 읽는 길이 둘이 되어 DBMS마다 시험이 두 배로 늘고, 운영자가 어느 쪽을 쓸지 골라야 합니다.

**질문 2 (SQL 쓰는 법).** "운영자가 글을 읽는 SQL을 어떻게 적게 할까요? (목록, 한 건 읽기, 빠른 갱신이 모두 이 SQL에서 나옵니다.)"

- "SELECT 하나만 쓰고 서버가 감싼다 (Recommended)": 운영자는 글을 읽는 SELECT 하나를 적고, 매핑에서 ID 칼럼과 기준 칼럼을 고릅니다. 서버가 그 SQL을 감싸 '이 ID인 행만', '기준 칼럼이 지난번보다 뒤인 행만' 같은 조건을 붙입니다. 운영자가 쓰기 쉽고 SQL끼리 어긋날 일이 없습니다. Amazon Kendra와 Azure AI Search가 이런 식입니다. 값: SQL에 ORDER BY나 WITH 절이 있으면 일부 DBMS에서 감쌀 수 없고, 집계나 UNION이 든 복잡한 SQL은 한 건을 읽을 때도 전체를 다시 계산해 느려질 수 있습니다(제 기억이며 프로브로 확인합니다). 그런 원천은 설치처가 데이터베이스에 수집용 뷰를 만들어야 합니다.
- "용도마다 SQL 문을 따로 쓴다": 운영자가 목록용, 한 건 읽기용, 빠른 갱신용 SQL 문을 각각 적고, 조건이 들어갈 자리를 자리표로 표시합니다(예: WHERE p.id = :id). 어떤 SQL이든 데이터베이스가 색인을 타도록 직접 쓸 수 있고 감싸는 함정이 없습니다. Microsoft, Google Cloud Search, ManifoldCF가 이 방식입니다. 값: 운영자가 SQL 셋을 서로 어긋나지 않게 적어야 합니다. 어긋나면 목록에 있는 글을 읽지 못하거나 목록과 다른 내용이 색인됩니다. 매핑 화면도 그만큼 복잡해집니다.

> 사용자: "둘 다 짓는다" — 설명: 기본은 SELECT 하나를 서버가 감싸는 방식이고, 감쌀 수 없거나 느린 원천은 고급 설정에서 용도별 SQL 문을 직접 적습니다. 값: 설정의 모양, 매핑 화면, 미리 보기, 시험이 두 길을 모두 다룹니다.

**질문 3 (막힘과 상한).** "돌아오지 않는 SQL과 끝없이 긴 목록을 어떻게 막을까요? (앞에서 되물으셔서 다시 여쭙니다.)"

- "커넥터를 따로 띄운 프로세스에서 부른다": 앞 기능이 고르지 않았던 방식입니다. 커넥터 호출을 별도 프로세스에서 하고, 한도를 넘기면 그 프로세스를 끝냅니다. 제한 시간이 듣지 않는 막힘도 끝낼 수 있습니다. 값: 설치처가 만든 커넥터를 포함해 모든 커넥터의 호출 방식이 바뀌고, 호출마다 프로세스를 띄우고 결과를 넘기는 비용이 들며, ADR 0023의 결정을 고칩니다. 목록 상한은 따로 정해야 합니다.
- "둘 다 짓는다": SQL 제한 시간과 목록 상한을 두고, 커넥터 호출도 따로 띄운 프로세스로 옮깁니다. 막힘을 두 겹으로 막습니다. 값: 위 두 선택지의 값을 모두 치릅니다.

> 사용자: "SQL 제한 시간과 목록 상한 (Recommended)" — 설명: SQL 커넥터가 접속과 SQL 문마다 제한 시간을 드라이버에 걸어 스스로 돌아오게 하고, 서버는 동기화 한 번이 받는 목록의 항목 수에 상한(설정)을 둡니다. 상한을 넘으면 그 동기화를 실패로 끝내고 아무것도 지우지 않습니다. 한도를 넘긴 호출을 끝내지 않고 기억해 두는 지금 장치는 그대로 둡니다. 다른 제품도 행 수보다 SQL 제한 시간을 둡니다(Microsoft 40초, Azure 5분). 값: 상한보다 큰 표는 운영자가 설정을 올려야 수집됩니다. 드라이버의 제한 시간이 듣지 않는 막힘은 지금처럼 서버를 다시 띄울 때까지 그 원천을 막습니다.

### 호출 6 (질문 넷, 12-22 22:37)

호출 곁의 본문은 없었다.

**질문 1 (변환 결과).** "변환이 낸 문서의 내용을 어디에 두고, 색인 작업과 원본 내려받기는 무엇을 읽게 할까요?"

- "저장하지 않고 그때마다 다시 변환한다": 변환 결과를 두지 않고, 색인 작업과 원본 내려받기가 그때마다 원천에서 다시 받아 변환을 다시 돌립니다. 디스크와 백업이 늘지 않고 앞 결정이 그대로입니다. 값: 항목 하나에서 문서가 셋 나오면 변환이 네 번 돕니다(동기화 한 번, 문서마다 한 번). 변환이 문서관리시스템 같은 바깥을 부르면 그만큼 더 부릅니다. 변환이 돌 때마다 결과가 조금이라도 달라지면 색인이 실패하고, 원본 내려받기 요청마다 설치처의 코드가 돕니다.

> 사용자: "변환 결과를 서버에 저장한다 (Recommended)" — 설명: 동기화가 바뀐 항목을 받아 변환을 한 번 돌리고, 변환이 낸 문서의 내용을 서버의 파일 저장소에 둡니다. 색인 작업과 원본 내려받기는 그 저장본을 읽습니다. 변환은 항목마다 한 번만 돌고, 내려받은 원본은 변환된 것(예: 암호가 풀린 첨부)입니다. 변환을 켜지 않은 원천은 지금처럼 복사하지 않습니다. 값: 변환을 켠 원천은 문서 내용의 사본이 서버 디스크와 백업에 들어가 그만큼 커집니다. '가져오는 원천은 원본을 복사하지 않는다'는 앞 결정(ADR 0013)에 예외가 생깁니다.

**질문 2 (변환 실패).** "변환이 실패하면(오류가 나거나 시간·메모리 한도를 넘기면) 그 항목을 어떻게 할까요?"

- "변환 없이 원래 내용을 넣는다": 변환을 건너뛰고 커넥터가 읽은 내용을 그대로 색인합니다. 글이 검색에서 빠지지 않습니다. Coveo의 기본 동작이 이렇습니다. 값: HTML 태그가 섞인 본문이나 풀리지 않은 암호문이 색인될 수 있고, 변환이 '넣지 않는다'고 걸러 냈어야 할 글이 들어갈 수 있습니다.
- "둘 다 짓고 원천마다 고른다": 기본은 실패로 기록하고 넣지 않는 쪽이고, 원천 설정에서 '실패하면 원래 내용을 넣는다'로 바꿀 수 있습니다. Coveo가 두 동작을 설정으로 둡니다. 값: 설정과 시험이 늘고, 운영자가 두 동작의 차이를 알고 골라야 합니다.

> 사용자: "실패로 기록하고 넣지 않는다 (Recommended)" — 설명: 그 항목을 동기화 기록에 변환 실패로 세고 새 내용을 색인하지 않습니다. 앞서 색인한 문서가 있으면 그대로 두고, 다음 동기화가 다시 시도합니다. 정리되지 않은 HTML이나 풀리지 않은 암호문이 색인되는 일이 없습니다. 값: 변환이 계속 실패하는 글은 새 내용이 반영되지 않고 옛 내용이 검색에 남습니다. 운영자가 동기화 기록에서 실패 수를 보고 알아채야 합니다.

**질문 3 (변환 범위).** "변환을 어느 원천에 걸 수 있게 할까요?"

- "가져오는 원천에만 (Recommended)": 커넥터로 가져오는 원천(서버 폴더, SQL, 설치처가 만든 커넥터)의 설정에서 변환을 켭니다. 여러 개를 적으면 적은 차례대로 돕니다. 업로드와 수집 API로 밀어 넣는 원천에는 걸지 않습니다. 보내는 쪽이 보내기 전에 손볼 수 있기 때문입니다. 값: 관리자가 업로드한 파일과 다른 시스템이 수집 API로 보낸 문서에는 변환이 걸리지 않습니다.

> 사용자: "모든 원천에" — 설명: 업로드와 수집 API로 받은 문서에도 변환을 걸 수 있습니다. 킥오프 입력의 '원천마다 변환 단계를 가진다'에 가장 가깝습니다. 값: 수집 API는 문서 하나를 받아 그 문서 하나에 대해 답하는 계약이어서, 변환이 여럿으로 나누거나 넣지 않으면 응답과 그 뒤의 고치기·지우기 요청이 무엇을 가리키는지 다시 정해야 합니다(버전을 붙여 낸 공개 계약을 고칩니다). 업로드 요청을 처리하는 길에도 변환을 끼워야 합니다.

**질문 4 (예시 플러그인).** "본문의 HTML을 정리하는 예시 변환 플러그인을 어떻게 낼까요?"

- "저장소의 예시 코드로만 낸다": 킥오프 입력의 '제품은 인터페이스와 예시 하나만 낸다'를 글자 그대로 따릅니다. 제품 이미지에는 변환 플러그인이 하나도 없고, 설치처가 예시를 가져다 이미지에 넣어야 씁니다. 값: 본문이 HTML인 설치는 모두 이미지를 따로 지어야 하고, 그러지 않으면 태그가 글과 함께 색인됩니다.

> 사용자: "제품 이미지에 넣어 바로 켠다 (Recommended)" — 설명: 예시 플러그인을 제품 이미지에 함께 넣어, 운영자가 원천 설정에서 이름으로 켜기만 하면 됩니다. 게시판 본문은 HTML인 경우가 흔해서 대부분의 설치가 이미지를 따로 짓지 않아도 됩니다. 코드는 저장소에 예시로도 공개해 설치처가 본떠 만들 수 있게 합니다. 값: 제품이 그 플러그인의 동작과 유지를 책임집니다. 표의 행과 열은 글로 풀려 구조가 사라집니다.

### 호출 7 (질문 넷, 12-22 22:51. 거절로 남았다)

호출 곁의 본문에는 앞 두 묶음에서 정해진 것의 표와, 수집 API가 문서 하나에 답 하나를 주는 계약이라는 사실(`src/rag_engine/server/ingest_models.py` 113~124행), 원천 하나가 그룹 하나에 연결되는 사실(`src/rag_engine/domain/entities.py` 188~199행), 드라이버 후보와 컨테이너의 크기를 적었다.

사용자가 답하기 전에 앞 세션이 끊겨 네 질문이 거절로 남았다. 이어받은 세션이 같은 네 질문을 호출 8로 다시 올렸다. 글자가 다른 곳은 질문 3(시험 범위)의 둘째 선택지 설명 하나뿐이다. 호출 7의 설명에는 "지금 15분인 검사 제한 시간을 넘기지 않도록 검사를 나눠야 하고"가 있었고 호출 8의 설명에는 없다. 나머지 글은 호출 8과 같아 옮기지 않는다.

### 호출 8 (질문 넷, 12-22 22:59)

호출 곁의 본문은 없었다.

**질문 1 (밀어 넣기 변환).** "밀어 넣는 원천(수집 API, 파일 올리기)에서 변환이 받은 문서 하나를 여럿으로 나누면 어떻게 할까요?"

- "하나로 고치거나 넣지 않기까지만 (Recommended)": 밀어 넣는 원천에서는 변환이 받은 문서를 고쳐 주거나 넣지 않을 수 있습니다. 넣지 않기로 하면 그 문서는 '건너뜀(변환이 넣지 않음)'으로 보이고, 여럿으로 나누면 변환 실패로 기록합니다. 수집 API가 답한 문서 식별자가 그대로 그 문서를 가리키므로 수집 API의 계약과 문서 화면을 고치지 않습니다. 값: 문서를 여럿으로 나누는 변환은 가져오는 원천(서버 폴더, SQL)에서만 쓸 수 있습니다.

> 사용자: "밀어 넣는 원천에서도 여럿까지" — 설명: 받은 문서 하나를 변환이 여럿으로 나눌 수 있습니다. 수집 API가 답한 식별자는 '보낸 문서'를 가리키고 그 아래에 나뉜 문서들이 생기며, 같은 키로 다시 보내거나 지우면 나뉜 문서가 모두 따라 바뀌거나 지워집니다. 값: 보낸 문서 자체는 검색되지 않는 새 상태('나뉨')를 두어야 하고, 수집 API 응답과 문서 조회에 '여기서 나온 문서들'을 알리는 칸을 더하며(칸을 더하는 것이라 버전은 그대로입니다), 문서 화면이 보낸 문서와 나뉜 문서의 관계를 보여 줘야 합니다. 지금 이것을 쓸 설치는 정해져 있지 않습니다.

**질문 2 (드라이버 범위).** "제품 이미지에 드라이버를 넣어 설정만으로 바로 붙는 데이터베이스를 어디까지로 할까요?"

- "CUBRID도 바로 붙인다": 위 넷에 더해 CUBRID 드라이버도 이미지에 넣습니다. 길은 둘이고 프로브로 실제 서버에 붙여 본 뒤 고릅니다. 하나는 2026년 3월에 시작된, CUBRID 회사와 무관한 드라이버(pycubrid)이고, 다른 하나는 공식 ODBC 드라이버입니다. 값: 젊은 드라이버에 기대거나 공식 드라이버를 이미지에서 직접 빌드해 넣어야 하고, 시험할 데이터베이스가 하나 늘어납니다.
- "PostgreSQL과 MySQL·MariaDB만 먼저": 기능 계획의 수락 기준(PostgreSQL과 다른 데이터베이스 하나)을 채우는 가장 작은 범위입니다. ODBC 자리는 함께 둡니다. 값: Oracle과 SQL Server를 쓰는 설치는 ODBC 드라이버를 직접 넣어야 하고, 바로 붙는 지원은 뒤 버전으로 밀립니다.

> 사용자: "넷을 바로 붙이고 나머지는 ODBC 자리로 (Recommended)" — 설명: PostgreSQL, MySQL·MariaDB, Oracle 12.1 이상, SQL Server는 드라이버를 이미지에 넣어 연결 정보만 적으면 붙습니다. Tibero, Altibase, CUBRID, Oracle 11g 이하는 이미지에 넣어 둔 ODBC 연결 부품(여러 데이터베이스에 같은 방식으로 붙게 해 주는 표준 통로)에 설치처가 벤더의 드라이버 파일을 넣어 붙이고, 그 절차를 설치 안내에 적습니다. 값: 드라이버 넷과 ODBC 부품만큼 이미지가 커지고(크기는 재지 않았습니다), CUBRID를 쓰는 설치도 파일을 직접 넣어야 합니다.

**질문 3 (시험 범위).** "어느 데이터베이스까지 자동 시험으로 확인할까요?"

- "바로 붙는 것 모두를 PR마다": 이미지에 넣은 드라이버의 데이터베이스를 모두 PR마다 띄워 확인합니다. 값: PR마다 컨테이너 이미지를 내려받고 띄우는 시간이 더해지고(재지 않았습니다), SQL 원천과 관계없는 PR도 그 시간을 치릅니다.
- "PostgreSQL과 MariaDB만": 자동 시험은 둘에서만 돌리고 Oracle과 SQL Server는 프로브(설계 때 한 번 손으로 붙여 본 기록)로만 확인합니다. 값: Oracle과 SQL Server는 뒤에 코드가 바뀌어 깨져도 자동으로 잡히지 않습니다.

> 사용자: "둘은 PR마다, 나머지는 따로 도는 시험 (Recommended)" — 설명: PR마다 도는 검사는 PostgreSQL과 MariaDB에서 표본 게시판을 수집해 확인합니다. Oracle과 SQL Server는 별도 검사로 떼어, SQL 원천의 코드가 바뀐 PR과 릴리스 때만 실제 컨테이너에 붙여 확인합니다. ODBC 자리는 PostgreSQL의 ODBC 드라이버로 'ODBC로 붙는 길'만 확인하고, Tibero와 Altibase는 라이선스 파일이 있어야 떠서 설치처에서 확인하도록 안내에 적습니다. 값: Oracle이나 SQL Server에서만 나는 문제는 관련 없는 PR에서는 드러나지 않습니다.

**질문 4 (연결).** "데이터베이스 접속 정보(주소, 계정, 비밀번호)를 어디에 적게 할까요?"

- "원천마다 접속 정보를 적는다": 지금의 원천 설정 구조 그대로, SQL 원천의 폼에 접속 정보 칸을 둡니다. 새로 짓는 것이 가장 적습니다. 값: 같은 데이터베이스에 붙는 원천이 여럿이면 비밀번호가 바뀔 때 원천마다 다시 넣어야 하고, 하나를 빠뜨리면 그 원천의 동기화만 실패합니다.
- "둘 다 짓는다": 원천에 접속 정보를 직접 적을 수도 있고, 등록해 둔 연결을 고를 수도 있습니다. 값: 두 길의 화면과 시험을 모두 짓고, 운영자가 어느 쪽에 적었는지 헷갈릴 수 있습니다.

> 사용자: "연결을 따로 등록해 여러 원천이 함께 쓴다 (Recommended)" — 설명: 접속 정보를 '연결'로 한 번 등록하고, SQL 원천은 연결을 골라 SQL과 매핑만 적습니다. 게시판마다 원천을 따로 만들어도 비밀번호는 한 곳에만 있고, 비밀번호를 바꿀 때 한 번만 고칩니다. 연결 시험도 연결 화면에서 합니다. 값: 연결의 표와 관리 API와 화면(목록, 등록, 수정, 삭제)을 새로 짓고, 원천이 쓰고 있는 연결을 지우지 못하게 막는 규칙을 둡니다. 화면을 새로 그려야 합니다.

### 호출 9 (질문 셋, 12-22 23:03)

호출 곁의 본문은 없었다.

**질문 1 (미리 보기).** "원천을 저장하기 전에 관리자 화면이 무엇을 미리 보여 주게 할까요?"

- "연결 시험과, 변환 전까지의 미리 보기": 위와 같지만 변환은 돌리지 않고, 행이 문서가 된 모습까지만 보여 줍니다. 미리 보기가 빠르고 짓는 것이 적습니다. 값: HTML 정리 같은 변환의 결과는 실제로 수집한 뒤 문서 화면에서야 확인할 수 있습니다.
- "연결 시험만": 연결이 붙는지만 확인하고 문서 미리 보기는 두지 않습니다. 값: 킥오프 입력이 적은 미리 보기 화면을 빼는 것이고, 매핑을 잘못 적은 것을 수집이 끝난 뒤에야 알게 됩니다.

> 사용자: "연결 시험과, 변환까지 거친 문서 미리 보기 (Recommended)" — 설명: 연결 화면에는 '연결 시험' 단추를 둡니다(붙는지, 읽기 전용이 걸리는지). 원천 화면에서는 저장하기 전에 SQL 문을 앞의 몇 행(예: 10행)만 실행해, 결과 표와 함께 각 행이 문서가 된 모습(키, 제목, 본문 앞부분, 메타데이터, 볼 수 있는 대상, 시행일, 딸린 첨부 목록)을 보여 줍니다. 변환을 켰으면 변환을 거친 뒤의 본문도 보여 주어 HTML이 정리되는지 저장 전에 확인합니다. 킥오프 입력이 적은 화면이고 Solr와 Algolia가 실제 처리 과정을 표본에 돌려 보여 줍니다. 값: 미리 보기가 원천 데이터베이스에 SQL을 실제로 실행하고(제한 시간과 행 수 제한을 둡니다), 화면에 원본 글의 내용이 보이며(로그에는 남기지 않습니다), 변환까지 돌리는 만큼 느려질 수 있습니다.

**질문 2 (읽기 전용).** "서버가 원천 데이터베이스를 고치는 일이 없도록 어떻게 막을까요?"

- "두 겹에 더해 SQL 문도 검사한다": 위 두 겹에 더해, 서버가 저장할 때 SQL 문이 하나의 문장이고 SELECT나 WITH로 시작하는지 봅니다. SQL Server와 CUBRID에서도 흔한 실수(UPDATE를 잘못 붙여 넣음)를 걸러 냅니다. 값: 데이터베이스마다 문법이 달라 검사가 완전하지 않습니다. SELECT 안에서 부르는 함수가 데이터를 고치는 것은 잡지 못하고, 드물게 정상적인 SQL 문을 거절할 수도 있습니다(어림입니다).
- "읽기 권한 계정만 안내한다": 설치 안내에만 적고 서버는 따로 막지 않습니다. 짓는 것이 가장 적습니다. 값: 운영자가 쓰기 권한이 있는 계정을 넣으면 어느 데이터베이스에서도 막히지 않습니다.

> 사용자: "읽기 권한 계정과 읽기 전용 트랜잭션, 두 겹 (Recommended)" — 설명: 설치 안내가 읽기 권한만 가진 계정을 만들어 넣게 하고, 서버는 지원하는 데이터베이스(PostgreSQL, MySQL·MariaDB, Oracle, Tibero, Altibase)에서 읽기 전용 트랜잭션(쓰기를 데이터베이스가 거절하게 하는 설정)으로 SQL 문을 실행합니다. SQL Server와 CUBRID에는 그 설정이 없어, 연결 화면이 '이 데이터베이스는 계정의 권한으로만 막는다'고 알립니다. 서버는 SQL 문의 내용을 검사하지 않습니다. 값: SQL Server와 CUBRID에서 운영자가 쓰기 권한이 있는 계정을 넣으면 서버가 막을 방법이 없습니다.

**질문 3 (기능 나누기).** "범위가 크게 늘었습니다. 이 설계를 명세와 티켓으로 옮길 때 기능을 어떻게 나눌까요?"

- "둘로 나눈다": ① 킥오프 입력의 수락 기준을 채우는 범위(SQL 원천과 연결, 첨부, 변환) ② 빠른 갱신과 일정 둘. 수락 기준이 기능 하나에서 채워집니다. 값: ①이 여전히 크고 명세 하나가 길어집니다.
- "기능 하나로 둔다": db-source 하나에 명세 하나를 씁니다. 기능 계획을 나누지 않아도 됩니다. 값: 명세가 매우 길어지고 티켓이 많아져(어림으로 서른 개 안팎) 기능 하나가 오래 열려 있고, 중간에 쓸 수 있는 것이 나오는 시점이 늦어집니다.

> 사용자: "기능 넷으로 나눈다 (Recommended)" — 설명: 설계 결정(ADR)은 이번에 함께 적고, 명세와 티켓은 기능마다 따로 씁니다. ① SQL 원천과 연결(연결 등록과 비밀번호 암호화, SQL 문과 매핑, 드라이버, 전체 대조, 미리 보기) ② 첨부(부모 문서 칸, 파일 경로·BLOB·URL) ③ 변환(인터페이스, 모든 원천, HTML 정리 예시) ④ 빠른 갱신(일정 둘, 삭제 표시). 기능 하나가 끝날 때마다 쓸 수 있는 것이 나오고, ②③④은 ①이 끝난 뒤 나란히 진행할 수 있습니다. 값: 기능 계획과 명세가 넷이 되고 새 기능 이름 셋을 지어야 하며, 킥오프 입력이 적은 수락 기준(첨부와 HTML 정리까지)은 ①②③이 모두 끝나야 채워집니다.

### 호출 10 (질문 넷, 12-23 05:32)

호출 곁의 본문에는 진행을 알리는 말(`origin/dev`를 받아 맞췄다, 권한과 형식 검사의 코드를 다시 읽었다)만 적었다.

**질문 1 (동기화 이름).** "원천의 목록을 처음부터 끝까지 대 보는 동기화와, 지난번 뒤로 바뀐 글만 읽는 동기화를 화면에서 뭐라고 부를까요?"

- "전체 대조 / 빠른 갱신": 인터뷰에서 임시로 쓰던 말입니다. 하는 일의 차이는 드러나지만, 화면의 다른 곳은 모두 '동기화'라고 부르므로 같은 일의 이름이 둘로 보입니다. '갱신'은 문서의 '갱신일'과도 겹칩니다.
- "전체 동기화 / 증분 동기화": 데이터베이스를 다루는 사람에게 익숙한 말입니다. 문서 담당자에게는 '증분'이 낯선 말일 수 있어 화면마다 풀이가 필요합니다.

> 사용자: "전체 동기화 / 변경분 동기화 (Recommended)" — 설명: '지금 동기화'를 누르면 '전체'와 '변경분만' 가운데 고르고, 일정 칸과 동기화 기록에도 같은 말이 보입니다. 이미 쓰는 '동기화'에 앞말만 붙여서 새로 배울 말이 없습니다. 값: 같은 창에 있는 '모두 다시 읽기'(바뀌지 않은 글까지 다시 받는 선택)와 헷갈릴 수 있어, 전체 동기화에 '목록 전체를 대 보고 바뀐 글만 받습니다'라는 도움말을 붙입니다.

**질문 2 (연결 권한).** "데이터베이스 연결(주소, 계정, 비밀번호)과 SQL 원천을 누가 다룰 수 있게 할까요?"

- "둘 다 운영자 모두": 지금의 서버 폴더 원천처럼 운영자 누구나 연결까지 등록합니다. 사람이 적은 조직에서 가장 편합니다. 미리 보기는 로그인한 운영자에게만 열고 토큰으로는 열지 않습니다. 값: 운영자 누구나 이 서버에서 닿는 어느 데이터베이스로든 접속을 시도할 수 있습니다.
- "둘 다 시스템 관리자만": SQL 문을 적는 사람은 그 계정이 볼 수 있는 표를 모두 읽을 수 있으므로 SQL 원천까지 시스템 관리자만 다룹니다. 가장 좁습니다. 값: 원천을 만들고 고치는 일은 지금 운영자 모두의 일인데 SQL 원천만 예외가 되어, 화면과 권한 표에 갈래가 하나 더 생깁니다.

> 사용자: "연결은 시스템 관리자만, 원천은 운영자 모두 (Recommended)" — 설명: 시스템 관리자가 연결을 등록·수정·삭제하고, 다른 운영자는 등록된 연결을 골라 SQL 문과 매핑을 적습니다. 어느 데이터베이스의 어느 계정까지 열어 줄지를 한 사람이 정합니다. SQL 결과 몇 행을 보여 주는 미리 보기는 로그인한 운영자에게만 열고 토큰으로는 열지 않습니다. 값: 새 연결이 필요할 때마다 시스템 관리자에게 부탁해야 합니다.

**질문 3 (변환 바꾼 뒤).** "원천에 변환을 새로 켜거나 변환 설정을 고치면, 이미 들어와 있는 문서는 언제 새 변환을 거치게 할까요?"

- "둘 다 운영자가 단추를 누를 때만": 변환을 고쳐도 이미 들어온 문서는 그대로 두고, 원천 화면이 '옛 변환으로 만든 문서가 몇 건 있습니다'라고 알립니다. 부하가 걸리는 때를 운영자가 정합니다. 값: 알림을 넘기면 옛 결과가 계속 검색됩니다.
- "저장하면 둘 다 바로": 변환을 저장하는 순간 모든 문서를 다시 처리하는 작업이 들어갑니다. 값: 운영자가 고르지 않은 시각에 임베딩 부하가 걸리고, 설정을 여러 번 고치면 그때마다 다시 돕니다.

> 사용자: "가져오는 원천은 다음 동기화에, 밀어 넣는 원천은 단추로 (Recommended)" — 설명: 가져오는 원천은 변환을 고친 뒤 처음 도는 동기화가 모든 문서를 다시 읽어 새 변환을 거칩니다. 밀어 넣는 원천은 동기화가 없으므로 원천 화면에 '모두 다시 처리' 단추를 두고, 누르면 서버가 보관해 둔 받은 파일로 다시 변환합니다. 값: 문서가 많으면 그 한 번의 동기화가 오래 걸리고, 밀어 넣는 원천은 단추를 누르기 전까지 옛 결과와 새 결과가 섞여 있습니다.

**질문 4 (.txt 파일).** "일반 글 파일(.txt)도 문서로 받을까요? SQL 원천의 본문을 읽으려고 일반 글을 읽는 기능을 새로 짓기 때문에 함께 정합니다."

- "이번에는 DB의 글과 변환 결과만 (Recommended)": 지금처럼 .txt 파일은 어느 길로도 받지 않습니다. 파일은 글자 인코딩(UTF-8인지, 옛 한글 윈도우가 쓰던 CP949인지)을 알아맞혀야 해서 규칙과 시험과 화면 문구가 따로 필요합니다. 나중에 더해도 이미 들어온 문서와 연동은 바뀌지 않습니다.

> 사용자: ".txt 파일도 어디서나 받는다" — 설명: 서버 폴더, 파일 올리기, 수집 API, 게시글의 첨부에서 .txt를 받습니다. 인코딩은 UTF-8로 먼저 읽고 안 되면 CP949로 읽습니다. 값: 인코딩을 잘못 알아맞힌 파일은 글자가 깨진 채 색인될 수 있습니다. 서버 폴더에 있던 로그나 설정용 .txt가 업그레이드 뒤 첫 동기화에 한꺼번에 들어오므로, 싫으면 제외 패턴을 먼저 적어야 합니다.

### 호출 11 (질문 둘, 12-23 05:43)

호출 곁의 본문은 없었다.

**질문 1 (URL 첨부).** "첨부 표에 바뀐 날을 알려 주는 칼럼이 없을 때, 웹 주소로 내려받는 첨부가 바뀐 것을 어떻게 알아챌까요?"

- "전체 동기화 때마다 웹 서버에 묻는다": 전체 동기화가 첨부마다 웹 서버에 ETag나 수정 시각을 묻고, 달라졌으면 다시 내려받습니다. 값: 전체 동기화마다 첨부 수만큼 요청이 나갑니다. 이 값을 주지 않는 웹 서버에서는 효과가 없고, 오래된 그룹웨어의 내려받기 주소가 그럴 것으로 봅니다(어림).
- "둘 다 짓는다": 기본은 첫째 방식이고, 원천 설정에서 '웹 서버에 물어보기'를 켤 수 있게 합니다. 값: 설정 칸과 시험이 하나씩 늘고, 웹 서버가 값을 주지 않으면 켜도 소용이 없다는 안내가 필요합니다.

> 사용자: "주소나 첨부 표의 값이 바뀔 때만 (Recommended)" — 설명: 첨부 표에서 읽은 값(주소, 파일 이름 같은 것)이 달라진 첨부만 다시 내려받습니다. 웹 서버에 요청이 더 나가지 않습니다. 값: 같은 주소에서 파일만 갈아 끼운 첨부는 '모두 다시 읽기'를 돌릴 때까지 옛 내용으로 검색됩니다.

**질문 2 (시험용 DB).** "드라이버를 진짜 데이터베이스에 붙여 재 보려고 시험용 컨테이너 이미지를 이 컴퓨터에 받아도 될까요?"

- "MariaDB만 받는다": 약 101MB이고 따로 동의할 계약이 없습니다. SQL Server와 Oracle은 재지 않고 설계 기록에 '구현 티켓이 확인한다'고 적습니다. 값: 구현할 때 결과가 다르게 나오면 이 설계를 다시 고쳐야 합니다.
- "이번에는 아무것도 받지 않는다": 이미 있는 PostgreSQL로만 확인합니다. 값: 감싸기의 문제와 제한 시간이 데이터베이스마다 다른지를 이번 설계에서는 알 수 없습니다.

> 사용자: "셋 다 받고 SQL Server 계약에도 동의한다 (Recommended)" — 설명: Docker Hub에서 MariaDB(mariadb:lts, 약 101MB)와 Oracle Free(gvenzl/oracle-free:slim, 약 814MB)를, Microsoft 저장소에서 SQL Server(mssql/server 2022, 약 463MB)를 받습니다. SQL Server를 띄울 때 Microsoft 사용 계약에 동의한다는 설정(ACCEPT_EULA=Y)을 넣고, Oracle은 무료 사용 조건으로 씁니다. 파이썬 드라이버(PyPI)와 ODBC 꾸러미(Debian)는 컨테이너 안에만 깝니다. 확인이 끝나면 제가 띄운 컨테이너만 지웁니다.

### 호출 12 (질문 둘, 12-23 07:00)

호출 곁의 본문에는 합의 요약 전문(아래 "합의 요약")과, 첫 질문에 필요한 사실로 데이터베이스의 오류 글을 보이는 선례(위 "확인한 것"의 마지막 절), 추천의 까닭(미리 보기를 보는 사람은 같은 계정으로 그 표를 이미 읽을 수 있는 운영자다)을 적었다.

**질문 1 (오류 글).** "SQL이 틀렸을 때 데이터베이스가 준 오류 글을 미리 보기 화면에 그대로 보여 줄까요?"

- "오류의 종류만 보여 준다": 'SQL 문법이 틀림', '권한이 없음', '제한 시간을 넘김'처럼 서버가 정한 말로만 알립니다. 지금 규칙을 그대로 지키고, 데이터베이스의 속사정이 화면에 나올 일이 없습니다. 값: 어디가 틀렸는지 알 수 없어, 운영자가 같은 SQL을 다른 데이터베이스 도구에서 돌려 까닭을 찾아야 합니다. 그 도구와 계정이 없는 운영자는 시스템 관리자에게 물어야 합니다.
- "시스템 관리자에게만 그대로 보여 준다": 시스템 관리자가 미리 보기를 누르면 오류 글을 그대로 보이고, 다른 운영자에게는 오류의 종류만 보입니다. 값: 원천을 만드는 사람이 시스템 관리자가 아니면 SQL을 고칠 때마다 도움을 받아야 하고, 같은 화면이 사람에 따라 다르게 보입니다.

> 사용자: "그대로 보여 준다 (Recommended)" — 설명: 로그인한 운영자가 미리 보기를 눌렀을 때만 데이터베이스가 준 글을 보입니다. 예를 들어 SQL Server에서 ORDER BY로 끝나는 SELECT를 적으면 'The ORDER BY clause is invalid in views…'가 보여 바로 고칠 수 있습니다. 로그, 동기화 기록, 진단 묶음에는 싣지 않습니다. 접속에 실패한 글에는 주소와 계정이 섞이므로 시스템 관리자만 여는 연결 시험에서만 보이고, 미리 보기에는 '연결하지 못했습니다'와 함께 시스템 관리자에게 부탁하라는 안내가 나옵니다. 값: 커넥터의 오류 글을 응답에 싣지 않는 지금 규칙을 이 두 화면에서만 풀어야 하고, 오류 글에 표와 칼럼의 이름이나 행의 값이 섞일 수 있습니다.

**질문 2 (설계 확정).** "데이터베이스의 글을 문서로 가져오는 설계를 바로 앞에 올린 합의 요약대로 확정하고, 11번에 적은 문서(ADR 여섯, 용어집, 기능 계획, 설계 일지)를 쓸까요?"

- "고칠 것이 있음": 어느 번호를 어떻게 고칠지 적어 주시면 요약을 고쳐 다시 보여 드립니다. 저장소의 설계 문서는 아직 쓰지 않습니다.
- "여기서 멈추기": 저장소에 설계 문서를 쓰지 않습니다. 지금까지의 답과 드라이버를 잰 결과는 다음 세션이 이어받을 수 있게 정리해 둡니다.

> 사용자: "이대로 확정하고 문서 쓰기 (Recommended)" — 설명: 요약 6번의 바로잡은 설명, 7번의 '제가 정한 것', 11번의 고칠 곳까지 함께 승인하는 것입니다. 오류 글은 앞 질문의 답대로 넣습니다. 문서를 쓰고 검사와 리뷰를 거친 뒤 ADR 초안을 한 번 더 보여 드리고, 승인하시면 PR을 열어 병합합니다.

### 인터뷰 사이에 사용자가 물은 것

- 12-22 21:53, 호출 2에 답한 뒤다. 질문의 글을 인용하고 되물었다.

> 사용자: "변환 플러그인이 받는 것과 돌려주는 것의 모양을 어떻게 정할까요?
> 2가지 다 지원할 수는 없나?"

  답은 호출 3 곁의 본문에 적었다. 여럿을 돌려주는 모양이 하나를 돌려주는 모양을 품으므로 둘 다 지원할 수 있고, 치르는 값은 서버의 동기화에 있다. 호출 3의 질문 1에서 다시 물어 "지금 여럿까지 짓는다"를 받았다.

- 12-22 22:58, 호출 7이 거절로 남은 뒤다. 앞 기록 1651행에는 22:57에 온 "질문이 사라졌어"가 있고, 이어받은 세션에는 이 말이 왔다.

> 사용자: "질문 어디갔어"

  같은 네 질문을 호출 8로 다시 올렸다.

- 12-23 05:19, 모델을 바꾼 뒤다.

> 사용자: "작업 중에 문제가 발생했습니다. 중단된 지점부터 이어서 계속해 주세요."

  남은 질문을 이어서 올렸다(호출 10부터).

### 추천과 다르게 고른 것

답을 받은 질문 가운데 결정을 정한 서른한 자리에서 열한 자리가 추천과 다르다. 대체로 더 넓게 짓는 쪽이다. 본문의 HTML은 예시 플러그인이 정리한다, 바뀐 글 찾기는 둘 다 짓는다, 첨부는 파일 경로와 BLOB과 URL을 모두 받는다, 변환은 지금 여럿까지 짓는다, 첨부의 관계는 정식 칸으로 둔다, 삭제 표시는 둘 다 짓는다, 목록 받기는 둘 다 짓는다, SQL을 쓰는 법은 둘 다 짓는다, 변환은 모든 원천에 건다, 밀어 넣는 원천에서도 여럿으로 나눈다, `.txt` 파일도 어디서나 받는다.

## 합의 요약

사용자가 호출 12의 질문 2에서 확인한 글이다. 뒤 기록 3432행에서 옮긴다. "저"와 "제가"는 이 세션이다. 바꾼 글자는 하나다. 6절의 프로브 README 링크가 일지의 자리에서 깨지므로 경로 글로 바꿨다. 쓰면서 달라진 것은 아래 "합의 요약과 달라진 것"에 있다.

### 1. 무엇을 만드나

기능 넷으로 나눠 짓습니다. ①이 끝난 뒤 ②③④를 나란히 지을 수 있고, 넷 모두 1.0에 넣습니다.

| 기능 | 만들고 나면 할 수 있는 일 |
|---|---|
| ① SQL 원천과 연결 (`db-source`) | 운영자가 적은 SELECT 문으로 게시판 같은 데이터베이스의 글을 문서로 가져옵니다. |
| ② 첨부 (`attachment-docs`) | 글에 딸린 파일도 문서로 가져오고, 어느 글의 첨부인지 보여 줍니다. |
| ③ 변환 (`transform-step`) | 색인하기 전에 내용을 고치는 플러그인을 원천마다 켭니다. HTML을 글로 정리하는 예시를 함께 냅니다. |
| ④ 변경분 동기화 (`delta-sync`) | 바뀐 글만 자주 가져옵니다(예: 10분마다). |

### 2. SQL 원천과 연결 (①)

- **연결:** 데이터베이스의 주소, 계정, 비밀번호를 '연결'로 따로 등록하고 여러 원천이 함께 씁니다. 시스템 관리자만 만들고 고칩니다. 비밀번호는 암호화해 저장하고, 저장한 뒤에는 어디에도 다시 보여 주지 않습니다. 암호화 열쇠는 `.env`에 둡니다.
- **SQL 문:** 운영자는 글을 읽는 SELECT 하나를 적고, 결과의 칼럼에서 ID, 제목, 본문, 갱신일, 시행일, 메타데이터, 볼 수 있는 대상을 고릅니다. 서버가 그 SELECT를 감싸 '이 글만', '이때부터 바뀐 글만' 같은 조건을 붙입니다. 감쌀 수 없거나 느리면 고급 설정에서 용도마다 SQL 문을 직접 적습니다.
- **미리 보기:** 저장하기 전에 앞의 몇 행이 어떤 문서가 되는지, 글 한 건을 읽는 데 얼마나 걸리는지 봅니다. 로그인한 운영자만 볼 수 있습니다.
- **바뀐 글 알아채기:** 기준 칼럼(예: 수정 일시)을 고르면 그 값으로 견줍니다. 고르지 않으면 동기화할 때마다 모든 칼럼을 읽어 견줍니다.
- **목록 받기:** 1,000행씩 끊어 받는 것이 기본이고, 원천 설정에서 쪽을 나눠 받도록 바꿀 수 있습니다.
- **막힘과 상한:** 접속과 SQL 문마다 제한 시간을 걸고, 목록의 항목 수에 상한을 둡니다. 상한을 넘으면 그 동기화를 실패로 끝내고 아무것도 지우지 않습니다.
- **읽기만 하기:** 읽기 권한만 있는 계정을 쓰도록 안내하고, 읽기 전용 트랜잭션(쓰기를 데이터베이스가 거절하게 하는 설정)을 겁니다.
- **지원하는 데이터베이스:** PostgreSQL, MySQL·MariaDB, Oracle 12.1 이상, SQL Server는 바로 붙습니다. Tibero, Altibase, CUBRID, Oracle 11g 이하는 설치하는 곳에서 드라이버 파일을 넣어 ODBC(데이터베이스마다 다른 접속 방법을 한 가지로 맞춘 규격)로 붙입니다.
- **`.txt` 파일:** 서버 폴더, 파일 올리기, 수집 API에서도 받습니다.
- **안내:** 커넥터를 직접 만드는 사람을 위한 안내를 함께 씁니다. 변환 플러그인을 만드는 안내는 ③에서 씁니다.

### 3. 첨부 (②)

- 파일 경로, 데이터베이스 안에 든 파일(BLOB), 웹 주소(URL) 셋을 모두 받습니다. 첨부용 SELECT를 하나 더 적습니다.
- 첨부는 글과 따로 검색되는 문서입니다. 문서에 '부모 문서' 칸이 생기고, 문서 화면은 글 아래에 첨부를 묶어 보여 줍니다. 검색 결과와 문서 조회에도 부모 문서가 나옵니다.
- 웹 주소의 첨부는 허용할 주소의 앞부분과 접속 토큰을 시스템 관리자가 '연결'로 등록해야 받습니다. 등록하지 않은 주소에는 접속하지 않습니다. 주소나 첨부 표의 값이 바뀔 때만 다시 받습니다.

### 4. 변환 (③)

- 변환은 문서 하나를 받아 0개, 1개, 여럿을 돌려줍니다. 가져오는 원천과 밀어 넣는 원천에 모두 켤 수 있고, 여러 개를 켜면 적은 차례대로 돕니다.
- 여럿으로 나뉘면 원래 문서는 검색되지 않는 '나뉨' 상태로 남고, 그 아래에 나뉜 문서들이 생깁니다. 원래 문서를 지우거나 다시 보내면 나뉜 문서도 따라갑니다.
- 가져오는 원천에서는 변환 결과를 서버에 저장합니다. 변환이 실패하면 새 내용을 넣지 않고, 앞서 색인한 내용은 그대로 둡니다.
- 변환을 켜거나 고치면 가져오는 원천은 다음 동기화가 모두 다시 읽고, 밀어 넣는 원천은 '모두 다시 처리' 단추를 누를 때 반영합니다.

### 5. 변경분 동기화 (④)

- 원천마다 일정이 둘입니다. **전체 동기화**(목록 전체를 대 보고 바뀐 글을 받고 지운 글을 지움)와 **변경분 동기화**(지난번 뒤로 바뀐 글만 받음)입니다. '지금 동기화'에서도 둘 가운데 고르고, 동기화 기록에 종류가 남습니다. 변경분 동기화를 켜려면 기준 칼럼을 골라야 합니다.
- 표시 없이 지운 글은 전체 동기화가 정리합니다. 변경분 동기화에서도 바로 지우려면 삭제 표시 칼럼과 값을 고르거나, 지울 글의 ID를 내는 SQL 문을 적습니다.

### 6. 데이터베이스에 붙여 재 보고 바로잡는 것

이 컴퓨터에 데이터베이스 넷을 띄우고 글 10만 건짜리 표로 쟀습니다. 자세한 판정은 프로브 README(`.scratch/db-source/probes/sql-drivers/README.md`)에 있습니다.

| | 글 10만 건을 받을 때 늘어난 메모리(한꺼번에 → 끊어서) | 막힌 SQL이 제한 시간에 끊기나 | 감쌀 수 없는 SELECT | 읽기 전용 트랜잭션이 막는 것 |
|---|---|---|---|---|
| PostgreSQL 18 | 202MB → 3MB | 끊깁니다 | 없음 | 행 고치기, 표 만들기 |
| MariaDB 12.3 | 101MB → 0MB | 끊깁니다 | 없음 | 행 고치기, 표 만들기 |
| SQL Server 2022 | 103MB → 1MB | 끊깁니다 | `ORDER BY`로 끝나는 것, `WITH`로 시작하는 것 | 그런 설정이 없음 |
| Oracle 26ai Free | 102MB → 2MB | 끊깁니다 | 없음 | 행 고치기만 |

**인터뷰에서 드린 설명과 달랐던 것이 셋 있습니다. 고르신 결정은 그대로 두고 설명만 바로잡습니다.**

1. "끊어 받으면 SQL 제한 시간이 목록 전체에 걸린다"고 했는데, 그런 것은 MariaDB뿐이었습니다. 나머지 셋은 제한 시간보다 오래 받아도 끝까지 받았습니다. MariaDB에서 목록을 받는 데 제한 시간보다 오래 걸리면 동기화가 실패하므로, 제한 시간을 늘리거나 쪽을 나눠 받기를 켜야 합니다.
2. "집계나 UNION이 든 SQL은 글 한 건을 읽을 때도 느려질 수 있다"고 했는데, 집계(`GROUP BY`)와 `UNION ALL`은 1밀리초 안팎으로 빨랐습니다. 느려진 것은 창 함수(63~263밀리초)와, SQL에서 두 칼럼을 이어 붙여 ID로 만든 경우(15~50밀리초)입니다. 그래서 ID 칼럼을 둘 이상 고를 수 있게 합니다.
3. "Oracle은 읽기 전용 트랜잭션으로 쓰기를 막는다"고 했는데, 행을 고치는 것은 막고 표를 만드는 문장은 막지 못했습니다. 그래서 Oracle 연결에도 SQL Server, CUBRID처럼 "계정의 권한을 좁혀야 한다"는 안내를 띄웁니다.

**재 보고 정한 것도 있습니다.**

- **SQL Server의 드라이버는 pymssql로 합니다.** 견준 다른 드라이버(FreeTDS ODBC)는 감쌀 수 없는 SELECT의 까닭을 알려 주지 않았고, 수정 일시의 값을 다시 넘기면 같은 글을 찾지 못하는 칼럼이 있었습니다.
- **SQL Server와 Oracle은 접속은 받고 답하지 않는 서버에서 접속 제한 시간이 듣지 않았습니다.** 데이터베이스가 그렇게 멈추면, 인터뷰에서 고르신 설명대로 그 호출이 돌아오거나 서버를 다시 띄울 때까지 그 원천을 다시 읽지 않습니다. 다른 원천은 계속 돕니다.
- **Oracle에서 시간대가 든 칼럼을 기준 칼럼으로 쓰면 몇 시간씩 어긋날 수 있습니다.** 드라이버가 시간대를 떼고 값을 줍니다. ④를 지을 때 시험으로 막습니다.
- **제품 이미지가 약 80MB 커집니다.** 새 드라이버 넷의 크기입니다.
- **재지 않은 것:** MySQL, CUBRID, Tibero, Altibase, 26ai보다 앞선 Oracle입니다. ADR에 그렇게 적습니다.

### 7. 고르신 것에서 따라 나와 제가 정한 것

묻지 않고 정한 것이라 따로 모았습니다. 틀린 것이 있으면 알려 주세요.

**연결과 SQL 원천**

| 정한 것 | 까닭 |
|---|---|
| 연결의 주소나 계정을 바꾸면 비밀번호를 다시 적어야 저장됩니다. | 저장된 비밀번호가 바뀐 주소의 다른 서버로 나가지 않게 합니다. |
| 연결은 접속 문자열을 통째로 받지 않고 칸(종류, 주소, 포트, 데이터베이스, 계정, 비밀번호, 암호화 접속, 시간대)으로 받습니다. ODBC만 드라이버 이름과 추가 옵션을 더 적습니다. | 통째로 받으면 비밀번호만 골라 암호화할 수 없습니다. |
| 시스템 관리자가 아닌 운영자에게는 연결의 이름과 종류만 보입니다. 관리 토큰으로는 연결을 만들거나 고치지 못합니다. | 연결은 시스템 관리자만 다룬다고 고르셨습니다. |
| 원천이 쓰고 있는 연결은 지우지 못합니다. 지웠지만 아직 되살릴 수 있는 원천도 쓰는 것으로 봅니다. | 되살린 원천이 연결을 잃지 않게 합니다. |
| 열쇠를 잃어버리면 비밀번호를 다시 적어야 하고, 그때까지 동기화는 실패하지만 문서는 지우지 않습니다. 열쇠는 백업에 들지 않습니다. | 백업 파일만 훔쳐서는 비밀번호를 풀 수 없게 합니다. 대신 다른 컴퓨터로 옮길 때 열쇠를 함께 옮겨야 합니다. |
| 진단 묶음에는 연결의 이름, 종류, 주소와 포트, 접속해 본 결과만 싣습니다. 계정, 비밀번호, 데이터베이스 이름, SQL 문은 싣지 않습니다. | 이 서버의 데이터베이스를 진단 묶음에 싣는 방식과 같습니다. |
| SQL 문, 칼럼 고르기, 연결의 주소를 바꾸면 다음 동기화가 모두 다시 읽습니다. | 앞서 기억한 값이 새 설정과 맞지 않기 때문입니다. |
| 본문은 그대로이고 제목, 메타데이터, 시행일, 볼 수 있는 대상만 바뀐 글도 반영합니다. | 지금 동기화는 내용이 같으면 다른 값을 고치지 않습니다. |
| 같은 ID의 행이 둘 나오면 그 동기화를 실패로 끝내고 아무것도 지우지 않습니다. | 조인을 잘못 적으면 흔히 생깁니다. 지금 규칙 그대로입니다. |
| 본문은 칼럼을 섞어 쓰는 틀로 적습니다(예: 제목 다음 줄에 본문). 본문이 HTML이라고 고르는 것은 ③의 HTML 변환을 켠 원천에서만 됩니다. | 제목은 조각에 저절로 들어가지 않아, 제목의 낱말로 찾으려면 본문에 넣어야 합니다. |
| 행마다 다른 그룹에 넣는 설정은 두지 않습니다. 그룹이 다르면 원천을 나눕니다. | 원천 하나가 그룹 하나에 연결되는 지금 규칙을 지킵니다. |
| 처음 값은 접속 10초, SQL 문 하나 5분, 목록 100만 항목입니다. 설정으로 바꿀 수 있습니다. | 100만 항목이면 메모리를 약 250MB 씁니다(앞서 잰 항목당 252바이트로 셈). |
| 연결 시험과 미리 보기는 30초보다 짧게 끝냅니다. | 관리자 페이지가 30초를 넘긴 요청을 끊습니다. |

**첨부와 변환**

| 정한 것 | 까닭 |
|---|---|
| 첨부는 부모 글의 그룹, 볼 수 있는 대상, 시행일, 메타데이터를 물려받습니다. 부모의 값만 바뀌면 첨부를 다시 받지 않고 값만 고칩니다. | 글은 못 보는데 첨부는 보이는 일을 막습니다. |
| 부모 글이 목록에 없는 첨부는 넣지 않고, 이미 있으면 지웁니다. | 글 SELECT에서 비공개 글을 빼고 첨부 SELECT에서 빼지 않아도 첨부가 새지 않게 합니다. |
| 글을 지우면 첨부와 나뉜 문서도 함께 지웁니다. 나뉜 문서 하나만 따로 지우거나 되살리지는 못합니다. | 다음 변환이 다시 만들기 때문입니다. |
| 변환은 그룹과 볼 수 있는 대상을 바꾸지 못합니다. | 권한은 원천과 운영자만 정합니다. |
| 변환은 따로 띄운 프로세스에서 시간과 메모리 한도를 걸고 돌립니다. | 플러그인이 멈추거나 메모리를 다 써도 서버와 작업자가 멈추지 않습니다. |
| 변환은 자기가 받는 형식의 문서에만 돌고, 켠 원천은 그 형식의 파일도 받습니다(예: HTML 정리를 켜면 `.html`). 새 버전으로 바꾸면 설정을 고친 것과 똑같이 다룹니다. | 새 버전의 결과가 옛 결과와 다를 수 있습니다. |
| 변환이 '넣지 않는다'고 한 문서는, 가져오는 원천에서는 이미 있던 것도 지우고, 밀어 넣는 원천에서는 '건너뜀'으로 남깁니다. | 밀어 넣는 원천은 보낸 쪽이 결과를 물어볼 수 있어야 합니다. |
| '원본 내려받기'는 밀어 넣는 원천에서는 받은 파일을 그대로 내고, 가져오는 원천에서 변환을 거친 문서는 변환 결과를 냅니다. | 보낸 파일과 내려받은 파일이 같아야 합니다. 가져오는 원천은 암호가 풀린 쪽처럼 사람이 읽을 수 있는 것을 냅니다. |
| '나뉨' 문서는 지식베이스의 문서 수에 세지 않습니다. | 내용은 나뉜 문서들이 가집니다. |

**변경분 동기화**

| 정한 것 | 까닭 |
|---|---|
| 지난번에 읽은 곳보다 조금 앞에서부터 겹쳐 읽습니다. 실패한 회차는 읽은 곳을 옮기지 않습니다. | 늦게 저장된 글을 놓치지 않습니다. |
| 앞 동기화가 돌고 있으면 변경분 일정은 '시작하지 않음'으로 남기고, 전체 일정은 도는 변경분 동기화가 끝난 뒤에 돕니다. 두 일정이 같은 때에 오거나 둘 다 놓쳤으면 전체만 한 번 돕니다. | 전체 동기화를 건너뛰면 지운 글이 남습니다. |
| 처음 도는 동기화와 SQL 문을 고친 뒤 첫 동기화는 전체로 돕니다. | 앞서 읽은 곳이 새 설정과 맞지 않습니다. |
| 삭제 표시 때문에 문서가 하나도 남지 않게 되면 지우지 않고 실패로 끝냅니다. | 목록이 비었을 때 지우지 않는 지금 보호와 같은 규칙입니다. |
| 첨부 표만 바뀐 경우는 첨부 표에도 기준 칼럼을 골랐을 때만 변경분 동기화가 알아챕니다. | 고르지 않으면 다음 전체 동기화까지 기다립니다. |

**버전**

커넥터 인터페이스(①②④)와 검색 도구 형식(②)은 칸을 더하는 변경이라 버전의 가운데 자리를 올리고, 변환 인터페이스(③)는 첫 버전을 냅니다. 수집 API는 `v1` 그대로입니다. 이미 만든 커넥터와 연동한 클라이언트는 고치지 않아도 됩니다.

### 8. 하지 않는 것

- 표의 숫자를 물어보면 SQL로 답하는 일(구조화 데이터). 클라이언트의 몫입니다(PRD).
- 데이터베이스에 쓰는 일, 데이터베이스의 변경 로그를 직접 읽는 일
- 커넥터를 따로 띄운 프로세스에서 부르는 일. SQL 제한 시간과 목록 상한으로 막습니다.
- 수집 API로 문서를 보낼 때 부모 문서를 적는 칸. 칸을 더하는 변경이라 필요할 때 더할 수 있습니다.
- 행마다 다른 그룹에 넣는 설정, 본문 틀의 조건문

### 9. 뒤로 넘기는 것

- **명세:** 키의 정확한 모양(ID 칼럼이 여럿일 때 잇는 방법), 용도별 SQL 문의 값 자리 이름, 연결을 재사용하는 방법, 겹쳐 읽는 시간의 처음 값, 열쇠를 만들고 바꾸는 명령의 이름, 변환을 글과 첨부 가운데 어디에 걸지 고르는 칸, 변환 하나가 낼 수 있는 문서 수의 상한
- **화면:** 네 기능 모두 명세 전에 화면을 그립니다(ADR 0026).
- **변경 기록 기능(change-log):** 연결을 만들고 고치고 지운 일, SQL 문과 칼럼 고르기를 고친 일, 변환을 켜고 끈 일을 기록 대상에 넣습니다.
- **문서 권한과 문서 최신성 기능:** 볼 수 있는 대상과 시행일의 칸은 그 두 기능이 만듭니다. 어느 쪽을 먼저 지어도 되고, 나중에 짓는 쪽이 SQL 원천의 칼럼 고르기와 잇습니다.

### 10. 다 만들었다고 보는 장면

1. **①** PostgreSQL과 MariaDB에 든 표본 게시판을 SQL 원천으로 가져와 검색합니다. 행을 더하고 고치고 지우면 다음 동기화 뒤 검색 결과가 따라 바뀝니다. 연결 화면과 관리 API의 응답, 로그, 진단 묶음 어디에서도 비밀번호가 보이지 않습니다.
2. **②** 글 하나에 첨부가 여럿인 표에서 파일 경로, BLOB, URL의 첨부가 글 아래에 묶여 보이고 따로 검색됩니다. 글을 지우면 첨부도 검색에서 빠집니다.
3. **③** HTML 정리를 켜면 본문의 태그가 사라진 채 색인됩니다. 문서 하나를 셋으로 나누는 시험용 변환을 켜면 원래 문서가 '나뉨'으로 바뀌고 셋이 따로 검색됩니다.
4. **④** 변경분 동기화가 바뀐 글만 읽어 반영하고, 삭제 표시가 선 글을 검색에서 뺍니다. 표시 없이 지운 글은 다음 전체 동기화 뒤에 빠집니다.

### 11. 고칠 곳

확정하시면 아래 문서를 고치거나 새로 씁니다. 코드와 시험은 이번에 고치지 않고 구현 티켓에서 고칩니다.

| 파일 | 무엇을 |
|---|---|
| `docs/adr/`의 새 ADR 여섯(0038부터)과 `docs/adr/README.md` | SQL 원천, 연결과 비밀번호, 드라이버, 첨부, 변환, 변경분 동기화를 결정마다 하나씩 초안으로 쓰고 색인에 줄을 더합니다. |
| 앞선 ADR 가운데 이번 결정이 문장을 바꾸는 것(0003, 0008, 0012, 0013, 0021, 0022, 0023, 0024, 0025, 0028) | 본문은 그대로 두고, 바뀐 문장 뒤에 새 ADR을 가리키는 표시를 답니다. 0012, 0013, 0022, 0023에는 이력도 한 항목씩 적습니다. |
| `GLOSSARY.md` | 새 항목 다섯(연결, 부모 문서, 나뉨, 전체 동기화, 변경분 동기화)을 더하고, 뜻이 넓어진 항목(키, 문서, 원본, 동기화, 삭제 반영, 일정, 동기화 기록, 건너뜀, 커넥터, 변환, 시스템 관리자, 관리자, 백업)을 고칩니다. '연결'은 '원천을 그룹에 연결'과 '연결 확인'에 이미 쓰는 말이라 가르는 문장을 넣습니다. |
| `.scratch/db-source/plan.md` | 범위를 ①로 줄이고 설계 줄과 화면 차례, 수락 장면을 적습니다. |
| 새 기능 계획 셋(`attachment-docs`, `transform-step`, `delta-sync`) | ②③④의 범위, 화면 차례, 수락 장면을 적습니다. |
| `.scratch/change-log/plan.md` | 9번에 적은 넘기는 일을 한 문단 더합니다. |
| `.scratch/plan.md` | 손으로 고치지 않고 도구로 다시 만듭니다. |
| `.scratch/db-source/probes/` | 데이터베이스 넷에 붙여 잰 스크립트와 출력, 판정을 적은 README를 함께 커밋합니다. |
| `docs/journal/`의 새 일지 | 물은 것과 답을 글자 그대로 옮긴 설계 일지를 씁니다. |

고치지 않는 곳은 다음과 같습니다.

- `docs/PRD.md`: 1.0 목록의 "SQL 원천"과 부딪치는 문장이 없습니다.
- `docs/constitution/operations.md`: "비밀 값은 `.env`나 설치 환경의 비밀 저장소에만 둔다"는 이 저장소에 두는 개발용 값의 규칙으로 읽었습니다. 로그인 서명 키도 이미 제품의 데이터베이스에 둡니다(ADR 0025). 암호화한 비밀번호를 제품의 데이터베이스에 두는 것이 이 문장과 어긋난다고 보시면 알려 주세요.
- `docs/constitution/tech.md`: 새 라이브러리와 명령은 그것을 들이는 구현 티켓에서 고칩니다(앞선 기능들이 한 방식).

### 12. 알려 둘 것

- 원천을 만드는 운영자는 그 연결의 계정이 읽을 수 있는 표를 모두 읽을 수 있습니다. 그래서 계정의 권한을 필요한 표로 좁히라고 연결 화면과 설치 안내에 적습니다.
- 기준 칼럼을 고른 원천에서 그 칼럼은 그대로 두고 본문만 고친 글은 '모두 다시 읽기'를 돌릴 때까지 반영되지 않습니다.
- 비공개로 바뀐 글을 SELECT의 WHERE로 빼면 다음 전체 동기화까지 검색에 남습니다. 바로 빼려면 삭제 표시로 적어야 하고, 화면의 도움말에 적습니다.
- ①만 먼저 내면 HTML로 된 본문은 태그가 섞인 채 색인됩니다. ③이 나오면 정리됩니다.
- 업그레이드한 뒤 첫 동기화에서 서버 폴더에 있던 `.txt` 파일이 한꺼번에 들어옵니다. 원하지 않으면 제외 패턴을 먼저 적어야 하고, 업그레이드 안내에 적습니다.
- 나란히 도는 다른 설계(hwp-binary)가 ADR 0037을 씁니다. 번호나 같은 줄이 겹치면 뒤에 합치는 쪽이 옮깁니다.
- ADR 초안은 셀프 리뷰와 PR 직전 리뷰를 거친 뒤에 한 번 더 보여 드리고 승인받겠습니다.

## 반영한 것

- **새 ADR 여섯(상태는 `proposed`).** 0038(SQL 원천: 운영자의 SELECT를 감싸 읽고 칼럼마다 쓰임을 고른다), 0039(연결을 따로 등록하고 비밀번호를 암호화한다), 0040(드라이버 넷을 이미지에 넣고 나머지는 ODBC로 붙인다), 0041(첨부는 따로 검색되는 문서이고 '부모 문서' 칸을 둔다), 0042(변환은 하나를 받아 0개에서 여럿까지 낸다), 0043(변경분 동기화를 더하고 일정을 둘로 둔다). Considered Options는 사용자가 고르지 않은 안이다. 근거의 말은 셋이다. "이 세션이 읽었다"는 커밋 `ca0004a9`의 코드, "행"은 `.scratch/db-source/probes/sql-drivers/run_out.txt`의 줄, "보고"는 위 "확인한 것"의 서브에이전트 보고다.
- **앞선 ADR 열둘.** 0003, 0008, 0012, 0013, 0015, 0021, 0022, 0023, 0024, 0025, 0028, 0036의 본문에서 이번 결정이 바꾼 문장 뒤에 포인터 35개를 달았다(셀프 리뷰를 반영하며 0022, 0024, 0036에 하나씩 늘었다). 0012, 0013, 0022, 0023에는 이력을 한 항목씩 적었다(제목은 "SQL 원천의 설계가 목록의 항목에 칸 둘을 더하고, 바뀐 것만 묻는 메서드를 짓고, 지운 글을 표시로도 받는다", "변환을 켠 가져오는 원천은 변환 결과를 파일 저장소에 둔다", "변경분 동기화를 더하고 일정을 둘로 둔다", "SQL 커넥터도 스레드에서 부르고, 목록 전체에 항목 수의 상한을 둔다"). 본문의 다른 글자는 고치지 않았다.
- **ADR 색인(`docs/adr/README.md`).** 여섯 줄을 더했다.
- **용어집(`GLOSSARY.md`).** 새 항목 여섯(연결, 부모 문서, 첨부, 전체 동기화, 변경분 동기화, 나뉨)을 더하고, 뜻이 넓어지거나 가르는 말이 붙은 항목 열다섯(키, 문서, 원본, 소속, 평가할 수 없음, 동기화, 삭제 반영, 일정, 동기화 기록, 건너뜀, 커넥터, 변환, 시스템 관리자, 관리자, 백업)을 고쳤다. "연결"에는 원천을 그룹에 연결하는 일과 연결 확인에 이미 쓰는 말이라 가르는 문장을 넣었다.
- **기능 계획 일곱.** `.scratch/db-source/plan.md`는 범위를 SQL 원천과 연결로 줄이고 설계 줄, 화면 차례, 구현 티켓이 고칠 곳, 앞선 기능들이 넘긴 물음의 답, 수락 장면을 적었다. 새 계획 셋(`.scratch/attachment-docs/plan.md`, `.scratch/transform-step/plan.md`, `.scratch/delta-sync/plan.md`)은 슬라이스 3이고 `db-source`에 막혀 있다. `.scratch/change-log/plan.md`, `.scratch/doc-permission/plan.md`, `.scratch/doc-freshness/plan.md`에는 이 설계가 넘긴 것을 한 문단씩 더했다.
- **전체 계획(`.scratch/plan.md`).** `uv run python tools/plan_table.py`를 돌려 다시 만들었다. db-source 행의 설명이 바뀌고 새 기능 셋의 행이 생겼다.
- **프로브(`.scratch/db-source/probes/`).** 스크립트 둘(`probe.py`, `run.py`)과 `Dockerfile`, 출력 하나(`run_out.txt`), README 둘이다.

고치지 않은 것은 합의 요약 11절에 적은 대로 `docs/PRD.md`, `docs/constitution/operations.md`, `docs/constitution/tech.md`다. 코드와 시험도 고치지 않았다(설계 PR은 `src/`를 바꾸지 않는다).

### 합의 요약과 달라진 것 (승인 때 알린다)

1. **포인터를 단 ADR이 하나 늘었다.** 요약 11절의 목록에 없던 ADR 0015에도 달았다. 오류의 글을 싣지 않는다는 문장이 미리 보기의 오류 글(호출 12의 질문 1)과 연결 시험 때문에 달라졌다.
2. **비밀번호를 다시 적게 하는 경우가 넓어졌다.** 요약 7절은 연결의 주소나 계정을 바꿀 때라고 적었다. ADR 0039는 데이터베이스의 종류, 포트, ODBC의 드라이버 이름과 추가 옵션, 웹 주소의 허용 주소(토큰)에도, 그리고 저장하기 전의 연결 시험에도 같은 규칙을 건다. 저장된 비밀번호가 다른 서버로 나가는 길을 모두 막으려는 것이다.
3. **오류 글에서 가리는 글자를 정했다.** 미리 보기의 오류 글에서는 연결의 주소와 계정의 글자를, 연결 시험의 글에서는 비밀번호의 글자를 가린다. MariaDB는 권한 오류에 계정 이름과 접속한 곳의 주소를 적었다(`run_out.txt` 163행).
4. **글 하나를 읽을 때도 행이 둘이면 실패로 끝낸다.** 요약은 목록에서 같은 ID가 둘 나올 때만 적었다. 쪽을 나눠 받으면 경계에서 겹친 ID를 놓칠 수 있어 더했다.
5. **내용이 같아도 갱신일까지 반영한다.** 요약 7절은 제목, 메타데이터, 시행일, 볼 수 있는 대상만 적었다. 이 규칙은 서버 폴더 원천에도 걸려, 내용은 그대로이고 수정 시각만 바뀐 파일의 갱신일이 바뀐다.
6. **모두 다시 읽게 하는 설정에 시간대가 들었다.** 요약은 SQL 문, 칼럼 고르기, 연결의 주소라고 적었다. 연결의 시간대처럼 읽은 값을 바꾸는 칸도 넣고, 정확한 목록은 명세에 넘겼다.
7. **목록의 상한은 서버 폴더 원천에도 걸린다.** 파일이 100만 개를 넘는 폴더를 이미 쓰는 설치는 설정을 올려야 한다.
8. **첨부와 변환이 만나는 자리를 정했다.** 변환이 넣지 않는다고 한 글의 첨부도 넣지 않는다. 글이 나뉘어도 첨부의 부모는 원래 글이다. 변환이 적은 시행일은 원천이 알려 준 값으로 다룬다.
9. **돌아오지 않는 접속의 규칙을 연결 시험, 미리 보기, 진단 점검에도 폈다.** 연결 시험과 미리 보기도 ADR 0023의 규칙(남아 있는 동안 다시 부르지 않는다)을 따르고, 진단 점검은 묶음을 만드는 한도 안에서 하며 끝내지 못하면 "확인 못 함"으로 적는다.
10. **변경분 동기화의 경우 넷을 더 적었다.** 볼 수 있는 대상만 바뀐 글은 기준 칼럼이 함께 바뀌어야 알고, 아니면 다음 전체 동기화가 반영한다. 용도마다 SQL을 따로 적은 원천은 바뀐 글을 내는 SQL 문도 적는다. 바뀐 글이 하나도 없는 회차는 성공이다. 글 몇 건만 읽지 못한 회차가 읽은 곳을 옮길지는 명세로 넘겼다.
11. **ODBC 드라이버 파일은 정한 폴더의 것만 부른다.** 요약은 설치하는 곳에서 드라이버 파일을 넣는다고만 적었다.
12. **고친 파일이 둘 늘었다.** 요약 11절에 없던 `.scratch/doc-permission/plan.md`와 `.scratch/doc-freshness/plan.md`에도 한 문단씩 더했다. 요약 9절이 두 기능에 넘긴다고 적은 것이다.

암호화 방식(AES-256-GCM)과 `cryptography` 라이브러리는 요약에 이름을 적지 않았고 ADR 0039에 적었다. 접속 10초, SQL 문 5분, 100만 항목의 처음 값은 요약과 같다.

## 옛 말 잔존

문서를 쓴 뒤 `CLAUDE.md` 작업 규약 4의 명령(`git grep --untracked -n -F '<옛 말>' -- . ':!docs/journal' ':!.scratch/retro-queue'`)을 저장소 루트에서 쳤다. 찾은 말과 판정이다.

- **"전체 대조", "빠른 갱신", "나온 항목", "페이징"(인터뷰 중에 쓴 말).** 앞의 둘은 용어집의 피할 말과 ADR 0043의 고르지 않은 안에 있고, "전체 대조"는 ADR 0012 16행의 거부한 안에도 있다(그때의 근거라 그대로 둔다). "나온 항목"은 `AccountList.tsx`의 "삐져나온 항목"뿐이고 "페이징"은 없다.
- **"증분".** 킥오프 입력 네 줄과 `.scratch/source-sync/plan.md` 15행(끝난 기능의 기록), 용어집의 피할 말, ADR 0012 16행, ADR 0043의 고르지 않은 안이다.
- **"자식 문서".** 킥오프 입력 118행(기록)뿐이다. 첨부를 가리키는 말은 용어집의 "부모 문서"와 "나뉨"으로 적었다.
- **"연결 문자열", "접속 문자열".** 살아 있는 문서와 코드에 나오는 것은 이 서버가 쓰는 PostgreSQL의 주소(`RAG_DATABASE_URL`)를 가리키는 다른 뜻이다. SQL 원천의 접속 정보를 이 말로 적은 것은 킥오프 입력 97행과 197행(기록), 그리고 이번에 쓴 ADR 0039 15행(통째로 받지 않는다는 설명)과 ADR 0040 59행(ODBC의 추가 옵션)뿐이다. 용어집은 "연결"의 피할 말로 적었다.
- **"변환 인터페이스", "변환 단계", "db-source가 만든다"(변환을 짓는 기능이 `transform-step`으로 바뀌었다).** ADR 0021 34행에는 포인터를 달았다. ADR 0007의 이력 2026-11-21에도 `Transform`의 Protocol을 db-source가 만든다는 문장이 있는데, 지난 이력 항목은 기록이라 포인터를 달지 않는다(`.claude/rules/adr.md`의 "달지 않는 것"). `.scratch/core/spec.md`와 `.scratch/source-sync/`의 문장은 끝난 기능의 기록이다. `src/rag_engine/domain/ports.py` 15~16행과 `src/rag_engine/server/release_info.py` 8~9행의 주석은 구현 티켓이 고칠 자리로 `.scratch/transform-step/plan.md`에 적었다. 웹의 `Markdown.tsx`에 있는 "변환 단계"는 다른 뜻이다.
- **`changes_since`를 미뤘다는 말.** ADR 0012의 본문에는 포인터를 달았다. `.scratch/core/spec.md` 265행은 끝난 기능의 기록이다.
- **"db-source가 정한다".** `.scratch/source-sync/spec.md` 165행과 198행이다. 끝난 기능의 명세가 넘긴 기록이고, 넘긴 물음의 답은 `.scratch/db-source/plan.md`에 모아 적었다.
- **받는 형식.** `docs/PRD.md` 19행("PDF, DOCX, HWPX를 수집해")은 0.1의 범위라 여전히 참이다. `docs/release-notes/`의 두 파일은 낸 릴리스의 글이다. `deploy/standalone/README.md`와 `docs/constitution/tech.md`의 파서 칸은 `.txt`를 받게 하는 구현 티켓이 고친다(`.scratch/db-source/plan.md`의 "구현 티켓이 고칠 곳").
- **내용이 같으면 다른 칸을 고치지 않는다는 말.** ADR 0035 37행은 지금 동기화가 그렇다고 적고 시행일을 그 규칙에서 뺀다. ADR 0038이 나머지 값도 뺐다. 앞의 문장은 그때의 코드를 적은 것이고 시행일을 뺀다는 결정은 그대로라 포인터를 달지 않았다.
- **진단 묶음에 싣지 않는 비밀 값.** ADR 0032 24행은 싣지 않는 비밀 값을 하나씩 적는다. 연결의 비밀번호도 싣지 않는다는 것이 ADR 0039에 더해질 뿐이고 적힌 값은 여전히 싣지 않으므로 포인터를 달지 않았다.
- **열린 대기열 항목과 최신 일지의 다음 절.** 열린 항목 가운데 db-source를 적은 것은 `design-pins-next-contract-version`과 `review-fix-sentence-overstates-adr`인데, 지난 사건의 기록이고 앞으로의 지시에 옛 뜻이 남은 것은 없다. 최신 일지 아홉의 다음 절에서도 이번 결정으로 틀려진 문장을 찾지 못했다.

## 형제와 겹침 확인

- `git branch --show-current`: `docs/db-source-design`. `git fetch origin` 뒤 `origin/dev`는 `ca0004a9`로 이 브랜치가 갈라져 나온 자리와 같다.
- `uv run python tools/sibling_overlap.py`: 0으로 끝났다. 형제가 쓴 가장 높은 헌법 버전은 3.0.1(`origin/dev`)이고 이 브랜치는 헌법을 고치지 않는다. 이 브랜치의 새 번호는 ADR 0038부터 0043까지이고 번호 겹침은 없다.
- 함께 고친 파일은 넷이다. PR 243(group-kb 티켓 14)과 `.scratch/plan.md`, 워크트리 `doc-permission-screens`와 `.scratch/doc-permission/plan.md`, 워크트리 `glossary-release-number-names`와 `.scratch/plan.md`, `GLOSSARY.md`, ADR 0008이다. 나중에 병합하는 쪽이 `origin/dev`를 합쳐 충돌을 푼다.
- `uv run python tools/check_adr_pointers.py`와 `uv run python tools/plan_table.py --check`: 둘 다 0으로 끝났다.

## 셀프 리뷰

`/code-review origin/dev`를 커밋 전에 돌렸다. 범위는 base `ca0004a96256b53471da439218aa066b8583262a`(`git merge-base origin/dev HEAD`), 바뀐 추적 파일 18개(+132, −46), 커밋 0개, 미추적 파일 16개(3,212행. 새 ADR 여섯, 새 기능 계획 셋, 프로브의 파일 여섯, 이 일지)다. 표준 축은 sonnet·high로, 명세 축은 모델을 주지 않고 나란히 보냈다. 명세는 티켓이 없어 이 일지의 "사용자가 넘긴 것", "물은 것과 답", "합의 요약"을 요구로 넘겼고, "반영한 것"과 "합의 요약과 달라진 것" 열둘은 요구가 아닌 리뷰어 참고로 갈라 넘겼다. 이 설계가 상태(문서의 '나뉨', 동기화의 종류와 읽은 위치, 연결)를 정하므로 명세 축 브리프에 전이의 교차를 밟는 (d) 줄을 붙였다. 에이전트가 단계대로 따르는 절차는 바꾸지 않아 갈래 밟기 문단은 붙이지 않았다.

### 표준 축의 보고

받은 글 그대로다.

> 표준 축 리뷰 결과입니다. Critical은 없고 Major가 1건입니다. 파일은 고치거나 만들지 않았고, 스테이징, 커밋, 브랜치 이동도 하지 않았습니다. `check_adr_pointers.py`와 `plan_table.py --check`는 둘 다 종료 코드 0입니다.
>
> **Major**
> 1. `docs/adr/0042-…md` 79행은 정답 문서가 '나뉨'이 되면 "놓친 것으로 센다"고 적습니다. ADR 0036 22행과 `GLOSSARY.md` 223행 '평가할 수 없음'의 규칙으로는 지표 계산에서 빼야 합니다. 문장이 틀렸거나 ADR 0036을 바꾸는 결정이며, 뒤의 경우에는 승인과 포인터가 필요합니다. (사실 오류, `src/`에서 해당 판정 코드는 찾지 못했습니다)
>
> **Minor (문서 규칙 위반과 사실 오류)**
> 2. ADR 0038 87행, ADR 0040 39행, `sql-drivers/README.md`의 "SQL Server에는 그런 설정이 없다(212행)"는 잰 값이 아닙니다. `probe.py`가 `has_read_only=False`일 때 고정 문구를 찍은 것입니다. (`issue-tracker.md` "프로브와 근거")
> 3. ADR 0040 49행은 pymssql이 네 형식 모두에서 그 행을 찾았다고 적지만, `run_out.txt` 220행의 DATETIME2(7) 같음 비교는 0건입니다. "그 값 이후(>=)"일 때만 맞습니다.
> 4. ADR 0040 23행은 "Oracle 11g 이하"를 ODBC로 붙인다면서 근거로 "버전 19가 11.2부터"를 듭니다. 11.1과 10g 이하의 길이 적혀 있지 않습니다.
> 5. ADR 0040 31행의 "ODBC에는 비동기가 없다"는 같은 문장이 드는 `aioodbc`(비동기 ODBC 드라이버)와 어긋납니다.
> 6. ADR 0040 68행은 첫 실행의 "Oracle이 4분 안에 뜨지 못했다"를 근거로 쓰는데, 프로브 `README.md` 7행은 첫 실행의 값을 어디에도 쓰지 않는다고 적습니다.
> 7. ADR 0040 61행의 `TBCLI_WCHAR_TYPE` "웹 검색 요약"은 일지에 그 내용이 없습니다(`TBCLI` 검색 0건, Tibero 글 주소만 있습니다). 85행의 Microsoft 조건 셋과 87행의 "MIT + NO CLAUDE License" 인용도 일지에 원문 기록이 없습니다. (`issue-tracker.md` 웹 요약과 인용 규칙)
> 8. ADR 0038 29행은 Azure AI Search도 SELECT나 뷰를 고르는 모양에 가깝다고 적지만, 일지 116행은 Azure가 표나 뷰만 고르고 질의는 쓰지 못한다고 적습니다.
> 9. 일지 245행은 `original.py` 77행을 `transform-step`이 고칠 자리로 "그 계획에 적었다"고 하지만, `.scratch/transform-step/plan.md`에는 없습니다. 12행의 주석 둘은 `ports.py`와 `release_info.py`뿐이고, 8행은 '원본 내려받기'가 ADR에 있다고만 적습니다.
> 10. ADR 0024 23행 "화면에서 지울 수 있는 문서는 밀어 넣는 원천의 문서뿐이다"에 포인터가 없습니다. ADR 0042 35행은 밀어 넣는 원천의 나뉜 문서를 하나씩 지우지 못하게 해 범위를 좁힙니다. (`.claude/rules/adr.md`)
> 11. 처음 나오는 곳에 풀이가 없는 말이 있습니다: ADR 0038의 '커넥터'(8행), '확인값', '메타데이터', ADR 0041의 'ETag'(58행), ADR 0042의 'entry point'(18행). (`CLAUDE.md` 원칙, 대기열 `adr-term-gloss-missing-at-first-use`의 4회차)
> 12. `GLOSSARY.md`의 연결(22행), 변경분 동기화(254행), 나뉨(290행)은 정의를 넘어 동작까지 적습니다. (`GLOSSARY-FORMAT.md`, 대기열 `glossary-entry-over-format`의 3회차)
> 13. (판단) `.scratch/db-source/plan.md` 10행과 20행은 ADR의 결정을 다시 적고, 8행과 `transform-step` 계획 10행은 계약의 모양을 적습니다. `issue-tracker.md`는 계약의 모양을 ADR 번호로만 가리키라고 합니다. 냄새로는 Duplicated Code입니다. (대기열 `feature-plan-repeats-design-decisions`의 4회차)
>
> **Nit**
> 14. ADR 0039 22행은 `cryptography`를 `mcp`가 끌어온다고만 적지만, 일지 64행은 `pdfminer-six` 경로도 듭니다.
> 15. ADR 0038 59행의 "전체가 올라오거나 한 행씩"에는 Oracle이 100행씩 받은 값(`run_out.txt` 289행)이 빠집니다.
> 16. ADR 0038 16행의 "뒤의 셋은 나란히 지을 수 있다"는 `attachment-docs`와 `transform-step`의 첫 티켓을 나란히 열지 않는다는 ADR 0041과 어긋나 읽힙니다.
> 17. ADR 0038 10행의 "열한 자리"는 ADR별 항목 합 12와 다릅니다(HTML 항목이 0038과 0042에 겹칩니다).
> 18. (판단) `GLOSSARY.md`는 '첨부'를 용어처럼 쓰면서 항목이 없고, '건너뜀'(285행)의 정의는 새로 넣은 "변환이 넣지 않는다고 한 문서"와 맞지 않습니다.
> 19. (판단) ADR 0043 38행의 "지울 ID를 내는 질의"는 용어집에서 검색 질문에 쓰는 '질의'를 씁니다.
> 20. ADR 0043 29행의 "그 값 뒤의 글"은 잰 조건이 ">="라 "그 값 이후"가 맞고, 30행의 "몇 시간씩"은 어림이라는 표시가 없습니다.
> 21. 일지 770행은 "고친 항목 열셋"이라 적지만 diff의 기존 용어집 항목 수정은 14개입니다(소속의 `_Avoid_`가 빠졌습니다).
>
> **확인해서 맞은 것**
> - ADR이 든 `src/`, `web/`, `pyproject.toml`, `Dockerfile`, `uv.lock`의 코드 줄과 동작은 `ca0004a9`에서 열어 대조했습니다.
> - ADR 0038과 0043의 시간, 메모리, 이미지 크기 수치는 `run_out.txt`와 맞습니다. 252바이트와 초당 37,527건은 `endless-list` 출력에 있고 어림 셈도 맞습니다.
> - 포인터 32개는 diff와 맞고, 이력 넷과 "계획 일곱", 화면 수 3/5/5/3도 맞습니다.
> - 대기열의 `design-pins-next-contract-version`과 `design-plan-omits-screen-first-step`은 이번에는 되풀이되지 않았습니다.
>
> **보지 못한 것:** 지정하신 표준 문서 가운데 `docs/agents/domain.md`와 `tech.md`는 읽지 않았고, `operations.md`는 비밀 값 대목 주변만 검색으로 봤습니다. 프로브는 돌리지 않았고 웹은 열지 않았습니다.
>
> 받는 본 세션에게: 일지를 쓰는 세션이면 이 보고를 받은 이 턴에 일지로 옮긴다. 고친 것과 남긴 것은 지적마다 판정한 턴에 옮긴다(code-review 6단계 끝).

### 명세 축의 보고

받은 글 그대로다. 끝의 `받는 본 세션에게:` 줄은 표준 축의 보고 끝에 있는 것과 같아 이쪽에서 뺐다.

> 명세 축 리뷰 결과입니다. Critical은 없고 Major 다섯, Minor 스물셋, Nit 여섯입니다. Major는 모두 변환(ADR 0042)이 변경분 동기화, 권한, 재색인, 삭제 보호와 만나는 자리에서 나왔습니다. 고른 설명에서 덜 옮겨진 것은 둘(6번, 23번)입니다. 파일은 고치거나 만들지 않았고 커밋, 스테이징, 브랜치 이동도 하지 않았습니다.
>
> `00NN`은 `C:\project\rag-engine\.claude\worktrees\db-source-design\docs\adr\00NN-*.md`입니다. 일지는 같은 작업 폴더의 `docs\journal\2026-12-23-1610-db-source-design.md`, 코드 파일은 `src\rag_engine\app\`에 있습니다. (a)~(d)는 지시문의 네 축입니다.
>
> **Major**
> 1. (c) 0043 32행은 위치를 버리는 조건을 "SQL 문이나 칼럼 고르기나 연결의 주소"로만 적어, 변환을 켜고 고치고 끄는 일과 플러그인을 올리는 일이 빠졌습니다. 변경분 동기화를 켠 원천은 다음 회차가 변경분이라 0042 46행 "가져오는 원천은 다음 동기화가 모두 다시 읽는다"가 깨집니다. 요구는 일지 521행 "처음 도는 동기화가 모든 문서를 다시 읽어"입니다. 0038 67행이 확인값에 넣는 연결의 시간대도 0043 32행에 없습니다.
> 2. (a·d, 권한) 나뉜 문서가 원래 문서의 볼 수 있는 대상을 물려받는다는 문장이 어디에도 없습니다. 0042 35행은 다시 보내기, 지우기, 복구, 그룹만 들고, 0041 23행과 `.scratch\doc-permission\plan.md` 28행은 첨부만 듭니다. 0033 20행대로면 대상이 없는 문서는 그룹 전체에 보입니다. 요구는 일지 690행 "변환은 그룹과 볼 수 있는 대상을 바꾸지 못합니다"입니다.
> 3. (d, 권한) 대상을 좁히면서 내용도 바꾼 글의 변환이 실패할 때입니다. 0042 31행은 "앞서 색인한 내용은 그대로 검색된다"고만 적어, 이미 읽은 좁은 대상을 바로 반영하는지가 없습니다. 반영하지 않으면 글과 첨부가 옛 권한으로 남아 0033 23행 "좁아지는 쪽만 바로 반영한다"와 어긋납니다. '누구나' 그룹의 글에 대상이 새로 붙어 옛 사본을 내릴 때(0033 25행) 첨부와 나뉜 문서도 함께 내리는지도 없습니다.
> 4. (d) '나뉨' 문서가 재색인이나 그룹 옮기기에 걸릴 때입니다. `reindex.py` 81~87행은 살아 있는 문서마다 `pending` 상태와 색인 작업을 넣고, `group_move.py` 153행은 PARSED나 SKIPPED가 아닌 문서에 색인 작업을 넣습니다. 그 작업이 '나뉨' 문서에 무엇을 남기는지 0042에 없고 80행의 명세 목록에도 없습니다. 원본이 색인돼 나뉜 문서와 함께 검색되거나, `pending`이 남아 새 색인 버전으로 영영 바뀌지 않습니다.
> 5. (d) 잘못된 변환이 모든 글에 빈 목록을 낼 때입니다. 0042 30행대로면 원천의 문서를 모두 지웁니다. 삭제 표시에는 "문서가 하나도 남지 않게 될 때는 지우지 않는다"(0043 41행)가 있는데 0042에는 없습니다. 지금 보호(`sync_source.py` 444~459행)는 변환 전의 목록만 보고, 불러 보니 목록에 하나라도 남으면 지나갔습니다.
>
> **Minor**
> 6. (a·b) 일지 489행의 고른 설명은 서버가 Tibero와 Altibase에서도 읽기 전용 트랜잭션으로 SQL 문을 실행한다고 했습니다. 0038 87~89행은 둘을 들지 않고, 0040 59~60행은 운영자가 적는 "접속한 직후 실행할 SQL 문"에 맡깁니다. 이 칸은 0039 15행, 합의 요약 670행, 열두 가지에 모두 없습니다.
> 7. (d) 동기화가 도는 중에 설정을 고치면 `pull_sources.py` 224~272행은 그대로 저장하고, 도는 동기화는 시작할 때 읽은 설정으로 끝까지 돕니다(`sync_source.py` 256~258행). 버린 위치를 그 동기화가 끝나며 다시 적으면 0043 수락 장면 6(59행)이 깨집니다.
> 8. (d) 변환을 끌 때의 규칙이 없습니다. 본문을 HTML로 고른 채 정리 변환을 끄면 0042 16·53행대로는 받지 않는 형식이 되어 동기화가 실패하는데, 58행은 태그가 든 본문으로 돌아온다고 합니다. 나뉜 문서를 지우는지, 변환이 하나도 없는 밀어 넣는 원천에서 '모두 다시 처리'를 누를 수 있는지도 없습니다.
> 9. (d) 내용은 같고 제목, 메타데이터, 시행일만 바뀐 글에 0038 68행대로 원천의 값을 적으면 변환이 적은 값(0042 14행)이 덮입니다. 변환을 다시 돌리는지, 나뉜 문서에도 옮기는지가 없습니다.
> 10. (d) 일시 실패한 색인을 다시 넣는 규칙(`sync_source.py` 631~669행)은 목록에 나온 키에만 걸립니다. 그래서 나뉜 문서는 스스로 다시 시도되지 않고, 변경분에 나오지 않은 글은 다음 전체까지 밀립니다. 변환 실패도 0042 31행은 "다음 동기화가 다시 시도한다"인데, 0043 78행이 명세에 넘긴 것은 "읽지 못한" 글뿐입니다.
> 11. (d) 변환이 뺀 글은 확인값을 적어 둘 문서가 없어(`sync_source.py` 533행) 전체 동기화마다 다시 읽고 다시 변환합니다. 치르는 값으로 적혀 있지 않습니다.
> 12. (d) 첨부 표만 바뀐 변경분에는 부모가 없으므로, 0041 26행 "부모가 목록에 없거나"를 글자대로 지으면 남아야 할 첨부를 지웁니다. 첨부 행만 지운 것은 글의 기준 칼럼이 그대로면 모르는데, 27행은 "바로 맞는다"고 적어 0043 42행과 어긋납니다.
> 13. (d) 미래 날짜의 수정 일시 하나가 위치를 그 날짜로 밀면(0043 31행 "가장 뒤의 값") 그 뒤 변경분은 0건으로 계속 성공합니다. 기준 칼럼이 빈 행이 변경분에 나오지 않는다는 말도 없습니다.
> 14. (d) 쪽을 나눠 받는 전체(0038 60행)가 겹치는 길이보다 오래 걸리면, 앞쪽을 읽은 뒤 바뀐 글을 위치가 지나칩니다. 59행의 "한 시점의 목록"도 SQL Server의 기본 격리 수준에서는 보장되지 않습니다(제 지식이고 프로브도 재지 않았습니다).
> 15. (d) 하나에서 여럿으로 바뀔 때(0042 29행) 원래 문서가 언제 검색에서 빠지는지 없습니다. 먼저 빼고 나뉜 문서의 색인이 실패하면 옛 내용도 새 내용도 검색되지 않습니다.
> 16. (d) 켜 둔 플러그인이 이미지에 없거나 인터페이스 버전의 앞자리가 다를 때가 0042 31행의 실패 목록에 없습니다. 변환 없이 지나가면 HTML이나 암호문이 색인됩니다.
> 17. (d) '모두 다시 처리', '다시 수집', 복구가 '나뉨' 문서, 변환에 실패한 문서, 변환이 건너뛴 문서에 어떻게 걸리는지 없습니다(0042 35·47행). 셋에서 둘로 줄어 지워진 나뉜 문서가 원래 문서의 복구 때 되살아나는지도 없습니다.
> 18. (d) 변경분 동기화를 켠 채 기준 칼럼을 뺄 때와, '변경분만'을 '모두 다시 읽기'나 '빈 목록도 반영'과 함께 고를 때가 없습니다(0043 33행은 켤 때만 적습니다).
> 19. (d) 전체가 기다리는 동안 도는 변경분을 취소하거나, 원천을 일시 중지하거나, 작업자를 다시 띄우면 그 전체가 도는지 없습니다(0043 48~49행).
> 20. (d) 삭제 기록을 다른 표에 남기는 원천에서 글을 되살려도 옛 기록이 남아 있으면, 0043 38행 "표시가 선 글은 목록에 있어도 지운다" 때문에 계속 검색되지 않습니다. 되살린 글을 그 SQL 문에서 빼라는 안내가 없습니다.
> 21. (d) 원천이 어느 웹 주소 연결을 쓰는지 적는 칸이 0041 31·39행에 없어, 0039 17행 "원천이 쓰는 연결은 지우지 못한다"를 판정할 수 없습니다. 허용 주소에서 빠진 첨부를 지우는지도 없습니다.
> 22. (c) 0038 44행 "글마다 한 번씩 읽으므로"는 지금 코드와 다릅니다. 가져온 문서는 원본을 두지 않아(`ingest.py` 197~210행) 색인 작업이 원천에서 한 번 더 읽습니다(`index_document.py` 272~309행). 일곱 시간 셈도 두 배가 됩니다.
> 23. (a) 일지 370행 "매핑 화면과 미리 보기, 시험이 두 길을 모두 다뤄야 하고"의 미리 보기가 0038 93행, 0043, `.scratch\delta-sync\plan.md` 8행에 없습니다. 지울 ID를 내는 SQL 문에 자리표를 두지 않기로 한 것(0043 39행)도 열두 가지에 없습니다.
> 24. (b) 열두 가지에 없는 결정이 더 있어 승인 때 함께 알려야 합니다. 설치처가 만든 커넥터에는 연결을 넘기지 않음(0039 18행), 변환 설정에 비밀 값을 넣지 않음(0042 17행), 첨부의 메타데이터가 부모 것을 이김(0041 25행), 첨부의 제목과 갱신일(33행), 경로와 BLOB의 확인값(37~38행), 나뉜 문서 하나의 다시 수집은 됨(0042 35행), 두 기능의 첫 티켓은 나란히 열지 않음(0041 19행)입니다.
> 25. (c) 0042 79행은 '나뉨'이 된 정답을 "놓친 것으로 센다"고 적는데, 0036 22행대로면 "평가할 수 없음"으로 빠집니다.
> 26. (주장) 0040 31행 "읽는 동안 다른 스레드가 멈춘 시간"은 재지 않았습니다. `probe.py`의 `_measure_neighbour`(713행)는 4초 걸리는 문장의 답을 기다리는 동안을 쟀습니다.
> 27. (주장) 0038 87행 "SQL Server에는 그런 설정이 없다(212행)"는 `probe.py` 954행의 고정 문구이고 잰 값이 아닙니다. 근거는 일지 79행의 보고입니다.
> 28. (주장) 0038 73행 "서버는 지금 키의 확장자로만 형식을 가른다"는 가져오는 원천에만 참입니다. 밀어 넣는 원천은 내용의 첫 바이트도 봅니다(`detect_media_type('123', b'%PDF-1.7 x')`가 `application/pdf`를 냈습니다).
>
> **Nit**
> 29. 0042 69행이 따옴표로 든 "가져오는 원천은 원본을 복사하지 않는다"는 ADR 0013에 없는 문장입니다. 원문은 0013 10행 "서버 경로 원천은 원본이 그 경로에 이미 있으므로 복사하지 않고 경로만 가리킨다"입니다.
> 30. 0043 22행은 전체 목록 끝에서도 커서를 내게 해 `list()`의 약속을 바꾸는데, ADR 0012 새 이력의 "달라진 것은 셋"에 없습니다.
> 31. 0022 14행 "내용이 같으면 다시 색인하지 않는다(ADR 0012)"는 변환을 고친 뒤에는 거짓인데, 포인터가 같은 문단의 첫 문장에만 있습니다.
> 32. 0039 22행은 `cryptography`를 `mcp`가 끌어온다고만 적습니다. 일지 64행은 길이 둘입니다.
> 33. 0040 49행 "그 뒤로 바뀐 글"과 0043 29~30행 "그 값 뒤의 글"은 `>=`로 쟀으므로 "그 값 이후"가 맞습니다(`run_out.txt` 220행도 "그 값 이후"입니다).
> 34. 0038 94행과 0039 44·48행의 "ADR 0032 이력 2026-12-14"는 같은 날 이력이 둘(105행, 119행)이라 제목까지 적어야 가려집니다.
>
> 24번의 마지막 항목과 25, 27, 32, 33번은 표준 축의 16, 1, 2, 14, 3·20번과 같은 지적입니다. 표준 축은 25번을 Major로 봤습니다.
>
> **맞다고 확인한 것**
> - 합의 요약 1~12절과 답을 받은 질문의 고른 설명을 문장마다 ADR, 기능 계획과 대 봤습니다. 위에 적은 것 말고는 빠지거나 달라진 것을 찾지 못했습니다.
> - 0038, 0040, 0043과 합의 요약 6절이 든 `run_out.txt`의 행과 수치가 모두 맞습니다. `probe.py`가 그 항목을 재는 것도 코드로 확인했습니다(26, 27, 33번 제외). 1초에 37,527개, 252바이트, 27초, 250MB도 맞습니다.
> - 코드를 든 파일과 행은 `ca0004a9`에서 모두 맞습니다. 같은 키 둘(`connector_error`), 목록 0건(`source_unreadable`), 모두 거절(`nothing_accepted`)은 함수를 불러 확인했습니다. 제목이 조각에 들어가지 않음, 확인값만 고침, 그룹 옮기기, 수집 API의 202는 코드로만 읽었습니다.
> - 질문 39, 답 35, 결정 31, 추천과 다른 11, 인터페이스를 더하는 설계 넷, 화면 3/5/5/3, 포인터 32개의 셈이 맞습니다.
> - 보편 주장 여섯(0039 18행, 0038 73행, 0041 63·67행, 0043 47·79행)은 반례를 찾지 못했습니다.
> - 새 ADR과 기능 계획의 따옴표 인용을 저장소와 대 봤습니다. 원문이 없는 것은 29번과 0040 87행 "MIT + NO CLAUDE License"(바깥 글이라 확인하지 못했습니다)뿐입니다.
> - `check_adr_pointers.py`와 `plan_table.py --check`는 둘 다 종료 코드 0입니다. 프로브와 시험은 돌리지 않았고 웹은 열지 않았습니다.

범위와 요약이다. base `ca0004a96256b53471da439218aa066b8583262a`, 바뀐 추적 파일 18개, 커밋 0개, 미추적 파일 16개를 봤다. 표준 축은 스물한 건(Critical 0, Major 1, Minor 12, Nit 8)이고 가장 무거운 것은 ADR 0042가 '나뉨'이 된 문서를 정답으로 적은 질의를 놓친 것으로 센다고 적은 것이다. 명세 축은 서른네 건(Critical 0, Major 5, Minor 23, Nit 6)이고 가장 무거운 것은 나뉜 문서가 볼 수 있는 대상을 물려받는다는 문장이 없어, 그대로 지으면 좁혀 둔 글이 그룹 전체에 보이는 것이다.

### 표준 축 지적의 판정

스물하나의 근거를 모두 열어 봤고 모두 사실이었다. 하나도 남기지 않고 고쳤다.

1. **Major(평가할 수 없는 기대 근거): 맞다. 고쳤다.** ADR 0036 22행과 용어집 '평가할 수 없음'은 검색될 수 없게 된 문서를 가리키는 질의를 지표에서 뺀다. ADR 0042의 문장을 그 규칙에 맞췄다. 변환 때문에 '나뉨'이 되거나 빠진 문서도 '평가할 수 없음'으로 세고, 글귀 없이 문서만 적은 기대 근거도 같으며, 명령줄 도구는 지금처럼 놓친 것으로 센다(ADR 0036 91행). ADR 0036이 든 경우에 하나를 더하는 것이라 그 문장에 포인터를 달고 용어집의 풀이에도 넣었다. 평가 화면 기능(`eval-screen`, 슬라이스 2)이 먼저 지어지므로 이 경우를 더하는 일은 `.scratch/transform-step/plan.md`에 적었다. 결정에 닿으므로 승인 때 알린다.
2. **Minor 2(SQL Server의 읽기 전용): 맞다. 고쳤다.** 212행은 `probe.py` 951~954행이 `has_read_only=False`(396행, 406행)일 때 찍는 고정 문구다. ADR 0038과 ADR 0040의 표는 보고(위 "확인한 것"의 읽기 전용 트랜잭션 항목)를 근거로 들고, 프로브 README의 표는 "재지 않았다"로 바꿨다.
3. **Minor 3(되돌려 견주기): 맞다. 고쳤다.** `run_out.txt` 220행의 `DATETIME2(7)`는 같은 값으로 0행, 그 값 이후로 1행이다. ADR 0040이 두 조건을 갈라 적는다.
4. **Minor 4(Oracle 11g 이하): 맞다. 고쳤다.** 조사 보고는 Instant Client 19가 11.2 이상에 붙는다고만 적었다. ADR 0040의 표와 ODBC 절, 프로브 README를 11.2로 좁히고, 더 앞선 버전은 붙이는 길을 찾지 못했다고 적었다. 인터뷰의 선택지와 합의 요약은 "11g 이하"라 승인 때 알린다.
5. **Minor 5(ODBC의 비동기): 맞다. 고쳤다.** aioodbc는 pyodbc를 스레드로 감싼 것이고, 비동기가 없는 것은 pyodbc 자체다. ADR 0040과 위 "확인한 것"을 고쳤다.
6. **Minor 6(첫 실행의 값): 맞다. 고쳤다.** ADR 0040은 Oracle이 늦게 뜬 것을 손으로 봤다고 적고, 프로브 README는 첫 실행에서 가져온 것이 그 하나라고 적는다.
7. **Minor 7(일지에 없는 근거): 맞다. 고쳤다.** 조사 보고의 원문에는 셋이 모두 있었는데 일지로 옮길 때 빠뜨렸다. 위 "확인한 것"에 Tibero의 환경 변수(웹 검색 요약), Microsoft의 조건 셋, asyncmy의 라이선스 이름을 넣고 ADR 0040에 "보고"를 달았다.
8. **Minor 8(Azure AI Search): 맞다. 고쳤다.** SELECT를 적게 하는 것은 Amazon Kendra뿐이라고 고쳤다.
9. **Minor 9(`original.py`): 맞다. 고쳤다.** `.scratch/transform-step/plan.md`의 고칠 자리에 넣었다.
10. **Minor 10(ADR 0024의 포인터): 맞다. 고쳤다.** 나뉜 문서는 밀어 넣는 원천의 것이라도 하나씩 지우지 못하므로 그 문장의 범위가 좁아졌다. 포인터를 달았다.
11. **Minor 11(처음 나오는 말의 풀이): 맞다. 고쳤다.** 든 넷만이 아니라 ADR 여섯 전체에서 용어집의 이름과 기술 용어가 처음 나오는 자리를 스크립트로 모아 하나씩 풀이를 붙였다. 두 번째 자리의 풀이는 뺐다.
12. **Minor 12(용어집의 풀이): 맞다. 고쳤다.** 연결, 변경분 동기화, 나뉨을 한두 문장으로 줄였다. 같은 까닭으로 커넥터의 풀이에 더했던 말(어디까지 읽었는지를 서버가 적어 둔다)도 뺐다.
13. **Minor 13(기능 계획의 되풀이): 맞다. 고쳤다.** `db-source`, `attachment-docs`, `transform-step`, `delta-sync`의 계획에서 계약의 모양과 결정을 다시 적은 문장을 ADR의 번호와 절 이름으로 바꿨다.
14. **Nit 14(`cryptography`): 맞다. 고쳤다.** 끌어오는 길 둘을 적었다.
15. **Nit 15(묶음의 크기): 맞다. 고쳤다.** "한 행씩"을 "너무 작은 묶음으로"로 바꿨다.
16. **Nit 16(나란히 지을 수 있는 셋): 맞다. 고쳤다.** 첨부와 변환의 첫 티켓은 차례로 연다는 문장을 붙였다.
17. **Nit 17(열한 자리와 열둘): 맞다. 고쳤다.** HTML 결정이 두 ADR의 수에 들어 겹친다고 적었다.
18. **Nit 18(첨부와 건너뜀): 맞다. 고쳤다.** 용어집에 '첨부'를 더하고, 건너뜀의 풀이에 변환이 넣지 않는다고 답한 경우를 넣었다.
19. **Nit 19(질의): 맞다. 고쳤다.** "SQL 문"으로 바꿨다.
20. **Nit 20(그 값 뒤와 몇 시간): 맞다. 고쳤다.** "그 값 이후"로 바꾸고 어림이라고 적었다.
21. **Nit 21(고친 항목의 수): 맞다. 고쳤다.** 소속까지 세고, 이번 반영으로 달라진 수와 함께 위 "반영한 것"을 고쳤다.

### 명세 축 지적의 판정

서른넷의 근거(코드, 앞선 ADR, 이 일지, 프로브)를 모두 열어 봤고 모두 사실이었다. 하나도 남기지 않고 고쳤다. 코드는 커밋 `ca0004a9`에서 읽었다.

1. **Major 1(위치를 버리는 조건): 맞다. 고쳤다.** 본 세션이 찾은 것의 2와 같다. 변환과 연결의 시간대가 들도록 일반 조항으로 바꿨다(ADR 0043 "어디까지 읽었는지").
2. **Major 2(나뉜 문서의 권한): 맞다. 고쳤다.** ADR 0033 20행에서 볼 수 있는 대상이 없는 문서는 그룹의 규칙만 따른다. 나뉜 문서가 원래 문서의 그룹, 볼 수 있는 대상, 제목, 메타데이터, 시행일, 갱신일을 물려받고 그룹과 볼 수 있는 대상은 변환이 바꾸지 못한다고 적었다(ADR 0042 "나뉜 문서를 다루는 법"). 첨부가 나뉜 경우도 ADR 0041에 적었고, `.scratch/doc-permission/plan.md`에 셋째로 넘겼다.
3. **Major 3(변환이 실패한 문서의 권한 좁히기): 맞다. 고쳤다.** ADR 0033 23행과 25행의 규칙은 내용을 넣지 못한 문서에도 걸려야 한다. ADR 0042에 변환이 실패해도 볼 수 있는 대상은 반영한다고, ADR 0041에 첨부도 같은 때에 따라간다고 적었다.
4. **Major 4('나뉨' 문서와 재색인): 맞다. 고쳤다.** `reindex.py` 81~88행은 지워지지 않은 문서마다 색인 작업을 넣고, `group_move.py` 153행은 파싱됨이나 건너뜀이 아닌 문서에 작업을 넣고, `version_switch.py` 17~34행은 대기가 하나라도 남으면 새 색인으로 바꾸지 않는다. 재색인과 그룹 옮기기가 '나뉨' 문서에 작업을 넣지 않고, 전환할 때도 기다리지 않는다고 적었다.
5. **Major 5(변환이 모두 빼는 실수): 맞다. 고쳤다.** 본 세션이 찾은 것의 3과 같다.
6. **Minor 6(Tibero와 Altibase의 읽기 전용): 맞다. 고쳤다.** 호출 9의 고른 설명은 서버가 두 데이터베이스에서도 읽기 전용 트랜잭션으로 실행한다고 했다. 연결의 종류에 둘을 따로 두고 서버가 접속한 직후 그 SQL 문을 실행한다고 고쳤다(ADR 0038 "읽기만 하기", ADR 0040 "ODBC 자리"). 운영자가 적는 "접속한 직후 실행할 SQL 문" 칸은 그 밖의 ODBC 데이터베이스를 위해 남기고 ADR 0039의 연결 칸에도 적었다.
7. **Minor 7(도는 동안 고친 설정): 맞다. 고쳤다.** `pull_sources.py` 224~272행은 도는 동기화를 보지 않고 저장하고, `sync_source.py` 256~258행은 시작할 때 읽은 설정으로 끝까지 돈다. 그런 동기화는 새 위치를 적지 않는다(ADR 0043).
8. **Minor 8(변환을 끌 때): 맞다. 고쳤다.** 끄는 것도 고친 것과 같이 반영하고, 변환을 모두 끈 뒤에도 '모두 다시 처리'를 누를 수 있으며, SQL 원천의 본문 형식을 일반 글로 함께 바꿔 저장한다고 적었다(ADR 0042 "변환을 켜거나 고친 뒤").
9. **Minor 9(변환이 적은 값이 덮임): 맞다. 고쳤다.** 내용이 같아도 변환이 받는 다른 값이 바뀌면 다시 돌린다(ADR 0042 "어디에서 도나").
10. **Minor 10(색인을 다시 시도하는 때): 맞다. 고쳤다.** 다시 넣는 규칙은 목록에 나온 문서에만 걸린다(`sync_source.py` 631~669행). 나뉜 문서는 원래 문서를 볼 때 함께 다시 시도하고(ADR 0042), 변경분에 나오지 않은 글은 다음 전체 동기화까지 기다린다고 치르는 값에 적었다(ADR 0043). 변환 실패는 본 세션이 찾은 것의 5와 같다.
11. **Minor 11(변환이 뺀 글을 되풀이해 읽음): 맞다. 고쳤다.** 치르는 값으로 적고, 많이 빼야 하면 SQL 문의 조건이나 제외 패턴으로 빼라고 안내한다(ADR 0042의 Consequences).
12. **Minor 12(변경분의 첨부): 맞다. 고쳤다.** 변경분에서 부모가 나오지 않은 것은 바뀌지 않았다는 뜻이라고 가르고, "바로 맞는다"를 글의 기준 칼럼도 함께 바뀌는 원천으로 좁혔다(ADR 0041 "물려받기").
13. **Minor 13(미래의 날짜와 빈 기준 칼럼): 맞다. 고쳤다.** 앞은 본 세션이 찾은 것의 7과 같고, 뒤는 ADR 0043에 적었다.
14. **Minor 14(쪽을 나눠 받는 전체와 SQL Server): 맞다. 고쳤다.** 본 세션이 찾은 것의 1과 같다.
15. **Minor 15(하나에서 여럿으로 바뀔 때): 맞다. 고쳤다.** 문서의 수가 바뀔 때는 새 내용이 색인될 때까지 옛 내용이 검색된다(ADR 0042). 나뉜 문서 가운데 몇만 색인에 실패했을 때는 명세에 넘겼다.
16. **Minor 16(부를 수 없는 변환): 맞다. 고쳤다.** 커넥터를 찾지 못했을 때(`sync_source.py` 338~351행)처럼 동기화를 실패로 끝낸다(ADR 0042 "어디에서 도나").
17. **Minor 17(다시 처리, 다시 수집, 복구): 맞다. 고쳤다.** 셋이 '나뉨' 문서와 실패하거나 건너뛴 문서에 어떻게 걸리는지, 변환의 결과에서 빠져 지워진 문서는 복구 때 돌아오지 않는다는 것을 적었다(ADR 0042).
18. **Minor 18(기준 칼럼을 뺄 때와 '변경분만'의 선택): 맞다. 고쳤다.** ADR 0043 "이름"과 "어디까지 읽었는지"에 적었다.
19. **Minor 19(기다리는 전체 동기화): 맞다. 고쳤다.** 취소하거나 작업자를 다시 띄워도 남고, 원천을 일시 중지하면 없어진다. 일시 중지가 다음 실행 시각을 비우는 지금 규칙(`pull_sources.py` 274~289행)과 같다(ADR 0043 "일정 둘").
20. **Minor 20(되살린 글): 맞다. 고쳤다.** 되살린 글이 지울 ID를 내는 SQL 문에서 빠져야 한다고 적고 안내에 넣게 했다(ADR 0043 "지운 글").
21. **Minor 21(웹 주소의 연결): 맞다. 고쳤다.** 첨부의 위치가 웹 주소면 연결을 고르게 하고, 허용한 주소에 들지 않게 된 첨부는 지운다(ADR 0041).
22. **Minor 22(글마다 두 번 읽음): 맞다. 고쳤다.** `ingest.py` 197~210행과 `index_document.py` 272~309행을 읽어 확인했다. ADR 0038의 셈을 일곱 시간에서 열다섯 시간으로 고쳤다.
23. **Minor 23(미리 보기의 지울 글): 맞다. 고쳤다.** ADR 0043, ADR 0038 "미리 보기", `.scratch/delta-sync/plan.md`의 그릴 화면에 넣었다. 지울 ID를 내는 SQL 문에 자리표를 두지 않는 것은 아래 "달라진 것"에 넣었다.
24. **Minor 24(알리지 않은 결정): 맞다.** 아래 "달라진 것"의 24에 모았다.
25. **Minor 25(평가할 수 없음): 맞다. 고쳤다.** 표준 축의 1과 같다.
26. **Minor 26(다른 스레드가 멈춘 시간): 맞다. 고쳤다.** `probe.py`의 `_measure_neighbour`는 4초 걸리는 SQL 문의 답을 기다리는 동안을 쟀다. ADR 0040의 문장을 그 조건으로 좁히고 "재지 않은 것"에 행을 많이 받는 동안을 더했다.
27. **Minor 27(212행): 맞다. 고쳤다.** 표준 축의 2와 같다.
28. **Minor 28(형식을 가르는 방법): 맞다. 고쳤다.** 키의 확장자로만 가르는 것은 가져오는 원천이라고 좁혔다(ADR 0038).
29. **Nit 29(ADR 0013의 인용): 맞다. 고쳤다.** 따옴표를 떼고 뜻으로 적었다.
30. **Nit 30(ADR 0012의 이력): 맞다. 고쳤다.** `changes_since`를 지은 커넥터는 목록 끝에서도 커서를 낸다고 이력에 더했다.
31. **Nit 31(ADR 0022의 포인터): 맞다. 고쳤다.** 그 문장 뒤에 포인터를 달았다.
32. **Nit 32(`cryptography`): 맞다. 고쳤다.** 표준 축의 14와 같다.
33. **Nit 33("그 값 이후"): 맞다. 고쳤다.** 표준 축의 3, 20과 같다.
34. **Nit 34(ADR 0032의 같은 날 이력 둘): 맞다. 고쳤다.** 이력의 제목까지 적었다(ADR 0038, ADR 0039).

### 고른 설명을 다시 대 본 것

두 축이 고른 설명에서 덜 옮겨졌다고 본 것은 6과 23 둘이고, 위와 같이 고쳤다. 고른 설명 자체가 틀렸던 것은 SQL Server의 목록 하나다(본 세션이 찾은 것의 1).

### 본 세션이 찾은 것

두 축의 보고를 기다리며 본 세션이 찾은 일곱이다. 모두 고쳤다.

1. **SQL Server의 목록은 한 시점의 모습이 아닐 수 있다.** 호출 5의 목록 받기 선택지와 ADR 0038은 끊어 받는 목록을 "한 시점의 목록"이라고 적고, 목록에 없는 글을 지워도 안전한 까닭으로 들었다. SQL Server의 처음 설정에서는 그렇지 않다(위 "확인한 것"의 "목록 하나가 한 시점의 모습인지"). 그대로 두면 셋이 생긴다. 목록에서 빠진 글이 지워졌다가 다음 동기화에서 돌아온다. 두 번 나온 글을 조인 실수로 보고 동기화가 실패한다. 목록에서 본 가장 뒤의 값을 변경분 동기화의 위치로 잡으면, 이미 읽고 지나온 글을 그 뒤에 고친 것을 건너뛴다. ADR 0038 "목록 받기"에 지우거나 실패로 끝내기 전에 그 글만 다시 읽는 규칙을, ADR 0043 "어디까지 읽었는지"에 새 위치가 읽기 시작한 때를 넘지 않는다는 규칙을 적었다. 고른 선택지의 설명이 틀렸으므로 승인 화면에서 바로잡고 다시 묻는다.
2. **변경분 동기화의 위치를 버리는 조건이 좁았다.** ADR 0043은 SQL 문, 칼럼 고르기, 연결의 주소를 바꿀 때만 버린다고 적었다. 변환을 고친 뒤의 첫 회차가 변경분이면 바뀐 글에만 새 변환이 돈다. 하나를 덧붙이지 않고 "바뀌지 않은 글의 결과까지 바꾸는 설정을 고치면 위치를 버린다"는 일반 조항으로 바꾸고 나열은 예시로 두었다.
3. **문서를 모두 지우는 실수를 막는 보호가 첨부와 변환에서 비어 있었다.** 지금 보호는 남은 항목이 하나도 없을 때만 걸린다(`src/rag_engine/app/sync_source.py` 444~459행의 `_guard_empty_list`). 글의 SELECT가 실수로 0행을 내도 첨부의 SELECT가 행을 내면 항목이 남아 보호가 걸리지 않고 글이 모두 지워진다. 변환이 모든 글을 넣지 않는다고 답해도 같다. ADR 0041과 ADR 0042에, 그렇게 빠진 것은 남은 문서로 세지 않는다고 적었다.
4. **변환만 고쳤을 때 운영자가 적은 날짜.** ADR 0035는 원천에서 문서의 내용이 바뀌어 다시 들어오면 확인한 날과 화면에서 적은 시행일을 비운다(28행, 38행). 변환을 켜서 결과가 달라진 것도 그렇게 다루면 날짜가 모두 사라진다. 받은 내용이 그대로면 비우지 않는다고 ADR 0042에 적었다.
5. **변환에 실패한 글과 변경분 동기화.** ADR 0042는 다음 동기화가 다시 시도한다고 적었는데, 위치를 옮긴 변경분 동기화에는 그 글이 다시 오지 않는다. "다음 전체 동기화"로 고치고, 변경분 동기화가 다시 시도할지는 ADR 0043이 명세에 넘기는 것에 넣었다. 부모 글을 읽지 못한 첨부(ADR 0041)도 같이 고쳤다.
6. **asyncmy의 라이선스 이름.** 표준 축의 7과 같은 자리다.
7. **기준 칼럼에 먼 미래의 날짜가 든 글.** 그 값을 위치로 적으면 그 뒤로 바뀐 글을 변경분 동기화가 모두 놓친다. ADR 0043에 막아야 한다고 적고 방법은 명세에 넘겼다.

### 셀프 리뷰를 반영하며 합의 요약과 달라진 것 (승인 때 알린다)

위 "합의 요약과 달라진 것" 열둘에 이어 번호를 붙인다.

13. **SQL Server의 목록은 한 시점의 모습이 아닐 수 있다. 고른 설명이 틀렸으므로 다시 묻는다.** 호출 5의 목록 받기 설명은 끊어 받는 목록을 한 시점의 목록이라고 적었다. SQL Server의 처음 설정에서는 받는 동안 고쳐진 글이 빠지거나 두 번 나올 수 있다. ADR 0038은 지우거나 실패로 끝내기 전에 그 글만 한 번 더 읽는 것으로 적어 두었고, 사용자의 답에 맞춰 고친다.
14. **평가의 '평가할 수 없음'에 경우가 하나 는다.** 변환 때문에 '나뉨'이 되거나 빠진 문서를 정답으로 적어 둔 질의다. 그래서 ADR 0036에도 포인터를 달았다. 요약 11절의 목록에 없던 ADR이다.
15. **ODBC로 붙는 오래된 Oracle은 11.2부터다.** 요약과 인터뷰의 선택지는 "11g 이하"라고 적었다. 11.2보다 앞선 버전을 붙이는 길은 찾지 못했다.
16. **변경분 동기화가 읽은 곳을 다루는 규칙이 셋 늘었다.** 새 위치는 읽기 시작한 때를 넘지 않는다. 바뀌지 않은 글의 결과까지 바꾸는 설정(SQL 문, 칼럼 고르기, 연결의 주소와 시간대, 변환, 제외 패턴, 삭제 표시)을 고치면 위치를 버리고 다음 회차를 전체로 돈다. 도는 동안 그런 설정을 고쳤으면 새 위치를 적지 않는다.
17. **변경분 동기화를 고를 때의 제한과 치르는 값을 적었다.** '모두 다시 읽기'와 '빈 목록도 반영'은 '전체'에서만 켤 수 있다. 켜 둔 동안에는 기준 칼럼을 뺄 수 없다. 기준 칼럼이 빈 글, 색인이 잠깐의 까닭으로 실패한 글은 다음 전체 동기화까지 기다린다. 기다리는 전체 동기화는 취소하거나 작업자를 다시 띄워도 남고, 원천을 일시 중지하면 없어진다.
18. **지울 ID를 내는 SQL 문에는 자리표를 두지 않는다.** 지난번에 읽은 곳을 넣어 주지 않으므로 그 문장 안에서 스스로 조건을 건다. 되살린 글은 그 문장에서 빠지게 적어야 한다. 미리 보기가 지울 글도 보인다.
19. **문서를 모두 지우는 실수를 막는 보호가 첨부와 변환에도 걸린다.** 부모가 없어 빠진 첨부와 변환이 뺀 문서는 남은 문서로 세지 않는다.
20. **나뉜 문서의 규칙을 채웠다.** 원래 문서의 그룹, 볼 수 있는 대상, 제목, 메타데이터, 시행일, 갱신일을 물려받는다. 대상을 좁히면 나뉜 문서도 같은 때에 좁아진다. 문서의 수가 바뀔 때는 새 내용이 색인될 때까지 옛 내용이 검색된다. 재색인과 그룹 옮기기는 '나뉨' 문서를 건너뛴다. 색인에 실패한 나뉜 문서는 원래 문서를 볼 때 함께 다시 시도한다. 변환의 결과에서 빠져 지워진 문서는 복구 때 돌아오지 않는다.
21. **변환의 규칙을 채웠다.** 변환이 실패해도 볼 수 있는 대상은 반영한다. 내용이 같아도 제목, 메타데이터, 시행일, 갱신일이 바뀌면 다시 돌린다. 켜 둔 변환을 부를 수 없으면 가져오는 원천은 동기화를 실패로 끝내고 밀어 넣는 원천은 문서를 '실패'로 둔다. 끄는 것도 고친 것과 같은 길로 반영한다. 변환만 고쳤을 때는 확인한 날과 화면에서 적은 시행일을 비우지 않는다.
22. **Tibero와 Altibase의 읽기 전용은 서버가 건다.** 그 밖의 ODBC 데이터베이스를 위해 연결에 "접속한 직후 실행할 SQL 문" 칸이 는다. 계정의 권한을 좁히라는 알림은 재어 본 PostgreSQL과 MariaDB가 아니면 모두 보인다.
23. **첨부가 웹 주소에 있으면 원천에서 연결을 고른다.** 허용한 주소에 들지 않게 된 첨부는 다음 동기화가 지운다. 글이 좁아지거나 검색에서 내려가면 첨부도 같은 때에 따라간다.
24. **묻지 않고 정한 그 밖의 것(명세 축의 24가 모은 것).** 설치처가 만든 커넥터에는 연결을 넘기지 않는다(ADR 0039). 변환의 설정에 비밀 값을 넣지 않는다(ADR 0042). 첨부가 따로 가진 메타데이터는 부모의 것을 이긴다. 첨부의 제목은 원래 파일 이름이고, 갱신일은 고른 칼럼이 없으면 글의 것이다. 바뀐 첨부는 파일이면 수정 시각과 크기로, 데이터베이스 안의 파일이면 바이트 수로 알아본다. 첨부와 변환 두 기능의 첫 티켓은 나란히 열지 않는다(모두 ADR 0041). 색인에 실패한 나뉜 문서 하나를 다시 수집하는 것은 된다(ADR 0042).

### 반영하며 새로 쓴 사실 문장 (PR 직전 리뷰에 밀 주장으로 넘긴다)

저장소에 있는 글자 그대로다(스크립트로 대 봤다). 위 "확인한 것"의 "목록 하나가 한 시점의 모습인지" 절도 이때 더했다.

1. ADR 0038: Azure AI Search도 읽는 곳 하나에 쓰임을 붙이지만, 표나 뷰만 고르게 하고 SQL 문은 받지 않는다(보고).
2. ADR 0038: 처음 들어오는 글은 원천에서 두 번 읽는다. 동기화가 한 번 읽고, 원본을 서버에 두지 않으므로 색인 작업이 한 번 더 읽는다(이 세션이 읽었다. `src/rag_engine/app/index_document.py` 272~309행. 변환을 거친 글은 저장해 둔 결과를 읽어 한 번이다. ADR 0042). 그래서 이 시간이 글 수의 두 배만큼 쌓인다. 한 건에 263밀리초면 글 10만 건에 열다섯 시간쯤이다(셈).
3. ADR 0038: SQL 문 하나를 끊어 받는 목록은 PostgreSQL, MariaDB(InnoDB 표), Oracle에서는 시작한 때의 모습을 끝까지 낸다. SQL Server에서는 데이터베이스의 설정 `READ_COMMITTED_SNAPSHOT`이 꺼져 있으면, 표의 색인을 훑어 목록을 내는 동안 그 색인의 칼럼(예: 수정 일시)이 바뀐 글이 목록에서 빠지거나 두 번 나올 수 있다. 직접 설치한 SQL Server는 꺼진 것이 처음 값이고 Azure SQL Database는 켜진 것이 처음 값이다(모두 보고).
4. ADR 0038: 같은 키를 두 번 낸 커넥터의 동기화를 실패로 끝내는 지금 규칙은 다른 원천에 그대로 남는다(이 세션이 읽었다. `src/rag_engine/app/sync_source.py` 412~422행).
5. ADR 0038: 가져오는 원천에서는 지금 키의 확장자로만 형식을 가른다(이 세션이 읽었다. `src/rag_engine/app/sync_source.py` 556행, 커넥터 인터페이스의 약속은 `src/rag_engine/domain/connectors.py` 17~18행).
6. ADR 0038: SQL Server에는 그런 설정이 없다(보고. `ApplicationIntent`는 어느 서버로 붙을지 고르는 값이다). CUBRID에도 없다(보고. 11.4 설명서의 원문). Tibero와 Altibase에는 거는 SQL 문이 있어(보고) 서버가 접속한 직후에 실행한다. 이 둘은 재지 않았고, 어떤 쓰기까지 막히는지도 확인하지 못했다.
7. ADR 0039: `cryptography`는 `mcp`(`pyjwt`를 거쳐)와 `pdfplumber`(`pdfminer-six`를 거쳐)가 끌어와 이미 잠금 파일에 있고(50.0.2. 이 세션이 `uv.lock` 230행을 읽고 `uv tree`로 봤다)
8. ADR 0040: Instant Client 19가 11.2부터 붙고(보고), 그보다 앞선 버전에 붙는 드라이버는 조사하지 않았다.
9. ADR 0040: SQL Server의 비동기 드라이버 aioodbc는 ODBC를 부르는 pyodbc를 스레드로 감싼 것이고 2023년 10월 뒤로 새 버전이 없다. Oracle의 thick 방식(Oracle 클라이언트를 거치는 방식)과 pyodbc 자체에는 비동기가 없다(보고).
10. ADR 0040: SQL 문의 답을 기다리는 동안 다른 스레드가 멈춘 시간은 길어야 11밀리초였다(37행, 87행, 135행, 190행, 242행, 295행). 행을 많이 받아 옮기는 동안은 재지 않았다.
11. ADR 0040: 받은 수정 일시를 다시 넘겨 "그 값 이후의 글"을 찾을 때, pymssql은 잰 네 형식에서 모두 그 행을 찾았고(218~221행) FreeTDS ODBC는 `DATETIME`과 `DATETIMEOFFSET`에서 찾지 못했다(270행, 273행). "그 값과 같은 글"로 견주면 pymssql도 `DATETIME2(7)`에서는 찾지 못했다(220행).
12. ADR 0040: 그 SQL 문은 두 제품의 설명서에 있고(보고), 붙여 재지는 않았다.
13. ADR 0042: 가져오는 원천은 커넥터를 찾지 못했을 때처럼 동기화를 실패로 끝내고 아무것도 넣거나 지우지 않는다(이 세션이 읽었다. `src/rag_engine/app/sync_source.py` 338~351행).
14. ADR 0042: 지금 동기화는 바뀌지 않은 문서라도 일시적인 까닭(예: 글의 뜻을 숫자로 바꾸는 임베딩 서버가 잠깐 멈춤)으로 실패해 있으면 색인 작업을 다시 넣는다(이 세션이 읽었다. `src/rag_engine/app/sync_source.py` 645~669행).
15. ADR 0042: 지금 재색인은 지워지지 않은 문서마다 색인 작업을 넣고 모두 끝나야 새 색인으로 바꾼다(이 세션이 읽었다. `src/rag_engine/app/reindex.py` 81~88행, `src/rag_engine/app/version_switch.py` 17~34행).
16. ADR 0042: `src/rag_engine/app/sync_source.py` 528~537행은 이미 있는 문서의 변경 확인값만 견준다
17. ADR 0042: 바꾸지 않으면 모든 글이 받지 않는 형식이 되어 동기화가 실패한다.
18. ADR 0042: 관리자 페이지의 평가는 그 질의를 놓친 것으로 세지 않고 '평가할 수 없음'으로 세어 지표에서 뺀다.
19. ADR 0042: 명령줄 도구는 지금처럼 놓친 것으로 센다.
20. ADR 0043: SQL Server의 `DATETIME2(7)`과 Oracle의 `TIMESTAMP(6)`에서 받은 값을 그대로 다시 넘기면 "그 값과 같은 글"로는 찾지 못했고 "그 값 이후의 글"로는 찾았다(220행, 325행).
21. ADR 0043: 드라이버가 시간대를 떼고 값을 주어, 받은 값을 다시 넘기면 "그 값 이후의 글"로도 찾지 못했다(326행).
22. ADR 0043: 동기화는 시작할 때 읽은 설정으로 끝까지 돌므로(이 세션이 읽었다. `src/rag_engine/app/sync_source.py` 256~258행), 적으면 버린 위치가 되살아난다.
23. ADR 0043: 지금 일시 중지의 규칙 그대로다(이 세션이 읽었다. `src/rag_engine/app/pull_sources.py` 274~289행).
24. ADR 0043: 동기화는 받은 목록에 나온 글만 다시 시도하므로(이 세션이 읽었다. `src/rag_engine/app/sync_source.py` 645~669행), 변경분에 나오지 않은 글은 다음 전체 동기화까지 기다린다.
25. `.scratch/transform-step/plan.md`: `src/rag_engine/app/original.py` 77행은 밀어 넣는 원천인지로만 갈라, 가져오는 원천의 문서는 저장한 변환 결과가 있어도 원천을 다시 읽는다
26. `.scratch/db-source/probes/sql-drivers/README.md`: SQL Server에는 읽기 전용 트랜잭션을 거는 구문이 없다. 212행은 그렇게 정해 둔 데이터베이스에 스크립트가 적는 글이고 잰 것이 아니다.

### 다시 돌린 명령

셀프 리뷰를 반영한 뒤 문서에 걸리는 검사를 다시 돌렸다. 결과는 아래 "검증"에 적는다.

## 형제와 겹침 다시 확인 (셀프 리뷰 뒤)

- `git fetch origin` 뒤에도 `origin/dev`는 `ca0004a9`로 이 브랜치가 갈라져 나온 자리와 같다.
- `uv run python tools/sibling_overlap.py`: 0으로 끝났다. 이 브랜치의 새 번호는 ADR 0038부터 0043까지이고 번호 겹침은 없다. 그사이에 열린 PR #244(doc-freshness 명세)와 함께 고친 파일은 없다.
- 함께 고친 파일은 앞과 같은 넷이다. PR #243과 `.scratch/plan.md`, 워크트리 `doc-permission-screens`와 `.scratch/doc-permission/plan.md`, 워크트리 `glossary-release-number-names`와 `.scratch/plan.md`, `GLOSSARY.md`, ADR 0008이다.
- 나란히 도는 hwp-binary 설계의 워크트리에는 아직 커밋이 없다. 그쪽이 쓰는 번호는 지시문대로 ADR 0037이다.

## 검증 (셀프 리뷰 뒤)

고칠 문장은 먼저 저장소의 사본에서 옛 글과 글자까지 대 보고(181곳, 맞지 않는 곳 0) 새 글을 읽어 본 뒤 저장소에 적용했다. 적용한 파일 열여덟이 사본과 같은 것을 `cmp`로 봤다. 판정 명령은 파이프 없이 돌렸다.

- `uv run python tools/plan_table.py`와 `--check`: 0.
- `uv run python tools/check_adr_pointers.py`: 0. 포인터는 앞선 ADR 열둘에 35개다(스크립트로 `HEAD`와 견줘 셌다).
- `uv run python tools/check_instructions.py`, `tools/check_notes.py`, `tools/check_type_escapes.py`: 모두 0.
- `uv run python tools/check_md_tables.py`(바뀐 문서 31개), `tools/check_line_separators.py`(바뀐 파일 35개): 모두 0.
- `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run lint-imports`: 모두 0.
- `git diff --check`: 0.
- 인용 대조(`tools/check_quotes.py`)는 경고 59건을 냈다(막지 않는다). 앞서 하나씩 본 것과 같다. 58건은 이 일지에 옮긴 인터뷰의 질문과 선택지이고 원문은 세션 기록에 있다. 나머지 하나는 프로브 README가 줄여 옮긴 SQL Server의 오류 글이고 원문은 `run_out.txt` 201행이다. 셀프 리뷰를 반영하며 새로 나온 하나는 이 일지가 ADR 0043의 문장을 한 낱말 빼고 옮긴 것이라 원문대로 고쳤다.
- 옛 말 잔존은 고친 말("11g", "그 값 뒤", "일곱 시간", "읽는 동안 다른 스레드", "다음 동기화가 다시 시도", SQL 문을 가리킨 "질의")로 다시 찾았고, 살아 있는 문서에 남은 것이 없다.
- 새 문장에 처음 나오는 말의 풀이를 스크립트로 자리를 모아 다시 봤다. 빠진 넷(ADR 0041의 연결, ADR 0042의 다시 수집과 임베딩 서버, ADR 0043의 임베딩 서버)에 풀이를 붙였다.
- pytest와 나머지 훅은 커밋의 pre-commit이 돌린 결과로 갈음한다.

## PR 직전 리뷰

본보기로 삼은 앞선 설계의 일지는 커밋한 뒤에 이 리뷰를 돌렸지만, 이 세션은 커밋보다 먼저 돌렸다. 같은 기계에서 도는 세션이 여럿이라 커밋할 때 도는 검사는 차례를 받아 한 번씩 돌리기로 했고(커밋 실패를 중재하는 세션과 맞춘 규칙이다), 이 커밋에는 프로브의 파이썬 파일이 들어 있어 테스트 전체가 돈다. CodeRabbit CLI는 커밋하지 않은 변경도 읽으므로, 리뷰와 승인까지 끝낸 뒤 한 번만 커밋한다. `docs/constitution/operations.md`의 리뷰 파이프라인은 PR 직전이라고만 적고 커밋이 먼저라고는 적지 않는다.

`coderabbit-review` 서브에이전트에 맡겼다. CLI에는 밀 주장을 넘기는 인자가 없어 위 "반영하며 새로 쓴 사실 문장"은 넘기지 못했다.

### 보고 (받은 글 그대로)

> CLI 버전: 0.7.5
> 요금제와 좌석: `Plan: Free`, `Seat: not assigned` (좌석이 없어도 리뷰는 `review_completed`로 끝까지 돌았다)
> 친 리뷰 명령: `coderabbit review --agent --include-untracked` (범위 옵션은 바꾸지 않았고 CLI를 한 번만 돌렸다. 출력의 범위는 `reviewType: all`, `baseBranch: origin/dev`)
> 종료 코드: 0
> 걸린 시간: 393초
> 리뷰한 파일 수: 35 (스테이징한 35개가 모두 `reviewedFiles`에 있다. 커밋하지 않은 변경을 읽었다)
>
> 지적은 11건이고 유효 4, 오탐 7, 보류 0이다. 코드는 고치지 않았고, 리뷰 뒤 스테이징 밖의 변경은 없다.
>
> ## 유효
>
> **1. [Minor] `.scratch/db-source/probes/sql-drivers/probe.py:720-726, 744`: "다른 스레드가 멈춘 가장 긴 시간"의 마지막 구간이 기록되지 않는다** (CLI: minor)
> - 어떤 상황: `tick()`은 `stop.wait(0.01)`이 False로 돌아올 때만 간격을 `gaps`에 적는다. 드라이버가 처음에는 GIL을 놓았다가 뒤에 오래 잡으면, `execute`가 끝난 직후 `stop.set()`이 걸린다. 깨어난 ticker는 True를 받고 빠져나가 그 긴 구간이 빠진다. 그러면 막혔는데도 10밀리초쯤으로 찍힐 수 있다. 처음부터 끝까지 막힌 경우는 `gaps`가 비어 `default=elapsed`가 찍혀 드러날 가능성이 높다.
> - 근거: 718~744행을 읽었다. `run_out.txt` 37·87·135·190·242·295행의 10~11밀리초가 이 코드의 출력이고, ADR 0040 32행이 "길어야 11밀리초"를 근거로 쓴다. 서버의 답을 기다리는 동안 앞은 놓고 뒤만 잡는 드라이버는 드물 것이라 결론이 틀렸을 가능성은 낮다고 본다(어림, 다시 재지 않았다).
> - 제안: `ticker.join()` 전후에 마지막 표본부터 끝난 때까지의 간격을 `gaps`에 더한다. 다만 코드만 고치면 커밋한 `run_out.txt`를 낸 코드와 달라진다. 다시 돌리거나, 코드는 두고 프로브 `README.md`에 이 한계를 적는 것 가운데 하나를 고른다.
>
> **2. [Minor] `docs/adr/0012-plugin-interface-versions-and-pull-connectors.md:10`: `changes_since(cursor)` 문장에 이력 포인터가 없다** (CLI: minor. 판정 확신은 낮다)
> - 어떤 상황: 본문만 읽으면 이 메서드는 "변경 로그가 있는 시스템을 위한" 것이고 나중 일이다. 실제로는 이번에 짓기로 했고, 처음 쓰는 곳은 수정 일시 칼럼을 가진 데이터베이스다. ADR 0043 75행은 변경 로그를 직접 읽는 방식을 뺐다.
> - 근거: 새 이력(2026-12-23) 둘째 항목이 "본문은 변경 로그가 있는 시스템을 위한 것으로 적었고, 처음 쓰는 곳은 …"이라고 본문과 대비해 적는다. `.claude/rules/adr.md`는 이력이 본문 문장의 범위를 바꾸면 그 문장 바로 뒤에 포인터를 달라고 한다. 같은 문단의 앞 문장에는 같은 이력의 포인터가 있지만 사이에 다른 문장이 끼어 이어진 묶음은 아니다. "나중에 더한다"는 말 자체는 거짓이 아니라서, 사실 추가로 보고 두는 해석도 가능하다.
> - 제안: 그 문장 뒤에 `(바뀜: 이력 2026-12-23 "SQL 원천의 설계가 목록의 항목에 칸 둘을 더하고, 바뀐 것만 묻는 메서드를 짓고, 지운 글을 표시로도 받는다")`를 단다.
>
> **3. [Minor] `docs/adr/0039-database-connections-are-registered-apart-and-passwords-are-encrypted-with-a-key-in-env.md:25-27, 77`: 열쇠를 바꾼 뒤 옛 백업을 복원하는 경우가 안내에 없다** (CLI: major. 낮췄다)
> - 어떤 상황: 백업 → 열쇠 바꾸기 명령 → 그 백업 복원. 복원한 암호문은 옛 열쇠로 잠겨 있는데 `.env`에는 새 열쇠만 있어, 모든 연결이 "비밀번호를 다시 적어야 함"이 된다. 27행은 "다른 기계에 복원할 때는 열쇠를 따로 옮겨야"만 적어, 같은 기계의 복원은 괜찮다고 읽힌다.
> - 근거: 25행(다시 잠그기), 27행, 75행(명세에 넘기는 것: 열쇠 설정 이름, 명령 이름, 암호문의 모양), 77행(설치 안내 항목: 만들기, 읽기 계정, 따로 보관, 다른 기계로 옮기기)을 읽었다. 옛 백업과 옛 열쇠의 짝은 어디에도 없다. 26행대로 비밀번호를 다시 적으면 복구되고 문서는 지워지지 않으므로 데이터 손실은 아니다.
> - 제안: 27행이나 77행에 "열쇠를 바꾸기 전에 만든 백업은 옛 열쇠가 있어야 비밀번호가 풀린다. 옛 열쇠를 그 백업이 남아 있는 동안 보관하거나, 복원한 뒤 비밀번호를 다시 적는다" 한 문장을 더한다.
>
> **4. [Minor] `docs/adr/0043-change-only-sync-joins-full-sync-and-sources-have-two-schedules.md:29, 61`: 늦게 저장된 글이 변경분에 들어오는 것은 겹치는 길이 안에서만이다** (CLI: major. 낮췄다)
> - 어떤 상황: 겹치는 길이가 5분인데 저장(트랜잭션)이 20분 걸린 글은, 수정 일시가 "지난 위치 - 겹침"보다 앞이라 이후 변경분 동기화에 한 번도 나오지 않는다. 61행 수락 장면 4는 "앞선 수정 일시를 달고 늦게 저장된 글이 다음 변경분 동기화에 들어온다"고 조건 없이 적었다.
> - 근거: 29행은 겹침을 고정 길이로 두고 처음 값을 명세에 넘긴다. `rowversion` 권고는 SQL Server에만 있다. 전체 동기화는 기준 칼럼 값이 든 변경 확인값이 달라져 이 글을 되찾으므로(0038 67행, 0043 22·38행) 영구 손실은 아니다. 겹침보다 늦은 저장이 언제 반영되는지는 문장으로 없다. 80행의 "전체 일정을 비우지 못하게 할지"도 이 경우를 들지 않는다.
> - 제안: 61행에 "겹쳐 읽는 길이 안에서"를 넣고, 29행에 "그보다 오래 걸린 저장은 다음 전체 동기화가 반영한다"를 더한다.
>
> ## 오탐
>
> - `GLOSSARY.md:348` (minor) "목록에 없으면 지워진 것"을 전체 동기화로 한정하라: 용어집에서 "문서 목록"은 처음부터 끝까지 받는 목록이고(253~260행), 변경분은 "바뀐 문서와 지웠다고 표시된 문서만 받는다"고 적어 목록이라 부르지 않는다. ADR 0043 14~15·38행도 같다.
> - `docs/adr/0008:10` (minor) "SQL 원천이면 기본 키"를 지워라: `.claude/rules/adr.md`가 본문의 다른 글자는 고치지 않고 포인터만 달라고 한다. 지금 모양(`(바뀜: ADR 0038)(바뀜: ADR 0041)(바뀜: ADR 0042)`)이 규칙대로다.
> - `docs/adr/0042:67` (minor) HTML 정리를 끌 때 본문 형식도 일반 글로 바꾸는 단계를 수락 장면에 넣어라: 같은 ADR 55행이 "일반 글로 함께 바꿔 저장한다"와 바꾸지 않았을 때의 결과를 이미 정한다. 참고로 55행의 "바꾸지 않으면 … 실패"와 62행의 "변환을 켜지 않은 원천에서는 HTML을 고를 수 없다"는, 바꾸지 않은 채 저장할 수 있는지가 헷갈리게 읽힌다(내 관찰이고 CLI 지적이 아니다).
> - `docs/adr/0041:40` (critical) 문자열 접두사 대신 scheme·호스트·포트를 비교하고 리디렉션마다 검사하라: 66행이 "웹 주소를 허용 목록에 대 보는 정확한 규칙(이름이 다른 주소로 풀리는 경우까지)"을 명세에 넘겼고, 허용하지 않은 주소로 넘어가라는 답을 따르지 않는다는 것은 40행에 이미 있다. 다만 40행의 "앞부분", "시작하지 않는"을 글자대로 지으면 `https://files.corp.공격자.com`이 `https://files.corp`를 통과해 토큰이 나간다. 명세로 넘길 때 잊지 않도록 "호스트는 통째로 견준다" 한 마디를 더할지는 본 세션이 정할 몫이다.
> - `docs/adr/0038:98` (critical) 오류 원문 대신 안전한 코드만 보여라: 98행이 "오류 글에 표와 칼럼의 이름이나 행의 값이 섞일 수 있다"는 값과 로그·동기화 기록·진단 묶음에 싣지 않는 제한을 이미 적었다. 일지 565행에서 사용자가 그 값을 읽고 골랐고, 97행대로 로그인한 운영자의 화면에만 나온다. 원칙 V의 금지 대상(로그, 진단 묶음, 변경 기록)이 아니다.
> - `docs/journal/2026-12-23-1610-db-source-design.md:565` (critical) 미리 보기 오류에서 원본 내용을 제거하라: 위 0038:98과 같은 지적이다. 565행은 사용자의 답을 그대로 옮긴 `>` 인용이라 고치지 않는다.
> - `docs/adr/0043:46` (critical) 검색 결과를 내기 전에 원천의 현재 권한을 확인하라: 색인은 원천의 사본이고 권한은 저장한 대상으로 거른다(ADR 0033 23행). 46행이 변경분에서 늦게 반영되는 경우와 전체 동기화가 반영한다는 것, 도움말과 안내에 적는다는 것을 이미 정했다. 전체 일정을 비울 수 있는지는 80행이 명세에 넘겼는데, 그 줄의 까닭에 "좁힌 권한이 영영 반영되지 않는다"는 빠져 있다.
>
> 총 11건, 유효 4(모두 Minor) / 오탐 7. 좌석 상태는 `Seat: not assigned`이다.
> 즉시 수정할 Critical·Major는 없다. 손쉬운 것은 3·4번의 한 문장씩과 2번의 포인터이고, 1번은 README에 한계를 적거나 다시 재는 것 가운데 고른다.
>
> 받는 본 세션에게: 일지를 쓰는 세션이면 이 보고를 받은 이 턴에 일지로 옮긴다. 고친 것과 남긴 것은 지적마다 판정한 턴에 옮긴다(code-review 6단계 끝).

### 판정과 반영 (11건을 이 세션이 하나씩 다시 봤다)

서브에이전트는 유효 4, 오탐 7로 갈랐다. 이 세션의 판정은 셋에서 다르다. 유효라던 하나(프로브)는 틀린 지적이었고, 오탐이라던 둘(ADR 0041의 주소 견주기, ADR 0042의 HTML 끄기)은 고쳤다.

1. **[유효 1] 프로브가 마지막 구간을 놓친다: 틀렸다. 고치지 않았다.** `probe.py`의 `tick()`을 글자 그대로 옮기고, 드라이버 대신 앞 0.3초는 쉬고 끝에서만 다른 스레드를 막는 함수(`time.sleep(0.3)` 뒤 `sum(range(20_000_000))`)를 넣어 열 번 돌렸다. 막은 시간은 Windows의 파이썬 3.12.10에서 332밀리초, `python:3.12-slim` 컨테이너(3.12.16)에서 474밀리초였고, 두 곳 모두 열 번 다 그만한 멈춤이 찍혔다(352~395밀리초, 453~496밀리초). 막힌 동안 `stop.wait(0.01)`의 10밀리초가 이미 지나 있어, 깨어난 스레드가 False를 받고 그 구간을 적기 때문이다. 빠질 수 있는 것은 10밀리초쯤보다 짧은 끝자락뿐이다. 손으로 본 것이고 스크립트는 저장소에 두지 않았다.
2. **[유효 2] ADR 0012의 `changes_since` 문장에 포인터가 없다: 맞다. 고쳤다.** 이 일지의 "옛 말 잔존"은 본문에 포인터를 달았다고 적었지만, 단 자리는 같은 문단의 앞 문장이고 그 문장에는 없었다. 누구를 위한 메서드인지가 달라졌으므로 그 문장 뒤에도 달았다.
3. **[유효 3] 열쇠를 바꾼 뒤 옛 백업을 복원하는 경우가 없다: 맞다. 고쳤다.** ADR 0039의 백업 항목과 설치 안내 항목, `.scratch/db-source/plan.md`의 복원 안내에 적었다.
4. **[유효 4] 늦게 저장된 글은 겹쳐 읽는 길이 안에서만 들어온다: 맞다. 고쳤다.** ADR 0043의 겹쳐 읽기 항목과 수락 장면 4에 조건을 적었다. 전체 일정을 비우면 안 되는 까닭에는, 서브에이전트가 마지막 오탐에서 빠졌다고 짚은 것(좁힌 권한이 반영되지 않는다)까지 더했다.
5. **[오탐] 용어집의 커넥터를 전체 동기화로 한정하라: 남겼다.** 용어집에서 "문서 목록"은 처음부터 끝까지 받는 목록이다(253~260행을 이 세션도 읽었다).
6. **[오탐] ADR 0008의 "SQL 원천이면 기본 키"를 지워라: 남겼다.** 본문의 다른 글자는 고치지 않고 포인터만 단다는 규칙(`.claude/rules/adr.md`)대로다.
7. **[오탐] HTML 정리를 끌 때 본문 형식도 바꾸는 단계를 수락 장면에 넣어라: 고쳤다.** 서브에이전트가 함께 적은 관찰이 맞다. ADR 0042의 한 문장은 바꾸지 않으면 동기화가 실패한다고 하고, 다른 문장은 정리를 켜지 않은 원천에서 HTML을 고를 수 없다고 해서, 바꾸지 않은 채 저장할 수 있는지가 갈렸다. 바꿔야 저장되는 것으로 맞추고 수락 장면 1에도 본문 형식을 적었다.
8. **[오탐, CLI는 critical] 웹 주소를 글자의 앞부분으로 견주지 마라: 고쳤다.** 정확한 규칙을 명세에 넘긴 것은 맞다. 그래도 본문의 "앞부분"과 "시작하지 않는"을 글자대로 지으면 이름이 비슷한 다른 서버로 토큰이 나간다. 비밀이 새는 자리라 명세로 미루지 않고 ADR 0041에 규칙을 적었다.
9. **[오탐, CLI는 critical 둘] 미리 보기의 오류 글에서 원본의 내용을 빼라(ADR 0038과 이 일지): 남겼다.** 행의 값이 섞일 수 있다는 설명을 사용자가 읽고 고른 것이다(호출 12의 질문 1). 미리 보기는 그 글의 본문을 그대로 보여 주는 화면이라, 오류 글에 섞인 값이 새로 여는 것도 없다. 로그, 동기화 기록, 진단 묶음에는 싣지 않는다(원칙 V).
10. **[오탐, CLI는 critical] 검색 결과를 내기 전에 원천의 지금 권한을 확인하라: 남겼다.** 문서의 대상은 원천이 보낸 것을 서버가 저장해 두고 검색 때 그것으로 거른다(ADR 0033 "문서마다 좁히기"). 원천에서만 바뀐 권한이 늦게 반영되는 경우는 ADR 0043이 이미 적는다.

지적 11건 가운데 다섯을 고쳤고 여섯을 남겼다. 남긴 여섯은 뒤로 미룬 것이 아니라 고칠 것이 없다고 본 것이라 다른 티켓에 넘긴 것은 없다.

### 본 세션이 찾은 것 (리뷰를 기다리며 새 ADR 여섯을 처음부터 다시 읽었다)

셀프 리뷰의 두 축이 내지 않은 빈 곳 일곱을 찾아 고쳤다. 앞의 넷은 그대로 지으면 권한이나 삭제가 틀리게 반영되는 자리다.

1. **[Major] 용도마다 SQL 문을 따로 적은 원천에서 비공개로 바뀐 글이 지워지지 않는다(ADR 0038 "목록 받기").** 셀프 리뷰를 반영하며, 목록에 없는 글은 글 하나를 읽는 SQL 문으로 다시 물어 한 행도 나오지 않을 때만 지운다고 적었다. 한 건 읽기용에는 목록용에 적은 조건(예: 비공개 글을 뺀다)이 없을 수 있다. 그러면 목록에서 빠진 글이 한 건 읽기에서는 나와 검색에 계속 남는다. 다시 묻는 문장을 목록을 낸 그 SELECT에 "이 ID인 행만"을 붙인 것으로 좁히고, 용도마다 따로 적은 원천은 목록용을 한 번 더 실행해 두 번 모두 없는 글만 지우게 했다.
2. **[Major] 목록용 SQL 문이 권한 칼럼을 내지 않으면 권한을 좁힌 글이 바뀌지 않은 것으로 보인다(ADR 0038 "SQL을 쓰는 법").** 변경 확인값에 드는 칼럼은 목록용도 모두 내야 하고, 빠져 있으면 미리 보기가 알리고 동기화는 실패로 끝낸다고 적었다. 글을 빼는 조건은 용도마다 모두 적으라는 안내도 더했다.
3. **[Major] 데이터베이스의 행에 적힌 경로가 다른 원천의 폴더를 가리킬 수 있다(ADR 0041 "파일을 읽는 길 셋").** 서버에 붙인 폴더 전체를 열어 두면, 글을 고칠 수 있는 사람이 경로 한 줄로 인사팀만 보는 폴더의 파일을 누구나 보는 글의 첨부로 들일 수 있다. 원천마다 첨부 폴더를 적고 그 아래만 읽게 좁혔다. 수락 장면과 화면 목록(`.scratch/attachment-docs/plan.md`)도 고쳤다.
4. **[Major] 볼 수 있는 대상으로 고른 칼럼이 비어 있는 행을 어떻게 다룰지 적지 않았다(ADR 0038 Consequences).** 대상이 없는 문서는 그룹의 규칙만 따르므로(ADR 0033) 그대로 두면 그룹을 볼 수 있는 사람이 모두 본다. 다루는 법을 명세에 넘기고, 원칙 V대로 닫힌 쪽을 기본으로 정하라고 적었다.
5. **[Minor] 바뀐 글을 내는 SQL 문도 같은 칼럼을 내야 한다(ADR 0043 "커넥터 인터페이스").** 빠져 있으면 전체 동기화와 변경분 동기화가 만드는 확인값이 달라져 바뀌지 않은 글도 매번 다시 읽는다.
6. **[Minor] 읽기 전용 트랜잭션이 막는 범위를 넓게 읽히게 적었다(ADR 0038 "읽기만 하기").** 이 설정은 실수로 적은 쓰기를 막는 겹이고, SQL 문을 적는 사람이 일부러 풀고 쓰는 것까지는 막지 못한다고 적었다. PostgreSQL의 드라이버는 값을 따로 넘기지 않으면 문장 여럿을 한 번에 실행할 수 있는 방식으로 보낸다(이 세션이 읽었다. psycopg 3.3.8의 `_cursor_base.py` 456~459행). 문장 여럿을 한 번에 보내지 못하게 거는 방법은 명세에 넘겼다.
7. **[Minor] ID 칼럼을 바꾼 뒤 옛 키를 지우는 길이 없었다(ADR 0038 Consequences).** 다시 물을 수 없는 키를 남겨 두면, ID 칼럼을 바꾼 뒤의 동기화가 옛 문서를 지우고 새 문서를 넣는다는 같은 절의 문장과 어긋난다. 명세에 넘기는 것에 더했다.

### PR 직전 리뷰를 반영하며 합의 요약과 달라진 것 (승인 때 알린다)

위 "셀프 리뷰를 반영하며 합의 요약과 달라진 것"의 24에 이어 번호를 붙인다.

25. **지우기 전에 다시 확인하는 방법이 SQL을 적는 방식에 따라 갈린다.** 13번에 이어지는 것이다. SELECT 하나를 적은 원천은 목록과 같은 조건으로 그 글만 다시 묻는다. 용도마다 SQL 문을 따로 적은 원천은 목록용을 한 번 더 실행해 두 번 모두 없는 글만 지운다.
26. **고급 설정의 SQL 문이 꼭 내야 하는 칼럼을 정했다.** 목록용과 바뀐 글을 내는 SQL 문은 바뀌었는지 견주는 데 드는 칼럼을 모두 내야 한다. 빠져 있으면 미리 보기가 알리고 동기화는 실패로 끝난다.
27. **첨부 파일은 원천에 적은 첨부 폴더 안에서만 읽는다.** 서버에 붙인 폴더 전체를 열지 않는다. 원천 화면에 칸이 하나 는다.
28. **첨부의 웹 주소는 글자의 앞부분으로 견주지 않는다.** 접속 방식과 호스트와 포트가 통째로 같아야 하고, 토큰은 그 토큰을 등록한 주소에만 보낸다.
29. **읽기 전용 설정이 막는 범위를 좁혀 적었다.** 실수로 적은 쓰기를 막는 것이고, 일부러 풀고 쓰는 것은 계정의 권한만이 막는다. 인터뷰의 설명은 막을 방법이 없는 데이터베이스로 SQL Server와 CUBRID만 들었다.
30. **열쇠를 바꾼 뒤에도 옛 열쇠를 보관하라고 안내한다.** 그 전에 만든 백업을 복원할 때 필요하다. 없으면 비밀번호를 다시 적는다.
31. **변경분 동기화가 놓치는 글을 하나 더 적었다.** 겹쳐 읽는 길이보다 오래 걸려 저장된 글이다. 다음 전체 동기화가 반영한다.
32. **볼 수 있는 대상의 칼럼이 비어 있는 행은 닫힌 쪽을 기본으로 한다.** 정확히 어떻게 다룰지는 명세가 정한다.

### PR 직전 리뷰를 반영하며 새로 쓴 사실 문장

저장소에 있는 글자 그대로다. 위 목록의 17번(ADR 0042의 HTML 문장)은 이때 고쳐 지금 저장소의 글과 다르다.

1. ADR 0038: 예를 들어 PostgreSQL의 드라이버는 값을 따로 넘기지 않으면 문장 여럿을 한 번에 실행할 수 있는 방식으로 보낸다(이 세션이 읽었다. psycopg 3.3.8의 `_cursor_base.py` 456~459행).
2. ADR 0039: 열쇠를 바꾸기 전에 만든 백업에는 옛 열쇠로 잠근 비밀번호가 들어 있어, 같은 기계에 복원해도 옛 열쇠가 있어야 풀린다.
3. ADR 0041: 첨부 폴더는 서버에 붙인 폴더(`RAG_SOURCES_DIR`, 기본 `/sources`) 안의 하위 폴더 하나이고, 서버 폴더 원천이 자기 폴더를 적는 것과 같다(이 세션이 읽었다. `src/rag_engine/adapters/connectors/server_path.py` 401~416행).
4. ADR 0041: 글자로만 견주면 `https://files.example.com`을 등록한 설치에서 `https://files.example.com.attacker.example`까지 허용되어 그 서버로 토큰이 나간다.
5. ADR 0043: 겹치는 길이보다 더 오래 걸린 저장은 이 방법으로도 놓치고, 다음 전체 동기화가 반영한다.

## 검증 (PR 직전 리뷰 뒤)

- **기준 브랜치를 따라잡았다.** 그사이 PR #243(group-kb 티켓 14)이 병합되어 `origin/dev`가 `63d3c2e8`이 됐다. 이 브랜치에는 커밋이 없어 `git merge --ff-only origin/dev`로 옮겼다. 겹친 파일은 도구가 만드는 `.scratch/plan.md` 하나였고, 되돌린 뒤 `tools/plan_table.py`로 다시 만들었다. ADR이 드는 코드의 행 번호는 ADR 0038의 머리에 적은 대로 커밋 `ca0004a9`의 것이다.
- 고칠 문장은 앞과 같이 사본에서 옛 글과 글자까지 대 보고(22곳, 맞지 않는 곳 0) 읽어 본 뒤 저장소에 적용했다.
- `uv run python tools/plan_table.py --check`, `tools/check_adr_pointers.py`, `tools/check_instructions.py`, `tools/check_notes.py`: 모두 0. 포인터는 하나 늘어 앞선 ADR 열둘에 36개다.
- `uv run python tools/check_md_tables.py`(바뀐 문서 31개), `tools/check_line_separators.py`(바뀐 파일 35개), `git diff --check`: 모두 0.
- `uv run python tools/sibling_overlap.py`: 0. 번호 겹침은 없다. 함께 고친 파일은 워크트리 `doc-permission-screens`의 `.scratch/doc-permission/plan.md`와 워크트리 `glossary-release-number-names`의 `.scratch/plan.md`, `GLOSSARY.md`, ADR 0008이다.
- 인용 대조(`tools/check_quotes.py`)가 이 절을 쓰기 전의 새 절에서 낸 경고 둘은 원문이 아니라 풀어 쓴 말에 따옴표를 붙인 것이라 따옴표를 뗐다. 남은 경고는 앞의 "검증 (셀프 리뷰 뒤)"에 적은 것과 같은 종류다.
- 파이썬 파일은 셀프 리뷰 뒤로 바뀌지 않아 ruff, pyright, lint-imports를 다시 돌리지 않았다. pytest와 나머지 훅과 함께 커밋의 pre-commit이 돌린 결과로 갈음한다.

## 승인

셀프 리뷰와 PR 직전 리뷰를 반영한 뒤 `AskUserQuestion` 한 호출(호출 13, 12-23 09:47)에 질문 둘을 올렸다. 하나는 고른 설명이 틀려 다시 묻는 것이고, 하나는 ADR 여섯의 승인이다. 그 전에 ADR 여섯의 초안을 파일로 보냈다. 호출 곁의 본문에는 ADR마다 정하는 것 한 줄, 리뷰 결과의 표, 합의 요약과 달라진 것 서른둘을 여섯으로 묶은 목록(틀렸던 설명, 더 엄격하게 막기로 한 것, 변경분 동기화의 한계, 나뉜 문서와 첨부의 권한, 이미 쓰는 서버 폴더 원천에 생기는 변화, 문서 범위), 첫 질문의 배경과 선례 셋을 적었다. 서른둘의 전문은 일지의 행 번호로 가리켰다.

**질문 1 (목록 어긋남).** "SQL Server에서 글 목록을 받는 동안 누군가 글을 고치면, 그 글이 목록에서 빠지거나 두 번 나올 수 있습니다. 그런 글을 어떻게 다룰까요? (앞서 '한 시점의 목록을 받아 안전하다'고 드린 설명이 SQL Server에서는 틀려 다시 여쭙니다.)"

- "SQL Server 설정을 켜라고 안내만 한다": 읽는 동안 바뀐 것이 섞이지 않게 하는 데이터베이스 설정(READ_COMMITTED_SNAPSHOT)을 켜라고 설치 안내에 적습니다. 서버가 보내는 SQL은 늘지 않습니다. 값: 켤지는 그 데이터베이스의 관리자가 정합니다. 직접 설치한 SQL Server는 처음에 꺼져 있고, 켜지 않으면 고친 글이 검색에서 빠졌다가 다음 동기화에서 돌아올 수 있습니다.
- "그대로 둔다": 목록에 없으면 바로 지우고, 다음 동기화가 바로잡게 둡니다. 지을 것이 늘지 않습니다. Fivetran의 SQL Server 문서도 이 경우를 따로 다루지 않습니다. 값: 다음 동기화까지 멀쩡한 글이 검색에 나오지 않을 수 있고, SQL을 바르게 적었는데도 동기화가 실패로 끝나는 일이 생길 수 있습니다.

> 사용자: "한 번 더 확인하고 지운다 (Recommended)" — 설명: 목록에 없는 글은 데이터베이스에 그 글만 다시 물어, 정말 없을 때만 지웁니다. 두 번 나온 글도 다시 읽어 하나면 정상으로 봅니다. 고친 글이 검색에서 빠졌다가 돌아오거나 동기화가 까닭 없이 실패하는 일을 막습니다. StackOne도 지우기 전에 ID로 다시 읽습니다. 값: 지울 글이 있을 때 SQL이 더 나갑니다. 고급 설정에서 목록용 SQL을 따로 적은 원천은 그럴 때 목록을 한 번 더 받습니다. 모든 데이터베이스에 같은 규칙을 씁니다.

**질문 2 (ADR 승인).** "리뷰를 모두 거친 설계 결정 문서(ADR) 0038부터 0043까지 여섯 초안을 승인하시겠어요? 데이터베이스의 글과 첨부를 문서로 가져오고, 변환 플러그인을 거치고, 바뀐 글만 동기화하는 설계입니다. 위 질문의 답은 승인과 함께 반영합니다."

- "고칠 곳이 있음": 승인하지 않고 초안을 고칩니다. 고칠 내용을 알려 주시면 반영한 뒤 다시 보여 드립니다. 그때까지 커밋과 PR은 하지 않습니다.

> 사용자: "승인 (Recommended)" — 설명: 여섯 문서를 확정으로 바꾸고 PR을 열어, CI와 리뷰 봇의 지적까지 처리한 뒤 dev 브랜치에 병합합니다. 합의하신 뒤 더한 규칙 가운데 큰 것은 여섯입니다. ① 연결의 종류, 포트, 추가 옵션을 바꿀 때도 비밀번호를 다시 적습니다. ② 첨부 파일은 원천에 적은 첨부 폴더 안에서만 읽고, 토큰은 등록한 주소에만 보냅니다. ③ 미리 보기의 오류 글에서 서버 주소와 계정 이름은 가립니다. ④ SQL이나 변환 설정을 고치면 변경분 동기화도 다음 한 번은 전체로 돕니다. ⑤ 나뉜 문서와 첨부는 원래 글의 권한을 따르고, 변환이 실패해도 권한 변경은 반영합니다. ⑥ 이미 쓰는 서버 폴더 원천에서도 수정 시각만 바뀐 파일의 갱신일이 바뀌고, 파일이 100만 개를 넘으면 상한 설정을 올려야 합니다.

반영한 것은 이렇다.

- 질문 1은 호출 5의 질문 1에서 고른 설명 가운데 틀린 것(끊어 받으면 한 시점의 목록이다)을 바로잡아 물은 것이다. 답은 ADR 0038에 적어 둔 규칙과 같아 결정은 그대로다. 고른 설명의 값 둘(지울 글이 있을 때 SQL 문이 더 나간다, 목록용을 따로 적은 원천은 그럴 때 목록을 한 번 더 받는다)이 본문에 빠져 있어 더하고, 고르지 않은 안에 선례와 물은 자리를 적었다.
- 질문 2의 답으로 ADR 0038부터 0043까지의 상태를 `accepted`로 바꾸고 색인(`docs/adr/README.md`)의 여섯 행도 고쳤다. 병합까지 승인받았으므로 병합 전에 다시 묻지 않는다.

## `dev`를 다시 합쳤다 (승인 뒤)

커밋할 차례를 기다리는 사이 PR 셋이 `dev`에 병합됐다. #244(doc-freshness 명세), #245(eval-screen 화면), #246(group-kb 티켓 16)이고 `origin/dev`는 `776377b1`이 됐다. 이 브랜치에는 아직 커밋이 없어 앞과 같이 `git merge --ff-only origin/dev`로 옮겼다.

- **겹친 파일은 `GLOSSARY.md`와 ADR 0008 둘이고 고친 줄은 서로 다르다.** 이 브랜치의 변경을 패치로 빼 둔 뒤 옮기고 `git apply --3way --index`로 다시 얹었다. 충돌은 없었다. 두 파일에 더하고 뺀 줄이 합치기 전과 글자까지 같은 것을 `cmp`로 봤고, 나머지 33개 파일은 합치기 전의 트리와 같다.
- **들어온 결정을 ADR 0038부터 0043까지와 대 봤다.** 읽은 것은 ADR 0035와 ADR 0008의 이력 2026-12-23, doc-freshness 명세의 99~200행과 262~296행과 340~395행, eval-screen 화면의 `README.md`가 명세에 넘긴 것이다. 이 설계의 결정이 바뀌는 곳은 없어 ADR은 고치지 않았다.
- **두 설계가 나란히 돌아 서로 보지 못한 것은 기능 계획 넷에 적었다.** 어느 것도 정하지 않고 그 기능의 명세나 티켓에 넘겼다.
  - `db-source`: doc-freshness 명세는 내용이 같은 문서에서 갱신일, 제목, 메타데이터를 지금처럼 고치지 않는다고 적는데 ADR 0038은 그것도 고치게 한다. 시행일은 조각에 복사하지 않는다. 조각의 복사 칸을 다시 쓰는 일이 조각 1,500개에서 8094.1ms 걸렸다(그 명세의 프로브 출력 204행). ADR 0038을 쓸 때는 이 값이 없었다. 시행일 칸은 시각(`datetime`)을 받지 않는다.
  - `doc-freshness`: `db-source`가 먼저 지어졌으면 갱신일, 제목, 메타데이터를 고치는 동작을 되돌리지 않는다.
  - `attachment-docs`: 운영자가 부모 글에 적은 시행일을 첨부로 옮기는 일과, 물려받은 시행일을 누가 정한 것으로 적을지다.
  - `transform-step`: '확인함'을 받을 때 견주는 내용 해시가 받은 내용의 것인지 변환 결과의 것인지와, '나뉨' 상태의 원래 문서를 오래된 문서로 셀지다.
- **앞의 두 검증 절에 적은 `git diff --check`의 0은 아무것도 보지 않은 결과였다.** 이 명령은 스테이징한 변경을 보지 않는데 그때는 모두 스테이징해 두었다. `git diff --cached --check`로 다시 보니 프로브 출력 `run_out.txt`의 178행과 230행이 걸린다. SQL Server가 돌려준 버전 글 끝의 빈칸이다. 출력은 받은 그대로 두는 기록이라 고치지 않았고, 다른 파일에서는 걸린 줄이 없다.
- 합친 뒤 다시 돌린 것: `uv run python tools/plan_table.py`와 `--check`, `tools/check_adr_pointers.py`, `tools/check_instructions.py`, `tools/check_notes.py`, `tools/check_ticket.py`, `tools/check_md_tables.py`(바뀐 문서 31개), `tools/check_line_separators.py`(바뀐 파일 35개), `uv run ruff check .`, `uv run ruff format --check .`은 모두 0이다. 인용 대조의 경고는 61건으로 앞과 같다.
- `uv run python tools/sibling_overlap.py`: 0. 번호 겹침은 없다. 함께 고친 파일은 PR #247(doc-freshness 티켓)의 `.scratch/doc-freshness/plan.md`, 워크트리 `doc-permission-screens`의 `.scratch/doc-permission/plan.md`, 워크트리 `glossary-release-number-names`의 `.scratch/plan.md`와 `GLOSSARY.md`와 ADR 0008이다.

## 커밋과 푸시

- `58c61cd6`은 설계 산출물 전체를 담은 첫 커밋이다(파일 35개). 이 PC에서 나란히 도는 세션들이 무거운 검사를 하나씩 차례로 돌리기로 해, 승인(18:47)부터 22:53까지 차례를 기다렸다.
- pre-commit 전체가 한 번에 통과했다(22:53:54부터 23:14:38까지 20분 44초). 러너의 검사는 모두 Passed였다. 프로브의 파이썬 파일이 들어 있어 pytest는 전체를 돌았고 1234.9초 걸렸다. `web/`과 `openapi.json`을 바꾸지 않아 러너가 화면 검사를 더하지 않았고, 헌법 버전 검사는 볼 파일이 없어 건너뛰었다.
- 테스트 PostgreSQL은 55432가 Windows 예약 범위라 `127.0.0.1:45571`에 따로 띄웠고(compose 프로젝트 `dbs-commit-test`), 커밋 뒤에 그것만 내렸다.
- 인용 대조의 경고는 61건이고 모두 이 일지에 있다. "물은 것과 답"에 55건, 합의 요약에 3건, 승인에 3건이다. 질문과 선택지, 바로잡은 옛 설명을 옮긴 글이라 저장소의 다른 자리에 원문이 없다. 고칠 것은 없었다.
- 푸시 직전 `uv run python tools/sibling_overlap.py`: 0. 번호 겹침은 없고, 함께 고친 파일은 위 "`dev`를 다시 합쳤다"에 적은 것과 같다. `origin/dev`는 `776377b1` 그대로였다.
- `git push -u origin docs/db-source-design`: 0(새 브랜치).

## PR과 봇 첫 회차

[PR 248](https://github.com/njh6803/rag-engine/pull/248)을 열었다(base `dev`, 머리 `58c61cd6`). 열자마자 `@coderabbitai review`로 리뷰를 청하고 `tools/wait_ci.py`를 뒤에서 돌려 기다렸다. 23:36에 모두 끝났다.

- CI는 모두 통과했다: python(11분 56초), web, visual(19분 28초), e2e, image, standalone, eval-fast, eval-full, ticket, title, verify.
- 봇 둘도 끝까지 돌았다. claude-review는 지적이 없다. CodeRabbit은 인라인 여섯과 리뷰 본문의 추가 의견 둘, 모두 여덟을 냈다(Major 1, Minor 7).

### claude-review의 보고 (글자 그대로)

> ## 코드 리뷰
>
> 지적 없음. 문서·프로브만 바뀐 PR이라 `src/`와 `tests/contract/`는 diff에 없고, 경계 쪽 위반은 찾지 못했다.
>
> 본 것: 파일 목록 전체와 ADR 0040, 0041, 0042의 계약·플러그인 자리·서드파티 경계 대목. 나머지 ADR(0038, 0039, 0043)과 기능 계획, 일지는 전부 읽지 못했다.
> - 경계. ODBC 접속 인터페이스는 `adapters` 안에만 두고 `app`은 커넥터 포트만 안다(ADR 0040 "드라이버를 부르는 방법"). 변환은 ADR 0003의 세 자리 중 하나를 처음 만드는 것이고 `rag_engine.transforms` entry point(ADR 0012)를 쓴다. 새 플러그인 자리는 생기지 않았다. 설치처가 넣는 ODBC 드라이버 파일은 플러그인 자리가 아니라 폴더로 붙이는 파일이다. MCP에 쓰기 도구를 더하는 결정은 없고, 특정 클라이언트에 기대는 문장도 없다.
> - 계약. 부모 문서 칸(검색 도구 형식), 수집 API 응답의 칸, 커넥터 인터페이스의 칸은 모두 칸을 더하는 변경이고 같은 버전에서 더하는 것이 원칙 VII에 맞다. 이 PR은 계약을 아직 바꾸지 않아 계약 시험과 버전은 구현 티켓의 몫이다. 칸을 지우거나 뜻을 바꾸는 결정은 찾지 못해서, PR 본문의 "계약 영향"에 이미지 태그 물음의 답이 없는 것은 병합을 막지 않는다.
>
> 제목 접두: 맞음. `docs:`이고 마이그레이션, 재색인, 계약 버전 앞자리 올림이 없고 운영자가 손댈 것도 없어 느낌표 기준에 들지 않는다. 머리가 `docs/db-source-design`이라 운영에서 개발로 합치기 PR의 면제에도 들지 않는다.

### CodeRabbit의 보고 (여덟 건)

그림 태그, 접어 둔 "고칠 프롬프트", 추적용 주석만 걷었고 지적의 글은 그대로다. 대괄호의 번호는 이 일지가 붙였다.

> [1] .scratch/db-source/probes/sql-drivers/probe.py:703
>
> **Minor** · **Functional Correctness** · **Quick win**
>
> **재접속을 같은 접속의 재사용으로 판정하지 마세요.**
>
> 기록된 pymssql 실행은 `message 20003`과 `message 20047`을 반환합니다(`.scratch/db-source/probes/sql-drivers/run_out.txt:187`). SQLAlchemy 2.1.8은 이 오류를 접속 단절로 분류합니다. 이후 `rollback()`과 조회는 새 물리 접속으로 성공할 수 있습니다.
>
> 따라서 이 조회 성공은 Line 706의 “그 연결을 다시 쓰기”를 입증하지 않습니다. README의 재사용 판정도 이 결과에 기대고 있습니다. 오류 전후의 DBAPI 접속 동일성 또는 SQLAlchemy의 invalidation을 확인하고, **같은 접속 재사용**과 **재접속 후 성공**을 구분해 기록해 주세요.
>
> [2] .scratch/db-source/probes/sql-drivers/run.py:181
>
> **Minor** · **Stability & Availability** · **Low value**
>
> **임시 컨테이너 삭제를 `finally`로 보장하세요.**
>
> 컨테이너를 만든 뒤 `docker cp`가 실패하면, Line 189의 `must()`가 `SystemExit`를 발생시킵니다. 그러면 Line 190의 삭제를 실행하지 않습니다.
>
> `main()`의 `finally`도 이 컨테이너를 삭제하지 못합니다. `clean()`은 고정 이름 목록만 사용하며, 여기서 생성한 컨테이너 ID는 목록에 없습니다(`.scratch/db-source/probes/sql-drivers/run.py:122-124`).
>
> 컨테이너 생성 직후부터 복사 작업을 `try/finally`로 감싸고, `finally`에서 `created`를 삭제해 주세요.
>
> [3] docs/adr/0038-sql-sources-wrap-one-operator-select-and-map-columns-to-document-fields.md:63
>
> **Minor** · **Data Integrity & Integration** · **Quick win**
>
> **두 번의 목록 스캔만으로 삭제를 확정하지 마세요.**
>
> SQL Server에서 색인 칼럼이 각 스캔 중 바뀌면, 두 목록 모두 실제로 존재하는 행을 빠뜨릴 수 있습니다. 이 규칙은 두 목록에 없다는 이유로 그 문서를 삭제합니다. 별도 목록 SQL에도 ID 조건을 적용하거나, 일관된 스냅샷에서 확인하도록 정해 주세요.
>
> [4] docs/adr/0038-sql-sources-wrap-one-operator-select-and-map-columns-to-document-fields.md:101
>
> **Minor** · **Security & Privacy** · **Quick win**
>
> **미리 보기 오류에서 원본 행의 값을 제외하세요.**
>
> ADR 0038은 데이터베이스 오류 원문을 응답에 허용하고 주소와 계정만 가립니다. 오류에는 원본 행의 값도 포함될 수 있어, 원본 내용을 오류 응답에 싣지 않는 경로 지침과 충돌합니다.
>
> 운영자가 미리 보기에서 원본을 읽을 수 있다는 점은 노출 영향을 제한하지만, 오류 응답에 대한 별도 제약을 충족하지는 않습니다. 원본 값이 포함되지 않는 안전한 오류 정보만 반환하도록 정하고, 일지의 해당 판정도 함께 맞춰 주세요.
>
> _Source: Path instructions_
>
> [5] docs/adr/0041-attachments-are-their-own-documents-with-a-parent-document-field.md:24
>
> **Minor** · **Data Integrity & Integration** · **Quick win**
>
> **변환 입력이 바뀐 첨부는 다시 처리하도록 두 ADR을 맞춰 주세요.**
>
> 부모 메타데이터나 시행일이 바뀌면 첨부도 새 값을 물려받습니다. ADR 0041처럼 복사 칸만 고치면, 그 값을 사용해 본문을 만들거나 문서를 제외하는 변환의 옛 결과가 검색에 남습니다. 반면 ADR 0042는 변환 입력이 바뀌면 다시 실행하도록 합니다.
>
> 권한만 바뀐 경우에는 변환과 재임베딩을 생략하되, 변환 입력이 바뀐 첨부는 다시 변환하고 결과에 따라 색인하도록 구분해 주세요. 원천을 다시 읽지 않으려면 변환 전 입력도 보관해야 합니다.
>
> [6] docs/adr/0043-change-only-sync-joins-full-sync-and-sources-have-two-schedules.md:44
>
> **Major** · **Security & Privacy** · **Quick win**
>
> **비공개 표시를 마지막 문서 보호보다 먼저 반영하세요.**
>
> 문서가 하나인 원천에서 운영자가 바로 위 안내대로 비공개 문서에 삭제 표시를 세우면, 이 보호가 삭제를 막습니다. 전체 동기화에도 같은 보호가 적용되므로 수동으로 ‘빈 목록도 반영’을 실행하기 전까지 비공개 문서가 계속 검색됩니다.
>
> 명시적인 비공개 표시에는 검색에서 내리는 경로를 두고, 실수로 비어 보이는 목록에 대한 삭제 보호는 유지하도록 설계를 구분해 주세요.
>
> _Source: Path instructions_
>
> [7] (리뷰 본문의 추가 의견)
>
> 권한만 바뀐 글의 변경 감지 계약을 명확히 해 주세요.
>
> docs/adr/0043-change-only-sync-joins-full-sync-and-sources-have-two-schedules.md, lines 46 · Security & Privacy · Minor · Low value
>
> 기준 칼럼이 바뀌지 않은 권한 변경은 다음 전체 동기화에서 반영됩니다. 전체 일정은 그대로 유지하므로, 변경분 동기화가 기존보다 지연을 늘리는 것은 아닙니다.
>
> 다만 ADR 0033의 권한 변경 알림 요구와 연결되도록, 변경분에서도 권한 변경을 알리는 조건 또는 전체 동기화 주기만큼 지연될 수 있다는 계약을 명시해 주세요.
>
> Source: Path instructions
>
> [8] (리뷰 본문의 추가 의견)
>
> 구현 세부사항을 용어집에서 빼 주세요.
>
> GLOSSARY.md, lines 42 · Maintainability & Code Quality · Minor · Low value
>
> 42행은 변환 결과의 저장 방식을 적습니다. 470행은 암호화된 비밀번호와 열쇠의 저장 위치를 적습니다. 이 결정은 ADR 0042와 ADR 0039에 두고, 용어집에는 용어의 뜻만 남겨 주세요.
>
> 코딩 지침의 “GLOSSARY.md should be totally devoid of implementation details”를 적용했습니다.
>
> Also applies to: 470-470
>
> Source: Coding guidelines

### 판정과 반영 (여덟 건)

고친 것이 여섯, 남긴 것이 둘이다. 번호는 위 보고의 번호다.

1. **[1] 새로 접속한 것을 같은 접속의 재사용으로 적었다: 맞다. 글을 고쳤다.** SQL Server로 붙은 두 길(pymssql, FreeTDS ODBC)에서는 SQLAlchemy가 제한 시간 오류를 접속이 끊긴 것으로 보고 새로 접속했다. 나머지 넷은 같은 접속이다. SQLAlchemy 2.1.8의 소스를 이 세션이 읽었고, 파일과 행은 프로브 README의 "제한 시간"에 적었다. 출력 187행, 239행, 132행의 오류 글을 그 방언의 `is_disconnect`에 넣어 참, 참, 거짓이 나오는 것과, 끊긴 것으로 본 뒤 되돌리고 조회하면 새 접속이 되는 것(SQLite로 해 봤다)은 손으로 봤다. ADR 0038 "제한 시간과 상한"과 프로브 README를 고쳤다. 막힌 SQL이 제한 시간에 스스로 끊긴다는 결론과 잰 값은 그대로다. 스크립트는 고치지 않았다. 다시 돌리면 ADR이 행 번호로 가리키는 출력이 덮인다. 고칠 것은 프로브 README의 "다음에 고쳐 돌릴 때"에 적었다.
2. **[2] 꾸러미를 꺼내다 실패하면 임시 컨테이너가 남는다: 맞다. 스크립트는 그대로 두고 적었다.** 이미 돌아 끝난 측정 스크립트이고 잰 값과 상관이 없다. 1과 같은 절에 고칠 것과 남은 것을 찾는 명령을 적었다. 그 명령이 듣는지와 이미지도 함께 남는다는 것은 빈 이미지로 손으로 봤다.
3. **[3] 목록용을 두 번 실행해도 두 번 모두 빠질 수 있다: 맞다. 규칙은 그대로 두고 남는 한계를 적었다.** 고급 설정에서 목록을 한 번 더 받는 것은 사용자가 승인 때 설명을 읽고 고른 방법이다. 지적이 권한 "그 ID만 목록용으로 묻기"는 쓸 수 없다. 이 칸은 감쌀 수 없는 SQL 문을 적으라고 둔 것이다. 같은 글이 두 번 훑는 동안 거듭 바뀌어야 하고, 빠진 글은 다음 동기화에 돌아온다.
4. **[4] 미리 보기의 오류 글에서 원본의 값을 빼라: 남겼다.** 위 "PR 직전 리뷰"의 9번과 같은 지적이고 판정의 근거도 같다. 지적이 기대는 `.coderabbit.yaml` 46~47행은 오류 응답까지 들어, 로그와 진단 묶음과 변경 기록을 드는 원칙 V보다 넓다. 지침에 예외를 적는 것은 리뷰의 범위를 좁히는 일이라 이 세션이 하지 않고, 그 화면을 짓는 티켓이 사용자에게 묻도록 `.scratch/db-source/plan.md`에 적었다.
5. **[5] 부모의 값만 바뀐 때 첨부의 변환을 다시 돌릴지가 두 ADR에서 어긋난다: 맞다. 고쳤다.** 첨부에 도는 변환은 첨부가 따로 가진 값만 받고, 부모에게서 오는 값은 변환이 끝난 뒤에 서버가 채우는 것으로 정했다. 지적이 권한 대로 물려받은 값이 바뀔 때 다시 돌리면, 글을 고칠 때마다 딸린 첨부를 모두 다시 받아 변환해야 해서 합의 요약 7의 "부모의 값만 바뀌면 첨부를 다시 받지 않고 값만 고칩니다."가 깨진다. ADR 0041 "물려받기"와 Consequences, ADR 0042 "어디에서 도나", 기능 계획 둘(`attachment-docs`, `transform-step`)에 적었다.
6. **[6, Major] 모두 비공개로 바꾼 글이 보호에 걸려 검색에 남는다: 동작은 맞다. 규칙은 그대로 두고 치르는 값과 알림을 적었다.** 지우지 않고 실패로 끝내는 것은 사용자가 합의 요약 7에서 확인한 규칙이다. 서버는 정말로 모두 비공개로 바꾼 것과 표시를 뒤집어 적은 것을 가를 수 없고, 뒤집어 적은 쪽을 따르면 원천의 문서가 모두 검색에서 빠진다. 지적이 권한 "ID를 확인한 명시적 삭제"는 지금도 있다. '지금 동기화'의 '빈 목록도 반영'이다. 빠져 있던 것은 운영자가 이 상태를 알아챌 길이다. 지금 코드는 남는 항목이 없을 때 원천이 낸 항목이 0건이면 `source_unreadable`, 항목은 있는데 모두 걸렸으면 `nothing_accepted`로 끝낸다(이 세션이 읽었다. `src/rag_engine/app/sync_source.py` 444~459행). 그 화면 글은 "받아들인 문서가 하나도 없습니다."뿐이다(`web/apps/admin/api/failure/messages.ts` 117행). 그래서 사유를 따로 두고, 지우라는 표시가 선 글이 아직 검색에 나온다는 것과 지우는 방법을 화면이 알리게 했다(ADR 0043 "지운 글"과 Consequences, `.scratch/delta-sync/plan.md`).
7. **[7] 권한만 바뀐 글을 변경분으로 알리는 약속이 없다: 일부 맞다. 한 자리를 더했다.** SQL 원천이 언제 아는지, 모르면 언제 반영되는지는 ADR 0043 "지운 글"의 끝이 이미 적는다. 빠진 것은 커넥터 인터페이스의 약속이다. 전체 동기화의 목록에는 ADR 0033과 ADR 0035가 권한이나 시행일만 바뀐 것도 변경으로 알리라고 했는데, 바뀐 것만 묻는 메서드에는 같은 말이 없었다.
8. **[8] 용어집의 두 풀이에 구현 세부가 있다: 맞다. 줄였다.** "원본"에서 저장해 둔다는 말을, "백업"에서 비밀번호의 암호화와 열쇠의 자리와 변환 결과의 저장을 뺐다. 뺀 사실은 ADR 0039 "비밀번호"와 ADR 0042 "어디에서 도나"에 있다.

### 봇 첫 회차를 반영하며 합의 요약과 달라진 것 (끝낼 때 알린다)

위 "PR 직전 리뷰를 반영하며 합의 요약과 달라진 것"의 32에 이어 번호를 붙인다. 승인받은 규칙을 뒤집은 것은 없고, 규칙이 말하지 않던 자리를 채웠거나 한계를 적은 것이다.

33. **첨부에 도는 변환은 부모 글의 값을 보지 못한다.** 예를 들어 글의 부서를 보고 첨부를 빼는 변환은 만들 수 없다. 필요하면 뒤에 칸을 더한다.
34. **모든 글에 지우라는 표시가 서서 지우지 않고 끝낸 실패는 사유를 따로 보인다.** 그 글이 아직 검색에 나온다는 것과 지우는 방법을 함께 알린다.
35. **고급 설정을 쓰는 SQL Server 원천에서는 드물게 글이 검색에서 빠졌다가 돌아올 수 있다.** 승인 때 고른 설명은 그런 일을 막는다고 적었다. 목록을 받는 두 번 모두에서 같은 글이 바뀌면 막지 못한다(어림).
36. **권한이나 시행일만 바뀐 글도 변경분으로 알린다는 약속을 커넥터 인터페이스에 적었다.**

### 봇 첫 회차를 반영하며 새로 쓴 사실 문장

저장소에 있는 글자 그대로다.

1. ADR 0038: SQL Server로 붙은 두 길에서는 끊긴 접속을 버리고 새로 접속해서 돈 것이다. SQLAlchemy가 그 오류를 접속이 끊긴 것으로 다루기 때문이다(SQLAlchemy 2.1.8의 소스를 이 세션이 읽었다. 파일과 행은 그 폴더의 README "제한 시간").
2. ADR 0038: 그래서 SQL Server에서 목록을 두 번 받는 동안 같은 글이 거듭 바뀌면 두 번 모두 빠질 수 있다(어림). 그런 글은 지워졌다가 다음 동기화에 다시 들어온다.
3. ADR 0043: 전체 동기화의 목록에 ADR 0033과 ADR 0035가 요구한 것과 같다.
4. ADR 0043: 그래서 실패의 사유를 지금 있는 둘(원천을 읽을 수 없음, 받아들인 문서가 없음. 이 세션이 읽었다. `src/rag_engine/app/sync_source.py` 444~459행)과 따로 두고, 화면은 지우라는 표시가 선 글이 아직 검색에 나온다는 것과 지우는 방법을 함께 알린다.
5. 프로브 README: SQLAlchemy는 드라이버의 오류를 접속이 끊긴 것으로 보면 그 접속을 버리고 다음 SQL 문에서 새로 접속한다(`engine/base.py` 718~724행).

### 다시 돌린 명령 (봇 첫 회차 뒤)

- `uv run python tools/plan_table.py --check`, `tools/check_adr_pointers.py`, `tools/check_md_tables.py`, `tools/check_line_separators.py`, `tools/check_instructions.py`, `tools/check_notes.py`: 모두 0.
- `uv run python tools/sibling_overlap.py`: 0. 번호 겹침은 없다. `origin/dev`는 `776377b1` 그대로다.
- 이번에 바뀐 것은 문서뿐이다. 프로브의 파이썬 파일을 고치지 않아 커밋의 pytest는 문서 시험만 돈다.

## 봇 둘째 회차와 `dev` 합치기 (2026-12-24)

- **둘째 커밋.** `1afd03e2`가 첫 시도에 만들어졌다. 문서뿐인 커밋이라 pytest가 문서 시험으로 좁혀졌고 2분 19초가 걸렸다. ruff 둘과 헌법 버전 검사는 볼 파일이 없어 Skipped였고 나머지는 모두 통과했다. 인용 대조의 경고는 없다.
- **CI.** `1afd03e2`의 검사는 모두 통과했다(python 15분 49초, visual 14분 58초).
- **claude-review.** 둘째 푸시에서도 지적이 없었다. 이번에는 읽지 못한 파일이 있다고 적지 않았다.
- **CodeRabbit의 회신.** 지적 여덟에 모두 답했고, 인라인 여섯에 회신이 왔다. [5]는 고친 것을 확인하고 스스로 닫았다. 나머지 다섯은 결정이나 기록을 확인했지만 남는 것이 있어 닫지 않는다고 적었다(프로브 스크립트를 고치지 않은 것, 드물게 잘못 지워질 수 있는 것, 지침에 예외가 없는 것, 모두 비공개로 바꾼 글이 검색에 남는 것이다. [2]는 존중한다고만 적었다). 새 지적은 없다.
- **CodeRabbit의 둘째 리뷰는 오지 않았다.** 00:21에 남긴 `@coderabbitai review`에 12분 동안 반응이 없었다. 3분 앞에 PR 247이 같은 요청을 냈다. 한도에 걸린 것인지는 확인하지 못했다. `dev`를 합친 커밋을 푸시한 뒤 다시 요청한다.
- **충돌.** PR 247(doc-freshness 티켓, `eca1083b`)이 먼저 병합되어 이 PR이 충돌했다. 두 자리다. `.scratch/doc-freshness/plan.md`는 두 문단을 모두 두었고, 대기열 `measured-claim-conditions-after-guideline`의 승인 줄은 두 쪽이 29회차를 적었으므로 이쪽을 30회차로 옮겼다.
- **고쳐진 명세와 다시 대 봤다.** PR 247이 바꾼 `doc-freshness` 명세의 줄을 모두 읽었다. ADR 0038부터 0043까지의 결정이 바뀌는 곳은 없다. 이어받을 것 셋을 받는 쪽에 적었다.
  - `.scratch/db-source/plan.md`: 내용이 같은 문서의 값은 문서 행을 잠근 뒤 내용이 그대로일 때만 고친다는 규칙을 이 기능도 쓴다.
  - `.scratch/transform-step/plan.md`: 서버가 지금 내용을 읽는 중인지의 판정도 해시를 견주므로, 어느 해시로 견줄지를 정할 때 함께 정한다.
  - `.scratch/doc-freshness/issues/05-effective-date-from-connector.md`: `db-source`가 먼저 병합되었으면 갱신일, 제목, 메타데이터를 고치지 않는다는 문장을 따르지 않는다.
- **겹쳐도 되는 것을 코드로 봤다.** `db-source`가 고칠 갱신일과 접근 그룹은 조각에 복사된다. 도는 색인 작업은 문서 행을 잠그고 다시 읽은 값으로 조각을 쓰므로(이 세션이 읽었다. `src/rag_engine/app/index_document.py` 493~569행, 커밋 `1afd03e2`) 그 작업이 옛 값을 남기지 않는다. 그래서 따로 넘기지 않았다.
- **다시 돌린 명령.** `tools/plan_table.py`(바뀐 것 없음), `tools/check_adr_pointers.py`, `tools/check_md_tables.py`, `tools/check_line_separators.py`, `tools/check_instructions.py`, `tools/check_notes.py`, `tools/queue_open_rows.py`, `tools/sibling_overlap.py`: 모두 0. 번호 겹침은 없다.

## CodeRabbit 둘째 리뷰 (2026-12-24)

이 절의 시각은 한국 시각이다.

- **기다려서 받았다.** 셋째 커밋 `b7eeddb4`를 푸시하고 00:45에 낸 요청은 한도에 걸렸다(`Review rate limited`). 둘째 커밋이 ADR 넷에 문장을 더했으므로 선례대로 한 번만 기다렸다. 01:18에 다시 낸 요청이 받아들여져 01:29에 리뷰가 왔다(리뷰 6483043180). 본 범위는 `58c61cd6`부터 `b7eeddb4`까지이고 파일 39개를 골랐다.
- **그 앞의 검사.** `b7eeddb4`의 CI는 모두 통과했다(python 16분 21초, visual 15분 28초). claude-review는 셋째 푸시에서도 지적이 없었다.
- **고칠 범위.** 지적은 열이다(Major 셋, Minor 일곱). 둘째 회차라 Critical과 Major만 고치는 것이 규칙이다(`next-session`의 `merge.md`). Major 하나를 고치느라 어차피 한 번 더 푸시하므로, ADR이 근거로 드는 README의 틀린 사실 하나도 함께 고쳤다. 같은 까닭으로 고친 선례는 일지 `2026-12-23-1453-doc-freshness-spec.md`의 CodeRabbit 둘째 회차에 있다.

### 판정과 반영 (열 건)

고친 것이 둘, 남긴 것이 여덟이다. 남긴 것 가운데 셋(6, 8, 9)은 받는 기능의 기능 계획에 적었다. 행 번호는 `b7eeddb4`의 것이다.

1. **[Major, ADR 0041 68행] 그룹을 옮기는 동안 첨부가 옛 그룹에 남아 검색될 수 있다: 맞다. 고쳤다.** 그룹 옮기기는 문서를 ID 순으로 50건씩 옮기고 묶음마다 커밋한다(`src/rag_engine/app/group_move.py` 40행과 104~137행). 검색은 조각에 복사한 그룹으로 거른다(`src/rag_engine/adapters/postgres/vector_index.py` 99~104행). 글이 앞 묶음에, 첨부가 뒤 묶음에 들면 그 사이에는 첨부만 옛 그룹에서 검색된다. 같은 ADR은 "글이 좁아지거나 내려가면 첨부도 같은 때에 따라간다."고 정했으므로 두 문장이 어긋났다. 따로 할 일이 없다던 말을 지우고, 그런 때가 없게 하는 방법을 명세에 넘겼다. 묶음으로 도는 다른 작업도 봤다. 원천 지우기는 지움 표시가 선 순간 그 원천의 문서가 모두 검색에서 빠진다(`src/rag_engine/app/delete_source.py` 3~7행, `src/rag_engine/adapters/postgres/vector_index.py` 159행). 지식베이스 맞추기는 검색이 지식베이스에 지금 든 그룹으로 거르므로 묶음의 차례와 상관이 없다. 원천 되살리기는 첨부가 글보다 먼저 돌아올 수 있지만 볼 수 있는 사람이 넓어지지는 않는다.
2. **[Major, ADR 0042 56행] 변환을 고쳐 결과가 달라지면 확인한 날과 시행일을 비워라: 남겼다.** 비우지 않는 것은 값을 따져 정한 규칙이고 까닭이 같은 항목에 있다. 비우면 변환을 켜는 순간 운영자가 적어 둔 날짜가 모두 사라진다. 지적이 권한 대로 결과가 실제로 바뀐 때만 비워도, HTML 정리를 켜면 HTML로 된 글의 결과가 모두 바뀌므로 마찬가지다. 확인한 날은 내용이 아직 맞다고 운영자가 본 날이고(ADR 0035 "확인"), 변환은 원천의 글을 고치지 않는다.
3. **[Major, ADR 0043 46행] 권한 변경을 알아챌 수 있는 원천에만 변경분 동기화를 허용하라: 남겼다.** PR 직전 리뷰의 같은 행 지적과 같은 물음이고 판정도 같다. 변경분 동기화를 켜도 전체 동기화의 일정은 그대로라, 기준 칼럼을 바꾸지 않은 채 좁힌 권한이 반영되는 때는 변경분을 켜지 않은 원천과 같다. 더 늦어지는 것은 운영자가 전체 일정을 드물게 하거나 비울 때다. 비울 수 있게 할지는 같은 ADR 80행이 이 위험을 적어 명세에 넘겼다. 권한을 바꿀 때 기준 칼럼도 바뀌는지는 원천을 쓰는 프로그램이 정하는 일이라 서버가 확인할 수 없다.
4. **[Minor, 프로브 README 9행] 한 번 잰 시간도 가운데 값으로 읽힌다: 맞다. 고쳤다.** `probe.py`에서 세 번 재는 것은 `_timed`이고 그것을 부르는 자리는 "4·5. 감싸기와 읽는 시간" 절뿐이다(875~926행). 접속은 열 번 잰다(899~905행). 목록 받기(621~627행, 649~655행)와 제한(671~810행)은 한 번씩 쟀다. 잰 값과 판정은 그대로다.
5. **[Minor, ADR 0038 63행] 잘못 지워진 글이 다음 변경분 동기화에는 돌아오지 않을 수 있다: 남겼다.** 목록을 받는 동안 기준 칼럼이 바뀌어 빠진 글은 그 값이 새 위치보다 뒤에 있어, 다음이 변경분 동기화여도 다시 들어온다(ADR 0043의 "새 위치는 읽기 시작한 때를 넘지 않는다."). 기준 칼럼이 아닌 칼럼만 바뀌어 두 번 모두 빠진 글은 지적대로 다음 전체 동기화까지 기다린다. 기준 칼럼을 그대로 둔 다른 변경과 같다.
6. **[Minor, ADR 0038 64행] 변경 확인값이 같은 글에서는 쪽 경계의 겹친 ID를 찾지 못한다: 맞다. 명세에 넘겼다.** 확인값이 같으면 읽지 않는다(`src/rag_engine/app/sync_source.py` 529~537행). 그때 문서의 내용은 목록에 나온 그 행의 것 그대로다. `.scratch/db-source/plan.md`에 적었다.
7. **[Minor, ADR 0043 80행] 전체 일정을 비우면 지운 글이 남는다: 남겼다.** 같은 행이 이미 그 위험을 적고, 비우지 못하게 할지를 명세에 넘겼다.
8. **[Minor, ADR 0043 82행] 읽지 못한 글이 있는데 위치를 옮기면 좁힌 권한이 빠질 수 있다: 맞다. 명세에 넘겼다.** 위치를 옮길지는 같은 행이 이미 명세에 넘겼다. 권한을 좁힌 글도 여기에 든다는 말은 없었으므로 `.scratch/delta-sync/plan.md`에 적었다.
9. **[Minor, `doc-freshness` 티켓 05의 18행] 시행일이 바뀌면 변환을 다시 돌리는 일도 티켓에 적어라: 티켓에는 적지 않았다.** `doc-freshness`는 티켓 열넷이 이미 나뉘어 있고, 변환은 아직 명세도 없는 `db-source`가 끝나야 연다. 지금 차례로는 변환이 뒤에 지어지고, 그 기능이 제 규칙(ADR 0042 "어디에서 도나")으로 짓는다. 차례가 뒤집힐 때를 위해 `.scratch/doc-freshness/plan.md`에 한 문장을 더했다.
10. **[Minor, `doc-freshness` 기능 계획 12행] 첨부가 시행일을 물려받는 일을 티켓에 적어라: 남겼다.** 까닭이 9와 같다. 첨부 기능이 뒤에 지어지면 그 기능이 물려받게 한다(`.scratch/attachment-docs/plan.md`). 앞서면 이 기능의 티켓이 잇는다고 지적이 든 문장이 이미 적는다.

### CodeRabbit 둘째 리뷰를 반영하며 합의 요약과 달라진 것 (끝낼 때 알린다)

위 "봇 첫 회차를 반영하며 합의 요약과 달라진 것"의 36에 이어 번호를 붙인다. 승인받은 규칙을 뒤집은 것은 없다.

37. **원천의 그룹을 옮기는 동안에도 첨부가 글보다 넓게 보이지 않게 한다.** 승인받은 ADR 0041은 그룹을 옮길 때 따로 할 일이 없다고 적었다. 첨부가 글의 권한을 따른다는 규칙을 옮기는 동안에도 지키게 한 것이고, 방법은 첨부 기능의 명세가 정한다.

### CodeRabbit 둘째 리뷰를 반영하며 새로 쓴 사실 문장

저장소에 있는 글자 그대로다.

1. ADR 0041: 다만 지금은 문서를 ID 순으로 50건씩 묶어 묶음마다 따로 저장한다(이 세션이 읽었다. `src/rag_engine/app/group_move.py` 40행과 104~137행).
2. 프로브 README: 다른 절의 시간(목록 전체를 받는 시간, 제한에 걸리기까지의 시간 등)은 모두 한 번 잰 값이다.
3. `.scratch/db-source/plan.md`: 그런데 변경 확인값이 지난번과 같은 글은 읽지 않으므로, 그런 글에서는 겹친 것을 찾지 못하고 동기화가 성공으로 끝난다.

## 회고

후보 서른을 냈다. 승인 스물다섯, 기각 다섯, 넘김은 없다. 승인 스물다섯 가운데 스물하나는 이미 열린 대기열 항목에 회차로 더했고 넷은 새 항목이다. 이 세션에서 반영한 것은 없다. 문서만 싣는 설계 PR이라 스킬과 도구를 함께 고치지 않았다. 만료할 항목은 2026-12-23에는 없었다. 날이 바뀐 뒤 다시 돌리니 `uv run python tools/queue_open_rows.py`와 `--ref origin/dev`의 두 출력에 `write-failure-alert-outlives-action`(3회차, 가장 늦은 날짜 2026-12-09)이 들어 그 항목을 닫았다.

### 회차를 더한 것

무거운 것부터 적는다. 모두 이미 있는 지침을 어겨 리뷰가 잡았거나, 열린 항목이 이미 처방한 사건이다.

1. **리뷰를 반영하며 새로 쓴 규칙 셋이 틀리거나 서로 어긋났다.** 하나는 Major다. 목록에 없는 글을 한 건 읽는 SQL 문으로 다시 물어 확인한다고 적었는데, 그 문장에 비공개 글을 빼는 조건이 없으면 비공개로 바뀐 글이 검색에 계속 남는다. 나머지는 ID 칼럼을 바꾼 뒤 옛 문서를 지울 길이 없는 것과, ADR 0042의 두 문장이 HTML 정리를 끌 때 저장이 되는지를 다르게 적은 것이다(위 "본 세션이 찾은 것"의 1과 7, PR 직전 리뷰 판정 7). 커밋 전에 고쳤다. 대기열 `review-fix-sentence-overstates-adr`(19회차).
2. **고른 선택지의 설명 셋이 틀렸다.** SQL Server에서도 끊어 받는 목록이 한 시점의 모습이라는 설명은 승인 화면에서 다시 물었다. ODBC로 붙는 Oracle의 버전을 11g 이하라고 적은 것과, 읽기 전용 설정이 일부러 적은 쓰기까지 막는 것처럼 적은 것은 달라진 것으로 알렸다(위 "달라진 것" 13, 15, 29). 대기열 `grilling-premise-check`(22회차).
3. **재지 않은 것을 잰 값처럼 적었다.** 프로브가 찍은 고정 문구를 잰 결과로 든 것, 시간을 잰 동안을 넓게 적은 것, 견주는 조건을 뺀 것, 버리기로 한 첫 실행의 값을 쓴 것이다(표준 축 2, 3, 6, 명세 축 26, 27). PR 봇이 하나를 더 냈다. 새로 접속해서 돈 것을 같은 접속을 다시 쓴 것으로 적은 것이다(봇 첫 회차 1). 대기열 `measured-claim-conditions-after-guideline`(30회차. 처음에 29회차로 적었고, PR 247이 29회차를 먼저 적어 `dev`를 합치며 옮겼다).
4. **앞선 ADR의 문장 셋에 포인터를 달지 않았다.** ADR 0024와 0022는 셀프 리뷰가, 0012는 PR 직전 리뷰가 잡았다(표준 축 10, 명세 축 31, 유효 2). 대기열 `decision-word-residue-after-fix`(24회차).
5. **고른 설명의 조건이 ADR에 빠졌고, 묻지 않고 정한 결정 여럿이 승인 때 알릴 목록에 없었다.** 앞의 것은 명세 축 6과 23, 승인을 반영하며 찾은 값 둘이다. 뒤의 것은 명세 축 24다. 대기열 `summary-drops-chosen-option-condition`(8회차).
6. **ADR 0043의 두 절이 부딪혔다.** 수락 장면은 늦게 저장된 글이 다음 변경분 동기화에 들어온다고 조건 없이 적었는데, 같은 ADR의 규칙은 겹쳐 읽는 길이 안에서만 그렇다. 셀프 리뷰 두 축이 내지 않았고 PR 직전 리뷰가 냈다. PR 봇도 하나를 냈다. 부모 글의 값만 바뀐 때 첨부의 변환을 다시 돌릴지가 ADR 0041과 0042에서 달랐다(봇 첫 회차 5). 같은 셀프 리뷰가 놓친 것이라 회차는 하나만 더했다. 대기열 `self-review-misses-clash-inside-one-doc`(5회차). 다섯 번째라 chore 배치 조건이 됐다.
7. **PR 직전 리뷰의 서브에이전트가 비밀이 새는 지적을 명세에 넘겼다며 오탐으로 닫았다.** 첨부의 웹 주소를 글자의 앞부분으로 견준다는 문장대로 지으면 이름이 비슷한 다른 서버로 토큰이 나간다. 본 세션이 지적이 든 경우를 그 문장에 대 보고 ADR 0041을 고쳤다. 대기열 `triage-handoff-skips-finding-case`(3회차).
8. **셀프 리뷰를 반영하며 새로 쓴 사실 문장 스물여섯을 PR 직전 리뷰에 넘기지 못했다.** CodeRabbit CLI를 부르는 명령에 넘기는 길이 없다. 대기열 `pre-pr-review-cli-gaps`(7회차).
9. **풀이와 서식.** 용어집의 이름과 기술 낱말 다섯이 처음 나오는 자리에 풀이가 없었다(표준 축 11). 대기열 `adr-term-gloss-missing-at-first-use`(4회차). 용어집 항목 셋이 동작까지 적었고(표준 축 12), 고친 뒤에 남은 둘은 PR 봇이 냈다(봇 첫 회차 8). 대기열 `glossary-entry-over-format`(3회차). 기능 계획이 ADR의 결정을 되풀이했다(표준 축 13). 대기열 `feature-plan-repeats-design-decisions`(4회차).
10. **일지에 적은 수가 뒤의 편집으로 낡았다.** 고친 용어집 항목의 수다(표준 축 21). 대기열 `journal-counts-stale-after-late-edits`(10회차).
11. **세션 기록에서 글을 뽑는 스크립트를 다시 썼다.** `tools/extract_asks.py agents`가 옛 뜻으로 남은 말을 찾은 조사의 보고를 기록에 없다고 냈는데, 원문은 같은 기록의 `user` 줄에 있었다. 보고, 도구 호출, 사용자 줄을 뽑는 스크립트를 스크래치에 따로 썼다. 대기열 `extract-asks-misses-user-line-handback`(3회차)과 `extract-tool-results-after-compaction`(19회차).
12. **커밋 하나에 든 값.** 프로브의 파이썬 파일이 들어 문서 PR인데도 첫 커밋이 전체 pytest를 돌았다(1234.9초). 대기열 `probe-script-commit-full-pytest`(16회차). 테스트 DB의 포트 55432가 Windows 예약 범위라 45571에 따로 띄웠다. 대기열 `test-db-port-excluded-by-windows`(8회차). 첫 커밋의 인용 대조 경고 61건은 거의 모두 질문과 선택지의 글이라 고칠 것이 없었다. 대기열 `check-quotes-verbatim-paste`(24회차).
13. **훅 발동 보고가 알리기만 하는 훅을 여전히 세지 못한다.** 아래 새 항목 하나가 검사를 처방하고 추가 기준 횟수를 넘어 `uv run python tools/hook_report.py`를 돌렸다(창은 2026-11-26부터 2026-12-23까지, 기록 파일 1228개). 뺄 후보 열넷이 나왔는데 사용자에게 넘기지 않았다. 이 세션의 기록을 스크래치 스크립트로 세어 보니 그 가운데 셋이 여덟 번 알렸다(Grep 결과의 생략 다섯, 줄 너비 둘, 파이프 뒤의 판정 명령 하나). 손으로 본 것이다. 대기열 `hook-report-command-label-drops-alerts`(3회차).
14. **승인받은 ADR 넷의 글이 병합 전에 바뀌었다.** 셀프 리뷰와 PR 직전 리뷰를 모두 거친 초안으로 승인을 받았는데도, PR 봇 첫 회차를 반영하며 ADR 0038, 0041, 0042, 0043에 문장이 늘었다. 고른 방향을 바꾸지 않아 다시 묻지 않고 끝낼 때 알린다. 대기열 `adr-approval-before-pre-pr-review`(12회차).
15. **두 PR이 같은 대기열 항목에 같은 회차를 더했다.** PR 247과 이 PR이 3번이 든 항목의 승인 줄에 같은 수를 적어 `dev`를 합칠 때 그 줄이 충돌했다. git이 알렸고 잃은 것은 없다. 대기열 `queue-round-collision-after-expiry`(9회차).
16. **첫 회차를 반영한 커밋이 CodeRabbit의 리뷰를 받지 못했다.** `1afd03e2`에 남긴 요청에 반응이 없었다(위 "봇 둘째 회차와 `dev` 합치기"). 대기열 `coderabbit-limit-leaves-reflect-commit-unreviewed`(16회차).

### 새 항목

17. **ADR이 든 조사 보고의 사실 셋이 일지에 없었다**(표준 축 7). `grilling`에 이미 적힌 문장을 어긴 사건이고 그 문장을 낸 항목이 닫혔으므로, `evidence-file-dropped-when-transcribing-report`의 27회차로 잇는다. 다시 올라온 열린 항목은 찾지 못했다. 지침으로 적은 뒤에도 어겨져 처방을 검사로 올렸다. 대기열 `adr-report-evidence-not-in-journal`(27회차).
18. **밖에서 들어오는 값 때문에 볼 수 있는 사람이 넓어지는 자리 셋을 리뷰가 내지 않았다**(위 "본 세션이 찾은 것"의 2, 3, 4. 모두 Major). 본 세션이 PR 직전 리뷰를 기다리며 ADR을 다시 읽다가 찾았다. 커밋 전에 고쳐 손상이 아니다. 대기열 `self-review-misses-permission-gaps`(1회차).
19. **아무것도 보지 않은 검사를 통과로 적었다.** 변경을 모두 스테이징해 둔 채 `git diff --check`를 쳐 0을 받았고, 검증 절 둘에 그대로 적었다(위 "`dev`를 다시 합쳤다"). 고칠 것은 나오지 않아 손상이 아니다. 대기열 `diff-check-ignores-staged-changes`(1회차).
20. **claude-review가 새 ADR 여섯 가운데 셋을 읽지 못하고 "지적 없음"으로 끝났다.** 읽지 못한 것을 스스로 적어 알았다. 문서가 3,810줄 는 PR이고 일지만 1,249줄이었다. 대기열 `claude-review-partial-read-big-docs-pr`(1회차).

### 기각

21. **PR 직전 리뷰의 서브에이전트가 프로브의 결함이라는 지적을 돌려 보지 않고 맞다고 봤다.** 본 세션이 같은 코드를 열 번 돌려 틀린 지적임을 확인했다. 지적의 근거를 먼저 확인하라는 `code-review` 6단계 2가 그대로 걸러 낸 것이고 잃은 것이 없다.
22. **셀프 리뷰가 상태가 바뀌는 때의 교차 열아홉과 사실 오류 여럿을 냈다.** 두 브리프가 리뷰에 맡긴 기준이라 리뷰가 제 몫을 한 것이다. 검사로 옮길 길도, 표준에 더할 새 판단 기준도 없다.
23. **훅과 앱이 그 자리에서 막거나 알린 것.** 40줄을 넘는 heredoc, 작업 폴더 밖이나 하위 폴더로 옮기는 `cd`, 다른 워크트리에 대고 친 git, 읽지 않은 파일에 쓰기, 저장소 전체를 훑는 grep, 풀어 쓴 말에 붙인 따옴표 둘이다.
24. **질문 화면이 중단되어 사용자가 질문이 어디 갔는지 물었다.** 같은 질문을 다시 올려 답을 받았다. 저장소의 지침이나 검사로 막을 길이 없다.
25. **대화에서 준 PR 주소 셋이 열리지 않았다.** 저장소 소유자 자리에 git 사용자 이름을 적었고, 둘은 한 글자가 다르다. 파일이 아니라 대화에 적은 글이라 저장소의 검사가 볼 수 없다. 이 PC의 메모리에 적었다.

일지에만 남기는 것: 사용자는 두 방식 가운데 하나를 고르는 질문에서 둘 다 지원할 수 없는지를 두 번 되물었고, 결정 열한 자리에서 추천과 다른 답을 골랐다. 설계 인터뷰에서 답하는 방식이라 저장소의 지침이 아니라 이 PC의 메모리에 적었다.

## 회고 (CodeRabbit 둘째 리뷰 뒤)

후보 셋을 냈다. 승인이 하나이고, 둘은 위 회고가 이미 센 회차에 든다. 기각과 넘김은 없다. 이 세션에서 스킬이나 도구에 반영한 것은 없다.

1. **여러 묶음으로 나눠 도는 작업의 묶음 사이를 리뷰가 밟지 않았다.** 그룹 옮기기가 묶음마다 커밋하는 동안 첨부가 글보다 넓게 보이는 구간이다(위 판정 1). 셀프 리뷰의 명세 축은 전이의 교차를 밟으라는 줄을 싣고 돌았고, PR 직전 리뷰와 PR 봇의 첫 회차도 내지 않았다. ADR의 그 문장은 `group_move.py`를 읽고 쓴 것인데 묶음마다 따로 저장한다는 사실을 옮기지 않았다. 열린 항목이 이미 처방한 사건이라 승인이다. 그 항목의 처방은 단계 사이에서 일하던 쪽이 죽는 경우를 들고, 이번 것은 아무도 죽지 않아도 단계 사이를 검색이 읽는 꼴이다. 반영할 때 이 꼴도 그 줄에 넣을지 본다. 대기열 `spec-transition-crossing-missed-after-brief`(15회차).
2. **잰 횟수를 실제보다 많게 적었다**(위 판정 4). 위 회고의 3번과 같은 세션의 같은 실수라 회차를 더하지 않았다.
3. **기다려서 받은 리뷰가 맞는 Major 하나를 냈다.** 위 회고의 16번이 센 사건의 끝이라 회차를 더하지 않았다. 한도에 걸린 뒤 33분을 기다렸다. 그 항목의 처방(기다릴지 그대로 병합할지)을 정할 때, 반영 커밋이 ADR의 문장을 더했으면 기다린다는 쪽의 사례다.

## 다음

- 다음 단계는 `db-source`의 화면 디자인이다(`next-session` 결정표의 화면 디자인 줄). 시작 프롬프트는 `/ui-design db-source`이고, Docker가 켜진 로컬의 새 세션에서 연다. 그릴 화면 셋은 `.scratch/db-source/plan.md`에 있다.
- `attachment-docs`, `transform-step`, `delta-sync`도 명세 전에 화면을 그린다. 셋 모두 `db-source`가 그릴 원천 화면에 칸을 더하므로 그 그림이 확정된 뒤에 연다.
- `dev`를 `main`에 합치는 출시 PR(rc.6)이 남아 있다. 사용자가 미루게 한 까닭(임베딩 모델을 바꾼 뒤 재색인하면 색인이 비는 결함)은 PR #246의 병합으로 없어졌고, 그 세션의 일지 `2026-12-23-1935-group-kb-16-reindex-after-model-swap.md`가 제 다음 일로 적었다. 그 세션(제목 `feature/16-reindex-after-model-swap`)이 출시를 시작할지 사용자에게 물어 두고 답을 기다린다(2026-12-23 23:55에 세션 기록으로 봤다). 그래서 이 세션은 결정표의 출시 PR 줄을 고르지 않았다.
- SQL Server의 이미지를 CI에서 띄우려면 사용 계약의 동의를 사용자에게 따로 받아야 한다. 이번에 받은 동의는 이 PC의 프로브에 관한 것뿐이다(ADR 0040 Consequences). CI에 넣는 티켓이 묻는다.
- PR 봇의 지적 가운데 뒤로 넘긴 것은 받는 자리에 적었다. 원천의 그룹을 옮기는 동안 첨부가 글보다 넓게 보이지 않게 하는 방법은 ADR 0041의 Consequences에, 쪽을 나눠 받을 때 경계에 걸린 겹친 ID를 찾는 일은 `.scratch/db-source/plan.md`에, 읽지 못한 글이 있는 회차의 위치와 권한은 `.scratch/delta-sync/plan.md`에, 시행일이 바뀌면 변환을 다시 돌리는 일은 `.scratch/doc-freshness/plan.md`에 있다. 프로브 스크립트에서 고칠 것 둘은 `.scratch/db-source/probes/sql-drivers/README.md`의 "다음에 고쳐 돌릴 때"에, 미리 보기의 오류 글을 `.coderabbit.yaml`에 예외로 적을지 사용자에게 묻는 일은 `.scratch/db-source/plan.md`에 적었다.
- 나란히 도는 작업과 함께 고친 파일은 PR #249의 `.scratch/retro-queue/measured-claim-conditions-after-guideline.md`, 워크트리 `doc-permission-screens`의 `.scratch/doc-permission/plan.md`, 워크트리 `glossary-release-number-names`의 `.scratch/plan.md`와 `GLOSSARY.md`와 ADR 0008이다. 나중에 병합하는 쪽이 `origin/dev`를 합쳐 충돌을 풀고 `tools/sibling_overlap.py`와 `tools/plan_table.py`를 다시 돈다. 이 회고가 회차를 더한 대기열 항목의 승인 줄도 같다.
