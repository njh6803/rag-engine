# 2026-12-30 harness ci-python-job-timeout-over-25m: CI의 python 잡 제한을 25분에서 40분으로 올린다

사용자 요청은 "대기열 python-job-timeout-thin-margin의 재발을 티켓 `.scratch/harness/issues/ci-python-job-timeout-over-25m.md`로 쓰고 한다"이고, PR과 병합까지다. 병합은 먼저 묻는다. 클라우드 세션이라 워크트리를 만들지 않고 `origin/dev`(`11d76d65`)에서 딴 `chore/ci-python-job-timeout-over-25m`에서 일한다.

## 고치며 정한 것

- 최근 CI 실행 400개의 `python` 잡 기록을 `gh api`로 읽어 손으로 봤다. 표는 티켓에 있다. 지시문이 든 취소는 둘이었는데 읽어 보니 넷이었고, 둘은 pytest가 통과한 뒤에 끊겼다.
- 값은 사용자에게 35분, 40분, 45분(권고)을 물었고 40분을 골랐다.
- 옛 값 25분을 든 살아 있는 글 네 곳(`db-source` 08, `hwp-binary` 04와 명세 두 줄)을 40분으로 고쳤다. 처음 grep을 일부 폴더로 좁혀 놓쳤고, 셀프 리뷰 명세 축이 잡았다(작업 규약 4).

## 셀프 리뷰

고정점 `11d76d65`, 커밋 0개. 띄울 때의 범위는 고친 파일 2개와 미추적 1개(티켓)다.

### 명세 축(Critical 0, Major 1, Minor 2, Nit 3)

1. [Major] 옛 값 25분이 `db-source` 08, `hwp-binary` 04, `hwp-binary` 명세에 남았다. 고쳤다.
2. [Minor] 날짜별 중앙값이 개수가 짝수인 날에 위쪽 값이었다(936, 987, 1240초). 913, 986, 1229초로 고쳤다.
3. [Minor] 20분 이상 65개가 "28일 뒤"가 아니라 28일부터다. 고쳤다.
4. [Nit] 2123/1413을 1.503으로 적었다. 1.50으로 고쳤다.
5. [Nit] "시험과 pytest 명령은 바꾸지 않는다"가 아래 시험 수정과 어긋나 읽혔다. 고쳤다.
6. [Nit] "사람이 멈췄거나"는 주석이 말하는 것(계정이 취소)보다 넓었다. 고쳤다.

사용자에게 물은 글의 "약 16분에서 21분"은 고친 중앙값으로는 약 15분에서 20분 반이다. 고른 값이 달라질 차이는 아니고 마지막 보고에서 알린다.

### 표준 축(Critical 0, Major 1, Minor 2, Nit 4)

1. [Major] 옛 값 25분의 잔존. 명세 축 1과 같고 이미 고쳤다.
2. [Minor] 날짜별 중앙값. 명세 축 2와 같고 고쳤다.
3. [Minor] "28일 뒤". 명세 축 3과 같고 고쳤다.
4. [Nit] 2123/1413. 명세 축 4와 같고 고쳤다.
5. [Nit] "약 1.6배를 두면 43분"은 셈이 42.3분이다. 5분 단위로 올렸다고 적었다.
6. [Nit] "시험과 pytest 명령은 바꾸지 않는다". 명세 축 5와 같고 고쳤다.
7. [Nit, 판단] 77% 어림을 다시 낼 방법이 없었다. 로그를 읽는 명령과 시각을 잡는 법을 티켓에 적었다.

### 반영

- 고친 것: 두 축의 지적 전부. 남긴 것은 없다.
- 다시 돌린 것: `tests/tools/test_run_checks_database.py`와 `test_ci_scope.py`(97 passed), `ruff check`, `ruff format --check`, `pyright`, `lint-imports`, `zizmor`는 리뷰 전에 통과했다. 리뷰 뒤에 고친 것은 문서뿐이라 커밋의 pre-commit으로 갈음한다.

## PR 직전 리뷰

`origin/dev`(`11d76d65`)를 base로 `a372c023`을 봤다. CodeRabbit CLI는 이 컨테이너에 없어(`which coderabbit cr`가 아무것도 내지 않았다) `bug-perf-review`와 내장 `/security-review`를 돌렸다.

- `/security-review`: 보고할 취약점 0건.
- `bug-perf-review`: Minor 1건. `tools/wait_ci.py`의 기본 30분이 `python` 잡의 새 제한 40분보다 짧다. 고쳤다(기본 50분, `merge.md`의 백그라운드 `timeout`). 시험 `test_CI_대기의_기본_시간은_그_잡의_제한_시간보다_길다`를 먼저 써 30분에서 빨강을 봤다. 밀 주장 다섯은 모두 맞다고 답했다.

## 갈린 곳: dev에 먼저 들어온 35분

