# diag-bundle 06: 마이그레이션 점검과 데이터베이스 읽기의 한도 · 2026-12-16

`diag-bundle` 티켓 묶음의 여섯째 티켓(`.scratch/diag-bundle/issues/06-migration-check-and-database-read-limit.md`)을 `/implement`로 구현한 세션의 기록이다(Sonnet 5.5 / high). 브랜치는 `feature/06-migration-check-and-database-read-limit`이고 작업은 같은 이름의 워크트리에서 했다. 티켓 12(서버 경로)가 `create_diag_bundle`을 부르는 세션이 나란히 돌아, `app/create_diag_bundle.py`와 `domain/diag_checks.py`에서 글자 충돌이 날 수 있다.

## 준비

- 주 체크아웃에서 시작해 지시문대로 `tidy-checkouts`를 먼저 돌고 `EnterWorktree`로 워크트리에 들어간 뒤 브랜치를 티켓 이름에 맞췄다. 05 일지 끝의 "다음" 절을 읽고 시작했다.
- 컨텍스트가 한 번 압축되어 중간부터는 요약을 이어받아 일했다.

## 한 일

- 도메인(`domain/diag_checks.py`): 점검 이름 `migration`, 결과 코드 다섯(`blocked_by_database`, `blocked_by_migration`, `migration_not_run`, `migration_behind`, `migration_unknown`)과 그 원인 문장, 읽기의 한도 문장, `judge_migration`, 뒤의 점검이 기댈 `table_read_block`, 대상이 여럿일 때의 문장 도우미(`name_list`, `address_list`, `append_other_problems`)를 더했다. 모양 번호를 읽는 포트 `SchemaRevisionReader`는 `domain/ports.py`에 있다.
- 유스케이스(`app/diag_database_read.py`, `app/create_diag_bundle.py`): 읽기 하나마다 한도 5초를 거는 `read_within_limit`을 짓고, 마이그레이션 점검을 데이터베이스 연결 점검 뒤에 돌린다. 연결이 정상이 아니면 읽지 않고 `blocked_by_database`로 적는다.
- 어댑터(`adapters/postgres/schema_revision.py`, `adapters/diag_create_command.py`): `PostgresSchemaRevisionReader`가 엔진을 처음 읽을 때 만든다. 명령이 사슬(`revision_chain()`)과 읽는 어댑터를 넣고 끝에 `dispose()`를 부른다.
- 한도로 끊은 읽기의 연결은 취소로 돌려받는다. 근거는 프로브 `probes/database-read-cancel/`이다(취소하면 빌려 간 연결 0, 버려두면 1, 2, 3으로 쌓였다).
- 설계 결정은 티켓의 `## Comments`에 적었다.

## 검증

- 시험은 구현보다 먼저 썼다. 도메인(`tests/domain/test_diag_checks.py`)에 마이그레이션 판정과 문장 도우미, 유스케이스(`tests/app/test_diag_database_read.py`, `tests/app/test_create_diag_bundle.py`)에 읽기의 한도와 확인 못 함의 규칙, 어댑터 시험(`tests/adapters/test_diag_database_read_connections.py`)에 한도로 끊기를 되풀이한 뒤의 연결 수, 명령 시험(`tests/test_diag_create_command.py`)에 빈 데이터베이스의 `migration_not_run`을 더했다.
- 구현 뒤 빨강을 본 적 없는 시험은 변이 표 `.scratch/diag-bundle/probes/diag_migration_mutations.toml`(변이 열아홉. 셀프 리뷰 반영 뒤 엔진을 늦게 만드는 변이를, PR 직전 리뷰 반영 뒤 읽기의 오류를 처음부터 회수하는 변이를 더했다)으로 확인했다. 처음 표는 표지가 시험 원문에 그대로 있거나 pytest가 풀어 쓴 단언 줄이라 `tools/mutate.py --check`가 막았고(대기열 417, 517), 시험의 단언에 메시지를 달거나 차이 출력과 받은 값의 글로 바꿨다. 05의 표(`diag_create_mutations.toml`)는 원문 한 곳을 고쳐 스무 개 모두 기대대로다.
- 린트와 서식, `uv run pyright`(0 errors), `uv run lint-imports`(계약 둘 유지)는 초록이다.

