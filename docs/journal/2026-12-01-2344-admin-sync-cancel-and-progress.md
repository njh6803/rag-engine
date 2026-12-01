# admin 07: 동기화 취소와 진행 · 2026-12-01

`next-session`이 낸 지시문으로 연 세션의 기록이다(Sonnet 5.5 / high). 시작 프롬프트는 `/implement .scratch/admin/issues/07-sync-cancel-and-progress.md`이고, 브랜치는 `feature/07-sync-cancel-and-progress`, 작업은 같은 이름의 워크트리다. 나란히 도는 티켓은 04, 08, 09다.

## 한 것

- 취소 경로 `POST /api/v1/admin/sources/{name}/sync-records/{record_id}/cancel`(`operation_id` `cancel_sync`)을 더했다. 원천을 먼저 보고(404 `source_not_found`, 409 `wrong_source_kind`, 409 `source_deleted`) 그다음 기록을 본다(404 `sync_record_not_found`, 끝났거나 시작하지 못한 기록은 409 `sync_not_running`).
- 대기 중(`queued`) 동기화는 요청 안에서 `lock_queued_source_job`으로 작업 줄을 잠가 아직 `queued`인지 확인한 뒤 `fail_queued_job`과 기록 갱신으로 `failed`와 `sync_cancelled`로 닫는다. 잠근 사이 작업자가 먼저 잡았으면 도는 동기화와 같은 길로 간다.
- 도는 동기화는 `cancel_requested_at`에 표시만 적는다. 표시는 `SyncRecordStore.request_cancel`이 조건부 쓰기 한 번으로 적고(`COALESCE`라 두 번째 요청은 시각을 바꾸지 않는다), 줄이 없으면 409다.
- 작업자(`sync_source`)는 도는 동안 5초(주입 시계)마다 `write_progress` 쓰기 하나로 수를 적고 같은 쓰기가 표시를 돌려받는다(`_Progress.tick`). 표시를 보는 자리는 넷이다: 5초마다, 삭제 반영 직전, 실패로 닫는 자리(`_cancelled_if_requested`), 작업을 다시 잡아 시작할 때(`_mark_running`). 사유 우선순위는 `source_deleted`, `sync_cancelled`, 그 밖이다.
- `SyncRecord`에 `cancel_requested_at`, `processed`를 더하고 응답에도 실었다. `ErrorCode.SYNC_CANCELLED`는 작업 코드(스물둘)와 동기화 실패 코드에, `SYNC_NOT_RUNNING`은 Problem Details 코드(스물일곱)에 들었다. 포트 모듈의 머리 설명과 `SyncRecordStore` 설명에 취소 표시와 진행 쓰기를 적었다.
- `openapi.json`과 화면 API 코드를 다시 만들고 `OPERATION_COUNT`(26에서 27)와 `contract.test-d.ts`의 두 목록(오퍼레이션, 경로)에 더했다.
- 시험: ①로 `tests/server/test_admin_sync_cancel.py` 열둘(서버는 실제 uvicorn, 작업자는 같은 데이터베이스에 붙여 시험 프로세스 안에서 가짜 시계와 멈출 수 있는 가짜 커넥터로 돈다), 어댑터 시험 다섯, 기존 시험 셋 갱신. 지원 코드는 `tests/support/gated_connectors.py`다.
- 변이 표 `.scratch/admin/probes/sync_cancel_mutations.toml`(열두 변이). 열하나는 빨강, 하나는 동등 변이(초록)다. 열두 번째는 셀프 리뷰 뒤에 더했다.

## 알게 된 것

