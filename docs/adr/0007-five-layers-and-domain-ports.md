---
status: accepted
date: 2026-11-09
---

# 층은 main > server·worker > adapters > app > domain 다섯이고, 포트는 domain의 Protocol이며, 이미지는 서버와 작업자 둘이다

킥오프의 층은 `rag_engine.main > rag_engine.server` 둘이었고 나머지는 core 설계 인터뷰가 정하기로 했다. 플러그인 자리 셋(ADR 0003)과 벡터 저장소(ADR 0006)의 교체가 모두 포트 뒤의 어댑터를 바꾸는 일이어야 하므로 포트·어댑터 모양으로 간다. `domain`에는 엔티티(원천, 그룹, 지식베이스, 문서, 조각, 작업)와 포트가 있다. 포트는 `typing.Protocol`이고 Connector, Transform, Parser, Chunker, Embedder, Reranker, VectorIndex, JobQueue, DocumentStore, BlobStore다(바뀜: 이력 2026-11-10 "포트 열에 작업 단위 포트 `UnitOfWork`를 더하고, 포트마다 교체 경계인지 테스트 가짜 자리인지를 밝힌다")(바뀜: 이력 2026-11-10 "포트 열에 `Catalog`와 `TokenStore`를 더한다")(바뀜: ADR 0019)(바뀜: 이력 2026-11-13 "포트 열에 `RelevanceJudge`를 더하고 `VectorIndex`에 진단용 메서드 `diagnose_candidates`를 더한다")(바뀜: 이력 2026-11-21 "포트 열에 `ConnectorRegistry`, `ScheduleCalculator`, `SyncRecordStore`를 더한다")(바뀜: 이력 2026-11-30 "포트 열에 `OperatorStore`, `PasswordHasher`, `LoginTokenCodec`, `SearchTimingStore`를 더한다")(바뀜: 이력 2026-12-27 "포트 열에 `SearchCopy`를 더하고 `VectorIndex`에서 후보를 뽑는 메서드 둘을 없앤다")(바뀜: 이력 2026-12-27 "포트 열에 `AuditStore`, `AuditReader`, `TokenReader`를 더하고 `TokenStore`를 작업 단위 안으로 옮긴다"). `app`에는 유스케이스(수집, 동기화, 검색, 재색인, 삭제, 토큰 발급)가 있고 포트만 부른다(바뀜: ADR 0018). DocumentStore, VectorIndex, JobQueue의 PostgreSQL 어댑터는 한 트랜잭션을 공유할 수 있어야 한다. 문서의 조각 교체(ADR 0006), 색인 판 전환(ADR 0008), 문서 상태와 작업 상태(ADR 0009)가 그것에 기댄다. 유스케이스가 그 경계를 열어 세 포트에 넘기는 모양(작업 단위 포트)은 명세가 정한다(바뀜: 이력 2026-11-10 "포트 열에 `Catalog`와 `TokenStore`를 더한다")(바뀜: 이력 2026-11-21 "포트 열에 `ConnectorRegistry`, `ScheduleCalculator`, `SyncRecordStore`를 더한다")(바뀜: 이력 2026-11-30 "포트 열에 `OperatorStore`, `PasswordHasher`, `LoginTokenCodec`, `SearchTimingStore`를 더한다")(바뀜: 이력 2026-12-27 "포트 열에 `AuditStore`, `AuditReader`, `TokenReader`를 더하고 `TokenStore`를 작업 단위 안으로 옮긴다"). `adapters`에는 PostgreSQL(SQLAlchemy·alembic, ADR 0011), TEI(ADR 0010), 파서 라이브러리, 커넥터, 작업 대기열(ADR 0009), 파일 저장소(ADR 0013)의 구현이 있다. `server`는 FastAPI 앱을, `worker`는 작업자를 조립하고 나란히 서며, `main`의 관리 명령이 둘 중 하나를 띄운다. 경계는 `pyproject.toml`의 import-linter layers 계약이 판정한다. 계약을 `rag_engine.main` > `rag_engine.server | rag_engine.worker` > `rag_engine.adapters` > `rag_engine.app` > `rag_engine.domain`으로 고치는 일은 core의 첫 구현 티켓이 패키지를 만들 때 하고, 그때까지 계약은 킥오프의 둘 그대로다.

