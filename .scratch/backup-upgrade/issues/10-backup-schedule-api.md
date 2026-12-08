# 10: 백업 예약 관리 API 일곱

**What to build:** 시스템 관리자가 관리 API로 백업 예약을 이름, 일정(분, 시, 일, 월, 요일 다섯 칸의 cron 표현식), 보관 개수로 만든다. 예약은 여럿 둘 수 있고, 일정과 보관 개수는 고칠 수 있지만 이름은 고칠 수 없다. 예약은 지우지 않고 꺼 둘 수 있고, 다시 켜면 꺼져 있던 동안 지난 때를 건너뛰고 켠 때보다 뒤의 첫 때가 다음 실행 시각이 된다. 예약을 지워도 그 예약이 만든 백업과 실패 기록은 남는다. 예약 목록은 예약마다 다음 실행 시각, 그 예약이 만든 다 된 백업의 수, 마지막 백업의 결과를 보인다. 저장하기 전에 일정을 보내면 다음 실행 세 번과 시간대 이름을 받고, 틀린 일정은 까닭과 함께 거절된다. 이 티켓의 예약은 아직 백업을 만들지 않는다. 때가 된 예약이 백업 작업을 넣는 것과 보관 정리는 11이, 화면은 14가 짓는다(스토리 2, 4, 5, 6, 7, 8, 9, 10, 13, 14, 15, 36).

**Blocked by:** 08 (백업 목록·삭제: 명령과 관리 API)

**Status:** ready-for-agent

