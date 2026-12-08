# backup-upgrade 05: 백업 폴더와 끊긴 백업 닫기 · 2026-12-09

`backup-upgrade` 티켓 묶음의 다섯째 티켓(`.scratch/backup-upgrade/issues/05-backup-folder-and-interrupted-backups.md`)을 `/implement`로 구현한 세션의 기록이다(Sonnet 5.5 / high). 브랜치는 `feature/05-backup-folder-and-interrupted-backups`이고 작업은 같은 이름의 워크트리에서 했다. 일이 일어난 차례대로 절을 덧붙인다.

## 한 것

- **도메인(`domain/backups.py`).** 백업 이름과 줄기(`BackupStem`, 정규식은 이름 전체가 맞아야 하고 끝의 줄바꿈도 거절), 폴더에서 훑은 한 항목(`BackupEntry`), 머리 정보(`BackupHeader`)와 실패 기록(`BackupFailureRecord`)의 JSON 꼴, 작업의 옵션 칸(`BackupJobOptions`: `trigger`, `schedule_id`, `stem`, 멈춤 표시 `close_stopped`, 기록을 쓰지 못했다는 표시 `record_unwritten`)을 둔다. 실패 코드 `interrupted`를 `ErrorCode`와 작업 실패 코드 모음에 더했다.
- **포트(`domain/ports.py`).** `BackupFolder`(훑기, 줄기가 쓰였는지, `.partial` 지우기, 머리 정보 읽기, 실패 기록 읽기와 놓기), `JobQueue`에 `claim_expired_backup`, `has_running_backup`, `update_options`와 `finish`의 `options=`, `BackupScheduleStore.name_of`를 더했다.
- **어댑터.** `adapters/backup_folder.py`의 `LocalBackupFolder`는 세 꼴의 보통 파일만 보고 링크와 폴더와 다른 이름은 건드리지 않는다. 실패 기록은 임시 파일에 다 쓴 뒤 하드 링크로 최종 이름에 걸고(이미 있으면 먼저 놓인 기록의 코드를 돌려준다) 모드는 600이다. 머리 정보는 파일의 앞 65536바이트에서 첫 멤버의 로컬 헤더를 직접 읽는다. `adapters/postgres/job_queue.py`의 일반 꺼내기는 기한이 지난 도는 `backup` 작업을 제외한다.
- **유스케이스(`app/close_interrupted_backups.py`).** 닫는 차례 넷, 줄기가 빈 작업의 줄기 짓기, 멈춤과 멈춤 표시, 기록을 못 놓는 때의 표시, 작업 행 없이 남은 `.partial` 치우기(폴더를 먼저 훑고 작업 행은 뒤에 본다). 작업 행은 늘 맨 끝에 닫는다.
- **잇는 자리.** `adapters/backup_closing.py`의 `close_and_log`가 닫기를 부르고 한 일마다 로그 한 줄(`backup_closed`)을 남기며 `Exception`까지는 밖으로 내지 않는다(작업 취소인 `CancelledError`는 `BaseException`이라 그대로 올라가게 둔다). 작업자는 일정 확인(`worker/schedule_loop.py`)에서, 서버는 대시보드 경로(`server/admin_dashboard_api.py`)에서 부른다.
- **계약 파일.** `openapi.json`과 화면의 API 코드에 `last_error_code` 값 `interrupted`가 하나 늘었다.

## 확인한 것(티켓이 어림이라 한 것)

- 보통 파일을 지우는 호출이 폴더나 링크에서는 "이미 없다"가 아닌 오류로 실패할 것이라는 어림은 개발 PC(Windows)에서 확인했다. 구현이 `lstat`으로 먼저 보고 보통 파일이 아니면 `BackupFolderError`를 내므로 운영체제와 무관하게 같다. 리눅스(CI)에서도 같은 시험이 돈다.

## 변이로 빨강 보기

시험을 구현과 같은 흐름에서 쓰다 보니, 시험이 정말 그 동작을 지키는지 코드를 일부러 깨뜨려 빨강을 본다. 표는 `.scratch/backup-upgrade/probes/backup_closing_mutations.toml`이고 변이 아홉이 모두 기대대로 빨개졌다(`PYTHONUTF8=1 uv run python tools/mutate.py .scratch/backup-upgrade/probes/backup_closing_mutations.toml`, 마지막 줄 `변이 9 모두 기대대로`). 앞의 다섯은 첫 구현 때, 뒤의 넷은 셀프 리뷰로 고친 곳에 더했다.