프로세스와 이미지는 서버와 작업자 둘이고 같은 파이썬 패키지에서 나온다(`docs/constitution/tech.md`의 한 패키지 원칙)(바뀜: ADR 0026)(바뀜: ADR 0049). 둘 다 torch가 없다. 임베딩과 리랭커는 별도 컨테이너가 돌리기 때문이다(ADR 0010). 단독 compose의 기본 컨테이너는 서버, 작업자, PostgreSQL, 임베딩 TEI, 리랭커 TEI 다섯이다(바뀜: ADR 0010 이력 2026-11-17 "리랭커는 기본 설치에서 켜지 않고, 켜는 설치가 끝점을 설정한다")(바뀜: ADR 0020)(바뀜: ADR 0026)(바뀜: ADR 0046).

## Considered Options

- 둘 유지(main > server)에 모듈만 나눈다: 플러그인과 어댑터가 서버 모듈에 섞여 import-linter가 교체 경계를 판정하지 못한다.
- 셋(server > service > repository): 플러그인 자리와 외부 서비스(TEI)가 service에 섞이고, 작업자가 설 자리가 없다.
- 이미지 하나에 명령으로 서버·작업자를 가른다: 처음 추천이었으나 이미지 둘이 compose에서 역할과 자원(작업자만 CPU를 많이 씀)을 따로 조절할 수 있어 둘로 간다.

## Consequences

- 테스트는 포트에 가짜를 끼워 app을 데이터베이스 없이 시험하고, adapters는 테스트 PostgreSQL과 TEI 스텁으로 시험한다(바뀜: 이력 2026-11-10 "포트 열에 작업 단위 포트 `UnitOfWork`를 더하고, 포트마다 교체 경계인지 테스트 가짜 자리인지를 밝힌다").
- `CLAUDE.md`의 레이어 절과 `.scratch/plan-head.md`의 목표 배치가 다섯 층으로 바뀐다. `CLAUDE.md`는 면제 파일이 아니라 core의 첫 티켓이 고친다(바뀜: 이력 2026-11-10 "계약 티켓은 core 02이고 core 01(테스트 DB 러너)이 그 앞에 선다").
- 포트가 열이라 첫 티켓이 커진다(바뀜: 이력 2026-11-10 "포트 열에 작업 단위 포트 `UnitOfWork`를 더하고, 포트마다 교체 경계인지 테스트 가짜 자리인지를 밝힌다")(바뀜: 이력 2026-11-10 "포트 열에 `Catalog`와 `TokenStore`를 더한다"). 계약(포트와 인터페이스 판)을 바꾸는 티켓은 기능의 첫 티켓이고 다른 티켓을 막는다(`docs/agents/issue-tracker.md`)(바뀜: 이력 2026-11-10 "계약 티켓은 core 02이고 core 01(테스트 DB 러너)이 그 앞에 선다").

## 이력

### 2026-11-10 포트 열에 작업 단위 포트 `UnitOfWork`를 더하고, 포트마다 교체 경계인지 테스트 가짜 자리인지를 밝힌다

