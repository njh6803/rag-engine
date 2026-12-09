# backup-upgrade 12: 백업 경고와 백업 상태 경로 · 2026-12-09

`backup-upgrade` 티켓 묶음의 열두째 티켓(`.scratch/backup-upgrade/issues/12-backup-warnings.md`)을 `/implement`로 구현한 세션의 기록이다(Sonnet 5.5). 브랜치는 `feature/12-backup-warnings`이고 작업은 같은 이름의 워크트리에서 했다. 09와 나란히 도는 세션 가운데 하나다.

## 한 것

- **유스케이스.** `app/backup_warnings.py`의 `read_backup_warnings(unit_of_work, folder, now)`가 경고 목록을 차례(`latest_failed`, `missed`, `none_enabled`)대로 낸다. `latest_failed`는 켜진 예약마다 꼬리가 예약 이름인 다 된 백업(머리 정보는 읽지 않는다)과 예약 ID가 맞는 실패 기록, 기록을 쓰지 못한 채 실패로 닫힌 작업 가운데 가장 최근 것을 견준다. 시작 시각이 같으면 다 된 백업이 최근이다. `missed`는 두 조건(다음 실행 시각이 30분 넘게 지났고 도는 백업 작업이 없다, 켜진 예약이 넣은 작업이 30분 넘게 대기 중이다)을 예약마다 합쳐 한 줄로 내고 가장 오래 밀린 예약의 이름과 시각, 더 밀린 예약의 수(`more`)를 싣는다. 문턱 30분은 상수 `MISSED_THRESHOLD`다.
- **서버.** `GET /api/v1/admin/backup-status`(`get_backup_status`)를 `server/admin_backup_api.py`에 더했다. 권한은 `manage_backups`(쿠키 요청의 시스템 관리자만)이고 답하기 전에 기한이 지난 도는 백업 작업을 닫는다. 대시보드 응답에는 같은 모양의 칸 `backup`을 더했다. 모양은 `server/backup_status_models.py`가 맡고, 대시보드 쪽은 `with_sizes=False`로 `required_bytes`와 `free_bytes`를 `null`로 내며 파일 이름은 싣지 않는다. `OPERATION_COUNT`는 56에서 57이다.
- **화면.** 대시보드의 확인 필요 상자에 백업 줄이 재색인 줄 위에 선다. 줄의 글은 `format/dashboard.ts`의 `backupWarningRows`가 만들고 시각은 응답의 시간대로 `12-07 02:00` 꼴이다(`format/time.ts`의 `monthDayTimeIn`). 시스템 관리자에게는 줄마다 "백업 화면으로" 링크(`/backups`)가, 관리자에게는 "백업은 시스템 관리자가 다룹니다. 시스템 관리자에게 알리세요."가 선다. 백업 경고는 대시보드 집계에 실려 오므로 지식베이스 목록을 아직 읽지 못해도 먼저 서고, 첫 설치에서도 선다.
- **계약.** `openapi.json`, 화면의 API 코드(`generated/openapi.ts`), 타입 시험의 목록(`contract.test-d.ts`)을 다시 맞췄다.
- **시험.** `tests/server/test_backup_warnings.py` 32개(실제 HTTP 서버와 테스트 PostgreSQL, 가짜 시계. 변이 검사 뒤에 넷, 셀프 리뷰 뒤에 하나를 더했다), 형식 시험(`format/dashboard.test.ts`, `format/time.test.ts`), 페이지 시험 아홉(`DashboardPage.test.tsx`), 견본 둘과 사진 여덟 장(`BackupWarnings`, `BackupWarningsForAdmin`)과 바뀐 첫 설치 사진 넷을 더했다.
- **변이.** `.scratch/backup-upgrade/probes/backup_warnings_mutations.toml`이 열다섯 변이를 담는다(각각 시간 제한을 2400초로 줬다. 기본 600초로는 이 PC가 바쁠 때 기준선이 시간을 넘겼다). 서버 시험은 구현 뒤에 써서 처음부터 초록이었으므로 소스를 바꿔 빨강이 되는지 본다.

