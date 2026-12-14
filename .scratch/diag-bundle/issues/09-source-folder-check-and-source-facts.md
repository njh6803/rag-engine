# 09: 원천 폴더 점검과 원천 칸

**What to build:** 공유 폴더가 끊긴 설치에서 묶음을 만들면 원천 폴더 점검이 `source_unreadable`과 "원천 docs의 폴더를 읽을 수 없습니다. 공유 폴더가 서버와 작업자에 붙었는지 보세요."를 적는다. 서버에서는 폴더가 읽히지만 가장 최근 동기화가 폴더를 읽지 못해 실패한 원천(빈 폴더가 붙었거나 작업자 컨테이너만 폴더를 못 보는 설치)은 `source_sync_unreadable`로 맨 위에서 잡힌다. 원천이 많고 끊겨 있어도 화면의 생성은 정해 둔 시간 안에 끝나고, 보지 못한 원천은 그 수로 남는다. 묶음의 `sources` 칸에는 원천마다 종류, 커넥터, 예약, 제외 패턴의 수, 최근 동기화 기록 20건이 든다. 원천의 설정(폴더 경로)과 제외 패턴의 글은 싣지 않는다(스토리 24, 57, 58, 62, 68).

**Blocked by:** 06 (마이그레이션 점검과 데이터베이스 읽기의 한도)

**Status:** ready-for-agent

- [ ] 원천 폴더 점검을 더한다(명세 "점검과 결과 코드"). 대상은 지우지 않은 가져오는 원천(서버가 폴더 같은 곳에서 문서를 읽어 오는 원천)이고 일시 중지한 원천도 본다. 밀어 넣는 원천은 보지 않는다. 가져오는 원천이 없으면 정상이다.
- [ ] 원천마다 관리 API의 연결 확인과 같은 일을 지금 해서 사유 코드(`source_unreadable`, `source_path_rejected`, `connector_unavailable`, `connector_error`)로 적는다. 한도는 원천마다 10초(연결 확인이 이미 두는 값)이고, 한 번에 여덟까지 함께 본다. 커넥터 호출을 돌리는 자리의 막음(한도를 넘긴 호출이 남아 있으면 새 호출을 받지 않는 것)은 그대로 따르고, 그렇게 막힌 원천은 `source_unreadable`이다. 동시 수 여덟과 한도는 인자로 받고 상수를 기본값으로 둔다(명세 "점검의 한도").
- [ ] 연결 확인을 지난 원천은 가장 최근에 끝난 동기화가 `source_unreadable`로 실패했는지 보고, 그러면 `source_sync_unreadable`이다(명세 "점검과 결과 코드").
- [ ] 점검의 코드는 원천마다의 결과에서 `source_unreadable`, `source_path_rejected`, `connector_unavailable`, `connector_error`, `source_sync_unreadable`의 차례로 고른다. 문제가 있는 원천이 없고 생성 전체의 한도 때문에 보지 못한 원천이 있으면 `timed_out`이다. `details`는 `checked`, `problems`, `unchecked`와 원천마다 `name`, `connector`, `code`의 목록이다. 결과 코드 다섯의 원인 문장을 표에 더한다(명세 "원인 문장"). 원천의 이름이 여럿이면 06이 지은 "외 N개" 규칙을 쓴다. 문장에 폴더 경로를 넣지 않는다.
- [ ] 원천의 목록과 원천마다의 가장 최근 동기화를 읽는 일은 06의 읽기 한도(읽기 하나마다 5초) 아래에서 돈다. 데이터베이스 연결이 정상이 아니면 점검은 `blocked_by_database`, 마이그레이션이 정상이 아니면 `blocked_by_migration`이고, 사실 칸 `sources`는 같은 까닭의 `{"unavailable": …}`이다. 칸을 읽는 일이 한도를 넘기면 그 칸은 `timed_out`이다(명세 "사실 칸").
- [ ] 사실 칸 `sources`를 더한다(명세 "사실 칸"). 지우지 않은 원천마다(가져오는 원천과 밀어 넣는 원천 모두) 이름 차례로 `name`, `kind`, `connector`, `schedule`, `next_run_at`, `paused`, `exclude_pattern_count`, `sync_records`를 적는다. 원천의 설정(`config`)은 싣지 않는다. 제외 패턴은 글 대신 개수만 싣는다.
- [ ] `sync_records`는 원천마다 최근 20건을 최근 것부터 적는다. 싣는 칸은 허용 목록으로 고른다. `trigger`, `status`, `failure_code`, `created_at`, `started_at`, `finished_at`, `cancel_requested_at`과 세는 칸 아홉(`listed`, `added`, `updated`, `deleted`, `unchanged`, `skipped`, `not_accepted`, `failed`, `processed`)이다. `skipped`, `not_accepted`, `failed`는 사유마다의 개수를 담은 맵이라 그 모양 그대로 싣는다(`src/rag_engine/domain/entities.py`, 읽은 커밋 `00d7da3`). `options`와 작업의 ID는 싣지 않는다. 동기화 기록의 표에 칸이 늘어도 허용 목록에 더하기 전에는 실리지 않는다.
- [ ] 단위 시험(명세 "단위 시험")이 가짜 포트와 작은 한도로 본다. 연결 확인의 사유 코드 넷, 연결 확인을 지났지만 가장 최근 동기화가 `source_unreadable`로 실패한 경우, 일시 중지한 원천, 밀어 넣는 원천을 보지 않는 것, 가져오는 원천이 없을 때, 한 번에 여덟까지만 함께 도는 것, 생성 전체의 한도가 차서 보지 못한 원천이 `unchecked`에 들고 문제가 없으면 `timed_out`인 것, 코드를 고르는 차례, 데이터베이스 연결이나 마이그레이션이 정상이 아닐 때 점검과 칸 `sources`가 그 까닭으로 적히는 것, 원천의 목록을 읽는 일이 한도를 넘기면 이 점검과 칸만 `timed_out`이고 다른 점검은 끝까지 도는 것이다.
- [ ] 서버 시험(테스트 PostgreSQL)이 동기화 기록의 20건과 허용 목록을 본다(명세 "서버 시험과 계약 시험"). 원천의 설정과 제외 패턴의 글, 동기화 기록의 `options`에 표지를 심어 묶음의 글에 표지가 없는지도 본다(명세 "단위 시험"의 비밀 시험 가운데 이 칸의 것).
- [ ] 검사 넷(테스트, 린트·서식, 타입 검사, 경계)이 초록이다.