## 셀프 리뷰

범위는 기준 SHA `4d781dc`(= `origin/dev`), 수정 11개, 미추적 6곳, 커밋 0개다. 표준 축(sonnet·high)과 명세 축이 따로 봤다.

표준 축 보고(Critical·Major 없음, Minor 6, Nit 2):
- Minor: `cause_sentence(..., database_read: bool)`와 `_unchecked(..., database_read: bool)`는 `TIMED_OUT`일 때만 뜻이 있는 불리언 플래그 인자다(`CODING_STANDARDS.md` "불리언 플래그 인자를 만들지 않는다").
- Minor: 프로브 README가 "8초쯤 걸린다"고 적었는데 서브에이전트가 돌렸더니 16초였다. 코드로 세어도 취소 세 회차 약 4초, 버림 세 회차 3초, 남은 읽기를 기다리는 7초쯤이라 14~16초다.
- Minor: `diag_database_read.py` 모듈 독스트링의 `SQLAlchemy가 연결을 닫아 풀로 돌려주는 것을 프로브가 보였다`는 잰 것보다 많다. 프로브는 빌려 간 연결 0과 질의를 돌리는 접속 0만 쟀다.
- Minor: `test_취소에_응하지_않는_읽기는…`의 주석은 "오류도 새지 않는다"고 하는데 가짜는 값만 낸다(`_discard`의 오류 경로는 시험이 없다). `PostgresSchemaRevisionReader`의 늦은 엔진 생성과 `dispose`도 시험이 없다.
- Minor: `create_diag_bundle.py` 머리말이 `뒤에 오는 점검과 사실 칸이 같은 판정을 받는다`를 현재형으로 적었는데 `table_read_block`을 부르는 `src` 코드는 아직 없다.
- Nit: 시험 이름이 본문보다 넓은 것(`test_한도_인자가_음수이거나_0이면…`은 0만 본다), 표를 베낀 시험(`test_모든_결과_코드는_점검의_상태가_있다`), 상수가 상수와 같은지만 보는 시험. 프로브 `README.md` 머리말의 "진단 묶음의 코드는 아직 없어서"는 05부터 거짓이다.
- smell: "확인 못 함, 빈 `details`" 결과를 만드는 곳이 넷이다(`_timed_out`, `_guarded`, `_unchecked`, `_check_database`). `applied`와 `expected`가 함께 다니는 Data Clumps(Nit). `name_list` 등을 부르는 `src` 코드가 아직 없는 Speculative Generality는 티켓이 시킨 것이라 접는다.

명세 축 보고(Critical 없음. 요구 누락은 없고 판정의 자리와 공유 규칙을 어디에 두었는지가 쟁점이다. 원인 문장 표 다섯 줄과 `details`의 모양은 명세와 글자 그대로 같고 변이 17·20개와 프로브 줄 번호도 맞았다):
- (a) 티켓 3번 체크박스는 규칙을 "유스케이스에 둔다"인데 `table_read_block`은 `domain/diag_checks.py`에 있고 쓰는 곳은 시험뿐이다. `_run_checks`가 뒤 점검에 앞 결과를 넘기는 길도 없어 07~10이 앞 태스크의 결과를 꺼내 써야 한다.
- (a) 티켓 12가 `CreateDiagBundleDeps`의 새 필수 칸 `schema`와 `migration_chain`을 채워야 하는데 티켓 12 본문과 plan.md에는 그 말이 없다. 적힌 곳은 티켓 06 Comments 4번뿐이다.
- (b) 명세 "층과 의존성"의 "새로 두는 이음매는 둘이다"와 달리 포트 `SchemaRevisionReader`가 셋째가 됐다(응용 층이 어댑터를 import하지 못해 불가피). `status_of`, `_CODE_STATUS`, `cancel_grace`, `dispose()`는 요구에 없던 공개 면이다.
- (c) `_check_migration`이 공유 태스크 `database`를 직접 `await`해서, 마이그레이션 태스크만 취소되면 연결 점검 태스크까지 취소된다(재현: `shared cancelled: True`). 지금은 전체 한도에서만 취소돼 무해하다.
- (c) 명세 "한도가 지난 호출은 기다리지 않는다"와 달리 `read_within_limit`이 정리를 최대 1초 더 기다린다(읽기 하나가 최대 6초). 문장은 상수로 "5초"를 적는다.
- (c) `domain/diag_checks.py` 머리 독스트링의 `문장에 넣는 값은 호스트와 포트, 갈래의 말, 한도의 초뿐이다`와 "지금은 … 연결의 줄이 있다"가 낡았다. `test_create_diag_bundle.py` 머리의 `닿아 보는 포트와 묶음 폴더의 포트에 가짜를`에 `schema` 포트가 빠졌다.
- (c) 티켓 Comments 5번의 `주소 형식이 틀려도 엔진 생성이 점검 밖에서 터지지 않는다`는 시험이 없다. 실제 `PostgresSchemaRevisionReader`를 취소하는 시험도 없다. 프로브 `run.py` 독스트링의 따옴표 인용은 티켓 원문에 없다(말바꿈 인용).
- (c) `name_list`는 코드 포인트순으로 정렬한다. 빈 사슬이면 `judge_migration`이 `IndexError`다.