## 정한 것(명세에 침묵한 자리)

- 백업 화면의 주소는 `/backups`다. 티켓 13이 이 주소에 화면을 짓는다(티켓의 Comments에도 적었다).
- 백업 폴더를 훑지 못하면(`BackupFolderError`) `latest_failed`가 모두 빠지고 `missed`와 `none_enabled`는 그대로 센다. 폴더가 없어도 대시보드가 200이어야 한다는 기존 시험이 있어서다. 처음에는 폴더에서 세는 것만 빠지게 했으나 셀프 리뷰가 거짓 경고의 길을 짚어 고쳤다(아래).
- 모르는 실패 코드(작업 행의 `internal_error` 같은 것)는 "백업을 만들지 못했습니다."로 쓴다. 여섯 코드의 문장은 명세 "화면"의 것이다.
- 본문을 `memo`로 감쌌다. 감싸지 않고 `AdminScreen`에 함수를 넘겼을 때 `DashboardPage.test.tsx`의 "돌고 있는 동기화가 있어도 5초에는 읽지 않고 30초마다 읽는다"가 실패했고(두 번 돌려 두 번 같았다) 감싸면 통과했다. 원인은 재지 않았다. 요소를 그대로 넘기던 모양과 같게 그리게 하려는 처방이다(`DashboardPage.tsx`의 주석).

## 셀프 리뷰(`/code-review`, base `f01522b`, 수정 24개와 미추적 15개, 커밋 0)

### 표준 축의 지적과 판정(Critical·Major 없음)

- 고침, 불리언 인자. `BackupWarningResponse.of`와 `BackupStatusResponse.of`의 `with_sizes`를 `of`와 `without_sizes` 둘로 쪼갰다(`CODING_STANDARDS.md` 판단 기준 첫 줄). 크기 두 칸을 비우는 일은 `dataclasses.replace`로 한다.
- 고침, `_Record.failed`가 `warning is not None`과 같은 값을 따로 들던 것을 지웠다.
- 고침, 근거가 틀린 문장. 일지의 "시험 27개"는 31개였다(지금은 32개). `format/dashboard.ts`의 주석이 모르는 코드를 기록을 읽지 못한 내부 오류 같은 것이라고 쓴 것은 틀렸다. 읽지 못한 기록은 `schedule_id`가 비어 `_folder_records`에서 걸러져 그 표에 닿지 않는다. 여섯 밖의 코드는 `internal_error`나 여섯이 아닌 다른 작업 오류 코드다(기록에 적힌 모르는 코드는 `job_error_code`를 거치며 `internal_error`로 바뀐다). 주석을 그렇게 고쳤다. 처음 고친 문장이 작업 행의 `worker_lost`를 출처로 든 것은 근거 없이 쓴 것이었고 PR 직전 리뷰가 잡았다. `memo` 주석의 "30초 주기 읽기 시험이 어긋난다"는 재현 출처가 없다는 지적이었고 위 "정한 것"대로 관찰한 사실만 적게 고쳤다.
- 고침, 살아 있는 명세. `.scratch/admin/spec.md`의 대시보드 응답이 `{documents, chunks, search_latency}`로 닫혀 있던 문장에 `backup` 칸을 더한 한 문장을 달았다. 닫은 티켓 admin 13의 같은 문장은 기록이라 고치지 않았다.
- 남김, 변이 표의 `expect_output`이 모두 `AssertionError`인 것. 다른 변이 표(`reindex_reasons_mutations.toml` 같은 것)도 같은 모양이고 도구의 확인(`--check`)이 이를 거르지 않는다. 고른 시험이 빨개졌다는 것은 변이마다 결과 줄의 시험 이름이 보여 준다.
- 남김, `_scan`과 `_folder_records`가 `BackupFolderError`를 기록 없이 삼키는 것(Nit). 경고를 세는 일 때문에 대시보드가 실패하지 않게 하려는 것이고 폴더의 쓰기 가능은 서버가 뜰 때 본다.
- 남김, 두 경로가 `close_and_log`, `read_backup_warnings`, 응답 만들기를 되풀이하는 것과 `BackupJobOptions.from_mapping`의 `try/except`가 둘 있는 것(Duplicated Code, 판단 항목). 두 경로는 폴더를 얻는 곳과 크기를 싣는지가 다르고, 뽑으면 인자가 늘어난다.
- 남김, 대시보드 라우터가 `backup_closing.folder`를 꺼내 쓰는 것(Message Chain, Nit), `BackupWarning.at`이 두 뜻인 것(명세가 정한 이름), `BACKUP_FAILURE_TEXT`가 생성된 `ErrorCode`가 아니라 글자로 여는 것(모르는 코드를 받아 낼 문장이 있어야 해서).

