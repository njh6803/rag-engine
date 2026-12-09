# backup-upgrade 09: 지금 백업과 작업자가 만드는 백업 · 2026-12-09

`backup-upgrade` 티켓 묶음의 아홉째 티켓(`.scratch/backup-upgrade/issues/09-backup-now-and-worker-backups.md`)을 `/implement`로 구현한 세션의 기록이다(Sonnet 5.5 / high). 브랜치는 `feature/09-backup-now-and-worker-backups`이고 작업은 같은 이름의 워크트리에서 했다. 10(백업 예약 API)과 15(업그레이드 시험)가 나란히 도는 세션이었다.

## 한 것

- **관리 API `POST /api/v1/admin/backups`(`create_backup`).** 본문이 없고 202와 작업의 ID(`job_id`)를 낸다. 이미 대기 중이거나 도는 백업 작업이 있으면 409 `backup_in_progress`다. "한 번에 하나"는 작업 표에 이미 있던 부분 유일 색인이 지키고 새 장치를 짓지 않았다. 새 포트 메서드 `JobQueue.enqueue_backup`이 `INSERT … ON CONFLICT DO NOTHING`으로 넣고 넣었을 때만 `NOTIFY rag_jobs`를 보낸다. 유스케이스 `request_backup_now`가 옵션 칸에 `trigger: now`만 적는다(줄기는 작업자가 정한다). 작업을 넣기 전에 05가 지은 닫는 차례(`close_and_log`)로 기한이 지난 도는 백업 작업을 닫고 남은 `.partial`을 치운다. 닫기가 멈춰도 요청은 실패하지 않고 그 작업을 도는 백업으로 쳐서 409다.
- **권한과 계약.** 권한 표에 `create_backup`을 `manage_backups` 줄로 더했다. `openapi.json`과 화면의 API 코드를 다시 만들었고 계약 시험의 `OPERATION_COUNT`를 50으로 올렸다.
- **작업자가 `backup` 작업을 꺼내 만든다.** `NON_INDEX_JOB_KINDS`에 `BACKUP`을 더했다. `worker/backup_job.py`의 `run_backup_job`이 꺼낸 작업과 멈춤 표지를 06의 유스케이스 `create_backup`에 넘기고, `process_job`은 백업 작업을 `_dispatch` 밖의 `_run_backup`으로 보낸다. 이유는 둘이다. 일시 실패도 다시 예약하지 않아야 하고(한 번 실패하면 실패 기록 하나로 끝), 유스케이스가 기한 늘리기와 작업 행 닫기를 스스로 하므로 `_finish`로 이어 닫을 일이 없다. 닫지 못한 채 예외로 끝난 작업(데이터베이스에 닿지 못했다)은 도는 상태로 남고, 기한이 지난 뒤 05의 닫는 쪽이 `interrupted`로 닫는다.
- **줄기를 작업 행에 먼저 적는다.** 06이 이미 `_prepare`에서 조건부 갱신으로 적는다. 이 티켓은 그 지점에 `started` 콜백(`create_backup(..., started=…)`)만 더해 작업자가 시작 로그를 한 줄 남기게 했다.
- **작업자 조립.** `IndexDocumentDeps`의 새 마지막 칸 `backup: CreateBackupDeps | None`에 `worker/assembly.py`의 `_backup_deps`가 백업 폴더, 도구(`RAG_PG_TOOLS_PREFIX`), 원본 읽기, 릴리스 번호, 모양 번호를 채운다. 도구의 표준 오류는 버린다(`ToolStderr.DISCARD`). `service.py`의 슬롯이 멈춤 표지를 `process_job`에 넘긴다.
- **로그.** 백업의 시작과 끝은 `adapters/backup_log.py`(`log_started`, `log_result`)가 남긴다. 관리 명령(`backup_command.py`)과 작업자가 같은 이벤트와 같은 칸(이름, 작업 ID, 크기, 걸린 시간, 실패 코드, 도구 이름, 도구 종료 코드)을 쓰도록 둘이 쓰던 로그 줄을 한곳으로 모았다. 둘은 서로 import하지 않는 형제라 어댑터 층에 뒀다. 도구가 표준 오류에 낸 글은 이 모듈이 받지 않는다(원칙 V).

