# backup-upgrade 08: 백업 목록과 삭제(관리 API와 `backup list`·`backup delete`) · 2026-12-09

`backup-upgrade` 티켓 묶음의 여덟째 티켓(`.scratch/backup-upgrade/issues/08-list-and-delete-backups.md`)을 `/implement`로 구현한 세션의 기록이다(Sonnet 5.5 / high). 브랜치는 `feature/08-list-and-delete-backups`이고 작업은 같은 이름의 워크트리에서 했다. 일이 일어난 차례대로 절을 덧붙인다.

## 한 것

- **도메인(`domain/`).** 오류 코드 `backup_not_found`(404)와 `backup_in_progress`(409)를 더했다. 이름 꼴 정규식 `BACKUP_NAME_PATTERN`과 `parse_backup_name`, 실패 기록에서 코드와 두 수를 읽는 `BackupFailureRecord.parse_detail`을 더했다. `BackupFolder` 포트에 `read_failure`와 `delete_finished`를 더했다.
- **어댑터.** `LocalBackupFolder.delete_finished`는 `.backup`과 `.failed.json`의 보통 파일만 지운다(링크와 폴더는 건드리지 않는다). `adapters/backup_manage_command.py`가 `backup list`와 `backup delete`를 조립한다. 시작할 때 모양 번호를 견주고 끊긴 백업을 닫는 차례는 06의 `backup create`와 같고, 공용 조각(`note`, `UNREACHABLE`, `schema_mismatch_text`)을 `backup_command.py`에서 공개로 올려 같이 쓴다.
- **유스케이스(`app/list_backups.py`, `app/delete_backup.py`).** 목록은 폴더의 세 꼴과 파일이 아직 없는 백업 작업의 줄을 한 목록으로 낸다. 같은 줄기의 파일이 여럿이면 다 됨, 만드는 중, 실패 차례로 한 줄만 낸다. 삭제는 `.partial`이 있거나 대기 중이거나 도는 작업의 줄기와 같으면 409, 지울 파일이 없으면 404이고, 다 된 백업과 실패 기록은 함께 지운다.
- **서버.** `server/admin_backup_api.py`가 `GET /api/v1/admin/backups`(`list_backups`)와 `DELETE /api/v1/admin/backups/{name}`(`delete_backup`, 204)를 연다. 이름 꼴은 경로 인자와 `after`에 `pattern`으로 걸려 `openapi.json`에 실렸다(954행, 1001행). 목록은 답하기 전에 기한이 지난 도는 백업 작업을 닫고 남은 `.partial`을 치우되, 그 일이 실패해도 200이다. `create_app`과 시험의 `run_server`가 `backup_free_space`(남은 자리 읽기)를 받는다.
- **권한.** `manage_backups`를 더했다. 쿠키 요청의 시스템 관리자만 지나고 토큰 요청은 403이다. 권한 표의 머리 주석과 `.scratch/admin/spec.md`의 권한 절에 표시를 달았다.
- **명령.** `rag-engine backup list`는 줄마다 `이름\t바이트\t상태`를 최근 것부터 찍는다. `backup delete <이름>`은 확인을 묻지 않고, 꼴이 틀린 이름은 1로 거절한다.
- **계약과 화면.** `openapi.json`과 화면의 API 코드를 다시 만들었고 `OPERATION_COUNT`를 47에서 49로 올렸다. `web/packages/api-client/src/contract.test-d.ts`의 오퍼레이션·경로 목록과 `BackupResponse` 칸 고정을 더했다. `web/apps/admin/api/failure/messages.ts`에 두 문구를 더했다.
- **문서.** `GLOSSARY.md`의 "관리 명령"에 두 명령을 더했다. `docs/constitution/tech.md`의 관리 명령 줄에는 `backup` 하위 명령이 아직 없어(07이 먼저 병합되지 않았다) 티켓의 조건대로 고치지 않았고 헌법 버전도 올리지 않았다.

## 변이로 빨강 보기

