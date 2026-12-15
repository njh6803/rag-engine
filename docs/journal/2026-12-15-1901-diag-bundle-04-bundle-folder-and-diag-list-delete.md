# diag-bundle 04: 진단 묶음 폴더 어댑터와 diag list, diag delete 명령 · 2026-12-15

`diag-bundle` 티켓 묶음의 넷째 티켓(`.scratch/diag-bundle/issues/04-bundle-folder-and-diag-list-delete.md`)을 `/implement`로 구현한 세션의 기록이다(Sonnet 5.5 / high). 브랜치는 `feature/04-bundle-folder-and-diag-list-delete`이고 작업은 같은 이름의 워크트리에서 했다. 일이 일어난 차례대로 절을 덧붙인다.

## 준비

- 주 체크아웃에서 시작해 지시문대로 세션 제목을 브랜치 이름으로 바꾸고 `tidy-checkouts`를 먼저 돌았다. 루트 dev를 `6d5fa8c`에서 `86fafc2`(`origin/dev`)로 당겼고, 병합된 워크트리 `group-kb-tickets`와 브랜치 `docs/group-kb-tickets`를 지웠다(쉬는 세션의 프로세스를 `end-holders`로 끝낸 뒤였다). `.tidy-trash`에는 다른 체크아웃의 python.exe가 `.pyd`를 쥔 `.venv` 하나가 남았다. 그 프로세스가 끝난 뒤의 정리가 다시 비운다. 사람에게 넘길 것은 워크트리 `14-reindex-version-switch`(병합된 PR의 머리와 브랜치 끝이 다르다) 하나로, 답을 기다리지 않고 이 티켓을 이었다.
- `EnterWorktree`가 만든 브랜치 `worktree-04-…`를 `origin/dev`에서 딴 `feature/04-bundle-folder-and-diag-list-delete`로 바꾸고 옛 이름을 지웠다.

## 한 일

- 도메인(`src/rag_engine/domain/diag_bundles.py`): 이름의 꼴 상수 `DIAG_BUNDLE_NAME_PATTERN`(명세의 정규식 그대로), 이름을 읽고 짓는 `DiagBundleName`과 `parse_diag_bundle_name`(안에서 `fullmatch`), 남길 개수 10과 낡은 임시 파일 1시간의 상수, 오류 셋(`DiagFolderError`와 그 아래 `DiagFolderUnavailableError`, `DiagBundleNotFoundError`)을 두었다. 포트 `DiagBundleFolder`는 `ports.py`에 여섯 메서드(폴더 확인, 목록, 쓰기, 읽기, 지우기, 낡은 임시 파일 치우기)로 더했다.
- 어댑터(`src/rag_engine/adapters/diag_bundle_folder.py`): 임시 이름을 `O_EXCL`로 0600으로 열어 쓰고 `fsync`한 뒤 하드 링크로 최종 이름을 건다. 이름이 겹치면 시각을 1초씩 늦춘다. 이름을 건 뒤 이름 차례로 앞의 것부터 지워 10개를 남기되 방금 쓴 묶음은 지우지 않는다. 지우기, 정리, 임시 파일 치우기는 이름이 꼴에 맞는 보통 파일만 다루고 링크를 따라가지 않는다. 지금 시각은 생성자가 받는 함수(`clock`)로 읽는다.
- 명령(`src/rag_engine/adapters/diag_manage_command.py`와 `main.py`): `rag-engine diag list`와 `diag delete <이름>`. 데이터베이스에도 백업 폴더에도 붙지 않는다. 폴더를 쓸 수 없으면 명세의 한 줄을 표준 오류에 찍고 1이다. `delete`의 이름은 폴더에 닿기 전에 가린다.
- 문서: 헌법 `tech.md`의 관리 명령 줄과 `GLOSSARY.md`의 관리 명령 풀이에 두 명령을 더하고 헌법 버전을 2.0.10에서 2.0.11로 올렸다(선례 backup restore는 patch). 업그레이드 원고 `diag-bundle-volume.md`에 옛 `compose.yaml` 설치에서 `diag` 명령이 "진단 묶음을 둘 폴더가 없습니다"를 찍고 1로 끝난다는 문장을 더했다. 고치기 전에 `domain-modeling`을 불렀고 새 말은 더하지 않았다.
- 설계 결정 몇 가지(쓰기가 `render` 함수를 받는 것, 링크로 이름을 거는 것, 이름이 꼴에 맞아도 없는 시각이면 거절하는 것)는 티켓의 `## Comments`에 적었다.

