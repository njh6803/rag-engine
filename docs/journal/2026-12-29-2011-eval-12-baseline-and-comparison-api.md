# 2026-12-29 eval-screen 12: 실행 하나를 기준으로 정하고 두 실행을 견준다

## 구현하며 정한 것

- 짝의 목록은 쪽을 나누지 않고 모두 낸다. 그림 `eval`에 "더 보기" 단추가 없고, 명세의 쪽 나눔 문장("목록의 쪽 나누기는 지금의 관리 API와 같다")이 든 예는 질의 목록과 실행 목록이다.
- 최소 점수로 거른 참고 단계의 오르내림은 실행 하나의 응답에만 있다. 다시 계산하려면 조각의 줄까지 읽어야 해서, 실행 목록과 짝의 응답에는 싣지 않았다.
- 실행 하나의 응답에 `evaluation_set_changed`를 더했다. 티켓 14의 "세트의 상태"가 쓴다.
- 기준인지(`is_baseline`)는 응답에 싣고, 기준으로 정한 때(`baseline_set_at`)는 저장만 한다. 그 값을 읽는 것은 둘째 묶음의 떨어짐 판정이다.
- 기준과 견준 지표를 두 곳에서 다시 계산하므로, 작업자가 지표를 만드는 코드를 `app/evaluation_scoring.py`로 옮겨 함께 쓴다.
- 비교에서 한쪽만 잰 단계를 물으면 422 `validation_error`이고, 오류의 자리는 쿼리의 `stage`다.
- 지표 요약의 꼬리표 묶음에 "꼬리표 없음"이 없는 것은 티켓 14의 Comments에 넘겼다.

## 시험

- 새 시험 파일은 `tests/app/test_evaluation_baseline.py`, `test_evaluation_comparison.py`, `test_evaluation_pairs.py`, `tests/server/test_admin_evaluation_pairs.py`다.
- 앱 시험은 구현 전에 실패를 봤다(모듈이 없어 실패). 서버 시험은 구현 뒤에 썼다. 그래서 `.scratch/eval-screen/probes/baseline_and_comparison_mutations.toml`의 변이 12개가 모두 시험을 실패시키는 것을 `tools/mutate.py`로 봤다.
- 목록을 읽는 시간은 `.scratch/eval-screen/probes/pair-list-time/`이 잰다. 값과 사용자의 답은 아래 "목록을 읽는 시간"에 적는다.

## 셀프 리뷰

### 표준 축 보고 (요지)

1. Major: `uv run python tools/check_instructions.py`가 1로 끝난다. `bool | None` 세 곳(`evaluation_run_store.py`의 `list_latest_completed`, `ports.py`의 같은 인자, `evaluation_runs.py`의 `_set_changed` 반환).
2. Minor: 키워드 전용 플래그(`with_min_score`, `filtered`)도 쪼개야 한다.
3. Minor: 프로브 README에 `pair-list-time`과 변이 표의 줄이 없다.
4. Minor: 비교의 `stage` 설명이 "둘 다 잰 가장 뒤의 단계"인데 참고 단계가 있으면 기본값은 `rerank`다.
5. Nit: `EvaluationPairResponse`의 "실행이 없는 짝은 모두 비어 있다"는 ID 두 칸이 차 있어 틀리다.
6. Nit: `evaluation_scoring.py`의 "참고 단계는 저장하지 않으므로"가 넓다(지표 요약에는 저장된다).
7. Minor(냄새): 마지막 단계를 고르는 지식이 `admin_evaluation_pair_models.py`에 따로 있다.
8. Nit(냄새): `_key`와 `_pair` 중복, "찾을 수 없다" 문구 중복, 짝 열쇠의 타입, 라우터의 단계 `Literal`, `completed_run`의 자리.

### 명세 축 보고 (요지)

Critical 0, Major 0, Minor 3, Nit 2다. 범위 밖의 동작은 없다고 보고했다.