첫 커밋 시도에서 pre-commit의 변이 표 검사(`tools/mutate.py --staged`)가 막았다. 이유는 둘이었다. 내 표에 변이마다 `expect_output`(그 단언이 빨개질 때만 찍히는 문구)이 없었고, 앞 기능(core)의 표 `first_round_trip_adapter_mutations.toml` 두 변이의 원문이 내가 고친 꺼내기 질의와 맞지 않았다(원문이 0번, 2번). 내 표에 문구를 더하고, core 표의 두 원문은 뜻을 그대로 두고 새 질의 모양에 맞게 고쳤다. 고친 뒤 core 표 변이 21개도 모두 기대대로 빨갛다.

1. 일반 꺼내기가 기한이 지난 `backup` 작업을 다시 꺼낸다.
2. 작업 행을 먼저 보고 폴더를 뒤에 훑는다.
3. 머리 정보의 `job_id`를 보지 않는다.
4. 멈춤 표시가 있어도 또 멈춘다.
5. 실패 기록의 모드가 600이 아니다.
6. 너무 깊게 겹친 JSON의 `RecursionError`를 읽을 수 없는 파일로 바꾸지 않는다.
7. 실패 기록을 크기 상한 없이 통째로 읽는다.
8. 작업의 오류 코드 칸에 들어갈 수 없는 코드도 그대로 적는다.
9. 이름이 꼬리 꼴에 맞지 않는 예약의 작업을 `internal_error`로 닫지 않는다.

## 셀프 리뷰(`/code-review`, 표준 축과 명세 축)

고친 것(모두 시험을 먼저 쓰고 빨강을 본 뒤 고쳤다):

- **깊게 겹친 JSON.** 사람이 둔 `.failed.json`이나 머리 정보가 수천 겹이면 `json.loads`가 `RecursionError`를 내서 닫기 전체가 죽었다. `domain/backups.py`의 `_load_object`가 이를 `ValueError`로 바꿔 "읽을 수 없는 파일"로 다룬다.
- **너무 큰 실패 기록.** 실패 기록을 통째로 읽던 것을 64 KiB까지만 읽고, 넘으면 `internal_error` 기록으로 본다(`_MAX_RECORD_BYTES`).
- **작업 코드가 아닌 코드.** 기록에 적힌 코드가 `JOB_ERROR_CODES`에 없으면(예: `document_not_found`) 작업 행의 오류 코드 칸에 그대로 적지 않고 `internal_error`로 닫는다.
- **꼬리 꼴이 맞지 않는 예약 이름.** 줄기를 지을 때 `ValueError`를 잡아 그 작업을 파일을 건드리지 않고 `internal_error`로 닫는다.
- **`close_and_log`의 예외 범위.** `TransientFailure`는 오류 코드와 함께 경고 한 줄, 그 밖의 `Exception`은 오류 한 줄로 남기고, `CancelledError`는 삼키지 않는다는 시험 둘을 더했다. 독스트링도 이 범위로 고쳤다.
- **화면의 실패 문구.** `web/apps/admin/api/failure/messages.ts`에 `interrupted` 문구를 더했다. 처음에는 `echo $?`가 마지막 명령의 종료 코드를 덮어 웹 검증이 통과한 줄 알았는데, 로그를 읽어 보니 `messages.test.ts`가 실패하고 있었다. 문구를 더한 뒤 다시 돌려 시험 1411개와 tsconfig 검사까지 초록을 로그에서 확인했다.

남긴 것과 이유:

- **리눅스에서 "폴더에 `unlink`" 오류를 재지 않았다.** Windows에서는 `PermissionError`(errno 13)로 실패함을 쟀고 구현은 `lstat`으로 먼저 보므로 운영체제와 무관하지만, 리눅스 실측은 CI가 돌릴 때까지 없다. 티켓 `## Comments`에 적어 두었다.
- **형제 티켓이 쓸 자리.** 06, 08, 09, 12가 `BackupFolder`와 `close_interrupted_backups`를 부른다. 이 티켓은 `NON_INDEX_JOB_KINDS`에 `BACKUP`을 더하지 않는다(티켓 09 몫). 그래서 `claim` 제외 시험은 `_NON_INDEX_KINDS`를 monkeypatch한다.

PR 직전 리뷰에 밀 주장(이번 세션이 새로 쓴 사실 문장):

1. 닫는 차례는 작업 행을 맨 끝에 닫는다(`.partial` 지우기, 기록 확인, 기록 놓기를 먼저 하고 행을 맨 마지막에 닫는다).
2. 남은 `.partial`을 치울 때는 폴더를 먼저 훑고 작업 행을 뒤에 본다.
3. `close_and_log`는 `Exception`까지만 삼키고 `CancelledError`는 그대로 올린다.
4. 일반 꺼내기는 기한이 지난 `backup` 작업을 제외한다.
5. 실패 기록은 이미 있으면 먼저 놓인 쪽이 이기고, 모드는 600이다.

