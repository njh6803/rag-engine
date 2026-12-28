# query-server 프로브

데이터 조회의 설계 인터뷰(2026-12-24)가 근거로 쓰려고 돌린 스크립트와 그 출력이다. 파일마다 `<이름>.py`와 그 표준 출력을 그대로 받은 `<이름>.out.txt`가 짝이다. 결과는 출력의 `[시나리오 이름] 결과: …` 줄에 있고, 데이터베이스가 낸 오류는 SQLSTATE와 문구를 그대로 찍었다. `cursor_only`와 `requester_table`과 `server_views`는 출력 끝의 `== 모음 ==`에 시도한 꼴 가운데 뚫린 것을 한 줄씩 모았다(없으면 `없다`).

데이터베이스 프로브 아홉은 클라우드 세션의 리눅스 컨테이너 안에서 Docker로 `pgvector/pgvector:0.8.7-pg18-trixie` 이미지를 띄워 쟀다. 실제 서버에서 잰 것이 아니고, 프로브가 지은 작은 표로 쟀다. 묻는 사람을 다루는 여섯 가운데 다섯은 `leave`(alice의 줄 둘과 bob의 줄 셋)를, `column_privilege`는 `staff`를, `limits`는 `generate_series`가 내는 줄을, `server_views`는 `app.staff`(직원 셋)와 `app.schedule`(일정 일곱 행)을 쓴다. `set_config_revoke`는 표를 짓지 않고 역할과 권한만 본다. 이 근거를 드는 ADR이나 명세가 생기면 아래 표의 셋째 칸에 그 번호를 적는다.

표의 마지막 열 줄은 명세(`.scratch/query-server/spec.md`)를 쓰면서 2026-12-28에 더한 것이다. `row_limit`, `network_cut`, `network_cut_between`, `limits_that_miss`, `accounts`, `query_values`, `error_texts`는 클라우드 세션의 리눅스 컨테이너 안에서 조회를 받는 데이터베이스 다섯(PostgreSQL, MariaDB, MySQL, SQL Server, Oracle)을 Docker로 함께 띄워 쟀다. `sqlserver_limit`은 그 가운데 SQL Server만 쓴다. 여덟 프로브는 접속을 짓는 도우미 `lab.py`를 함께 쓴다. 도우미는 제한 시간과 읽기 전용 설정을 db-source 명세가 정한 그대로 건다. 데이터베이스와 프로브가 같은 기계에 있었으므로 시간은 방법끼리 견주는 데만 쓴다. 출력의 줄은 `[데이터베이스] 항목. …` 모양이고, 항목의 글자(a, b, c…)는 그 프로브의 독스트링이 푼다.