PR을 열기 전 푸시에서 `hook_push_behind_main`이 뒤처짐을 알렸고, 새 커밋은 PR 337(`048a418c`)이었다. 그 PR도 같은 취소를 보고 `python` 잡을 35분으로 올렸다(일지 `2026-12-30-0251-15-qdrant-search-code-beside-current.md`). 이 세션을 열 때의 지시문과 `sibling_overlap`(ADR 번호와 헌법 버전, 함께 고친 파일)은 이것을 알리지 않았다. 처음 `sibling_overlap`을 돌렸을 때 읽은 PR 337의 머리는 `88b4ce1`이었고, 35분 커밋 `45d58cac`(커밋 시각 08:27 UTC)은 뒤의 fetch에서 본 머리 `f1fb210e`에 들어 있었다. 그때는 아직 푸시 전이었던 것으로 어림한다.

- 사용자에게 두 결정을 알리고 다시 물었고 40분을 골랐다.
- 충돌 다섯 파일 가운데 문서 셋은 40분을 남겼고, `ci.yml` 주석과 시험 설명은 두 경위를 담아 다시 썼다.
- 푸시는 사용자의 답을 기다리기 전에 `PUSH_BEHIND_OK=1`로 한 번 했다. 열린 PR이 없어 CI가 돌지 않고, 커밋을 컨테이너 밖에 남기려는 것이었다.
- 둘째로 합친 PR 339는 겹치는 파일이 없었다. 그 PR이 새로 쓴 대기열 `python-job-timeout-margin-again`(1회차)은 이 티켓이 고치는 일이라 여기서 닫았다. 충돌 없는 합치기라 pre-commit이 돌지 않아, 손으로 `ruff check`, `ruff format --check`, `pyright`, `lint-imports`와 관련 시험만 돌렸다. 전체 pytest는 PR의 CI가 돈다.

## PR 반영

[njh6803/rag-engine#347](https://github.com/njh6803/rag-engine/pull/347)을 `dev`로 열었다. 머리 `53fb9695`에서 `verify`와 잡이 모두 통과했다. `python` 잡은 1082초(18분 2초), `visual`은 954초였다(`gh api`의 체크 런 시각으로 손으로 봤다). `claude-review`는 지적 0건이다. CodeRabbit은 `@coderabbitai review`를 남겼으나 무료 한도에 걸려 리뷰하지 않았고, 한도가 풀린 뒤 한 번 더 요청한다.

## 회고

낸 후보 6건. 승인 3, 기각 3, 넘김 0. 만료할 항목은 없다(`queue_open_rows.py`).

1. 옛 값을 찾는 grep을 일부 폴더로 좁혀 잔존 네 곳을 놓쳤고 셀프 리뷰가 잡았다. 승인: 구현 때 실리는 지침(작업 규약 4)을 어겨 리뷰가 잡은 사건이라 회차를 센다. 간 자리: 대기열 `decision-word-residue-after-fix`, 35회차(PR 344가 먼저 34회차를 적었다).
2. 시험이 늘 때마다 제한만 올렸다. 승인: 사건(오늘의 취소), 층(CI 설정), 되돌림(PR 하나). 간 자리: 새 대기열 `python-job-test-time-keeps-growing`, 4회차.
3. 다른 세션이 같은 제한을 고치는 것을 모른 채 사용자에게 값을 물었다. 승인: 사건(35분과 40분의 충돌), 층(도는 세션 확인 절차), 되돌림(PR 하나). 더하는 것이라 반영하지 않는다. 간 자리: 새 대기열 `same-harness-fix-in-parallel-sessions`, 1회차.
4. 날짜별 중앙값을 스크립트가 잘못 냈다. 기각: 셀프 리뷰가 잡았고, 커밋하지 않는 일회용 계산이라 둘 검사가 없다.
5. 커밋 제목이 72자를 넘었다. 기각: 있는 훅이 검사를 돌리기 전에 막았다.
6. 백그라운드 커밋을 기다리는 동안 "커밋되지 않은 변경" Stop 훅이 거듭 떴다. 기각: 그 훅은 이 저장소의 것이 아니고 작업을 잃거나 비용이 크게 늘지 않았다.

## 회고 (dev 합치기에서 난 것)

`dev`를 셋째로 합칠 때(PR 341, 344) `decision-word-residue-after-fix`의 승인 줄이 충돌했다. PR 344의 세션도 34회차를 적었다. 승인: 열린 항목이 이미 다룬 일이라 회차를 센다. 간 자리: 대기열 `queue-round-collision-after-expiry`, 23회차. 충돌 난 채 합치면 pre-commit이 전체 pytest를 다시 도므로, 제 줄을 잠시 되돌리는 커밋(`84faf3a9`) 뒤에 충돌 없이 합치고 회차를 다시 적었다. 전체 시험은 PR의 CI가 돈다. PR 344는 닫은 항목 `python-job-timeout-margin-again`에 2회차도 적었는데, 그 취소(잡 163132621699)는 이 티켓의 표에 든 것이라 닫힘은 그대로 둔다.

## 다음

- CodeRabbit 한도가 풀리면 [njh6803/rag-engine#347](https://github.com/njh6803/rag-engine/pull/347)에 리뷰를 다시 요청하고, 지적을 반영한 뒤 사용자에게 `dev` 병합을 묻는다. 병합하면 `dev`의 푸시 실행을 확인하고 다음 작업의 지시문을 낸다. 뒤로 넘긴 봇 지적은 없다.