표는 `.scratch/backup-upgrade/probes/list_delete_mutations.toml`이다(`PYTHONUTF8=1 uv run python tools/mutate.py .scratch/backup-upgrade/probes/list_delete_mutations.toml`). 열 개가 모두 기대대로 빨개졌다. 처음 돌렸을 때 변이 8의 표지가 시험 소스에 있던 글이라 거부되었고(둘째 판은 받은 값이 찍는 글로 골랐다), 변이 8만 다시 돌려 초록 통과했다.

1. 도는 작업의 줄기 검사를 뺀다(삭제).
2. `.partial` 검사를 뺀다(삭제).
3. 같은 줄기의 차례를 뒤집는다(목록).
4. 목록 요청이 끊긴 백업을 닫지 않는다.
5. 백업 경로를 토큰 요청에 연다.
6. 백업 경로를 관리자 쿠키에 연다.
7. 삭제 경로의 이름 꼴 `pattern`을 뺀다(계약 파일이 서버와 달라진다).
8. `list` 명령이 같은 줄기를 두 줄로 찍는다.
9. 명령이 시작할 때 끊긴 백업을 닫지 않는다.
10. 꼴이 틀린 이름의 거절 글이 엉뚱하다.

## 시험을 쓰며 알게 된 것

- 도는 작업이 줄기를 쥐지 않은 `.partial`은 목록 요청이 치운다. 서버와 명령 시험에서 만드는 중인 파일을 보려면 기한이 남은 작업을 함께 둬야 했다.
- 도는 백업 작업은 한 번에 하나만 둘 수 있다(작업 표의 부분 유일 인덱스). 예약의 작업 줄 시험을 둘로 나눴다.
- 경로 구분자를 인코딩한 이름(`%2F`)은 라우터가 어느 경로에도 맞추지 못해 일반 404(본문 `Not Found`)가 나고, 역슬래시(`%5C`)와 끝의 줄바꿈(`%0A`)은 이름 꼴 검사가 422(`validation_error`)로 거절한다. 여섯 이름을 이름마다 정확한 상태로 고정하고 폴더 밖 파일이 그대로인지 본다. 표준 축 보고는 끝에 `%2F`를 붙이면 307이 난다고 했으나, 그것은 보고가 친 최소 앱의 일이고 이 서버(실제 uvicorn)에서는 404였다.
- 백업 폴더가 없으면 목록과 삭제는 500이다. 서버가 뜰 때 폴더를 확인하므로 폴더가 없는 것은 설치 고장이고, 빈 목록이나 404로 감추면 오히려 오해를 부른다. 응답에 폴더 경로는 싣지 않는다.

## 셀프 리뷰(`/code-review`)

범위는 base `3e7c9712`, 추적 파일 수정 21개, 추적하지 않는 새 파일 12개, 커밋 0개다. 명세는 `.scratch/backup-upgrade/spec.md`와 티켓 08이다. 명세 축과 표준 축을 나란히 돌렸다.

### 명세 축 보고에서 판정한 것

- **고친다.** 도는 작업의 줄기에 다 된 `.backup`이 함께 있을 때 목록이 한 줄만 내는지 보는 서버 시험이 없다. 시험을 더한다.
- **고친다.** 이름 끝에 줄바꿈(`%0A`)이 붙은 요청이 정규식의 `$`를 통과하지 않는지 HTTP로 보는 시험이 없다. 시험을 더한다.
- **고친다.** `main._backup_delete`가 이름 꼴 검사보다 먼저 `require_writable_backup_dir`를 불러, 꼴이 틀린 이름도 폴더를 건드린다(모듈 독스트링의 "파일 시스템에 닿기 전에 거절"과 어긋난다). 이름 검사를 폴더 준비보다 앞에 둔다.
- **고친다.** 변이 10의 이름이 하는 일(거절 글이 엉뚱함)과 어긋난다. 이름을 고친다.
- **남긴다.** 나머지(명세 a부터 e)는 코드와 시험을 대 보니 맞았다.

### 표준 축 보고에서 판정한 것

보고 끝의 요지를 지적마다 옮긴다. 판정은 코드와 시험을 직접 열어 본 뒤 정했다.