| 프로브 | 무엇을 재는지 | 어디가 근거로 드는지 | 다시 돌 때 필요한 것 | 잰 버전 |
|---|---|---|---|---|
| `requester_setting.py` | 요청자를 세션 설정(`SET LOCAL app.requester`)으로 알리고 모델이 쓴 조회문 하나를 그대로 실행할 때, 그 조회문이 설정을 바꿔 남의 줄을 읽는지. 한 문장 안의 `set_config` 꼴, 여러 문장을 한 번에 싣기, 읽기 전용 트랜잭션, `set_config` 실행 권한을 거둔 뒤에 남는 길, 연결을 다시 쓸 때 세션에 남는 것 | ADR 0048, 설계 일지 `docs/journal/2026-12-24-1245-query-server-design.md` | 버려도 되는 PostgreSQL과 그 슈퍼유저 주소 `QS_PROBE_ADMIN_URL` | PostgreSQL 18.7, psycopg 3.3.8(출력 1~2행) |
| `requester_role.py` | 요청자를 역할(`SET LOCAL ROLE alice`, 정책은 `emp = current_user`)로 알릴 때 모델 조회문이 역할을 바꿔 남의 줄을 읽는지. `set_config('role', …)`, `RESET ROLE`, `SET ROLE`, 여러 문장, `set_config`를 거둔 뒤, 연결을 다시 쓸 때 | ADR 0048, 설계 일지 `docs/journal/2026-12-24-1245-query-server-design.md` | 위와 같다. 역할 `alice`, `bob`을 만들었다 지우므로 같은 이름의 역할이 있는 서버에서는 돌리지 않는다 | PostgreSQL 18.7, psycopg 3.3.8(출력 1~2행) |
| `security_definer.py` | 새로 만든 함수를 조회 역할이 바로 부를 수 있는지와 `ALTER DEFAULT PRIVILEGES`의 세 꼴, 소유자 권한 함수(SECURITY DEFINER)가 쓰기를 하거나 행 수준 보안을 건너뛰는지, 모델 조회문이 읽기 전용 트랜잭션을 스스로 풀 수 있는지 | ADR 0048, 설계 일지 `docs/journal/2026-12-24-1245-query-server-design.md` | `QS_PROBE_ADMIN_URL` | PostgreSQL 18.7, psycopg 3.3.8(출력 1~2행) |
| `column_privilege.py` | 칸 단위 SELECT 권한만 준 조회 역할이 조회문 열셋에서 무엇을 읽는지, 열지 않은 칸의 값이나 이름이 결과와 오류 문구에 나오는지 | ADR 0048, 설계 일지 `docs/journal/2026-12-24-1245-query-server-design.md` | `QS_PROBE_ADMIN_URL` | PostgreSQL 18.7, psycopg 3.3.8(출력 1~2행) |
| `limits.py` | 실행 시간 상한(`statement_timeout`)을 모델 조회문이 푸는지, 역할의 기본값으로 건 상한이 언제 걸리는지, 큰 결과에서 1001줄만 읽고 끊을 때 받는 방법마다의 시간과 최대 메모리, 서버 쪽 커서가 받아 주는 문장의 종류 | ADR 0048, 설계 일지 `docs/journal/2026-12-24-1245-query-server-design.md` | `QS_PROBE_ADMIN_URL`. `QS_PROBE_FULL=1`을 주면 기본 커서로 1억 줄을 받는 회차도 돈다. 그 회차의 최대 메모리가 3914860 KB였으니(출력의 `N=100,000,000` 첫 줄) 메모리 4GB쯤의 여유가 있어야 한다. 주지 않으면 그 회차를 건너뛰고 건너뛰었다고 찍는다. 커밋한 출력은 `QS_PROBE_FULL=1`로 돈 것이다. 최대 메모리는 리눅스에서만 잰다 | PostgreSQL 18.7, psycopg 3.3.8(출력 1~2행) |
| `cursor_only.py` | 방식 A를 끝까지 건 구성. 새 연결, `BEGIN READ ONLY`, 실행 시간 상한, `SET LOCAL app.requester` 뒤 모델 조회문을 psycopg 3의 서버 쪽 커서로만 실행해 101줄까지 읽고 `ROLLBACK`한다. alice의 호출에서 공격 꼴 예순일곱 개가 bob의 줄을 읽는지, 쓰기를 남기는지, 다른 세션을 건드리는지를 잰다. 예순일곱 개를 모두 돌린 상태는 가, 가3, 나이고, 가2는 소유자 권한 함수 꼴 둘만, 다는 한 문장 안의 `set_config` 꼴 여덟만 돌린다. 가 `set_config` 실행 권한만 거둠, 가2 소유자 권한 함수의 소유자에게만 다시 줌, 가3 로그인 역할을 따로 두고 조회 역할로 내려감, 나 아무것도 거두지 않음, 다 정책을 `(SELECT current_setting(…))` 꼴로, 라 앞 호출이 남긴 것, 마 참고로 읽고 쓰는 트랜잭션으로 열었을 때 | ADR 0048, 설계 일지 `docs/journal/2026-12-24-1245-query-server-design.md` | `QS_PROBE_ADMIN_URL` | PostgreSQL 18.7, psycopg 3.3.8(출력 1~2행) |
| `requester_table.py` | 방식 B를 끝까지 건 구성. 요청자를 설정값이 아니라 도우미 표 `qctx.who`의 줄로 알린다. 로그인 역할 `q_login`으로 `BEGIN`, `INSERT INTO qctx.who`, `SET TRANSACTION READ ONLY`, `SET LOCAL ROLE q_reader`, 실행 시간 상한 뒤 서버 쪽 커서로 실행하고 `ROLLBACK`한다. 각 단계가 되는지, 같은 공격 꼴에 역할을 되돌리는 꼴과 `qctx.who`에 쓰는 꼴을 더한 여든네 개를 잰다. 정책을 함수 `qctx.requester()`로 감싼 꼴, 두 호출이 동시에 돌 때, 참고로 읽기 전용 단계를 빼먹었을 때와 `COMMIT`으로 끝냈을 때, 줄을 넣고 되돌리기를 2000번 한 뒤 표의 크기 | ADR 0048, 설계 일지 `docs/journal/2026-12-24-1245-query-server-design.md` | `QS_PROBE_ADMIN_URL`. 마지막 절(표의 크기)은 도는 사이 자동 청소가 끼면 값이 달라질 수 있다 | PostgreSQL 18.7, psycopg 3.3.8(출력 1~2행) |
| `server_views.py` | 사람마다 보이는 행을 가르는 규칙(본인의 행이거나 내가 팀장인 직원의 행)을 표의 정책 말고 다른 자리에 둔 구성들. C1 서버가 호출마다 임시 뷰를 만들고 조회 역할로 내려간다(C1a `set_config` 실행 권한 그대로, C1b 거둠, C1b참고 `security_barrier` 없이). C2 소유자 권한 함수가 임시 뷰를 만들고 역할은 바꾸지 않는다(C2참고 읽기 전용 단계를 뺌). D 관리자가 미리 만든 `security_barrier` 뷰가 설정값을 읽고 표에는 정책을 걸지 않는다. E 표의 정책이 다른 표를 찾아본다. 구성마다 세 사람의 호출이 내는 행, `cursor_only.py`의 공격 꼴 예순일곱 개에 원래 표 직접 읽기와 역할 되돌리기와 뷰의 조건보다 먼저 돌게 하려는 꼴과 통계·카탈로그 엿보기를 더한 여든여덟 개(C1a와 C1b는 아흔두 개, C2는 아흔여덟 개), 호출 200번의 시간과 카탈로그 크기, 임시 객체 권한을 거뒀을 때와 접속 계정의 기본이 읽기 전용일 때 임시 뷰가 만들어지는지, 정책을 건 뒤 그 표를 쓰는 다른 역할과 표의 소유자가 읽는 행 수, 뷰만 둔 뒤 다른 역할이 읽는 행 수 | ADR 0048, 설계 일지 `docs/journal/2026-12-24-1245-query-server-design.md` | `QS_PROBE_ADMIN_URL`. 시간과 카탈로그 크기는 돌릴 때마다 달라진다. 읽기 전용은 계정 설정으로 흉내 낸 것이고 실제 복제본이 아니다 | PostgreSQL 18.7, psycopg 3.3.8(출력 1~2행) |
| `set_config_revoke.py` | `set_config`의 실행 권한을 거두는 명령을 슈퍼유저가 아닌 데이터베이스 소유자가 쳤을 때와 슈퍼유저가 쳤을 때, 거둔 뒤 다른 프로그램의 계정에 권한을 다시 주는 일을 누가 할 수 있는지. 서버가 그 권한이 조회 역할에 남았는지 묻는 조회(`has_function_privilege`)를 접속 계정이 읽기 전용 트랜잭션에서 할 수 있는지, 그 답이 실제 실행과 같은지, 조회 역할이 속한 역할에 준 권한과 소유자 권한 함수를 거치는 길이 답에 잡히는지, 없는 역할 이름으로 물을 때, 한 접속에서 1000번 물을 때 걸린 시간 | ADR 0048 "요청자를 지키는 조건"과 "조건이 갖춰지지 않은 연결", 같은 설계 일지의 "반영 (셋째 셀프 리뷰)" | `QS_PROBE_ADMIN_URL`. 걸린 시간은 돌 때마다 다르다. 관리형 PostgreSQL 서비스의 계정은 재지 않는다 | PostgreSQL 18.7, psycopg 3.3.8(출력 1~2행) |
| `two_mcp_mounts.py` | 한 FastAPI 앱에 MCP 서버 인스턴스 둘을 서로 다른 경로에 붙이는 배치 셋이 서는지, 주소마다 도구 목록이 갈리는지 | ADR 0047 "조회 주소", 같은 설계 일지의 선택지 설명 | 데이터베이스와 바깥 네트워크 없이 돈다. 환경 변수도 없다 | mcp 2.3.0, fastapi 0.162.2, starlette 1.10.0, uvicorn 0.54.0, httpx2 2.16.0(출력 1행) |
| `row_limit.py` | 행 수 상한 100, 제한 시간 2초로 조회를 실행할 때. a 1억 행짜리 SELECT에서 101행만 받고 접속을 버리는 시간과 최대 메모리(끊어 받는 설정이 있을 때와 없을 때), b 행이 느리게 나오는 SELECT가 제한 시간에 무엇으로 끝나는지(101행을 한 번에 달라고 할 때와 10행씩 받으며 시계를 볼 때), c 칸 하나가 100만 글자일 때의 최대 메모리(한 번에, 10행씩), d 받다 만 결과 객체를 접속보다 먼저 놓을 때 걸리는 시간, e 앞의 행은 빨리 오고 뒤의 행이 느린 SELECT를 나눠 받을 때 제한 시간이 호출 전체에 걸리는지(처음 한 번만 걸 때와, 묶음마다 남은 시간으로 다시 걸 때) | 명세 "조회 한 번을 실행하는 순서", "상한" | `QS_LAB_PASSWORD`와 아래 컨테이너 다섯. 최대 메모리는 리눅스에서만 잰다 | PostgreSQL 18.7, MariaDB 12.3.4, MySQL 9.7.4, SQL Server 2022 16.0.4335.5, Oracle AI Database 26ai Free 23.26.4.0.0, sqlalchemy 2.1.8, psycopg 3.3.8, PyMySQL 1.2.4, pymssql 2.4.8, oracledb 26.2.0(출력 1행과 `==` 줄) |
| `network_cut.py` | 조회가 도는 중에 데이터베이스와의 망이 끊겨 답도 거절도 오지 않을 때, 드라이버의 호출이 몇 초 뒤에 무엇으로 돌아오는지. PostgreSQL은 드라이버의 처음 설정 그대로일 때와, 답이 없는 상대를 찾는 확인 신호(TCP keepalive)를 켤 때를 견준다 | 명세 "조회 한 번을 실행하는 순서" | `QS_LAB_PASSWORD`와 아래 컨테이너 다섯. 이 기계의 방화벽 규칙을 넣었다 지우므로 리눅스의 root와 `iptables`가 있어야 한다. 1초 뒤에 끊고 90초까지 기다려 모두 3분쯤 걸린다 | PostgreSQL 18.7, MariaDB 12.3.4, MySQL 9.7.4, SQL Server 2022 16.0.4335.5, Oracle AI Database 26ai Free 23.26.4.0.0, sqlalchemy 2.1.8, psycopg 3.3.8, PyMySQL 1.2.4, pymssql 2.4.8, oracledb 26.2.0(출력 1행과 `==` 줄) |
| `network_cut_between.py` | 행을 나눠 받는 사이에 망이 끊긴 뒤 다음 묶음을 달라는 호출이 몇 초 뒤에 무엇으로 돌아오는지. 돌아오는 시간이 제한을 따라 어떻게 달라지는지 보려고, SQL 문의 답을 기다리기만 하는 때도 제한 10초로 함께 잰다. PostgreSQL은 확인 신호(TCP keepalive)만 켤 때와, 보낸 것을 받았다는 답을 기다리는 시간(`tcp_user_timeout`)을 함께 걸 때를 견준다 | 명세 "조회 한 번을 실행하는 순서", `.scratch/db-source/plan.md` | `QS_LAB_PASSWORD`와 아래 컨테이너 다섯. `network_cut.py`처럼 리눅스의 root와 `iptables`가 있어야 한다. 다섯을 나란히 재고 90초까지 기다려 1분 40초쯤 걸린다 | PostgreSQL 18.7, MariaDB 12.3.4, MySQL 9.7.4, SQL Server 2022 16.0.4335.5, Oracle AI Database 26ai Free 23.26.4.0.0, sqlalchemy 2.1.8, psycopg 3.3.8, PyMySQL 1.2.4, pymssql 2.4.8, oracledb 26.2.0(출력 1행과 `==` 줄) |
| `limits_that_miss.py` | 조회에 건 시간 제한이 듣지 않을 수 있는 때 셋. SQL 문의 제한을 0으로 걸면 바로 끊기는지 제한이 사라지는지, SQL 문이 도는 동안 데이터베이스의 프로그램만 멈추면(기계와 망은 살아 있다) 호출이 몇 초 뒤에 돌아오는지, 이미 멈춘 데이터베이스에 접속하면 몇 초 뒤에 돌아오는지. 멈춘 지 90초가 지나도 돌아오지 않으면 데이터베이스를 다시 돌리고 30초를 더 보아, 다시 돌리면 돌아오는지도 본다 | 명세 "조회 한 번을 실행하는 순서", "상한", "Testing Decisions" | `QS_LAB_PASSWORD`와 아래 컨테이너 다섯. 컨테이너를 `docker pause`로 멈췄다가 다시 돌리므로 이름이 아래 명령의 것과 같아야 한다. 90초까지 기다려 모두 1분 40초쯤 걸린다 | PostgreSQL 18.7, MariaDB 12.3.4, MySQL 9.7.4, SQL Server 2022 16.0.4335.5, Oracle AI Database 26ai Free 23.26.4.0.0, sqlalchemy 2.1.8, psycopg 3.3.8, PyMySQL 1.2.4, pymssql 2.4.8, oracledb 26.2.0(출력 1행과 `==` 줄) |
| `accounts.py` | a 화면이 안내하는 읽기 권한만 있는 계정의 SQL 문이 그대로 되는지, b 접속한 계정이 스스로 물어 관리 계정인지와 행을 가리는 규칙을 건너뛰는지를 알 수 있는지, c 그 계정이 규칙을 건 표에서 실제로 몇 행을 읽는지(표를 바로, 뷰를 거쳐), d 안내대로 만든 계정에 막히는 일과 되는 일, e 권한이 가장 큰 계정으로 조회의 길에 쓰는 문장을 넣으면 고친 것이 남는지 | 명세 "조회용 연결", "계정의 권한을 묻는 방법", "설치 안내에 적을 것" | 위와 같다. 역할과 계정 `rag_*`, 역할 `qs_admin_role`을 만들었다 지운다 | PostgreSQL 18.7, MariaDB 12.3.4, MySQL 9.7.4, SQL Server 2022 16.0.4335.5, Oracle AI Database 26ai Free 23.26.4.0.0, sqlalchemy 2.1.8, psycopg 3.3.8, PyMySQL 1.2.4, pymssql 2.4.8, oracledb 26.2.0(출력 1행과 `==` 줄) |
| `query_values.py` | a SQL 문에서 `:이름`을 찾는 규칙(따옴표, 주석, `::`을 건너뛴다)과 그 결과의 실행, b 받는 값 다섯 종류를 드라이버의 값으로 넘기기, c 요청자의 식별자를 글자로 넘겨 글자·정수·고정 길이 칼럼과 견주기, d 돌아온 값의 파이썬 형과 JSON으로 바꾼 값, e 끝의 세미콜론, f 예약어를 받는 값의 이름으로 쓰기 | 명세 "받는 값", "결과의 모양", "설치 안내에 적을 것" | 위와 같다 | PostgreSQL 18.7, MariaDB 12.3.4, MySQL 9.7.4, SQL Server 2022 16.0.4335.5, Oracle AI Database 26ai Free 23.26.4.0.0, sqlalchemy 2.1.8, psycopg 3.3.8, PyMySQL 1.2.4, pymssql 2.4.8, oracledb 26.2.0(출력 1행과 `==` 줄) |
| `error_texts.py` | 조회의 SQL 문이 실패할 때 데이터베이스가 주는 오류 글에 무엇이 섞여 오는지. a 글자 칼럼을 수로 바꿔 견주는 SQL 문의 오류 글에 찾지 않은 다른 행의 값이 있는지, b 정수 칼럼과 견준 요청자의 식별자가 있는지, c 낱말을 틀리게 적은 SQL 문의 오류 글에 표의 이름이 있는지 | 명세 "도구의 오류", ADR 0047의 이력 | `QS_LAB_PASSWORD`와 아래 컨테이너 다섯. 모두 10초가 걸리지 않는다 | PostgreSQL 18.7, MariaDB 12.3.4, MySQL 9.7.4, SQL Server 2022 16.0.4335.5, Oracle AI Database 26ai Free 23.26.4.0.0, sqlalchemy 2.1.8, psycopg 3.3.8, PyMySQL 1.2.4, pymssql 2.4.8, oracledb 26.2.0(출력 1행과 `==` 줄) |
| `sqlserver_limit.py` | SQL Server 드라이버의 시간 제한을 접속한 뒤에 그 접속만 바꿀 수 있는지, 행을 열 개씩 받을 때와 하나씩 받을 때 호출 전체가 제한을 얼마나 넘기는지. 행을 받기 전마다 남은 시간으로 다시 거는 것과 시계만 보는 것을 견준다 | 명세 "조회 한 번을 실행하는 순서" | `QS_LAB_PASSWORD`와 아래 컨테이너 가운데 `qs-mssql` 하나. 모두 1분쯤 걸린다 | SQL Server 2022 16.0.4335.5, sqlalchemy 2.1.8, pymssql 2.4.8(출력 1행과 `==` 줄) |
| `dynamic_tools.py` | 저수준 `Server`로 도구 목록을 부를 때마다 지으면 토큰마다 다른 목록이 보이는지, 서버를 다시 켜지 않고 더한 조회가 다음 목록에 나오는지, 틀린 값과 토큰 밖의 이름이 무엇이 되는지, 도구를 부를 때 목록 처리기가 몇 번 더 도는지, 요청의 `_meta`에 실은 요청자가 도구를 부르는 처리기까지 그대로 오는지. 클라이언트가 2026-07-28 형식으로 붙을 때와 그 전 형식으로 붙을 때를 모두 본다 | 명세 "조회 주소", "도구 목록", "받는 값", "요청자" | 데이터베이스와 바깥 네트워크 없이 돈다. 환경 변수도 없다 | mcp 2.3.0, fastapi 0.162.2, starlette 1.10.0, uvicorn 0.54.0, httpx2 2.16.0, pydantic 2.14.3(출력 1행) |
| `sdk_edges.py` | 저수준 `Server`에서 명세가 기대는 SDK의 동작 셋. a 목록을 짓는 함수나 도구를 처리하는 함수가 예외를 밖으로 내보내면 클라이언트가 무엇을 받고 SDK가 로그에 무엇을 적는지, b 오래 걸리는 도구를 부른 클라이언트가 먼저 끊으면 그 함수가 언제 끝나는지, c 답을 기다리는 동안 무엇이 언제 오는지. b와 c는 답을 이어 보내는 설정과 JSON 하나로 한 번에 답하는 설정을 모두 본다. 클라이언트의 형식 둘을 모두 본다 | 명세 "도구 목록", "기록과 로그와 진단 묶음", "조회 한 번을 실행하는 순서", "설치 안내에 적을 것" | 데이터베이스와 바깥 네트워크 없이 돈다. 환경 변수도 없다. 모두 40초쯤 걸린다 | mcp 2.3.0, starlette 1.10.0, uvicorn 0.54.0, httpx2 2.16.0, anyio 4.16.0(출력 1행) |