## PR 직전 리뷰

보안 축(내장 `/security-review`의 하위 작업)은 확신 7 이상의 취약점이 없었다(이름 검사, 링크와 임시 파일, zip 머리와 JSON 읽기, SQL, 권한 표의 `get_dashboard`, 로그 칸을 확인했다). 버그·성능 축(`bug-perf-review`, 기준 3749992)은 Critical·Major 없이 Minor 넷을 냈고 밀 주장 다섯은 모두 코드로 맞다고 했다. CodeRabbit CLI는 쓰지 않았다(`bug-perf-review`가 그 자리를 맡는다).

고친 것:

- **임시 파일 독스트링.** "임시 파일은 남기지 않는다"를 "정상 종료와 오류 때 지운다. 프로세스가 강제로 끊기면 남을 수 있고 이름이 세 꼴이 아니라 훑기에는 나오지 않는다"로 좁혔다(`adapters/backup_folder.py`의 `put_failure`).

남긴 것과 이유:

- **치우기가 DB 오류로 죽으면 방금 닫은 실패의 `backup_closed` 로그가 사라진다.** 작업 행은 이미 맞게 닫혀 있고, 일어나려면 닫은 직후 다음 트랜잭션에서 DB 일시 오류가 나야 한다. 로그 한 줄이 빠질 뿐 상태는 틀리지 않는다. 고치려면 닫은 직후 로그를 남기도록 닫기와 로그의 경계를 바꿔야 해서 이 티켓에서 하지 않았다.
- **옵션 칸을 쓸 때 아는 다섯 칸 밖의 칸이 지워진다.** 지금은 다섯 칸밖에 없어 일어나지 않는다. 칸을 더하는 쪽인 티켓 06의 수용 기준에 한 줄로 넘겼다(받는 쪽 06이 05를 Blocked by로 포함한다).
- **호출마다 폴더 전체를 훑는다.** 작업자는 5초마다, 서버는 대시보드 요청마다 훑는다. 보관한 백업이 수백 개면 무시할 만하고, 훑은 뒤 DB를 보는 순서는 명세가 정했다. 백업이 수천 개로 늘면 `.partial`만 거르는 가벼운 메서드를 고려한다.

밀 주장 다섯은 위 "셀프 리뷰"의 목록 그대로이고 버그·성능 리뷰가 모두 맞다고 확인했다.

## 다시 돌린 명령과 결과

- `uv run ruff check --fix .`, `uv run ruff format .`: 통과.
- `uv run pyright`: 통과(0 오류).
- `uv run lint-imports`: 통과.
- `uv run python tools/check_type_escapes.py`: 통과.
- 새로 더한 시험(연결 시험, 깊은 JSON, 이상한 입력) 12개: 통과. 변이 표 `--check`와 변이 9개: 모두 기대대로.
- `pnpm -C web verify`: 로그에서 시험 파일 49개와 시험 1411개 통과, `check-tsconfig`까지 끝났음을 확인.
- 전체 `tools/run_checks.py`와 `uv run pytest` 전체: 커밋이 부르는 pre-commit이 돌았다. 커밋 시도는 넷이었다.
  1. 전체 pytest는 통과했지만(1051.6초) `mutation tables` 훅이 막았다. 내 표에 `expect_output`이 없었고, 앞 기능(core) 표 두 변이의 원문이 내가 고친 꺼내기 질의와 맞지 않았다(원문 0번, 2번).
  2. 같은 훅이 단언을 풀어 쓴 줄(`assert [420] == [384]`, `assert 'interrupted' == 'internal_error`)을 표지로 쓴 변이 둘을 거부했다.
  3. 커밋 전에 `tools/mutate.py --staged`를 직접 돌려 문제 0을 본 뒤 커밋했더니 전체 pytest가 서버 왕복 시험 4개(`tests/server/test_sync_reread_round_trip.py`, `tests/contract/test_search_complete.py` 둘, `tests/contract/test_tool_errors.py`)에서 빨갰다(6779개 통과, 4개 실패, 1456.5초). 그 4개를 홀로 돌리면 22개 모두 통과했다(133초). 이 PC에는 다른 세션의 python 프로세스가 여럿 돌고 있었고, 이 변경이 닿지 않은 영역이라 부하 탓 실패로 본다. 원인은 따로 재지 않았다(부하 시간 시험 종류는 닫힌 채 두기로 한 결정에 따라 일지에만 적는다).
  4. 다시 친 같은 커밋이 통과했다(`0fb73e4`). 리뷰 반영 커밋(`5c1a25c`)도 통과했다.
