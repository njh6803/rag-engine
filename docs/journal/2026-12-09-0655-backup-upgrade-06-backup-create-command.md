# backup-upgrade 06: `backup create` 명령 · 2026-12-09

`backup-upgrade` 티켓 묶음의 여섯째 티켓(`.scratch/backup-upgrade/issues/06-backup-create-command.md`)을 `/implement`로 구현한 세션의 기록이다(Sonnet 5.5 / high). 브랜치는 `feature/06-backup-create-command`이고 작업은 같은 이름의 워크트리에서 했다. 일이 일어난 차례대로 절을 덧붙인다.

## 한 것

- **도메인(`domain/`).** 실패 코드 다섯(`database_unreachable`, `dump_failed`, `blob_copy_failed`, `no_space`, `write_failed`)을 `ErrorCode`와 작업 실패 코드 모음에 더했다. `JobQueue`에 `find_active_backup`, `start_backup_job`, `claim_queued_backup`을, `BackupScheduleStore`에 `name_if_enabled`를 더했다. 백업을 쓰는 포트 `BackupWriter`, 원본을 읽는 포트 `BlobSource`, 폴더 포트의 `create_partial`과 `complete`, 남은 자리를 읽는 `FreeSpaceReader`도 이 티켓이 더했다.
- **어댑터.** `adapters/backup_folder.py`의 `LocalBackupFolder`가 압축 없는 zip(zip64)을 쓰는 `BackupWriter`를 낸다. 멤버 차례는 `manifest.json`(맨 앞, 4 KiB 이하), `database.pgdump`, `blobs/<문서>/<원본>`, `checksums.json`(맨 끝)이다. `adapters/blob_store.py`의 `LocalBlobSource`가 데이터 폴더의 원본을 조각으로 읽는다. `adapters/postgres/schema_revision.py`는 데이터베이스의 모양 번호를 읽는다. `adapters/log_format.py`는 로그를 표준 오류로 보내는 `stream` 인자를 받는다.
- **유스케이스(`app/create_backup.py`, `app/backup_stems.py`).** 백업을 만드는 공유 차례다. 자리를 미리 보고 `.partial`에 멤버를 쓰고, 이름을 바꾸기 직전에 기한을 조건 걸어 한 번 늘려 본 뒤 이름을 바꾸고, 작업 행을 맨 끝에 닫는다. 실패하면 `.partial`을 지우고 실패 기록을 먼저 놓은 뒤 행을 닫는다. 작업을 잃었으면 기록도 행 쓰기도 하지 않고 물러난다. 09의 작업자가 같은 `create_backup(deps, job, options, stop=...)`을 부른다.
- **명령(`adapters/backup_command.py`, `main.py`).** `rag-engine backup create`다. 모양 번호를 읽어 서버 것과 견주고, 끊긴 백업을 닫고 폴더의 남은 `.partial`을 치운 뒤, 도는 백업이 있으면 남은 초를 찍고 1로 끝난다. 대기 중인 백업 작업이 있으면 그 작업을 맡아 만들고(꺼졌거나 지워진 예약의 것이면 성공으로 닫고 건너뛴다), 없으면 자기 행을 넣어 꼬리가 `command`인 백업을 만든다. 성공하면 표준 출력에 이름 한 줄만 찍는다. 진행과 까닭과 로그(JSON)는 표준 오류로 간다.
- **계약과 화면.** `openapi.json`의 `last_error_code`에 값 다섯이 늘었고 화면의 API 코드를 다시 만들었다. `web/apps/admin/api/failure/messages.ts`에 다섯 문구를 더했다.
- **문서.** `docs/constitution/operations.md`와 PR 서식과 `tools/check_notes.py`의 안내가 업그레이드 전에 `rag-engine backup create`를 돌리라고 적는다는 문구로 바뀌었다. 헌법 버전은 2.0.8(문구 수정이라 patch)이다. `GLOSSARY.md`의 "관리 명령"에 `backup create`를 더했다.

