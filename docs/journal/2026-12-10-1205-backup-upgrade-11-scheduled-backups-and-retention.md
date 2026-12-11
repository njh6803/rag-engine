# backup-upgrade 11: 예약이 만드는 백업과 보관 정리 · 2026-12-10

`backup-upgrade` 티켓 묶음의 열한째 티켓(`.scratch/backup-upgrade/issues/11-scheduled-backups-and-retention.md`)을 `/implement`로 구현한 세션의 기록이다(Sonnet 5.5). 브랜치는 `feature/11-scheduled-backups-and-retention`이고 작업은 같은 이름의 워크트리에서 했다. 13과 나란히 도는 세션 가운데 하나다. 기준은 `origin/dev`의 `3d2445b`(티켓 12의 병합 커밋)다.

## 한 것

- **일정 확인이 백업 예약을 본다.** `app/schedule_check.py`의 `check_backup_schedules(unit_of_work, calculator, *, now)`가 한 트랜잭션에서 켜진 예약 가운데 다음 실행 시각이 지난 것을 오래 밀린 순서(같으면 이름의 글자 코드 순서)로 잠그고(`lock_due`), 예약마다 백업 작업을 넣고(`enqueue_backup`), 넣었으면 다음 실행 시각을 지금보다 뒤의 첫 때로 옮긴다(`set_next_run_at`). 작업을 넣지 못했으면(대기 중이거나 도는 백업 작업이 이미 있다) 시각을 옮기지 않아 앞 백업이 끝난 뒤의 일정 확인이 다시 넣는다. 놓친 때가 여러 번이어도 한 번만 넣는다.
- **행 잠금과 끄기의 교차.** `lock_due`는 `FOR NO KEY UPDATE SKIP LOCKED`로 읽는다. 예약을 끄거나 고치는 요청이 쥔 행(`lock_by_name`의 `FOR UPDATE`)은 기다리지 않고 건너뛴다. `set_next_run_at`은 `enabled`를 조건에 걸어, 읽은 뒤 끄기가 먼저 끝났어도 꺼진 예약에 시각을 다시 적지 않는다(티켓 21번째 항목).
- **작업자의 일정 확인 순서.** `worker/schedule_loop.py`의 `check_once`가 원천 일정, 정리 작업, 백업 예약, 끊긴 백업 닫기 차례로 돈다. 백업 예약 확인은 `_guarded("backups", …)`로 따로 감싸 하나가 실패해도 나머지가 돈다. 작업을 넣으면 `schedule_backup_enqueued`(요청 ID, 예약 이름, 작업 ID)를 남긴다.
- **시작할 때 예약을 다시 읽는다.** `app/backup_stems.py`에 `tail_if_enabled`를 두고 `create_backup._prepare`와 `backup create` 명령(`adapters/backup_command.py`)이 함께 쓴다. 꺼졌거나 지워진 예약의 작업은 백업 없이 성공으로 닫고 실패 기록을 남기지 않는다(`BackupEnd.SKIPPED`). 명령 쪽에 있던 비공개 함수는 이 함수로 옮겼다.
- **보관 정리.** `app/retain_backups.py`의 `retain_backups(unit_of_work, folder, schedule_id)`가 그 예약이 켜져 있을 때만, 꼬리가 예약 이름이고 머리 정보의 예약 ID가 같은 다 된 백업을 최근 것부터 세어 보관 개수를 넘는 것을 지운다. 같은 때에 남긴 백업 가운데 가장 오래된 것보다 오래된 그 예약의 실패 기록도 지운다. 머리 정보는 앞머리 65536바이트만 읽는다. `create_backup._succeed`가 이름을 바꾸고 작업을 닫은 뒤(닫기가 먹었을 때만) `_retain`으로 부르고, 정리가 어떻게 실패해도 만든 백업은 성공으로 남는다. 지운 파일의 이름은 `BackupResult.deleted`로 올라와 `log_result`가 `backup_retention_deleted`로 하나씩 남긴다.
- **시험.** 새 시험 파일 셋(`tests/app/test_backup_schedule_check.py` 12개, `tests/app/test_retain_backups.py` 15개, `tests/app/test_create_backup_scheduled.py` 9개(매개변수로 11건))과 도우미(`tests/support/backup_schedule_world.py`), 기존 파일의 시험 셋(작업자 일정 확인 둘, 작업자의 예약 백업 하나, 명령의 예약 백업 하나)이다. 실제 테스트 PostgreSQL과 실제 임시 폴더 위에서 돈다.