- 가져오는 원천의 문서는 색인할 때 원본을 파일 저장소가 아니라 커넥터로 다시 읽는다(`index_document._read_original`). 그래서 멈추는 가짜 커넥터는 동기화가 닫힌 뒤에 `open_all`로 활짝 열어야 색인 작업이 끝난다. 처음에는 이것을 몰라서 세 시험이 60초 한도에 걸려 멈췄다(구현이 아니라 시험 설계의 문제).
- `run_server`는 안에서 동기 함수로 토큰을 만든다(`run_in_selector_loop`). 이벤트 루프가 도는 비동기 픽스처에서 바로 부르면 "Runner.run() cannot be called from a running event loop"가 나서, `asyncio.to_thread`로 불렀다. 토큰은 `run_server`가 시드 데이터베이스에 내므로, `pipeline`의 데이터베이스에 붙인 서버용 토큰은 `issue_bootstrap_token`으로 따로 냈다.
- 이 워크트리의 `.venv`는 `pywin32`가 반쪽(`dist-info`만 있고 `win32/`와 `pywin32.pth` 없음)이라 `mcp`를 불러오지 못했다. `uv sync --reinstall-package pywin32`로 고쳤다.
- 첫 진행 쓰기는 5초 뒤라 그 전에는 `listed`가 null이다. 명세("5초마다")대로이고 시험도 그렇게 적었다. 화면이 시작 직후에 "0 / N"을 보이려면 목록을 받은 직후의 쓰기 하나가 더 있어야 하는데, 이 티켓의 범위(넷뿐인 확인 자리)를 넘어 더하지 않았다.

- 동기화가 닫힌 직후 같은 작업자가 새로 넣은 문서의 색인 작업을 꺼내 커넥터를 다시 읽는다. 시험이 `_wait_closed` 직후에 읽은 파일 목록을 떠 두었더니 느린 CI(리눅스, 병렬)에서 그 읽기가 먼저 끼어 `['새1.docx', '새1.docx']`가 되어 한 시험이 실패했다(PR 136의 첫 `python` 잡, 로컬에서는 초록이었다). 목록을 뜨는 시점에 기대지 않고 끝난 뒤 읽은 파일의 집합(`set(folder.fetches)`)으로 바꿨다.

## 판단

- `request_cancel`은 `queued`와 `running` 둘 다 받는다. 티켓의 수용 기준은 "표시는 조건부 쓰기 한 번으로 적고, 쓴 줄이 없으면 409"이고, 작업자가 작업을 꺼냈지만 기록이 아직 `queued`인 틈을 `_mark_running`의 표시 확인이 닫는다(자리 넷째).
- 시험을 ①(HTTP와 작업자) 하나로 모으지 못할 장면은 없었다. 그래서 프로세스 안 시험(`cancel_sync` 직접 호출)은 따로 두지 않았다. 서버와 작업자를 한 데이터베이스에 붙이는 방식이 되어서다.
- 변이 8(유스케이스의 상태 검사를 지움)은 동등 변이다. 어댑터의 `request_cancel`이 대기·실행 중인 기록만 고쳐 같은 409가 난다(두 겹 방어). 그래서 `expect = "green"`으로 두고 까닭을 표 안에 적었다.

## 검사

- 손으로 친 것: `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run lint-imports`, `pnpm -C web verify`가 모두 종료 코드 0이다. 새 시험 열둘, 어댑터 시험, 오류 코드·기록 칸·계약 시험이 초록이다.
- 변이(구현 직후): 열한 개 가운데 열 개가 빨강(기대대로), 동등 변이 하나가 초록(기대대로).
- 셀프 리뷰를 반영한 뒤 다시 돌린 것: `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run lint-imports`가 모두 통과했고, `tests/app`, `tests/domain`, 어댑터 시험 둘, `tests/server/test_admin_sync_cancel.py`, `tests/server/test_admin_sync.py`가 869개 통과했다. 변이 표 전체를 다시 돌려 열둘 모두 기대대로다(열하나 빨강, 동등 변이 하나 초록).

## 셀프 리뷰

범위는 기준 브랜치(`origin/dev`)와 갈라진 곳 이후의 미커밋 작업 전부와 미추적 파일(새 시험 둘, 변이 표, 일지)이다. 표준 축은 sonnet·high, 명세 축은 본 세션 모델로 돌렸다.

고친 것:

- 표준 축 Major, 재시도를 다 써서 끝난 동기화의 작업과 기록의 사유가 갈렸다. 취소를 요청한 동기화가 재시도 소진(`worker_lost` 포함)으로 닫히면 기록만 `sync_cancelled`로 바뀌고 작업의 `last_error_code`는 원래 코드로 남았다. 티켓은 둘 다 `sync_cancelled`로 닫으라고 적는다. 시험을 먼저 더해 빨강(`<ErrorCode.INTERNAL_ERROR: 'internal_error'> != <ErrorCode.SYNC_CANCELLED: 'sync_cancelled'>`)을 본 뒤, `sync_source.fail_record`가 기록에 적은 코드를 돌려주고 `job_failure._exhaust_source_job`이 그 코드로 작업의 결과를 다시 만들게 고쳤다. `worker_lost`로 끝나는 길(`worker/processing.py`)도 `exhaust`를 지나므로 같은 고침이 덮는다.
- 명세 축 (c)2, `errors.py`의 닫힌 목록 주석에 `sync_cancelled`가 빠졌다. 더했다.
- 명세 축 (c)3과 표준 축 (6), 변이 표의 동등 변이가 "어댑터의 상태 필터를 어댑터 시험이 잰다"고 적었지만 그 필터를 깨는 변이가 없었다. 변이 "취소 표시가 끝난 기록에도 적힌다(어댑터의 상태 필터를 지운다)"를 더해 빨강(`assert marked_done is None`이 깨진다)을 확인했다.

남긴 것과 이유:

- 명세 (a)1, 첫 진행 쓰기가 시작 5초 뒤라 그 전에는 `listed`가 null이다. 명세 "5초에 한 번"과 같은 동작이고 앞의 "알게 된 것"에 적었다. 화면이 시작 직후에 "목록을 받는 중"과 "0 / N"을 가르려면 목록을 받은 직후의 쓰기가 하나 더 있어야 하는데, 티켓 수용 기준은 쓰는 자리를 5초 간격 하나로 정했다. 화면 티켓이 이 틈을 보면 쓰는 자리를 더하는 것은 작업자 쪽 한 줄이다.
- 명세 (a)2, 대기 중에 취소한 기록은 `processed`가 0이 아니라 null이다. 그 기록은 시작하지 못했으므로 처리한 파일이 없다. 같은 이유로 닫히는 다른 `failed` 기록(예: 원천 삭제가 닫은 대기 기록)도 null이라 일관된다. 화면은 끝난 기록에서 칸이 null이면 막대를 그리지 않는다.
- 명세 (a)3, 시험이 명세 표보다 약하다. "사라진 파일의 문서도 검색에 남는다"는 `deleted_at`이 비어 있는 것으로 갈음했고 검색을 부르지 않는다. 검색이 가르는 값이 그 칸이어서 동작 차이는 없다. 도는 중에 취소한 뒤 다시 동기화하는 장면은 시험하지 않았다. 대기 중 취소 뒤의 다시 동기화는 시험한다. 다음 동기화는 새 기록과 새 작업이고 취소 표시는 기록에 있으므로 닿지 않는다.
- 명세 (d), 재시도가 앞 시도의 수를 0으로 덮는다. `_mark_running`의 독스트링이 "개수는 마지막 시도가 본 것이다"라고 이미 정해 둔 동작이고 이 티켓이 바꾸지 않는다.
- 명세 (d), 원천 삭제가 먼저 커밋된 경쟁에서 `source_deleted`가 아니라 `sync_not_running` 409가 난다. 두 요청이 겹칠 때만 나는 판정 순서의 차이다. 어느 쪽도 상태를 망가뜨리지 않는다.
- 명세 (d), 마지막 확인과 `_close`의 조회 사이에 닿은 취소는 성공 끝맺음에는 닿지 않는다(성공은 표시를 듣지 않는 것이 명세와 같다). 실패로 끝나는 길에서 이 틈에 닿은 표시는 사유가 바뀌지 않을 수 있다. 사유가 다를 뿐 기록은 어차피 `failed`이고, 좁은 틈이라 잠금을 더하지 않았다.
- 명세 340줄은 표시를 "기록이 `running`일 때만" 쓴다고 적었는데, 어댑터는 `queued`도 받는다. 작업자가 작업을 꺼냈지만 기록을 `running`으로 쓰기 전의 틈에 닿은 취소를 `_mark_running`의 표시 확인이 닫으려면 그 틈에서 표시가 적혀야 하기 때문이다(위 "판단"). 명세는 사용자가 승인한 문서라 고치지 않았다. 문장을 "`queued`나 `running`"으로 맞출지는 사용자 몫이다.
- 표준 축 (1), `_Progress.tick(force=...)`의 불리언 인자. 두 호출처뿐이고 비공개 클래스 안이라 남겼다. 갈라 쓸 호출처가 늘면 가른다.
- 표준 축 (4), `_cancel_queued`의 `RuntimeError` 분기와 "작업은 `running`인데 기록은 `queued`인 틈"을 밟는 시험이 없다. 기록 행을 잠근 뒤 작업 행을 잠그는 순서가 그 분기를 닿지 않게 한다고 명세 축 (d)도 같게 읽었다. 그 틈은 `_mark_running`의 표시 확인이 닫고, 그 확인은 변이 둘째가 잰다.

