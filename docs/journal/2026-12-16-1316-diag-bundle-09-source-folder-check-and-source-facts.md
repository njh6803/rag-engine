# diag-bundle 09: 원천 폴더 점검과 원천 칸 · 2026-12-16

`diag-bundle` 티켓 묶음의 아홉째 티켓(`.scratch/diag-bundle/issues/09-source-folder-check-and-source-facts.md`)을 `/implement`로 구현한 세션의 기록이다(Sonnet 5.5 / high). 브랜치는 `feature/09-source-folder-check-and-source-facts`이고 작업은 같은 이름의 워크트리에서 했다. 형제 티켓 07, 08, 10과 티켓 12가 나란히 돌아 `app/create_diag_bundle.py`, `domain/diag_checks.py`, `domain/ports.py`, `tests/app/test_create_diag_bundle.py`, `tests/test_diag_create_command.py`에서 글자 충돌이 날 수 있다.

## 준비

- 새 세션에서 `EnterWorktree`로 워크트리에 먼저 들어가 브랜치를 티켓 이름에 맞췄다. 주 체크아웃에서 브랜치를 따지 않았고 `tidy-checkouts`는 묶음의 첫 세션 몫이라 돌지 않았다. 06 일지 끝의 "다음" 절을 읽고 시작했다.
- 컨텍스트가 한 번 압축되어 중간부터는 요약을 이어받아 일했다.

## 한 일

- 도메인(`domain/diag_checks.py`, `domain/diag_sources.py`): 점검 이름 `sources`, 결과 코드 다섯(`source_unreadable`, `source_path_rejected`, `connector_unavailable`, `connector_error`, `source_sync_unreadable`)과 원인 문장을 더했다(처음에는 묶음 맨 위 칸의 차례 `FactName`과 읽지 못한 칸의 모양 `unavailable_fact`도 여기 더했으나 `dev`가 티켓 10으로 같은 일을 `FACT_ORDER`와 `unavailable`로 먼저 했고, 병합 때 그쪽에 맞추며 걷어 냈다). `diag_sources.py`에 점검의 대상 고르기(`pull_targets`), 가장 최근에 끝난 동기화 보기(`sync_failure_code`), 코드의 차례(`worst_code`), 사실 칸의 허용 목록(`sources_fact`)과 상수 셋(한도 10초, 동시 8, 기록 20건)을 두었다. 포트 `ConnectionChecker`와 `SourceSnapshotReader`는 `domain/ports.py`에 있다.
- 유스케이스(`app/diag_sources.py`, `app/create_diag_bundle.py`, `app/pull_sources.py`): `SourcesCheck`가 원천마다 연결 확인을 한도와 동시 수 아래에서 돌리고, 끊기면 그때까지 본 결과를 낸다. `read_sources`가 두 점검의 결과를 받아 읽어도 되는지 본 뒤 원천을 한 번만 읽고, 점검과 사실 칸이 그 결과를 함께 쓴다. 관리 API의 연결 확인이 쓰던 예외 대응을 `connection_check_code`로 꺼내 둘이 함께 부른다. `_run_checks`는 `(점검들, 사실 칸들, 실패들)`을 돌려준다.
- 어댑터(`adapters/postgres/source_snapshot.py`, `adapters/diag_create_command.py`): `PostgresSourceSnapshotReader`가 `PostgresCatalog`와 `PostgresSyncRecordStore`를 그대로 불러 지운 원천을 빼고 이름 차례로 읽는다. 명령이 이 어댑터와 `EntryPointConnectorRegistry`를 넣고 끝에 `dispose()`를 부른다.
- 설계 결정은 티켓의 `## Comments`에 적었다.

## 검증