## 정한 것(명세에 침묵한 자리)

- **끊긴 백업을 닫는 쪽(05)의 몫은 새 코드가 없다.** 티켓 15번째 항목(성공으로 닫은 예약 백업이 정리를 거치지 못한 일)은 보관 정리가 "다 된 백업을 머리 정보로 센다"는 성질만으로 풀린다. 다음 예약 백업이 성공할 때 함께 센다. `test_정리를_거치지_못한_옛_백업도_함께_세어_한꺼번에_지운다`가 그 성질을 지킨다.
- **정리는 작업을 닫은 뒤에 한다.** 이름을 바꾼 뒤 작업을 닫는 갱신이 먹지 않으면(다른 쪽이 가져갔다) 정리를 하지 않는다. 가져간 쪽이 그 작업의 주인이기 때문이다.
- **정리 실패는 백업의 실패가 아니다.** 폴더를 훑지 못하면 아무것도 지우지 않고, 하나를 지우지 못하면 나머지를 지운다.

## 셀프 리뷰(`/code-review`, base `3d2445b`, 수정 13개와 미추적 5개, 커밋 0)

표준 축과 명세 축의 보고에 Critical과 Major는 없었다. 지적마다 판정했다.

**고친 것**

- 표준 축 3(Minor 이상): `create_backup`이 보관 정리의 뜻밖의 예외를 삼키면서 로그를 남기지 않았다. 정리가 계속 실패해도 백업이 쌓이는 것을 알 길이 없어서, `_retain_scheduled`가 `backup_retention_failed`로 경고를 남기게 했다(`exc_info`는 `app/ingest.py`의 `orphan_blob_left`와 같은 꼴). 이 갈래를 밟는 시험(`test_보관_정리가_뜻밖의_예외로_실패해도_백업은_성공으로_남고_로그를_남긴다`)을 더했다. 명세 축도 같은 갈래를 짚었다.
- 표준 축 2: `retain_backups._delete`의 `failure` 플래그를 없앴다. `bool`을 돌려주고 이름은 호출부가 정한다.
- 표준 축 4: 시험 이름이 거짓이었다. 첫 보관 시험의 "가장 오래된 것부터"를 "넘는 것을 지우고 최근 것을 남긴다"로 바꿨다. "지금 백업과 명령" 시험은 `command`만 돌렸으므로 `now`와 `command`를 매개변수로 돌린다.
- 이름: `ScheduledBackup.schedule`을 `schedule_name`으로 바꿨다(`BackupSchedule.schedule`은 일정 글이라 헷갈렸다). `create_backup._retain`은 `retain_backups._retain`과 이름이 같아 `_retain_scheduled`로 바꿨다.
- 낡은 서술: `retain_backups` 모듈 독스트링이 "부른 쪽을 실패시키지 않는다"고 적었으나 폴더 오류만 삼키고 데이터베이스 예외는 부르는 쪽이 잡는다. 그대로 적었다. 같은 까닭으로 `schedule_check` 모듈 독스트링(백업 예약 문단), `check_once`·`_guarded`(`backups`), `create_backup` 모듈 독스트링(5단계)과 `_succeed`, `backup_command` 모듈 독스트링 4단계, `log_result`(`backup_skipped`, `backup_retention_deleted`)를 고쳤다.
- 명세 축 (c): 꺼졌거나 지워진 예약의 작업을 백업 없이 닫는 `SKIPPED`가 `backup_withdrawn` 경고로 남았다. 예약을 끄기만 해도 생기는 정상 경로라 `log_result`가 INFO `backup_skipped`로 따로 남기게 했다. 작업자 시험(`test_꺼진_예약의_작업은_백업_없이_닫고_이상이_아니라_건너뜀으로_로그에_남긴다`)을 더했다.
- 표준 축 1: `check_backup_schedules`가 `set_next_run_at`의 반환값을 보지 않는 까닭을 코드에 적었다. `lock_due`가 행을 잠가 끄기 요청이 끼어들 수 없고, `enabled` 조건은 잠금을 거치지 않는 다른 길을 막는 이중 장치다. 반환값은 그 조건이 먹는지 시험이 본다.