### 명세 축의 지적과 판정

- 고침, 폴더를 훑지 못할 때의 거짓 경고. 처음에는 `_scan`이 빈 목록을 냈고, 그러면 기록을 쓰지 못한 실패 작업이 다 된 백업과 견줄 것 없이 가장 최근이 되어 더 나중의 성공이 폴더에 있어도 경고가 떴다. 시험(`test_백업_폴더를_훑지_못하면_기록을_쓰지_못한_작업도_줄을_띄우지_않는다`)이 먼저 빨강이었고, `_scan`이 `None`을 내 `latest_failed` 전체를 건너뛰게 고쳐 초록이 됐다. 독스트링도 그렇게 고쳤다.
- 남김, 최신 다 된 백업을 `delete_backup`으로 지우면 성공이 가려 두었던 옛 실패 기록이 가장 최근이 되어 줄이 되살아난다. 가장 최근 것이 실패 기록이면 줄이 뜬다는 티켓의 규칙을 그대로 따른 결과이고, 파일이 진실이라는 원칙(원칙 VI)과도 맞는다. 명세는 이 경우를 적지 않았다.
- 남김, 실패한 예약을 껐다가 다시 켜면 실패 기록이 그대로라 줄이 다시 뜬다. 티켓의 "예약을 켜면 사라진다"는 `none_enabled`와 `missed`에 한 말이고, `latest_failed`는 다음 백업이 성공해야 사라진다고 본문이 쓴다(시험이 이를 못 박았다).
- 남김, 범위 넘침 둘. 모르는 코드의 문장 "백업을 만들지 못했습니다."는 `internal_error`나 여섯이 아닌 다른 작업 오류 코드가 와도 문장이 있어야 해서 더했다. `monthDayTimeIn`이 브라우저가 모르는 시간대 이름이면 화면 시간대로 쓰는 것은 화면이 깨지지 않게 하려는 것이다.
- 지적이 아니었던 것. 리뷰어가 본 `BackupStatusResponse.of`와 대시보드 호출부의 인자 불일치는 내가 두 파일을 차례로 고치던 사이의 일시적인 모양이었고, 호출부(`admin_dashboard_api.py`, `admin_backup_api.py`)는 `without_sizes`와 `of`로 이미 맞췄다.

### 다시 돌린 명령과 결과

- `uv run python tools/mutate.py .scratch/backup-upgrade/probes/backup_warnings_mutations.toml`: 열다섯 변이 모두 기대대로 빨강(기준선 32개 초록). 기준선이 부하로 빨간 실행이 한 번 있었고(`httpx.ReadTimeout`) 그때 도구는 변이를 넣지 않았다. 표에 `timeout = 2400`을 준 까닭이다.
- 첫 커밋 시도에서 pre-commit의 전체 시험이 6개 실패했다(7390 통과, 35분 28초). 서버 시험이 `httpx.ReadTimeout`으로 빨갰고, 다른 둘은 `assert 3.157 < 3.0`꼴의 시간 판정이었다. 실패한 시험을 홀로 돌리면 `test_backup_warnings.py`의 둘이 통과했고(2개), 나머지 세 파일(`test_ingest_sources.py`, `test_admin_source_folders.py`, `test_cleanup_round_trip.py`)도 52개가 모두 통과했다. 이 PC에서 다른 세션이 CPU를 다 쓰던 때라 부하에서만 빨간 시간 시험으로 본다(이 종류는 닫혀 있어 항목을 쓰지 않는다. 회고).
- 같은 시도의 인용 대조 훅이 이 일지의 따옴표 둘을 경고했다(저장소 다른 자리에 글자 그대로 없는 문장). 따옴표를 떼어 고쳤다.
- 둘째 커밋 시도(`206b5f5`)는 pre-commit을 모두 통과했다. 그 뒤 PR 직전 리뷰가 고치게 한 주석 하나(아래)를 더 고쳐 한 번 더 커밋한다.