1. Minor: `stage=min_score` 비교가 성공하는 길과 한쪽만 낸 길을 밟는 시험이 없다.
2. Minor: 지식베이스가 다르면 "색인 버전 1 → 1" 줄이 나온다(재현했다고 보고). 명세는 다른 것만 줄로 보인다.
3. Minor: 참고 단계의 차이를 읽는 도중 그 실행이 삭제되면 조각의 줄이 비어 0점으로 센다(재현했다고 보고). 저장은 되지 않고 다시 읽으면 사라진다.
4. Nit: 프로브가 넣는 지표 요약에 문체와 꼬리표 묶음이 비어 실제 요약보다 작다.
5. Nit: `evaluation_scoring.py`의 "참고 단계는 저장하지 않으므로"가 넓다(표준 축 6과 같다).

### 고친 것

- 표준 1: `rerank: bool | None`을 열거 `RerankScope`로 바꾸고, `_set_changed`는 `bool`을 내는 `_differs_from_set`으로 바꿨다.
- 표준 2: `with_min_score`를 없애고 목록용 `baseline_comparisons`와 실행 하나용 `baseline_comparison`으로 갈랐다. `filtered`는 `_stored_queries`와 `_filtered_queries`로 갈랐다.
- 표준 3: 프로브 README에 두 줄을 더했다.
- 표준 4: `stage` 설명과 `compare_evaluations`의 독스트링을 "참고 단계를 뺀 가장 뒤의 것"으로 고쳤고, 시험이 그 갈래를 본다.
- 표준 5, 6(명세 5): 두 문장을 좁혀 고쳤다.
- 표준 7과 8의 일부: 마지막 단계를 `last_stage` 하나로 고르고, `pair_of`와 "찾을 수 없다" 문구를 함께 쓴다.
- 명세 1: 참고 단계를 둘 다 낸 비교와 한쪽만 낸 비교를 시험에 더했다.
- 명세 2: 색인 버전은 보이는 번호가 다를 때만 줄로 낸다(지식베이스가 같으면 UUID도 본다). 지식베이스가 다르고 번호가 같으면 "같은 조건"에 색인 버전이 든다. 이 판단은 PR 본문에 적는다.
- 명세 3: 조각의 줄을 읽은 뒤에 실행이 남아 있는지 다시 본다. 고치기 전에 시험이 실패하는 것을 봤다(적중률@5의 차이가 +1.0이었다).
- 명세 4: 프로브의 머리 주석에 넣는 요약이 실제보다 작다고 적었다.

### 남긴 것

- 표준 8의 나머지(짝 열쇠의 이름 붙은 타입, 라우터의 단계 `Literal`, `completed_run`의 자리): 냄새 지적이고 동작이 바뀌지 않는다. `Literal`은 계약 파일에 값 목록을 싣기 위한 것이다.

### 다시 돌린 것

- `ruff check`, `ruff format`, `pyright`, `lint-imports`, `tools/check_instructions.py`, `tools/check_type_escapes.py`가 통과했다.
- 평가, 계약, 권한 시험 203건이 통과했다(변이 표를 고치기 전).
- 변이 14개가 모두 기대대로다.

## PR 직전 리뷰

CodeRabbit CLI가 이 클라우드 환경에 없어 내장 `/security-review`와 `bug-perf-review`를 대신 돌렸다.

### 보안

발견 없음. 새 경로 넷의 권한 표와 guard, 쿠키 요청의 요청 출처 검사, 새 SQL의 바인드 파라미터, 응답에 조각의 글이 없는 것, 새 로그가 없는 것을 코드로 확인했다고 보고했다.

### 버그·성능 (`bug-perf-review`)

요지: Major 2건, 오탐 3건이다. 재어서 낸 값은 리뷰어의 것이고 전체 검사가 같은 기계에서 돌던 중에 쟀다.

1. `list_latest_completed`가 짝마다 한 건을 내면서 그 짝의 끝난 실행 전부의 질의 수를 셌다(실행 60건에서 114ms).
2. 기준 실행이 있는 목록을 읽는 동안 이벤트 루프가 최대 822ms 멈췄다. 그동안 MCP 검색을 비롯한 다른 요청이 기다린다.