- 시험은 구현보다 먼저 썼다. 도메인(`tests/domain/test_diag_sources.py`, `test_diag_source_sentences.py`, `test_diag_checks.py`), 유스케이스(`tests/app/test_diag_sources_check.py`, 가짜는 `tests/support/diag_source_fakes.py`), 서버 시험(`tests/adapters/test_source_snapshot_reader.py`, 테스트 PostgreSQL)을 더하고 점검이 셋이 되고 칸이 하나 늘어 `tests/app/test_create_diag_bundle.py`와 `tests/test_diag_create_command.py`의 기대를 고쳤다.
- 구현 뒤 빨강을 본 적 없는 시험은 변이 표 `.scratch/diag-bundle/probes/diag_sources_mutations.toml`(변이 열셋)으로 확인했다. 표지는 처음에 비워 돌려 `전체 출력:` 파일에서 골랐고 `tools/mutate.py --check`가 통과한다. 셀프 리뷰의 고침(회수 함수 하나로, `_check_code` 없애기, `_sources_fact`의 예외 안전)으로 06이 만든 두 표(`diag_migration_mutations.toml`, `diag_create_mutations.toml`)가 가리키던 글이 바뀌어 그 표의 원문 넷을 고쳤다. 고친 뒤 세 표를 모두 다시 돌려 변이 열셋, 열아홉, 스물이 모두 기대대로 빨개졌다. 마이그레이션 표의 16번은 처음에 표지(`이 릴리스가 모르는 마이그레이션(0007)이 적용돼`)가 출력에 없어 어긋났다(점검이 셋이 되어 시험이 먼저 다른 단언에서 멈춘다). 시험은 같은 이유로 빨갛고, 표지만 그 출력에 찍히는 글(`더 새 릴리스가 쓰던 데이터베이스에 옛 릴리스를 띄웠을 수 있습니다`)로 바꿔 그 변이 하나를 다시 돌려 기대대로임을 보았다.
- 셀프 리뷰의 고침을 모두 반영한 뒤 다시 돌린 것: `uv run ruff format --check .`, `uv run ruff check .`, `uv run pyright`(0 errors), `uv run lint-imports`는 초록이다. 바뀐 길의 시험인 `tests/server/test_admin_pull_source_stuck_calls.py`, `tests/server/test_admin_source_folders.py`, `tests/app`, `tests/domain`, `tests/adapters/test_source_snapshot_reader.py`, `tests/test_diag_create_command.py`는 1552건 통과(1405초)다. 전체 `tools/run_checks.py`는 이 고침 뒤에 다시 돌지 않았고, 커밋이 부르는 pre-commit이 돈다.
- 손으로 돈 전체 검사(`tools/run_checks.py`)는 pytest 7943 통과, 12 실패(2401초)였다. 실패는 `tests/server/test_admin_pull_source_stuck_calls.py`, `test_admin_source_folders.py`, `test_admin_search.py`와 `tests/contract/test_first_round_trip.py`의 시간 한도를 재는 시험이다. 앞의 셋(58건)은 따로 돌리면 모두 통과했다(444초). `test_first_round_trip.py`는 파일을 통째로 돌릴 때마다 실패하는 시험이 달랐고(처음 셋, 다음 하나) 하나만 돌리면 통과했다. 이 변경은 서버의 검색 길을 건드리지 않는다. 다른 세션이 같은 기계에서 돌고 있는 부하 때문으로 본다.

## 셀프 리뷰

범위는 기준 SHA `fc641bc8`(= `origin/dev`), 수정 9개, 미추적 10곳, 커밋 0개다. 표준 축(sonnet·high)과 명세 축이 따로 봤다. 두 축 모두 Critical·Major는 없고, 비동기 취소와 누출은 두 축이 스크래치 스크립트로 직접 돌려 오류 글이 새거나 기다려지지 않은 코루틴이 남는 갈래가 없음을 보였다.

표준 축 보고(Critical·Major 없음, Minor 둘, 냄새 일곱):
- Minor: `_sources_fact`가 `sources_fact(read.snapshots)`를 `try` 밖에서 지어, 이 호출이 예외를 내면 `_run_checks`의 `.result()`가 올려 묶음이 안 써진다("묶음은 늘 쓴다"와 어긋난다).
- Minor: 생성 전체의 한도가 찼을 때의 시험이 읽기 취소(`sources.cancelled`)를 보지 않는다.
- 냄새: 버려둔 태스크의 오류를 회수하는 같은 함수가 셋이다(`create_diag_bundle._retrieve`, `diag_sources._retrieve`, `diag_database_read._discard`, Duplicated Code). `PullSources._check_code`가 `connection_check_code` 한 줄 위임뿐이다(Middle Man). `_check_sources`와 `_sources_fact`가 원천 로직인데 `create_diag_bundle.py`에 있다(Feature Envy/Divergent Change). `_run_checks`의 `sources`, `sources_run`, `sources_read`, `sources_fact_task`(Mysterious Name). 원천 폴더 코드 다섯이 세 표에 따로 열거된다(Repeated Switches). `create_diag_bundle`의 다섯 한도 인자를 곧바로 `_Limits`로 묶는다(Data Clumps). `SOURCE_CHECK_LIMIT_SECONDS=10.0`이 어댑터의 `REQUEST_CALL_TIMEOUT_SECONDS=10.0`을 글자로 복사했다(Duplicated Code).
- 주장 검증: 일지 "다음"의 "넷이 됐다"는 틀렸다(명세 둘, 06의 모양 번호 포트, 09의 둘로 다섯). 티켓은 `[x] 검사 넷이 초록`인데 일지는 전체 시험 12건 실패라고 적었다. `source_snapshot.py` 독스트링의 "취소하면 연결이 돌아온다(마이그레이션 읽기와 같다)"는 유추다(프로브는 단일 질의를 쟀고 이 어댑터는 질의가 여럿이며 취소 뒤 풀 연결 수를 보는 시험이 없다).

