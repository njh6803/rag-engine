# 10: 검색 지연, 로그인 기록, 작업 대기열 칸

**What to build:** 묶음을 받은 사람이 검색이 언제부터 어느 단계에서 느려졌는지, 최근 30일에 누가 언제 로그인에 실패하고 잠겼는지, 작업자가 뜨지 않아 작업이 쌓이기만 하는지를 묶음만 보고 가른다. 묶음에 사실 칸 셋이 더해진다. `search_latency`는 최근 1시간, 24시간, 7일마다 단계별 건수와 가운데값, 느린 쪽 값, 가장 느린 값, 그리고 최근 7일을 1시간 단위로 나눈 168줄이다. `login_events`는 최근 30일의 로그인 기록 줄(최대 2,000줄)과 넘쳐서 빠진 줄의 수, 일어난 일의 종류마다의 건수다. `job_queue`는 작업의 종류와 상태별 수, 오류 코드별 수, 가장 오래 기다린 작업의 나이, 작업자가 마지막으로 작업을 잡은 시각이다(스토리 63, 64, 65, 67, 68).

**Blocked by:** 06 (마이그레이션 점검과 데이터베이스 읽기의 한도)

**Status:** done

- [x] `search_latency`의 칸은 `windows`와 `hourly`다(명세 "사실 칸"). `windows`는 기간 셋(`1h`, `24h`, `7d`)마다 단계 넷(`total`, `embedding`, `sql`, `rerank`)의 `count`, `p50_ms`, `p95_ms`, `max_ms`다. 줄이 없으면 `count`는 0이고 나머지는 `null`이다. 어떤 단계의 값이 비어 있는 줄은 그 단계의 건수에 들지 않는다. `hourly`는 최근 7일을 UTC의 정시로 끊은 168줄이고 줄마다 `hour`, `count`, `p95_ms`(전체 단계)다. 검색이 없던 시간도 `count` 0으로 적어 늘 168줄이다. 마지막 줄이 지금이 든 시간이라, 7일 전의 그 시각부터 다음 정시까지(길어야 1시간)의 검색은 `hourly`에 들지 않고 `windows`의 `7d`에만 든다. 168줄은 ADR 0032가 정한 수라 늘리지 않는다. 기간은 묶음의 `created_at`을 끝으로 센다.
- [x] 백분위는 데이터베이스가 계산한다. 검색 시간의 줄을 서버로 가져와 세지 않는다(명세 "사실 칸"). 집계는 검색 시간의 저장소에 메서드로 더한다(명세 "층과 의존성").
- [x] `login_events`의 칸은 `since`(30일 전의 시각), `rows`(최근 것부터. 줄마다 `occurred_at`, `kind`, `target_account`, `actor_account`, `remote_address`), `omitted_count`(상한 2,000줄에 걸려 빠진 줄의 수), `counts_by_kind`(30일 전체에서 종류마다의 건수. 빠진 줄도 센다)다(명세 "사실 칸"). 30일 조회는 로그인 기록의 저장소에 메서드로 더한다. 운영자 계정의 비밀번호 해시, 갱신용 번호와 비밀번호 링크의 해시는 싣지 않는다.
- [x] `job_queue`의 칸은 `counts`(종류와 상태의 짝마다 `kind`, `status`, `count`), `error_codes`(마지막 오류 코드마다 `code`, `count`), `oldest_queued_seconds`(대기 상태인 작업 가운데 가장 먼저 넣은 것이 넣어진 뒤 지난 초. 없으면 `null`), `last_started_at`(작업의 시작 시각 가운데 가장 늦은 것. 없으면 `null`)이다. 작업 표에 남은 줄 전체를 센다. 세는 일은 작업 대기열의 포트에 메서드 하나로 더한다. 작업의 옵션, 문서의 ID, 원천의 ID는 싣지 않는다(명세 "사실 칸").
- [x] 세 칸을 읽는 일은 06의 읽기 한도(읽기 하나마다 5초) 아래에서 다른 읽기들과 함께 돈다. 읽지 못하면 값 대신 `{"unavailable": "<까닭>"}`이고 까닭은 `blocked_by_database`, `blocked_by_migration`, `timed_out`, `internal_error` 가운데 하나다. 빈 목록과 0은 "읽었는데 없다"는 뜻으로만 쓴다(명세 "사실 칸").
- [x] 단위 시험(명세 "단위 시험")이 가짜 포트와 작은 한도로 본다. 데이터베이스 연결이나 마이그레이션이 정상이 아닐 때 세 칸이 그 까닭의 `{"unavailable": …}`인 것, 한 칸을 읽는 일이 한도를 넘기면 그 칸만 `timed_out`이고 다른 칸과 점검은 끝까지 읽히는 것이다.
- [x] 서버 시험(테스트 PostgreSQL, 명세 "서버 시험과 계약 시험")이 줄을 넣어 본다. 검색 지연의 백분위와 기간 셋, 단계 값이 빈 줄의 제외, 168줄과 빈 시간의 0, 7일 전의 그 시각부터 첫 줄의 정시 사이에 든 검색이 `windows`의 `7d`에만 드는 것, 로그인 기록의 2,000줄 상한과 빠진 줄의 수와 종류별 건수, 작업 대기열의 집계와 가장 오래 기다린 작업의 나이와 마지막 시작 시각이다. 시각은 가짜 시계로 고정한다.
- [x] 운영자 계정의 비밀번호 해시에 표지를 심어 묶음의 글에 표지가 없는지 본다(명세 "단위 시험"의 비밀 시험 가운데 이 칸의 것).
- [x] 검사 넷(테스트, 린트·서식, 타입 검사, 경계)이 초록이다.

