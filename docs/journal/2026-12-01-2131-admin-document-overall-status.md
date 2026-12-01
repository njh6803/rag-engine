# admin 08: 문서 응답의 화면 상태와 문서 목록 거르기 · 2026-12-01

`admin 02`와 `03`을 병합한 뒤 `next-session`이 낸 지시문으로 연 세션의 기록이다(Sonnet 5.5 / high). 시작 프롬프트는 `/implement .scratch/admin/issues/08-document-overall-status-and-list-filters.md`이고, 브랜치는 `feature/08-document-overall-status-and-list-filters`, 작업은 같은 이름의 워크트리에서 했다. 나란히 도는 티켓은 `04`, `07`, `09`다.

## 한 것

- 화면이 보일 문서 상태 `OverallStatus`(`waiting`, `ingesting`, `indexed`, `skipped`, `failed`, `deleted`)를 도메인에 더했다. 문서 응답에 `overall_status`와 `overall_error_code`가 실린다.
- 문서 목록에 `overall_status`(여러 번 적기)와 `q`(제목이나 키의 부분 일치, 대소문자 무시)를 더했고 응답에 `total`을 더했다. `total`은 `limit`과 `after`를 보지 않는 전체 수다. 그래서 문서 저장소 포트에 `count_documents`가, 작업 대기열 포트에 `has_running_job`이 생겼다.
- 상태 규칙은 두 곳에 있다. 응답은 파이썬(`app/admin_queries.py`의 `_overall_status`), 목록 거르기는 SQL(`adapters/postgres/overall_status.py`)이다. 목록이 상태로 거르고 수를 세려면 데이터베이스가 문서마다 상태를 가려야 해서 둘로 나뉜다. 두 쪽이 같은 값을 내는지는 `tests/app/test_overall_status.py`의 한 표가 지킨다. 표의 문서마다 문서 조회의 값과, 그 상태로 거른 목록에 드는지를 함께 본다.
- `openapi.json`과 화면의 API 코드를 다시 만들었다.

## 정한 것

- 명세는 `received`이고 색인 작업이 돌고 있지 않으면 `waiting`, 돌고 있으면 `ingesting`이라 적는다. 이 "돌고 있다"를 실행 중(`running`)으로 읽었다. 대기 중(`queued`)까지 돈다고 읽으면 올린 문서가 처음부터 `ingesting`이라 티켓 ①이 말하는 `waiting`, `ingesting`, `indexed` 순서의 변화가 서지 않는다. 명세의 다시 수집 장면이 "곧바로 `waiting`"이라 적는 것도 이 읽기와 맞다(그때 작업은 `queued`다). 티켓 `## Comments`에 적었고 명세 문장은 고치지 않았다.
- 볼 판은 지식베이스마다 현재 판이고 현재 판이 없으면 건설 중인 판이다. 파이썬은 색인 목록에서 지식베이스마다 처음 만난 판을 볼 판으로 삼는다(현재 판이 건설 중인 판보다 앞서는 정렬에 기댄다). SQL은 `has_no_current` 조건으로 같은 것을 고른다.

## 손으로 본 것

- 글 거르기의 이스케이프를 끄는 변이(`autoescape=False`)를 `document_store.py`에 넣고 `tests/adapters/test_document_text_filter.py`를 돌렸다. `test_와일드카드_글자는_글자_그대로_찾는다`가 빨개졌고 되돌렸다.
- 시험 시드의 실수를 한 번 겪었다. 작업 꺼내기(`claim`)가 실행 시각과 ID 순으로 꺼내서(`job_queue.py`를 읽었다) 앞 문서의 대기 작업을 꺼내 상태가 어긋났다. 시드가 꺼낸 작업이 제 문서의 것인지 단언하게 했다.

## 다시 돌린 명령

- `uv run ruff check .`, `uv run ruff format --check .`, `pnpm -C web verify`: 종료 코드 0.
- `uv run python tools/run_checks.py`: 6175개 가운데 셋이 실패했다. 둘은 러너가 도는 중에 내가 필드 설명을 고쳐 `openapi.json`이 서버와 어긋난 것이고(다시 낸 뒤 통과), 하나는 문서 조회 응답의 칸 목록을 고정한 시험이 새 칸 둘을 몰랐던 것이다(`tests/server/test_admin_api.py`를 고쳤다). 셋을 다시 돌려 통과했다.

## 셀프 리뷰(`/code-review origin/dev`, 기준 `6f3c198`)

표준 축과 명세 축을 나란히 돌렸고, 보고를 받은 이 턴에 아래로 옮겼다. 명세 축은 빠진 것과 범위 넘침이 없다고 했고, SQL과 파이썬이 갈라지는 입력을 찾지 못했다. 저장소 밖 임시 탐침으로 무작위 문서 160개(물러난 판과 건설 중인 판이 섞인 지식베이스, 어느 지식베이스에도 들지 않은 그룹 포함)를 만들어 대 봤고 불일치는 0이었다.

**고친 것**

