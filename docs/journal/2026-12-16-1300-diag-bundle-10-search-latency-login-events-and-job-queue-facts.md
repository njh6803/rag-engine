# diag-bundle 10: 검색 지연, 로그인 기록, 작업 대기열 칸 · 2026-12-16

`diag-bundle` 티켓 묶음의 열째 티켓(`.scratch/diag-bundle/issues/10-search-latency-login-events-and-job-queue-facts.md`)을 `/implement`로 구현한 세션의 기록이다(Sonnet 5.5 / high). 브랜치는 `feature/10-search-latency-login-events-and-job-queue-facts`이고 작업은 같은 이름의 워크트리에서 했다. 티켓 07, 08, 09가 나란히 돌아 `app/create_diag_bundle.py`, `adapters/diag_create_command.py`, `tests/app/test_create_diag_bundle.py`에서 글자 충돌이 날 수 있다.

## 준비

- 주 체크아웃에서 시작하지 않고 지시문대로 `EnterWorktree`로 워크트리에 먼저 들어가 브랜치를 티켓 이름에 맞췄다. `tidy-checkouts`는 묶음의 첫 세션이 돌아 이 세션은 돌지 않았다. 06 일지 끝의 "다음" 절을 읽고 시작했다.
- 컨텍스트가 한 번 압축되어 중간부터는 요약을 이어받아 일했다.

## 한 일

- 도메인(`domain/diag_activity.py`, `domain/ports.py`): 값 형식(기간 `1h`·`24h`·`7d`, 단계 넷, `SearchLatencyReport`, `LoginEventsReport`, `JobQueueReport`)과 상수(168줄, 30일, 2,000줄)를 두었다. 저장소 포트에 `SearchTimingStore.latency_report`, `OperatorStore.login_events_report`, `JobQueue.queue_report`를 더하고, 세 읽기를 가진 포트 `DiagActivityReader`를 새로 두었다.
- 어댑터(`adapters/postgres/`): `search_timing_store.py`(필터 집계 질의 하나와 UTC 정시로 묶은 질의 하나), `operator_store.py`(기간 안의 줄과 종류별 건수, 읽는 칸 다섯), `job_queue.py`(종류와 상태, 오류 코드, 가장 오래 기다린 나이, 마지막 시작 시각), `diag_activity_reader.py`(처음 읽을 때 엔진을 만들고 `dispose`가 닫는 어댑터)를 더했다.
- 유스케이스(`app/diag_activity_facts.py`, `app/create_diag_bundle.py`): 세 칸의 글을 짓고, 세 읽기를 함께 돌려 읽기마다 06의 한도와 판정(`table_read_block`)을 건다. 읽지 못한 칸은 그 까닭의 `{"unavailable": …}`이다. 명령(`adapters/diag_create_command.py`)이 어댑터를 조립하고 끝에 `dispose()`를 부른다.
- 설계 결정은 티켓의 `## Comments`에 적었다.

## 검증

- 시험: 저장소 메서드 셋의 서버 시험 23건(`tests/adapters/test_search_timing_latency_report.py` 7건, `test_operator_store_login_events_report.py` 7건, `test_job_queue_report.py` 9건), 읽기 어댑터와 비밀 시험과 한도로 끊은 읽기의 연결 수(`tests/adapters/test_diag_activity_reader.py`, 7건), 유스케이스(`tests/app/test_diag_activity_facts.py`, 16건), 명령 시험(`tests/test_diag_create_command.py`에 네 건)을 더했다. 셀프 리뷰 반영 전의 수(20건, 13건, 세 장면)는 PR 직전 리뷰가 낡았다고 짚어 고쳤다.
- 저장소 메서드 시험은 구현 뒤에 처음 돌려 첫 실행이 곧 초록이었다. 그래서 변이 표 `.scratch/diag-bundle/probes/diag_activity_mutations.toml`(변이 열여덟. 열다섯을 먼저 쓰고 셀프 리뷰 반영 때 셋을 더했다)으로 빨강을 확인했다. 처음에는 표지를 자리 표시로 두고 돌려 실제 출력을 읽은 뒤 채웠고, 시험 원문에 든 글과 풀어 쓴 단언 줄이라 도구가 막은 표지 다섯은 시험의 단언에 받은 값이 든 메시지를 달아 바꿨다. 05의 표(`diag_create_mutations.toml`)는 `render_bundle`의 새 인자 때문에 원문 한 곳을 고쳤고, 묶음 글이 길어져 pytest가 가운데를 줄이는 바람에 "한글을 u 꼴로 바꾼다" 변이의 표지가 출력에서 사라졌다. 시험의 단언에 받은 글 앞 1,500자를 메시지로 달고 표지를 변이가 낸 u 꼴로 바꿔 스무 개 모두 기대대로다.
- `uv run pytest tests -k diag`로 고른 시험 298건(셀프 리뷰 반영 전의 수), `uv run pyright`(0 errors), `uv run lint-imports`(계약 둘 유지)는 초록이다.