## 설계에서 부딪힌 것

- **`claim`은 기한이 지난 도는 백업 작업을 꺼내지 않는다.** 처음 쓴 "기한보다 오래 도는 백업" 시험은 `claim`으로 가져가 보려 했다가 변이(기한 늘리기를 멈춘다)에도 초록이었다. 끊긴 백업은 스스로 다시 돌지 않고 닫는 쪽이 `claim_expired_backup`으로만 가져가기 때문이다(`job_queue.py`의 `_claim`이 `kind != backup`으로 막는다). 시험을 그 길(`claim_expired_backup`)로 바꾸고 변이로 빨강을 다시 봤다.
- **크기의 뜻.** 로그 `size_bytes`는 파일 크기가 아니라 쓴 멤버의 바이트 수를 더한 값이다(06의 결과 `BackupResult.size_bytes`). 시험이 파일 크기와 같다고 단언했다가 498과 852로 어긋나 `0 < 크기 ≤ 파일 크기`로 고쳤다. 뜻을 바꾸지 않은 것은 명령 쪽 로그가 이미 이 값을 싣기 때문이다.
- **줄 끝.** 시험 파일을 파이썬 `write_text`로 고쳤더니 Windows에서 CRLF가 되어, 커밋 전에 그 파일만 LF로 되돌렸다(`check-line-separators`가 잡을 모양이었다. 바이트로 다시 썼다).

## 변이로 빨강 보기

표는 `.scratch/backup-upgrade/probes/backup_worker_mutations.toml`이고 변이 아홉이 모두 기대대로 빨개졌다(`PYTHONUTF8=1 uv run python tools/mutate.py .scratch/backup-upgrade/probes/backup_worker_mutations.toml`, 마지막 줄 `변이 9 모두 기대대로`). 처음 돌렸을 때 표지 셋은 시험 원문에 글자 그대로 있어 도구가 거부했고, 6번(`claim`)은 위의 까닭으로 초록이었으며, 9번은 표지(`UniqueViolation`)가 출력에 없어 `assert 500 == 409`로 바꿨다.

1. 백업 종류를 먼저 꺼내는 묶음에서 뺀다(작업자가 꺼내지 못해 시험의 `claim`이 빈손).
2. 작업자가 멈춤 표지를 백업에 넘기지 않는다(멈춰도 백업이 계속 돌아 종료가 시간 초과).
3. 작업을 잃은 백업을 성공으로 알린다(`job_finished`의 결과가 `lost`가 아니라 `succeeded`).
4. 데이터베이스에 닿지 못한 백업을 일반 오류로 본다(`backup_job_abandoned` 대신 `job_crashed`).
5. 백업의 시작을 로그에 남기지 않는다.
6. 기한 늘리기가 사실상 멈춘다(끊긴 백업을 닫는 쪽이 도는 작업을 가져간다).
7. 작업자가 백업을 만들 수단을 받지 못한다(조립 시험).
8. 작업자가 도구의 표준 오류를 터미널로 낸다(조립 시험이 표지 글을 본다).
9. 백업 작업을 넣는 문장에서 `ON CONFLICT`를 뺀다(두 번째 요청이 409가 아니라 500).

## 시험

