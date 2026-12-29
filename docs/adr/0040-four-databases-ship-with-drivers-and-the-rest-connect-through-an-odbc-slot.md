---
status: accepted
date: 2026-12-23
---

# 데이터베이스 넷은 드라이버를 이미지에 넣어 바로 붙이고, 나머지는 설치처가 드라이버 파일을 넣어 ODBC로 붙인다

SQL 원천(데이터베이스에서 글을 가져오는 원천. ADR 0038)은 설치하는 곳마다 다른 데이터베이스에 붙는다. 이 ADR은 어느 데이터베이스를 설정만으로 붙이는지, 어떤 드라이버(파이썬에서 데이터베이스에 붙는 라이브러리)를 쓰는지, 나머지는 ODBC(데이터베이스마다 다른 접속 방법을 한 가지로 맞춘 규격)로 어떻게 붙이는지, 어디까지 시험하는지를 정한다. 기능 `db-source`가 짓는다(ADR 0038 "기능을 넷으로 나눈다").

설계 인터뷰의 질문과 고른 라벨, 선택지의 설명은 일지 `docs/journal/2026-12-23-1610-db-source-design.md`에 글자 그대로 있다. 이 ADR에 드는 세 질문(드라이버 범위, 시험 범위, 시험용 데이터베이스 받기)에서 사용자는 모두 이 세션의 추천을 골랐다. SQL Server의 드라이버는 합의 요약에서 확인받았다. "행"과 "보고"의 뜻은 ADR 0038의 머리에 있다. 드라이버의 버전과 라이선스는 모두 보고이고 2026-12-23에 PyPI와 저장소의 원문을 본 것이다.

## 어느 데이터베이스를 어떻게 붙이나

| 데이터베이스 | 드라이버 | 라이선스 | 누가 넣나 | 재 봤나 |
|---|---|---|---|---|
| PostgreSQL | psycopg 3 | LGPL-3.0 | 이미지에 이미 있다 | 18에서 쟀다 |
| MySQL, MariaDB | PyMySQL 1.2.4 | MIT | 이미지에 넣는다 | MariaDB 12.3에서 쟀고 MySQL은 재지 않았다 |
| SQL Server | pymssql 2.4.8 | LGPL-2.1 | 이미지에 넣는다 | 2022에서 쟀다 |
| Oracle 12.1 이상 | oracledb 26.2.0의 thin 방식(Oracle 클라이언트 없이 바로 붙는다) | UPL-1.0 또는 Apache-2.0 | 이미지에 넣는다 | 26ai Free에서 쟀고 앞선 버전은 재지 않았다 |
| Tibero | 벤더의 `libtbodbc.so` | 상용 | 설치처가 넣는다 | 재지 않았다 |
| Altibase | 벤더의 `libaltibase_odbc-64bit-ul64.so` | 상용 | 설치처가 넣는다 | 재지 않았다 |
| CUBRID | CUBRID의 공식 ODBC 드라이버 | BSD-3-Clause | 설치처가 넣는다 | 재지 않았다 |
| Oracle 11.2 | Oracle Instant Client 19의 ODBC 드라이버. 11.2 이상에 붙는다(보고) | Oracle의 사용 조건 | 설치처가 넣는다 | 재지 않았다 |

- **앞의 넷은 연결 정보만 적으면 붙는다.** 드라이버가 휠(미리 지어 둔 파이썬 설치 파일)만으로 깔리고, 그 라이선스가 이미지에 넣어 배포하는 것을 막지 않는다(보고).
- **Tibero와 Altibase의 드라이버는 제품에 넣지 않는다.** 공식 파이썬 드라이버가 없고, 벤더의 ODBC 드라이버 파일을 다른 제품에 넣어 배포해도 된다는 공개 문서를 찾지 못했다(보고). Oracle Instant Client는 조건을 지키면 배포할 수 있다고 적혀 있지만 유료 제품에 넣는 것이 그 조건에 맞는지는 법무 확인이 필요하다(보고).
- **11.2보다 앞선 Oracle은 붙이는 길을 찾지 못했다.** Instant Client 19가 11.2부터 붙고(보고), 그보다 앞선 버전에 붙는 드라이버는 조사하지 않았다. 필요한 설치가 나오면 그때 본다.
- **CUBRID도 설치처가 드라이버 파일을 넣는다.** 라이선스는 막지 않지만 아래 "Considered Options"의 까닭으로 이번에는 바로 붙이지 않는다.

## 드라이버를 부르는 방법

