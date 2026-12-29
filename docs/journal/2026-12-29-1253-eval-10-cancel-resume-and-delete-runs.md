# 2026-12-29 eval-screen 10: 평가를 취소하고 삭제하고, 서버를 다시 띄워도 이어 돈다

- 이 세션은 사람이 지시문을 손으로 붙여 넣어 연 클라우드 세션이다. 앞 세션의 `open-session`이 이 세션을 열지 못했거나 쓰이지 않았고, 까닭은 이 세션에서 모른다(대기열 72).

## 구현하며 정한 것

명세와 티켓이 정하지 않은 자리만 적는다.

- 이어 도는 시도의 설정 확인은 명세의 문장대로 모든 실행의 리랭커 모델과 후보 수를 견준다. 리랭크를 재지 않는 실행도, 지식베이스에 리랭커 모델이 적혀 있으면 시도 사이에 리랭커 사용 설정을 바꾸는 것만으로 적는 모델 값이 달라져 `evaluation_settings_changed`로 실패한다. 그 실행의 숫자에는 영향이 없는 변화다.
- "나아간 시도"는 실행에 저장된 결과의 수가 그 시도가 실행을 잡은 때보다 늘었는지로 본다. 데이터베이스의 값이라 커밋의 응답을 잃어도 맞는다.
- 종료 신호로 되돌릴 때는 다시 꺼낼 때를 원래 값으로 두어 뒤에 줄 선 평가보다 먼저 꺼내게 하고, 앞선 오류 코드는 바꾸지 않는다. 작업 담당 기록의 연장은 되돌리는 동안에도 돈다.
- 삭제된 실행의 작업을 닫을 때, 작업 행이 이미 끝나 있으면 그 상태와 코드를 둔다(09의 PR 봇 둘째 회차가 넘긴 것).
- 복원 뒤 처리에서 평가 실행을 닫는 문장은 따로 둔 `DO` 블록이다. 평가의 표가 없는 옛 백업에 대고도 돌아야 하고, plpgsql은 그 문장을 돌 때에만 읽는다.
- 화면의 `restore_cancelled` 메시지는 백업만 가리키던 말을 백업과 평가에 함께 맞는 말로 바꿨다.

## 시험

- 새 시험 파일은 `tests/app/test_cancel_evaluation.py`다. 작업자를 다루는 도우미에는 종료 신호를 주는 `process_until_stopped`를 더했다.
- 구현 전에 실패를 본 것: 오류 코드, 작업자의 겹침, 설정 확인, 시도 횟수, 종료 신호.
- 구현 뒤에 쓴 취소·삭제 유스케이스와 복원 처리의 시험은 변이 표(`.scratch/eval-screen/probes/cancel_evaluation_mutations.toml`, 7개)로 실패를 봤다. 09의 표(`run_evaluation_mutations.toml`)는 이번에 바뀐 줄의 원문 둘과 표지 둘을 맞췄다. 두 표의 변이 전부가 기대대로다.
- 동작이 바뀌어 기대값을 바꾼 기존 시험은 하나다. 결과를 저장한 뒤 일시 실패해 다시 예약된 평가의 시도 횟수가 1에서 0이 됐고, 명세가 정한 새 동작이다. 그 밖에 오류 코드와 오퍼레이션이 늘고 복원 SQL의 문장이 늘어, 그 수와 전체 글을 단언하는 시험을 고쳤다.

## 셀프 리뷰

`/code-review` 두 축(고정점 `744bfb21`, 추적 파일 29개와 미추적 3개, 커밋 0개).

표준 축: Critical 0, Major 1.

- Major: 업그레이드 원고의 "도는 평가는 바로 멈추고 대기 중으로 돌아갑니다"는 거짓이다. 대기 중이 되는 것은 작업이고 실행은 평가 중으로 남는다.
- 문서화된 표준 위반(Minor): `run_evaluation`이 인자 `progress`를 바꾼다(출력 인자), 시험 도우미의 불리언 인자, `deploy/standalone/README.md`의 복원 설명과 화면의 `evaluation_in_progress` 말과 `test_restore_touch.py` 머리의 잔존.
- 주장(Minor·Nit): 원고의 `evaluation_settings_changed` 조건이 실제와 어긋나는 경우, 강제 종료 인수가 시도 횟수에 센다는 안내의 빠짐, 일지의 "기존 시험 하나", `_settings_changed`와 `closed_outcome`의 설명, "대기열 72"의 인용.
- 냄새(판단 항목): 끝난 실행의 작업을 닫는 모양이 네 곳, `_evaluate`와 `_leased`의 같은 모양, 시험의 되풀이, `AttemptCount`·`Starter`·`_lock_run`의 이름.