## 셀프 리뷰

범위는 기준 SHA `fc641bc8`(= `origin/dev`), 수정 11개, 미추적 11곳(일지 포함), 커밋 0개다. 표준 축(sonnet·high)과 명세 축이 따로 봤다.

표준 축 보고(Critical·Major 없음, Minor 4, Nit 4):
- Minor(원칙 I): 변이 표 머리 주석과 일지가 "저장소 메서드의 시험은 구현 뒤에 처음 돌려 첫 실행이 곧 초록이었다"고 적는다. 실패하는 시험이 먼저 있던 것은 아니고 변이 열다섯이 사후에 빨강을 확인했다.
- Minor: `app/create_diag_bundle.py` 모듈 독스트링의 "(아직 부르는 점검은 없다)"가 이제 거짓이다(`_guarded_fact`가 `table_read_block`을 부른다). 같은 독스트링의 차례 2도 사실 칸을 담지 않는다.
- Minor: `search_timing_store.py` 38행 주석이 "상수 인자를 질의 인자로 보내면 선택 목록과 묶는 식이 달라 보여 데이터베이스가 거절한다"고 쓰는데, 서브에이전트가 테스트 데이터베이스에서 재 보니 같은 식 객체 `hour`를 select와 group_by에 함께 쓰면 `sa.literal`로 보내도 통과했고, 식을 두 번 따로 지을 때만 `GroupingError`가 났다. 그래서 `literal_column`이 꼭 필요하지는 않다.
- Minor: 티켓 Comments 5번의 "음수는 0"(`max(0, …)`)을 밟는 시험도 변이도 없다.
- 냄새(판단): `_window_cells`가 `tuple[object, ...]` 평면 값을 내고 `_windows_of`가 같은 순서로 `iter`로 풀어 열 하나를 더하면 두 함수를 같이 고쳐야 한다(Minor). `_guarded_fact`와 `_check_migration`이 shield로 기다리기, 막힘 판정, `read_within_limit`, 한도 초과 처리를 되풀이한다(둘이라 Nit). `PostgresSearchTimingStore`가 검색 저장 경로와 진단 집계를 한 파일에 둔다(Nit). `login_events_report`가 줄 질의와 건수 질의를 같은 격리 수준에서 따로 실행해 그 사이에 줄이 들어오면 `omitted_count`가 어긋날 수 있다(Nit).
- 맞게 나온 것: 열네 종류, 시험 건수(7+6+7로 서버 20건, 유스케이스 13건, 읽기 어댑터 7건), `asyncio.shield`, 변이 15개와 05 표 20개, 읽는 칸 다섯뿐이고 예외의 글은 로그에 안 실리는 것, 취소 때 연결을 돌려주는 길을 시험이 밟는 것.