- 실패인데 오류 코드가 비어 있으면 `internal_error`로 낸다. 같은 판정을 하는 `document_outcome.index_failure_code`와 맞췄다. 시험 표에 "오류 코드 없는 문서 실패"를 더했다.
- 시험 표에 "현재 판 실패 건설 중 성공"과 "현재 판 대기 건설 중 성공"을 더했다. 현재 판을 먼저 만난 판으로 고르는 파이썬과 `has_no_current`를 쓰는 SQL이 갈릴 수 있는 칸이다.
- `_seen_indexes`를 `_visible_indexes`로 바꿨다(SQL의 `visible`, 명세의 "볼 판"과 맞춘다).
- `tests/app/test_admin_queries.py`의 도우미에 숨어 있던 `assert page.total == len(page.reports)`를 지웠다. 전체 수는 `tests/app/test_overall_status.py`와 어댑터 시험이 본다.
- 이 일지가 `has_running_job`을 문서 저장소 포트의 것으로 적었던 것을 작업 대기열 포트로 고쳤다. 명세의 인용과 `claim`의 순서를 서술한 문장도 원문대로 고쳤다. 티켓 `## Comments`의 인용도 명세 문장에 맞췄다.

- 첫 커밋 시도에서 변이 표 검사(`check-mutations`)가 막았다. `.scratch/core/probes/admin_queries_mutations.toml`의 "상태 필터가 지운 문서도 그 상태로 낸다"가 가리키던 `document_store.py`의 원문이 조건 묶음으로 바뀌어 사라졌다. 표의 원문을 새 모양에 맞춰 고치고 그 변이를 실제로 돌려 빨강(`1 failed, 6 passed`)을 다시 봤다.

**남긴 것**

- 작업자가 죽어 임대가 끝난 `running` 작업이 있는 `received` 문서는 다른 작업자가 다시 꺼낼 때까지 `ingesting`으로 보인다(`has_running_job`은 임대 만료를 보지 않는다). 사라진 작업자를 알리는 일은 이 티켓의 범위가 아니다.
- 실패한 판이 여럿이면 지식베이스 이름순 첫째의 오류 코드를 낸다. 명세가 이 경우를 정하지 않았다.
- `q`에 NUL 글자(`%00`)가 들면 PostgreSQL이 거절해 500이 날 수 있다. 문서 목록의 `key`와 `group`도 같은 입력에서 같다(이 변경 앞부터 있던 동작). 목록 질의 전체의 입력 검증으로 따로 다룰 일이다.
- "볼 판"과 `overall_status`는 용어집에 없고 명세에만 있다. 용어집에 올릴지는 `domain-modeling`의 몫이라 이 PR에서 더하지 않았다.
- `list_document_reports`에서 새 인자 둘만 기본값이 있고 형제는 모두 필수다. 호출처가 둘뿐이라 그대로 둔다.
- `_query_conditions`가 `self`를 쓰지 않는 정적 메서드다(Nit).

## PR 직전 리뷰(`coderabbit-review`, CLI 축)

CLI는 끝까지 돌았고(`review_completed`, `Seat: not assigned`) 지적은 0건이었다. 파일 열아홉이 모두 보였다. 에이전트가 코드를 읽고 겨냥한 주장 둘 가운데 하나가 전제를 짚었다. `index_versions`에는 "지식베이스마다 건설 중인 판 하나"를 지키는 데이터베이스 제약이 없고 재색인 시작의 앱 검사가 지킨다. 건설 중인 판이 둘이면 파이썬은 처음 만난 판만, SQL은 둘 다 봐서 갈릴 수 있다. 지금의 앱 경로로는 생기지 않아 Minor로 보고 `overall_status.py`의 머리 설명에 전제를 적었다. 제약을 더하는 일은 이 PR 밖이다. 일지 "남긴 것" 다섯은 모두 사실이라고 확인됐고 `q`의 NUL 글자는 실행으로 확인하지 못했다.

**커밋 시도의 흔들림**: 두 번째 커밋 시도의 pre-commit에서 `tests/server/test_admin_pull_source_stuck_calls.py::test_한도를_넘긴_요청이_끝난_뒤_다른_원천을_만드는_요청은_기다리지_않고_지난다`가 `1.0149999998975545 < 1.0`으로 한 번 실패했다(6175개 가운데 하나). 이 변경이 닿는 코드가 아니다. 그 파일 열세 건은 단독으로 모두 통과했다(97.29초). 부하 속 시간 단언이 넘은 사례로 보고 일지에만 적는다(`admin 02`의 일지가 같은 파일의 같은 종류 실패를 적었다). 후속 문서 커밋의 pre-commit에서도 `tests/tools/test_hook_push_behind_main.py::test_dev의_유무를_조회하다_시간을_넘기면_재지_않는다`가 한 번 실패했다(6175개 가운데 하나, 기준 브랜치로 `dev`를 골랐다). 시간 제한을 0.0001초로 줄여 조회가 시간을 넘기게 하는 시험이라 이 변경과 닿지 않는다. 그 파일 여든 건은 단독으로 모두 통과했다(21.26초).

**다시 돌린 명령**: `uv run pytest tests/app/test_overall_status.py tests/app/test_admin_queries.py`(열여덟 건 통과), `uv run ruff format`. 전체 검사는 커밋이 부르는 pre-commit이 갈음한다.