- `tests/server/test_admin_backups.py`: 202와 작업 ID, 작업 조회 경로의 작업, 꺼진 작업자의 줄, 대기 중과 도는 작업의 409, 끝난 작업만 있으면 202, 기한이 지난 도는 작업을 닫고 새 작업, 남은 `.partial` 치우기, 치우지 못하면 409(500이 아니다), 폴더를 못 훑어도 202, 권한 세 경로(관리자 쿠키·`admin`·`reader` 토큰 403, 로그인 안 하면 401).
- `tests/app/test_backup_worker.py`(새 파일, 열둘): 지금 백업이 만드는 파일과 작업 행의 줄기, 진짜 컨테이너 도구, 줄기가 `.partial`보다 먼저 적힌다, 기한(0.3초)보다 오래 도는 백업이 끊기지 않는다, 실패한 백업이 다시 예약되지 않는다, 닿지 못해도 다시 예약되지 않는다, 닫는 쪽이 가져가면 이름을 바꾸지 않고 기록도 없다, 기한 늘리기가 알려 그만두면 기록이 없다, 멈춤 표지로 끊긴 것으로 닫는다(`serve` 전체를 돈다), 백업이 도는 동안 다른 슬롯이 수집을 색인하고 검색도 된다, 시작과 끝 로그, 도구의 글이 새지 않는다.
- `tests/app/test_worker_assembly.py`: 조립한 작업자가 넣어 둔 지금 백업을 만들고 도구가 표준 오류에 낸 글은 터미널에 내지 않는다.

## 셀프 리뷰(`/code-review`, 고정점 `b5cb48b`, 변경 파일 18개, 미추적 6개, 커밋 0개)

표준 축과 명세 축을 서브에이전트 둘로 돌렸다(표준 축은 Sonnet 5.5 / high). 명세 축은 데이터베이스가 필요한 시험을 돌리지 못하고 코드를 읽어 대 봤다. 변이 9건의 결과는 확인하지 못했다고 적었다.

**고친 것**
- 표준 축 1(Minor, `CODING_STANDARDS.md`의 불리언 칸 규칙): `BackupJobEnd.row_written`이 갈래를 고르는 불리언 칸이었다. `BackupJobEnd`를 없앴다. 옵션 읽기를 `_run_backup`으로 옮겨(읽지 못하면 파일 없이 내부 오류로 닫는 갈래, 작업 행은 `_JobRow.PENDING`) `run_backup_job`은 `JobOutcome | None`만 낸다. `_JobRow` 열거가 이미 있던 자리를 그대로 쓴다.
- 표준 축 2(Minor, 중복): `job_crashed` 로그를 `_log_crashed`로 뽑아 `_run`과 `_run_backup`이 함께 쓴다.
- 표준 축 3(Minor, 시험이 행동을 보는가): 조립 시험 끝의 늘 참인 `assert queued.id is not None`을 없애고, 일이 끝난 뒤 작업 행을 읽어 `SUCCEEDED`이고 행의 문자열 표현에 도구의 표지 글이 없음을 본다.
- 이름: `run_backup_job` 안의 지역 `started`(시각)가 `create_backup(started=콜백)`과 겹쳐 `began`으로 바꿨다.
- 주장 검증: `backup_job.py` 독스트링의 "다른 슬롯이 계속 처리한다"를 "슬롯이 둘 이상이면"으로 좁히고 슬롯이 하나일 때 묶인다는 말을 더했다.
- 낡은 문장(두 축이 함께 짚었다): `worker/service.py` 머리의 "진행 중인 작업은 끝낸 뒤 나간다"에 백업은 그 자리에서 멈춘다는 말을 더했다. `tests/app/test_cleanup.py`와 `tests/support/backup_jobs.py`의 "뒤의 티켓이 짓는다", "작업자는 아직 꺼내지 않는다", `tests/adapters/test_job_queue_backup.py`의 "넣는 길은 아직 없다"와 "09가 지으면서 더한다"(그 두 시험의 `monkeypatch`도 이제 아무것도 바꾸지 않아 없앴다), `tests/app/test_close_interrupted_backups.py`의 "만드는 길은 아직 없다"를 고쳤다.
- 명세 축 (a)1·(d)7(닫는 쪽을 만드는 쪽과 맞댄 시험이 없다): `test_진짜_닫는_쪽이_기한이_지난_작업을_닫으면_…`을 더했다. 작업자가 만드는 중인 백업의 작업을 진짜 `close_interrupted_backups`가 시계를 옮겨 가져가면 만들던 쪽은 완성 파일을 남기지 않고 `job_finished`가 `lost`다. 윈도에서는 도구가 `.partial`을 열어 둬 닫는 쪽이 지우지 못하고 멈추고(`STOPPED`) 리눅스에서는 지우고 닫으므로(`FAILED`), 두 쪽 모두에서 성립하는 것(닫는 쪽이 작업을 쥔다, 성공으로 닫히지 않는다, `.backup` 파일이 없다)만 단언한다.