## 검증

- 시험은 구현보다 먼저 썼다(모듈이 없어 가져오기부터 빨갰다). 도메인 22개, 어댑터 43개, 명령 34개(이 시험은 테스트 PostgreSQL 없이 돈다. 환경의 데이터베이스 주소가 아무것도 듣지 않는 포트라 붙으려 하면 빨갛다).
- 어댑터에는 변이 일곱을 손으로 넣어 각각 시험이 빨개지는 것을 보았다(방금 쓴 묶음 보호 제거, 한 시간 경계, 권한, `O_EXCL`, `fsync`, 지우는 차례, 링크 건너뛰기). 스크립트는 커밋하지 않았다. 처음에 쓴 시험 하나는 크기 기대(13)를 잘못 센 것이라(11이 맞다) 고쳤고, 훑는 중 사라진 파일 시험은 `os.DirEntry`를 덮는 방식이 타입 검사에서 걸려 가짜 항목을 끼우는 방식으로 바꿨다.
- `uv run pyright`와 `uv run lint-imports`는 초록이다(경계 계약 둘 유지).
- `uv run python tools/sibling_overlap.py`는 번호 겹침 없음, 헌법 버전은 형제 가운데 가장 높은 것이 2.0.10이라 2.0.11로 올렸다.
- 전체 검사(`tools/run_checks.py`)는 2675초 걸려 실패 10개, 통과 7689개, 오류 1개로 끝났다. 실패는 `tests/app/test_backup_worker.py`, `tests/server/test_dashboard_backup_closing.py`, `test_admin_search.py`, `test_admin_source_folders.py`, `test_restore_source_round_trip.py`, `test_admin_document_overall_status.py`, `test_sync_deletes_round_trip.py`, `tests/tools/test_hook_push_behind_main.py`에 있고 이 변경의 파일과 닿지 않는다. 사유는 대부분 `httpx.ReadTimeout`과 시간 단언이다(대기열 `server-test-readtimeout-under-load`). 테스트 PostgreSQL을 띄우고 `RAG_TEST_DATABASE_URL`을 준 채 같은 시험만 다시 돌리자 148개가 모두 통과했다(434초). 그래서 부하 탓으로 본다.
- 다시 돌린 148개는 실패 10건과 에러 1건이 난 시험 11개를 모두 포함한다(에러는 `test_sync_deletes_round_trip.py`의 시험이다. 그 파일은 통째로 돌렸다).

## 셀프 리뷰

범위는 기준 SHA `86fafc2`(= `origin/dev`), 수정 7개, 미추적 7개, 커밋 0개다. 표준 축(sonnet·high)과 명세 축이 따로 봤고 Critical과 Major는 없었다.

고친 것:
- 표준 축 Major급 하나: `test_이름을_바꾸기_전에_디스크에_내려쓴다`는 리눅스에서 `fsync`를 빼도 초록이었다. 리눅스는 이름을 건 뒤 `_sync_folder`가 같은 `os.fsync`를 불러, 불렸는지만 보는 단언이 찼기 때문이다. 이제 `os.link`보다 앞에 `fsync`가 있었는지 차례로 본다. 이 PC(Windows)에서는 `_sync_folder`가 건너뛰어 전과 같이 보였기에 손으로 넣은 변이만으로는 드러나지 않았다. 변이 일곱의 "`fsync` 제거"는 이 PC에서만 빨갰다는 뜻이다.
- 일지의 "명령 37개"를 34개로(두 축이 같이 냈다. 22+43+34=99, 다시 돌린 결과도 99 passed).
- `test_쓰기가_실패하면_…`에 "남은 자리가 없다"(ENOSPC 갈래)를 단언으로 더했다. 인자가 틀린 시험은 표준 오류에 `error:`가 있는지도 본다(실패를 기대하는 테스트는 까닭까지 단언한다는 `CODING_STANDARDS.md`의 판단 기준).
- 도메인 모듈 독스트링이 어댑터와 관리 명령이 상수를 함께 쓴다고 한 것을 코드와 맞췄다(둘 다 `parse_diag_bundle_name`을 부르고 상수를 직접 쓰는 곳은 도메인 모듈 안뿐이다. 관리 API의 경로 인자는 12번 티켓이 쓰게 되므로 독스트링과 주석을 그 미래형으로 적었다. 처음 고친 문장이 이를 현재형으로 적어 PR 직전 리뷰가 잡았다).
- 업그레이드 원고의 `diag delete` 문장에 꼴이 틀린 이름을 주면 폴더를 보기 전에 이름 오류로 1이라는 괄호를 더했다. 이름을 `diag delete <이름>`으로 적었다.
- 이름: `_trimmed`를 `_trim_excess`로, `_fill`을 `_write_content`로.

