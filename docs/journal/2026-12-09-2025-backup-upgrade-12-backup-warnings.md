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
- 고침, 근거가 틀린 문장. 일지의 "시험 27개"는 31개였다(지금은 32개). `format/dashboard.ts`의 주석이 모르는 코드를 기록을 읽지 못한 내부 오류 같은 것이라고 쓴 것은 틀렸다. 읽지 못한 기록은 `schedule_id`가 비어 `_folder_records`에서 걸러져 그 표에 닿지 않는다. 여섯 밖의 코드는 작업 행의 `internal_error`, `worker_lost`나 기록에 적힌 모르는 코드에서 온다. 주석을 그렇게 고쳤다. `memo` 주석의 "30초 주기 읽기 시험이 어긋난다"는 재현 출처가 없다는 지적이었고 위 "정한 것"대로 관찰한 사실만 적게 고쳤다.
- 고침, 살아 있는 명세. `.scratch/admin/spec.md`의 대시보드 응답이 `{documents, chunks, search_latency}`로 닫혀 있던 문장에 `backup` 칸을 더한 한 문장을 달았다. 닫은 티켓 admin 13의 같은 문장은 기록이라 고치지 않았다.
- 남김, 변이 표의 `expect_output`이 모두 `AssertionError`인 것. 다른 변이 표(`reindex_reasons_mutations.toml` 같은 것)도 같은 모양이고 도구의 확인(`--check`)이 이를 거르지 않는다. 고른 시험이 빨개졌다는 것은 변이마다 결과 줄의 시험 이름이 보여 준다.
- 남김, `_scan`과 `_folder_records`가 `BackupFolderError`를 기록 없이 삼키는 것(Nit). 경고를 세는 일 때문에 대시보드가 실패하지 않게 하려는 것이고 폴더의 쓰기 가능은 서버가 뜰 때 본다.
- 남김, 두 경로가 `close_and_log`, `read_backup_warnings`, 응답 만들기를 되풀이하는 것과 `BackupJobOptions.from_mapping`의 `try/except`가 둘 있는 것(Duplicated Code, 판단 항목). 두 경로는 폴더를 얻는 곳과 크기를 싣는지가 다르고, 뽑으면 인자가 늘어난다.
- 남김, 대시보드 라우터가 `backup_closing.folder`를 꺼내 쓰는 것(Message Chain, Nit), `BackupWarning.at`이 두 뜻인 것(명세가 정한 이름), `BACKUP_FAILURE_TEXT`가 생성된 `ErrorCode`가 아니라 글자로 여는 것(모르는 코드를 받아 낼 문장이 있어야 해서).

### 명세 축의 지적과 판정

- 고침, 폴더를 훑지 못할 때의 거짓 경고. 처음에는 `_scan`이 빈 목록을 냈고, 그러면 기록을 쓰지 못한 실패 작업이 다 된 백업과 견줄 것 없이 가장 최근이 되어 더 나중의 성공이 폴더에 있어도 경고가 떴다. 시험(`test_백업_폴더를_훑지_못하면_기록을_쓰지_못한_작업도_줄을_띄우지_않는다`)이 먼저 빨강이었고, `_scan`이 `None`을 내 `latest_failed` 전체를 건너뛰게 고쳐 초록이 됐다. 독스트링도 그렇게 고쳤다.
- 남김, 최신 다 된 백업을 `delete_backup`으로 지우면 성공이 가려 두었던 옛 실패 기록이 가장 최근이 되어 줄이 되살아난다. 가장 최근 것이 실패 기록이면 줄이 뜬다는 티켓의 규칙을 그대로 따른 결과이고, 파일이 진실이라는 원칙(원칙 VI)과도 맞는다. 명세는 이 경우를 적지 않았다.
- 남김, 실패한 예약을 껐다가 다시 켜면 실패 기록이 그대로라 줄이 다시 뜬다. 티켓의 "예약을 켜면 사라진다"는 `none_enabled`와 `missed`에 한 말이고, `latest_failed`는 다음 백업이 성공해야 사라진다고 본문이 쓴다(시험이 이를 못 박았다).
- 남김, 범위 넘침 둘. 모르는 코드의 문장 "백업을 만들지 못했습니다."는 `internal_error`나 `worker_lost` 같은 작업 행의 코드가 와도 문장이 있어야 해서 더했다. `monthDayTimeIn`이 브라우저가 모르는 시간대 이름이면 화면 시간대로 쓰는 것은 화면이 깨지지 않게 하려는 것이다.
- 지적이 아니었던 것. 리뷰어가 본 `BackupStatusResponse.of`와 대시보드 호출부의 인자 불일치는 내가 두 파일을 차례로 고치던 사이의 일시적인 모양이었고, 호출부(`admin_dashboard_api.py`, `admin_backup_api.py`)는 `without_sizes`와 `of`로 이미 맞췄다.