반영하며 새로 쓴 사실 문장 셋은 맞다고 판정했다(코드를 읽었다).

### 고친 것

- 1: 고를 실행의 ID를 `DISTINCT ON`으로 먼저 고르고, 고른 행만 읽는다. 다시 재니 실행 60건에서 7ms다.
- 2: 채점 재료를 실행마다 나눠 읽고, 다시 계산하는 일은 `asyncio.to_thread`로 넘긴다. 시험과 변이 둘(15, 16)을 더했다. 다시 재니 실행 20건 목록의 가장 긴 멈춤이 144ms다(측정 스크립트를 다시 돌린 값이고, 가른 프로브로는 약 300ms도 나왔다).

행을 객체로 바꾸는 일까지 스레드로 넘기는 것도 해 봤다. 전체 시간이 약 0.15초 늘고 멈춤은 줄지 않아 뺐다. 남은 멈춤은 GC를 끄면 25ms라서 메모리 정리 때문으로 본다(어림).

### 남긴 것

- 실행 하나를 볼 때의 멈춤(참고 단계가 있으면 약 0.2초)은 그대로다. 화면이 목록처럼 5초마다 읽는 경로가 아니라고 보고 두었다(어림, 화면은 티켓 14가 짓는다).

### 다시 돌린 것

- `ruff check`, `pyright`, `lint-imports`, `tools/check_instructions.py`, `tools/check_type_escapes.py`가 통과했다.
- 변이 16개가 모두 기대대로다. 프로브 `pair-list-time`의 `out.txt`를 새 코드로 다시 냈다.

## 목록을 읽는 시간

질의 1,000건의 짝에서 기준 실행이 있으면 실행 20건의 목록이 761ms, 짝 다섯의 목록이 357ms다. 기준이 없으면 19ms와 18ms다(`probes/pair-list-time/out.txt`). 그대로 둘지 물었고 2026-12-30에 사용자가 이렇게 답했다.

> 그대로 두고 병합

## PR 봇 1회차 (PR 335)

CI 검사는 헤드 `8301d57`에서 모두 통과했다. CodeRabbit은 첫 요청이 무료 리뷰 한도에 걸려 다시 요청했다.

claude-review는 Minor 2건을 냈다.

1. 실행을 읽는 공용 함수(`completed_run`, `pair_of` 등)가 비교 모듈에 있다. 보류한다: `evaluation_runs.py`가 비교 모듈을 가져다 쓰므로 그쪽으로 옮기면 순환이 생기고, 새 모듈이 필요한데 동작은 그대로다.
2. 짝 목록의 마지막 단계를 고르는 판단이 응답 모델에 있다. 고쳤다: 유스케이스의 `LatestRun`이 단계와 지표를 낸다.

CodeRabbit은 다시 요청해도 한도라 리뷰가 없었다(다음 리뷰까지 44분이라고 답했다).

CodeRabbit은 01:10(UTC) 뒤에 다시 요청해 헤드 `86aa566`을 리뷰했고 Minor 2건을 냈다. 같은 헤드의 claude-review는 지적이 없었다. 첫 회차라 지적마다 판단했고 둘 다 고쳤다.

1. 실행을 읽은 뒤 기준이 바뀌면, `is_baseline`이 참인 응답에 새 기준과 견준 값이 붙는다. 실패하는 시험을 먼저 쓰고, 읽을 때 기준이던 실행은 견주지 않게 했다.
2. 날수 정리와 겹치는 시험이 두 작업의 결과를 버렸다. 예외가 없는지 단언한다.

고친 뒤 변이 16개가 모두 기대대로다. 견줄 실행에서 빠지는 것은 기준 실행뿐이고 그 실행은 전에도 견주지 않았으므로, 목록을 읽는 시간은 다시 재지 않았다.