판정(이 턴에 정함):
- 고친다: 표준 축의 독스트링 둘과 프로브 README 둘(소요 시간 16초, "그때는 코드가 없어서"), 명세 축의 낡은 독스트링 둘, `_check_migration`의 직접 `await`(`asyncio.shield`로 바꾸고 마이그레이션 태스크만 취소해도 연결 점검 태스크가 남는 시험을 더한다), `cause_sentence`와 `_unchecked`의 불리언 플래그(읽기의 한도 문장을 따로 내는 함수로 가른다), 엔진을 늦게 만드는 어댑터의 시험(만드는 때와 `dispose`), 틀린 주소의 명령 시험, 프로브 독스트링의 인용, 시험 주석의 "오류도 새지 않는다".
- 고친 것(위 판정대로 모두 반영했다): `cause_sentence`의 `database_read` 인자와 `_unchecked`의 같은 인자를 없애고 읽기 한도 문장을 `database_read_timed_out_sentence()`로 갈랐다(`_blocked_by_database`, `_read_timed_out`이 결과를 짓는다). `_check_migration`이 연결 점검 태스크를 `asyncio.shield`로 기다린다(공개 API로는 이 차이가 드러나지 않아 이 줄의 시험은 없다). 어댑터 시험 둘(엔진을 처음 읽을 때 한 번 만들고 `dispose`가 그 엔진의 연결을 닫는다, 만들지 못하면 읽기의 오류로 올라온다)과 명령 시험 하나(`+psycopg` 꼴 주소에서 마이그레이션만 `internal_error`이고 0으로 끝난다)를 더했고, 이 시험을 받치는 변이(어댑터를 만들 때 엔진을 만든다)를 표에 더했다(변이 18개). 독스트링과 시험 주석, 프로브 README와 `run.py` 독스트링의 낡은 말과 잰 것보다 많이 말한 곳을 바로잡았다.
- 새로 쓴 사실 문장(PR 직전 리뷰에 밀 주장): 프로브 `database-read-cancel`이 16초쯤 걸린다는 문장(서브에이전트가 돌려 16초), 공유 태스크를 직접 `await`하면 마이그레이션 태스크만 취소돼도 연결 점검 태스크까지 취소된다는 문장(명세 축이 `shared cancelled: True`로 재현), 티켓 Comments 2번의 "읽기 하나는 최대 6초", Comments 5번의 시험 둘 서술, `diag_checks.py` 머리 독스트링에서 문장에 넣는 값을 호스트와 포트, 갈래의 말, 한도의 초, 마이그레이션 번호뿐이라고 적은 문장.
- 남긴다: 규칙을 도메인 함수로 둔 것(티켓이 "그들이 기댈 판정의 자리"만 지으라 했고 07~10이 부른다. Comments 6번에 뒤 점검이 앞 태스크의 결과를 받는 길을 적는다), 티켓 12의 새 칸(티켓 12는 06과 나란히 돌아 그 문서를 고치면 글자 충돌이 나기 쉽다. PR 본문과 일지의 "다음"에 적고 나중에 병합하는 쪽이 맞춘다), 정리를 기다리는 1초(티켓의 다섯째 체크박스가 연결을 돌려받으라 했고 Comments 2번에 적혀 있다. 문장의 "5초"는 명세의 글이다), 이음매가 셋째가 된 것(명세 쪽 문장의 일이라 Comments에 적는다), `name_list`의 코드 포인트순과 빈 사슬(사슬은 비지 않고 이름은 영문 키라 접는다), 실제 어댑터를 취소하는 시험(읽는 질의가 느리게 만들 수 없는 표라 서버 시험이 같은 `engine.connect()` 모양의 `pg_sleep` 읽기로 대신한다), Nit의 시험 이름과 표를 베낀 시험, 빈 `details`를 만드는 곳이 넷인 Duplicated Code(Minor. 07~10이 같은 모양을 더 만들면 그때 모은다).

