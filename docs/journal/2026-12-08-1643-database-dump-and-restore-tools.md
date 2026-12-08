# backup-upgrade 티켓 03: DB를 뜨고 되돌리는 도구 이음매 · 2026-12-08

## 셀프 리뷰 (`/code-review origin/dev`)

범위: base SHA `5b8526e45f775f3e122317f6632a6d38c36e31b3`, 커밋 0개, 변경 파일 6개와 미추적 파일 10개(빈 일지 제외 시 9개).

### Standards 보고 (표준 축)

받은 보고의 요지를 그대로 옮긴다. 새 시험 29개는 보고자가 실제 컨테이너로 돌려 모두 통과했다.

(가) 문서화된 표준 위반
1. `CODING_STANDARDS.md` "실패를 기대하는 테스트는 실패의 까닭까지 단언한다".
   - `test_틀린_비밀번호로는_뜨지_못한다`는 `("pg_dump", 1)`만 본다. 도우미의 `SystemExit("…")`도 종료 코드 1이라 컨테이너를 못 찾은 실패로도 초록이 된다.
   - `test_끝이_잘린_덤프를_되돌리면…`은 `DatabaseToolError`만 본다(도구 이름도 안 본다).
   - `test_되돌리는_도중_pg_restore가_죽으면…`은 도우미가 `return 1`을 무조건 내서 출력이 3000바이트보다 짧아도 통과한다.
2. CQS: `pg_tools._write`가 쓰기를 하면서 성공 여부 `bool`을 돌려준다. 불리언 플래그: `_start(..., *, stdin: bool, stdout: bool)`.
3. `after_dump_sql: str = ""`는 부재를 빈 문자열로 둔다(표준은 `X | None`).
4. `restore`가 자원을 샌다. `psql`을 띄운 뒤 `pg_restore` 띄우기가 실패하면(`_start`의 `DatabaseToolError`) `try` 밖이라 `psql`이 정리되지 않는다. `feeder.start()` 실패도 같다.
5. `_write`가 모든 `OSError`를 "받는 쪽이 끝남"으로 본다. `psql`이 살아 있는데 쓰기만 실패하면 가드 없이 EOF를 받아 `--single-transaction`이 반쪽을 커밋할 수 있다(Major 후보, 재현은 못 했고 코드로 읽었다).

주장 검증
- `ports.py` `restore` 독스트링 "어디서 실패해도 … `DatabaseToolError`를 올린다"는 거짓이다. 덤프를 내는 쪽의 예외는 그대로 올라온다.
- 프로브 README의 "표 21개와 `alembic_version`, 프로브가 더 지은 표 하나"는 실제로 20+1+1이다.
- "여덟 항목"이 어긋난다. 명세와 티켓의 여덟은 `\dn+ public`의 출력을 따로 세는데, `database_snapshot.py` 독스트링은 그것을 합치고 "푼 SQL의 권한 줄"을 여덟째로 바꿨다. README의 나열은 일곱뿐이고 시험은 일곱을 견준다.
- README 소제목의 날짜("2026-12-08")는 기점이 날짜다. 커밋으로 적어야 한다.
- `test_disk_space`의 주석 "같은 자릿수를 본다"는 실제 단언(범위)과 다르다.
- `pg_tools.py`는 접속 주소의 질의 문자열(`sslmode=require`, `host=`)을 조용히 버린다. 독스트링이 알리지 않는다.

(나) 냄새(판단)
- Duplicated Code: `FAKE_DUMP`와 `fake_pg_tool.DEFAULT_DUMP`가 같은 바이트. `database_snapshot._connection_arguments`가 어댑터의 URL 분해를 다시 짜고 포트 없는 URL이면 `"None"`을 낸다. `make_tools`가 두 시험 파일에 있고 `(caught.value.tool, caught.value.exit_code) ==`가 여섯 번 되풀이된다(Data Clumps).
- Speculative Generality: `FAKE_PG_DUMP_HEX`는 쓰는 시험이 없다. `test_시험은_정한_값을_내는_함수를…`는 자기가 만든 함수의 반환을 확인하는 항진 시험이다. `FreeSpaceReader`와 `free_bytes`는 티켓이 명시했으므로 접는다.
- Mysterious Name: `_terminated`, `_with_environment`(한 줄 래퍼).

