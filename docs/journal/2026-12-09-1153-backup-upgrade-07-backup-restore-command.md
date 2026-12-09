# backup-upgrade 07: `backup restore` 명령 · 2026-12-09

`backup-upgrade` 티켓 묶음의 일곱째 티켓(`.scratch/backup-upgrade/issues/07-backup-restore-command.md`)을 `/implement`로 구현한 세션의 기록이다(Sonnet 5.5 / high). 브랜치는 `feature/07-backup-restore-command`이고 작업은 같은 이름의 워크트리에서 했다. 일이 일어난 차례대로 절을 덧붙인다.

## 한 것

- **도메인(`domain/`).** `backup_restore.py`가 복원이 쓰는 값과 규칙을 모은다. 백업에 든 멤버 이름의 꼴(`is_blob_member`, `is_known_member`), 릴리스 번호 견주기(`backup_is_newer_release`, `X.Y.Z`와 `X.Y.Z-rc.N`, 개발 체크아웃 `0.0.0`은 견주지 않는다), 모양 번호 판정(`judge_revision`, `0007` 이상), 확인값 파일 읽기(`parse_checksums`), 덮어쓸 데이터베이스의 모습(`DatabaseState`), 손댄 이름(`RestoreTouched`)이다. 실패 코드 `restore_cancelled`와 `DatabaseUnreachableError`, `BackupNotFoundError`, `BackupArchiveError`를 더했다. 포트는 `DatabaseTools.restore`가 psql의 표준 출력을 돌려주게 바뀌었고, `BackupFolder.open_archive`와 `BackupArchive`, `BlobRestoreTarget`, `RestoreProbe`, `RestoreTouch`가 새로 생겼다.
- **어댑터.** `LocalBackupFolder.open_archive`는 링크, 폴더, 없는 파일을 `BackupNotFoundError`로, zip이 아닌 파일을 `BackupArchiveError`로 가른다. `LocalBlobTarget`은 원본을 비우고(`blobs/` 아래만, 링크는 링크만) 채운다(같은 폴더의 임시 파일에 쓰고 확인값을 대 본 뒤 이름을 바꾼다). `PgTools.restore`는 psql을 `-X -q --single-transaction -v ON_ERROR_STOP=1`로 띄워 잠금 기한, `public`을 다시 만드는 다섯 문장, `pg_restore --no-owner -f -`의 SQL, 손대기 SQL을 차례로 넣고 psql의 표준 출력을 별도 스레드로 비워 끝쪽 1 MiB만 돌려준다. `pg_restore`가 실패하면 SQL 끝에 일부러 실패하는 가드를 붙여 트랜잭션이 커밋되지 못하게 한다. `PostgresRestoreProbe`는 모양 번호를 먼저 읽고 이 서버의 번호일 때만 문서를 세며, 다른 접속은 이름 없이 수로 센다. `PostgresRestoreTouch`는 손대기 넷을 한 문장으로 하고 `RESTORE-TOUCH <JSON>` 한 줄을 찍는다.
- **유스케이스(`app/restore_backup.py`).** `prepare_restore`가 읽기만 하는 확인 여덟을 하고 덮어쓸 것을 보일 계획을 낸다. `apply_restore`가 데이터베이스 단계와 원본 단계를 차례로 하고, 데이터베이스 단계 실패(`RestoreDatabaseFailed`, 전부 그대로)와 원본 단계 실패(`RestoreBlobsFailed`, 데이터베이스는 복원됨)를 가른다.
- **명령(`adapters/restore_command.py`, `main.py`).** `rag-engine backup restore <이름> [--yes]`다. 개요와 진행과 까닭은 표준 오류로, 끝의 "확인할 것" 다섯만 표준 출력으로 간다. 종료 코드는 0과 1이고 인자가 틀리면 argparse의 2다. 뜰 때 백업 폴더를 확인한다(`backup create`와 같다). 로그 이벤트는 `restore_started`, `restore_finished`, `restore_failed`이고 도구가 낸 글은 터미널에만 보인다.
- **계약과 화면.** `openapi.json`의 `last_error_code`에 `restore_cancelled`가 늘었고 화면의 API 코드를 다시 만들었다. `web/apps/admin/api/failure/messages.ts`에 문구를 더했다.
- **문서.** `docs/constitution/tech.md`의 관리 명령 줄과 컨테이너 줄(서버와 작업자 이미지에 도구 셋이 든다)을 고쳤다. 헌법 버전은 2.0.9(patch)다. `GLOSSARY.md`의 "관리 명령"에 복원을 더했다.

