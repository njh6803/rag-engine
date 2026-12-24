# 05: 데이터베이스의 주소와 계정을 연결로 등록하고 비밀번호를 암호화한다

**What to build:** 시스템 관리자가 데이터베이스의 주소, 계정, 비밀번호를 연결(접속 정보를 이름 붙여 등록해 둔 것) 하나로 등록하고 다시 본다(스토리 1). 저장한 비밀번호는 열쇠(`.env`에 두는 32바이트 값)로 암호화되고, 응답 어디에도 다시 나오지 않는다(스토리 4). 설치 담당자는 명령 하나로 열쇠를 만들어 `.env`에 적고(스토리 10), 열쇠를 넣지 않은 설치도 전처럼 뜬다(스토리 11). 이 티켓은 관리 API로만 연다. 화면은 16과 17이, 고치기와 지우기는 06이, 붙어 보는 일은 07이 짓는다.

**Blocked by:** 01(커넥터가 목록의 항목에 파일 이름을 따로 적는다)

**Status:** ready-for-agent

- [ ] 마이그레이션 하나로 `connections` 표와, 원천이 연결을 가리키는 칸(외래 키)을 더한다(명세 "데이터 모델과 마이그레이션"). 종류의 검사 제약은 처음부터 여덟을 담고, ODBC의 세 칸도 표에 둔다. 있던 행은 고치지 않는다. 이 기능에서 마이그레이션을 싣는 티켓은 이것 하나다(선례 `tests/adapters/test_migrations.py`, `tests/adapters/test_migration_heads.py`).
- [ ] 관리 API `GET /connections`, `POST /connections`, `GET /connections/{name}`을 연다(명세 "관리 API"). 받는 종류는 `postgresql` 하나이고, 아직 열지 않은 종류는 422 `validation_error`이며 계약 파일(`openapi.json`)에도 없다.
- [ ] 이름의 규칙은 원천의 이름과 같고, 시간대는 IANA 이름만 받으며, 필수 칸이 빠지면 거절한다. 같은 이름은 409 `connection_name_taken`, 없는 이름은 404 `connection_not_found`다.
- [ ] 응답에는 명세가 적은 칸(상태, 마지막으로 시험한 시각, 쓰는 원천)이 있고 비밀번호와 암호문이 없다. 상태는 지금 `untested`와 `password_unreadable`만 나온다. 쓰는 원천을 읽는 조회는 원천의 행을 직접 넣은 저장소 시험으로 본다(선례 `tests/adapters/test_catalog_sources.py`). 진짜 SQL 원천으로 보는 일은 09가 한다.
- [ ] 비밀번호를 AES-256-GCM으로 잠그는 포트와 구현을 둔다. 암호문의 모양은 명세 "비밀번호와 열쇠"대로다. 단위 시험이 넷을 본다: 다른 연결의 행으로 옮긴 암호문은 풀리지 않는다, 바뀐 암호문은 풀리지 않는다, 지문이 다른 열쇠를 고르지 않는다, 앞 열쇠로 잠근 것도 풀린다.
- [ ] 설정 `RAG_CONNECTION_KEY`와 `RAG_CONNECTION_KEY_PREVIOUS`를 `.env`와 비밀 파일에서 읽는다. 빈 글자는 적지 않은 것으로 읽는다. 진단 묶음의 설정 분류에서 둘은 값을 싣지 않는 비밀이다(`tests/adapters/test_diag_settings.py`의 수를 함께 고친다).
- [ ] 설정 `RAG_SQL_STATEMENT_TIMEOUT_SECONDS`(SQL 문 하나의 제한 시간, 처음 값 300)를 더한다. 진단 묶음의 설정 분류에서는 값을 싣는다. 이 티켓에서는 아래의 시동 검사만 이 값을 쓰고, 07부터 SQL 문에 걸린다.
- [ ] 열쇠를 적은 설치에서 SQL 문의 제한이 `RAG_SOURCE_READ_TIMEOUT_SECONDS`와 같거나 길면 `serve`와 `worker`가 뜨지 않고, 표준 오류에 두 설정의 이름이 보인다. 열쇠의 모양이 틀린 설치도 검사한다. 열쇠를 적지 않은 설치와 `migrate` 같은 관리 명령은 막히지 않는다(장면 "시동 검사", 명세 "설정"). 열쇠를 처음 적을 수 있게 되는 이 티켓이 검사까지 함께 들여야, 이미 열쇠를 적은 설치가 뒤의 업그레이드에서 뜨지 않게 되는 일이 없다.
- [ ] 열쇠의 상태(`missing`, `ok`, `malformed`)와 시간대의 처음 값(일정이 쓰는 설정)을 목록 응답에 싣는다. 열쇠가 없거나 모양이 틀리면 만들기를 409 `connection_key_unavailable`로 거절한다. 모양이 틀려도 서버와 작업자는 뜨고, 열쇠의 글자가 없는 경고 한 줄만 로그에 남는지 시험한다.
- [ ] 관리 명령 `rag-engine connection-key`가 새 열쇠를 한 줄로 찍고 어디에도 저장하지 않는다. 찍은 값을 그대로 적으면 상태가 `ok`인지 시험한다.
- [ ] 로그인 권한 `manage_connections`를 시스템 관리자 전용으로 더한다. 관리자 계정과 인증 토큰으로는 403인지 시험한다(선례 `tests/server/test_permission_table.py`).
- [ ] 연결의 표, 관리 API의 모든 응답, 로그에 시험용 비밀번호의 글자가 없는지 시험한다(장면 "비밀번호"). 연결을 만든 일은 이름, 종류, 결과 코드만 든 로그 한 줄로 남는다. 감사 기록 기능(`.scratch/change-log/plan.md`)이 먼저 지어져 있으면 이 티켓이 그 일을 감사 기록에도 넣는다(ADR 0045).
- [ ] 새 오류 코드의 화면 글(`web/apps/admin/api/failure/messages.ts`), 코드의 수를 적은 자리, 계약 파일과 만든 API 코드, 오퍼레이션 수(`tests/server/test_openapi_contract.py`의 `OPERATION_COUNT`. 병합할 때의 dev에 셋을 더한다)를 함께 고친다.
- [ ] `cryptography`를 의존성으로 들이고 `pyproject.toml`의 forbidden 계약에 더하며, `CLAUDE.md`가 두 번 적은 서드파티의 수를 함께 고친다.
- [ ] `.env.example`에 열쇠 둘과 SQL 문의 제한을 적는다. `deploy/standalone/compose.yaml`은 고치지 않는다. 서버와 작업자가 `.env`를 통째로 받는다(읽은 커밋 `f79405fc`). 설치 안내(`deploy/standalone/README.md`)에 읽기 한도를 300초 이하로 낮춘 설치가 열쇠를 넣기 전에 할 일, 열쇠 만들기(처음 설치와 업그레이드), `.env`를 백업과 따로 보관하기, 다른 기계로 옮길 때 열쇠를 함께 옮기기(스토리 14)를 적는다. `docs/constitution/tech.md`의 설정, 관리 명령, 의존성 칸도 고친다.
- [ ] 용어집(`GLOSSARY.md`)에 "열쇠"를 `domain-modeling`으로 더한다. "연결"은 이미 있다.
- [ ] 마이그레이션이 있으므로 새 업그레이드 원고(`docs/release-notes/upgrade/` 아래)를 싣고 PR 제목에 느낌표를 붙인다. 데이터베이스 원천을 쓰지 않는 설치는 열쇠를 넣지 않아도 된다고 적는다.
- [ ] 저장소 `README.md`의 트리에 이 티켓이 더한 파일을 적는다.
- [ ] 검사 넷(테스트, 린트·서식, 타입 검사, 경계)과 웹 검사(`pnpm -C web verify`)가 초록이다.