### Spec 보고 (명세 축)

받은 보고의 요지다. 보고자는 시험 110개가 통과하는 것과 변이 열 개의 원문이 한 번씩 있는 것을 확인했고, 컨테이너에서 어댑터를 직접 불러 경계 입력도 댔다(빈 입력, 도중에 끊긴 덤프, 쓰레기 바이트, 한 바이트만 준 덤프는 모두 실패하고 데이터베이스는 그대로였다. `jobs`는 종료 코드 3으로 실패하고 `public.jobs`는 성공했다).

(가) 빠졌거나 일부만 된 것
1. 여덟 항목 견줌이 명세와 다르다. 명세의 여덟에는 "`\dn+ public`의 출력"이 따로 있는데, 스냅샷은 그것을 같은 정보(주인, 권한, 설명)를 카탈로그에서 읽어 견주고, 독스트링은 여덟째를 "푼 SQL에 권한 줄이 있는지"로 채웠다. README의 나열은 일곱뿐인데 본문은 "여덟 항목"이라 쓴다.
2. README의 "표 21개와 `alembic_version`, 프로브가 더 지은 표 하나"는 틀렸다. `alembic_version`까지 21개이고(`standalone-bundle` README 105행), 프로브 표를 더하면 22개다.
3. README가 인용한 시험 이름(`…_여덟_항목이_처음과_같다`)이 지금 이름과 글자가 다르다.

(나) 범위 넘침: 없다. 06, 07, 09의 배선은 섞이지 않았다.

(다) 구현이 틀려 보이는 것
- `_connection_arguments`가 접속 주소의 질의 문자열을 버려 `?sslmode=require`가 평문 접속으로 붙을 수 있다. 명세는 네 낱 인자만 요구하므로 틀림은 아니다. 질의 문자열을 허용하는지 확인해 한 줄로 적거나 거절하는 편이 안전하다.
- `DatabaseToolError`의 글에서 조사가 어색하다("psql가", "코드 3로"). 사소하다.

확인되어 맞는 것: 비밀번호는 환경 변수로만 가고, 표준 오류는 기본이 버리기이며 예외에는 이름과 종료 코드만 든다. 가드는 `pg_restore`가 0이 아닐 때만 붙는다. `--no-owner`는 풀기에만 있다. 잠금 기한과 다섯 문장이 명세와 글자까지 같다. `RAG_PG_TOOLS_PREFIX`는 JSON 목록이고 기본은 빈 목록이다.

### 판정과 반영

고친 것
- 자원 누수(표준 4): `restore`가 `pg_restore`를 못 띄우면 먼저 띄운 `psql`을 멈춘다. `feeder.start()`는 `try` 안으로 넣고 `join`은 스레드가 시작된 때만 한다. 시험 `test_덤프를_푸는_도구를_띄우지_못하면_…`와 변이 11번(빨강 확인)을 더했다.
- CQS(표준 2): `_write`는 값을 돌려주지 않고 받는 쪽이 닫혔으면 `_ReceiverClosed`를 올린다. `psql`에 넘기는 일은 `_relay`로 뺐고, 끝에 붙이는 글은 `_write_if_open`으로 쓴다.
- 불리언 인자(표준 2): `_start`의 `stdin`, `stdout`은 `subprocess.PIPE`나 `DEVNULL`을 그대로 받는다.
- 부재(표준 3): `after_dump_sql`은 `str | None = None`이고 포트의 독스트링과 서명도 같다.
- 까닭 단언(표준 1): 틀린 비밀번호 시험은 `TERMINAL`로 낸 도구의 글에 `password authentication failed`가 있는지 본다. 끝이 잘린 덤프를 되돌리는 시험은 도구 이름을, 도중에 죽는 시험은 `("pg_restore", 1)`을 본다. 시험 도우미는 정한 바이트를 내기 전에 끝나면 종료 코드 97을 내 가정이 어긋난 것을 가린다.
- 포트 독스트링의 거짓 문장: 덤프를 내는 쪽의 예외는 그대로 올라온다고 고쳐 적었다.
- README: 표 개수를 `alembic_version`까지 21개, 시험이 프로브 표를 더해 22개로 고쳤다. 시험 이름을 새 이름으로 맞췄다. 소제목의 날짜를 "티켓 03의 구현"으로 바꿨다. 여덟 항목은 "일곱은 그대로, `\dn+ public`은 같은 정보를 카탈로그에서 읽었다"고 적었다. 스냅샷 독스트링도 같게 고쳤다.
- 시험 이름의 "여덟 항목"은 "견준 항목"으로 바꿨다.
- 접속 주소의 질의 문자열은 도구에 넘기지 않는다는 한 줄을 어댑터 독스트링에 적었다.
- 중복과 군더더기: 시험의 `FAKE_DUMP`는 `fake_pg_tool.DEFAULT_DUMP`를 쓴다. 쓰는 곳이 없던 `FAKE_PG_DUMP_HEX`는 걷었다. 항진인 남은 자리 시험 하나를 지웠다(`free_bytes`의 두 시험이 남는다). `test_disk_space`의 주석을 실제 단언(0보다 크고 전체 이하)에 맞췄다. 스냅샷 도우미의 `_connection_arguments`는 포트가 없으면 `"None"`을 내던 자리를 단언으로 바꿨다.
- 변이 표: 코드가 바뀐 변이 셋(5, 7, 10번)의 원문을 새 코드에 맞췄고 `--check`가 통과한다.