- **동기 드라이버를 스레드에서 돌린다.** 비동기로 붙는 길은 데이터베이스마다 고르지 않다. SQL Server의 비동기 드라이버 aioodbc는 ODBC를 부르는 pyodbc를 스레드로 감싼 것이고 2023년 10월 뒤로 새 버전이 없다. Oracle의 thick 방식(Oracle 클라이언트를 거치는 방식)과 pyodbc 자체에는 비동기가 없다(보고). 커넥터(원천의 문서 목록을 받고 문서를 가져오는 플러그인)의 `list()`와 `fetch`는 비동기 함수로 두고 그 안에서 읽기를 스레드로 넘긴다. 서버 경로 커넥터가 하는 방식과 같다(ADR 0023). SQL 문의 답을 기다리는 동안 다른 스레드가 멈춘 시간은 길어야 11밀리초였다(37행, 87행, 135행, 190행, 242행, 295행). 행을 많이 받아 옮기는 동안은 재지 않았다.
- **"SQL을 실행해 행을 내준다"는 인터페이스 하나 뒤에 길 둘을 둔다.** 앞의 넷은 제품이 이미 쓰는 SQLAlchemy로, ODBC는 pyodbc를 바로 부른다. SQLAlchemy에 내장된 방언(데이터베이스마다 다른 문법을 맞춰 주는 부분)은 넷에는 있고 Tibero, Altibase, CUBRID에는 없으며, PostgreSQL과 Oracle의 ODBC 방언도 없다(보고). 커넥터가 하는 일은 운영자가 쓴 SELECT를 실행해 행을 받는 것뿐이라 방언의 기능이 거의 필요 없다. 이 인터페이스는 `adapters` 안에만 있고, `app`은 지금처럼 커넥터의 포트(부를 모양만 적은 타입)만 안다.
- **드라이버마다 다른 설정은 그 길 안에서 건다.** 끊어 받기, 제한 시간, 읽기 전용, 암호화 접속을 거는 방법이 모두 다르다. 이번에 재어 되는 것을 본 설정은 아래와 같다(`.scratch/db-source/probes/sql-drivers/probe.py`).

| | SQL 문의 제한 | 접속의 제한 | 읽기 전용 |
|---|---|---|---|
| PostgreSQL | `statement_timeout` | `connect_timeout` | `default_transaction_read_only` |
| MariaDB | `max_statement_time` | `connect_timeout`과 `read_timeout` | `SET SESSION TRANSACTION READ ONLY` |
| SQL Server | `timeout` | `login_timeout`. 접속은 받고 답하지 않는 서버에서는 듣지 않는다(194행) | 없다(보고) |
| Oracle | `call_timeout` | `tcp_connect_timeout`. 접속은 받고 답하지 않는 서버에서는 듣지 않는다(299행) | `SET TRANSACTION READ ONLY`. 표 만들기는 막지 못한다(320행) |

PyMySQL은 `connect_timeout`만 주면 답하지 않는 서버에서 돌아오지 않고, `read_timeout`을 함께 주면 돌아왔다(140~141행). `read_timeout`은 SQL 문의 답을 기다리는 시간에도 걸리므로(어림) SQL 문의 제한보다 길게 준다. MySQL은 SQL 문의 제한을 거는 설정의 이름과 걸리는 범위가 MariaDB와 다르다(어림). 구현 티켓이 MySQL에 붙여 확인한다. (바뀜: 이력 2026-12-24 "명세의 프로브가 MySQL을 재고 명세가 따로 도는 검사에 MySQL을 더한다")

## SQL Server는 pymssql로 붙는다

견준 것은 FreeTDS(SQL Server에 붙는 공개 라이브러리)의 ODBC 드라이버(`tdsodbc`)다. 까닭은 셋이다.

- **감쌀 수 없는 SELECT의 까닭을 그대로 준다.** `ORDER BY`로 끝나는 SELECT에 pymssql은 "The ORDER BY clause is invalid in views…"를 주고(201행), FreeTDS ODBC는 "Statement(s) could not be prepared. (8180)"만 준다(253행). 미리 보기가 이 글을 그대로 보인다(ADR 0038).
- **날짜 값이 더 온전하게 오간다.** 받은 수정 일시를 다시 넘겨 "그 값 이후의 글"을 찾을 때, pymssql은 잰 네 형식에서 모두 그 행을 찾았고(218~221행) FreeTDS ODBC는 `DATETIME`과 `DATETIMEOFFSET`에서 찾지 못했다(270행, 273행). "그 값과 같은 글"로 견주면 pymssql도 `DATETIME2(7)`에서는 찾지 못했다(220행). 변경분 동기화(지난번에 읽은 곳 뒤로 바뀐 글만 받는 동기화. ADR 0043)가 이 값에 기댄다.
- **휠 하나로 끝나고 따로 동의할 약관이 없다.** FreeTDS가 휠 안에 들어 있다(보고).

