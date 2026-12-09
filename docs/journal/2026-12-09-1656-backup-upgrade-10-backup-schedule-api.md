# backup-upgrade 10: 백업 예약을 다루는 관리 API 일곱 · 2026-12-09

`backup-upgrade` 티켓 묶음의 열째 티켓(`.scratch/backup-upgrade/issues/10-backup-schedule-api.md`)을 `/implement`로 구현한 세션의 기록이다(Sonnet 5.5 / high). 브랜치는 `feature/10-backup-schedule-api`이고 작업은 같은 이름의 워크트리에서 했다. 09, 15와 나란히 도는 세션 가운데 하나다.

## 한 것

- **도메인.** 오류 코드 `backup_schedule_not_found`(404)와 `backup_schedule_name_taken`(409)을 더했다(`PROBLEM_ERROR_CODES`는 마흔둘). `domain/backup_schedules.py`에 예약 엔티티와 이름 꼴 `^[a-z0-9][a-z0-9-]{0,31}$`, 예약된 이름(`now`, `command`), 보관 개수의 범위(1에서 100, 기본 7)를 뒀다. 실패 기록의 `BackupFailureDetail`이 `schedule_id`도 읽는다.
- **포트와 어댑터.** `BackupScheduleStore`에 `list_all`(이름을 글자 코드 순서로), `lock_by_name`(행 잠금), `add`(같은 이름이면 `BackupScheduleNameTakenError`), `update`, `delete`를 더했다. `JobQueue.list_unrecorded_backup_failures`는 실패 기록을 쓰지 못해 옵션 칸에 표시를 달고 실패로 닫힌 예약의 작업을 읽는다.
- **유스케이스.** `app/backup_schedules.py`가 만들기, 고치기, 켜기, 끄기, 지우기, 일정 미리 보기를 맡는다. 일정 검사는 가져오는 원천과 같은 `ScheduleCalculator`이고 틀리면 `InvalidInput`(종류 `invalid_schedule`)이다. `app/list_backup_schedules.py`는 폴더의 파일 가운데 꼬리가 예약의 이름인 것만 열어 머리 정보나 실패 기록의 예약 ID로 그 예약의 것을 가르고, 다 된 백업의 수와 가장 최근 기록을 센다.
- **서버.** `server/admin_backup_schedule_api.py`가 경로 일곱을 `/api/v1/admin/` 아래에 연다. 이름 꼴은 경로 인자 네 곳과 만드는 본문의 `name`에 `pattern`으로 걸려 `openapi.json`에 실렸다. `now`와 `command`는 값을 보는 검사로 거절한다. 권한 표에 일곱 줄(`manage_backups`, 쿠키 요청의 시스템 관리자만)을 더했고 `OPERATION_COUNT`는 49에서 56이다. 화면의 API 코드와 오류 문구(`web/apps/admin/api/failure/messages.ts`), 타입 시험의 목록(`contract.test-d.ts`)도 같이 맞췄다.
- **시험.** `tests/server/test_admin_backup_schedules.py`가 실제 HTTP 서버와 테스트 PostgreSQL로 일곱 경로의 성공과 오류, 이름 검사, 다음 실행 시각의 전이(만들기, 끄기, 켜기, 일정 고치기), 목록의 수와 마지막 기록(옛 예약의 같은 이름 백업, 만드는 중인 파일, 읽지 못하는 머리 정보, 실패 기록을 쓰지 못한 작업), 권한(쿠키와 토큰)을 본다.
- **변이.** `.scratch/backup-upgrade/probes/schedule_api_mutations.toml`이 열두 변이를 담는다. 시험이 처음부터 초록이던 자리(다음 실행 시각의 전이, 이름 검사, 백업 수를 가르는 기준, 토큰 요청 거절, 이름 차례)를 소스를 바꿔 빨강이 되는지 본다.

## 정한 것(명세에 침묵한 자리)