## Windows에서 끊으라는 신호

- 명령 시험은 새 프로세스 그룹으로 명령을 띄우고 `CTRL_BREAK_EVENT`를 보낸다. 명령 쪽은 SIGINT와 SIGTERM에 더해 Windows의 `SIGBREAK`를 듣는다(`worker/signals.py`의 `stop_on_signals`). 신호 처리기는 선택기 이벤트 루프가 있어야 하므로 `main.py`가 `run_in_selector_loop`로 감싼다. `adapters`는 `worker`를 import할 수 없어서 신호를 거는 일은 `main.py`가 한다.
- 처음 구현은 신호 시험에서 `interrupted`가 아니라 `dump_failed`로 닫았다. `CTRL_BREAK_EVENT`는 같은 프로세스 그룹의 `pg_dump` 자식에도 닿아 도구가 먼저 죽을 수 있다. 끊으라는 신호가 서 있으면 `dump_failed`, `database_unreachable`, `write_failed`를 `interrupted`로 닫는다(`_STOP_CAUSED_CODES`). `no_space`와 `blob_copy_failed`는 신호와 상관이 없어 그대로 둔다.
- 이 경쟁을 처음 시험한 것은 처음부터 초록이었다(경쟁이 안 일어나서 통과했다). 그래서 도구가 신호 뒤에 죽도록 문으로 순서를 세운 `_DyingTools` 시험으로 바꾸었고, 고치기 전에 빨강을 본 뒤 고쳤다.

## 변이로 빨강 보기

표는 `.scratch/backup-upgrade/probes/backup_create_mutations.toml`이고 변이 열이 모두 기대대로 빨개졌다(`PYTHONUTF8=1 uv run python tools/mutate.py .scratch/backup-upgrade/probes/backup_create_mutations.toml`, 마지막 줄 `변이 10 모두 기대대로`). 앞의 일곱은 구현 때, 8과 9는 셀프 리뷰로, 10은 PR 직전 리뷰로 고친 곳에 더했다.

1. 로그가 표준 출력으로 간다.
2. 도구가 낸 글을 버린다(터미널에서 사라진다).
3. 모양 번호를 견주지 않는다.
4. 꺼진 예약의 대기 작업도 맡는다.
5. 신호가 선 채로 도구가 죽으면 `dump_failed`로 닫는다.
6. 남은 자리가 딱 필요한 만큼이어도 거절한다.
7. 이름을 바꾸기 직전에 기한을 늘려 보지 않는다.
8. 시작을 로그에 남기지 않는다.
9. 이름을 바꾸기 직전에 데이터베이스에 닿지 못하면 다 쓴 백업을 버린다.
10. 쓰다 실패해도 덤프 도구를 직접 닫지 않는다.

표지는 시험 소스에 있는 글이 아니라 받은 값이 찍은 글로 골랐다(처음 쓴 표지 몇이 시험 소스에서 찾아져 거부되었다). 셀프 리뷰에서 고친 코드가 7번의 원문과 어긋나, 7번의 원문도 새 코드에 맞춰 고쳤다.

## 셀프 리뷰(`/code-review`, 표준 축과 명세 축)

범위는 base `6b2cf42`(origin/dev), 추적 파일 23개 수정, 추적하지 않는 파일 12개, 커밋 0개다.

고친 것(1, 2, 3은 시험을 코드보다 먼저 썼다. 빨강을 직접 돌려 본 것은 3뿐이고, 1은 변이 8이 같은 빨강을 본다):