## 다시 도는 법

저장소 루트에서 친다. 데이터베이스 프로브는 슈퍼유저로 붙어 데이터베이스 `qs_probe_<이름>`과 역할(`qs_owner`, `qs_reader`, `qs_server`, `qs_login`, `q_login`, `q_reader`, `q_reader2`, `q_owner`, `app_owner`, `other_app`, `qs_dbowner`, `qs_group`, `alice`, `bob` 가운데 그 프로브가 쓰는 것)을 지우고 새로 만들고, 끝나면 다시 지운다. `set_config_revoke.py`는 역할과 데이터베이스를 만드는 도중에 실패하면 만든 것이 남고, 다음 실행이 시작할 때 지운다. `set_config`의 실행 권한과 임시 객체를 만드는 권한을 거두는 일도 그 데이터베이스 안에서만 한다. 그래서 버려도 되는 PostgreSQL에만 주소를 준다.

```
docker run -d --name qs-probe-pg18 -e POSTGRES_PASSWORD=<버릴 비밀번호> \
    -p 127.0.0.1:55418:5432 --tmpfs /var/lib/postgresql pgvector/pgvector:0.8.7-pg18-trixie

QS_PROBE_ADMIN_URL=postgresql://postgres:<버릴 비밀번호>@127.0.0.1:55418/postgres \
    uv run python .scratch/query-server/probes/<이름>.py \
    > .scratch/query-server/probes/<이름>.out.txt

docker rm -f qs-probe-pg18
```