명세(`.scratch/core/spec.md`)가 정했다. 본문의 포트 열 목록에 열한째 `UnitOfWork`가 든다. 유스케이스가 작업 단위를 열면 그 안에서 DocumentStore, VectorIndex, JobQueue를 얻고, 셋은 한 연결의 한 트랜잭션을 공유하며, 예외 없이 나가면 커밋이고 예외면 롤백이다. 대기열의 "작업"과 다른 말이라 산문에서는 "작업 단위"라 쓰고 코드 식별자는 `UnitOfWork`다. PR #2 둘째 회차의 claude-review가 짚은 Chunker·Embedder·Reranker의 몫은 명세의 Implementation Decisions(포트의 값)에 포트마다 적었다. Embedder와 Reranker는 외부 서비스의 경계(다른 임베딩 서버 어댑터의 자리, ADR 0010 Consequences)이자 app 시험의 가짜 자리이고, Chunker는 지식베이스 설정의 전략 이름으로 고르는 전략 자리이며 교체 경계도 가짜 자리도 아니다. Consequences의 "테스트는 포트에 가짜를 끼워 app을 데이터베이스 없이 시험하고"는 범위가 좁아진다. 주 이음매는 HTTP 표면(REST는 httpx, MCP는 공식 SDK 클라이언트)이고 뒤에는 Docker의 실제 테스트 PostgreSQL과 TEI 스텁을 붙이며, 가짜 포트로 app을 시험하는 것은 실제 데이터베이스로 재현하기 어려운 동시성 교차와 실패 분류뿐이다. 이음매는 사용자가 2026-11-10 명세 세션에서 골랐다(명세의 Testing Decisions).

### 2026-11-10 포트 열에 `Catalog`와 `TokenStore`를 더한다

명세(`.scratch/core/spec.md`)가 정했다. PR #3 봇 5회차의 claude-review가 원천·그룹·지식베이스·색인 판 표와 토큰 표를 맡는 포트가 본문의 열에도 명세에도 없다고 짚었다. 판 전환과 재색인 시작, `migrate`의 기본 레코드, 토큰 발급·회수와 인증이 그 표를 읽고 쓴다. 본문의 포트 열 목록에 열두째 `Catalog`와 열셋째 `TokenStore`가 든다. `Catalog`는 원천, 그룹, 지식베이스(지식베이스와 그룹의 다대다를 포함), 색인 판 레코드를 맡고 작업 단위 안에서 얻는다. 지식베이스 행의 잠금과 판 전환이 문서 상태·색인 상태와 한 트랜잭션에 들어야 하기 때문이다. 그래서 한 트랜잭션을 공유하는 포트는 Catalog, DocumentStore, VectorIndex, JobQueue 넷이다. 판마다의 HNSW 부분 색인과 조각은 VectorIndex의 몫으로 남는다. `TokenStore`는 토큰을 맡고 작업 단위 밖에서 부른다(다른 표와 한 트랜잭션에 들 일이 없다). 둘 다 PostgreSQL 어댑터 하나다. 기존 포트(DocumentStore, VectorIndex)의 몫을 넓히는 안은 이름이 맡는 일보다 좁게 읽히고, Catalog 하나가 토큰까지 맡는 안은 인증 표가 문서 설정과 섞여 고르지 않았다. 사용자가 2026-11-10 명세 세션(PR #3 봇 5회차)에서 골랐다.

### 2026-11-10 계약 티켓은 core 02이고 core 01(테스트 DB 러너)이 그 앞에 선다

core 티켓을 쪼개면서 검사 러너가 테스트 PostgreSQL을 띄우는 변경이 core 01이 되었다(`.scratch/core/issues/01-test-db-runner.md`, `.scratch/plan-head.md`). 그래서 Consequences의 "core의 첫 티켓"은 계약 티켓인 core 02(`.scratch/core/issues/02-contract-layers-ports-schema.md`)를 가리키고, "기능의 첫 티켓"은 "계약 티켓"으로 읽는다. 계약 티켓이 다른 모든 core 티켓을 막는 것은 그대로이고, 하네스 변경인 core 01만 그 앞에 선다. 결정(다섯 층과 포트)은 바뀌지 않는다.

### 2026-11-13 포트 열에 `RelevanceJudge`를 더하고 `VectorIndex`에 진단용 메서드 `diagnose_candidates`를 더한다

