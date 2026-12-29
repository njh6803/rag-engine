# ADR 색인

번호열은 하나다. 지역 결정도 여기 넣고 제목에 범위를 적는다. 형식은 domain-modeling 스킬의 ADR-FORMAT(짧게, 결정과 이유). 새 ADR을 쓰면 이 표에 한 줄 더한다.

| 번호 | 제목 | 상태 | 날짜 |
|---|---|---|---|
| [0001](0001-mcp-opens-read-tools-only.md) | MCP로는 읽기 도구만 열고, 쓰기는 관리 API와 수집 API로 나눈다 | accepted | 2026-11-09 |
| [0002](0002-own-postgresql-by-one-connection-string.md) | 이 서버는 자기 PostgreSQL 데이터베이스를 쓰고 연결 문자열 하나만 받는다 | accepted | 2026-11-09 |
| [0003](0003-three-plugin-slots-and-private-transforms.md) | 수집 파이프라인에 플러그인 자리 셋을 두고, 설치처별 변환 플러그인은 설치처의 비공개 저장소에 둔다 | accepted | 2026-11-09 |
| [0004](0004-keep-latency-not-questions.md) | 검색 질문의 내용을 남기지 않고 지연 시간만 남긴다 | accepted | 2026-11-09 |
| [0005](0005-rest-and-mcp-in-one-fastapi-app.md) | REST와 MCP는 한 FastAPI 앱이 열고, MCP는 공식 SDK 2.x의 Streamable HTTP를 `/mcp`에 붙인다 | accepted | 2026-11-09 |
| [0006](0006-pgvector-and-postgres-fts-with-kiwi.md) | 벡터 저장소는 pgvector와 PostgreSQL 전문 검색으로 하고, 한국어 형태소는 앱의 Kiwi가 맡는다 | accepted | 2026-11-09 |
| [0007](0007-five-layers-and-domain-ports.md) | 층은 main > server·worker > adapters > app > domain 다섯이고, 포트는 domain의 Protocol이며, 이미지는 서버와 작업자 둘이다 | accepted | 2026-11-09 |
| [0008](0008-groups-knowledge-bases-identity-and-index-version.md) | 문서는 그룹에 속하고 지식베이스는 그룹 집합 위의 색인이다. 문서는 (원천, 키)로 식별하고, 지식베이스마다 색인 판을 두며, 교체는 문서 단위와 지식베이스 판 전환이다 | accepted | 2026-11-09 |
| [0009](0009-job-queue-in-postgresql.md) | 작업 대기열은 PostgreSQL 작업 표로 직접 구현한다(SKIP LOCKED + LISTEN/NOTIFY) | accepted | 2026-11-09 |
| [0010](0010-embedding-and-reranker-as-tei-containers.md) | 임베딩과 리랭커는 설치 안의 TEI 컨테이너가 돌리고, 서버는 `/v1/embeddings`·`/tokenize`·`/rerank` 셋으로 부른다. 청킹 전략은 포트 뒤의 저장소 안 집합이다 | accepted | 2026-11-09 |
| [0011](0011-sqlalchemy-core-async-and-alembic.md) | 데이터 접근은 SQLAlchemy 2.1 Core 비동기(psycopg 3)로 하고, 마이그레이션은 alembic이 한다 | accepted | 2026-11-09 |
| [0012](0012-plugin-interface-versions-and-pull-connectors.md) | 플러그인 인터페이스는 Protocol과 `interface_version`과 entry points로 열고, 커넥터는 열거와 받기로 동작한다 | accepted | 2026-11-09 |
| [0013](0013-soft-delete-archive-table-and-blob-store.md) | 삭제는 소프트 삭제 뒤 보관 기간이 지나면 물리 삭제하고, 원본은 파일 저장소 포트 뒤의 볼륨에 둔다 | accepted | 2026-11-09 |
| [0014](0014-tokens-in-database-and-required-allowed-hosts.md) | 인증 토큰은 데이터베이스에 두고 관리 API로 발급·회수하며, MCP 허용 호스트 설정은 필수다 | accepted | 2026-11-09 |
| [0015](0015-common-conventions.md) | 공통 규약: UUIDv7 식별자, RFC 9457 에러 봉투, UTC 시각, REST 경로 접두, pydantic-settings, JSON Lines 로그, 계약의 `format_version` | accepted | 2026-11-09 |
| [0016](0016-branch-model-follows-agent-os-adr-0043.md) | 브랜치 모델은 agent-os ADR 0043을 따르고, 이 저장소에서 다른 것만 적는다 | accepted | 2026-11-12 |
| [0017](0017-min-score-argument-requires-reranker.md) | 검색 도구에 최소 점수 인자를 두되 리랭커가 없으면 거부하고, 구현은 점수 분포를 잰 뒤에 한다 | accepted | 2026-11-12 |
| [0018](0018-search-evaluation-in-app-and-baseline-gate.md) | 검색 평가의 핵심은 제품 코드의 유스케이스이고, 기대 근거로 채점하며, 기준 보고서보다 떨어지면 CI가 막는다 | accepted | 2026-11-12 |
| [0019](0019-llm-relevance-judging-behind-a-port.md) | LLM은 검색 평가의 관련성 판정에만 쓰고, 판정기는 포트 뒤의 Claude 어댑터이며, 기본은 꺼짐이다 | accepted | 2026-11-12 |
| [0020](0020-release-follows-agent-os-adr-0056.md) | 판 내기는 agent-os ADR 0056을 따르고, 이 저장소에서 다른 것만 적는다 | accepted | 2026-11-17 |
| [0021](0021-push-and-pull-sources-and-source-ownership.md) | 원천은 밀어 넣는 원천과 가져오는 원천으로 가르고, 수집 API는 원천 이름을 받으며, 서버 경로 원천은 붙인 부모 폴더 아래만 읽는다 | accepted | 2026-11-20 |
| [0022](0022-worker-starts-sync-on-cron-schedule.md) | 동기화는 작업자가 cron 일정으로 시작하고, 목록이 비면 지우지 않으며, 색인할 글이 없는 문서는 건너뜀으로 남긴다 | accepted | 2026-11-20 |
| [0023](0023-stuck-connector-calls-are-abandoned-and-remembered.md) | 돌아오지 않는 커넥터 호출은 한도까지만 기다리고, 남아 있는 동안 같은 설정으로 다시 부르지 않는다 | accepted | 2026-11-21 |
| [0024](0024-admin-v0-scope-and-management-api-additions.md) | 관리자 페이지 v0의 일을 기능 셋으로 나누고, 동기화 취소·다시 수집·폴더 목록·검색 시험을 관리 API에 더하며, 검색에 걸린 시간을 표에 남긴다 | accepted | 2026-11-26 |
| [0025](0025-admin-signs-in-with-operator-accounts-on-a-separate-port.md) | 관리자 페이지는 PostgreSQL에 둔 운영자 계정으로 로그인하고 관리 포트에서 따로 열리며, 인증 토큰은 프로그램이 쓰는 것으로 남는다 | accepted | 2026-11-26 |
| [0026](0026-web-workspace-stack-follows-agent-os.md) | 관리자 페이지의 웹 워크스페이스는 agent-os ADR 0021의 스택을 따르고, 화면 부품은 agent-os 것을 복사하며, 릴리스 이미지를 하나 더 낸다 | accepted | 2026-11-26 |
| [0027](0027-principle-ii-covers-typescript.md) | 원칙 II(타입 우회 금지)는 TypeScript에도 걸리고, 그 판정은 typescript-eslint가 한다 | accepted | 2026-11-26 |
| [0028](0028-backups-are-one-file-in-a-docker-volume-made-by-the-worker-and-restore-runs-by-command.md) | 백업은 데이터베이스와 원본을 파일 하나로 묶어 Docker 볼륨에 두고, 작업자가 백업 예약과 '지금 백업'으로 만들며, 복원과 업그레이드 전 백업은 관리 명령으로 한다 | accepted | 2026-12-05 |
| [0029](0029-groups-and-knowledge-bases-are-managed-on-screen-and-the-settings-file-only-seeds.md) | 그룹과 지식베이스를 관리자 페이지에서 생성·수정·삭제하고, 지식베이스의 설정은 화면이 정하며 설정 파일은 처음 값만 준다 | accepted | 2026-12-12 |
| [0030](0030-groups-and-knowledge-bases-are-pointed-to-by-uuid-only-and-names-can-change.md) | 그룹과 지식베이스는 UUID로만 가리키고, 이름은 한글도 쓰며 만든 뒤에도 수정할 수 있다 | accepted | 2026-12-12 |
| [0031](0031-search-tool-format-and-ingest-api-firm-up-once-shipped-in-a-stable-release.md) | 검색 도구의 형식과 수집 API는 정식 릴리스에 실린 것부터 굳고, 그 전의 것은 버전을 올리지 않고 바꾸며, 원칙 VII에 그 조항을 더한다 | accepted | 2026-12-12 |
| [0032](0032-diagnostic-bundles-are-one-json-file-in-a-docker-volume-made-on-the-spot-by-the-server-or-a-command.md) | 진단 묶음은 서버나 관리 명령이 그 자리에서 점검해 JSON 파일 하나로 만들어 전용 Docker 볼륨에 두고, 관리자 페이지의 시스템 화면은 시스템 관리자만 다룬다 | accepted | 2026-12-12 |
| [0033](0033-who-can-see-a-document-is-set-by-the-groups-visibility-and-targets-and-narrowed-per-document.md) | 문서를 볼 수 있는 사람은 그룹의 공개 범위와 볼 수 있는 대상으로 정하고, 문서마다 대상을 더 좁히며, 볼 수 없는 것은 없는 것처럼 보인다 | accepted | 2026-12-22 |
| [0034](0034-the-requester-comes-in-mcp-meta-and-is-trusted-as-sent-or-verified-by-a-signed-assertion.md) | 요청자는 MCP `_meta`의 정해진 키로 받고, 보낸 값을 믿는 방식과 서명된 증명을 확인하는 방식을 설치 설정으로 고르며, 원칙 V의 문장을 고친다 | accepted | 2026-12-22 |
| [0035](0035-stale-documents-are-flagged-by-a-per-group-review-interval-and-cleared-by-operator-review.md) | 오래됨은 그룹마다 정한 확인 주기로 가르고 운영자의 확인으로 끄며, 검색 결과에는 표시만 싣고, 시행일은 원천이 보낸 값을 먼저 쓴다 | accepted | 2026-12-23 |
| [0036](0036-search-evaluation-runs-on-the-admin-page-and-keeps-sets-and-results-in-the-product-database.md) | 검색 평가를 관리자 페이지에서 등록하고 돌리고 결과를 보며, 평가 세트와 결과를 조각의 글까지 제품 데이터베이스에 둔다 | accepted | 2026-12-22 |
| [0037](0037-python-hwpx-reads-hwp-text-and-rhwp-supplies-pages.md) | HWP와 HWPX의 글과 표는 python-hwpx가 읽고, 쪽 번호는 rhwp가 구한다 | accepted | 2026-12-24 |
| [0038](0038-sql-sources-wrap-one-operator-select-and-map-columns-to-document-fields.md) | SQL 원천은 운영자가 쓴 SELECT를 서버가 감싸 읽고, 칼럼마다 고른 쓰임대로 문서를 만든다 | accepted | 2026-12-23 |
| [0039](0039-database-connections-are-registered-apart-and-passwords-are-encrypted-with-a-key-in-env.md) | 데이터베이스에 접속하는 정보는 '연결'로 따로 등록하고, 비밀번호는 `.env`의 열쇠로 암호화해 저장한다 | accepted | 2026-12-23 |
| [0040](0040-four-databases-ship-with-drivers-and-the-rest-connect-through-an-odbc-slot.md) | 데이터베이스 넷은 드라이버를 이미지에 넣어 바로 붙이고, 나머지는 설치처가 드라이버 파일을 넣어 ODBC로 붙인다 | accepted | 2026-12-23 |
| [0041](0041-attachments-are-their-own-documents-with-a-parent-document-field.md) | 첨부는 글과 따로 검색되는 문서로 두고, 문서에 '부모 문서' 칸을 두어 글의 권한과 값을 물려받게 한다 | accepted | 2026-12-23 |
| [0042](0042-transforms-turn-one-document-into-zero-or-more-and-run-on-every-source.md) | 변환은 문서 하나를 받아 0개에서 여럿까지 돌려주는 플러그인이고, 모든 원천에서 켤 수 있다 | accepted | 2026-12-23 |
| [0043](0043-change-only-sync-joins-full-sync-and-sources-have-two-schedules.md) | 목록 전체를 대 보는 전체 동기화에, 지난번 뒤로 바뀐 글만 읽는 변경분 동기화를 더하고 일정을 둘로 둔다 | accepted | 2026-12-23 |
| [0044](0044-tables-keep-merged-cells-and-their-chunk-text-is-chosen-per-knowledge-base.md) | 표는 합쳐진 칸의 정보를 남겨 두고, 조각의 글 모양은 지식베이스마다 고른다 | accepted | 2026-12-24 |
| [0045](0045-audit-records-are-written-with-the-change-they-describe-and-only-the-system-admin-reads-them.md) | 요청으로 바뀐 일과 거부된 요청과 가져간 파일을 감사 기록에 변경과 함께 저장하고, 시스템 관리자만 보며, 기본 3년을 둔다 | accepted | 2026-12-24 |
| [0046](0046-search-runs-on-qdrant-and-the-chunk-table-stays-the-source.md) | 검색은 Qdrant에서 찾고, 조각은 지금처럼 PostgreSQL에 두며, Qdrant에는 언제든 다시 채울 수 있는 사본만 둔다 | accepted | 2026-12-24 |
| [0047](0047-data-queries-open-on-a-second-mcp-address-with-query-only-tokens-and-query-connections.md) | 데이터 조회를 범위에 넣고, 조회 주소와 조회 전용 토큰과 조회용 연결로 미리 적어 둔 조회를 연다 | accepted | 2026-12-24 |
| [0048](0048-model-written-queries-run-on-postgresql-as-one-read-only-cursor-and-the-requester-is-told-by-a-session-setting.md) | 모델이 쓴 조회문은 PostgreSQL에서 읽기 전용 커서 한 문장으로 실행하고, 요청자는 세션 설정값으로 알린다 | accepted | 2026-12-24 |
| [0049](0049-in-house-system-lookup-ships-as-a-standalone-example-server-over-a-fake-hr-system.md) | 사내 시스템 조회는 가짜 인사 시스템을 조회하는 혼자 도는 본보기 서버와 그것을 본떠 만드는 안내로 낸다 | accepted | 2026-12-24 |