- `QS_PROBE_ADMIN_URL`: 데이터베이스 프로브 아홉이 모두 읽는다. 없으면 종료 코드 2로 끝난다.
- `QS_PROBE_FULL=1`: `limits.py`만 읽는다. 위 표의 `limits.py` 줄에 적었다.
- `two_mcp_mounts.py`는 `uv run python .scratch/query-server/probes/two_mcp_mounts.py > .scratch/query-server/probes/two_mcp_mounts.out.txt`로 돈다.
- `dynamic_tools.py`와 `sdk_edges.py`도 `two_mcp_mounts.py`와 같은 방법으로 돈다.
- 저장소의 타입 검사와 타입 우회 검사는 `.scratch` 아래를 보지 않는다(`pyproject.toml`의 pyright `include`가 `src`, `tests`, `tools`다). 데이터베이스 프로브를 고친 뒤에는 `uv run ruff check .scratch/query-server/probes`와 `uv run pyright .scratch/query-server/probes/<이름>.py`를 손으로 친다.

### 데이터베이스 다섯을 띄우는 프로브

`row_limit.py`, `network_cut.py`, `network_cut_between.py`, `limits_that_miss.py`, `accounts.py`, `query_values.py`, `error_texts.py`는 다섯을 함께 띄운 뒤 돌린다. `sqlserver_limit.py`는 `qs-mssql` 하나만 있으면 돈다. 비밀번호 하나를 다섯이 함께 쓰고, SQL Server의 규칙 때문에 대문자, 소문자, 숫자를 섞어 여덟 글자가 넘게 짓는다. SQL Server의 이미지는 Microsoft의 사용 계약에 동의해야 뜬다(`ACCEPT_EULA=Y`). 사용자가 2026-12-27에 이 명세의 측정에만 쓰는 데 동의했고, 컨테이너는 측정이 끝나고 지웠다. 다른 기계에서 다시 돌리려면 그 기계에서 쓸 동의를 따로 받는다.