## 설계에서 부딪힌 것

- **psql 표준 출력을 받으면 파이프가 찬다.** 손대기가 찍는 이름을 읽으려고 psql의 표준 출력을 파이프로 받는데, 읽지 않으면 psql이 파이프에 쓰다 멈춘다. 별도 스레드가 계속 비우고 끝쪽 1 MiB만 남긴다(`FAKE_PG_PSQL_FLOOD`로 군더더기를 많이 내는 도구를 만들어 시험했다). 닫기는 그 스레드가 끝난 뒤에 한다.
- **자기 연결이 "다른 접속"으로 센다.** 프로브가 풀을 쓰면 읽기를 거듭할 때 남은 풀 연결이 다른 접속으로 잡혀 거절하게 된다. `NullPool`로 읽을 때마다 연결을 닫는다. 시험 `읽기를_거듭해도_읽는_쪽의_접속은_다른_접속으로_세지_않는다`가 본다.
- **손대기의 이름을 믿는 자리.** psql의 표준 출력에는 덤프 SQL이 찍는 글이 섞일 수 있어서, 읽는 쪽은 마지막 `RESTORE-TOUCH` 줄만 믿고 JSON을 엄격하게(strict) 읽는다. 읽지 못해도 복원은 끝까지 가고 "확인할 것"이 "읽지 못했습니다"로 바뀐다.
- **원본 단계 실패 시험을 진짜로.** 처음에는 원본 쓰기를 가짜 예외로 실패시켰는데 티켓이 진짜 파일 시스템을 요구한다. 두 단계가 같은 백업 파일을 따로 열므로 `y`를 받는 순간 시험이 파일의 원본 멤버만 바꾼다(처음에는 데이터베이스 단계 뒤 `clear()`에서 바꿨는데 열려 있던 핸들이 옛 바이트를 읽어 실패가 나지 않았다. 준비 단계가 끝난 뒤 새로 여는 시점으로 옮겼다).

## 변이로 빨강 보기

표는 `.scratch/backup-upgrade/probes/backup_restore_mutations.toml`이고 변이 일곱이 모두 기대대로 빨개졌다(`PYTHONUTF8=1 uv run python tools/mutate.py .scratch/backup-upgrade/probes/backup_restore_mutations.toml`, 마지막 줄 `변이 7 모두 기대대로`). 표지는 시험 소스에 없는 받은 값에서 골랐다(처음 쓴 표지는 시험 소스에 글자 그대로 있어 도구가 거부했다. 자리표 표지로 한 바퀴 돌려 전체 출력을 보고 다시 골랐다).

1. 다른 접속이 있어도 복원한다.
2. 터미널이 아니고 `--yes`도 없어도 묻지 않고 복원한다.
3. 복원 전 원본을 비우지 않는다.
4. 손대기 문장을 같은 트랜잭션에 넣지 않는다.
5. 확인할 것을 표준 출력이 아니라 표준 오류로 찍는다.
6. 백업 폴더를 쓸 수 있는지 뜰 때 보지 않는다.
7. 데이터베이스 단계가 실패해도 실패 로그를 남기지 않는다.

## 셀프 리뷰(/code-review)

범위는 기준 `3e7c971`, 추적 수정 17개, 새 파일 17개, 커밋 없음이다. 표준 축은 Critical과 Major 없이 확정 여섯(모두 Minor)과 Nit·휴리스틱을 냈고, 명세 축은 명세에서 벗어난 둘(원본 단계 실패 때의 출력, 확인 7의 폴더 만들기)과 문장 출처·독스트링 같은 문서 지적을 냈다. 앞의 둘은 모두 고쳤다.

**고친 것**