## PR 직전 리뷰

CodeRabbit CLI(`coderabbit-review` 에이전트)가 `review_completed`로 끝까지 돌았다(`Plan: Free`, `Seat: not assigned`). 기준은 `origin/dev`이고 변경 19곳 전체를 봤다. 미추적 파일은 에이전트가 직접 읽었다.

유효 5건(Major 1, Minor 2, Nit 2)과 오탐 3건이다.
- Major: `read_within_limit`에서 읽기가 오류로 끝난 바로 그 순간 바깥이 취소되면, `_discard` 등록이 `if not task.done()` 안에만 있어 읽기의 예외가 회수되지 않고 `Task exception was never retrieved`로 asyncio 로그에 글째 실린다(드라이버 오류 글에 호스트나 사용자 이름이 들 수 있어 원칙 V에 걸린다). 에이전트가 스크래치 스크립트로 재현했다. 닿는 길은 생성 전체 한도의 취소와 명령의 Ctrl+C다.
- Minor: `applied`(데이터베이스의 `alembic_version.version_num` 값)가 길이나 글자 검사 없이 문장과 `details`에 실린다. 머리 독스트링의 "뿐"은 뒤 티켓(07~10)이 이름과 주소를 더하면 거짓이 된다.
- Minor: 일지에 "다음" 절이 없다. 일지 34행의 줄바꿈이 빠졌다.
- Nit: `diag_create_command.py` 독스트링의 "점검의 한도 5초 안"은 이제 정리 1초를 더해 6초다. 읽기 태스크 자신이 `CancelledError`로 끝나면 `task.result()`가 바깥으로 올린다(실제 드라이버에서는 드물다).
- 오탐: 프로브 `run.py`의 취소 전 질의 실행 확인 요구(버림 회차의 접속 수 1, 2, 3이 이미 보인다), 같은 파일의 결과 회수 요구(일회용 프로브), `Runner.close()`가 무기한 기다려 `diag create`가 끝나지 않는다는 지적(응답 없는 가짜 서버로 재현하지 못했다. 한도 1초와 정리 1초에 2.01초에 `DatabaseReadTimedOutError`가 올랐고 러너 닫기는 0.00초였다. 취소 키를 주지 않는 가짜라 진짜 블랙홀 네트워크까지는 못 봤다).
- 주장 검증: `asyncio.shield`는 맞다(`waiter cancelled: True`, `inner cancelled: False`). 한도 직전에 끝나는 경우와 정리 중 다시 취소되는 경우의 서술은 코드와 맞다. 티켓의 "최대 6초"는 2.01초 재현으로 맞다. 프로브 README의 "16초쯤"은 이 PC에서 15초였다.
- 참고(06의 몫이 아니다): 05의 연결 점검(`reach_database`)이 같은 가짜 서버에서 한도 5초인데 10초쯤 걸렸다. psycopg가 취소를 기다리는 시간으로 보인다.