```
docker run -d --name qs-pg -e POSTGRES_PASSWORD=<버릴 비밀번호> -p 127.0.0.1:55418:5432 pgvector/pgvector:0.8.7-pg18-trixie
docker run -d --name qs-maria -e MARIADB_ROOT_PASSWORD=<버릴 비밀번호> -p 127.0.0.1:55406:3306 mariadb:lts
docker run -d --name qs-mysql -e MYSQL_ROOT_PASSWORD=<버릴 비밀번호> -p 127.0.0.1:55407:3306 mysql:lts
docker run -d --name qs-mssql -e ACCEPT_EULA=Y -e MSSQL_SA_PASSWORD=<버릴 비밀번호> -e MSSQL_MEMORY_LIMIT_MB=2048 -p 127.0.0.1:55433:1433 mcr.microsoft.com/mssql/server:2022-latest
docker run -d --name qs-oracle -e ORACLE_PASSWORD=<버릴 비밀번호> -p 127.0.0.1:55421:1521 gvenzl/oracle-free:slim

QS_LAB_PASSWORD=<버릴 비밀번호> uv run --with PyMySQL==1.2.4 --with pymssql==2.4.8 --with oracledb==26.2.0 \
    python -W ignore .scratch/query-server/probes/<이름>.py \
    > .scratch/query-server/probes/<이름>.out.txt

docker rm -f qs-pg qs-maria qs-mysql qs-mssql qs-oracle
```