명세(`.scratch/search-eval/spec.md`)가 정했다. ADR 0019가 관련성 판정기 포트를 `domain`에 두기로 했고 ADR 0018이 `VectorIndex`에 진단용 메서드를 더하기로 했으나, 둘 다 이름은 적지 않았다. 이름을 명세가 정했다. 본문의 포트 열 목록에 `RelevanceJudge`가 든다. 질의와 조각 글의 쌍 하나를 받아 관련이 있는지를 돌려주는 포트이고, 평가 유스케이스만 부르며 검색 유스케이스는 받지 않는다. 외부 서비스의 경계(다른 판정기 구현의 자리. 이번 구현은 Claude 하나다)이고, 작업 단위 밖에서 부른다(명세의 "LLM 관련성 판정"). `VectorIndex`에는 `diagnose_candidates`가 든다. `search_candidates`와 같은 질의를 받아 벡터 후보와 키워드 후보의 합집합을 조각마다의 벡터 순위, 키워드 순위, 합친 순위와 함께 돌려주고, 평가 유스케이스만 부른다. 두 메서드가 같은 SQL 뼈대를 쓴다는 조건(ADR 0018 Consequences)은 뼈대를 짓는 함수를 함께 쓰는 것과 두 결과를 대 보는 어댑터 시험으로 지킨다(명세의 "진단용 검색과 단계"). 층과 의존 방향은 바뀌지 않는다.

### 2026-11-14 `RelevanceJudge`는 ADR 0003의 넷째 플러그인 자리가 아니다

search-eval 12(Claude 판정기)를 구현하며 사용자가 승인했다. 앞 이력(2026-11-13)이 `RelevanceJudge`를 외부 서비스의 경계라고만 적어, 포트 열의 다른 외부 경계(Embedder, Reranker)처럼 ADR 0003의 플러그인 자리 셋(커넥터, 변환, 파서)에 더하는 넷째 자리로 읽힐 수 있었다. 명세(`.scratch/search-eval/spec.md`의 "LLM 관련성 판정")와 ADR 0019는 이미 그렇지 않다고 적었고, 그 가름을 이 ADR의 이력에도 남긴다. 판정기는 판을 붙여 밖에 여는 인터페이스가 아니다. 다른 제공자의 구현도 이 저장소의 `adapters`에 더하고, 평가 유스케이스만 부른다. 그래서 ADR 0003의 자리 수와 그 판(ADR 0012)은 바뀌지 않는다. 결정은 바뀌지 않고 읽는 법을 못 박는 기록이다.

### 2026-11-19 용어집이 계약에 붙이는 번호의 이름을 판에서 버전으로 바꿨다

계약에 붙이는 번호를 가리키는 말이 "판"에서 "버전"으로 바뀌었다. 본문과 앞 이력에서 포트와 인터페이스에 붙이는 번호를 뜻하는 "판"("포트와 인터페이스 판", "ADR 0003의 자리 수와 그 판" 같은 곳)은 "버전"으로 읽는다. "판정"처럼 다른 낱말의 일부인 글자는 상관이 없다. 이름만 바뀌었고 이 ADR의 결정은 그대로다. 같은 낱말을 바꾼 일의 까닭과 헌법 버전을 올린 까닭은 ADR 0016의 이력 2026-11-19 "계약에 붙이는 번호의 이름을 버전으로 바꿔 헌법 버전을 1.5.3으로 올렸다"에 있다(티켓 `.scratch/harness/issues/glossary-contract-version-names.md`).

### 2026-11-21 포트 열에 `ConnectorRegistry`, `ScheduleCalculator`, `SyncRecordStore`를 더한다