치르는 값은 둘이다. 접속은 받고 답하지 않는 서버에서 FreeTDS ODBC는 제한에 돌아왔고(246행) pymssql은 돌아오지 않았다(194행). 이 경우는 지금 장치가 맡는다(ADR 0038 "제한 시간과 상한"). 그리고 접속을 암호화하려면 `encryption=require`를 주어야 한다. 주지 않으면 암호화되지 않았다(224~225행). 연결의 암호화 접속 칸(ADR 0039)을 켜면 이 값을 준다. MariaDB는 아무 설정이 없어도 암호화됐다(171행). 서버의 인증서를 확인하는 일은 어느 데이터베이스에서도 재지 않았고 명세가 정한다.

## ODBC 자리

이미지에는 공통 부품인 unixODBC(LGPL-2.1)와 파이썬에서 부르는 pyodbc(MIT-0)만 넣고, 데이터베이스마다의 드라이버 파일은 설치처가 넣는다.

- **드라이버 파일은 폴더로 붙인다.** 설치처가 벤더의 파일을 서버 기계의 폴더에 두고 서버와 작업자(동기화와 색인을 맡는 프로세스) 컨테이너에 읽기 전용으로 붙인다. 이미지를 따로 짓지 않는다. 그 폴더 밖의 파일은 드라이버로 부르지 않는다. 드라이버 파일은 서버와 작업자 프로세스 안에서 도는 코드라, 화면에 적은 아무 경로나 부르게 두지 않으려는 것이다. 폴더의 자리와 드라이버를 등록하는 방법은 명세가 정한다.
- **연결에 칸이 셋 더 있다.** 드라이버 이름, 추가 옵션(접속 문자열에 덧붙일 이름과 값), 접속한 직후 실행할 SQL 문이다. 끊어 받기를 켜는 옵션의 이름이 드라이버마다 다르고(PostgreSQL ODBC는 `UseDeclareFetch`이고, 켜지 않으면 끊어 받아도 메모리가 87.1MB 늘었다. 78행), 제한 시간과 읽기 전용을 SQL 문으로만 걸 수 있는 드라이버가 있기 때문이다. 추가 옵션에는 비밀번호를 적지 못하게 한다(ADR 0039).
- **Tibero와 Altibase는 읽기 전용으로 바꾸는 SQL 문을 서버가 스스로 실행한다.** 연결의 종류에 이 둘을 따로 두어, 운영자가 위의 칸에 적지 않아도 되게 한다(ADR 0038 "읽기만 하기"). 그 SQL 문은 두 제품의 설명서에 있고(보고), 붙여 재지는 않았다.
- **제한과 읽기 전용이 걸리는지는 연결 시험이 알린다.** ODBC에서 제한을 거는 길은 드라이버마다 다르다. PostgreSQL ODBC는 pyodbc의 `Connection.timeout`을 거부했지만 ODBC 속성이나 SQL 문으로는 들었고(81~83행), FreeTDS는 `Connection.timeout`이 들었다(239행). 걸리지 않는 연결도 만들 수는 있고, 화면이 그 사실을 보인다.
- **Tibero는 환경 변수 `TBCLI_WCHAR_TYPE=ucs2`가 필요하다고 한다**(웹 검색 요약이다. 벤더의 글은 열지 못했다). 설치 안내에 적기 전에 Tibero를 쓰는 설치처에서 확인한다.

## 시험하는 범위

- **PR마다 도는 검사는 PostgreSQL과 MariaDB에서 표본 게시판을 수집한다.**
- **SQL Server와 Oracle은 따로 도는 검사로 뗀다.** (바뀜: 이력 2026-12-24 "명세의 프로브가 MySQL을 재고 명세가 따로 도는 검사에 MySQL을 더한다") SQL 원천의 코드가 바뀐 PR과 릴리스 때만 실제 컨테이너에 붙여 확인한다. 이 둘에서만 나는 문제는 관련 없는 PR에서는 드러나지 않는다.
- **ODBC 자리는 PostgreSQL의 ODBC 드라이버로 "ODBC로 붙는 길"만 확인한다.** Tibero와 Altibase는 라이선스 파일이 있어야 떠서(보고) 설치처에서 확인하도록 안내에 적는다. CUBRID와 Oracle 11.2도 같다.
- **데이터베이스는 하나씩 띄운다.** 하나씩 띄웠을 때 접속을 받기까지 MariaDB 48초, SQL Server 76초, Oracle 173초가 걸렸다(121행, 176행, 281행). 넷을 한꺼번에 띄운 앞선 실행에서는 Oracle이 4분 안에 뜨지 못한 것을 손으로 봤다(이 설계가 드라이버를 데이터베이스에 붙여 잰 프로브의 README "잰 조건". 그 실행의 출력은 남기지 않았다).