판정:
- 고친 것: Major는 `task.add_done_callback(_discard)`를 읽기를 만든 직후로 옮겼다. 같은 순서를 재현하는 시험(`test_읽기가_오류로_끝난_순간_바깥이_취소돼도_그_오류가_로그에_실리지_않는다`)을 먼저 써서 `Task exception was never retrieved`로 빨간 것을 보고 고쳤다. 이 줄을 받치는 변이를 표에 더했다(변이 19개). 머리 독스트링의 "뿐"을 "마이그레이션 번호(데이터베이스에 적힌 값 그대로이고 모양은 거르지 않는다)와 대상이 여럿일 때 점검이 더하는 이름과 주소"로 정직하게 고쳤다. `diag_create_command.py`의 "5초 안"을 "5초와 끊은 읽기를 정리하는 1초 안"으로, 프로브 README의 소요 시간을 15초로 바로잡았고, 일지의 줄바꿈과 "다음" 절을 더했다.
- 남긴 것: `applied`의 모양 검사. 값은 이 설치의 데이터베이스 소유자가 적은 alembic 번호이지 사용자 문서나 접속 정보가 아니고, 사슬 밖의 값은 `migration_unknown`으로만 적힌다. 모양 검사는 명세의 원인 문장(번호를 그대로 싣는다)을 바꾸는 일이라 이 PR에서 하지 않고, 필요하면 07~11이나 따로 정한다. 읽기 태스크 자신이 `CancelledError`로 끝나는 갈래(Nit)는 `_run_checks`가 그 점검을 `timed_out`으로 적고 실제 드라이버에서 드물어 접는다. 오탐 셋은 위 근거로 접는다.
- 새로 쓴 사실 문장(PR 봇 리뷰 때 겨냥할 것): 읽기가 오류로 끝난 순간 바깥이 취소돼도 이제 그 오류가 로그에 실리지 않는다는 문장(시험이 지킨다), 머리 독스트링의 "모양은 거르지 않는다", 프로브 README의 "15초쯤".

## 검증 결과

- 손으로 돌린 전체 검사(`tools/run_checks.py`)는 통과했지만(pytest 1624초) 그 뒤 셀프 리뷰와 PR 직전 리뷰의 반영을 고쳤으므로 낡은 결과다. 커밋 `4f9f9a1b`의 pre-commit이 같은 검사를 처음부터 다시 돌아 모두 통과했다(ruff 점검과 서식, 검사 러너의 열한 가지, 표·줄 구분자·변이 표 검사, 커밋 메시지 검사). pytest는 1354.1초였고 pyright(리눅스 포함)와 `lint-imports`, `check-type-escapes`, `check-instructions`도 초록이다. 변이 표 검사(`tools/mutate.py --staged`)는 통과했다.
- 인용 대조(경고만 내는 훅)는 이 일지의 따옴표 인용 아홉 건을 저장소에서 찾지 못했다고 알렸다. 모두 이미 고친 옛 문구이거나 이 일지의 판정 줄이 새로 쓴 문장이라 저장소에 글자 그대로 없는 것이 당연했다. 후속 커밋에서 따옴표를 걷고 코드 서식이나 풀어 쓴 문장으로 바꿨다.
- 린트와 서식, `uv run pyright`(0 errors), `uv run lint-imports`(계약 둘 유지)는 반영 뒤에도 초록이다. 변이 표 둘(19개, 20개)은 모두 기대대로다.
- `uv run python tools/sibling_overlap.py`는 번호 겹침 없음이다. 병합 순서에 따라 티켓 12(`12-diagnostic-bundle-routes`)와 `src/rag_engine/adapters/diag_create_command.py`, `src/rag_engine/app/create_diag_bundle.py`, `tests/app/test_create_diag_bundle.py`에서, `glossary-release-number-names`와 `src/rag_engine/domain/ports.py`에서 글자 충돌이 날 수 있다.

## 회고

후보 다섯을 냈고 판정은 승인 3, 기각 2, 넘김 0이다. 넘긴 것이 없어 사용자에게 묻지 않았다.