1. **백업의 시작이 로그에 없었다.** 명세 "오류 코드와 로그"는 "백업의 시작과 끝"을 로그에 남기라고 하는데 끝만 있었다. `backup_started`(이름, 작업 ID)를 더했다. 시험 `test_백업의_시작과_끝이_이름과_함께_로그에_남는다`.
2. **모양 번호 안내가 한쪽 길뿐이었다.** 데이터베이스가 서버보다 새 모양이면 `migrate`를 돌려도 소용이 없다. 안내를 더 옛 모양이면 `migrate`를, 더 새 모양이면 그 모양을 아는 릴리스의 명령을 안내하는 문구으로 갈랐다.
3. **이름 바꾸기 직전에 데이터베이스가 한 번 끊기면 다 쓴 백업을 버렸다.** `_succeed`의 기한 늘리기가 `TransientFailure`를 잡지 않아, 다 쓰고 fsync까지 끝낸 `.partial`이 이름을 못 바꾼 채 남고 작업 행은 도는 상태로 남아 기한(최대 600초)까지 다음 명령을 막았다. 이제 가리지 못했으면 이름을 바꾼다(이름을 바꾼 백업은 머리 정보의 작업 ID로 이어받는 쪽이 성공으로 닫는다). 시험 `test_이름을_바꾸기_직전에_데이터베이스에_닿지_못해도_다_쓴_백업은_버리지_않는다`.
4. **`_watched` 독스트링.** "끝나거나 멈추면 원천을 닫는다"가 한 조각도 받기 전에 버려지면 거짓이었다(직접 불러 보니 이터레이터를 닫아도 안쪽 `with file:`에 들어간 적이 없어 파일이 열린 채 남았다). 독스트링을 "조각을 받기 시작한 뒤에"로 좁혔다.
5. **티켓 `## Comments`.** 예약의 작업을 줄기 없이 `create_backup`에 넘길 때 예약이 꺼졌는지 거르는 것은 부르는 쪽(09)의 몫임을 적었고, 데이터베이스가 도중에 끊기는 문장의 조건(도구가 그 때문에 죽을 때)과 시험이 어디까지 보는지를 고쳤다.
6. **작업 사본의 CRLF.** `app/close_interrupted_backups.py`가 326줄 모두 CRLF였다(아래 "다시 돌린 명령과 결과"와 회고).

남긴 것과 이유(모두 Minor나 Nit이고 상태를 틀리게 하지 않는다):

- **끊으라는 신호는 스레드가 다음 조각을 받을 때만 본다.** 도구가 조각을 내지 않는 동안 오면 "그 자리에서" 닫히지 않고 다음 조각이나 도구의 끝까지 기다린다. `pg_dump -Fc`는 데이터를 계속 내보내서 실제로 길게 침묵하는 일이 드물다고 보고 남겼다. 어림이다(재지 않았다). 이 줄은 PR 봇 회차에서 CodeRabbit이 Major로 다시 짚어 고쳤다(아래 "PR 봇 회차" 4).
- **신호가 선 채로 난 `internal_error`는 `interrupted`가 되지 않는다.** 짐작하지 못한 실패까지 신호 탓으로 덮으면 진짜 결함이 가려진다.
- **로그의 `size_bytes`는 멤버 바이트의 합이다.** zip 머리와 목차가 빠져 `ls`의 파일 크기보다 조금 작다. 명세는 "크기"만 요구해서 남겼다.
- **이름을 바꾼 뒤 닫는 갱신이 데이터베이스에 닿지 못해 실패해도 이름을 찍고 0으로 끝나고, 행은 도는 상태로 남아 다음 명령이 기한까지 막힌다.** 명세가 허용하는 쪽이다(티켓 18번째 기준).
- **`_fail`이 `create_partial`의 "이미 있다" 오류 뒤에도 `.partial`을 지우는 길이 이론상 열려 있다.** 줄기는 비어 있는 것으로 골랐고 한 번에 하나만 도는 백업을 작업 표의 부분 유일 인덱스가 받치므로 지금은 닿지 않는다.
- **표준 축의 판단 항목들.** `_failed`와 `_fail`의 이름이 한 글자 차이, `_extend`와 `_close_row`가 쓰기를 하며 불리언을 돌려주는 점(호출부가 모두 값을 써서 조용히 묻히지는 않는다), `_keep_lease`가 받은 `_Run`을 바꾸는 점, `_tail_if_enabled`와 `tail_of`의 같은 갈래, `backup_folder.py`의 `except OSError`가 여섯 곳인 점, 인수 정책(`_take_job`, `_take_queued`)이 `adapters`에 있는 점(포트만 부르니 app으로 옮길 수 있다), `BackupResult.code`가 `str`인 점, `abort`가 `ZipFile.fp`를 건드리는 점(주석이 까닭을 적었다). 09가 대기 작업 인수를 부르게 되면 그때 app으로 옮기는 것을 같이 본다.
- **`_failure_of`의 `except Exception`이 로그를 남기지 않는다.** 비밀을 싣지 않고 예외의 종류만 남기는 길이 있다. 이 티켓에서는 하지 않았다.
- **데이터베이스가 만드는 도중에 끊기는 장면을 명령까지 밟는 시험이 없다.** 앱 층 시험이 각 조각(도구가 죽고 닿지 못함, 이름 바꾸기 직전에 닿지 못함)을 본다.