## PR 직전 리뷰

CodeRabbit CLI는 `coderabbit-review` 에이전트가 부르는 단계에서 자동 모드 분류기가 거절해 돌지 못했다(`coderabbit --version`은 0.7.5, 로그인은 되어 있었다). 거절을 우회하지 않았고 다시 시도하지도 않았다. 대신 `bug-perf-review` 에이전트와 내장 `/security-review`를 돌렸다. 범위는 기준 커밋 `6f3c198`(HEAD) 이후의 미커밋 작업 22개와 미추적 6개다.

- 보안 축: 지적 0건이다. 새 취소 경로는 전역 인증 미들웨어(`server/auth.py`)를 그대로 지나고 읽기 전용 토큰은 MCP 밖의 경로에서 거부된다. 질의는 SQLAlchemy 바인딩이고, 응답에 새로 실리는 칸은 시각과 개수뿐이다.
- `coderabbit-review`가 코드를 읽어 대 본 네 문장(재시도 소진의 코드 일치, `request_cancel`의 조건, 사유 순서, 개수 22·27·27)은 모두 코드와 맞았다. 이 에이전트가 찾은 Minor는 고쳤다: `errors.py` 머리 설명의 "스물둘(…)와"를 "과"로 바로잡았다.
- 버그·성능 축 [Minor, 유효]: `fail_record`는 기록이 이미 닫혀 있으면 받은 코드를 그대로 돌려준다. 마지막 시도에서 `_close`가 기록을 `sync_cancelled`로 커밋한 직후 작업을 끝내기 전에 작업자가 죽으면, 다음 작업자가 `worker_lost`로 작업을 닫아 작업과 기록의 코드가 갈린다. 남긴다. 취소 표시가 없는 기록에서도 이미 있던 어긋남이고, 좁은 틈(두 커밋 사이에서 죽는 경우)이며, 이번 변경이 맞춘 것은 기록이 아직 열린 경우뿐이라고 일지에 적는다. 티켓 수용 기준 "작업과 기록을 `failed`와 `sync_cancelled`로 닫는다"는 기록이 열려 있는 동안 맞다.
- 버그·성능 축 [Minor, 보류]: `cancel_sync`의 잠금 순서는 대기 경로에서 작업 행, 기록 행이다. 작업자(`sync_source`)는 원천 공유 잠금, 기록 행, 작업 행(`hold_attempt`) 순서라 두 순서가 다르다. 원천 삭제(`delete_source._drop_queued_sync`)는 취소와 같은 작업 행, 기록 행 순서다. 교착이 나려면 작업 행이 `queued`인데 담당 기한을 잃은 앞 시도가 기록 행을 쥐고 작업 행을 기다려야 하는데, 작업 행이 `queued`인 동안 작업자가 기록 행을 잡는 길은 일시 실패로 다시 예약되는 앞 시도의 예외 경로뿐이다. 만들어 보지 못했고, PostgreSQL이 교착(`40P01`)을 감지해 한쪽을 일시 실패로 푼다. 코드의 독스트링과 명세에는 "작업자와 순서가 같다"는 문장이 없어서 고칠 문장은 없다. 이 일지의 서술이 정확한 서술이다.

