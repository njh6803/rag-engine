# 08: MySQL과 MariaDB에 연결하고 시험한다

**What to build:** 시스템 관리자가 종류로 "MySQL·MariaDB"를 골라 연결을 등록하고 연결 시험을 한다(스토리 1, 2). 서버가 붙은 뒤 어느 쪽인지 스스로 알아내 그쪽의 제한 시간을 건다. PR마다 도는 검사가 진짜 MariaDB를 띄워 시험하기 시작한다(스토리 45의 앞부분. 게시판을 수집하는 시험은 10이 더한다).

**Blocked by:** 07(PostgreSQL 연결을 저장하기 전에 시험해 본다)

**Status:** ready-for-agent

- [ ] 관리 API와 계약 파일의 종류에 `mysql`을 연다. 07의 안쪽 인터페이스에 PyMySQL 길을 더한다(명세 "MySQL과 MariaDB").
- [ ] 접속한 뒤 버전 글에 `MariaDB`가 든지로 가르고, MariaDB에는 `max_statement_time`(초), MySQL에는 `max_execution_time`(밀리초)을 건다. 읽기 전용은 `SET SESSION TRANSACTION READ ONLY`이고 건 뒤 되물어 확인한다. `read_timeout`은 SQL 문의 제한에 30초를 더한 값이다.
- [ ] 암호화 접속을 켜면 인증서를 확인하지 않는 TLS로, 끄면 `ssl_disabled`로 붙는다. 켠 채 TLS를 받지 않는 서버에 붙으면 접속하지 못한다(명세 "제한 시간과 접속"의 표).
- [ ] MariaDB에서 07의 연결 시험 장면(세 줄의 결과, 틀린 비밀번호의 글과 가리기, 쓰기 거절, 오래 도는 SQL 문 끊기)을 되풀이한다. MySQL에서 갈리는 것(제한의 이름, `caching_sha2_password`)은 21이 진짜 MySQL로 본다.
- [ ] `compose.test.yml`에 MariaDB 서비스를 더하고, 검사 러너(`tools/run_checks.py`)가 PostgreSQL과 같은 방식으로 띄우며, 손으로 치는 시험은 `RAG_TEST_MARIADB_URL`로 주소를 받는다. CI의 `python` 잡에는 서비스 컨테이너로 더한다. 이미지와 주소가 두 곳에서 같은지를 `tests/tools/test_run_checks_database.py`가 함께 본다. `CLAUDE.md`의 검증 명령 줄과 `compose.test.yml`의 머리 주석도 고친다.
- [ ] MariaDB의 원천 데이터베이스와 계정을 시험마다 따로 만들고 지우는 준비 코드를 둔다. 접속이나 도는 SQL 문을 세는 시험은 그 계정으로 붙은 것만 센다(명세 Testing Decisions. 선례 `tests/conftest.py`). PostgreSQL 쪽도 같은 모양으로 맞춘다.
- [ ] `RAG_TEST_MARIADB_URL`이 없으면 MariaDB 시험이 건너뛰지 않고 실패하며, 실패의 글이 묶음을 띄우는 명령을 알려 준다(원칙 I).
- [ ] CI의 `python` 잡이 제한 시간(25분) 안에 여유 있게 끝나는지 첫 실행의 시간을 PR 본문에 적는다.
- [ ] `pymysql`을 forbidden 계약에 더하고 `CLAUDE.md`의 서드파티 수를 고친다. 이미지에 라이선스 글이 함께 남는지와 이미지 크기를 CI의 `image` 잡 출력으로 확인해 PR 본문에 적는다(ADR 0040 Consequences).
- [ ] 설치 안내에 붙여 본 MariaDB의 버전을 적고, `docs/constitution/tech.md`의 데이터베이스와 테스트 칸을 고친다. 마이그레이션과 운영자가 손댈 것이 없으므로 PR 제목에 느낌표를 붙이지 않는다.
- [ ] 검사 넷(테스트, 린트·서식, 타입 검사, 경계)과 웹 검사(`pnpm -C web verify`)가 초록이다.