- 원본 단계가 실패해도 "확인할 것"을 찍던 것을 걷었다. 명세 "복원"은 그 사실과 "같은 명령을 다시 돌리면 …" 한 줄만 찍고 1로 끝나라고 한다. 다시 돌린 명령이 같은 다섯 줄을 찍는다. `RestoreBlobsFailed`가 `touched`를 싣던 것도 지웠다.
- 읽기만 하는 확인 7이 데이터 폴더를 만들던 것을 고쳤다(명세 "읽기만 하는 확인"). 폴더가 없으면 만들지 않고 그 위에서 처음 있는 폴더에 쓸 수 있는지(`os.access`)만 본다. 남은 자리도 그 폴더로 잰다. 시험은 `만들지_않고`로 바꿨고 `mkdir`을 되넣어 빨강을 봤다.
- `restore_touch.read`가 `splitlines()`로 줄을 가르던 것을 `split("\n")`으로 바꿨다. 원천 이름에 U+2028·U+2029·U+0085가 있으면 PostgreSQL의 JSON이 이스케이프하지 않아 표식 줄이 쪼개져 "읽지 못했습니다"로 떨어졌다. 시험 도우미 `_line`이 `ensure_ascii`로 그 문자를 이스케이프해 처음 쓴 시험은 코드를 깨뜨려도 초록이었다. `ensure_ascii=False`로 바꾸고 `splitlines()`로 되돌려 세 건이 빨개지는 것을 봤다.
- `_stop(process, *, close_stdout=True)`의 불리언 인자를 없애고 `_stop_keeping_stdout`을 따로 두었다(CODING_STANDARDS "불리언 플래그 인자를 만들지 않는다").
- `domain/errors.py` 머리 독스트링의 "작업 코드 스물여덟"을 스물아홉으로 고쳤다. `_ZipBackupArchive`의 독스트링은 "이름 그대로 내기만 한다"가 거짓이라(NUL 뒤가 잘리고 Windows에서 역슬래시가 슬래시로 바뀐다) 실제 동작으로 고쳤다. `restore_backup.py` 머리의 "데이터베이스에 닿는지는 맨 먼저 본다"는 이름 확인이 먼저라 맞게 고쳤다.
- `psql` 출력 상한 시험이 `<=`만 봐서 상한이 8바이트여도 초록이었다. 3 MiB를 흘리고 정확히 상한만 남는지(`==`) 본다.
- `main.py`가 `restore`가 아니면 모두 `backup create`로 가던 것을 `create`를 명시하게 했다. 08이 `list`와 `delete`를 더하면 그 둘이 `create`로 빠졌을 것이다.
- 티켓 수용 기준의 "문장은 명세 그대로다"를 티켓 주석에서 바로잡았다. 명세가 글자로 정한 것은 1번 끝 한 줄뿐이고 3·4·5번과 "읽지 못했습니다" 문장의 낱말은 이 구현이 지었다.

**남긴 것과 이유**

- 서명 키·로그인 주장(명세 축 (c)2): 이 변경이 쓴 글에는 ADR 0028 "복원"의 범위("백업에 들어 있던 로그인")를 넘는 문장이 없다. 시험이 백업한 때의 비밀번호와 그 전에 받은 로그인 증표가 통하고 백업 뒤에 바꾼 비밀번호는 401임을 본다. 고치지 않았다.
- 스케줄 끄기가 `updated_at = now()`를 쓰는 것(명세 축 (b)3): 되돌린 데이터베이스의 행을 바꾼 때를 적는 것이라 맞고, 명세가 막지 않는다.
- 확인 8(다른 접속)을 확인 뒤 한 번만 보는 것(명세 축 (d)1): 확인 뒤 `y`를 기다리는 동안 새 접속이 생길 수 있다. 명세가 정한 차례(읽기 확인 → 보이고 확인받기)와 같고, 이 구멍은 서버와 작업자를 멈추고 복원한다는 안내가 메운다. 그대로 두었다.
- 표준 축 5번(`write`의 `except OSError` 안의 판정과 `_apply`의 되풀이)과 휴리스틱(`EXIT_OK` 중복, `ask=input` 인자, `assume_yes`·`stdin_is_terminal` 묶음, `restore`가 `bytes`를 내는 CQS 문제, `BackupArchive`의 "아카이브" 낱말, sha256 세는 반복 셋)은 판단 항목이라 남겼다. `DatabaseTools.restore`가 `bytes`를 내는 것은 티켓 03이 이음매를 정한 뒤 이 티켓이 얹은 것이라 바꾸려면 포트 계약을 다시 열어야 한다.