남긴 것과 이유:
- 백업 폴더 모듈과 같은 모양의 복사(`_create_probe_file`, `_lstat`, `_folder_error_of`, `note`, 종료 코드 상수): Duplicated Code로 낸 판단 항목이다. 묶으려면 백업 쪽 파일을 고쳐야 하고 이 티켓의 범위 밖이다. 티켓이 "백업 명령의 list, delete와 같은 모양"을 요구했다. 회고 후보로 둔다.
- 이름 꼴 상수 다섯 곳(Shotgun Surgery 쪽): 정규식 문자열은 명세가 글자 그대로 고정했고, 나머지는 그 정규식의 부품이라 파생하면 읽기 어려워진다. 판단 항목으로 남긴다.
- `_write_once`·`_link`가 쓰면서 bool도 돌려주는 것(CQS): "이미 있다"를 예외 대신 값으로 받는 원자적 시도라 선례(`backup_folder.put_failure`)와 같다.
- 헌법 `tech.md` 관리 명령 줄의 유스케이스를 부르고 데이터베이스에 직접 붙는다는 문장이 `diag`에는 맞지 않는 점: `serve`, `worker`, `backup list`와 `backup delete`에도 이미 같은 어긋남이 있어 새 결함이 아니다. 헌법의 문구 정리는 ADR과 승인이 필요해 이번 변경에서 건드리지 않는다.
- 변이 일곱의 스크립트를 커밋하지 않은 것(01과 03은 `*_mutations.toml`을 커밋했다): 규칙 위반이 아니라 다시 돌려 볼 수 없다는 점이다. 남긴다.
- `_sync_folder`와 이름 100번 시도의 한도는 명세에 없지만 명세가 요구한 동작(이름 겹침 처리, 끊김 뒤의 온전함)의 구현 세부다.
- `os.link`를 못 쓰는 파일시스템에서는 쓰기가 늘 실패한다: 명세가 정한 방식이다.

다시 돌린 명령: `uv run ruff check src tests`, `uv run ruff format --check src tests`, `uv run pyright`(0 errors), `uv run lint-imports`(2 kept), 진단 묶음 시험 셋 99개(통과).

## PR 직전 리뷰

CodeRabbit CLI가 끝까지 돌아(종료 코드 0, 지적 1건) 보고를 냈다. 본 세션이 밀 주장으로 넘긴 네 문장도 쟀다. Critical과 Major는 없었다.

고친 것:
- `read`가 보통 파일인지 본 뒤 `read_bytes()`로 따로 열어, 그 사이에 이름이 링크로 바뀌면 링크를 따라갈 수 있었다(CodeRabbit의 유효 지적, Minor). 열 때 `O_NOFOLLOW`(있는 환경에서)로 링크를 거절하고 연 파일에서 `fstat`로 보통 파일인지 다시 본다. Windows에는 `O_NOFOLLOW`가 없어 앞의 검사만 남는다. 레이스 자체와 `ELOOP` 갈래는 이 PC에서 시험하지 못했다(리눅스에서 코드로만 따졌다). `read`의 부르는 쪽은 아직 없다.
- 밀 주장 2번이 맞았다. 도메인 독스트링과 주석의 "관리 API의 경로 인자는 이 상수를 직접 쓴다"가 현재형이었으나 쓰는 곳은 12번 티켓이 더한다. 미래형으로 고쳤다(일지의 위 문장도).
- `render`가 이름이 겹치면 다시 불린다는 점을 포트 `write`의 독스트링에 적었다(Minor).

밀 주장의 판정: 1번(fsync 시험이 파일의 fsync를 빼면 윈도에서 실제로 빨개지고 리눅스는 코드로 따졌다)과 4번(`diag`만 치면 `error:`와 2)은 사실이다. 3번(업그레이드 원고의 `diag delete` 괄호)은 필수 설정이 갖춰진 서버 환경에서 사실이고, 필수 설정이 빠지면 설정 오류가 먼저 나는데 이는 서버 환경이 아닐 때뿐이라 원고는 그대로 둔다.