PR 봇 첫 회차(claude-review, PR 136. 지적은 Minor 둘이고 Critical·Major는 없다. CodeRabbit은 리뷰를 요청하지 못했다. 요청 코멘트 `@coderabbitai review`를 자동 모드 분류기가 막았고 우회하지 않았다):

- [Minor] `_Progress.tick(*, force=False)`가 `CODING_STANDARDS.md`의 불리언 플래그 인자 기준에 걸린다. 고쳤다. 앞서 두 호출처뿐이라 남긴다고 한 판단이 틀렸다. 그 기준은 키워드 전용으로 옮겨 지나간 플래그도 신호로 본다. `tick()`(간격이 지났을 때만 쓴다)과 `flush()`(바로 쓴다)로 나눴다.
- [Minor] `fail_record`와 `_close`가 기록을 쓰면서 코드를 돌려준다(CQS). 코드를 질의로 따로 빼면 쓰는 같은 잠금 안에서 읽은 취소 표시를 놓쳐 작업과 기록의 코드가 갈린다. 의도한 예외라서 두 독스트링에 까닭을 한 줄씩 적었다.

반영 중 새로 쓴 사실 문장(다음 리뷰에 밀 주장):

- "취소를 요청한 동기화가 재시도 소진(`worker_lost` 포함)으로 닫혀도 기록이 아직 열려 있으면 작업과 기록이 모두 `sync_cancelled`로 닫힌다."
- "`request_cancel`은 `queued`와 `running` 기록만 고치고 먼저 적은 시각을 덮지 않는다."
- "취소의 대기 경로 잠금 순서는 작업 행, 기록 행이고 원천 삭제의 대기 작업 정리와 같다. 작업자는 기록 행, 작업 행 순서다."

## 회고

후보 여섯을 냈다. 승인 넷(새 항목 둘, 열린 항목에 회차 둘), 기각 둘, 넘김 0이다. 일지를 읽은 시점은 구현과 변이를 마치고 셀프 리뷰 전이었고, 여섯째 후보는 PR 직전 리뷰 뒤에 더했다.