| 지적 | 판정 |
|---|---|
| 1. 실패 시험이 까닭을 단언하지 않는다(폴더가 없을 때 명령 시험, 경로 구분자 서버 시험) | 고친다. 까닭 글과 Problem 코드를 단언한다. |
| 2. 경로가 새지 않았는지 보는 `str(backup_dir) not in text`는 Windows에서 역슬래시 두 배 때문에 헛돈다 | 고친다. 폴더 이름(경로의 마지막 조각)이 응답에 없는지로 본다. |
| 3. 끝에 `%2F`를 붙인 이름은 404나 422가 아니라 307로 같은 이름의 경로에 간다 | 다르게 고친다. 이 서버에서 같은 요청을 쳐 보니 307이 아니라 404였다(보고가 친 것은 최소 앱이다). 그래도 "404나 422"라는 닫힌 말은 사례가 부족했으므로 끝의 `%2F`와 `%0A`를 사례에 더하고 이름마다 정확한 상태를 고정했다. |
| 4. "꼴이 틀린 이름은 파일 시스템에 닿기 전에 거절" 주장이 부분 거짓이다 | 고친다(명세 축과 같은 지적). |
| 5. 남은 `.partial`을 치우는 일과 "치우다 실패해도 목록은 200"을 목록 API로 재는 시험이 없고, 변이 4는 둘을 가르지 못한다 | 고친다. 목록 API 시험과 치우기만 막는 변이를 더한다. |
| 6. 변이 7의 `expect_output = ["backup"]`이 너무 느슨하다 | 고친다. 받은 값이 찍는 글로 좁힌다. |
| 7. 시험 이름의 "링크"와 본문(폴더만 만든다)이 다르다 | 고친다. 이름을 본문에 맞춘다(링크는 어댑터 시험이 본다). |
| 8. 티켓 Comments의 "07이 `_run`과 `_prepared`에서 받아 쓰면 된다"가 틀리다(둘은 비공개 이름이고 명세는 restore가 닫지 않는다고 적었다) | 고친다. 07에 넘기는 문장을 다시 쓴다. |
| smell: `_STATUS_OF_SHAPE` 사본 둘, `active_stem_text`를 삭제가 목록 모듈에서 가져옴 | 고친다. 공유 자리 `app/backup_stems.py`로 옮긴다. |
| smell: 목록 GET이 닫기와 치우기를 한다 | 남긴다. 명세가 정한 동작이다(명세 271행 둘레). |
| smell: `delete_finished`가 명령인데 bool을 돌려줌 | 남긴다. 선례(`delete_partial`)와 같은 모양이다. |
| smell: 포트의 `read_failure`와 `read_failure_code` 겹침, 핸들러 이름이 operation_id와 다름, 시험 도우미 복사본, `main._backup_*` 모양 반복, errors.py 문구가 09·10에서 낡을 수 있음 | 남긴다. 판단 사항이고 이번 티켓의 범위 밖이다. 09·10이 코드를 더할 때 그 티켓이 문구를 고친다. |

받는 본 세션에게: 일지를 쓰는 세션이면 이 보고를 받은 이 턴에 일지로 옮긴다. 고친 것과 남긴 것은 지적마다 판정한 턴에 옮긴다(code-review 6단계 끝).

### 고친 것(셀프 리뷰 반영)