**남긴 것**

- 정리와 끄기의 교차(명세 축 d, Minor). 처음에는 `retain_backups`가 예약을 읽고 트랜잭션을 닫은 뒤 파일을 지워서, 그 사이에 끄기가 끝나면 꺼진 예약의 백업이 지워질 수 있었다. 사용자가 보는 영향이 정리 하나가 한 번 더 도는 것뿐이라 그때는 잠금을 쥐지 않았다. 이 판단은 PR 봇 회차 1에서 뒤집었다(아래 "PR 봇 회차 1").
- 끊긴 작업을 닫는 쪽(`close_interrupted_backups`)은 `tail_of`(켜짐을 보지 않음)를 쓴다. 담당 작업자가 줄기를 적기 전에 죽고 그 뒤에 예약이 꺼지면 꺼진 예약의 작업에 `interrupted` 실패 기록이 남는다. 명세 187행은 지운 예약만 다룬다. 05가 지은 코드이고 이 티켓이 바꾸는 길이 아니라 넘긴다(회고 후보).
- 표준 축 5: 시험 `_ThirdBeginFails`가 `begin()` 횟수로 백업 예약 확인을 가른다. 일정 확인의 순서가 바뀌면 다른 곳을 터뜨린다. 순서를 지키는 시험이 같은 파일에 있어 그대로 둔다.
- 표준 축 냄새: `tail_of`와 `tail_if_enabled`의 겹침, `schedule_check.py`의 세 갈래(Divergent Change), 지운 파일을 이름 목록으로 올리는 것(Primitive Obsession)은 Minor 판단 항목이다. 둘을 하나로 합치려면 플래그 인자가 필요해 지금 꼴이 낫다.
- 명세 축 (a): 두 예약이 겹치는 시험은 둘째 작업 행까지만 보고 둘째 백업 파일이 만들어지는 것은 보지 않는다. 정리를 거치지 못한 옛 백업을 함께 세는 시험은 끊긴 작업을 닫는 길을 밟지 않고 한꺼번에 세는 것까지만 지킨다. 각 시험이 가려는 성질(작업을 넣고 시각을 옮기는 것, 머리 정보로 세는 것)은 지켜서 남겼다.

**다시 돌린 명령**

- 고친 뒤 `uv run ruff format`, `ruff check`, `pyright`는 초록이었다(`0 errors`).
- 고친 뒤 손으로 친 `uv run python tools/run_checks.py`(검사 러너)는 `2 failed, 7463 passed in 1603.00s`로 끝났다. 빨간 둘은 `tests/server/test_dashboard_backup_closing.py`의 `test_대시보드를_읽으면_끊긴_백업을_닫는다`와 `test_partial을_지우지_못해_닫기가_멈춰도_대시보드는_200으로_답한다`이고 모두 `httpx.ReadTimeout`이다. 그 파일만 따로 돌리면 3개가 모두 통과했다(75.57초). 이 변경이 닿지 않는 길(`close_interrupted_backups`는 `tail_of`를 그대로 쓴다)이고, 전체 시험이 병렬로 도는 부하에서 HTTP 읽기 기한을 넘은 것으로 본다. 부하에서만 빨간 시간 시험 종류는 닫힌 채 두기로 한 것이라 일지에만 적는다. 커밋의 pre-commit이 전체를 한 번 더 돈다.
- 첫 전체 검사는 리뷰 보고를 받아 고치는 동안 낡은 코드로 돌고 있어 멈추고 처음부터 다시 돌렸다(아래 회고).