남긴 것: 하드 링크를 못 쓰는 파일시스템(일부 SMB·exFAT·호스트 마운트)에서는 `write`가 늘 실패한다(Minor). 명세가 정한 방식이고 `backup_folder.put_failure`와 같다. 05가 쓰기를 부를 때 까닭이 "쓰지 못했다"로 뭉뚱그려지는 점을 그쪽 티켓이 이어받는 것이 좋다(회고 후보). fsync 시험은 그 fsync가 임시 파일의 것인지까지는 보지 않는다(지금 코드에서는 링크 앞에 다른 fsync가 없다).

다시 돌린 명령: `uv run ruff check src tests`, `uv run ruff format --check src tests`, `uv run pyright`(0 errors), 진단 묶음 시험 셋 99개(통과). 나머지(전체 pytest, lint-imports)는 커밋의 pre-commit이 돈다.

## 커밋

첫 커밋 시도의 pre-commit pytest(1415초)가 7699개 통과, 1개 실패로 막았다. 실패는 `tests/server/test_dashboard_backup_closing.py`의 `test_대시보드를_읽으면_끊긴_백업을_닫는다`이고 사유는 `httpx.ReadTimeout`이다. 이 변경의 파일과 닿지 않고, 같은 시험이 앞서 데이터베이스를 준 재실행(148개)에서는 통과했다. 부하 탓으로 읽고 같은 커밋을 다시 시도했다(대기열 `server-test-readtimeout-under-load`, 같은 세션의 둘째 사건이라 회차는 더하지 않는다). 둘째와 셋째 시도도 같은 시험 둘(`test_dashboard_backup_closing.py`의 위 시험과 `test_admin_search.py::test_검색_시험의_검색도_걸린_시간의_표에_적힌다`)이 `httpx.ReadTimeout`으로 막았다(7698개 통과, 2개 실패, 각 22~30분). 같은 시험이 이어서 빨개 재시도를 멈추고 까닭을 갈랐다. 그때 이 PC에서는 다른 세션의 전체 검사 러너가 서넛 겹쳐 돌아 CPU가 99~100%였고, 두 시험을 홀로 돌려도 하나가 5분 넘게 걸려 실패했다. 부하가 24%로 내려간 뒤에는 같은 두 시험이 홀로 15초에 통과했다(대시보드 요청은 3.4초로 5초 제한에 가깝다). 이 변경의 파일은 두 시험이 쓰는 경로와 닿지 않으므로 부하 탓으로 본다. 같은 세션의 이어진 사건이라 대기열 회차는 더하지 않는다. 같은 시도에서 인용 대조 훅이 일지의 따옴표 인용 다섯 건에 경고를 냈고(막지 않는다), 원문이 저장소에 글자 그대로 없는 것들이라 따옴표를 떼고 풀어 썼다. 기능 커밋은 부하가 가라앉기를 기다린 뒤 다시 시도해 통과했다(`82d05e1`). 그 뒤 `origin/dev`를 합친 병합 커밋도 같은 길로 두 번 막혔다. 첫 시도는 `tests/server/test_admin_document_overall_status.py`의 시험 하나(`httpx.ReadTimeout`, 1895초, 7699개 통과)였다. 둘째 시도는 `tests/server/test_dashboard_backup_closing.py`의 시험 하나와 같은 `test_admin_document_overall_status.py`의 시험 하나가 `httpx.ReadTimeout`으로 막았다(2개 실패, 7698개 통과, 2170초). 둘째 시도는 CPU 부하가 낮아지기를 40분 기다렸지만 끝내 94%였고 그대로 돌렸다. 로그에서 읽은 것은 두 실패 모두 서버가 요청에 응답하지 못한 `ReadTimeout`이라는 점이고(앞선 요청은 200으로 끝났고 실패한 요청에 응답이 읽기 제한 안에 오지 않았다), 이 병합에서 내 쪽 변경은 어댑터·도메인·`main.py`·문서뿐이라 두 시험이 쓰는 경로와 닿지 않는다. 같은 커밋을 다시 시도한다(대기열 `server-test-readtimeout-under-load`, 같은 세션의 이어진 사건이라 회차는 더하지 않는다).

## PR 봇 회차

PR 200의 첫 회차다. 검사는 모두 초록이었고 CodeRabbit이 Minor 넷, claude-review가 Critical·Major 없이 Minor 둘과 Nit 하나를 냈다. 첫 회차의 Minor·Nit이라 지적마다 코드와 명세로 따져 판정했다.