- `main._backup_delete`가 이름 꼴을 폴더 점검보다 먼저 본다. `adapters/backup_manage_command.py`에 `is_backup_name`과 `refuse_bad_name`을 공개로 올려 진입점과 명령이 같은 거절 글을 쓴다. 폴더가 없어도 꼴이 틀린 이름은 꼴 오류로 끝나는 시험(`test_delete는_폴더가_없어도_꼴이_틀린_이름을_먼저_거절한다`)을 더했다.
- 줄기를 읽는 `stem_of`를 `app/backup_stems.py`로 옮겼고, 삭제 모듈이 목록 모듈에서 가져오던 `active_stem_text`는 없앴다. 상태 표 `STATUS_OF_SHAPE`는 `app/list_backups.py`에 한 벌만 두고 명령이 가져다 쓴다.
- 폴더가 없을 때 명령 시험이 까닭 글(`RAG_BACKUP_DIR이 가리키는 폴더가 없다`)을 단언하고 경로 조각이 새지 않았는지 본다.
- 서버 시험의 "경로가 새지 않았다" 단언을 상위 폴더 이름으로 바꿨다(JSON이 Windows 경로의 역슬래시를 두 배로 써서 전체 경로 비교는 늘 참이었다). 500 응답의 Problem 코드(`internal_error`)도 단언한다.
- 경로 구분자 시험을 여섯 이름 각각의 상태(404 넷, 422 둘)와 본문까지 고정했다.
- 서버 시험 둘을 더했다. 도는 작업이 없이 남은 `.partial`을 목록 요청이 치우고 `interrupted` 기록으로 바꾸는 것, 도는 작업의 줄기로 된 다 된 백업이 작업의 줄을 더하지 않고 한 줄로만 나오는 것이다.
- 변이 표: 변이 10의 이름을 하는 일에 맞게 바꿨고, 변이 7의 기대 글을 `pattern`으로 좁혔고, 변이 11(목록 요청이 남은 `.partial`을 치우지 않는다)과 12(진입점이 폴더 점검을 먼저 한다)를 더했다.
- 시험 이름 `test_링크와_폴더는_…`를 본문(폴더만 만든다)에 맞춰 `test_이름이_같은_폴더는_…`로 바꿨다.
- 티켓 Comments의 07에 넘기는 말을 다시 썼다. `_run`과 `_prepared`는 비공개이고 `backup restore`는 끊긴 백업을 닫지 않는다(명세).

### 밀 주장(PR 직전 리뷰용)

- 꼴이 틀린 이름의 `backup delete`는 백업 폴더와 데이터베이스에 닿기 전에 거절한다(`main._backup_delete`가 폴더 점검 앞에서 거른다).
- 구분자나 줄바꿈이 든 이름은 폴더 밖의 파일을 지우지 못한다. 여섯 이름의 상태(404 넷, 422 둘)를 시험이 고정한다.
- 목록 요청은 도는 작업이 없이 남은 `.partial`을 치우고 기한이 지난 도는 작업을 닫는다. 둘 다 실패해도 200이다.
- 같은 줄기의 파일이 여럿이거나 도는 작업의 줄기로 된 파일이 있어도 목록은 줄기마다 한 줄이다.

### 다시 돌린 명령

- `uv run ruff format .`(변경 없음), `uv run ruff check .`, `uv run pyright`(0 오류), `uv run lint-imports`(계약 2개 유지): 통과.
- 영향받은 시험 여섯 파일(서버 백업 API, 명령, 삭제, 목록, 권한 표, 계약): 126개 통과.
- `tools/mutate.py` 표 12개 변이가 모두 기대대로 빨강이다. 변이 7은 기대 글을 좁힌 뒤 다시 돌려 빨강을 확인했다. `--check`는 이 표와 `backup_create_mutations.toml`에서 통과했다.
- 전체 `tools/run_checks.py`는 커밋이 부르는 pre-commit에서 돈다. 결과는 커밋 뒤에 적는다.

## PR 직전 리뷰(`coderabbit-review`)

커밋 `83f34aa` 하나(기준 `3e7c971`)를 CodeRabbit CLI 0.7.5로 돌렸다(Plan: Free, Seat: not assigned인 채로 정상 완료, 34개 파일). 보고의 끝 줄은 아래 한 줄로 옮긴다. Critical·Major는 없고 유효한 즉시 수정 항목은 없다. 밀어 둔 주장 넷(꼴이 틀린 이름의 거절 순서, 구분자·줄바꿈 이름, 목록 요청의 닫기와 치우기, 줄기마다 한 줄과 삭제의 409·404)은 코드를 읽어 모두 맞다고 확인했다.

### 지적마다 판정