명세 축: Critical 0, Major 2, Minor 4, Nit 3. 범위 넘침과 빠진 구현은 없다고 했다.

- Major: 원고의 "평가는 … 대기 중으로 돌아갑니다"(표준 축의 Major와 같다).
- Major: 원고의 "그사이에 리랭커 모델이나 검색 후보 수를 바꾸면"이 강제 종료 뒤에만 실패하는 것으로 읽힌다. 정상 정지 뒤에 이어 돌 때도 견준다.
- Minor: 화면의 `evaluation_in_progress` 말에 취소가 없다. 설치 안내의 복원 설명에 평가 닫기가 없다. `test_완료_커밋의_응답을_잃어도…[재시도_소진]`이 이제 다시 예약 길을 지난다. 종료 신호로 되돌린 작업은 `run_after`가 지금이라 먼저 줄 선 평가들 뒤로 간다.
- Nit: 일지의 문장 둘, `closed_outcome` 독스트링, 종료 신호 되돌림과 기한 연장이 겹치면 `job_finished` 기록이 `result=lost`다.

고친 것:

- 업그레이드 원고: 대기 중이 되는 것은 작업이고 평가는 "평가 중"으로 남는다고 고쳤다. 설정이 다르면 실패하는 조건은 정상 정지와 강제 종료 어느 쪽에서 이어 돌든 같다고 적었다. 강제 종료 뒤의 넘겨받기는 시도 횟수에 센다는 말을 되살렸다.
- 종료 신호로 되돌린 작업이 뒤에 줄 선 평가들 뒤로 가던 것: 다시 꺼낼 때를 원래 값으로 둔다. 시험을 먼저 써서 뒤의 평가가 먼저 꺼내지는 것을 봤다.
- 시도를 다 쓴 길에서 끝난 실행의 작업을 지키는지 보는 시험이 없어졌다. 남은 질의가 없는 시도의 시험을 더하고, 09의 변이 표에 변이를 하나 더해(19개) 실패를 봤다. 옛 시험의 이름 `재시도_소진`은 `상한번째_시도`로 바꿨다.
- 화면의 `evaluation_in_progress` 말에 취소를 더하고, 설치 안내의 "복원한 뒤 확인할 것"에 평가를 닫는다는 문장을 더했다.
- 시험 도우미의 불리언 인자를 열거(`_Stop`)로 바꿨다.
- 설명 고침: `closed_outcome`, `_settings_changed`, `Starter`의 독스트링, `test_restore_touch.py` 머리, 이 일지의 문장 둘.

남긴 것과 까닭:

- `run_evaluation`이 인자 `progress`에 값을 적는 것(출력 인자): 일시 실패의 예외로 끝나는 시도의 값이라 반환으로 낼 수 없고, 같은 작업자가 동기화에서 `SyncCounts`를 같은 까닭으로 넘긴다.
- 종료 신호의 되돌림과 작업 담당 기록의 연장이 겹치면 `job_finished` 기록에 `result=lost`가 남을 수 있다. 작업 행은 대기 중으로 맞게 남고 기록만의 문제이며, 완료로 닫는 길도 같은 모양이다.
- 냄새의 판단 항목(끝난 실행의 작업을 닫는 모양이 네 곳, `_evaluate`와 `_leased`의 같은 모양, 시험의 준비 되풀이, `AttemptCount`와 `_lock_run`의 이름): 동작에 영향이 없어 두었다.

반영 뒤 ruff, 서식, pyright, import 경계, 관련 시험 108개, 변이 표 둘, `pnpm -C web verify`(2161개)가 통과했다. 전체 시험은 커밋의 pre-commit이 돈다.

## PR 직전 리뷰

- 보안(`/security-review`): HIGH, MEDIUM 취약점이 없다고 했다. 새 경로 둘의 권한 표와 출처 검사, 새 질의의 값 바인딩, 복원 SQL의 `DO` 블록이 고정 문자열인 것, 응답의 `cancelled_by`가 이름만 싣는 것, 새 로그에 질의와 문서의 글이 없는 것을 읽어 확인했다(실행해 재현하지는 않았다). 커밋한 뒤에 불렀다.
- 버그·성능(`bug-perf-review`. 이 컨테이너에 CodeRabbit CLI가 없다): 0건. 종료 신호를 0~120ms의 무작위 때에 300번 주어 멈춘 회차와 `running`으로 남은 작업 행이 없었다고 그 리뷰가 보고했다(리랭커는 가짜, 임베딩은 시험용 대역. 커밋한 프로브는 없다). 셀프 리뷰 뒤에 새로 쓴 문장(업그레이드 원고, 설치 안내)은 코드와 어긋난 것을 찾지 못했다.
- 푸시 전에 dev에 PR #309(group-kb 17)가 병합되어 합쳤다(`b25af4c7`). 겹치는 파일은 없었고, 충돌 없는 병합에는 pre-commit이 돌지 않아 `tools/run_checks.py`를 손으로 돌렸다.
- 전체 검사(병합 `b25af4c7`의 트리, pytest 1517.4초)가 통과한 뒤 dev에 PR #310(qdrant-search 03)이 병합되어 다시 합쳤다(`d807e733`). `openapi.json`, `domain/ports.py`, 화면의 API 코드는 자동으로 합쳐졌고, 계약 파일과 API 코드를 다시 만들어도 바뀐 것이 없었다.

