# 07: 동기화 취소와 진행

**What to build:** 운영자가 잘못 누른 동기화를 관리 API로 취소하면 그 동기화가 멈추고 동기화 기록에 취소로 남는다. 원천과 이미 반영된 문서는 그대로다(스토리 50, 52). 도는 동기화의 기록에는 5초마다 그때까지의 수가 적혀, 목록 가운데 몇 개를 처리했는지 응답으로 보인다(스토리 49). 화면은 19가 짓는다.

**Blocked by:** 02, 03

**Status:** done

- [x] `POST /api/v1/admin/sources/{name}/sync-records/{record_id}/cancel`을 더한다. 응답은 200과 그 동기화 기록이다. 판정은 원천을 먼저 보고(없는 원천 404 `source_not_found`, 밀어 넣는 원천 409 `wrong_source_kind`, 지운 원천 409 `source_deleted`) 그다음 기록을 본다(없는 기록 404 `sync_record_not_found`, 끝났거나 시작하지 못한 기록 409 `sync_not_running`). 이미 표시가 있는 기록이 아직 `running`이면 다시 요청해도 같은 응답(200과 그 기록)이다. 표시는 기록이 아직 `running`일 때만 쓰는 조건부 쓰기 한 번으로 적고, 쓴 줄이 없으면(작업자가 그 사이 닫았다) 409 `sync_not_running`이다. 그래서 작업자가 닫은 뒤의 요청도 409다(명세 "동기화 취소"). 병합 직전에 `git fetch origin` 뒤 `origin/dev`에 맞추고, 04가 먼저 병합됐으면 권한 표에 이 경로를 `operate`와 `admin` 토큰의 줄로 더해 전수 시험을 돌린다. 이 티켓이 먼저면 04가 병합 직전에 더한다.
- [x] 아직 시작하지 않은 동기화는 요청 안에서 그 작업의 줄을 잠가 아직 `queued`인지 본 뒤 작업과 기록을 `failed`와 `sync_cancelled`로 닫는다. 잠근 사이 작업자가 먼저 잡았으면 도는 동기화의 길로 간다.
- [x] 도는 동기화는 기록의 `cancel_requested_at`에 표시만 적는다. 작업자는 명세 "동기화 취소"의 네 자리(도는 동안 5초에 한 번, 삭제 반영을 시작하기 직전, 실패로 닫는 자리, 작업을 다시 잡아 시작할 때)에서 표시를 보고, 보면 삭제 반영을 시작하지 않거나 남은 문서를 지우지 않으며 그때까지의 수를 적고 `failed`와 `sync_cancelled`로 닫는다. 사유가 겹치면 `source_deleted`, `sync_cancelled`, 그 밖의 실패 차례다.
- [x] 작업자는 도는 동안 5초(주입한 시계)에 한 번 쓰기 하나로 `listed`, `processed`, `added`, `updated`, `unchanged`, `skipped`, `not_accepted`, `failed`, `deleted`를 기록에 적고, 같은 쓰기가 취소 표시를 돌려받는다(명세 "동기화의 진행"). 끝난 기록의 `processed`는 성공이면 `listed`와 같고 취소와 실패면 그때까지의 수다.
- [x] `sync_cancelled`를 작업의 오류 코드 집합과 동기화 실패 코드 집합에 더한다. 동기화 실패 코드 집합의 코드는 다시 시도하지 않고 한 번에 실패로 끝나므로(명세 "동기화 취소"), 취소로 끝난 작업을 작업 대기열이 다시 돌리지 않는 것을 시험으로 본다. `sync_not_running`을 Problem Details의 코드 집합에 더한다. 코드를 정의한 자리가 적은 수를 고친다(명세 "오류 코드").
- [x] 동기화 기록의 응답에 `cancel_requested_at`과 `processed`를 더한다. 이 칸이 생기기 전의 기록은 값이 null이다.
- [x] 포트를 정의한 모듈의 머리 설명과 `SyncRecordStore`의 설명에 취소 표시와 진행 쓰기를 더한다.
- [x] ①(서버의 HTTP 경로를 실제 테스트 PostgreSQL 위에서 부르는 시험)에서 명세 Testing Decisions ① 표의 다음 줄을 본다. 대기 중인 동기화와 도는 동기화의 취소(항목마다 멈출 수 있는 가짜 커넥터), 삭제 반영 도중의 취소(문서 하나를 지울 때마다 멈추고 시계를 5초 넘긴다), 취소한 원천의 다시 동기화, 끝난 동기화와 밀어 넣는 원천과 지운 원천의 취소, 5초 간격으로 읽은 `processed`다. 돌아오지 않는 커넥터 호출에 막힌 동기화가 한도 뒤에 `sync_cancelled`로 닫히는 것(명세 "동기화 취소")과 표시를 보기 전에 다른 까닭으로 실패한 동기화가 `sync_cancelled`로 닫히는 것도 본다. 가짜 시계와 가짜 커넥터는 source-sync의 것을 쓴다(`tests/support/pipeline.py`).
- [x] `openapi.json`과 화면의 API 코드를 다시 만들어 커밋한다.
- [x] 검사 넷과 웹 검사가 초록이다.

## Comments

- 취소 경로는 `cancel_sync`(`app/sync_requests.py`)다. 대기 중인 동기화는 `lock_queued_source_job`으로 작업 줄을 잠가 `fail_queued_job`과 기록 갱신으로 닫고, 도는 동기화는 `SyncRecordStore.request_cancel`이 조건부 쓰기 한 번으로 `cancel_requested_at`만 적는다. 이 쓰기는 `queued`와 `running` 기록을 받는다. 작업자가 작업을 꺼냈지만 기록을 `running`으로 쓰기 전의 틈에 닿은 취소를 `_mark_running`의 표시 확인이 닫으려면 그때 표시가 적혀야 해서다. 명세 340줄은 `running`만 말하는데, 그 문장을 맞출지는 사용자 몫으로 남긴다(일지 `2026-12-01-2344-admin-sync-cancel-and-progress.md` 셀프 리뷰).
- 취소를 요청한 동기화가 재시도를 다 써서 끝나도(`worker_lost` 포함) 작업과 기록이 모두 `sync_cancelled`로 닫힌다. 셀프 리뷰가 잡은 어긋남이고 시험이 따로 있다(`test_취소를_요청한_동기화의_작업이_재시도_소진으로_끝나면_작업도_sync_cancelled로_닫힌다`).
- 첫 진행 쓰기는 시작 5초 뒤라 그 전에는 `listed`가 null이다. 19(화면)가 목록을 받은 직후의 쓰기를 원하면 작업자 쪽에 한 줄을 더하면 된다.
- 04가 먼저 병합되어 `origin/dev`를 합치며 권한 표(`server/permissions.py`)에 `cancel_sync`를 `operate`와 `admin` 토큰의 줄로 더했고, 표의 전수 시험(`tests/server/test_permission_table.py`)이 초록이다. 04가 서버 기동에 서명 키를 요구하게 되어, 서버를 `pipeline`의 데이터베이스에 붙이는 이 티켓의 시험 픽스처가 서버를 띄우기 전에 서명 키를 넣는다.
- 시험은 `tests/server/test_admin_sync_cancel.py`(열두 장면)와 어댑터 시험 다섯이다. 멈출 수 있는 가짜 커넥터는 `tests/support/gated_connectors.py`다. 시험을 구현 뒤에 써서 변이 표(`.scratch/admin/probes/sync_cancel_mutations.toml`, 열두 변이)로 빨강을 확인했다.