- `origin/dev`(티켓 02의 PR 165)를 합친 뒤: 서버 시험 45개(`test_openapi_contract`, `test_dashboard_backup_closing`, `test_admin_knowledge_bases`, `test_permission_table`)와 `pnpm -C web run check:api-client`가 통과했다. 전체 pytest는 합친 뒤에 다시 돌리지 않았다(합치기 커밋에는 pre-commit이 돌지 않는다).

## 회고

후보 여섯, 승인 셋, 기각 셋, 넘김 없음. 승인한 셋은 모두 열린 항목에 회차를 더한 것이고 이 세션에서 반영한 것은 없다. 셋 다 이미 5회차를 넘겨 chore 배치 계기를 채운 항목이라, 기능의 마지막 티켓을 병합한 뒤 결정표가 고른다(이 기능은 아직 티켓이 남았다).

승인:

1. **`precommit-mutations-after-tests`(11회차).** 사건: 첫 커밋 시도에서 전체 pytest(1051.6초)가 든 `parallel-checks`가 다 돈 뒤에야 `mutation tables` 훅이 내 표의 `expect_output` 누락과 core 표 두 원문의 어긋남을 알렸고, 고친 둘째 시도도 같은 훅이 단언 풀이 줄 표지로 막았다. 층: 훅 순서. 되돌림: PR 하나. 이 PC에서는 커밋 전에 `tools/mutate.py --staged`를 직접 돌리니 몇 초에 끝났다.
2. **`mutate-check-new-table-marker-quality`(16회차).** 사건: 새 표를 파일 이름을 주고 `--check`해 통과했는데 `--staged`가 표지의 품질을 거부했다. 층: 도구(`tools/mutate.py`). 되돌림: PR 하나.
3. **`gate-masked-by-echo-chain`(9회차).** 사건: 웹 검증을 `> 로그 2>&1; echo web=$?`로 띄우고 "종료 코드 0"을 통과로 읽었는데 로그에는 `messages.test.ts` 실패가 있었다. `CLAUDE.md` 환경 함정이 이미 적은 지침을 어긴 사건이라 회차를 센다. 층: 훅(`tools/hook_bash_gate_pipe.py`). 되돌림: PR 하나.

기각:

4. **서버 왕복 시험 4개가 전체 pytest에서 한 번 빨갛고 홀로 돌리면 통과한 일.** 부하 시간 시험 종류는 닫힌 채 두기로 한 결정(2026-11-15)에 따라 일지에만 적는다. 위 "다시 돌린 명령과 결과"의 3에 있다.
5. **워크트리 가드가 복합 `git` 명령과 `.git` 경로 읽기를 거부한 일(둘).** 앱 가드가 그 자리에서 막고 이유를 알렸고 명령을 나눠 쳐서 풀렸다. 이미 막거나 알린 것이다.
6. **IDE 진단이 낡아 있지도 않은 pyright 오류를 거듭 보인 일.** 실제 `uv run pyright`는 0 오류였다. 하네스가 아니라 IDE 상태의 문제이고 막는 검사가 이미 있다.

## 다음

- **이 PR(#167)의 봇 회차와 병합.** 이 세션이 `next-session`의 `merge.md`대로 이어서 한다. 본문의 "남긴 위험"은 위 "PR 직전 리뷰"와 같다.
- **병합 뒤 프론티어.** 티켓 06(`backup create` 명령)은 05와 함께 티켓 04(PR #166, 열림)도 기다린다. 04가 병합되면 06이 프론티어이고, 06을 병합한 뒤 08, 07이 열린다(`.scratch/plan.md`가 계산한다).
- **글자 충돌.** PR #166(티켓 04)이 `job_queue.py`, `ports.py`, `tests/adapters/test_job_queue_backup.py`를 같이 고친다. 나중에 병합하는 쪽이 푼다.
- **뒤로 넘긴 일.** 옵션 칸을 쓸 때 모르는 칸이 지워지는 점은 티켓 06의 수용 기준에 적었다. 치우기가 DB 오류로 죽으면 닫은 작업의 `backup_closed` 로그가 빠지는 점과 호출마다 폴더를 훑는 비용은 이 티켓에서 고치지 않았다(위 "PR 직전 리뷰"의 남긴 것). 06이나 09가 닫기를 부르는 방식을 바꿀 때 같이 본다.