## PR 봇 (PR #312)

- 첫 회차. 헤드 `b7bc114f`의 CI는 모두 통과했다. claude-review는 Minor 1, Nit 1이었다. CodeRabbit은 무료 리뷰 한도에 걸려 리뷰하지 않았다(요약 코멘트 "Review limit reached").
- Minor(고쳤다): `run_evaluation`이 인자 `progress`에 값을 적는 것이 `CODING_STANDARDS.md`의 "출력 인자를 쓰지 않는다"에 걸린다. 셀프 리뷰에서 "반환으로 낼 수 없다"고 남긴 까닭이 틀렸다. 작업자가 시도를 시작하기 전에 `saved_result_count`로 수를 읽어 `settle_transient_failure`에 값으로 넘기고 `EvaluationProgress`를 지웠다. 변이 표에 그 읽기를 지우는 20번을 더했다(빨강). 평가 시험 74개, 변이 19와 7이 기대대로였다.
- Nit(남겼다): `cancel_evaluation`이 취소하고 `RunReport`를 돌려주는 것. 취소한 작업 단위에서 읽은 값으로 응답을 만들어, 그 사이의 삭제로 404가 나는 틈이 없다.

- 리뷰를 반영한 커밋을 올리기 전에 dev에 PR #308(api-port-and-reader-token 02)이 병합되어 합쳤다(`f225a84a`). 둘째 회차의 claude-review는 지적이 없었고 CI는 모두 통과했다. CodeRabbit은 다시 한도에 걸렸다.

## 회고

후보 일곱. 승인 6, 기각 1, 넘김 0.

| 후보 | 판정 | 근거와 간 자리 |
|---|---|---|
| 문서화된 표준 위반(출력 인자)을 틀린 까닭으로 남겼다 | 승인 | 사건: PR 312의 claude-review Minor. 지침을 어긴 사건이라 센다. 새 항목 `documented-standard-violation-held-in-self-review` 1회차 |
| 메시지 파일 쓰기 실패와 함께 부른 커밋이 옛 메시지로 시작했다 | 승인 | 사건: 이 세션. 손상 없음(멈췄다). 새 항목 `commit-message-file-stale-after-failed-write` 1회차 |
| `wait_ci`가 요청한 CodeRabbit 리뷰를 요청 전으로 읽었다 | 승인 | 도구의 버그. 열린 `wait-ci-coderabbit-file-limit` 10회차 |
| CodeRabbit이 첫 리뷰와 반영 커밋을 모두 한도로 거절했다 | 승인 | 열린 `coderabbit-limit-leaves-reflect-commit-unreviewed` 38회차 |
| `merge.md`가 Read 한 번 상한을 넘었다 | 승인 | 열린 `merge-md-exceeds-read-cap` 20회차 |
| PR 직전 리뷰의 보고를 받은 턴에 일지로 옮기지 않았다 | 승인 | 지침을 어긴 사건. 열린 `review-report-journal-lag` 31회차 |
| dev가 앞서가 전체 검사(약 30분)를 여러 번 다시 돌렸다 | 기각 | 충돌 없는 병합 뒤에 전체 검사를 손으로 다시 돌린 것은 이 세션의 선택이고, `merge.md`는 이미 `test_plan_status`만 요구한다 |

## 다음

- 다음 작업: `.scratch/eval-screen/issues/11-store-and-erase-result-texts.md`. 질의마다 무엇이 올라왔는지 조각의 글까지 저장하고, 지울 때가 되면 지운다. 이 PR이 병합되면 막는 것이 없다.
- eval-screen 06(CSV)은 PR #305가 열려 있어 다른 세션의 몫이다. 이 PR과 `errors.py`, `ports.py`, `permissions.py`, `problems.py`, `openapi.json`, 화면의 API 코드와 메시지가 겹쳐, 나중에 병합하는 쪽이 충돌을 푼다.
- 화면의 취소와 삭제는 뒤의 화면 티켓(13, 16)의 몫이다.
- 재지 않은 것: 컨테이너를 실제로 멈춰 Docker의 기본 유예 시간 안에 작업이 대기 중으로 돌아가는지는 보지 않았다.