- [ ] 경로 일곱을 `/api/v1/admin/` 아래에 더한다(명세 "관리 API"). `list_backup_schedules`(`GET /backup-schedules`), `create_backup_schedule`(`POST /backup-schedules`), `update_backup_schedule`(`PATCH /backup-schedules/{name}`), `enable_backup_schedule`(`POST /backup-schedules/{name}/enable`), `disable_backup_schedule`(`POST /backup-schedules/{name}/disable`), `delete_backup_schedule`(`DELETE /backup-schedules/{name}`), `preview_backup_schedule`(`POST /backup-schedule-previews`)다. 시각은 이미 있는 경로들처럼 모두 UTC로 내고, 빈 값은 JSON의 `null`이며 칸은 응답에 늘 있다.
- [ ] `list_backup_schedules`는 예약마다 `name`, `schedule`, `retention`, `enabled`, `next_run_at`(꺼져 있으면 빈 값), `backup_count`(그 예약이 만든 다 된 백업의 수), `last_backup`(그 예약의 가장 최근 기록의 `started_at`과 `status`. 없으면 빈 값. 기록은 그 예약의 다 된 백업과 실패 기록이고, 만드는 중인 파일과 대기 중인 작업은 들지 않으므로 `status`는 `complete`나 `failed`다)을 낸다. 차례는 이름의 차례이고 쪽을 나누지 않는다. 어느 백업이 어느 예약의 것인지는 이름이 아니라 백업 파일의 머리 정보(`manifest.json`)에 적힌 예약의 ID로 가르고, 머리 정보는 파일의 앞머리만 읽는다(명세 "백업 예약", "백업 폴더에 두는 것"). 그래서 지운 예약과 같은 이름으로 새 예약을 만들어도 옛 예약의 백업을 새 예약의 것으로 세지 않는다.
- [ ] `create_backup_schedule`은 `name`, `schedule`, `retention`, `enabled`(기본 켜짐)를 받아 201을 낸다. 이름이 겹치면 409 `backup_schedule_name_taken`, 일정이 틀리면 422 `invalid_schedule`, 그 밖의 값이 틀리면 422다(명세 "관리 API").
- [ ] 예약의 이름은 정규식 `^[a-z0-9][a-z0-9-]{0,31}$`에 맞아야 하고, 설치 안에서 하나뿐이며, 만든 뒤에는 고칠 수 없다. `now`와 `command`는 정규식이 아니라 값을 보는 검사로 거절한다. 두 낱말을 빼는 앞보기 꼴을 pydantic 모델의 `pattern`에 넣으면 모델을 만들 때 `SchemaError`가 난다(프로브 `.scratch/backup-upgrade/probes/contract-patterns/`, `model_pattern_out.txt` 4행). 지운 예약의 이름은 다시 쓸 수 있다(명세 "백업 예약").
- [ ] 이름 꼴 `^[a-z0-9][a-z0-9-]{0,31}$`을 예약의 경로 인자 `{name}`과 예약을 만드는 본문의 `name`에 `pattern`으로 걸어 계약 파일에 싣는다(명세 "관리 API").
- [ ] 일정은 cron 표현식 다섯 칸이고, 가져오는 원천의 일정과 같은 검사와 같은 오류 코드(`invalid_schedule`)를 쓴다(명세 "백업 예약", ADR 0022). 보관 개수는 1에서 100 사이의 정수이고 기본은 7이다. 예약의 수에는 상한을 두지 않는다.
- [ ] `update_backup_schedule`은 `schedule`과 `retention`만 받는다. `name`을 보내면 422이고, 없는 예약이면 404 `backup_schedule_not_found`다. `enable_backup_schedule`과 `disable_backup_schedule`은 이미 그 상태여도 200이다. `delete_backup_schedule`은 204를 내고 그 예약이 만든 백업과 실패 기록은 건드리지 않는다(명세 "관리 API").
- [ ] 다음 실행 시각은 이미 있는 설정 `RAG_SCHEDULE_TIMEZONE`의 시간대로 셈하고 UTC로 저장한다(명세 "설정", "백업 예약"). 예약을 끄면 다음 실행 시각을 비운다. 다시 켜면 켠 때보다 뒤의 첫 때로 잡고, 꺼져 있던 동안 지난 때는 건너뛴다. 켜진 예약의 일정을 고치면 고친 때보다 뒤의 첫 때로 다시 잡는다. 켜진 채 만든 예약은 만든 때보다 뒤의 첫 때를 다음 실행 시각으로 갖고, 꺼진 채 만든 예약은 다음 실행 시각이 빈 값이다(명세 "백업 예약").
- [ ] `preview_backup_schedule`은 `schedule`을 받아 지금보다 뒤의 실행 시각 셋(UTC)과 시간대 이름을 낸다. 일정이 틀리면 422 `invalid_schedule`이다. 아무것도 저장하지 않는다. 화면과 작업자가 같은 계산과 같은 시간대를 쓰게 하려고 서버가 센다(명세 "관리 API").
- [ ] 관리 API의 오류 코드 둘 `backup_schedule_not_found`(404)와 `backup_schedule_name_taken`(409)을 더한다. 함께 고칠 자리는 이미 있는 코드들이 든 자리 그대로이고, 선례 코드 하나를 따라가며 찾는다(명세 "오류 코드와 로그").
- [ ] 권한 표에 일곱 경로를 `manage_backups`(08이 더한 권한)의 줄로 더한다. 읽기만 하는 `list_backup_schedules`도 같다(명세 "권한").
- [ ] `openapi.json`과 화면의 API 코드를 다시 만들어 커밋하고, 계약 시험의 오퍼레이션 수(`tests/server/test_openapi_contract.py`의 `OPERATION_COUNT`)를 일곱 올린다. 09와 나란히 돌 수 있으니, 병합 직전에 `origin/dev`에 맞춰 수와 계약 파일을 다시 맞춘다.
- [ ] 서버 시험(관리 API를 실제 HTTP와 테스트 데이터베이스로 부르는 자리, 명세 "Testing Decisions". 선례는 `tests/server/test_admin_source_schedule.py`): 일곱 경로의 성공과 오류 코드, 이름 검사(`now`와 `command`, 꼴이 틀린 이름, 겹친 이름, `update`에 보낸 `name`이 각각 422나 409인 것), 일정 `0 2 * * *`로 만든 예약의 `next_run_at`이 그 시간대의 다음 02:00을 UTC로 적은 값인 것, 꺼진 채 만든 예약과 끈 예약이 빈 값이고 다시 켜면 켠 때보다 뒤의 첫 때인 것, 켜진 예약의 일정을 고치면 다시 잡히는 것, 미리 보기가 시각 셋과 시간대 이름을 내고 예약을 만들지 않는 것, 지운 예약의 백업이 폴더에 남는 것을 본다. 옛 예약이 만든 백업 파일(머리 정보에 옛 예약의 ID)을 폴더에 두고 같은 이름으로 새 예약을 만들면 새 예약의 `backup_count`가 0이고 `last_backup`이 빈 값인 것도 본다. `last_backup`은 실패 기록이 다 된 백업보다 나중이면 `failed`이고, 만드는 중인 파일은 세지 않는다.
- [ ] 권한 시험(명세 "Testing Decisions"): 일곱 경로가 시스템 관리자의 쿠키 요청에만 열리고, 관리자의 쿠키 요청과 `admin` 역할과 `reader` 역할의 토큰 요청에 403이다. 권한 표의 전수 시험(`tests/server/test_permission_table.py`)이 더한 줄을 대 본다.
- [ ] 검사 넷(테스트, 린트·서식, 타입 검사, 경계)과 `pnpm -C web verify`가 초록이다. 원칙 II는 `tools/check_type_escapes.py`가 판정한다.