고친 것(시험을 먼저 써서 빨강을 보고 고쳤다. 진단 묶음 시험 셋은 99개에서 102개, pyright·ruff 초록):
- CodeRabbit: 훑을 때 파일의 상태를 읽다가 `FileNotFoundError`가 아닌 운영체제 오류(예: `EIO`)가 나도 그 파일을 조용히 빼 `diag list`가 빠진 목록을 0으로 끝내던 것. 명세는 "목록을 훑는 도중에 사라진 파일은 목록에서 뺀다"(`spec.md` 344행)만 정하므로 사라진 것만 뺀다. 그 밖의 오류는 `DiagFolderError`로 올려 명령이 고정 오류 한 줄과 1로 끝난다. 시험은 상태를 읽다 `EIO`가 나는 항목을 끼워 본다.
- CodeRabbit: `read`가 보통 파일인지 본 뒤 여는 사이에 이름이 쓰는 쪽 없는 FIFO로 바뀌면 `os.open`이 멈추는 것. 지적이 든 프로브(`.scratch/source-sync/probes/fifo-open/probe_out_linux.txt`)를 열어 FIFO가 `O_NONBLOCK` 없이 3초 넘게 멈추고, 있으면 바로 돌아오며 보통 파일과 링크 거절(`ELOOP`)은 그대로인 것을 읽었다. 열 때 `O_NONBLOCK`을 더했다. FIFO는 리눅스에만 있고 skip은 세션 실패라(`.claude/rules/tests.md`) 이 PC에서도 도는 시험으로, 이 환경에 없는 `O_NONBLOCK` 자리에 표지 값을 심고 열기 플래그에 실리는지 본다. 실제 멈춤은 시험하지 못했고 근거는 위 프로브다.
- CodeRabbit: 1000년 앞의 연도가 든 이름이 `strftime("%Y")`에서 네 자리로 채워지지 않아 읽은 이름과 다른 이름이 지어져, 그 파일을 `read`·`delete`가 못 찾는 것. 도구 밖에서 사람이 폴더에 넣은 파일에서만 나는 일이다. 이름의 글을 필드마다 자리를 채워 직접 짓는다. 시험은 이 PC(윈도)의 `strftime`이 이미 네 자리로 채워 고치기 전에도 초록이었다. 리눅스 CPython에서만 어긋난다는 지적은 이 PC에서 재현하지 못했고, 시험은 리눅스 CI가 지키는 자리다.

남긴 것과 이유:
- CodeRabbit: 서로 다른 컨테이너의 정리가 겹치면 보관이 10개보다 적어질 수 있다는 지적(정리 전체를 폴더 잠금으로 직렬화). 지적의 순서가 서는 것은 시계가 거꾸로 간 묶음이 있는 드문 경우뿐이고, 명세는 겹치는 지우기를 "없다"로 끝내고 지나치게 하며(`spec.md` 344행) 서로 다른 컨테이너의 생성이 걸리지 않는 것도 정했다(347행). 최악은 보관이 한두 개 모자라는 것이고 다음 생성이 이어서 센다. 폴더 잠금(`flock`)은 이식과 걸림을 따져야 하는 새 설계 결정이라 이 티켓에서 하지 않는다. 아래 "다음"에 05로 넘겼다.
- claude-review Minor 둘(쓰면서 값도 돌려주는 메서드, 백업 폴더 모듈과 같은 모양의 복사)은 위 셀프 리뷰 절의 "남긴 것"과 같은 지적이다. Nit(`diag list`가 `check_writable`로 임시 파일을 만들어 본다)는 `diag list`가 폴더를 쓸 수 있는지까지 확인하는 것은 명세가 정했다. 명령 셋도 화면과 같은 확인을 하고 쓸 수 없는 폴더면 고정된 한 줄과 1로 끝난다(360행). 읽을 수는 있고 쓸 수만 없는 폴더도 같다(355행은 관리 API의 경로 넷이 그렇다고 정한 것이고 명령도 같은 확인을 따른다).

## 회고

후보 다섯, 판정은 승인 둘(대기열 회차 더하기), 기각 셋, 넘김 0이다. 사용자에게 물은 것은 없다.