## Comments

구현 중 정한 것과 확인한 것이다.

1. **세 칸을 읽는 포트 `DiagActivityReader`를 새로 두었다**(`domain/ports.py`). 응용 층은 어댑터를 import하지 못하고 로그인 기록과 작업 대기열은 작업 단위 안에서만 읽히므로, 읽기 세 개(`read_search_latency(end)`, `read_login_events(since, limit)`, `read_job_queue(now)`)를 가진 포트 하나를 어댑터 `PostgresDiagActivityReader`(`adapters/postgres/diag_activity_reader.py`)가 맡는다. 엔진은 06의 `PostgresSchemaRevisionReader`처럼 처음 읽을 때 만들고 `dispose()`가 닫는다. 이로써 명세 "층과 의존성"의 새 이음매는 넷이 됐다(06 때 셋). 집계 자체는 명세대로 저장소 메서드(`SearchTimingStore.latency_report`, `OperatorStore.login_events_report`, `JobQueue.queue_report`)이고, 값 형식은 `domain/diag_activity.py`에 있다.
2. **검색 지연은 질의 둘이다.** 기간 셋과 단계 넷의 건수와 백분위와 최댓값은 `FILTER`를 건 집계 하나가 세고(`percentile_cont ... WITHIN GROUP`. 가운데값과 느린 쪽 값은 백분위 배열 하나로 함께 구해 단계마다 정렬을 한 번만 한다. 임시 표에 50만 줄을 넣고 재니 둘을 따로 구할 때 처음 호출이 5.41초로 읽기 한도 5초를 넘었고, 배열로 합친 뒤 세 번 모두 1초 안팎이었다), 168줄은 `date_trunc('hour', searched_at, 'UTC')`로 묶은 질의 하나가 센다. 시간이 없던 줄은 서버가 아니라 어댑터 코드가 `count` 0, `p95_ms` `null`로 채워 늘 168줄이다. `date_trunc`의 상수 인자는 질의 인자로 보내면 선택 목록과 묶는 식을 따로 지을 때 `GroupingError`가 난다(같은 식 객체를 쓰면 통과한다). 글자 그대로(`literal_column`) 쓰면 어느 쪽이든 통과해서 그렇게 쓴다(임시 표로 직접 쟀다). 첫 줄은 끝이 든 정시에서 167시간 전이고, 7일 전의 시각부터 그 정시 사이의 검색은 `windows`의 `7d`에만 든다(서버 시험이 본다).
3. **기간의 경계는 `searched_at >= 끝 - 길이`와 `<= 끝`이다.** 끝은 묶음의 `created_at`이라 끝 뒤에 들어온 검색은 세지 않는다. 로그인 기록의 `since`도 `>=`이고 30일 전의 시각 그대로 묶음에 적는다.
4. **`counts_by_kind`에는 로그인 기록 종류 열넷을 모두 싣고 줄이 없는 종류는 0이다.** 종류를 빼면 "이 설치에는 이 종류가 아예 없다"와 "30일에 없었다"를 가를 수 없다. `omitted_count`는 기간 전체 건수에서 실은 줄 수를 뺀 값이라 상한에 걸린 만큼이다. 줄은 최근 것부터(같은 시각이면 `id`가 큰 것부터) 읽는다. 읽는 칸은 다섯뿐이어서 비밀번호 해시, 갱신용 번호, 비밀번호 링크는 읽지도 않는다.
5. **`oldest_queued_seconds`는 정수 초이고 대기 상태의 가장 이른 `created_at`에서 잰다**(소수점 이하는 버리고 음수는 0). 대기 작업이 없으면 `null`이다. `last_started_at`은 `started_at`의 최댓값이다. `counts`와 `error_codes`는 이름 차례로 낸다.
6. **세 칸은 함께 읽고 읽기마다 한도가 따로 걸린다.** `_run_checks`가 연결 점검과 마이그레이션 점검과 함께 세 읽기 태스크를 만들고, 읽기마다 `_guarded_fact`가 앞 점검의 태스크를 `asyncio.shield`로 기다려 `table_read_block`으로 읽어도 되는지 본 뒤 `read_within_limit`으로 읽는다(06의 규약). 읽지 못하면 그 칸만 `{"unavailable": …}`이다(`blocked_by_database`, `blocked_by_migration`, `timed_out`, `internal_error`). `CheckFailure.name`이 `CheckName | FactName`으로 넓어져 로그에는 칸 이름과 예외의 클래스 이름만 남고 예외의 글은 읽지 않는다. 묶음의 칸 차례는 `checks`, `release` 뒤에 `search_latency`, `login_events`, `job_queue`다.
7. **티켓 12가 채울 것.** `CreateDiagBundleDeps`에 필수 칸 `activity`(`DiagActivityReader`)가 늘었다. 서버는 있는 엔진을 쓰므로 `PostgresDiagActivityReader(lambda: engine)`로 넣고 `dispose`는 부르지 않는다. 나란히 도는 07, 09, 11, 12가 `create_diag_bundle.py`의 `CreateDiagBundleDeps`, `_run_checks`, `render_bundle`, 명령 조립, `test_create_diag_bundle.py`를 같이 고쳐 글자 충돌이 날 수 있다. 나중에 병합하는 쪽이 푼다.
8. **변이 확인.** 새 변이 열여덟(`probes/diag_activity_mutations.toml`. 열다섯을 먼저 쓰고 셀프 리뷰 반영 때 소수점 버림, 음수 0, 실제 2,000줄 상한을 받치는 셋을 더했다)이 모두 기대한 이유로 빨개지는 것을 보았다. 표지가 시험 원문에 든 글이거나 풀어 쓴 단언 줄이면 도구가 막아, 세 시험의 단언에 받은 값이 든 메시지를 달았다. 05의 표(`diag_create_mutations.toml`)는 `render_bundle`의 새 인자를 따라 한 변이의 원문을 고쳤고, 묶음 글이 길어져 pytest가 가운데를 줄이는 바람에 "한글을 u 꼴로 바꾼다" 변이의 표지가 출력에서 사라져 시험의 단언에 메시지를 달고 표지를 바꿨다. 스무 개 모두 기대대로다.
9. **읽는 한계 셋.** 로그인 기록은 `since`만 걸고 끝(`<= created_at`)은 걸지 않는다. 묶음의 `created_at`과 읽는 시각 사이(몇 초)에 생긴 줄도 든다(검색 지연은 `<= end`로 끊는다). 끝 시각 인자를 포트에 더하면 티켓 12의 조립이 같이 바뀌어 지금은 두었다. 또 `login_events(occurred_at)`에는 색인도 보관 기간도 없어, 틀린 로그인이 쏟아져 표가 수백만 줄이 된 설치에서는 두 질의가 5초 한도를 넘겨 그 칸이 `timed_out`이 될 수 있다(큰 표에서 재지는 않았다. 후속 후보다). 나머지 둘은 이렇다. `omitted_count`는 줄 질의와 건수 질의를 따로 실행해 그 사이에 줄이 들거나 지워지면 어긋날 수 있어 음수만 0으로 막았다(한 스냅샷으로 읽게 하지는 않았다. 진단용이라 몇 줄의 어긋남은 허용한다). 읽는 기간의 끝은 묶음의 `created_at`인데, 파일 이름이 겹쳐 05의 규칙대로 시각이 몇 초 늦춰지면 파일에 적힌 `created_at`은 늦춘 값이고 기간의 끝은 원래 값이라 몇 초 어긋난다(점검들도 같은 원래 시각을 쓴다).
10. **헌법, 용어집, 업그레이드 원고는 건드리지 않았다.** 새 관리 명령도 새 설정도 마이그레이션도 없다. 168줄은 ADR 0032가 정한 수 그대로다.