PR 직전 리뷰에 밀 주장(이번 세션이 새로 쓴 사실 문장):

1. `_succeed`는 이름 바꾸기 직전의 기한 늘리기가 `TransientFailure`로 실패하면 다 쓴 백업의 이름을 바꾼다.
2. `create_backup`은 줄기가 없는 예약의 작업을 받아도 그 예약이 켜져 있는지 거르지 않는다(`tail_of`는 이름만 읽는다). 거르는 쪽은 부르는 쪽이다.
3. 모양 번호가 다를 때 명령은 두 번호를 찍고 `migrate`와 "더 새 모양이면 그 모양을 아는 릴리스의 명령"을 안내하며 1로 끝난다.
4. `_watched`는 조각을 받기 시작한 뒤에만 원천을 닫고, 한 조각도 받기 전에 버려진 이터레이터는 가비지 수거가 거둔다.
5. 명령은 시작에 `backup_started`, 끝에 `backup_finished`(성공) 또는 `backup_failed`(실패) 로그를 JSON으로 표준 오류에 남긴다.
6. 신호가 선 채로 도구가 죽으면 `dump_failed`, `database_unreachable`, `write_failed`는 `interrupted`로 닫힌다.

## PR 직전 리뷰

CodeRabbit CLI는 쓰지 않았다(`bug-perf-review`가 그 자리를 맡는다). 보안 축(내장 `/security-review`의 하위 작업)은 확신 8 이상의 취약점이 없었다. 명령 실행 길(`PGPASSWORD`로만 비밀번호 넘기기, 인자 분리), 경로(`BackupStem`의 꼬리 꼴, 원본 키의 `is_relative_to`, `O_EXCL`로 만드는 `.partial`과 하드 링크로 놓는 실패 기록), SQL 바인딩, 로그와 실패 기록에 실리는 칸을 확인했다. 버그·성능 축(`bug-perf-review`, 기준 `6b2cf42`)은 Major 하나와 Minor 둘을 냈고 밀 주장 여섯 가운데 1, 2, 3, 6은 코드를 읽어 맞다고, 4는 문장은 맞지만 독스트링이 쓰는 쪽 실패에서 거짓이라고, 5는 조건이 빠졌다고 판정했다.

고친 것:

- **쓰는 쪽이 실패하면 덤프 도구가 가비지 수거 전까지 살아 있다(Major).** 폴더가 가득 차 쓰기가 실패하면 `_watched` 제너레이터가 `yield`에서 멈춘 채 예외의 traceback과 작업이 서로를 물어, 순환 가비지 수거가 돌 때까지 `finally`의 `source.close()`(도구 멈추기)가 실행되지 않는다. 한 번 치고 끝나는 명령은 종료하며 파이프가 끊겨 영향이 작지만, 09의 작업자는 오래 사는 프로세스라 `pg_dump`가 데이터베이스 연결을 쥔 채 남는다. `_write_members`와 `_copy_blob`이 `contextlib.closing`으로 직접 닫는다. 시험 `test_쓰다가_실패하면_덤프_도구를_가비지_수거를_기다리지_않고_바로_멈춘다`를 먼저 쓰고 `is_set()`이 거짓인 빨강을 본 뒤 고쳤고, 변이 10이 같은 빨강을 본다. `_watched` 독스트링도 "부르는 쪽이 `close()`로 닫아야 한다"로 고쳤다.
- **로그 문장의 조건.** 위 "셀프 리뷰"의 밀 주장 5("JSON으로")는 `RAG_LOG_FORMAT`이 `json`(기본값)일 때만 맞고, `text`이면 글 모양이다. 이벤트도 셋이다(`backup_started`, `backup_finished`와 `backup_failed` 중 하나, 작업을 잃어 물러나면 `backup_withdrawn`). 이 일지의 밀 주장 5를 그렇게 읽는다.

남긴 것과 이유:

- **이름을 바꾼 뒤 상위 폴더를 `fsync`하지 않는다.** 전원이 꺼지면 작업 행은 성공으로 닫혔는데 `.backup` 항목이 사라질 수 있다는 지적이다(확정하지 못한 보류). 명세는 `fsync`를 요구하지 않고(명세에서 `fsync`가 든 줄을 찾지 못했다) 구현은 파일의 `fsync`까지 한다. 상위 폴더 `fsync`는 이 티켓에서 하지 않는다. 이 줄은 PR 봇 회차에서 CodeRabbit이 Major로 다시 짚어 바꿨다(아래 "PR 봇 회차" 3).
- **한 조각도 받기 전에 버려진 원본 이터레이터의 파일은 가비지 수거가 거둔다.** `read_chunks`가 파일을 미리 열기 때문에 `write_stream`이 첫 조각을 받기 전에 실패하면 안쪽 `with file:`에 들어간 적이 없어 닫지 못한다. 열린 파일이 하나 남을 뿐이고 도구 프로세스처럼 자원을 쥐고 있는 일이 아니라서 남겼다.

밀 주장 여섯은 위 "셀프 리뷰"의 목록 그대로이고, 위 판정 외에는 코드를 읽어 맞다고 확인했다(함수를 불러 대 본 것은 아니다).

## PR 봇 회차

CodeRabbit이 Major 넷을 냈고(Critical 없음) claude-review는 지적이 없었다. 넷 모두 코드와 대 보니 맞는 지적이었다. 고친 것:

1. **원본 폴더를 열거하지 못해도 빈 폴더로 처리했다(`adapters/blob_store.py`).** Python 3.12의 `Path.glob`은 읽기 권한이 없는 하위 폴더를 오류 없이 건너뛴다. 그러면 그 문서 폴더의 원본이 빠진 백업이 확인값까지 쓰고 성공한다. `os.scandir`로 직접 열거하게 바꿔, 폴더가 없을 때만 빈 목록이고 그 밖의 열거 오류는 `BlobCopyError`(`blob_copy_failed`)가 된다. 시험은 문서 폴더를 열 때만 `PermissionError`를 내도록 `os.scandir`를 바꿔 끼워 만들었다. 이 PC의 실제 권한 설정으로는 재지 않았다. 변이 11.
2. **같은 줄기를 고른 두 명령이 먼저 끝난 백업을 덮어쓸 수 있었다(`adapters/backup_command.py:244`, `adapters/backup_folder.py`).** 지적은 작업을 먼저 확보한 뒤 줄기를 고르라는 것이다. 줄기는 명령이 자기 행을 넣을 때 함께 적는 것이 명세라 순서는 바꾸지 않았다. 대신 피해가 나는 마지막 자리를 막았다. POSIX의 `os.rename`은 이미 있는 이름을 덮어쓰고 Windows는 거절한다(Python 공식 문서의 서술이고, 이 PC에서는 Windows 쪽만 봤다). `complete()`가 같은 이름의 `.backup`이 이미 있으면 `BackupFolderError`를 올린다. 시험은 `os.rename`을 덮어쓰는 `os.replace`로 바꿔 끼워 Windows에서도 빨강을 본다. 변이 12. 남은 틈은 확인과 이름 바꾸기 사이의 아주 짧은 시간이고, 닿으면 뒤에 온 명령이 `write_failed`로 닫힌다.
3. **이름을 바꾼 뒤 백업 폴더를 디스크에 내려쓰지 않았다(`adapters/backup_folder.py`).** 일부만 받았다. POSIX에서는 이름을 바꾼 뒤 폴더를 `fsync`한다. Windows는 폴더를 파일처럼 열 수 없어 건너뛴다. 내려쓰기가 실패해도 오류를 올리지 않는다. 이름은 이미 바뀌었고, 올리면 `.backup`이 있는 줄기에 실패 기록이 또 놓여 한 줄기가 두 꼴이 되기 때문이다. 폴더를 내려쓰지 못하는 파일 시스템도 있다. 지적은 실패하면 성공을 돌려주지 말라는 것이었고 그 부분은 받지 않았다. 시험 셋 가운데 폴더를 내려쓰는지 보는 시험은 이 PC(Windows)에서 처음부터 초록이라 리눅스 CI에서만 빨강을 본다. 그래서 변이 표에 두지 않았다.
4. **끊으라는 신호가 와도 조각을 내지 않는 덤프 도구는 멈추지 않았다(`app/create_backup.py`).** 읽는 스레드가 `os.read`에서 막혀 있어 `_watched`의 취소 검사에 닿지 못한다. 위 "남긴 것"에서 어림으로 넘겼던 자리이고, 명세(신호를 받으면 그 자리에서 닫는다)와도 어긋나 고쳤다. `DatabaseTools.dump`가 `cancel` 알림을 받고, 어댑터가 알림을 지켜보는 스레드 하나를 띄워 알림이 서면 도구를 죽인다. 읽던 쪽은 끝(EOF)을 받아 `DatabaseToolError`를 올리고, 신호가 선 채 도구가 죽은 길(`_STOP_CAUSED_CODES`)로 `interrupted`가 된다. 지켜보는 스레드는 0.2초마다 덤프가 끝났는지 보고 끝나면 물러난다. 이 포트는 안쪽 인터페이스라 계약이 아니다. 시험은 어댑터 셋과 앱 하나다. 변이 13(알림을 넘기지 않는다)과 14(알림이 서도 도구를 죽이지 않는다)가 빨갛다.

위를 푸시한 뒤 CodeRabbit이 다시 돌아 새 시험 둘에 Minor를 냈고 둘 다 맞아서 고쳤다.

5. **전체 스레드 수를 비교하는 시험이 불안정했다(`test_취소_알림을_지켜보는_스레드는_덤프가_끝나면_남지_않는다`).** 앞 시험의 감시 스레드가 아직 살아 있으면 기준 수에 들어가, 누수가 없어도 수가 줄어 실패할 수 있었다. 호출 전의 스레드 집합을 떠 두고 호출 뒤에 늘어난 스레드만 골라 모두 끝났는지 본다.
6. **신호를 도구가 막히기 전에 보낼 수 있었다(`test_신호가_서면_조각을_기다리며_막힌_덤프_도구도_멈추고_interrupted로_닫는다`).** `.partial`이 생긴 직후에 신호를 보내면 첫 조각에서 `_watched`가 취소를 알아채, `dump`에 알림을 넘기지 않는 회귀도 통과한다. 가짜 도구가 첫 조각 뒤 막히기 직전에 `waiting` 표시를 세우고, 시험은 그 표시를 확인한 뒤 신호를 보낸다. 변이 13이 새 시험에서도 빨갛다.