승인:
- `review-fix-sentence-overstates-adr`의 15회차. 사건: 셀프 리뷰 표준 축의 지적을 반영하며 도메인 모듈 독스트링에 "관리 API의 경로 인자는 이 상수를 직접 쓴다"를 현재형으로 새로 썼다. 쓰는 곳은 12번 티켓이 더할 것이었고, 그 몫이라는 명세와 티켓의 줄을 열어 보지 않고 쓴 것이다. 밀 주장으로 넘긴 PR 직전 `coderabbit-review`가 잡았다. 이미 있는 지침(새로 쓴 사실 문장은 그 근거를 끝까지 열고 쓰라는 `code-review` 6단계 1)을 어긴 사건이라 회차를 센다. 더하는 것이고 5회차를 한참 넘겨 chore 배치 조건에 이미 든 항목이라 이 세션에서는 반영하지 않는다.
- `server-test-readtimeout-under-load`의 8회차(다른 세션이 `origin/dev`에서 먼저 7회차를 더해 병합 때 제 사건을 8회차로 이었다). 사건: 전체 러너가 2675초 끝에 10개 실패와 1개 오류로 끝났고, 이 변경과 닿지 않는 시험이 `ReadTimeout`과 시간 단언으로 흩어져 빨갰다. 데이터베이스를 띄워 같은 148개를 다시 돌리자 모두 통과했다. 여러 곳에서 나는 같은 결함의 종류라 사례를 고치지 않고 그 항목의 종류 전체 고침을 기다린다.

기각:
- fsync 시험이 리눅스에서 파일의 fsync를 빼도 초록이었던 것: 리뷰가 잡도록 둔 기준(`.claude/rules/tests.md`의 "이 PC에서 초록인 것은 리눅스에서 돈다는 증거가 아니다", `CODING_STANDARDS.md` 리뷰 관점)을 어긴 사건을 표준 축이 잡은 것이라 리뷰가 제 몫을 했다. 회차로 세지 않는다. 사건에서 배운 점은 이 PC가 Windows라 플랫폼마다 다르게 도는 코드(`_sync_folder`)의 변이 확인이 이 PC에서만 맞을 수 있다는 것이고, 위 셀프 리뷰 절에 적었다.
- 재실행 때 `RAG_TEST_DATABASE_URL`을 주지 않아 68개가 설정 단계에서 에러가 난 것: 검사 러너가 DB를 띄우고 손으로 칠 때의 준비는 `CLAUDE.md` 검증 명령이 이미 적고 있다. 내 실수 하나로 사건 하나이고 이미 있는 문장이 잡는다.
- 하드 링크를 못 쓰는 파일시스템에서 쓰기가 늘 실패한다는 CodeRabbit의 지적: 명세가 정한 방식이고 선례가 같다. 05 티켓이 부를 때 까닭이 뭉뚱그려지는 점은 아래 "다음"에 적었다.

만료할 항목은 없었다(`tools/queue_open_rows.py`).

## 다음

diag-bundle의 다섯째 티켓 `05-diag-create-and-database-check.md`(`diag create`와 데이터베이스 연결 점검)가 시작할 수 있다. 선행 02, 03, 04가 모두 끝났다. 05가 이어받을 것:
- 폴더 포트 `DiagBundleFolder`의 `write(created_at, via, render)`가 `render`를 이름이 겹쳐 시각이 늦춰질 때마다 다시 부른다. 점검 결과를 모두 모은 뒤 `render` 안에서는 JSON으로 바꾸기만 해야 한다.
- 생성이 시작할 때 `remove_stale_partials()`를 먼저 부른다. `write`는 이를 부르지 않는다(쓰지 못해도 치운 것은 그대로여야 해서다).
- `write`가 하드 링크를 못 쓰는 파일시스템에서는 늘 실패하고 오류는 "쓰지 못했다"로 뭉뚱그려진다. 05가 생성 실패의 글을 정할 때 이를 고려한다.
- 서로 다른 컨테이너의 정리(`write` 안의 개수 정리)가 겹치면 보관이 10개보다 적어질 수 있다는 CodeRabbit의 지적(PR 200, 첫 회차)을 이 티켓에서 고치지 않았다. 폴더 잠금으로 직렬화할지는 명세가 겹치는 지우기를 용인하는 것(344행, 347행)과 맞대어 정해야 하는 설계 결정이다. 05가 `write`를 부르는 자리에서 이를 다룰지 정한다. 다루지 않기로 하면 그 이유를 05의 티켓에 적는다.
- `read(name)`은 아직 부르는 쪽이 없다. 내려받기 경로(12번 티켓)가 쓰며 이름 꼴 상수는 12번이 경로 인자로 쓰게 된다.