명세(`.scratch/source-sync/spec.md`)가 정했다. ADR 0021과 ADR 0022가 원천과 동기화를 정하면서 자리 셋이 필요해졌다. 커넥터를 이름으로 찾는 자리, 다음 실행 시각을 계산하는 자리(ADR 0022 "계산하는 라이브러리"가 포트 뒤에 두기로 했다), 동기화 기록을 저장하는 자리다. 두 ADR은 그 이름을 적지 않았고, 이름을 명세가 정했다. 본문의 포트 열 목록에 셋이 든다. `ConnectorRegistry`는 커넥터의 이름과 원천의 설정을 받아 그 커넥터를 만들어 내고 인터페이스 버전을 판정한다. `ScheduleCalculator`는 일정 표현식을 확인하고 다음 실행 시각을 낸다. `SyncRecordStore`는 동기화 기록을 저장한다. 본문의 열에 처음부터 있던 `Connector`는 Protocol이 아직 없었고 이 기능이 처음 만든다(`src/rag_engine/domain/ports.py`의 머리 설명이 그렇게 적어 두었다). 같은 설명이 함께 적은 `Transform`의 Protocol은 변환 인터페이스를 넘겨받은 db-source가 만든다(ADR 0021). `SyncRecordStore`는 작업 단위 안에서 얻는다. 동기화 기록을 동기화 작업을 넣는 같은 작업 단위에서 만들기 때문이다. 그래서 한 트랜잭션을 공유하는 포트는 Catalog, DocumentStore, VectorIndex, JobQueue, SyncRecordStore 다섯이다. `ConnectorRegistry`와 `ScheduleCalculator`는 작업 단위 밖에서 부른다. 새 포트를 두지 않고 기존 포트의 몫을 넓힌 것도 있다. 원천의 저장은 `Catalog`에, 변경 확인값과 건너뜀과 원천 단위의 삭제·되살림은 `DocumentStore`와 `VectorIndex`에, 새 작업 종류와 꺼내는 순서는 `JobQueue`에, 원본의 열거는 `BlobStore`에 더한다(명세의 "층과 포트"). 메서드의 이름은 구현 티켓이 정한다. 층과 의존 방향은 바뀌지 않는다.

### 2026-11-27 용어집이 되살림의 이름을 복구로 바꿨다

`GLOSSARY.md`가 "되살림"의 이름을 "복구"로 바꿨다. 앞 이력 2026-11-21의 "원천 단위의 삭제·되살림"은 "삭제·복구"로 읽는다. 이름만 바뀌었고 이 ADR의 결정은 그대로이며, 코드의 영어 식별자(`restore_*`), 관리 API 경로(`/restore`), 오류 코드도 그대로다. 바꾼 것은 사람이 읽는 글(주석, 독스트링, 오류 응답의 제목과 문구, API 칸의 설명, 한국어 시험 이름)이다. 바꾼 까닭과 고르지 않은 안은 ADR 0013의 이력 2026-11-27 "용어집이 되살림의 이름을 복구로 바꿨다"에 있다.

### 2026-11-30 포트 열에 `OperatorStore`, `PasswordHasher`, `LoginTokenCodec`, `SearchTimingStore`를 더한다

명세(`.scratch/admin/spec.md`)가 정했다. ADR 0025가 운영자 계정과 로그인을, ADR 0024가 검색에 걸린 시간의 표를 정하면서 자리 넷이 필요해졌다. 두 ADR은 그 이름을 적지 않았고, ADR 0025는 계정과 로그인의 코드를 어느 층에 둘지를 명세에 넘겼다("옮기지 않고 이 저장소가 따로 정하는 것"). 이름과 자리를 명세가 정했다. 본문의 포트 열 목록에 넷이 든다. `OperatorStore`는 운영자 계정, 로그인 한 건(로그인 한 번으로 열려 로그아웃이나 유지 시간으로 닫히는 단위), 갱신용 번호, 비밀번호 링크, 로그인 기록, 서명 키를 저장한다. `PasswordHasher`는 비밀번호를 해시하고 견주며, 저장된 해시를 다시 해시해야 하는지를 낸다. `LoginTokenCodec`은 짧은 JWT에 서명하고 검증한다. `SearchTimingStore`는 검색에 걸린 시간을 저장하고 집계한다. `OperatorStore`는 작업 단위 안에서 얻는다. 로그인과 갱신이 계정과 갱신용 번호의 줄을 잠근 채 판정하기 때문이다. 그래서 한 트랜잭션을 공유하는 포트에 `OperatorStore`가 더해진다. `PasswordHasher`와 `LoginTokenCodec`은 데이터베이스를 쓰지 않아 작업 단위 밖에서 부른다. `SearchTimingStore`를 어디서 얻는지는 구현 티켓이 정한다. 새 포트를 두지 않고 기존 포트의 몫을 넓힌 것도 있다. 폴더 목록은 폴더 확인을 맡은 `ConnectorRegistry`에, 조각 목록과 파싱 결과와 대시보드 집계는 `DocumentStore`·`VectorIndex`·`Catalog`에, 동기화의 취소 표시와 진행은 `SyncRecordStore`에 더한다(명세의 "층과 의존성"). 메서드의 이름은 구현 티켓이 정한다. 층과 의존 방향은 바뀌지 않는다. agent-os는 계정과 로그인 상태의 포트를 HTTP 층이 선언하는데, 그 저장소의 층 규칙에서 나온 것이라 옮기지 않았다(ADR 0025).