## PR 직전 리뷰(커밋 `152dba6`)

CodeRabbit CLI는 돌지 못했다. `coderabbit review --agent --include-untracked --base origin/dev`를 시작하자 권한 분류기가 코드를 외부 서비스로 보내는 일이라며 거절했고(좌석은 `Seat: not assigned`), 우회하지 않았다. 대체 둘이 돌았다. 내장 `/security-review`는 확신 8 이상의 취약점이 없었다(경로 탐색, SQL, 로그의 비밀, 새 진입점을 점검했다). `bug-perf-review` 서브에이전트는 Critical 0, Major 0, Minor 2를 냈고, 같은 리뷰어가 CLI 대신 읽은 `coderabbit-review` 에이전트의 사실 문장 대조(여섯 문장 가운데 다섯 맞고 하나는 일부)도 Minor 2를 더했다.

**고친 것**

- 보관 개수가 1일 때 시계가 거꾸로 가면(시각 보정, 시간대 오설정을 고친 뒤) 옛 백업의 줄기 시각이 더 늦어 방금 만든 백업이 지워질 수 있었다. `retain_backups`가 방금 만든 줄기(`keep`)를 받아 늘 남기는 쪽에 세고, 실패 기록은 남긴 것 가운데 가장 이른 시각보다 오래된 것만 지운다. 시험 `test_시계가_거꾸로_가서_옛_백업의_시각이_더_늦어도_방금_만든_백업은_남긴다`를 더했다.
- `BackupEnd.SKIPPED` 독스트링이 지워진 예약만 적었다. 꺼진 예약도 가리키게 고쳤다. `log_result` 독스트링은 `backup create` 명령이 대기 작업을 맡아 바로 닫는 길은 이 함수를 거치지 않는다고 적었다.

**남긴 것**

- 닫는 갱신이 일시 실패하면 그 회차의 보관 정리를 건너뛴다. 이어받는 쪽이 성공으로 닫을 뿐 정리하지 않아 다음 예약 백업이 성공할 때까지 보관 개수를 하나 넘겨 쌓인다. 데이터를 잃지 않고 같은 백업을 다시 만들거나 지우는 길도 없다.
- `backup_retention_failed`가 예약과 작업을 싣지 않아 운영자가 어느 예약의 정리인지 못 찾는다. 포매터의 필드는 어댑터의 `log_event`만 채우고 `app`은 어댑터를 가져오지 못한다. 쓰는 곳이 생기면 결과로 올려 어댑터가 남기게 바꾼다.
- 일정 확인에서 `calculator.next_run`이 예외를 내면 그 트랜잭션 전체가 되돌아 다른 예약도 못 넣는다. 저장하는 쪽이 같은 계산기로 확인하고 원천의 일정 확인(`check_schedules`)과 같은 설계라 일어나지 않는 일로 둔다.

**다시 돌린 명령**

- `uv run ruff format`, `ruff check`, `pyright`는 초록이었고 바뀐 부분의 시험 60개가 통과했다. 이 고침을 담은 커밋의 pre-commit이 전체를 다시 돈다.

## PR 봇 회차 1(PR 176, 머리 `534f34c`)

검사 열세 개가 모두 초록이었다. CodeRabbit(Minor 셋, Major 하나)과 claude-review(Minor 둘, Nit 하나)가 각각 첫 회차라 Minor도 지적마다 판단했다.

**고친 것(둘째 커밋)**