- 프로브 뒤에 `postgresql`, `mariadb`, `mysql`, `sqlserver`, `oracle` 가운데 하나나 여럿을 적으면 그것만 돈다. 커밋한 출력은 적지 않고 다섯을 모두 돈 것이다. `sqlserver_limit.py`는 이렇게 고르지 않는다.
- 컨테이너가 뜬 뒤 데이터베이스가 접속을 받기까지 기다린다. Oracle이 가장 늦다.
- `network_cut.py`와 `network_cut_between.py`와 `limits_that_miss.py`는 표도 계정도 짓지 않는다. 나머지는 데이터베이스 `qs_probe`를 지우고 새로 만들고 끝나면 다시 지운다. `accounts.py`는 계정 `rag_*`도 그렇게 한다. 여덟 가운데 둘 이상을 동시에 돌리지 않는다.
- 이미지의 다이제스트는 pgvector `sha256:ab49524d18df7200b74ac9a475e1db6297fc1eb57da4c214c63d10ecc4b754fa`, mariadb `sha256:b34e1f2b9d369e43e98f3345357ad009bbbe05ccba97c83f1ee616b6f614d021`, mysql `sha256:5f4a2cb7e07ec00c119d129fea05b4f6013017ff1967eec9754c33dbb076be96`, mssql/server `sha256:aa8b3d8c1fcfbc2613c30c9f47df4cdb83cca7d1af3793809be23d9268dc8aff`, oracle-free `sha256:48a3d9db7fa7c2a2fdbdf5fff7502c93e807349a2d625718fe61668cc3daa844`다(`docker image inspect`로 봤다).
- 타입 검사는 드라이버를 함께 깔고 친다. `uv run --with PyMySQL==1.2.4 --with pymssql==2.4.8 --with oracledb==26.2.0 pyright .scratch/query-server/probes/<이름>.py`.