**남긴 것과 이유**
- 명세 축 (c)4: 닫지 못한 채 끝난 백업(`backup_job_abandoned`, `job_crashed`)의 `job_finished`가 `result="lost"`로 찍힌다. 그 앞 줄의 `backup_job_abandoned` 경고가 실제 까닭을 적고, `_Settled(None)`의 뜻("끝낼 작업 행이 없다")이 같다. 로그 문구만 어긋나는 Minor라 고치지 않는다.
- (c)5: 그 경우 작업 행은 도는 상태로 남아 기한(최대 `RAG_JOB_LEASE_SECONDS`)이 지나야 닫는 쪽이 닫고, 그동안 '지금 백업'은 409다. 티켓의 실패 순서가 정한 설계다(데이터베이스에 닿지 못하면 쓸 수도 없다). 풀리는 쪽은 05의 시험이 본다.
- (c)6과 표준 축의 `RuntimeError`: `deps.backup is None`은 조립을 틀렸을 때만 나므로 작업자를 크게 내리는 것이 맞다. 조립 시험이 그 글을 표지로 쓴다.
- (a)3: `worker_concurrency=1`이면 백업이 슬롯을 점유해 색인이 백업이 끝날 때까지 멈춘다. 명세가 침묵한 자리이고 독스트링에 조건을 적었다. 다른 선택은 사용자 몫이다.
- (d)8: 작업자의 `stop`이 슬롯의 검사와 `claim` 사이에 서면 방금 꺼낸 대기 중 '지금 백업'이 시작하지 못하고 `interrupted`로 닫힌다. 좁은 경쟁이고 명세는 멈춤 신호를 `interrupted`로 닫으라고 한다. 다음 작업자가 만들 수 있는 작업이 사라지는 문제는 사용자 승인이 필요한 결정이라 후속 후보로 남긴다.
- (a)2: 도구 글이 "작업 응답"에 없는지는 작업 응답이 `Job` 엔티티에서 만들어지므로 그 엔티티의 문자열 표현으로 갈음했다(위 시험). 서버 쪽 `GET /admin/jobs/{id}`로 직접 보는 시험은 더하지 않았다.
- 표준 축 기준 냄새: `BackupResult.code: str`과 `_outcome_of`의 분류(`SKIPPED`·`code 없는 FAILED`를 성공으로 닫음), 기한이 `process_job(lease_seconds)`와 `deps.backup.lease_seconds` 두 곳이고 3분의 1을 가리키는 두 상수(`_EXTEND_DIVISOR`와 `_EXTENSIONS_PER_LEASE`), `process_job`의 종류 갈래와 `_dispatch`의 연쇄는 판단 항목이다. 둘 다 06이 만든 모양과 이어져 있고 이 티켓이 새로 만든 중복이 아니라서 고치지 않았다.
- `docs/adr/0022`의 "동기화와 정리 작업을 먼저 꺼낸다"가 `BACKUP`을 빼고 있다. 이 변경 전부터 낡았고 ADR 본문은 포인터만 다는 규칙이라 손대지 않았다.

**다시 돌린 명령과 결과**
- 고친 뒤 `uv run ruff format`, `uv run ruff check .`, `uv run pyright` 초록. 영향받은 시험(작업자, 조립, 작업 대기열, 정리, 끊긴 백업 닫기) 82건 가운데 새 시험 하나만 윈도에서 빨강이었고 위처럼 고쳐 초록이다. 변이 표 재실행은 아래 "검사" 절에 적는다.