- CodeRabbit Major(검증 못 한 지적)와 Minor 하나: 정리가 예약 행의 잠금을 쥐지 않아, 켜짐을 읽은 뒤 파일을 지우는 사이에 끄기·삭제 요청이 끝나면 꺼진 예약의 백업이 지워질 수 있었고, 같은 예약의 정리 둘이 서로의 백업을 지울 수 있었다(보관 개수 1에서 둘 다 사라질 수 있다). `find_enabled`를 `lock_enabled`(키를 건드리지 않는 행 잠금, `FOR NO KEY UPDATE`)로 바꾸고 `retain_backups`가 파일을 다 지울 때까지 트랜잭션을 쥔다. 끄기와 삭제 요청과 같은 예약의 다른 정리는 그동안 기다린다. 앞의 "남긴 것"에서 잠금을 쥐지 않기로 했던 판단을 이 지적이 뒤집었다. 일어나기 어렵지만 일어나면 지운 백업을 되찾을 수 없고 잠금의 비용이 몇 밀리초라 쥐기로 했다. 시험 `test_정리가_끝날_때까지_예약을_끄는_요청은_기다린다`는 잠금을 빼면 빨개지는 것을 확인했다. `test_같은_예약의_정리_둘이_겹쳐도_…`는 잠금이 없어도 우연히 초록일 수 있는 보조 확인이다.
- CodeRabbit Minor: 지우지 못해 남은 백업을 남긴 것으로 세지 않아 그보다 새 실패 기록을 지울 수 있었다. 지우지 못한 백업도 `kept`에 넣어 기준 시각을 잡는다(명세 223행 "실제 남긴 백업").
- CodeRabbit Minor: 한 줄기에 백업과 실패 기록이 함께 있으면 지운 이름을 백업 하나만 내고, 백업만 지우고 실패 기록을 못 지우면 지운 백업을 빠뜨렸다. `_delete`가 지운 뒤 폴더를 다시 훑어 실제로 사라진 파일의 이름을 모두 낸다. 시험 셋을 더했다.
- claude-review Minor: `tail_of`와 `tail_if_enabled` 독스트링이 서로를 가리키지 않아 두 함수의 쓰임이 헷갈렸다. 서로를 가리키게 했다.

**남긴 것(PR 코멘트에 이유를 적었다)**

- claude-review Minor: `set_next_run_at`이 명령인데 `bool`을 낸다. 호출부(`check_backup_schedules`)는 값을 쓰지 않고, 시험 `test_꺼진_예약에는_다음_실행_시각을_다시_적지_않는다`만 `written is False`로 `enabled` 조건이 먹는지 본다. `None`으로 바꿔도 그 시험은 값을 다시 읽어 판정할 수 있어 틀린 지적은 아니다. 다만 이 PR이 예약 확인의 포트를 더 넓게 고치게 되고 바꿔도 사용자에게 보이는 차이가 없어, 첫 회차의 Minor로 보고 두었다.
- claude-review Nit: `backup_retention_failed` 로그의 예약 정보는 위 PR 직전 리뷰의 "남긴 것"에 적었고 아래 "다음"에도 후속 후보로 옮겼다.

**다시 돌린 명령**

- `uv run ruff format`, `ruff check`, `pyright`, `lint-imports`는 초록이었고 보관 정리, 예약 확인, 예약 백업의 시험 46개가 통과했다.

## 회고

후보 여섯을 냈다. 승인 1, 기각 4, 일지에만 남김 1이다. 넘긴 것은 없다. 만료 둘을 닫았다.

