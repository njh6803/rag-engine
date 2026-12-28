# core 21: 맞추기 작업의 넣기와 겹친 색인 작업의 다시 예약이 작업자를 죽이지 않게 한다 · 2026-12-27

`next-session` 지시문으로 연 세션이다(나란히 여는 2 중 1, 다른 하나는 core 22). 브랜치 `feature/21-reschedule-meets-reconcile-insert`는 `origin/dev`(`0043cd2c`)에서 땄고 워크트리 `.claude/worktrees/21-reschedule-meets-reconcile-insert`에서 했다. 티켓은 `.scratch/core/issues/21-reschedule-meets-reconcile-insert.md`다.

## 구현

- **재현했다.** `tests/adapters/test_reconcile_interleaving.py`에 겹침 시험을 먼저 썼다. 맞추기 작업의 색인 작업 넣기를 커밋 직전에 멈추고 같은 문서의 색인 작업을 다시 예약한다. 고치기 전 코드에서 `uq_jobs_document_id_queued`의 `UniqueViolation`으로 빨갰다. 문서 행 잠금(`FOR NO KEY UPDATE`)은 작업 행 넣기의 외래 키 검사가 문서 행에 거는 `FOR KEY SHARE`를 막지 않아, 다시 예약하는 쪽은 유일 색인까지 가서 상대의 커밋을 기다린다(`adapters/postgres/document_store.py`의 `lock`과 `tables.py`의 `jobs.document_id` 외래 키를 읽었다).
- **고친 것.** 맞추기 작업에만 있던 저장점 처리를 모든 다시 예약으로 넓혔다. `adapters/postgres/job_queue.py`의 `_QUEUED_UNIQUE_INDEXES`에 든 색인의 위반이면 그 쓰기만 되돌리고 `False`다. 부르는 쪽(`app/job_failure.py`)은 바꾸지 않았고, 이 경우도 그 작업을 이번 오류 코드로 `failed`로 끝낸다.
- **고른 까닭.** 티켓이 예로 든 길이고 맞추기 작업의 길과 같다. 문서 행을 `FOR UPDATE`로 올려 잠그는 길은 재색인 시작과의 교착을 부르므로 고르지 않았다(`core/spec.md` 잠금 규칙).
- **문서.** `core/spec.md`의 다시 예약 문장에 커밋 전 넣기와 겹치는 경우를 더하고, `ports.py`의 `reschedule` 독스트링을 두 종류에 맞췄다. `eval-screen` 09 티켓에 평가 작업이 더할 것을 메모했다.
- **변이 표.** `.scratch/core/probes/retries_mutations.toml`의 "다른 대기 작업을 보지 않는다" 변이는 조건만 빼면 이제 빨개지지 않아 색인 이름도 함께 빼게 고쳤고, 색인 작업의 위반을 받지 않는 변이 하나를 더했다. 셀프 리뷰 뒤 조건만 빼는 `green` 변이를 하나 더 두었다. 2026-12-28 커밋 차례에 전용 DB(45221)에서 4, 5, 6번을 돌려 모두 기대대로였다(4번 빨강, 5번 초록 34건, 6번 빨강. 기준선은 34건과 8건 초록).
- **기준을 앞당겼다.** 커밋 전에 `origin/dev`를 `2459d925`까지 받았다. 함께 바뀐 파일은 `ports.py` 하나였고 충돌 없이 얹혔다. 아래의 시험 27건과 린트·타입 결과는 받기 전의 것이다.
- 관련 시험 파일 셋(`test_reconcile_interleaving.py`, `test_job_queue_reschedule.py`, `test_job_queue_reconcile.py`) 27건이 초록이다. `ruff`, `pyright`, `lint-imports`가 초록이다. 전체 pytest는 커밋의 pre-commit에 맡긴다.

## 셀프 리뷰

`/code-review`. 기준 `0043cd2c`(`origin/dev`), 파일 9개(미추적 1개인 이 일지 포함), 커밋 0개. 두 축 모두 pytest는 돌리지 않았다.