**PR 직전 리뷰에 밀 주장**(이 반영으로 새로 쓴 사실 문장)

1. "읽기만 하는 확인은 데이터 폴더를 만들지 않는다. 쓸 수 있는지는 있는 폴더에 빈 파일을 만들었다 지워서, 없는 폴더는 그 위에서 처음 있는 폴더의 `os.access`로 본다."
2. "원본 단계 실패는 '확인할 것'을 찍지 않는다. 같은 명령을 다시 돌리면 같은 다섯 줄이 나온다."
3. "`restore_touch.read`는 `\n`으로만 줄을 가르므로 U+2028·U+2029·U+0085가 든 원천 이름도 한 줄로 읽는다."
4. "`_ZipBackupArchive.member_names`는 `zipfile`이 읽은 대로 내고 NUL 뒤를 자르며 Windows에서 역슬래시를 슬래시로 바꾼다."

## PR 직전 리뷰

- **CodeRabbit CLI는 돌지 못했다.** 에이전트가 `coderabbit review --agent --include-untracked`를 요청하자 자동 모드 분류기가 변경된 소스를 외부 서비스로 보내는 일로 보고 거부했다(사유 `Sensitive Information Leakage`). 명령은 시작되지 않았고 한도도 쓰지 않았다. 거부를 우회하지 않았고(다른 길로 같은 호출을 하지 않았다), 운영 문서 "리뷰 파이프라인"의 대체 길인 `bug-perf-review`와 `/security-review`로 갔다.

- **버그·성능 축(`bug-perf-review`).** 유효 4, 보류 4, Critical·Major 없음. 이 PC에는 `psql`·`pg_restore`가 없어 도구를 실제로 돌리는 길은 못 갔다고 보고했다. 밀어 달라고 한 네 문장(폴더를 만들지 않는다, 원본 단계 실패는 확인할 것을 찍지 않는다, `\n`으로만 가른다, `zipfile` 이름)은 직접 불러 맞다고 확인했다(역슬래시 치환만 문서로 판정).
  - **고친 것.** ① 위 폴더를 탐색할 권한이 없으면 `Path.exists()`가 원시 `PermissionError`를 올려 명령이 트레이스백으로 끝나던 것을 `BlobCopyError`로 바꿨다(`check_writable`을 `try` 하나로 묶고 도우미로 쪼갰다. 시험 `위_폴더를_탐색할_권한이_없으면_…`). ② 확인 물음 "이 백업으로 덮어쓸까요?"가 `input(prompt)` 때문에 표준 출력으로 나가 `> out.txt`처럼 출력만 돌리면 사람에게 보이지 않던 것을 표준 오류로 옮겼다(`_ask_on_stderr`. 시험은 물음이 표준 오류에 있고 표준 출력에 없음을 본다).
  - **남긴 것.** ③(봇 회차에서 고쳤다. 아래 "PR 봇 리뷰 반영") `blobs/`가 보통 파일이거나 따로 붙은 마운트 지점이면 확인 7이 통과하고 데이터베이스가 커밋된 뒤 `clear()`가 멈춘다: 단독 compose는 `data:/data` 볼륨 하나라 지원하는 설치는 걸리지 않고, `blobs/` 점검과 "아래만 비우기"는 명세가 정하지 않은 계약 변경이라 남겼다(Windows에서 `os.access`가 디렉터리에 늘 참인 차이도 개발 PC에 한정). ④ 복원이 백업 폴더에 쓰기를 요구하는 것은 명세가 정한 동작이다(명세 367행: `create`·`list`·`delete`·`restore`는 뜰 때 그 폴더가 있고 쓸 수 있는지 본다). 읽기 전용 마운트를 허용하자는 제안은 명세를 바꾸는 일이라 남겼다.
  - **보류(사용자 판단이 필요해 이 PR에서 하지 않음).** `--single-transaction` 대신 `BEGIN`과 성공 때만 `COMMIT`을 쓰면 파이썬 프로세스만 SIGKILL로 죽은 경우에도 반쪽 SQL이 커밋되지 않는다(명세의 `psql` 옵션을 바꾼다). 데이터베이스가 커밋된 뒤 Ctrl-C 정책(끝까지 기다릴지). 자리 확인에 백업 만들기의 10% 여유를 줄지. 확인을 지난 뒤 확인 8(다른 접속)을 `y` 직후 다시 부를지와 긴 확인 동안 "확인하는 중입니다" 줄을 찍을지. 모두 Minor이고 명세의 결정을 바꾸므로 후속 후보로 이 일지에 적는다.