남긴 것과 이유
- 표준 5(`_write`가 모든 `OSError`를 받는 쪽이 끝난 것으로 본다): 파이프에 쓰다 나는 오류는 읽는 쪽이 닫혔을 때(EPIPE)뿐이고, 그때 `psql`은 이미 죽었으므로 그 종료 코드가 실패로 올라온다. 살아 있는 `psql`에 쓰기만 실패하는 경우를 재현하지 못했고 코드로 지어낼 길도 찾지 못했다. 고치지 않는다.
- 접속 주소의 질의 문자열(명세 축 (다)): 처음에는 독스트링에 적은 데까지만 하고 남겼으나, PR 직전 리뷰가 Major로 다시 내서 고쳤다(아래 "PR 직전 리뷰"의 판정).
- `DatabaseToolError`의 조사("psql가", "코드 3로"): 저장소의 다른 도구 오류 글(`git X 가 N 로 끝났다`)이 같은 꼴이고 변이 표가 이 글을 인용한다. Nit이라 둔다.
- 중복(`make_tools`가 두 시험 파일에 있음, `(caught.value.tool, caught.value.exit_code) ==`가 여섯 번): 두 `make_tools`는 서명이 다르고(하나는 주소를 받는다) 비교 줄은 시험 하나마다 읽히는 단언이다. Nit이라 둔다.
- Mysterious Name(`_terminated`, `_with_environment`): 판단 사항이고 한 줄 도우미라 이름이 하는 일을 말한다. 둔다.
- 범위 넘침: 명세 축이 하나도 찾지 못했다. 06, 07, 09가 할 배선은 이 변경에 섞이지 않았다.

PR 직전 리뷰에 밀 주장(이번 반영으로 새로 쓴 사실 문장)
- 어댑터 독스트링: "접속 주소에서 쓰는 것은 호스트, 포트, 사용자, 비밀번호, 데이터베이스 이름뿐이다. 질의 문자열(`?sslmode=require` 같은 것)은 도구에 넘기지 않는다."
- 포트 독스트링: "`dump`를 내는 쪽이 올린 예외는 그대로 올라오며, 그때도 데이터베이스는 그대로다."
- 프로브 README: "`alembic_version`까지 21개인 표에, 시험이 더 지은 표 하나를 더한 22개"와 "여덟째인 `\dn+ public`의 출력은 같은 정보(주인, 권한, 설명)를 `pg_namespace`에서 읽어 견준다."
- 시험 도우미: "정한 바이트만큼 내기 전에 도구가 끝났으면 종료 코드 97".

## PR 직전 리뷰(CodeRabbit CLI 0.7.5)

`coderabbit review --agent --committed --base origin/dev`가 커밋 `f093afd`를 끝까지 봤다(`review_completed`, 종료 코드 0, `Seat: not assigned`, Plan: Free). 지적 5건과 서브에이전트가 직접 읽다 보탠 보류 4건이다.