## 다시 돌린 명령과 결과

- 작업자 시험 13건(리뷰에서 더한 하나 포함), 조립 시험 2건, 서버 시험의 백업 경로 53건 초록.
- 전체 검사와 변이 표 재실행은 아래 "검사" 절에 적는다.

## 검사

- 리뷰 반영 전 전체 검사 러너(`tools/run_checks.py`): 훅 열 가지와 전체 pytest(987초)가 모두 통과했다(종료 0). 이 결과는 리뷰의 코드 수정(위 "고친 것") 앞의 사본이다.
- 리뷰 반영 뒤: `uv run ruff format`, `uv run ruff check .`, `uv run pyright` 종료 0. 영향받은 시험 82건 가운데 새 시험 하나가 윈도 동작으로 빨강이었던 것을 고쳐 다시 돌려 초록이다. 변이 표 재실행 `변이 9 모두 기대대로`, `mutate.py --check` "변이 9 모두 원문이 한 번씩 있다".
- `pnpm -C web verify`는 `contract.test-d.ts`에 `create_backup`을 더한 뒤 초록이었다(리뷰 반영은 웹을 건드리지 않았다).
- 첫 커밋 시도: pre-commit의 `parallel-checks`(훅 열 가지, 웹 검사 566초, 전체 pytest 1240초)는 모두 통과했고, 그 뒤 `mutation tables`가 셋을 거부해 커밋이 막혔다. 새 표의 표지 `assert 500 == 409`를 단언 메시지(`f"두 번째 요청의 상태 {…}"`)로 바꿔 표지를 `두 번째 요청의 상태 500`으로 고쳤다. 기존 표 둘은 이 변경이 깼다. `backup_create_mutations.toml`의 "시작을 로그에 남기지 않는다"는 로그 줄이 `backup_command.py`에서 `backup_log.py`로 옮겨 가 원문이 0번이어서 그 파일과 원문을 새 자리로 고쳤고, `sync_mutations.toml`의 "같은 원천의 같은 종류 작업을 겹쳐 넣는다"는 `enqueue_backup`이 `on_conflict` 블록을 되풀이해 원문이 2번이어서 원문을 앞쪽 줄까지 넓혀 한 번만 맞게 했다. 세 변이 모두 고친 표로 다시 돌려 기대대로 빨개졌고 `mutate.py --staged`는 문제 0이다. 두 번째 커밋 시도의 pre-commit 결과는 PR 본문에 적는다.
- 첫 커밋(`95eccbd`) 때 `origin/dev`는 이 브랜치의 기준(`b5cb48b`)과 같았고, `tools/sibling_overlap.py`는 번호 겹침 없음이었다. 10(백업 예약 API)이 같은 파일을 함께 고치고 있어 나중에 병합하는 쪽이 글자 충돌을 풀 것으로 보았다.

## `origin/dev` 합치기(PR을 열기 전)