**표준 축 보고** (Critical·Major 없음)
1. Minor. `issue-tracker.md` "프로브와 근거": 일지의 외래 키 문장과 티켓 Comments의 원천 단위 작업 문장이 파일 없이 "(코드를 읽었다)"로 끝난다.
2. Minor. 변이 파일 주석 "조건만 빼면 … 빨개지지 않는다"는 돌리기 전에 사실로 적었다.
3. Minor. `core/spec.md`와 `job_queue.py` 주석의 "지식베이스 행도 문서 행도 잠그지 않는다": 작업 행 INSERT의 외래 키 검사가 문서 행에 `FOR KEY SHARE`를 건다.
4. Minor. `eval-screen` 09 메모: 색인 `uq_jobs_evaluation_run_queued`의 열쇠는 (kind, run_id)인데 메모는 `run_id`만 말한다.
5. Nit. `job_queue.py` 주석의 "맞추기 작업을 넣는 요청과": 정리 작업도 넣는다(`app/cleanup.py`).
- 냄새(판단, Nit): `_QUEUED_UNIQUE_INDEXES`에서 문서 색인만 문자열 그대로다. 조건과 위반 잡기가 같은 결과를 낸다.
- 확인한 것: 원천 단위·정리·백업 작업은 두 색인에 걸리지 않고, 평가 작업의 위반은 전처럼 올라간다. 변이 26, 시험 27건, CI 52106824172의 첫 실패와 재실행 성공, PR 273의 `web/` 무변경. 살아 있는 문서에서 거짓이 된 옛 문장은 없다.

**명세 축 보고** (Critical·Major 없음)
- (a) 티켓의 "검사 넷이 초록이다"만 남았다(전체 pytest 대기). (b) 범위 넘침 없음.
- (c) Minor: `eval-screen` 09 메모에 종류가 빠졌다. Nit: `job_queue.py` 주석 "걸릴 수 있는 대기 작업의 유일 색인"의 반례가 `uq_jobs_evaluation_run_queued`다. Nit: `core/spec.md`의 "문서 행도 잠그지 않는다". Nit: 변이 표 주석 "빨개지지 않는다"는 돌리기 전이다. Nit: 대기열 머리는 "좁은 폭에서"인데 3회차는 1280 폭이다.
- (d) 교차에서 결함을 찾지 못했다(맞추기 넣기, `claim`, 재색인, 수집, 삭제, 소진). 소진은 커밋 전 작업을 못 보고 `failed`를 쓸 수 있으나 뒤의 작업이 다시 색인한다(이번 변경이 아니다).

**고친 것** (두 축)
- 명세 축: 09 메모, 명세 문장, 변이 주석은 표준 축의 2~4와 같이 고쳤다. 상수 주석은 "색인 작업과 맞추기 작업을 다시 예약해"로 대상을 좁혔다. 대기열 3회차에 1280 폭이라 원인이 같은지 모른다고 적었다.
- 표준 축 1: 읽은 파일을 적었다. 2: 조건만 빼는 변이를 `expect = "green"`으로 더해 재게 했다(실행은 커밋 슬롯에서). 3: "다시 예약이 잡는 문서 행·지식베이스 행 잠금에 막히지 않는다"로. 4: "같은 종류이면서 `run_id`가 같은"으로. 5: "맞추기 작업을 넣는 쪽(소속을 바꾸는 요청, 정리 작업 등)"으로. 냄새: `_DOCUMENT_UNIQUE_INDEX` 상수를 두었다.

**남긴 것**
- 조건과 위반 잡기의 겹침: 커밋된 대기 작업이 있는 흔한 경우에 예외와 되돌리기를 피하므로 조건을 남긴다.

## CI 시각 시험 흔들림

지시문이 넘긴 것이다. PR 273 병합 뒤 dev CI(실행 52106824172)의 첫 시도에서 visual 잡이 `organisms-parsedcontentpanel--in-frame-1280-light.png` 하나(68260픽셀)로 실패했고, 실패한 잡만 다시 돌려 통과했다(잡 기록을 내려받아 읽었다. 사진은 내려받지 않았다). PR 273은 `web/`을 바꾸지 않았다. 대기열 `story-rejection-same-frame-visual-flake`의 3회차로 그 항목에 더했다.
