# query-server 프로브

데이터 조회의 설계 인터뷰(2026-12-24)가 근거로 쓰려고 돌린 스크립트와 그 출력이다. 파일마다 `<이름>.py`와 그 표준 출력을 그대로 받은 `<이름>.out.txt`가 짝이다. 결과는 출력의 `[시나리오 이름] 결과: …` 줄에 있고, 데이터베이스가 낸 오류는 SQLSTATE와 문구를 그대로 찍었다. `cursor_only`와 `requester_table`과 `server_views`는 출력 끝의 `== 모음 ==`에 시도한 꼴 가운데 뚫린 것을 한 줄씩 모았다(없으면 `없다`).

데이터베이스 프로브 아홉은 클라우드 세션의 리눅스 컨테이너 안에서 Docker로 `pgvector/pgvector:0.8.7-pg18-trixie` 이미지를 띄워 쟀다. 실제 서버에서 잰 것이 아니고, 프로브가 지은 작은 표로 쟀다. 묻는 사람을 다루는 여섯 가운데 다섯은 `leave`(alice의 줄 둘과 bob의 줄 셋)를, `column_privilege`는 `staff`를, `limits`는 `generate_series`가 내는 줄을, `server_views`는 `app.staff`(직원 셋)와 `app.schedule`(일정 일곱 행)을 쓴다. `set_config_revoke`는 표를 짓지 않고 역할과 권한만 본다. 이 근거를 드는 ADR이나 명세가 생기면 아래 표의 셋째 칸에 그 번호를 적는다.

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
- 저장소의 타입 검사와 타입 우회 검사는 `.scratch` 아래를 보지 않는다(`pyproject.toml`의 pyright `include`가 `src`, `tests`, `tools`다). 데이터베이스 프로브를 고친 뒤에는 `uv run ruff check .scratch/query-server/probes`와 `uv run pyright .scratch/query-server/probes/<이름>.py`를 손으로 친다.