PR 직전 리뷰에 밀 주장(이번 회차에 새로 쓴 사실 문장):

1. 읽기 권한이 없는 하위 폴더를 `Path.glob`은 오류 없이 건너뛴다(Python 3.12).
2. POSIX의 `os.rename`은 이미 있는 이름을 덮어쓰고 Windows는 `FileExistsError`로 거절한다.
3. 취소 알림이 서면 덤프를 읽는 쪽은 도구가 죽은 실패를 받고, 신호가 선 채라 `interrupted`로 닫힌다.
4. 알림을 지켜보는 스레드는 덤프가 끝난 뒤 늦어도 0.2초 안에 물러난다.

## 다시 돌린 명령과 결과

- `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`(0 오류), `uv run lint-imports`: 리뷰 반영 뒤에 모두 통과했다. 편집기의 pyright 진단이 낡아 있지도 않은 오류를 여러 번 보였으나 실제 `uv run pyright`가 0 오류였다.
- 전체 `uv run pytest -q -p no:cacheprovider`: `6903 passed, 1 failed in 3557.58s (0:59:17)`. 실패 하나는 `tests/tools/test_check_line_separators.py::test_이_저장소의_추적_파일에_날것_줄_구분_문자가_없다`였고, `app/close_interrupted_backups.py`가 CRLF 326줄이어서였다. 바이트 치환으로 LF로 되돌린 뒤 `uv run python tools/check_line_separators.py`가 0으로 끝났다. 전체 pytest는 그 뒤에 다시 돌리지 않았다(줄 끝만 바뀌었고 커밋이 부르는 pre-commit이 전체를 돈다).
- 변이 표 아홉: 모두 기대대로.
- `pnpm -C web verify`: 구현 때 통과했고, 그 뒤 `web/`은 바꾸지 않았다.
- PR 직전 리뷰를 반영한 뒤: `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`(0 오류)가 통과했고, 고친 곳의 시험 45개(`tests/app/test_create_backup.py`, `tests/adapters/test_backup_writer.py`, `tests/adapters/test_blob_source.py`)가 통과했다. 변이 표 열 개가 모두 기대대로 빨갰다. 전체 pytest는 이 반영 커밋의 pre-commit이 돈다.
- PR 봇 회차를 반영한 뒤: `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`(0 오류), `uv run lint-imports`가 통과했고, 고친 곳의 시험(`tests/adapters/test_blob_source.py`, `test_backup_writer.py`, `test_pg_tools_arguments.py`, `tests/app/test_create_backup.py`)이 통과했다. 변이 표 열네 건이 모두 기대대로 빨갰다(`변이 14 모두 기대대로`). 전체 pytest는 이 반영 커밋의 pre-commit이 돈다.
- 재리뷰의 Minor 둘을 반영한 뒤: `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`(0 오류)가 통과했고, `tests/adapters/test_pg_tools_arguments.py`와 `tests/app/test_create_backup.py`가 통과했다. 변이 표 열네 건이 다시 모두 기대대로 빨갰다. 전체 pytest는 이 반영 커밋의 pre-commit이 돈다. 앞 커밋의 pre-commit은 변이 표 검사에서 `database_tools_mutations.toml`의 `pg_tools.py` 원문이 어긋나 한 번 막혔고(`finally`에 `finished.set()`이 늘었다), 원문을 고친 뒤 그 표의 변이 19건이 모두 기대대로 빨갰다.
- 첫 커밋(`3297d75`)의 pre-commit은 변이 표 검사(다른 기능의 표 넷이 가리키던 원문이 이 변경으로 어긋나 있어 고쳤다)를 포함해 모두 통과했다.

## 회고

후보 여섯, 승인 둘, 기각 넷, 넘김 없음.

승인:

1. **`manual-full-pytest-sequential`(6회차).** 사건: 셀프 리뷰를 반영한 뒤 손으로 친 `uv run pytest -q`가 병렬 없이 59분 17초(`6903 passed, 1 failed`) 걸렸고, 커밋의 pre-commit이 같은 시험을 다시 돈다. 층: `CLAUDE.md` 검증 명령의 줄(대기열이 처방을 적어 두었다). 되돌림: PR 하나. 이미 5회차를 넘겨 chore 배치 조건이다.
2. **`crlf-from-script-edits`의 12회차 → 새 항목 `crlf-found-only-by-full-pytest`.** 사건: 작업 사본의 CRLF가 59분짜리 전체 pytest의 끝에서야 보였다(같은 검사를 손으로 치면 몇 초). 닫힌 항목이 Write·Edit 뒤의 계기 훅이 CRLF를 알리지 않고, 같은 사건이 편집 도구에서 나면 훅 후보로 올린다고 남긴 자리다. 이번 CRLF가 편집 도구에서 났는지는 가리지 못했으나 처방은 도구와 관계없이 작업 사본의 CRLF를 일찍 알리는 것이다. 층: 훅(계기 훅). 되돌림: PR 하나.

기각:

3. **워크트리 가드가 복합 `git` 명령과 heredoc로 이은 명령을 거부한 일(둘).** 앱 가드가 그 자리에서 막고 이유를 알렸고 명령을 나눠 쳐서 풀렸다. 이미 막거나 알린 것이다.
4. **편집기의 pyright 진단이 낡아 있지도 않은 오류를 거듭 보인 일.** 하네스가 아니라 IDE 상태의 문제이고, 막는 검사(`uv run pyright`)가 있다. 앞 티켓 회고(05)에서도 같은 판정이었다.
5. **처음 쓴 신호 시험이 처음부터 초록이었던 일.** 같은 세션에서 변이로 시험이 빨강을 보지 못함을 알아채고 결정적인 시험으로 바꿨다. 원칙 I과 변이 확인이 이미 잡는 자리다.
6. **셀프 리뷰로 고친 코드가 변이 7의 원문과 어긋난 일.** 이 세션이 변이를 직접 돌려 커밋 전에 잡았다(`precommit-mutations-after-tests`가 센 일은 pre-commit이 늦게 알리는 비용이고, 이번에는 그 비용이 나지 않았다).

## 다음

- **이 PR의 봇 회차와 병합.** 이 세션이 `next-session`의 `merge.md` "워크트리에서 병합할 때"대로 이어서 한다.
- **병합 뒤 프론티어.** 06이 병합되면 08과 07이 열린다(`.scratch/plan.md`가 계산한다). 09의 작업자가 `create_backup`을 부른다. 예약의 작업이면 예약이 켜져 있는지 먼저 거르는 것은 09의 몫이다(티켓 06 `## Comments`). 보관 정리를 이 명령에도 거는 것은 11의 몫이다.
- **다섯 칸 이월.** 이 티켓은 `BackupJobOptions`에 칸을 더하지 않았다. 05가 넘긴 "다섯 칸" 이월은 그대로 다섯 칸이다.
- **글자 충돌.** 형제 워크트리 `glossary-release-number-names`가 PR 서식, 헌법 README, `operations.md`, `ports.py`를 같이 고친다. 나중에 병합하는 쪽이 푼다.
- **뒤로 넘긴 일.** 위 "남긴 것"의 `size_bytes`의 뜻과 `_failure_of`의 로그는 09나 11이 같은 자리를 만질 때 같이 본다(신호 반응 지연은 PR 봇 회차에서 고쳤다).
- **같은 줄기를 고른 두 명령.** 같은 초에 친 두 명령이 같은 줄기를 고르면 뒤에 온 쪽이 `write_failed`로 닫히고 먼저 끝난 백업은 남는다. 줄기를 작업을 확보한 뒤에 고르게 바꾸려면 줄기를 행을 넣을 때 함께 적는다는 명세 문장과 `start_backup_job`이 같이 바뀌어야 한다. 이 티켓에서는 하지 않았다.