승인(회차를 세는 것 둘, 새 항목 하나):
- `edit-during-precommit`의 8회차. 사건: 백그라운드로 돌린 `tools/run_checks.py`가 도는 동안 셀프 리뷰 두 축과 PR 직전 리뷰의 보고를 받아 소스와 시험을 고쳐, pytest 1624.4초가 든 실행이 고치기 전 상태를 잰 것이 됐다. 이미 열린 항목이 처방한 사건이라 그 항목의 승인 줄에 회차를 더했다(회차 7에서 8, 전부터 chore 배치의 계기다).
- `stale-editor-pyright-diagnostics`의 2회차. 사건: 새 모듈 `diag_database_read.py`를 쓰는 파일을 고칠 때마다 편집기가 `could not be resolved`, `is not defined` 같은 오류를 붙였다. `uv run pyright`는 0 errors였다. 열린 항목의 승인 줄에 회차를 더했다(1에서 2).
- 새 항목 `async-task-exception-lost-on-cancel`(1회차). 사건: `read_within_limit`이 읽기가 오류로 끝난 순간 바깥이 취소되는 갈래에서 읽기의 오류를 회수하지 않아 예외 글이 asyncio 로그로 샐 수 있었고, 셀프 리뷰 두 축은 놓치고 PR 직전 리뷰가 냈다. 층: 이런 갈래는 검사로 못 잡아 `CODING_STANDARDS.md`의 판단 기준 한 줄이며, 더하는 것이라 다섯 번째에 반영한다. 되돌림: PR 하나로 된다. 같은 일을 다룬 항목은 `--search`로 `never.retrieved`, `add_done_callback`, `asyncio.*task`, `예외.*회수`를 찾았으나 없었다.

기각:
- 변이 표의 표지를 짐작해 돌 때마다 어긋난 일(처음 표에서 시험 원문에 든 글 둘, 단언 풀이 줄 셋, 실제 출력과 다른 글 여섯이 걸려 세 바퀴를 더 돌았다). 도구가 `--check`와 `전체 출력: <경로>` 줄로 그 자리에서 알렸고 닫힌 항목(`mutate-marker-discovery`, `mutate-check-new-table-marker-quality`)의 처방이 이번에도 걸렸다. 이미 있는 검사가 알린 것이다.
- 40줄 넘는 heredoc과 하위 폴더로 `cd`하는 명령이 훅에 막힌 일. 훅이 그 자리에서 막고 이유를 알렸다.

일지에만 남기는 것: PR 직전 리뷰의 오탐 세 건과 정리를 기다리는 1초가 명세 "기다리지 않는다"와 어긋나 보이는 점은 위 PR 직전 리뷰 절에 판정과 함께 있다.

만료: `uv run python tools/queue_open_rows.py`(작업 폴더 기준)와 `--ref origin/dev` 둘 다 만료할 항목이 없었다.

## 다음

- 티켓 12는 `CreateDiagBundleDeps`의 새 필수 칸 `schema`(`SchemaRevisionReader`)와 `migration_chain`(마이그레이션 사슬)을 서버 쪽 조립에서 채워야 한다. 서버는 이미 있는 엔진을 쓰므로 `PostgresSchemaRevisionReader(lambda: engine)`로 넣고 `dispose`는 부르지 않는다. 이 PR이 먼저 병합되면 12가 맞추고, 12가 먼저 병합되면 이 PR이 맞춘다. 나중에 병합하는 쪽이 글자 충돌을 푼다.
- 티켓 07~10은 읽기를 `read_within_limit`으로 감싸고, 앞 점검의 태스크를 `asyncio.shield`로 기다려 `table_read_block(연결 결과, 마이그레이션 결과)`로 읽어도 되는지 본다. 대상이 여럿인 문장은 `name_list`, `address_list`, `append_other_problems`로 짓는다. 읽기가 오류로 끝나는 순간 바깥이 취소되는 갈래는 이 PR이 `read_within_limit`에서 닫았다.
- 명세 "층과 의존성"의 "새로 두는 이음매는 둘이다"는 모양 번호를 읽는 포트로 셋이 됐다. 명세 쪽 문장을 고쳐야 한다.