- **보안 축(`/security-review`).** 80% 넘는 확신의 지적은 없었다. 읽은 범위는 새 소스 전부이고 경로 탈출과 링크, 명령·SQL 주입, 덤프 안의 psql 메타 명령(서버 이미지의 도구는 PostgreSQL 18이고 그 `pg_restore`가 `\restrict`로 막는다), 접속 주소 유출, 손대기 출력의 신뢰, 확인값 우회를 봤다. 보류한 것 하나: 변조된 덤프의 원천 이름에 터미널 제어 문자가 들면 "확인할 것"이 그대로 찍는다. 백업 파일을 바꿀 수 있는 쪽은 확인값 파일도 같이 고칠 수 있고(확인값은 깨짐 탐지이지 변조 탐지가 아니다) 찍는 곳이 운영자의 터미널이라 하드닝으로 보고 고치지 않았다.

## PR 봇 리뷰 반영(CodeRabbit, PR #171 첫 회차)

Major 다섯. 첫 봇 회차라 지적마다 판정했다. 위 "PR 직전 리뷰"의 남긴 것 ③(`blobs/` 점검)은 봇이 같은 자리를 Major로 다시 냈고, 읽기만 하는 확인 7 안에서 끝나 명세의 결정을 바꾸지 않는다고 다시 봐서 이번에 고쳤다.

- **고친 것.**
  1. `blobs`가 폴더가 아니라 보통 파일이면 확인 7이 데이터베이스를 바꾸기 전에 거절한다("원본 폴더(blobs) 자리를 폴더가 아닌 것이 차지하고 있다").
  2. `blobs` 아래 폴더 가운데 쓰기·탐색 권한이 없는 것이 있으면 거절한다. `os.walk`로 폴더만 훑고(`onerror`로 읽지 못한 폴더를 건너뛰지 않는다) 폴더마다 `os.access`를 본다. 아무것도 지우지 않는다.
  3. 백업 폴더가 `blobs` 안이거나 `blobs` 자신이면 거절한다(`LocalBlobTarget(keep_out=…)`을 `restore_command`가 `RAG_BACKUP_DIR`로 채운다). 기본 배치(`/backups`와 `/data`가 따로)는 그대로 통과한다. `blobs`가 링크이면 링크만 지우므로 이 검사에서 뺀다.
  4. 거절 문구가 까닭을 싣는다: "파일 저장소를 복원에 쓸 수 없습니다: <까닭>". 까닭은 경로가 없는 고정 문장이다(원칙 V).
  시험: `test_blob_restore_target.py`에 다섯 건(파일, 지울 수 없는 폴더, 지울 수 있는 폴더, 백업 폴더가 안/자신, 백업 폴더가 옆자리), `test_backup_restore_command.py`에 명령 한 건(백업 폴더가 `blobs/backups`이면 1로 끝나고 백업 파일과 표가 그대로).