### 2026-12-27 포트 열에 `SearchCopy`를 더하고 `VectorIndex`에서 후보를 뽑는 메서드 둘을 없앤다

명세(`.scratch/qdrant-search/spec.md`)가 정했고 사용자가 2026-12-28에 승인했다. ADR 0046이 찾는 일을 Qdrant(벡터와 낱말로 찾는 일을 전문으로 하는 데이터베이스)로 옮기면서 포트의 이름을 명세에 넘겼다. 본문의 포트 열 목록에 `SearchCopy`가 든다. 검색 사본(조각의 벡터와 낱말을 찾기 좋은 모양으로 Qdrant에 따로 담아 둔 것)을 다루는 포트다. 하는 일은 여덟이다. 컬렉션(Qdrant에서 자료를 담는 칸)을 만들기, 지우기, 목록을 읽기, 조각을 넣기, 한 문서에서 남길 조각 말고 모두 지우기, 후보를 찾기, 조각마다의 값(문서, 그룹, 갱신일)을 차례로 읽기, 닿는지와 키가 맞는지 묻기다. 외부 서비스의 경계이고, 시험에서는 진짜 Qdrant를 감싸 정한 때에 멈추거나 실패하게 하는 대역의 자리다. PostgreSQL과 한 트랜잭션에 들 수 없으므로 작업 단위 밖에서 부른다. 실패는 예외 하나에 까닭 여섯(닿지 못함, 키가 다름, 자리가 없음, 컬렉션이 없음, 요청에 실은 값이 잘못됨, 그 밖의 거절) 가운데 하나를 실어 올린다.

`VectorIndex`의 몫은 달라지고 이름은 그대로 둔다. 조각 표를 고치는 일에 더해, 고친 문서에 반영 대기 표시(조각은 바뀌었는데 사본에는 아직 반영하지 않았다는 표시)를 남기는 일과 색인 버전마다 사본의 상태를 적고 읽는 일을 맡는다. 조각 표를 바꾸는 일과 한 작업 단위에 들어야 하기 때문이다. 후보를 뽑던 `search_candidates`와 이력 2026-11-13이 더한 `diagnose_candidates`는 없앤다. 그 자리에는 Qdrant가 낸 후보를 조각 표에서 확인하고 글을 읽는 메서드 하나를 둔다. Qdrant에 묻고, 두 순위를 합치고, 확인하고, 모자라면 다시 묻는 코드는 `app`에 하나이고 검색과 평가가 함께 쓴다. 그래서 두 메서드의 SQL이 갈라지지 않게 지키던 조건(ADR 0018)은 지킬 것이 없어진다. 메서드의 이름은 구현 티켓이 정한다. 층과 의존 방향은 바뀌지 않는다.

### 2026-12-27 포트 열에 `AuditStore`, `AuditReader`, `TokenReader`를 더하고 `TokenStore`를 작업 단위 안으로 옮긴다