명세 축 보고(Critical·Major 없음. 원인 문장 다섯, 결과 코드 차례, `details`, 칸 이름과 차례, 20건, 허용 목록, 한도, 비밀 시험 셋은 명세와 글자 그대로 같았다):
- (a) 마이그레이션 읽기가 `timed_out`이나 `internal_error`일 때도 원천 점검과 칸이 `blocked_by_migration`이어야 한다는 시험이 없다(원천 쪽은 모양 번호 없음과 옛 번호 둘뿐). 새 어댑터가 한도로 끊겼을 때 연결을 돌려주는지 보는 시험이 없다. 한도가 지난 뒤 늦게 끝난 연결 확인의 결과가 쓰이지 않는지 원천 쪽에서 보지 않는다.
- (b) 범위 넘침 없음.
- (c) 티켓 8번 체크와 일지의 12건 실패가 어긋난다(실패에 든 `test_admin_pull_source_stuck_calls.py`는 이 변경이 꺼낸 `connection_check_code`의 길을 잰다. 부하 탓이라는 근거는 홀로 돌려 통과한 것뿐이다). Comments 10의 "두 시험의 가짜"는 거짓이다(`FakeSources`와 `FakeConnections`를 쓰는 곳은 `test_create_diag_bundle.py`뿐이고 명령 시험은 실제 명령을 돌린다). Comments 1의 `asyncio.shield`와 `add_done_callback` 주장은 시험도 변이도 없고, 변이 표 머리가 "읽은 결과를 두 소비자가 함께 쓰는 길"을 깨뜨려 본다고 썼는데 그런 변이가 없다. `_sources_fact`의 `try` 밖 호출(표준 축과 같다). `domain/diag_checks.py` 머리가 이름을 "대상이 여럿일 때 점검이 더하는" 값이라 썼는데 원천 문장은 대상이 하나여도 이름이 든다.
- (d) 되살아나거나 막히는 전이는 없다. 지나가며 본 것: 운영자가 대기 중 동기화를 취소하면(`SYNC_CANCELLED`, `FAILED` 기록) 그것이 "가장 최근에 끝난 동기화"가 되어 앞의 `source_unreadable` 실패를 가린다. `queued` 등이 20건 넘게 쌓이면 끝난 기록이 창 밖에 있어 `source_sync_unreadable`을 놓친다.

판정(이 턴에 정함):
- 고친다: `_sources_fact`의 예외 안전(`internal_error`로 바꾸고 시험), 회수 함수 셋을 하나로(`diag_database_read`의 것을 공개해 둘이 쓴다), `_check_code`를 없애고 두 호출 자리에서 `connection_check_code`를 바로 부른다, 마이그레이션 읽기가 `timed_out`·`internal_error`일 때의 시험, 어댑터를 한도로 끊고 연결을 돌려받는 서버 시험, 한도가 지난 뒤 늦게 끝난 연결 확인의 시험, 읽기 취소를 보는 시험, 원천 한도가 어댑터 호출 한도와 같은 값임을 보는 시험, 일지의 "넷"과 티켓 Comments 10과 `shield` 서술과 변이 표 머리와 `diag_checks.py` 머리의 낡은 말.
- 남긴다: `_check_sources`와 `_sources_fact`의 자리(`_blocked`, `_read_timed_out`이 `create_diag_bundle.py`에 있어 옮기면 그 둘도 옮겨야 한다. 07, 08, 10이 같은 모양을 더하면 그때 공유 자리를 정한다). `_run_checks`의 변수 이름(Nit). 원천 폴더 코드 다섯이 세 표에 열거되는 것(`assert_never`와 시험이 빠진 곳을 막는다). `_Limits`로 묶는 것(공개 인자는 명세가 정했고 `_Limits`는 내부 묶음이다). 취소된 동기화가 이전 실패를 가리는 것과 20건 창 밖의 끝난 기록(명세 "가장 최근에 끝난 동기화"의 글자대로이고, 티켓 Comments에 알려진 한계로 적는다). 전체 시험 12건 실패의 원인 판정(아래 검증 결과 절에 근거와 한계를 적는다).