헤드 `1faeded`의 CodeRabbit 둘째 리뷰는 Minor 1건이었다. 짝 목록이 `has_baseline`과 `baseline_comparison`을 따로 읽어, 그 사이에 기준이 정해지면 `has_baseline`이 거짓인 줄에 견준 값이 실린다. 다음 읽기에서 바로잡히고, 둘째 회차라 보류했다. 대기열 `response-values-from-separate-reads`의 2회차다. 같은 헤드의 claude-review는 지적이 없었다.

pytest 프로세스 둘을 같은 테스트 데이터베이스에 겹쳐 돌렸을 때 `tests/server/test_admin_evaluation_pairs.py`의 시험 둘이 한 번씩 실패했다. 원인은 가리지 않았다. 혼자 돌릴 때는 다시 실패하지 않았다.

## 회고

후보 7건: 승인 5건, 기각 2건, 넘김 0건. 만료할 항목은 없다.

- 승인 `response-values-from-separate-reads`(새 항목, 1회차): 위 CodeRabbit 1. 사건, 층(판단 기준), PR 하나로 되돌릴 수 있다.
- 승인 `overlap-test-discards-results`(새 항목, 1회차): 위 CodeRabbit 2. 같은 세 조건이다.
- 승인 `queue-round-collision-after-expiry`(22회차): dev를 합칠 때 대기열의 승인 줄 하나가 충돌했다. 열린 항목이 처방한 사건이다.
- 승인 `surface-tests-after-implementation`(20회차, dev의 19회차 뒤): 서버 시험을 구현 뒤에 썼다. 열린 항목이 처방한 사건이다.
- 승인 `commit-message-file-stale-after-failed-write`(4회차): Write가 거부됐는데 같은 차례의 명령이 옛 파일로 돌았다. 두 번은 커밋 메시지였고 커밋이 만들어지기 전에 멈췄다. 한 번은 고치기 스크립트였고 스크립트의 단언이 멈췄다. 잃은 것은 없다.
- 기각: `bool | None` 세 곳은 `tools/check_instructions.py`가 셀프 리뷰에서 막았다. 40줄을 넘는 heredoc과 dev보다 뒤처진 푸시는 이미 있는 훅이 막았다.
- 일지에만 남김: 위의 pytest 겹쳐 돌리기 실패는 원인을 몰라 처방이 없다.

## 다음

2026-12-30에 계정 전환을 위한 마무리 요청(다른 세션이 사용자의 말로 전한 것)을 받아, PR 335를 병합하지 않고 멈췄다. 이어받는 세션이 아래를 차례로 한다.

1. PR 335의 최신 헤드에서 검사가 모두 통과했는지 본다. 멈출 때 헤드 `6608676f`는 `python`, `eval-fast`, `visual`이 도는 중이었고, CodeRabbit은 `neutral`(리뷰 없음), claude-review는 `success`였다. 이 절을 적은 커밋을 푸시해 검사가 다시 돈다.
2. `dev`에 squash 병합한다. 사용자가 2026-12-30에 승인했다("그대로 두고 병합"). 승인한 질문에는 원격 브랜치 `feature/12-baseline-and-comparison-api` 삭제도 들어 있다. 병합 절차는 `.claude/skills/next-session/merge.md`와 `cloud.md`다.
3. 병합 커밋의 `dev` 푸시 CI를 보고, 다음 작업을 정한다(`.scratch/plan.md`의 프론티어).

남은 것:

- 보류한 지적: `app/evaluation_pairs.py`의 `list_evaluation_pairs`가 기준을 두 번 읽는다. 한 번 읽은 기준을 `baseline_comparisons`에 넘기면 `has_baseline`과 견준 값이 어긋나지 않는다. 짝 목록의 화면을 짓거나 이 파일을 고치는 티켓에서 함께 한다.
- 원격 브랜치 `feature/09-run-evaluation-on-worker`, `feature/10-cancel-resume-and-delete-runs`, `feature/11-store-and-erase-result-texts`가 남아 있다(이전 세션에서 삭제 푸시가 거부됐다).