- 만들기, 고치기, 켜기, 끄기의 응답은 칸 다섯(이름, 일정, 보관 개수, 켜짐, 다음 실행 시각)이고 백업의 수와 마지막 기록은 목록에만 있다. 목록 응답에는 일정을 읽는 시간대 이름(`timezone`) 칸을 더했다. 화면이 UTC를 그 시간대로 바꿔 보이기 위해서다.
- 고치는 본문의 `schedule`이 `null`이면 보내지 않은 것으로 센다. 빈 본문도 200이고 아무것도 바꾸지 않는다.
- 이미 켜진 예약을 다시 켜도 200이고 다음 실행 시각은 그대로다. 이미 꺼진 예약을 끄는 것도 같다.

## 셀프 리뷰(`/code-review`, base `b5cb48b`, 수정 15개와 미추적 6개, 커밋 0)

### 표준 축의 지적과 판정

- 확정, 정렬 기준. `BackupScheduleStore.list_all`이 이름을 데이터베이스 기본 정렬로 가렸다. `operator_store.py`의 `list_accounts`가 같은 문제를 이미 적어 두었다. 예약 이름에는 `-`가 들어갈 수 있으므로 `sa.collate(name, "C")`로 고정하고, 시험 데이터베이스(`en_US.utf8`)에서 `a-c`와 `ab`의 차례가 갈리는 것을 확인해 시험을 더했다.
- 확정, 불리언 플래그 인자. `set_enabled(name, *, enabled, ...)`를 `enable`과 `disable` 둘로 쪼갰다.
- 냄새, 쓰는 곳이 없는 `find_by_name`(포트와 어댑터)을 지웠다. `_next_run`은 계산기를 넘기기만 해서 안으로 풀었다. `_owned_records`는 `BackupStem.schedule_name`이 하는 판정을 직접 쓰던 것을 그 속성으로 바꿨다. 목록의 항목 응답은 예약 응답을 이어 다섯 칸의 되풀이를 없앴다(생성된 계약 파일은 그대로다).
- Nit, 시험의 `_seven(world)`가 쓰지 않는 인자를 받던 것을 `_seven_requests()`로 고쳤고, 독스트링의 "422 `invalid_schedule`"은 코드가 `validation_error`이고 `invalid_schedule`이 종류라는 말로 맞췄다.

### 명세 축의 지적과 판정

- 수용 기준에서 빠진 것과 범위를 넘은 것은 없다고 보고됐다. 오류 코드 수(42)와 `OPERATION_COUNT`(56), 변이 표의 원문 한 번씩 있음, 앞 티켓의 미래형 문장 잔존 0도 확인됐다.
- 일정 확인(티켓 11)이 켜진 예약을 읽은 뒤 `disable`이 먼저 끝나면, 일정 확인이 꺼진 예약에 다음 실행 시각을 다시 적어 목록의 꺼진 예약이 빈 값이 아닌 시각을 낼 수 있다. 이 티켓의 API는 저장된 값을 그대로 낸다. 받는 쪽인 티켓 11의 수용 기준에 켜진 예약에만 적는다는 조건(`enabled` 조건이나 행 잠금)를 더해 넘겼다. 11은 10을 Blocked by로 갖는다.
- `now`를 잠금을 잡기 전에 읽으므로 잠금을 오래 기다린 `enable`은 기다린 만큼 낡은 시각에서 다음 때를 센다. 영향이 작아 남겼다.
- 폴더가 없을 때 목록이 500이라는 지적은 08의 `list_backups`와 같은 모양이고 설정이 뜰 때 폴더를 확인하는 선례를 따른 것이라 남겼다. 시험은 폴더가 없어도 만들기, 고치기, 지우기가 되는 것(`test_백업_폴더가_없어도_예약을_만들고_고치고_지울_수_있다`)을 본다.

### 고친 것

- 위 확정 둘, 냄새 넷, Nit 둘.
- 새로 쓴 사실 문장(PR 직전 리뷰에 밀 주장):
  - `domain/ports.py`의 `list_all` 독스트링 "모든 예약을 이름의 차례(글자 코드 순서)로 낸다."
  - `adapters/postgres/backup_schedule_store.py`의 주석 "데이터베이스의 기본 정렬은 구두점을 건너뛰어 `a-c`와 `ab`의 차례가 기계마다 달라질 수 있다."
  - `app/backup_schedules.py`의 독스트링 "일정이 틀리면 422(종류 `invalid_schedule`)".
  - 티켓 11의 새 수용 기준 "일정 확인이 켜진 예약을 읽은 뒤 관리 API의 `disable`이 먼저 끝나면 … 꺼진 예약에 시각을 다시 적어 … 빈 값이 아니게 낼 수 있다".