- **남긴 것과 이유.**
  - `pg_restore`가 아니라 파이썬만 SIGKILL로 죽으면 `--single-transaction`이 EOF에서 커밋해 반쪽 SQL이 남을 수 있다는 지적(`pg_tools.py`). 지적이 맞는 갈래다. 다만 `BEGIN`과 성공 때만 `COMMIT`으로 바꾸는 것은 명세 "복원"과 티켓 03·07이 정한 `psql` 옵션 줄을 바꾸는 일이고(변이 표 `database_tools_mutations.toml`과 03의 시험도 그 옵션을 본다) 사용자 판단 몫이다. 같은 백업으로 같은 명령을 다시 돌리면 `public`을 처음부터 다시 만들어 맞춰지므로 데이터는 잃지 않는다. 위 "PR 직전 리뷰"의 보류 첫 항목과 같은 것이라 "다음"에 올린다. 봇이 "COMMIT 방식으로는 막을 수 없다"고 쓴 것은 `--single-transaction`을 뺀 `BEGIN`·`COMMIT` 방식에는 맞지 않는다(EOF에 `COMMIT`이 없으면 연결이 끊기며 되돌려진다).
  - 정상으로 만든 백업이 `checksums.json` 64 MiB 상한(원본 약 35만 개)을 넘으면 복원이 확인 단계에서 거절되는 계약 차이(`restore_backup.py`). 생성은 상한이 없다. 지금 제품 규모에서는 닿지 않고, 고치려면 확인값 파일을 스트리밍으로 읽는 설계(또는 생성 쪽 상한)를 정해야 해서 이 PR의 범위를 넘는다. 후속 후보로 "다음"에 올린다. 그 사이 상한을 넘으면 복원은 아무것도 바꾸지 않은 채 거절한다(데이터는 잃지 않는다).
- **이 라운드에서 새로 쓴 사실 문장**(다음 리뷰층이 겨냥할 것): ① `os.walk`의 기본 `onerror`는 읽지 못한 폴더를 말없이 건너뛴다. ② `blobs`가 링크이면 `clear()`가 링크만 지우므로 그 안의 백업 폴더는 지워지지 않는다. ③ 봇이 쓴 `COMMIT` 방식 반박은 `--single-transaction`을 뺀 방식에는 맞지 않는다.
- **2회차(CodeRabbit이 `3ec2cf2`에 낸 둘).** 두 번째 회차부터는 Critical·Major만 고친다.
  - 고친 것(Major): 백업 폴더가 `blobs` 안의 링크를 거쳐 닿는 배치(`RAG_BACKUP_DIR=/data/blobs/link`이고 `link`가 바깥 폴더를 가리킴)는 풀어 본 위치가 `blobs` 밖이라 1회차 검사를 통과하는데, `clear()`가 그 링크를 지워 설정한 백업 경로가 사라지고 서버가 뜰 때 백업 폴더 검사에서 거절된다. 이제 링크를 풀지 않은 적힌 그대로의 위치도 `blobs` 아래인지 본다. `blobs` 자체가 링크인 배치도 같은 눈으로 본다(링크를 지우므로). 풀어 본 위치를 보는 눈은 `blobs`가 링크가 아닐 때만 쓴다. 시험 세 건(링크를 거침, `blobs`가 링크, 가리키는 곳 옆은 통과).
  - 남긴 것(Minor): 임시 삭제된 원천도 복원이 일시 중지에 넣고 "확인할 것"이 그 이름에 지금 동기화와 다시 시작을 안내한다는 지적(`restore_command.py`). 임시 삭제된 원천은 화면에서 복구 단추만 보이므로 안내가 의도한 삭제를 되돌리게 할 수 있다. 맞을 가능성이 높으나 Minor라 이 회차에서는 고치지 않고 "다음"에 후속 후보로 올린다.
- **pre-commit 첫 시도.** pytest `1 failed, 7257 passed`(957초). 실패한 `tests/server/test_dashboard_backup_closing.py::test_대시보드를_읽으면_끊긴_백업을_닫는다`는 읽기 시간 초과(`httpcore.ReadTimeout`)였고 따로 돌리면 3건 통과했다(이 변경과 닿지 않는 파일이고 전체 병렬 부하에서만 흔들렸다. 원인은 가리지 못했다).
- **CI.** 이전 헤드의 `web` 잡이 `DocumentsPage.test.tsx`에서 한 번 더 빨갰다(앞서는 `SearchTestPage.test.tsx`). 둘 다 이 변경이 건드리지 않은 화면이고 따로 돌리면 통과하는 흔들림으로 본다(원인은 가리지 못했다).