## 이미지의 크기

새 드라이버 넷(PyMySQL, oracledb, pymssql, pyodbc)이 79.5MB다(11행). ODBC 부품은 셋을 함께 깔아 14.1MB였고(13행) 제품에는 그 가운데 `unixodbc`만 든다. 서버 이미지와 작업자 이미지는 같은 바탕에서 갈라지므로 둘에 함께 든다.

## Considered Options

사용자가 인터뷰에서 고르지 않은 안이다. 선택지의 설명은 일지의 "물은 것과 답"에 글자 그대로 있다.

- **CUBRID도 바로 붙인다.** 길은 둘이다. pycubrid(MIT, 순수 파이썬)는 CUBRID 회사와 무관한 프로젝트이고 2026년 3월에 시작했다. 공식 ODBC 드라이버는 이미지에서 직접 빌드해 넣어야 한다. 시험할 데이터베이스도 하나 늘어난다. 고르지 않았다.
- **PostgreSQL과 MySQL·MariaDB만 먼저 붙인다.** 기능 계획의 수락 기준을 채우는 가장 작은 범위다. Oracle과 SQL Server를 쓰는 설치가 ODBC 드라이버를 직접 넣어야 한다. 고르지 않았다.
- **바로 붙는 넷을 모두 PR마다 시험한다.** SQL 원천과 관계없는 PR도 컨테이너를 내려받고 띄우는 시간을 치른다. **PostgreSQL과 MariaDB만 시험한다.** SQL Server와 Oracle은 뒤에 깨져도 자동으로 잡히지 않는다. 둘 다 고르지 않았다.

이 세션이 견주고 올리지 않은 것도 있다. 근거는 모두 보고다.

- **ODBC 하나로 통일한다.** 파이썬 쪽 코드가 하나가 되지만, 데이터베이스마다 ODBC 드라이버를 이미지에 넣어야 하고 Microsoft와 Oracle의 조건이 따라온다.
- **Microsoft의 드라이버(mssql-python, ODBC Driver 18)로 SQL Server에 붙는다.** 이미지에 넣어 배포할 수는 있지만 조건이 셋이다(보고. ODBC Driver 18의 사용 계약 2절). 우리 제품이 중요한 기능을 더할 것, 최종 사용자가 그 코드를 보호하는 약관에 동의하게 할 것, 배포에서 생기는 청구에 대해 Microsoft를 면책할 것이다. 제품 약관을 고쳐야 한다.
- **GPL 드라이버(mysqlclient, MySQL Connector/Python)를 쓴다.** 설치형으로 재배포하는 제품이라 GPL의 조건이 함께 배포하는 코드에까지 미치는지를 따져야 한다. `docs/constitution/tech.md`의 파서 칸도 GPL과 AGPL 계열을 특히 조심하라고 적는다. MIT인 PyMySQL로 되므로 고를 까닭이 없다.
- **asyncmy를 쓴다.** 저장소의 개발 브랜치가 라이선스를 "MIT + NO CLAUDE License (MITNC-1.0)"로 바꿨다(보고). 표준 라이선스가 아니고, 다음 버전부터 그 조건으로 나올 수 있다.

## Consequences