- 병합을 이어받았을 때 `origin/dev`가 `f01522b`로 앞서 있었다. 형제 10(#172)과 15(#173)가 먼저 병합된 것이다. `git merge origin/dev`는 네 파일에서 충돌했다.
- `tests/server/test_openapi_contract.py`의 `OPERATION_COUNT`: 이 브랜치 50, `origin/dev` 56(10이 일곱 경로를 더했다). 합치면 57이다.
- `openapi.json`과 `web/packages/api-client/src/generated/openapi.ts`는 손으로 풀지 않고 합친 코드로 `tools/export_openapi.py`와 `pnpm -C web run generate:api-client`를 다시 돌려 만들었다. `contract.test-d.ts`는 자동으로 합쳐졌다.
- 대기열 `crlf-found-only-by-full-pytest`: 양쪽이 모두 13회차를 적었다(10이 13, 15가 14). 이 브랜치의 사건을 15회차로 이었다.
- 합친 뒤 검사: `uv run pyright` 0, `tools/mutate.py --staged` 문제 0, 관련 시험(OpenAPI 계약, 지금 백업 API, 예약 API, 작업 대기열, 작업자, 조립) 182건 초록, `pnpm -C web verify` 초록. 합치기 커밋 `90a3fa8`의 pre-commit 훅도 모두 통과했다.

## PR 직전 리뷰(`coderabbit-review`, `--base origin/dev`, 리뷰된 파일 35개)

- CLI 0.7.5, `Plan: Free`, `Seat: not assigned`. 그래도 리뷰는 `review_completed`까지 돌았다(CLI 축). 처음 명령의 `--committed`와 `--include-untracked` 조합은 연결 전에 거절됐고 리뷰 횟수는 쓰지 않았다. 작업 트리가 깨끗해 `--include-untracked`를 빼고 돌렸다. 형제 10과 15의 변경은 범위에서 빠졌다.
- 유효 0, 보류 0. 즉시 고칠 항목 없음.
- 이미 알려진 것 하나: `worker/processing.py`의 `deps.backup is None`이면 `RuntimeError`로 작업자가 내려간다는 지적(Minor). 위 셀프 리뷰의 "남긴 것과 이유"가 이미 이유와 함께 적은 판단이다(조립을 틀렸을 때만 나는 일이라 크게 내리는 쪽이 맞다). 지적이 우려한 "작업 행이 running으로 남는" 일은 05의 닫는 쪽이 기한 뒤 `interrupted`로 닫는다. 판단을 바꾸지 않는다.
- 오탐 하나: `enqueue_backup`이 `None`일 때 409로 바꾸지 않는다는 지적(Major로 냄). `request_backup_now`가 `job is None`이면 `RequestError(BACKUP_IN_PROGRESS)`를 던지고, 티켓 수용 기준의 409 시험이 지킨다. 일지의 변이 9가 이를 확인한다.
- 뒤로 넘긴 일은 없다.

## PR 봇 회차(PR 174)

- 첫 푸시(`51da34f`): 검사 전부 초록. claude-review는 지적 없음. CodeRabbit(첫 회차)은 Minor 하나를 냈다. `tests/app/test_backup_worker.py`의 "기한보다 오래 도는 백업" 시험이 `claim`에 고정된 시각 `STARTED`를 주면서 시계는 흘려서, 대기열 등록과 꺼내기가 0.3초 넘게 걸리면 첫 기한 늘리기 전에 기한이 지난 것으로 보여 정상 구현에서도 닫는 쪽이 가져갈 수 있다는 지적이다. 코드로 확인하니 맞았다(`claim`이 기한을 `STARTED + 0.3초`로 잡고, 닫는 쪽은 `started` 이후 흐른 시각으로 본다). 느린 기계에서만 나는 깜빡이는 시험이라 고쳤다. `World.claim`에 키워드 인자 `now`(기본값 `STARTED`)를 더하고 이 시험만 `clock()`을 넘긴다.
- 고친 뒤 작업자 시험 13건 초록, `ruff format`·`ruff check` 초록, 변이 표 `backup_worker_mutations.toml` 9건 모두 기대대로 빨강.
- 반영 커밋의 첫 시도: pre-commit의 전체 pytest가 2633초를 돌고 5건 실패했다(`test_delete_source_round_trip` 하나, `test_restore_source_round_trip` 셋, `test_serve_command` 하나). 모두 작업자를 돌린 뒤 검색 요청이 `httpx ReadTimeout`으로 끝난 것이다. 이 실행은 앞의 전체 실행(`95eccbd`의 pytest 1133초)의 두 배가 넘게 느렸고(기계가 다른 세션과 겹쳐 바빴다), 같은 시험 30건을 홀로 돌리면 모두 통과했다(299초). 백업 코드가 닿는 자리의 실패가 아니고, 닫아 둔 부하 시간 시험 종류의 새 사례라 일지에만 적는다.
- 뒤로 넘긴 일은 없다.

## 회고

후보 일곱, 판정은 승인 넷(회차만 더했다), 기각 셋, 넘김 없음. 아래 변이 표 항목은 첫 커밋 시도가 거부된 뒤에 더했다. 만료할 항목은 없었다(`tools/queue_open_rows.py`가 "없음").

**승인(회차를 더했고 이 PR에서는 반영하지 않는다. 둘 다 이미 5회차를 넘어 `next-session`의 chore 배치 조건이다)**
- `decision-word-residue-after-fix` 13회차. 사건: 이 변경이 작업자가 `backup`을 꺼내게 해, 앞 티켓(04, 05)의 시험이 미래형으로 쓴 주석 다섯 곳("아직 꺼내지 않는다", "뒤의 티켓이 짓는다", "넣는 길은 아직 없다")을 거짓으로 만들었는데 같은 변경에서 옛 말로 grep하지 않았고 두 리뷰 축이 잡았다. 층: 작업 규약 4를 어긴 사건이라 회차를 센다(리뷰가 잡도록 둔 기준이 아니라 구현 때 실리는 지침이다). 되돌림: 대기열 한 줄이라 쉽다.
- `crlf-found-only-by-full-pytest` 13회차. 사건: 시험 파일을 파이썬 `write_text`로 고쳐 윈도에서 CRLF가 됐다. 편집 도구가 아니라 스크립트가 원인인 같은 꼴이다. 이 세션이 고치기 전에 계기 훅이나 검사가 알린 것은 아니고 내가 커밋 전에 보고 LF로 되돌렸다.

- `precommit-mutations-after-tests` 13회차와 `mutate-check-new-table-marker-quality` 18회차(첫 커밋 시도의 뒤늦은 거부). 사건: `parallel-checks`가 1241초를 돈 뒤에야 `mutation tables`가 거부했다. 새 변이 표의 표지 하나가 pytest가 풀어 쓴 단언 줄이었고(`--check`는 새 표의 표지 품질을 보지 않는다), 이 변경이 `backup_command.py`에서 로그 줄을 옮겨 낡아진 표(`backup_create_mutations.toml`)와 `enqueue_backup`이 `on_conflict` 블록을 되풀이해 원문이 두 번이 된 표(`sync_mutations.toml`)가 함께 걸렸다. 같은 검사를 손으로 `mutate.py --staged`로 치면 몇 초에 끝난다. 두 항목 모두 이미 5회차를 넘어 chore 배치 조건이다.

**기각**
- 표준 축이 낸 불리언 칸(`row_written`)과 중복 `job_crashed` 로그: `CODING_STANDARDS.md`가 이미 적은 기준을 어겨 리뷰가 잡았으므로 회차에서 뺀다. 검사로 옮길 만한 고정된 모양도 아니다(`FBT`는 인자만 잡고 데이터클래스 칸은 못 잡지만 사건이 하나다).
- 새 시험이 윈도에서 처음 빨강이었다(도구가 연 `.partial`을 닫는 쪽이 지우지 못한다): 시험을 돌려 그 자리에서 알았고 `tests.md`의 "윈도에만 있는 것에 기대지 않는다"가 이미 있다.
- 변이 표의 표지가 시험 원문에 글자 그대로 있다고 거부됨: 변이 도구를 처음 돌릴 때 그 자리에서 거부했다. 커밋까지 늦게 알려진 사건이 아니라 `mutate-check-new-table-marker-quality`의 대상이 아니다.

## 다음

- **이 PR의 병합.** PR을 열었다. `next-session`의 `merge.md` "워크트리에서 병합할 때"대로 봇 회차를 거쳐 병합한다. 병합 직전에 `git fetch origin`을 치고 `git merge-base --is-ancestor origin/dev HEAD`가 1이면 `origin/dev`를 합쳐 다시 푸시한다(10과 15는 이미 합쳤다).
- **병합 뒤 프론티어.** 09가 병합되면 11(예약이 넣는 백업 작업)과 13(백업 화면의 '지금 백업' 단추)이 열린다.
