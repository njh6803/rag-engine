# 2026-12-27 eval-screen 01: 계산 코드에 정답 문서 비율@10과 "문서만" 방식을 더한다

## 셀프 리뷰

고정점 `63610003`(`origin/dev`), 고친 파일 22개와 미추적 1개, 커밋 0개. pytest를 돌리기 전의 변경을 봤다. 두 축 모두 Critical과 Major가 없다.

### 표준 축

하드 위반 없음. 판단 항목 5개.

- 고침(Minor): `score_query`를 부르는 같은 모양이 `eval_breakdown.py`와 `eval_report.py`에 있었다. `QueryOutcome.score(stage)`로 모았다.
- 고침(Minor): `test_eval_report.py`의 `_outcome`이 `reach`와 `from_expected_document`의 길이를 다르게 지었다. 순위 수를 맞췄다.
- 고침(Nit): 조각의 (원천, 키)를 만드는 곳이 둘이었다. `eval_misses.hit_document` 하나로 모았다. `DocumentRef`가 `tuple[str, str]`라 순서가 바뀌어도 타입 검사가 잡지 못한다는 지적은 남겼다. 만드는 곳이 `document_of`와 `hit_document` 둘뿐이다.
- 고침(Nit): `eval_metrics.py`의 모듈 독스트링이 지표 입력으로 `reach`만 말했다. `from_expected_document`를 적었다.
- 넘김(Nit): 판정 쪽(`TopPassage.document`, `MissingCandidate.document`)은 키만 든다. 23번 티켓의 `## Comments`에 적었다.

### 명세 축

수용 기준 1~6에서 빠지거나 틀린 것과 범위 넘침이 없다. Nit 2개.

- 고침: 기준 보고서 비교 시험을 명세가 적은 파일이 아닌 `tests/tools/`에 둔 까닭을 01 티켓의 `## Comments`에 적었다.
- 고침: `test_search_eval_compare.py`의 모듈 독스트링이 새 시험 하나(저장소의 기준 보고서를 읽는다)와 맞지 않았다.

## 검사

- 정적 검사: `ruff check`, `ruff format --check`, `pyright`, `lint-imports`가 모두 통과했다.
- 2026-12-27 16:02~16:08, 중재 세션의 차례에 전용 compose 프로젝트(`rag-engine-test-eval01`, 45431 포트)를 띄워 돌렸다. 55432 포트는 Windows의 예약 범위 55424~55523에 들어 있었다(`netsh int ipv4 show excludedportrange protocol=tcp`로 손으로 봤다).
  - 고친 시험 파일 11개: `211 passed in 136.39s`.
  - 변이 6개가 모두 기대대로 빨갰다. 새 표 `.scratch/eval-screen/probes/document_ratio_mutations.toml`의 5개와, 원문을 고친 `.scratch/search-eval/probes/eval_run_mutations.toml`의 1개다.
  - 새 표의 표지(`expect_output`)는 돌린 뒤 저장된 실패 출력에서 골라 채웠다. 채운 뒤에는 `--check`만 했고 다시 돌리지 않았다.
- `eval_run_mutations.toml`의 "다른 문서의 같은 글귀도 닿은 것으로 센다"는 `reaches`의 줄이 바뀌어 원문이 0번이었다. `tools/mutate.py --check`로 찾아 새 줄로 고쳤다.

## 갈린 곳

- `.scratch/eval-screen/probes/README.md`가 이미 있는 줄 모르고 새로 써서 덮었다. 커밋 전에 `git status`의 `M`을 보고 알아, `git checkout`으로 되돌리고 표에 한 줄만 덧붙였다.

## PR 직전 리뷰

커밋 전에 `coderabbit-review`를 돌렸다(`coderabbit review --agent --include-untracked --base-commit 63610003`, CLI 0.7.5, `Seat: not assigned`). `review_completed`로 끝났고 지적은 0건이라 고친 것도 남긴 것도 없다. 리뷰를 시작한 뒤에 쓴 대기열 항목 둘과 일지의 뒷부분은 보지 않았을 수 있다. 코드는 그 뒤에 바뀌지 않았다.

## 커밋 검사와 PR

- 커밋 `248c4ba2`: 중재 세션의 차례에 18:10~18:34(약 24분) 돌았고 pre-commit이 모두 통과했다. 러너의 pytest는 1419.7초였다. 커밋 전에 `origin/dev`(`966859b6`, 문서와 설계 산출물 두 커밋)를 fast-forward로 받았다.
- PR `njh6803/rag-engine#276`(base dev): `248c4ba2`에서 검사가 모두 통과했다(`tools/wait_ci.py`의 끝 줄). CodeRabbit은 조치할 코멘트가 없고 claude-review는 지적 없음이라 고친 것도 보류한 것도 없다.
- 병합 직전에 `origin/dev`가 core 19(`48276863`)로 움직여 합쳤다. 함께 고친 파일은 그 대기열 항목 하나였다. 충돌을 푼 커밋은 전체 pytest를 다시 도므로, 제 줄을 dev의 내용에 맞춰 커밋하고(`git checkout origin/dev -- <파일>`) 충돌 없이 합친 뒤 회차를 다시 적었다. 합친 결과의 전체 시험은 PR의 CI가 돈다.

## 회고

후보 넷을 냈다. 승인 둘, 기각 둘, 넘김 없음이다. 만료할 대기열 항목은 없었다(`tools/queue_open_rows.py`를 `origin/dev` 기준으로 돌렸다).

- 승인: 55432 포트가 Windows 예약 범위에 들어 있었다. 열린 항목 `test-db-port-excluded-by-windows`가 처방한 사건이라 14회차를 더했다(13회차는 나란히 병합된 core 19가 먼저 적었다).
- 승인: 이미 있던 `.scratch/eval-screen/probes/README.md`를 `Write`로 덮었다(위 "갈린 곳"). 커밋 전에 되돌려 잃은 것이 없으므로 손상이 아니다. 새 항목 `write-replaces-existing-file-unnoticed`, 1회차다.
- 기각: `reaches`의 줄을 바꿔 옛 변이 표의 원문이 0번이 된 것은 있는 검사(`tools/mutate.py --check`)가 알렸다.
- 기각: 40줄 넘는 heredoc, 판정 명령의 파이프, `.git` 안으로 옮기는 `cd`는 있는 훅이 그 자리에서 막거나 알렸다.

## 다음

- `eval-screen` 티켓 02(질의 하나씩 평가). 티켓 01이 남긴 메모는 그 티켓의 `## Comments`에 있다. 티켓 04는 이 PR과 나란히 다른 세션이 맡았다.
- 열린 대기열 항목 `test-db-port-excluded-by-windows`가 14회차다. 회차 5 이상이라 chore 묶음의 조건을 채운다.