### 남긴 것과 이유

- `is_reserved_name` 한 줄 함수(Speculative Generality 약함). 호출처는 하나지만 이름이 예약어 규칙을 말해 준다. 판단 항목이라 남겼다.
- `BackupSchedules._check`와 `pull_sources._check_schedule`의 닮은 꼴, `_header_names`와 `_failure_names`의 닮은 꼴(Duplicated Code). 앞은 서로 다른 층의 유스케이스가 각자 예외 종류를 고르는 자리이고 뒤는 읽는 대상(머리 정보와 실패 기록)과 예외가 달라 공통으로 뽑으면 인자가 더 늘어난다. 판단 항목이라 남겼다.
- 위 명세 축의 둘(`now`를 잠금 앞에서 읽음, 폴더가 없을 때 목록이 500).

### 다시 돌린 명령과 결과

- `uv run ruff check .`과 `uv run ruff format`: 통과. `uv run pyright`: 0 오류. `uv run lint-imports`: 계약 2 지킴.
- `uv run python tools/export_openapi.py`: 계약 파일 그대로.
- `uv run pytest tests/server/test_admin_backup_schedules.py tests/server/test_permission_table.py tests/server/test_openapi_contract.py tests/domain/test_errors.py`: 136 통과.
- `uv run python tools/mutate.py .scratch/backup-upgrade/probes/schedule_api_mutations.toml`: 열두 변이 모두 기대대로 빨강(고친 뒤에 다시 돌렸다).
- `uv run python tools/run_checks.py`: 7345 통과, 2 실패. 하나는 내가 파이썬 `write_text`로 고친 티켓 두 파일과 변이 표가 CRLF로 저장된 것(`test_이_저장소의_추적_파일에_날것_줄_구분_문자가_없다`)이라 바이트로 LF로 되돌렸다. 다른 하나(`test_admin_document_overall_status`의 `test_작업자를_단계마다_멈추면_…`)는 전체 실행에서 httpx 접속 오류로 한 번 빨갰고, 두 시험을 홀로 돌리면 38개 모두 통과한다(병렬 부하 아래의 서버 접속 오류로 본다. 이 티켓의 변경과 겹치는 코드가 없다).
- 첫 커밋 시도에서 pre-commit의 변이 표 검사가 둘을 막았다. 하나는 변이 표의 표지 넷이 pytest의 단언 풀이 줄이나 호출 토막이라 고른 단언이 빨개졌다는 표지가 되지 못한다는 것이다. 단언 메시지에 받은 상태 코드나 수를 싣고(`이름으로 받았다(상태 201)` 꼴) 표지를 그 값이 든 문구로 바꿔, 네 변이를 다시 돌려 모두 빨강을 확인했다. 다른 하나는 `app.py`에 `CronsimScheduleCalculator(ZoneInfo(settings.schedule_timezone))`를 한 번 더 쓰는 바람에 source-sync의 변이 표(`.scratch/source-sync/probes/schedule_mutations.toml`)의 원문이 두 번 나온 것이다. 계산기를 변수 하나로 만들어 두 곳이 쓰게 해 원문이 한 번이 되게 했다.

## PR 직전 리뷰(CodeRabbit CLI, 커밋 `16cef35`)

CLI가 끝까지 돌아 파일 24개를 보고 지적 0건으로 마쳤다(좌석은 배정되지 않은 무료 계정이었지만 리뷰는 끝까지 돌았다). 대체로 넘기는 `bug-perf-review`와 `/security-review`는 돌리지 않았다. 밀어 둔 새 문장 넷(`list_all` 독스트링, 정렬 주석, `validation_error`와 `invalid_schedule` 독스트링, 티켓 11의 새 수용 기준)은 리뷰어가 코드와 맞대어 틀린 데가 없다고 보고했다. 정렬 주석의 `a-c`와 `ab`는 리뷰어는 재지 않았고, 이 세션이 시험 데이터베이스(`en_US.utf8`)에서 `'a-c' < 'ab'`가 기본 정렬은 거짓이고 `C` 정렬은 참인 것을 `psql`로 쟀다.