- **라이선스.** psycopg에 이어 LGPL 라이브러리 둘(FreeTDS를 담은 pymssql, unixODBC)이 이미지에 는다. 고치지 않은 배포본을 그대로 넣는다. 이미지 안에 라이선스 글이 함께 남는지는 들이는 티켓이 확인한다.
- **재지 않은 것.** MySQL, 26ai보다 앞선 Oracle과 thick 방식, CUBRID와 Tibero와 Altibase와 그 ODBC 드라이버, BLOB(데이터베이스 안에 든 파일)을 읽는 일, 행을 많이 받아 옮기는 동안 다른 스레드가 멈추는 시간, 여러 읽기가 한꺼번에 도는 일, 진짜 방화벽과 끊긴 네트워크다. 접속이 되지 않는 서버는 소켓으로 흉내 냈다. MySQL은 바로 붙는다고 안내하므로, 이 기능이 처음 실리는 릴리스가 나가기 전에 구현 티켓이 붙여 본다. (바뀜: 이력 2026-12-24 "명세의 프로브가 MySQL을 재고 명세가 따로 도는 검사에 MySQL을 더한다") BLOB은 `attachment-docs`가 잰다.
- **SQL Server 이미지를 CI에서 띄우는 일.** 이미지를 띄우려면 Microsoft의 사용 계약에 동의한다는 설정(`ACCEPT_EULA=Y`)이 필요하다. 사용자가 이번에 준 동의는 이 개발 PC의 프로브에 관한 것이므로, CI에 넣는 티켓이 따로 확인받는다.
- **명세에 넘기는 것.** ODBC 드라이버 폴더의 자리와 등록 방법, 접속 제한을 연결마다 다르게 걸 수 있는지(pymssql의 `login_timeout`은 프로세스 전체에 하나일 수 있다. 어림이고 재지 않았다), 인증서 확인, MariaDB를 손으로 치는 시험에서도 띄울지와 따로 도는 검사를 띄우는 방법이다.
- **구현 티켓이 고치는 문서.** `docs/constitution/tech.md`의 데이터베이스와 테스트와 의존성 칸, `app`과 `domain`이 import하지 않는 서드파티의 목록(`pyproject.toml`의 forbidden 계약)과 `CLAUDE.md`가 적은 그 수("스물")다. 설치 안내에는 데이터베이스마다의 읽기 권한 계정 만들기와 ODBC 드라이버를 넣는 절차를 적는다.

## 이력

### 2026-12-24 명세의 프로브가 MySQL을 재고 명세가 따로 도는 검사에 MySQL을 더한다

본문은 MySQL을 재지 않은 채 이미지에 넣은 드라이버로 바로 붙는 종류로 두고, SQL 문의 제한을 거는 설정이 MariaDB와 어떻게 다른지를 구현 티켓이 MySQL에 붙여 확인하게 했다. 따로 도는 검사는 SQL Server와 Oracle 둘이었다.

명세 세션의 프로브가 MySQL 9.7.4에 PyMySQL 1.2.4로 붙여 쟀다(`.scratch/db-source/probes/spec-reads/probe.py`가 쟀고 값은 그 출력 `run_out.txt`의 `# mysql` 아래에 있다. 클라우드 세션의 컨테이너 안에서 Docker로 띄웠다). MariaDB와 갈린 곳이 있었다. SQL 문의 제한을 거는 설정은 `max_execution_time`이고, MariaDB의 이름 `max_statement_time`으로 걸면 오류였다(I2 줄). 제한에 걸린 무거운 SELECT 문은 오류로 끊겼지만 `SELECT SLEEP(10)`은 제한 시간에 오류 없이 끝났다(I2 줄). 기본 인증 방식 `caching_sha2_password`의 계정은 암호화를 끈 첫 접속에서 파이썬의 `cryptography` 꾸러미가 있어야 붙었다(I5 줄). 본문이 어림으로 적은 "걸리는 범위"는 MariaDB와 같았다. 제한 2초를 건 접속에서 끊어 받던 목록이 2.39초 동안 37,000행을 받다가 끊겼다(I2 줄. 처음에는 재지 않았다고 적었고, 티켓을 나누는 세션이 그 출력과 대 보고 사용자의 승인을 받아 같은 날 고쳤다).

그래서 명세(`.scratch/db-source/spec.md`의 "MySQL과 MariaDB"와 Testing Decisions)는 둘을 정한다. 종류가 `mysql`인 연결은 접속한 뒤 MySQL인지 MariaDB인지를 데이터베이스에 물어 가르고 그쪽의 이름으로 제한을 건다. 따로 도는 검사는 SQL Server와 Oracle에 더해 MySQL에서도 돈다. 갈린 곳은 진짜 MySQL이 있어야 시험이 되기 때문이다. PR마다 도는 검사는 본문대로 PostgreSQL과 MariaDB다. 잰 버전보다 앞선 MySQL은 재지 않았고, 설치 안내에 잰 버전을 적는다.

고르지 않은 안은 본문대로 구현 티켓이 한 번 붙여 보는 것으로만 두는 것이다. 그러면 뒤의 변경이 MySQL에서만 깨질 때 드러나지 않는다.