## PR 직전 리뷰(커밋 `206b5f5`)

CodeRabbit CLI는 돌지 못했다. 로그인은 되어 있었지만(`Plan: Free`, `Seat: not assigned`) 앱의 권한 분류기가 소스를 밖으로 보내는 일이라며 실행을 거절했고, 우회하지 않았다. 대체 둘을 돌렸다.

- **`/security-review`.** 높은 확신의 취약점 없음. 권한 표 항목이 다른 백업 오퍼레이션 일곱과 같은 `_MANAGE_BACKUPS_COOKIE`이고, 대시보드 경로는 `without_sizes`로 크기를 비우며, `BackupWarning`에 파일 이름 칸이 없다. 파일 이름은 `os.scandir`가 낸 값이라 요청 입력이 파일 작업에 닿지 않는다. 확신 3/10으로 뺀 것 하나: 대시보드의 `backup` 칸이 일반 관리자에게도 예약 이름과 실패 코드를 보인다. 티켓이 정한 동작이다.
- **`bug-perf-review`.** 겨눈 여섯 주장과 일관 반영(라우터 시그니처의 호출처, 계약 세 파일, 웹의 `Dashboard` 타입을 만드는 곳)은 어긋난 데가 없었다. 지적 둘:
  - 고침(주석). CLI 대신 코드를 직접 읽은 `coderabbit-review` 에이전트가 낸 지적이고 이 세션이 `job_error_code`를 열어 확인했다. `format/dashboard.ts`의 `BACKUP_FAILURE_TEXT` 주석이 여섯 밖의 코드의 출처로 작업 행의 `worker_lost`를 든 것은 근거가 없었다. 기록에 적힌 모르는 코드는 `job_error_code`(`domain/backups.py`)를 거치며 `internal_error`로 바뀐다. 주석을 출처를 단정하지 않는 말로 고쳤다.
  - 남김(성능, Minor). 대시보드를 읽을 때마다 `_folder_records`가 그 예약의 실패 기록 파일을 전부 열어 읽는다. 리뷰어가 실패 기록 5000개를 만들어 쟀더니 처음 읽을 때 약 41~43초, 두 번째에 약 1.9초였다(이 PC, Windows). 명세 222줄과 223줄에 따라 보관 정리는 예약의 백업이 성공한 직후에만 돌고 그때 오래된 실패 기록을 함께 지우므로, 성공 없이 오래 실패하는 예약이 있어야 쌓인다. 고치려면 가장 최근 다 된 백업보다 늦은 실패 항목만 시작 시각 내림차순으로 읽어 ID가 맞는 첫 항목에서 멈추게 해야 하는데, 그러면 견줌의 구조(`_Record.order`)와 변이 표의 줄 둘이 바뀌어 변이를 다시 재야 한다. 규모 가정이 운영 한도에 없고 지금 설치에서는 닿지 않으므로 후속으로 둔다(아래 "다음").
  - 남김(웹, Minor, 보류). `memo`가 가린 원인을 재라는 것. 위 "정한 것"대로 원인은 재지 않았고, 주석과 이 일지가 그렇게 적었다. 계정 단계가 바뀌는 때에 같은 증상이 되살아나는지는 시험이 보지 않는다.
- 이 PR 직전 리뷰가 밀어 둘 새 문장은 위 주석 한 줄뿐이다(출처를 단정하지 않는 말이라 새 사실 주장이 없다).

## 회고

후보 넷을 냈다. 승인 하나, 기각 둘, 일지에만 남김 하나, 넘김 없음. 만료할 항목은 없다(`tools/queue_open_rows.py`를 그대로와 `--ref origin/dev`로 돌렸다).