리뷰어가 읽다가 본 사소한 둘은 고치지 않고 남겼다. 하나는 PATCH에서 `schedule`과 `retention`을 모두 빼거나 `null`로 보내면 `updated_at`만 바뀐다는 것이다. `null`이 보내지 않은 것과 같다는 것은 이 세션이 정한 설계이고(위 "정한 것") 명세는 막지 않는다. 다른 하나는 목록이 데이터베이스 읽기와 폴더 훑기를 따로 해 서로 다른 순간의 값이라는 것인데, 백업의 수와 마지막 기록은 근사치로 충분하다.

## 회고

후보 셋을 냈다. 승인 하나, 일지에만 남김 둘(기각 하나, 받아들여 닫은 종류의 새 사례 하나), 넘김 없음. 만료할 항목은 없다(`tools/queue_open_rows.py`를 그대로와 `--ref origin/dev`로 돌렸다).

- **승인, 작업 사본의 CRLF가 전체 검사의 끝에서야 보였다.** 사건: 티켓 10과 11, 변이 표를 Bash의 `uv run python`에서 `Path.write_text`로 고쳐 셋이 CRLF가 됐고, 24분 25초 걸린 `tools/run_checks.py`의 `test_이_저장소의_추적_파일에_날것_줄_구분_문자가_없다`가 마지막에 알렸다. 같은 검사 `tools/check_line_separators.py`는 손으로 치면 몇 초다. 층: 검사는 이미 있고(`check_line_separators`), 빠진 것은 그 검사를 일찍 부르는 계기다(훅). 되돌림: PR 하나로 된다. 반영은 하지 않고 대기열의 열린 항목 `crlf-found-only-by-full-pytest`에 13회차를 더했다(이 항목은 닫힌 `crlf-from-script-edits`의 12회차로 열렸고 더하는 것이라 다섯 번째에 반영한다. 이미 chore 배치 조건이다). 이번 사건은 편집 도구가 아니라 Bash 스크립트가 만들어 항목이 처방한 Write·Edit 뒤의 훅만으로는 닿지 않는다는 문장을 항목 본문에 더했다.
- **일지에만 남김, 전체 실행의 접속 오류 한 번.** `tests/server/test_admin_document_overall_status.py::test_작업자를_단계마다_멈추면_…`가 전체 실행에서 httpx 접속 오류로 빨갰고 홀로 돌리면 통과했다. 부하에서만 빨간 시간 시험의 종류를 받아들여 닫은 상태라(사용자가 2026-11-15에 다시 열지 않기로 했다) 새 사례는 일지에만 적고 항목을 쓰지 않는다.
- **기각, 워크트리 가드의 거절 둘.** 워크트리 세션이 `git`을 복합 명령에 넣었다가 앱의 가드가 거절해 명령을 나눠 다시 쳤다. 가드가 그 자리에서 막았고 손상이 없다. 이미 있는 가드가 막은 일이다.

## 다음

- 09와 병합 순서가 맞물린다. 둘 다 오퍼레이션을 더하므로 나중에 병합하는 쪽이 병합 직전에 `origin/dev`를 합치고 `OPERATION_COUNT`, `openapi.json`, 화면의 API 코드(`web/packages/api-client/src/generated/openapi.ts`)와 `contract.test-d.ts`의 목록을 다시 맞춘다.
- 티켓 11의 수용 기준에 일정 확인이 다음 실행 시각을 켜진 예약에만 적는다는 조건을 더해 두었다(위 명세 축 판정).
- 티켓 14(화면)는 목록 응답의 `timezone` 칸으로 UTC를 서버의 일정 시간대로 바꿔 보이고, 만들기·고치기·켜기·끄기 응답은 칸 다섯뿐이라 백업 수와 마지막 기록은 목록을 다시 읽어 얻는다.