받은 보고의 요지
- [Major] 덤프를 내는 쪽이 마지막 바이트 뒤에 예외를 올리면(백업 파일 끝의 체크섬 확인이 그렇다), `pg_restore`는 온전한 덤프를 읽고 0으로 끝나 `psql`이 커밋한 뒤에 예외가 올라온다. 포트의 약속("그때도 데이터베이스는 그대로다")이 깨진다. 가드는 `pg_restore`가 실패할 때만 걸려 이 길을 못 막는다. 제안은 `unpacker.wait()` 뒤 꼬리를 정하기 전에 공급 스레드를 `join`하고 오류를 확인하는 것이다.
- [Major] 접속 주소의 질의 문자열(`?sslmode=require`)을 조용히 버려, `sslmode=verify-full`을 쓴 설치에서도 도구가 libpq 기본값(`prefer`)으로 내려갈 수 있다. 원칙 V(기본이 닫힘)와 어긋난다. 같은 저장소의 `eval_environment.py`가 `_SAFE_QUERY_KEYS`로 비슷한 목록을 쓴다.
- [Minor] `-d <이름>`은 libpq가 이름에 `=`가 있거나 `postgresql://`로 시작하면 접속 문자열로 다시 읽는다. `PGDATABASE`로 넘기자는 제안이다.
- [Minor] 시험 도우미: `RAG_TEST_DATABASE_CONTAINER`를 주어도 `host_port`를 먼저 평가해 `-p`도 `RAG_TEST_DATABASE_URL`도 없으면 죽는다.
- [오탐] 존재하지 않는 역할로의 `GRANT` 덤프를 되돌릴 때의 실패: 제품의 표에는 `GRANT`·`REVOKE` 줄이 없다는 것을 시험이 판정하고, 역할이 다른 서버로의 복원은 README가 "재지 않은 것"으로 적었다.
- [보류, 직접 읽다 본 것] `_write`가 `OSError`만 잡아, `psql`이 먼저 끝나 `_stop(unpacker)`가 입력을 닫은 뒤 공급 스레드가 쓰면 `ValueError`가 올라와 `DatabaseToolError("psql", …)`를 가린다. `_relay`는 `pg_restore`의 출력을 기다리다 막혀 `psql`이 먼저 죽은 것을 늦게 안다. 덤프 속 `psql` 메타 명령(`\q`, `\!`)은 복원 입력이 이 서버가 만든 백업뿐일 때만 신뢰 경계 안이다. 도구에 부모의 환경 전체를 물려준다.
- 비밀번호와 표준 오류 글이 새는 길은 찾지 못했다.

판정과 반영
- 첫째 Major는 유효하다. `unpacker.wait()` 뒤 꼬리를 정하기 전에 공급 스레드를 `join`하고, 실패했으면 정상 꼬리 대신 가드를 붙인다. 시험 둘(가짜 도구로 `psql`의 입력에 가드가 있는지, 진짜 데이터베이스가 그대로인지)과 변이 12번을 더한다.
- 둘째 Major는 유효하다. 앞의 셀프 리뷰에서 "명세의 결정"이라 남겼으나, 조용한 TLS 약화는 원칙 V를 어긴다. `eval_environment.py`의 선례를 따라 `sslmode`, `connect_timeout`, `application_name`에 인증서 경로 셋(`sslrootcert`, `sslcert`, `sslkey`)을 더한 허용 목록의 칸만 `PG*` 환경 변수로 도구에 넘기고, 목록에 없는 칸이 있으면 값 없이 칸 이름만 담은 `ConfigurationError`로 거절한다. 명세가 정한 네 낱 인자와 비밀번호 환경 변수는 그대로다.
- 첫째 Minor(`-d`가 접속 문자열로 다시 읽힘)는 남긴다. 티켓과 명세가 `-d`를 정했고, 주소는 운영자가 정한 설정이며 이름에 `=`나 `postgresql://`로 시작하는 데이터베이스는 흔하지 않다. 접속 문자열로 읽히면 libpq가 거절하거나 운영자가 적은 곳으로 간다.
- 둘째 Minor(시험 도우미)는 고친다. 컨테이너를 환경 변수로 주면 포트를 읽지 않는다.
- 보류 `ValueError`는 고친다. `_write`가 `ValueError`(닫힌 파일에 쓰기)도 받는 쪽이 닫힌 것으로 본다. 경쟁이 시간에 달려 있어 안정적인 시험을 만들 길을 찾지 못했고, 한 줄 수정이라 시험 없이 둔다.
- 보류 `_relay` 막힘은 남긴다. `pg_restore`가 덤프를 읽는 동안 SQL을 계속 내므로 `psql`이 죽으면 다음 쓰기에서 알아챈다. 덤프를 내는 쪽이 멈춰 있을 때만 늦고, 지금 부르는 쪽(06, 07)은 파일을 읽는다.
- 보류 메타 명령은 남긴다. 복원 입력은 운영자가 이 서버의 `backup restore`로 넣는 백업 파일이고 그 신뢰는 07의 설계에 속한다. 07이 읽을 일지의 "다음"에 적는다.
- 보류 환경 상속은 남긴다. 접속 주소에 비밀번호가 없을 때 부모의 `PGPASSWORD`를 쓰는 것은 의도이고, `RAG_DATABASE_URL`이 자식 환경에 있는 것은 비밀번호를 인자에 싣지 않는다는 약속을 깨지 않는다.