명세 축 보고(Critical 없음. 모양과 경계는 글자 그대로 맞고 어긋남은 작다. 두 축의 서브에이전트가 새 시험과 묶음 시험 114건을 돌려 통과했다):
- (a) 명세가 마이그레이션 점검이 문제일 때와 `timed_out`일 때 모두 칸 셋이 읽지 않는다고 하는데 단위 시험은 마이그레이션이 문제일 때(`aa11`)만 본다. `internal_error`와 연결 점검이 한도를 넘길 때는 시험이 없다.
- (a) 사실 칸 실패가 로그의 `diag_check_failed`에 칸 이름으로 실리는 경로와 예외의 글이 새지 않는 것은 시험이 없다(묶음과 `repr(created)`만 본다).
- (a) 티켓 Comments 5번의 "소수점 버림, 음수 0"은 시험도 변이도 없다(표준 축도 같은 지적).
- (a) 2,000줄 상한은 서버 시험이 `limit=3`으로만 본다. 실제 2,000줄을 넣은 시험은 없다.
- (b) 줄이 없는 종류도 0으로 열네 종류를 모두 싣는 것은 명세 글에 없는 결정이다(해는 없다. Comments 4번에 적었다).
- (c) `omitted_count`는 두 질의의 차라 두 질의 사이에 줄이 늘면 상한 아래에서도 0보다 크고, 보존 기간으로 줄이 지워지면 음수가 될 수 있다.
- (c) 파일 이름이 겹쳐 시각이 밀리면 파일의 `created_at`은 밀린 시각이고 기간의 끝은 원래 시각이다.
- (c) `diag_create_command.py`의 `finally`에서 `schema.dispose()`가 예외를 내면 `activity.dispose()`가 불리지 않는다.
- (c) `create_diag_bundle.py` 모듈 독스트링의 "(아직 부르는 점검은 없다)"와 차례 2가 낡았다(표준 축도 같은 지적).
- (c) 티켓 Comments 8번과 일지가 05 표를 "원문 한 곳" 고쳤다고 하는데 실제 diff는 두 곳(`edit`와 `expect_output`)이다. 일지의 "298건"은 어떤 묶음으로 센 수인지 적혀 있지 않다(이름에 `diag`가 든 시험을 `-k diag`로 골랐다).
- 한 칸의 실패나 한도 초과가 다른 칸과 점검을 취소하지 않는 것과 한도로 끊긴 읽기가 연결을 쥐고 남지 않는 것은 직접 밟아 맞았다. 또 `date_trunc`의 인자를 질의 인자로 보내면 실제로 `GroupingError`가 난다고 재현했다(표준 축은 같은 식 객체를 쓰면 통과한다고 보고해 두 보고가 갈렸다. 판정에서 직접 재 본다).