## 다시 돌린 명령과 결과

- 봇 리뷰 반영 뒤: `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`(0 오류), `uv run lint-imports` 통과. `tests/adapters/test_blob_restore_target.py`, `tests/app/test_restore_backup.py`, `tests/test_backup_restore_command.py` 99건 통과.
- `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`(0 오류), `uv run lint-imports`: 통과했다.
- 명령 시험 `tests/test_backup_restore_command.py` 22건과 어댑터·앱·도메인 시험 418건이 통과했다(셀프 리뷰 반영 뒤. 시험 파일은 `RAG_TEST_DATABASE_URL`을 주고 따로 돌렸다). 변이 표 7건도 반영 뒤 다시 돌려 모두 기대대로 빨개졌다.
- PR 직전 리뷰를 반영한 뒤: `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`(0 오류), `uv run lint-imports` 통과. `tests/adapters`, `tests/domain`, 앱·명령 시험 1575건 통과(`-x`, 271초). 변이 표 7건 다시 기대대로.
- 첫 커밋 시도(pre-commit 전체 검사 24분): pytest `2 failed, 7116 passed`. 하나는 위 회고 8의 CRLF가 만든 `test_이_저장소의_추적_파일에_날것_줄_구분_문자가_없다`였고, 다른 하나 `tests/contract/test_search_complete.py::test_메타데이터와_갱신일이_결과에_실리고_바꾼_값이_unchanged_수집_뒤_검색에_나온다`는 따로 돌리면 통과한다(50건 통과, 이 변경과 닿지 않는 파일이고 전체 병렬 부하에서만 흔들렸다. 원인은 가리지 못했다). 훅 둘(`check-line-separators`, `check-mutations`)은 위 8·9로 고쳤고 변이 표 7건을 다시 돌려 기대대로였다.
- `pnpm -C web verify`: 통과했다(단위 시험 1454건).
- `uv run python tools/run_checks.py`: 한 번째는 `restore_files.py`의 빈 목록 형 때문에 pyright가 실패해 고쳤다. 같은 실행의 pytest는 `6 failed, 7106 passed, 2 errors in 1464.52s`였고, 실패한 시험 파일 넷(`test_reindex_locking.py`, `test_admin_search.py`, `test_sync_round_trip.py`, `test_sync_deletes_round_trip.py`, 모두 이 변경과 닿지 않는 파일)을 따로 돌리니 39건이 모두 통과했다(166초). 전체를 병렬로 돌 때 생긴 부하 탓으로 본다(재현하지 않았고 원인은 가리지 못했다).
- `uv run python tools/sibling_overlap.py`: 번호 겹침 없음(헌법 2.0.9). 먼저 한 번은 github.com에 닿지 못해 2로 끝났고 다시 쳐서 통과했다.

## 회고

후보 아홉, 승인 0, 기각 아홉, 넘김 0. 대기열 만료 후보도 없었다(`queue_open_rows.py`가 "만료할 항목 (없음)"으로 답했다).

기각(모두 "이미 있는 검사·훅·도구가 그 자리에서 막거나 알린 것"이거나 "받아들여 닫은 종류"다):