## PR 봇 CodeRabbit 첫 회차(커밋 `8ac3be9`, 2026-12-08)

Major 둘이 모두 `pg_tools.py`의 데이터베이스 이름 해석이다. PR 직전 리뷰에서 Minor로 남긴 `-d` 건의 같은 뿌리이고, 이번에는 이름이 다른 데이터베이스로 읽히면 복원이 엉뚱한 곳의 `public`을 지운다는 점이 같이 올라왔다.

- [Major] `postgresql://u:p@db:5432/rag#archive`를 SQLAlchemy(`postgres/engine.py`)는 이름 `rag#archive`로 읽는데 `urlsplit`은 `#archive`를 조각으로 떼어 도구가 `rag`에 붙는다.
- [Major] 이름 `dbname=rag`(주소에서는 `dbname%3Drag`)를 `-d`로 주면 PostgreSQL의 `pg_dump`와 `psql`이 접속 문자열로 다시 읽어 이름이 `rag`인 데이터베이스에 붙는다.

판정과 반영
- 둘 다 유효하다. 앞의 Minor 판정("흔한 이름이 아니라 남긴다")은 틀렸다. 흔한지가 아니라, 복원이 지우는 대상이 바뀔 수 있다는 점이 기준이다.
- 고치는 길은 질의 칸과 같게 거절이다(`_database_name`). 조각이 있는 주소, 이름에 `=`가 있거나 `postgresql://`·`postgres://`로 시작하는 주소를 값 없이 문구만 담은 `ConfigurationError`로 거절한다. 명세가 정한 `-d` 낱 인자는 그대로다. `PGDATABASE`로 넘기는 길은 명세의 낱 인자 결정을 바꾸므로 택하지 않았다.
- 시험 넷(이름 셋은 `parametrize`, 조각 하나)과 변이 15, 16을 더했다. 변이 둘 모두 기대대로 빨강이다.
- PR 본문의 "남긴 위험"에서 `-d` 항목을 뺐다.

## 검사 결과(반영 뒤)

- `uv run pytest`로 `test_pg_tools_round_trip.py`, `test_pg_tools_arguments.py`, `test_disk_space.py`, `test_settings.py` 114개가 초록이다(테스트 DB는 `compose.test.yml`의 컨테이너, 포트 55432).
- 변이 표(`.scratch/backup-upgrade/probes/database_tools_mutations.toml`) 열네 개가 모두 기대대로 빨강이다. 구현 뒤에 쓴 시험이라 이 확인이 시험의 효력을 가른다. PR 직전 리뷰 반영으로 변이 12(마지막 바이트 뒤 실패), 13(질의 칸 조용히 버림), 14(질의 칸 안 넘김)를 더했고, 코드가 바뀐 변이 1, 2, 3의 원문을 맞췄다. 변이 1의 표지는 실패 때마다 달라지는 사전 비교 글 대신 "Full output truncated, use '-vv' to show"로 바꿨다. PR 봇 첫 회차 반영으로 변이 15(접속 문자열로 읽히는 이름), 16(조각)을 더해 모두 열여섯 개가 기대대로 빨강이다.
- `uv run pyright` 0 오류, `uv run lint-imports` 통과, `uv run python tools/check_type_escapes.py` 0, `uv run ruff check .`와 `uv run ruff format --check .` 통과.
- 전체 검사 러너(`tools/run_checks.py`)는 반영 도중의 코드로 한 번 초록이었고, 반영을 마친 코드로는 커밋이 부르는 pre-commit이 다시 돈다.