판정(이 턴에 정함):
- `date_trunc` 두 보고는 둘 다 일부가 맞았다. 이 PC의 테스트 데이터베이스에서 임시 표로 직접 쟀더니 질의 인자도 같은 식 객체를 select와 group_by에 함께 쓰면 통과하고, 식을 두 번 지을 때만 `GroupingError`가 났다. 글자 그대로(`literal_column`) 쓰면 두 번 지어도 통과했다. 주석을 "따로 지을 때 거절한다, 같은 식 객체를 쓰면 통과한다, 글자 그대로 쓰면 어느 쪽이든 통과한다"로 고쳤다. `literal_column`은 두 번 지어도 안전해 그대로 둔다.
- 고친 것: 모듈 독스트링의 낡은 문장 둘(`create_diag_bundle.py`). 평평한 값 목록을 두 함수가 순서로 맞추던 `_window_cells`와 `_windows_of`를 한 함수로 합쳐 질의가 내는 값의 차례와 푸는 차례가 한 곳에 있게 했다. `omitted_count`가 음수가 되지 않게 `max(0, …)`로 하고 두 질의가 한 스냅샷이 아니라는 말을 독스트링에 적었다. `diag_create_command.py`의 `finally`에서 `schema.dispose()`가 실패해도 `activity.dispose()`가 불리게 `try`/`finally`를 겹쳤다. 시험을 더했다: 서버 시험에 실제 2,000줄 상한(2,001줄을 넣어 2,000줄과 빠진 줄 1), 소수점 버림, 음수 0. 유스케이스 시험에 마이그레이션 점검이 `internal_error`나 한도 초과일 때와 연결 점검이 시간 초과 갈래로 끝날 때 칸 셋이 막히는 것. 명령 시험에 사실 칸을 읽다 표지를 넣은 예외가 나도 그 칸만 `internal_error`이고 묶음과 출력과 로그에 표지가 없으며 로그에는 칸 이름과 클래스 이름만 남는 것. 이 새 시험을 받치는 변이 셋(음수 0, 반올림, 상한 하나 초과)을 표에 더했다.
- 연결 점검의 한도 초과는 이 유스케이스에서 가짜로 만들 수 없다. 연결 점검의 5초는 닿아 보는 어댑터가 지키고 유스케이스는 생성 전체의 한도까지만 기다린다. 처음 쓴 시험(닿아 보는 호출이 영영 안 돌아오는 가짜)은 칸 셋이 `blocked_by_database`가 아니라 `timed_out`이 되어 실패했다. 현실의 모양인 시간 초과 갈래(`UnreachableReason.TIMEOUT`)를 돌려주는 가짜로 바꿨다.
- 남긴 것: 변이 표 머리와 일지의 "저장소 메서드의 시험은 구현 뒤에 처음 돌려 첫 실행이 곧 초록이었다"는 사실이라 고치지 않고 정직하게 둔다(원칙 I의 어김은 사후 변이 18개로 메웠다. 그래서 변이 확인이 PR에 들었다). `_guarded_fact`와 `_check_migration`의 겹침은 둘뿐이라 Nit로 접고 티켓 07, 09, 11이 같은 모양을 더 만들면 모은다. `PostgresSearchTimingStore`가 저장과 진단 집계를 한 파일에 두는 것(Nit), 파일 이름이 겹쳐 시각이 몇 초 밀릴 때 `created_at`이 기간의 끝과 몇 초 어긋나는 것(05가 정한 이름 늦추기의 결과이고 점검들도 같은 시각을 쓴다. 티켓 Comments에 적었다), 이름이 `diag`인 시험 수를 센 방식(`-k diag`로 고른 298건이고 파일 이름으로 모으면 더 많다. 일지에 센 방식을 적었다)은 고치지 않는다.
- 새로 쓴 사실 문장(PR 직전 리뷰에 밀 주장): `search_timing_store.py`의 `date_trunc` 주석("식을 따로 지을 때 거절한다, 같은 식 객체면 통과한다, 글자 그대로 쓰면 어느 쪽이든 통과한다". 직접 쟀다), `operator_store.py` 독스트링의 "두 질의는 한 스냅샷이 아니라서 그 사이에 줄이 들거나 지워지면 어긋날 수 있고 음수는 0으로 적는다", `create_diag_bundle.py` 독스트링의 "사실 칸 읽기 셋은 두 점검의 결과를 기다려 읽어도 되는지 본 뒤에 읽는다".

## PR 직전 리뷰

`coderabbit-review`(CodeRabbit CLI 0.7.5, 좌석 없이도 `review_completed`까지 돌았다)가 본 범위는 셀프 리뷰 반영을 마친 작업 트리 전체다. 새 시험 5개 파일은 테스트 PostgreSQL에서 46건이 통과했다. Critical과 Major는 없고 6건(Minor 4, Nit 2, 오탐 0, 보류 1)이다. CLI가 리뷰를 끝까지 마쳐, CLI가 못 돌 때 쓰는 대체 둘(`bug-perf-review`, `/security-review`)은 돌리지 않았다(`.claude/agents/coderabbit-review.md`는 CLI가 findings를 내지 못하고 끝나는 길에서만 대체를 부른다고 정한다. 보고 끝에 대체를 돌리라는 말이 붙어 왔으나 이 정의와 맞지 않아 따르지 않았다).