| 지적 | 판정 |
|---|---|
| [오탐] CodeRabbit이 "`close_and_log` 예외가 전파되면 목록 조회를 계속하게 격리하라"(`admin_backup_api.py:160`) | 오탐. `close_and_log`가 `Exception`을 이미 삼키고, 시험 `test_partial을_지우지_못해_닫기가_멈춰도_목록은_200으로_답한다`가 그 동작을 지킨다. 고치지 않는다. |
| [Minor] DELETE가 끊긴 백업을 닫지 않아, 만든 쪽이 죽어 `.partial`이 남은 줄기는 목록이나 명령이 먼저 닫기 전까지 409다 | 남긴다. 명세가 닫는 쪽을 "서버의 백업 경로(목록, '지금 백업', 백업 상태)와 대시보드 경로, 명령"으로 정했고 지우기 경로는 거기 없다. 화면은 목록을 읽은 뒤 지우므로 닫기를 거친다. 의도라서 고치지 않는다. |
| [Minor] 읽기만 하는 `backup list`도 `require_writable_backup_dir`를 거친다 | 남긴다. `backup list`는 시작할 때 끊긴 백업을 닫고 `.partial`을 치우므로 쓰기가 필요하고(명세), `backup create`와 같은 기동 규약이다. |
| [Minor] `web/apps/admin/api/failure/messages.ts`의 `backup_in_progress` 화면 글이 지우기 전용이다('지금 백업'의 409도 같은 코드) | 남긴다. 지금은 `POST /backups`가 없어 문제가 없고, 티켓 13이 '지금 백업'의 409에 자기 글("이미 …")을 알리도록 정했다(티켓 13의 해당 줄). 받는 쪽에 이미 적혀 있다. |

받는 본 세션에게: 일지를 쓰는 세션이면 이 보고를 받은 이 턴에 일지로 옮긴다. 고친 것과 남긴 것은 지적마다 판정한 턴에 옮긴다(code-review 6단계 끝).

## PR 봇 첫 회차(PR #170)

claude-review와 CodeRabbit이 첫 회차를 냈다(Critical·Major 없음, Minor 셋). CI는 처음에 `web`의 `DocumentPage.test.tsx`(사실 칸에 형식·크기·지식베이스를 보이는 시험, 이 PR이 건드리지 않은 화면)가 `default` 글을 찾지 못해 한 번 빨갰고, 실패한 잡만 다시 돌리니 초록이었다. 이 PR의 변경이 닿지 않는 시험이고 로컬 전체 웹 시험(1454개)과 `dev`의 CI가 초록이라 흔들린 시험으로 본다. 회고 후보로 사건 하나를 센다.

| 지적 | 판정 |
|---|---|
| claude-review Minor: `_delete`가 `BACKUP_NOT_FOUND`가 아닌 코드를 모두 "만드는 중" 글로 낸다 | 고쳤다. `BACKUP_IN_PROGRESS`를 명시해 가르고 나머지는 다시 던진다. |
| claude-review Minor: `_list`가 `unit_of_work`를 받자마자 `del`로 버린다 | 고쳤다. `_list`는 폴더만 받고, 작업 행을 읽지 않는 이유는 `list_backups_command` 안의 래퍼에 적었다. |
| CodeRabbit Minor: 파일을 훑은 뒤 같은 작업의 줄기를 다시 확인하라(`list_backups.py:103-105`) | 남긴다. 작업을 파일보다 먼저 읽는 순서는 일부러 정했다(거꾸로 하면 그 사이에 끝난 작업의 파일을 놓친다, 모듈 독스트링). 다시 읽으면 막으려는 중복 한 줄은 작업이 줄기를 적은 직후 `.partial`을 만들기까지의 짧은 틈에 한 번 나올 수 있는 모양이고, 다음에 목록을 읽으면 사라진다. 화면은 목록을 다시 읽는다. |

다시 돌린 명령: `uv run ruff format .`(변경 없음), `uv run ruff check .`, `uv run pyright`(0 오류), 명령 시험 30개 통과. 전체 검사는 커밋의 pre-commit이 돈다.