고친 결과(위 "고친다" 줄을 모두 반영했다): `_sources_fact`는 `sources_fact(...)` 호출을 `try`로 감싸 예외가 나면 `{"unavailable": "internal_error"}`를 적고 시험이 본다. 오류 회수 함수는 `diag_database_read.discard_outcome` 하나로 모았다. `PullSources._check_code`는 없애고 두 호출 자리가 `connection_check_code`를 바로 부른다. 새 시험: 마이그레이션 읽기가 한도를 넘기거나 오류일 때 `blocked_by_migration`, 늦게 오류를 내는 연결 확인이 로그에 새지 않음, 총 한도 뒤 `sources.cancelled == 1`, 한도로 끊은 읽기가 연결을 돌려줌(서버 시험), `SOURCE_CHECK_LIMIT_SECONDS == REQUEST_CALL_TIMEOUT_SECONDS`. 낡은 말(일지의 "넷", 티켓 Comments 1·10, 변이 표 머리, `diag_checks.py` 머리)은 고쳤다.

PR 직전 리뷰에 밀 새 사실 문장: (1) 티켓 Comments 1: `asyncio.shield`는 한쪽 소비자가 취소돼도 읽기가 취소되지 않게 하고 이 줄을 겨냥한 시험은 없다. (2) 같은 곳: `discard_outcome`이 읽기가 오류로 끝난 순간 두 소비자가 끊겨도 오류 글이 로그에 실리지 않게 한다. (3) `source_snapshot.py` 독스트링: 읽는 호출을 취소하면 풀이 빌려 준 연결이 돌아오고 서버 시험이 본다. (4) 티켓 Comments 11: 알려진 한계 둘. (5) 위 검증 절의 부하 판정(12건 실패는 따로 돌리면 통과하는 시간 시험이라는 것).

## PR 직전 리뷰

`coderabbit-review` 에이전트가 CodeRabbit CLI(0.7.5, Free, 좌석 없음)를 끝까지 돌렸다(`review_completed`). Critical·Major는 없고 CodeRabbit 지적 1건, 에이전트가 더한 Minor 3건이다. 시험은 돌리지 않고 읽기만 했다. 밀어 준 주장 넷(shield와 `discard_outcome`, 취소하면 풀 연결이 돌아옴, 전체 한도가 차도 본 원천의 결과가 남음, 사실 칸에 비밀이 실리지 않음)은 코드로 확인됐다. 에이전트는 `shield`가 없어도 `discard_outcome`가 오류를 회수하므로 `shield`는 방어를 겹친 것이라고 보았다(티켓이 이 줄을 겨냥한 시험이 없다고 적은 것과 같다).

판정:
- 남긴다(Minor): 최근 20건 창 밖의 끝난 기록을 놓침(CodeRabbit 지적). 이미 티켓 Comments 11의 (나)로 적은 알려진 한계이고 명세 "가장 최근에 끝난 동기화"와 "최근 스무 건"의 글자대로다. 놓치는 쪽이 점검이 문제를 덜 말하는 방향이다.
- 남긴다(Minor): 문제를 찾은 원천과 보지 못한 원천이 함께 있을 때 문장에 보지 못한 원천이 안 나옴. 원인 문장은 명세가 글자까지 정했고(명세 축이 글자 그대로 같음을 확인) 보지 못한 원천은 `details.unchecked`와 목록의 `timed_out`에 있다.
- 남긴다(Minor): `failure_code`와 `skipped`·`not_accepted`·`failed`의 키를 사실 칸이 거르지 않음. `SyncRecord`의 독스트링이 이 키와 실패 사유를 닫힌 코드로만 쓴다고 정한 계약(원칙 V, source-sync 명세)이고 쓰는 자리가 그 계약을 지킨다. 읽는 쪽에서 다시 거르면 새 사유를 더할 때마다 이 목록을 함께 고쳐야 한다.
- 고친다(Minor): 엔진 공유 주석. `PostgresSourceSnapshotReader` 독스트링에 서버 조립이 공유 엔진을 넘기면 `dispose()`를 부르지 않는다고 한 줄 더했다(주석만 바뀜).