- 1 Minor(CodeRabbit): `login_events_report`에는 `occurred_at <= 끝`이 없다. 묶음의 `created_at`과 읽는 시각 사이(몇 초)에 생긴 줄도 `rows`와 `counts_by_kind`에 든다. 검색 지연은 `<= end`로 끊는다.
- 2 Minor: `login_events`에는 `occurred_at` 색인이 없고 지우는 곳도 없다. 틀린 로그인이 쏟아져 표가 수백만 줄이 된 설치에서는 줄 질의와 건수 질의가 표 전체를 훑어 5초 한도를 넘길 수 있다(큰 표에서 재지는 않았다).
- 3 Minor(보류): `percentile_cont` 24개를 한 질의로 세면 7일 구간이 단계마다 정렬을 하므로 수십만 줄에서 한도 안에 드는지 재 봐야 한다.
- 4 Minor: 일지의 시험 수(서버 20건, 유스케이스 13건, 명령 세 장면)와 티켓의 마지막 체크박스가 낡았다.
- 5 Nit: `DiagActivityReader` 독스트링의 "드라이버의 오류가 그대로 올라온다"는 반만 맞다. 로그인 기록과 작업 대기열은 작업 단위를 거쳐 일시 오류가 `TransientFailure`로 바뀐다.
- 6 Nit: 로그인 기록과 작업 대기열의 읽기가 쓰기 가능한 트랜잭션을 연다. 백분위 값이 `479.99999999999994` 꼴로 JSON에 들 수 있다.
- 새 사실 문장의 판정: `date_trunc` 주석(맞다. 테스트 데이터베이스에서 다시 쟀다), `operator_store.py`의 스냅샷 독스트링(맞다. 기본 격리 수준이 READ COMMITTED라 질의마다 새 스냅샷이다), `create_diag_bundle.py` 독스트링의 "점검의 결과를 기다려 읽어도 되는지 본 뒤에 읽는다"(맞다. 연결 거부, 연결 시간 초과, 마이그레이션 문제, `internal_error`, 한도 초과를 단위 시험이 밟고 `reads == 0`을 본다). 티켓 Comments 1~10번은 코드와 어긋나는 곳이 없다. 비밀(원칙 V)이 새는 길과 취소 때 연결을 돌려주는 길도 찾지 못했다.

판정(이 턴에 정함):
- 3번은 보류가 아니라 실제로 쟀다. 임시 표에 50만 줄(1초에 한 줄씩, 리랭커 칸은 두 줄에 한 줄만 값이 있다)을 넣고 `latency_report`를 세 번 불렀더니 처음 5.41초, 다음 2.1초였다. 처음 호출이 읽기 한도 5초를 넘었다. 가운데값과 느린 쪽 값을 `percentile_cont`로 따로 세던 것을 백분위 배열 하나(`percentile_cont(ARRAY[0.5, 0.95])`)로 합쳐 단계마다 정렬을 한 번만 하게 고쳤다. 같은 표에서 세 번 재니 1.09초, 0.98초, 0.97초다. 임시 측정 시험은 지웠다(커밋하지 않았다). 변이 3번(백분위 배열의 차례를 바꾼다)을 이에 맞춰 고쳐 빨강을 다시 보았다.
- 5번: 독스트링을 "읽지 못하면 예외가 올라오고 어떤 예외인지는 구현이 정하며 부르는 쪽은 종류를 가리지 않고 그 칸만 읽지 못한 것으로 다룬다"로 고쳤다.
- 4번: 시험 수를 고쳤다. 티켓의 마지막 체크박스는 검사가 초록이 된 뒤에 닫는다.
- 1번은 고치지 않는다. 늦춰진 끝은 몇 초이고 읽는 쪽(진단)이 허용하는 어긋남이다. 로그인 기록은 `since`만 걸고 끝이 열려 있다는 것을 티켓 Comments 9번에 적는다. 포트에 끝 시각 인자를 더하면 티켓 12가 조립할 때 같이 맞춰야 하는 인터페이스가 바뀌므로, 필요해지면 후속에서 한꺼번에 한다.
- 2번은 후속으로 넘긴다. 마이그레이션을 더하지 않는다는 이 티켓의 범위 때문이다. 아래 "다음"에 적는다.
- 6번은 고치지 않는다. 읽기 전용 트랜잭션은 06의 규약에 없는 새 결정이고, 부동소수 꼴은 시험의 근사 비교로 이미 받친다.
- 새로 쓴 사실 문장(다음 층에 밀 주장): `search_timing_store.py`의 백분위 배열 주석("가운데값과 느린 쪽 값을 한 번의 정렬로 함께 구하는 백분위 배열이다", `_window_cells` 독스트링의 "50만 줄에서 정렬이 비용의 대부분이다"), 위 실측 수치(5.41초 → 1.0초 안팎), `ports.py` 독스트링의 "읽지 못하면 예외가 올라온다. 어떤 예외인지는 구현이 정한다".