## 판정 메모

- 업그레이드 원고: 이 변경은 마이그레이션도 재색인도 새 설정의 필수 입력도 더하지 않는다(`RAG_PG_TOOLS_PREFIX`는 기본이 빈 목록이다). 업그레이드 때 사람이 알아야 할 것이 없어 원고는 쓰지 않는다.
- 이 티켓은 기능 `backup-upgrade`의 열여섯 티켓 가운데 셋째라 `끝` 줄과 기능 단락은 없다.
- `--no-acl`: 권한 줄 때문에 되돌리기가 실패하는 일은 없었고 푼 SQL에 `GRANT`·`REVOKE` 줄도 없었다. 멈춰 보고할 일이 생기지 않았다.
- 접속 주소의 질의 칸: 셀프 리뷰에서는 명세의 결정이라 남겼으나 PR 직전 리뷰가 원칙 V 위반(조용한 TLS 약화)으로 다시 냈다. 명세 "백업을 만드는 차례"는 낱 인자 넷과 비밀번호만 정했고 질의 칸은 침묵하므로, 안전한 칸 여섯(`sslmode`, `sslrootcert`, `sslcert`, `sslkey`, `connect_timeout`, `application_name`)만 `PG*` 환경 변수로 넘기고 나머지는 칸 이름만 담아 거절하는 쪽으로 닫았다. 명세에 없던 결정이라 PR 본문에 적어 사용자가 보게 한다.
- CI에서 컨테이너를 포트로 찾는 길은 됐다. 워크플로가 `RAG_TEST_DATABASE_CONTAINER`를 넘기지 않아도 `python` 잡이 통과했고 근거와 링크는 티켓 `## Comments`에 있다. 첫 시도에서 `tests/tools/`의 시간 의존 시험 둘이 실패했으나 이 변경과 무관해 그 잡만 다시 돌렸다.

## 다음

- **다음 단계: PR과 병합.** 이 요청의 범위는 병합까지다. 병합은 이 워크트리 사본의 `next-session`의 `merge.md`("워크트리에서 병합할 때")를 따른다. 컨테이너 찾기 길은 CI에서 확인했고 티켓 19번은 닫았다.
- 03이 풀어 준 티켓: 06(백업 만들기 명령), 07(복원 명령), 15(업그레이드 시험)가 03을 막는 쪽에 둔다. 06은 01, 04, 05도 기다리고 07은 06을 기다리며 15는 02, 07도 기다린다. 남은 자리 함수를 어댑터에 잇는 일은 06이, 풀어 보기를 복원 명령에서 부르는 일은 07이 한다.
- 06, 07, 09가 도구의 표준 오류를 보낼 곳(`ToolStderr`)을 고른다. 명령으로 치면 `TERMINAL`, 작업자에서 돌면 `DISCARD`다.
- `RAG_PG_TOOLS_PREFIX`는 어댑터에 아직 잇지 않았다. 따로 도는 프로세스(명령을 실제 프로세스로 치는 시험, e2e의 작업자)가 이 설정을 읽어 `PgTools(prefix=…)`로 넘기는 배선은 그 프로세스를 짓는 티켓이 한다.
- 07이 정할 것: 복원 입력이 사용자가 올린 파일이 되면 덤프 속 `psql` 메타 명령(`\q`, `\!` 등)이 신뢰 경계를 넘는다. 03은 입력이 이 서버가 만든 백업일 때만 안전하다고 보고 막지 않았다.
- 주 체크아웃 미갱신: 루트는 dev. 이 PR은 워크트리에서 병합하므로 루트는 이 변경을 받지 못한다. 묶음의 첫 세션이 `tidy-checkouts`를 돈다.