- 승인, `coderabbit-cli-allow-rule-missing`(닫힌 항목을 다시 열어 2회차): 허용 규칙(#133)이 든 브랜치에서 `coderabbit-review` 에이전트가 허용 규칙과 같은 명령을 불렀는데 분류기가 다시 막았다. 그 항목이 "다시 막히면 다시 연다"고 적은 조건이다. 사건(CLI 리뷰를 못 돌려 대체 둘로 갔다)이 있고, 처방은 사람 몫(분류기를 푸는 것, 또는 에이전트의 막힘 갈래를 고치는 것)이다.

- 승인, `worktree-venv-half-installed-pywin32`(새 항목, 1회차): 새 워크트리의 `.venv`에 `pywin32`가 `dist-info`만 있고 `win32/`와 `pywin32.pth`가 없어 `uv sync`가 0인데 `pytest`가 `pywintypes`에서 멈췄다. 사건(원인을 찾는 데 쓴 시간)이 있고, 층은 환경 함정 한 줄이라 지침이다. 더하는 문장이라 다섯 번째에 반영한다.
- 승인, `run-server-in-async-fixture`(새 항목, 1회차): `run_server`를 비동기 픽스처에서 부르면 "Runner.run() cannot be called from a running event loop"가 난다. 독스트링이 이 제약을 말하지 않는다. 사건이 있고 층은 독스트링이나 고침이다. 더하는 문장이라 다섯 번째에 반영한다.
- 승인, `surface-tests-after-implementation`(열린 항목에 7회차): 서버 왕복 시험 열둘을 구현을 마친 뒤에 써서 처음부터 초록이었고 변이 표 열한 개로 빨강을 확인했다. 이 항목의 처방이 막으려는 사건이라 회차로 센다. 이 항목은 이미 다섯 번째를 넘어 chore가 반영할 차례다.
- 기각, 변이 표지를 실제 출력을 보지 않고 추측으로 적어 다섯 변이가 "표지 없음"으로 어긋난 것: `tools/mutate.py`가 실행에서 그 자리에서 알렸고(출력 파일 경로까지 찍었다) 한 번에 고쳤다. `mutate-check-new-table-marker-quality`가 다루는 사건(단언 풀이 줄 표지가 커밋 때서야 거부)과 다른 갈래다.
- 기각, 이 세션의 훅 경고(40줄이 넘는 heredoc, 파이프 뒤 `$?`, 영어 문장, `cd`): 훅이 그 자리에서 막거나 알렸고 일은 잃지 않았다.
- 이 세션에서 고친 것(큐 밖): 멈추는 가짜 커넥터 도우미 `tests/support/gated_connectors.py`의 머리 설명에 "가져오는 원천의 문서는 색인 작업도 커넥터로 원본을 다시 읽으므로 `open_all`이 필요하다"를 적었다(이 변경이 만든 도우미의 설명이라 같은 PR에 싣는다).
- 기각, 부하에서만 빨간 시간 시험의 새 사례: 반영 커밋의 pre-commit에서 `tests/adapters/test_reindex_locking.py`의 `wait_for_lock_waiter`가 한 번 실패했다(같은 시각에 기계가 느려 취소 시험이 47초에서 226초로 늘었다). 단독으로는 10개 모두 통과했다. 이 종류는 닫힌 채 두기로 한 것이라 새 사례는 일지에만 적는다.
- 만료: 열린 항목 가운데 승인 줄의 날짜가 14일을 넘긴 것은 없다.

## 다음

- 이 일(티켓 07)은 PR 136으로 올라가 있다. 셀프 리뷰와 PR 직전 리뷰(대체 둘)의 반영은 끝났고, 병합 전에 `origin/dev`(08 병합분)를 합쳐 계약 시험, 웹 검사, 타입 검사, 겹친 영역의 시험을 다시 돌려 초록을 봤다.
- 04(PR 135)가 먼저 병합되어 `origin/dev`를 합치며 권한 표에 `cancel_sync`를 더했다(`operate`, 인증 토큰 허용). `OPERATION_COUNT`는 04의 30에 이 경로를 더해 31이고, 표의 전수 시험과 계약 시험, 웹 검사가 초록이다. 04가 서버 기동에 서명 키를 요구해, 이 티켓의 시험 픽스처(`pipeline`의 스키마만 올린 데이터베이스에 서버를 붙인다)가 처음에 기동하지 못했고 서버를 띄우기 전에 `ensure_signing_key`를 부르게 고쳤다. 09도 경로를 더해 같은 목록과 `openapi.json`을 고치므로, 나중에 병합하는 쪽이 `origin/dev`를 합친 뒤 `openapi.json`과 API 코드를 다시 내고 `OPERATION_COUNT`를 맞춘다.
- 대기열 `coderabbit-cli-allow-rule-missing`을 2회차로 다시 열었다(허용 규칙이 든 브랜치에서도 CLI가 막혔다). 사용자가 분류기를 풀지, 에이전트의 막힘 갈래를 고칠지 정한다.
- 이 세션의 PR 코멘트(`@coderabbitai review`)를 분류기가 막았다. CodeRabbit 리뷰가 요청되지 않은 채 병합 절차가 진행됐다면 그 사실을 PR 코멘트나 보고에 남긴다.
- 화면(티켓 19)이 시작 직후 "0 / N"을 보이려면 목록을 받은 직후의 진행 쓰기 하나가 더 필요하다. 지금은 첫 쓰기가 5초 뒤라 그 전에는 `listed`가 null이다.