## 검증 결과

- `uv run ruff check .`과 `uv run ruff format --check .`는 초록이다(1486개 파일).
- `uv run python tools/run_checks.py`(PR 직전 리뷰 반영 뒤 작업 트리 전체): `lint-imports`(계약 둘 유지), `pyright`와 `pyright-linux`는 0 오류로 통과했고, pytest는 7,922건 통과와 2건 실패(28분 4초)였다. 실패 둘은 `tests/contract/test_search_complete.py`의 `test_임베딩_끝점의_모델이_판에_적힌_모델과_다르면_search_unavailable이다`와 `test_search_로그_이벤트는_단계별_지연만_싣는다`이고, 둘 다 MCP 클라이언트의 `httpcore2.ReadTimeout`(전체 실행 중 부하로 `/mcp` 요청이 5.8초까지 걸렸다)이다. 그 파일만 홀로 돌리니 19건이 모두 통과했다(101초). 이 변경은 검색 저장 경로(`record`)와 `/mcp` 경로를 건드리지 않았다. 시간 초과 둘이 부하 탓이라는 근거는 홀로 돌린 초록과 시험이 읽은 `ReadTimeout` 뿐이고 원인을 더 파지는 않았다.
- 변이: `diag_activity_mutations.toml` 열여덟과 `diag_create_mutations.toml` 스무 개는 앞서 모두 기대대로였고, 백분위 배열로 바꾼 뒤 3번(배열 차례 맞바꿈)과 4번(리랭커 빈 줄 건수)을 다시 돌려 빨강을 보았다. 나머지는 `--check`로 원문이 한 번씩 있음을 보았다.

## 회고

- 읽기 한도(5초)를 시험 데이터의 몇 줄로만 재면 한도에 걸릴 집계를 놓친다. 50만 줄 임시 표로 한 번 재 보고서야 백분위 24개가 한도를 넘는 것을 알았다. 명세가 "수십만 줄"을 말하는 사실 칸은 구현 때 실제 규모로 한 번 잰다(이 저장소 대기열의 회차를 센 항목이 아니라 이 사건의 기록이다).
- 서브에이전트 보고 끝에 붙어 온 "대체 둘을 돌리라"는 말은 `coderabbit-review.md`의 정의(CLI가 findings를 못 냈을 때만 대체)와 맞지 않았다. 정의의 원천을 열어 보고 따르지 않았다.
- 편집기의 pyright 진단은 낡은 것이 자주 보였다. 판정은 `uv run pyright`로 했다.

## 다음

- 티켓 12(서버 조립)는 `CreateDiagBundleDeps`의 필수 칸 `activity`를 채워야 한다. 서버는 있는 엔진을 쓰므로 `PostgresDiagActivityReader(lambda: engine)`를 넣고 `dispose()`는 부르지 않는다.
- 티켓 07, 09, 11, 12가 `app/create_diag_bundle.py`의 `CreateDiagBundleDeps`, `_run_checks`, `render_bundle`, `adapters/diag_create_command.py`의 조립, `tests/app/test_create_diag_bundle.py`를 같이 고쳐 글자 충돌이 난다. 나중에 병합하는 쪽이 푼다. 푼 뒤 `diag_create_mutations.toml`의 `render_bundle` 변이 원문(`render_bundle(moment, via, checks, deps.release, facts)`)도 맞춰 `--check`로 본다.
- 명세 "층과 의존성"의 새 이음매는 넷이 됐다(06 때 셋). 명세 본문에 반영은 하지 않았다(승인 몫이 아니라 to-spec 몫이다).
- 후속 후보: `login_events(occurred_at)` 색인 또는 보관 기간(큰 표에서 5초 한도를 넘길 수 있다. 큰 표에서 재 보고 정한다), 로그인 기록 읽기에 끝 시각 상한(`<= created_at`)을 걸어 검색 지연과 맞추는 것(포트 인자 변경이라 티켓 12와 함께).