## 병합 충돌 풀이

PR을 열기 전에 `origin/dev`로 rebase했다. `dev`는 티켓 12(#203)와 10(#204)이 병합되어 있었다. 충돌은 `create_diag_bundle.py`(열둘), `diag_create_command.py`(셋), `ports.py`, `test_create_diag_bundle.py`(셋), `test_diag_create_command.py`, 대기열 항목 `stale-editor-pyright-diagnostics.md`였다. 풀이:

- 사실 칸: 티켓 10이 같은 일(칸의 차례, 읽지 못한 칸의 모양)을 `FACT_ORDER`, `unavailable`, `diag_activity.FactName`으로 먼저 했다. 먼저 병합된 쪽을 따라 이 PR의 `diag_checks.FactName`과 `unavailable_fact`를 걷어 냈다. 칸 이름은 문자열이고 `sources`는 `SOURCES_FACT`로 `FACT_ORDER`의 자리를 쓴다.
- `_run_checks`는 두 쪽의 일을 합쳤다(활동 칸 셋과 원천 칸 하나가 함께 돌고 한도가 차면 모두 `timed_out`으로 적는다).
- 대기열 항목은 `dev`가 이미 3회차까지 올려 두어 이 PR의 사건은 4회차가 된다(위 회고 절의 "3회차"는 병합 전의 셈이다).
- `dev`가 이미 깨져 있었다: `server/app.py`가 `CreateDiagBundleDeps`를 만들며 `activity`를 빠뜨렸다(티켓 12와 10을 따로 병합한 결과). `uv run pyright`가 짚어 이 PR이 `activity`와 `sources`, `connectors`를 함께 채웠다.
- 변이 표 셋의 원문 세 곳이 합친 코드와 어긋나 고쳤고 `--check`가 여덟 표 모두 통과한다.

PR을 연 뒤 봇 회차를 기다리는 사이 `dev`에 티켓 07(#208)과 #207, #206이 병합되어 `origin/dev`를 이 브랜치에 병합했다(리베이스가 아니라 병합 커밋이다. 이미 푸시한 브랜치라서다). 충돌은 `create_diag_bundle.py`(열), `diag_checks.py`(아홉), `diag_create_command.py`(넷), `server/app.py`(하나)와 시험 여섯 파일이었다. 풀이:

- 점검은 명세의 차례(`database`, `migration`, `index`, `sources`)로 넷이 됐다. `CheckName`과 `CHECK_SCREEN_NAMES`의 선언 차례도 `index`가 `sources`보다 앞이다. 처음에 반대로 합쳤다가 `test_점검의_차례는_…`가 빨개져 바로잡았다.
- 티켓 07의 `_read_knowledge_bases`와 `_check_index`, 사실 칸 `knowledge_bases`를 그대로 살리고 원천 읽기와 나란히 돌린다. 생성 전체의 한도가 차면 기다리는 목록과 취소 목록 모두에 두 태스크(`knowledge_bases`, `index`)가 든다. 사실 칸의 차례(`FACT_ORDER`)는 `knowledge_bases`가 `sources`보다 앞이다.
- 명령은 티켓 07이 `_SharedEngine`으로 엔진을 하나만 만들어 나눠 쓰고 끝에 한 번 닫는다. 그래서 이 PR이 어댑터마다 `dispose`를 부르던 중첩 `try`는 걷고, `PostgresSourceSnapshotReader`도 같은 엔진을 쓴다(아래 "다음"의 엔진 줄은 이 병합으로 풀렸다).
- `CreateDiagBundleDeps`는 `sources`, `connectors`, `knowledge_base_reports`를 모두 가진다. `diag_checks.cause_sentence`는 `sources`와 `knowledge_bases`·`reindex_reasons`·`other_knowledge_bases`를 함께 받는다.
- 점검이 둘에서 넷으로 늘어난 것을 세던 시험의 기대(`[TIMED_OUT] * 4`, 네 점검의 이름과 코드, `len(checks) == 4`)와 변이 표 `diag_create_mutations.toml`의 두 변이(기다리는 목록을 한 줄로 적은 원문)를 고쳤다. `tools/mutate.py --check`는 아홉 표 가운데 이 PR이 건드린 다섯과 나머지 넷 모두 통과했다.
- 스태시에 둔 리뷰 반영(아래 "PR 봇 회차")은 병합 도중에는 적용할 수 없어, 스태시의 차이를 읽어 병합한 코드에 손으로 옮겼다.
- 봇 회차를 기다리는 사이 `dev`에 그룹과 지식베이스를 UUID로 받는 변경(group-kb 02, #211)이 병합되어 한 번 더 병합했다. `pull_sources.py`와 `ports.py`가 이 PR과 같은 파일이었지만 글자 충돌은 없었다. `uv run pyright`, `ruff check`, `lint-imports`가 초록이고 진단 점검과 원천 연결 확인을 지나는 시험 358건(`tests/domain`, `tests/app`의 진단 시험, `test_source_snapshot_reader.py`, `test_admin_diag_bundles.py`, `test_admin_pull_sources.py`, `test_diag_create_command.py`)이 통과했다.

## 회고

후보 여섯, 승인 1, 기각 5, 넘김 0이다. 사용자에게 넘긴 것은 없다. 대기열을 찾은 결과 만료할 항목은 없었다.

- 승인(회차를 더함): 편집기가 붙이는 낡은 pyright 진단. 사건은 새 모듈 `diag_sources.py`와 `source_snapshot.py`를 쓰는 파일을 고칠 때마다 편집기가 `partially unknown` 오류를 붙였고 `uv run pyright`는 0 errors였던 것이다(편집기가 이 워크트리가 아닌 주 체크아웃을 읽은 낡은 진단). 층은 지침 한 줄이고 진단 자체는 검사로 옮길 수 없다. 기존 열린 항목 `stale-editor-pyright-diagnostics`에 3회차를 더했다(병합 뒤 4회차. 더하는 것이라 다섯 번째에 반영한다. 지금 반영하지 않는다).
- 기각: 새 변이 표가 아니라 06의 변이 표 하나에서 표지(`이 릴리스가 모르는 마이그레이션(0007)이 적용돼`)가 점검이 셋이 되며 출력에서 사라져 어긋난 것. 코드를 고친 뒤 표를 다시 돌리라는 지침(`mutation-rerun-after-code-fix`가 낸 구현 지침)대로 다시 돌려 그 자리에서 잡았고 고쳤다. 지침을 지켰고 지침이 잡았으므로 새 후보가 아니다.
- 기각: 영어로 쓴 도구 호출 사이의 문장을 훅이 알렸다. 이미 있는 훅이 그 자리에서 알렸다.
- 기각: 여러 명령을 한 줄로 이은 Bash 호출을 워크트리 가드가 거부했다. 가드가 그 자리에서 막았고 명령을 나눠 돌렸다.
- 기각: 셀프 리뷰가 문서의 낡은 말과 틀린 주장(일지의 "넷", 티켓 Comments 10의 "두 시험의 가짜", 근거 없는 `shield` 서술)과 회수 함수의 중복을 잡았다. 리뷰가 잡도록 둔 기준(`code-review`의 주장 검증 목록, smell baseline)이라 리뷰가 제 몫을 한 것이다.
- 기각(일지에만): 전체 `tools/run_checks.py`에서 시간 한도를 재는 시험 12건이 부하로 실패한 것(따로 돌리면 통과). 부하 시간 시험 종류는 사용자가 닫은 채 두기로 한 종류라(2026-11-15) 새 사례는 일지에만 적는다.

## PR 봇 회차

PR #205의 첫 회차다. 검사 열셋(`verify` 포함)이 모두 통과했다. `claude-review`는 "지적 없음"이었고 CodeRabbit(Finished)은 Minor 하나를 냈다.

- 고친다(CodeRabbit Minor, `create_diag_bundle.py`): 사실 칸 `sources`를 짓다 예외가 나면 칸은 `internal_error`로 적히지만 `CheckFailure`가 로그에 남지 않았다. 명세 "점검의 한도"가 `internal_error`로 끝난 사실 칸도 이름과 예외의 클래스 이름을 로그에 남기라고 정했으므로 명세 누락이다. `_sources_fact`가 `FactOutcome`(값과 실패)을 내게 하고 칸을 짓다 난 예외만 `CheckFailure(CheckName.SOURCES, <클래스 이름>)`으로 싣는다. 읽는 일의 오류는 같은 읽기를 쓰는 원천 폴더 점검이 이미 실패로 남기므로 두 번 싣지 않는다. 시험(`test_사실_칸을_짓다_예상하지_못한_오류가_나도_…`)이 `created.failures`와 예외 글이 묶음에도 없는 것을 본다. 고치기 전에 그 단언이 빨강인 것을 보았고, 변이 표 11번의 원문을 새 반환 꼴에 맞춰 다시 돌려 기대대로임을 보았다.

둘째 회차(병합 커밋을 푸시한 머리 `507db7b1`): 검사 열셋이 모두 통과했다. CodeRabbit은 `53c8893`부터 `507db7b1`까지를 보고 새 지적 없이 끝났고, `claude-review`(이 PR에서 둘째 회차)는 Critical·Major 없이 둘을 냈다. 둘째 회차는 Critical·Major만 고치므로 둘 다 고치지 않고 PR 코멘트에 이유를 남겼다.

- 남긴다(Minor): `_run_checks`가 기다릴 목록(`asyncio.wait`), 취소할 목록(`pending`), 점검 차례(`named`)를 따로 손으로 적어 태스크를 더할 때 셋을 모두 고쳐야 한다. 지금 고치면 티켓 08이 같은 자리를 고치는 변경과 글자 충돌이 커지고, 이 PR의 범위(점검 하나와 사실 칸 하나)를 넘는 정리다. 티켓 08이 병합된 뒤 한 번에 묶는 것이 맞아 아래 "다음"에 적는다.
- 남긴다(Nit): `SourcesCheck.run`이 상태를 바꾸면서 결과도 돌려준다(CQS). 끊겼을 때 `partial_result`가 그 상태를 읽는 설계이고 독스트링에 이유가 적혀 있다.

## 다음

- 티켓 08 병합 뒤: `create_diag_bundle._run_checks`의 기다릴 목록, 취소 목록, 점검 차례 `named`를 태스크 묶음 하나에서 만들어 세 목록이 같은 출처를 쓰게 정리한다(`claude-review`의 Minor). 08이 `embedding`, `reranker`를 같은 자리에 더하므로 그 뒤에 해야 글자 충돌이 크지 않다.
- 서버 조립(`server/app.py`)은 이 PR이 `activity`, `sources`, `connectors` 셋을 모두 채웠다(`PostgresDiagActivityReader(lambda: engine)`, `PostgresSourceSnapshotReader(lambda: engine)`, 서버가 이미 가진 `registry`). 공유 엔진이라 `dispose`는 부르지 않는다. 티켓 10(#204)과 12(#203)가 따로 병합되어 `origin/dev`의 `CreateDiagBundleDeps` 호출이 `activity`를 빠뜨린 채였다(`uv run pyright`가 그 자리를 짚었다).
- 티켓 08은 `_run_checks`가 돌려주는 `facts`(칸 이름 문자열로 고른 칸, 차례는 `FACT_ORDER`)와 `read_sources`나 `_read_knowledge_bases`처럼 연결·마이그레이션 결과를 받아 읽는 길을 같은 모양으로 쓴다. 점검은 이제 넷(`database`, `migration`, `index`, `sources`)이고 08이 `embedding`, `reranker`를 `index`와 `sources` 사이에 끼운다. `_run_checks`의 기다리는 목록과 취소 목록, 점검 차례(`named`)가 같은 자리다.
- 명세 "층과 의존성"의 "새로 두는 이음매는 둘이다"는 모양 번호를 읽는 포트(06)에 이어 연결 확인 포트와 원천을 읽는 포트가 더해져 다섯이 됐다. 명세 쪽 문장을 고쳐야 한다.
- 명령의 엔진은 티켓 07의 `_SharedEngine`이 하나로 모아 쓴다. 뒤 티켓이 읽는 어댑터를 더하면 `engine.get`을 넘기고 `dispose`는 부르지 않는다.