- **승인, 셀프 리뷰를 반영하며 쓴 주석이 근거와 어긋났다.** 사건: 표준 축이 `format/dashboard.ts` 주석의 틀린 출처를 짚어 고치며, 여섯 밖의 코드가 작업 행의 `worker_lost`나 기록에 적힌 모르는 코드에서 온다고 새로 썼다. 기록에 적힌 모르는 코드는 `job_error_code`를 거치며 `internal_error`로 바뀌므로 틀렸고, PR 직전 `coderabbit-review` 에이전트가 코드를 읽어 잡았다. 층: 이미 있는 지침(`code-review` 6단계 1의 "근거를 끝까지 열고 쓴다")을 어겨 리뷰가 잡은 사건이라 회차로 센다. 반영: 대기열 `review-fix-sentence-overstates-adr`에 10회차를 더했다(더하는 것이라 다섯 번째에 반영하고, 이미 5회차를 넘겨 chore 배치 조건이다).
- **기각, CodeRabbit CLI 실행의 거절.** 앱의 권한 분류기가 소스를 밖으로 보내는 일이라며 막았고 우회하지 않았다. 이미 있는 가드가 그 자리에서 막은 일이다. 같은 일을 다루는 사람 몫 항목 `coderabbit-cli-allow-rule-missing`이 있어 회차를 더하지 않는다.
- **기각, 인용 대조 훅의 경고 둘.** 훅이 일지의 인용 둘을 알렸고 따옴표를 떼어 고쳤다. 이미 있는 훅이 그 자리에서 알린 일이다.
- **일지에만 남김, 부하에서만 빨간 시간 시험.** 첫 커밋 시도의 전체 시험에서 여섯 개가 `httpx.ReadTimeout`이나 `assert 3.157 < 3.0`꼴로 빨갰고 홀로 돌리면 모두 통과했다(54개). 변이 기준선 하나도 같은 부하로 한 번 빨갰다. 이 종류는 받아들여 닫은 상태라(사용자가 2026-11-15에 다시 열지 않기로 했다) 항목을 쓰지 않는다.

## 다음

- **티켓 09와 병합 순서가 맞물린다.** 09(PR 174)가 먼저 병합되면 이 PR을 병합하기 전에 `origin/dev`를 합치고 `OPERATION_COUNT`(57에서 58), `openapi.json`, 화면의 API 코드(`web/packages/api-client/src/generated/openapi.ts`), `contract.test-d.ts`의 목록을 다시 만들어 맞춘다. 이 PR을 만든 시점에 `origin/dev`는 기준 커밋 뒤로 전진하지 않았다.
- **티켓 13이 `/backups`에 백업 화면을 짓는다.** 그 전까지 대시보드의 "백업 화면으로" 링크는 없는 화면을 가리킨다. 13은 `GET /api/v1/admin/backup-status`의 `required_bytes`와 `free_bytes`로 필요한 자리와 남은 자리를 보인다. 탐색의 경고 세모도 같은 경로를 쓴다.
- **후속 후보(성능, Minor).** 대시보드를 읽을 때마다 `_folder_records`가 그 예약의 실패 기록을 모두 연다. 실패 기록이 수천 건 쌓이는 설치에서 대시보드가 느려진다(리뷰어가 5000개에서 첫 읽기 약 41~43초를 쟀다). 고치려면 가장 최근 다 된 백업보다 늦은 실패 항목만 시작 시각 내림차순으로 읽어 예약 ID가 맞는 첫 항목에서 멈추게 하고, 그에 맞춰 `_Record.order`와 변이 표의 줄 둘을 다시 만들어 변이를 다시 잰다.
- **`DashboardPage`의 `memo`가 가린 원인을 재지 않았다.** `memo`를 빼고 "돌고 있는 동기화가 있어도 5초에는 읽지 않고 30초마다 읽는다" 시험이 어느 단언에서 왜 깨지는지 보면, 훅 쪽(`usePolledRead`)의 고침이 필요한지 알 수 있다.