명세(`.scratch/change-log/spec.md`)가 정했고 사용자가 2026-12-28에 승인했다. ADR 0045는 감사 기록(요청으로 바뀐 일을 누가 언제 했는지 남기는 기록)의 줄을 그 줄이 적는 변경과 같은 작업 단위에 쓰고, 인증 토큰의 발급과 회수도 그 안으로 옮기기로 하면서 포트의 모양을 명세에 넘겼다. 본문의 포트 열 목록에 셋이 든다. `AuditStore`는 감사 기록의 줄을 쓰고, 일을 하기 전에 먼저 쓴 줄에 결과를 채우고, 되풀이된 거부의 횟수를 더하고, 보관 기간이 지난 줄을 지운다. 이 밖에 줄을 고치거나 지우는 방법은 내지 않는다. 작업 단위 안에서 얻는다. `AuditReader`는 감사 기록과 로그인 기록의 목록과 건수와 내보낼 줄을 읽는다. 함께 저장할 변경이 없고, 문장마다 제한 시간을 걸거나 시작한 시각의 데이터만 보이는 트랜잭션에서 오래 읽는 일이라 작업 단위 밖에서 부른다. `TokenReader`는 인증 토큰을 읽기만 한다. 요청마다 토큰을 확인하는 조회와 토큰의 목록이 쓰고, 지금처럼 작업 단위 밖에서 부른다. `TokenStore`는 발급과 회수를 맡고 작업 단위 안에서 얻는다. 앞 이력(2026-11-10 "포트 열에 `Catalog`와 `TokenStore`를 더한다")이 `TokenStore`를 작업 단위 밖에 둔 까닭은 다른 표와 한 트랜잭션에 들 일이 없다는 것이었는데, 이제 발급과 회수를 감사 기록의 줄과 함께 저장해야 한다. 그래서 한 트랜잭션을 공유하는 포트에 `AuditStore`와 `TokenStore`가 더해져 아홉에서 열하나가 된다(아홉은 `src/rag_engine/domain/ports.py`의 `Transaction`을 읽었다. 커밋 `fde2deb1`). 새 포트를 두지 않고 기존 포트의 몫을 넓힌 것도 있다. 로그인 기록의 오래된 줄을 지우는 일은 그 기록을 맡은 `OperatorStore`에 더한다. 인증 토큰의 포트를 가르지 않고 통째로 작업 단위 안에 두는 안은 고르지 않았다. 요청마다 토큰을 확인하는 자리는 읽기만 하면 되는데, 문서와 설정까지 고칠 수 있는 작업 단위를 넘겨받게 된다. 메서드의 이름은 구현 티켓이 정한다. 층과 의존 방향은 바뀌지 않는다.

### 2026-12-28 `TokenStore`에 확인한 토큰만 바꾸는 메서드를 더한다

명세(`.scratch/api-port-and-reader-token/spec.md`)가 정했고 사용자가 2026-12-28에 승인했다. ADR 0014의 이력 2026-12-28이 읽기 토큰을 만드는 관리 명령을 더하면서, 옛 토큰의 회수와 새 토큰의 발급이 함께 되거나 함께 안 되어야 한다고 정했다. `TokenStore`에는 토큰을 더하는 메서드와 회수하는 메서드가 따로 있고 각각 저장된다. 그래서 둘을 한 트랜잭션(함께 저장되거나 함께 취소되는 묶음)에서 하는 메서드 하나를 더한다. 받는 것은 새 읽기 토큰과, 부르는 쪽이 확인한 같은 이름의 살아 있는 읽기 토큰의 식별자다. 메서드는 이 명령끼리 차례를 세우는 잠금을 잡고 그 이름의 살아 있는 읽기 토큰을 다시 읽는다. 받은 식별자와 다르면 아무것도 바꾸지 않고 예외를 올리고, 같으면 그 토큰들을 회수하고 새 토큰을 더한다.

이 메서드도 지금의 `TokenStore`처럼 작업 단위 밖에서 부른다(이력 2026-11-10 "포트 열에 `Catalog`와 `TokenStore`를 더한다"). 이 기능에서 한 트랜잭션에 드는 것은 토큰 표 하나뿐이기 때문이다. 토큰의 발급과 회수를 작업 단위 안으로 옮기는 것은 ADR 0045와 바로 앞의 이력 2026-12-27이 이미 정했고 change-log 기능이 한다. 이 메서드도 그때 함께 옮기며, 잠금을 먼저 잡고 그다음의 새 문장에서 다시 읽는 차례는 지킨다. 포트의 이름과 수, 층과 의존 방향은 바뀌지 않는다. 메서드의 이름은 구현 티켓이 정한다.