- **`edit-during-precommit`의 7회차(승인, 회차로 센다).** 사건: 전체 검사(`tools/run_checks.py`)를 백그라운드로 돌려 두고 셀프 리뷰 두 보고를 받아 소스와 시험을 고쳤다. 검사가 고치기 전과 후가 섞인 코드를 재서 멈추고 처음부터 다시 돌렸다(전체 pytest 1603초). 이미 6회차까지 쌓였고 처방(검사가 도는 중 표지를 두는 계기 훅)은 열린 채 chore 배치 조건(회차 5 이상)에 들어 있다. 조건: 사건 있음, 층은 그 항목이 이미 정한 훅, 되돌림 가능. 대기열 항목 `edit-during-precommit`의 승인 줄에 7회차를 더했다.
- **기각: 보관 정리의 뜻밖의 예외를 로그 없이 삼킨 것.** 표준 축이 하드 위반으로 잡아 이 세션에서 고쳤다. 리뷰가 잡도록 둔 기준(`CODING_STANDARDS.md`의 에러 처리 판단)을 어긴 사건이라 리뷰가 제 몫을 한 것이고 회차로 세지 않는다.
- **기각: 한글이 든 긴 줄이 ruff E501에 걸린 것(여러 번).** 편집 뒤 훅이 그 줄과 고치는 명령을 알려 바로 고쳤다. 이미 있는 훅이 그 자리에서 알린 것이다.
- **기각: 파이썬 맨 `python` heredoc과 파이프 뒤 종료 코드.** 훅이 막거나 경고했고 그대로 고쳤다.
- **기각: 편집 직후 Pyright 진단이 옛 상태를 가리킨 것.** 실제 `uv run pyright`는 초록이었다. 뒤처진 표시일 뿐 실수가 없었다.
- **일지에만: `test_dashboard_backup_closing.py`의 `ReadTimeout` 둘.** 받아들여 닫은 종류(부하에서만 빨간 시간 시험)의 새 사례다. 대기열에 잇지 않는다.
- **만료 둘(`concurrent-checks-exhaust-memory`, `queue-round-collision-in-parallel-prs`).** 승인 줄의 가장 늦은 날짜가 2026-11-25라 `--ref origin/dev`로 다시 돌린 출력에도 올라 상태를 `만료 2026-12-10`으로 고쳤다.

## 다음

- **티켓 13(백업 화면: 목록과 복원 안내)과 14(백업 화면: 예약)가 남았다.** 13은 이 티켓과 나란히 도는 형제이고, 14는 `GET /api/v1/admin/backup-schedules`와 이 티켓이 만든 예약 백업을 화면에서 켜고 끄는 것을 다룬다. 16(설치 안내와 새 서버 복원 장면)이 마지막이라 기능의 `끝` 줄과 `docs/release-notes/features/`의 기능 단락은 그 티켓이 닫는 커밋이 쓴다. 이 티켓은 마지막이 아니라 쓰지 않았다.
- **후속 후보(Minor).** 끊긴 작업을 닫는 쪽(`close_interrupted_backups`, 티켓 05)은 줄기의 꼬리를 `tail_of`(켜짐을 보지 않음)로 정한다. 담당 작업자가 줄기를 적기 전에 죽고 그 뒤 예약이 꺼지면 꺼진 예약의 작업에 `interrupted` 실패 기록이 남는다. `tail_if_enabled`를 쓰게 바꾸면 이 티켓이 정한 대로 꺼진 예약의 작업은 실패 기록을 남기지 않게 된다.
- **후속 후보(Minor).** `backup_retention_failed` 경고가 예약과 작업을 싣지 않는다. `app`은 어댑터의 `log_event`를 가져오지 못해서다. 쓰는 곳이 생기면 정리의 실패를 결과로 올려 어댑터(`log_result`)가 예약 ID와 작업 ID를 싣고 남기게 바꾼다.
- **후속 후보(Minor).** `set_next_run_at`이 반환값을 `bool`로 낸다(claude-review의 CQS 지적). 호출부가 쓰지 않으므로 `None`으로 바꾸고 시험은 값을 다시 읽어 판정하게 할 수 있다.
- **부하 시험.** 전체 검사에서 `test_dashboard_backup_closing.py`가 `ReadTimeout`으로 빨갰다. 커밋의 pre-commit이 한 번 더 빨가면 그 파일만 따로 돌려 통과를 확인하고 일지에 적는다.