1. **40줄을 넘는 heredoc을 훅이 두 번 막은 일.** 훅이 막으면서 Write 도구를 쓰라고 알렸고 그대로 풀렸다.
2. **시험 소스에 `# type: ignore`를 한 번 쓴 일(`_digests`의 동적 SQL).** 쓴 직후 내가 `psycopg.sql`로 바꿨고, 커밋에 들어가는 길에는 `check-type-escapes`가 이미 있다.
3. **`tests/support/restore_files.py`의 pyright 오류를 전체 검사가 끝난 뒤에야 읽은 일.** 러너는 pyright 실패를 51초에 로그에 찍었고, 내가 러너가 끝날 때까지 로그를 열지 않았을 뿐이다.
4. **전체 pytest가 부하에서 여덟 건 흔들린 일(개별로 돌리면 39건 통과).** 부하에서만 빨간 시간·순서 시험 종류는 사용자가 2026-11-15에 닫은 채 두기로 한 종류라 이 사건은 일지에만 적는다.
5. **변이 표지가 시험 소스에 글자 그대로 있어 `tools/mutate.py`가 거절한 일.** 도구가 이유와 고치는 길을 알렸고, 자리표 표지로 한 바퀴 돌려 전체 출력을 보고 고르는 길이 도구 설명에 적혀 있다.
6. **일지 파일을 쓰려는 파이썬 heredoc에서 `"y\n"`이 진짜 줄바꿈으로 바뀐 일.** `ruff check`가 바로 구문 오류로 잡았다.
7. **`sibling_overlap.py`가 한 번 github.com에 닿지 못해 2로 끝난 일.** 도구가 "원인을 고쳐 다시 친다"고 알렸고 다시 쳐서 통과했다.
8. **두 파일이 CRLF 줄 끝으로 저장돼 첫 커밋 시도에서 `check-line-separators` 훅과 그 저장소 시험이 막은 일.** 훅이 파일과 고치는 길을 알렸고 바이트로 LF로 바꿔 풀었다.
9. **변이 표 7번의 표지가 pytest가 풀어 쓴 단언 줄이라 첫 커밋 시도에서 `check-mutations` 훅이 거절한 일.** 훅이 이유와 고치는 길을 알렸다. 단언에 메시지를 달고 그 메시지의 받은 값을 표지로 골랐다.

## 다음

- **이 PR의 병합.** 이 세션이 `next-session`의 `merge.md` "워크트리에서 병합할 때"대로 이어서 한다.
- **08과의 글자 충돌은 이 PR이 풀었다.** 08(#170)이 먼저 `dev`에 병합돼 `git merge origin/dev`에서 `errors.py`(`restore_cancelled`와 `backup_not_found`·`backup_in_progress`를 모두 둔다), `ports.py`(`open_archive`와 `delete_finished`를 모두 둔다), `main.py`(하위 명령 넷의 분기와 함수), `GLOSSARY.md`의 관리 명령 풀이가 충돌했다. 계약 파일 둘(`openapi.json`, 화면의 API 코드)은 `dev` 쪽을 받고 `tools/export_openapi.py`와 `pnpm -C web run generate:api-client`로 다시 만들었다(결과는 `dev`보다 `restore_cancelled` 한 줄만 늘었다). `tech.md`의 관리 명령 줄에 `backup list`, `backup delete <이름>`을 더했다(티켓 07 수용 기준: 08이 먼저 병합되면 그 둘도 든다). 합친 뒤 `ruff`, `pyright`, `lint-imports` 통과, 서버·계약·도메인·앱·명령 시험 2028건 통과.
- **사용자 판단이 필요한 후속 후보.** ① `--single-transaction` 대신 `BEGIN`과 성공 때만 `COMMIT`(SIGKILL 갈래, 위 "PR 봇 리뷰 반영"과 "PR 직전 리뷰"). 명세 "복원"과 티켓 03의 옵션 줄, 변이 표와 시험을 함께 바꾼다. ② `checksums.json` 64 MiB 상한과 생성의 무제한 사이의 차이(원본 약 35만 개부터). 확인값 파일을 스트리밍으로 읽거나 생성 쪽에 상한을 둔다. ③ 복원이 일시 중지에 넣는 원천에서 임시 삭제된 것을 빼거나 "확인할 것"에서 따로 안내하기(2회차 Minor. 지금 안내는 임시 삭제된 원천에 지금 동기화와 다시 시작을 시킨다). ④ 데이터베이스 커밋 뒤 Ctrl-C 정책, 자리 확인의 10% 여유, 확인 8을 `y` 직후 다시 부를지.
- **병합 뒤 프론티어.** 07이 병합되면 13(백업 화면의 복원 안내)과 16(설치 안내와 복원 장면)이 열린다. 13은 `restore_cancelled`의 화면 문구가 목록에서 어떻게 보이는지도 본다.
