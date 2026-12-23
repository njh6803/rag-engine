# db-source 프로브

db-source의 설계 인터뷰(2026-12-23)가 근거로 쓰려고 돌린 스크립트와 그 출력이다. 개발 PC의 Windows Docker Desktop에서 리눅스 컨테이너로 쟀고 실제 서버에서 잰 것이 아니다. 판정과 줄 번호, 재지 않은 것은 프로브 폴더의 `README.md`에 있다.

| 프로브 | 무엇을 재는지 | 어디가 근거로 드는지 | 다시 돌 때 필요한 것 | 잰 버전 |
|---|---|---|---|---|
| `sql-drivers/run.py`, `probe.py`, `Dockerfile`(출력 `sql-drivers/run_out.txt`) | 데이터베이스 넷에 파이썬 드라이버로 붙어, 글 10만 행을 한꺼번에 받을 때와 끊어 받을 때의 메모리, SQL 문과 접속의 제한 시간이 듣는지, 운영자의 SELECT를 괄호로 감쌀 수 있는 꼴과 한 건을 읽는 시간, 읽기 전용 트랜잭션과 읽기 권한 계정이 막는 쓰기, 수정 일시의 값을 다시 넘겨 견준 결과, 암호화 접속, 드라이버가 늘리는 이미지의 크기. 제품의 코드가 아니라 프로브가 지은 작은 코드와 표로 쟀다 | ADR 0038 "SQL을 쓰는 법"·"칼럼 고르기"·"목록 받기"·"제한 시간과 상한"·"읽기만 하기", ADR 0040, ADR 0043 "어디까지 읽었는지" | Docker Engine, 메모리 3GB쯤의 여유, 먼저 받아 둔 데이터베이스 이미지 넷(스크립트가 받지 않는다). SQL Server 이미지는 Microsoft의 사용 계약에 동의해야 뜬다. 바깥 네트워크는 Debian과 PyPI에서 꾸러미를 받을 때 쓴다. 호스트 포트는 열지 않는다. 10분 40초쯤 걸렸다(손으로 봤다). 명령은 `uv run python .scratch/db-source/probes/sql-drivers/run.py` | SQLAlchemy 2.1.8, psycopg 3.3.8, PyMySQL 1.2.4, oracledb 26.2.0, pymssql 2.4.8, pyodbc 5.5.0, PostgreSQL 18.6, MariaDB 12.3.4, SQL Server 2022(16.0.4335.5), Oracle 26ai Free(23.26.4.0.0), Docker 클라이언트와 엔진 29.9.2(출력 3~8행과 데이터베이스마다의 "버전"이 버전과 digest 전체를 찍는다) |
