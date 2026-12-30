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
