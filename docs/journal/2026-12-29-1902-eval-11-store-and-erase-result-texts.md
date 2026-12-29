# 2026-12-29 eval-screen 11: 질의마다 올라온 조각의 글까지 저장하고, 지울 때가 되면 지운다

- 이 세션은 사람이 지시문을 손으로 붙여 넣어 연 클라우드 세션이다. 앞 세션의 `open-session`이 이 세션을 열지 못했거나 쓰이지 않았고, 까닭은 이 세션에서 모른다(대기열 72).
- 앞 일지의 "다음"이 적지 못한 사례: PR #312 병합 뒤의 dev CI(실행 52485776515)가 `tests/app/test_backup_worker.py`의 `test_기한보다_오래_도는_백업도_끊긴_것으로_닫히지_않고_다_된다` 하나로 첫 시도에 빨갰고, 실패한 잡만 다시 돌려 통과했다. 0.3초짜리 작업 기한을 실제 시계로 재는 시험이고, 247행의 `assert stolen is None`에서 닫는 쪽이 작업을 가져갔다(작업 로그를 읽었다). 부하로 기한 늘리기가 늦은 것으로 보이지만 재지 않았다.

## 구현하며 정한 것

명세와 티켓이 정한 것은 코드에서 어떻게 지켰는지를 함께 적는다.

- 검색과 쪽 번호·조각 읽기 사이의 틈(02의 메모)은 기대 근거 문서의 상태를 앞뒤로 읽어 다르면 다시 읽는 것으로 좁혔다. 세 번까지 읽고, 문서가 쉬지 않고 바뀌면 마지막에 읽은 것을 쓴다. 틈을 없앤 것은 아니다.
- 놓친 질의에 기대 근거마다 더하는 줄은 가장 뒤의 단계에서 순위가 가장 위인 조각이다. 벡터 검색과 키워드 검색은 앞뒤가 없어 함께 본다. 어느 후보에도 없으면 그 문서에서 가장 앞의 닿는 조각이고 단계의 순위가 비어 있다.
- 결과를 저장하는 작업 단위의 잠금 순서는 문서 행(공유 잠금), 실행 행, 작업 행이다. 문서를 완전히 지우는 쪽이 문서 행을 먼저 잠그므로 같은 순서다.
- 리랭크 점수의 기록이 있는 쌍은 리랭커에 보내지 않고, 모르는 쌍만 보낸다. 새 점수는 질의의 결과와 같은 작업 단위에서 적는다.
- 끝난 지 오래된 실행의 삭제와 리랭크 점수 기록의 삭제는 정리 작업의 여덟째 단계다.

## 시험

- 새 시험 파일은 넷이다. `tests/app/test_evaluation_hits.py`, `test_cleanup_evaluation.py`, `test_evaluation_parity.py`, `test_evaluation_leaks.py`다.
- 구현 전에 실패를 본 것: 조각의 줄, 정리, 관리 API.
- 리뷰 뒤에 더한 시험 둘: 닿는 조각이 여럿일 때 순위가 가장 위인 것을 남기는지(`eval_hits.py`의 `min`을 `max`로 바꾸고 `uv run pytest tests/app/test_evaluation_hits.py -k 여럿이면`이 빨간 것을 손으로 봤다), 날수 정리와 세트 삭제의 반대 차례다.
- 정리의 보호 장치 여섯(저장 때의 문서 잠금, 글을 비울 때의 실행 잠금, 원천 정리에서의 글 비움, 기준 실행 남기기, 짝의 최근 실행 남기기, 점수 기록의 쓰인 때 고치기)은 하나씩 없애고 `uv run pytest tests/app/test_cleanup_evaluation.py tests/app/test_evaluation_hits.py`가 빨개지는 것을 손으로 봤다(없애는 일은 커밋하지 않은 스크래치 스크립트). 셀프 리뷰의 두 축도 각자의 사본에서 여섯이 모두 빨간 것을 봤다고 보고했다.
- 다시 읽기 시험은 `_READ_ATTEMPTS`를 1로 두고 `uv run pytest tests/app/test_eval_measure.py`를 돌리면 빨갛고 3이면 초록이다(손으로 봤다).

- 크기는 `.scratch/eval-screen/probes/run-storage-size/`가 잰다. 질의 1,000건으로 늘려 셈해 63.7MiB이고 100MB를 넘지 않는다. 처음 잰 77.5MiB는 조각이 실제의 절반쯤인 1,206개였던 실행이라 셀프 리뷰 뒤에 토크나이저를 바꿔 다시 쟀다.
- 못 한 것: 틀린 줄이 든 CSV를 보낸 뒤의 로그 확인. CSV 경로(06, PR #305)가 아직 `dev`에 없다.

## 셀프 리뷰

`/code-review` 두 축(고정점 `20d7f840`, 커밋 0개).

표준 축: Critical 0, Major 1, Minor 6, Nit 4.

- Major: 프로브 독스트링의 글의 길이와 조각 나눔이 실제와 같다는 문장이 거짓이다. 스텁 토크나이저가 낱말과 문장부호를 토큰 하나로 세어, 같은 문서 46건이 1,206조각이다(`evals/public-docs/baseline-fast.json`은 2,193조각).
- Minor: 정합 시험 독스트링이 없는 명세 절을 든다. `_READ_ATTEMPTS` 주석이 "다시 읽는 횟수"라고 적었으나 처음 것을 넣은 총 횟수다. 일지의 "손으로 봤다"에 명령이 없다. CSV 로그 확인의 남은 일이 done인 티켓 11에만 있다.
- Minor(냄새): `cleanup.py`의 "여덟째 단계"가 "함께 쓰는 것" 머리 아래에 끼었다. 리랭크 점수 기록의 열쇠를 두 곳이 따로 만든다. `_DocumentReads.chunks`와 `_Saved`의 이름이 내는 것과 다르다.
- Nit: `cleanup.py` 독스트링의 `hold_attempt` 문장, `RunMetricsResponse`의 `min_score` 설명, 티켓 17의 계산, 늘 참인 단언 둘과 뜻이 안 통하는 주석, 단계 이름의 문자열.

명세 축: Critical 0, Major 0. 빠진 동작은 찾지 못했다(CSV 제외). 지워진 글이 되살아나거나 전환이 막히는 교차도 찾지 못했다.

- Minor: "여럿이면 가장 뒤의 단계에서 순위가 가장 위인 것"을 지키는 시험이 없다. 옛 코드로 일부 질의를 잰 실행이 업그레이드 뒤 이어 돌면 그 질의가 최소 점수 단계에서 모두 놓침이 된다. 정합 시험 독스트링이 없는 명세 절을 든다.
- Nit: 날수 정리의 지우기 직전 재확인과 행 잠금을 지키는 시험이 없다. 명세가 적지 않은 `untagged` 거름이 있다. `eval_run.py` 독스트링의 "한 번 부른다"가 거짓이다. 프로브의 "빈자리는 없다"가 둘째 실행에 맞지 않는다. 일지의 "정하지 않은 자리만"이 거짓이다. `hold_attempt` 문장. 날수 정리와 세트 삭제의 겹침이 한 차례뿐이다.
- 두 리뷰 에이전트가 스크래치패드의 `mut/` 폴더를 함께 써 11:10~11:15 UTC의 변이 결과가 섞였다. 명세 축은 전용 폴더에서 다시 쟀다. 저장소 파일은 그대로인 것을 `git status`와 해당 줄로 확인했다.

고친 것:

- 프로브: 스텁 토크나이저가 낱말을 두 글자씩 끊게 바꿔 다시 재고, 독스트링의 거짓 문장 둘(조각 나눔이 실제와 같다, 빈자리가 없다)을 고쳤다. 티켓 11과 17, 프로브 README의 숫자를 새 출력으로 바꿨다.
- 시험: 닿는 조각이 여럿일 때 순위가 가장 위인 것을 남기는 시험과 날수 정리·세트 삭제의 반대 차례를 더했다. 늘 참인 단언 둘과 뜻이 안 통하는 주석을 고쳤다.
- 코드: 리랭크 점수 기록의 열쇠를 `_record_digests` 하나가 만든다. `_Saved`는 `_ToSave`로, `_DocumentReads.chunks`는 `documents`로 바꿨다. `cleanup.py`의 단계 머리 차례와 `hold_attempt` 문장, `eval_run.py`의 "한 번 부른다"와 `_READ_ATTEMPTS` 주석을 고쳤다.
- 설명: `RunMetricsResponse`에 조각의 줄을 저장하기 전 판에서 끝난 실행에는 `min_score`가 없다고 적고 계약 파일과 화면의 API 코드를 다시 만들었다. 정합 시험 독스트링의 명세 절 이름을 바로잡았다.
- 일지: "정하지 않은 자리만"을 고치고 "손으로 봤다"에 명령을 적었다.
- 받는 쪽: CSV를 보낸 뒤의 로그 확인을 티켓 17의 수용 기준에 더했다(17의 Blocked by가 08과 15를 거쳐 06과 11을 모두 잇는다).

남긴 것과 까닭:

- 옛 코드로 일부 질의를 잰 실행이 업그레이드 뒤 이어 돌면 최소 점수 단계가 그 질의를 놓침으로 센다: 평가 실행은 `main`에 아직 없어(`git cat-file -e origin/main:src/rag_engine/app/run_evaluation.py`가 실패) 어느 릴리스에도 실리지 않았고, `dev`를 설치해 평가 도중에 올린 경우에만 난다.
- 날수 정리의 지우기 직전 재확인을 지키는 시험: 고르기와 지우기가 어댑터 메서드 하나 안의 두 문장이라 사이에 끼어들 자리가 없다.
- 단계 이름의 문자열(냄새): 동작에 영향이 없다.
- `untagged` 거름은 범위 넘침이 아니다: 화면 그림 `.scratch/eval-screen/design/run.dc.html`의 실행 질의 거름에 "꼬리표 없음"이 있다.

다시 돌린 명령과 결과:

- 첫 커밋 시도에서 pre-commit의 검사 러너(`pytest`, `web`, `pyright` 등)는 모두 통과했고, 변이 표 검사(`tools/mutate.py --staged`)가 6건으로 막았다. 평가 코드의 줄을 옮기며 `evaluate_one_query_mutations.toml`의 다섯과 `run_evaluation_mutations.toml`의 하나가 원문을 잃은 것이라, 뜻은 그대로 두고 원문을 새 코드에 맞췄다.
- 원문을 맞춘 뒤 변이를 실제로 돌리니 "이어 돌 때 끝낸 질의를 다시 잰다"(`run_evaluation_mutations.toml` 3번)가 초록이었다. 리랭크 점수를 기록해 다시 쓰게 되어, 끝낸 질의를 다시 재도 리랭커 호출 수가 늘지 않아서다. `test_일시_실패한_평가는_다시_예약되고_끝낸_질의를_건너뛰어_잇는다`가 두 시도 사이에 점수 기록을 비우게 고쳤고 3번이 다시 빨갛다. 원문 대조(`--staged`)만으로는 잡히지 않는 구멍이었다.
- 평가 길을 지나는 표(`evaluate_one_query` 19, `run_evaluation` 20, `cancel_evaluation` 7, 검색 평가의 `eval_run` 11, `eval_misses` 13, `eval_full_run` 9)를 `tools/mutate.py`로 다시 돌렸다. 고친 3번을 다시 돌린 것까지 모두 기대대로다.
- 두 번째 커밋 시도는 전체 시험 10,021개 가운데 `tests/server/test_admin_evidence_check.py::test_거절_응답과_로그에_적은_글귀가_남지_않는다` 1개가 `http_request 이벤트가 4개 오지 않았다(3개)`로 실패해 막혔다. 이 브랜치에서 그 시험만 10번 돌려 1번 같은 글로 실패하는 것을 손으로 봤다(`uv run pytest <그 시험> -p no:cacheprovider`). `2026-12-29-0613-remaining-misses-and-kept-index-notice.md`가 변경 없는 `origin/dev`에서 같은 비율을 본 시험이라 고치지 않고 커밋을 다시 돌렸다. 다시 커밋하기 전에 합친 `origin/dev`(`9921b2e8`)에는 그 시험의 흔들림을 고친 변경(harness `evidence-check-log-test-flake`)이 들어 있다. 같이 들어온 `qdrant-search` 09가 잠금 차례에 색인 버전 행을 더해, `cleanup.py` 머리 설명의 충돌은 "색인 버전 행, 평가 실행 행" 순으로 합쳤다.

## PR 직전 리뷰

CodeRabbit CLI가 이 클라우드 환경에 없어(`which coderabbit`이 실패) 내장 `/security-review`와 `bug-perf-review`를 돌렸다(고정점 `9921b2e8`, 머리 `b438402c`).

보안 축: HIGH·MEDIUM 지적 없음. 새 조회 경로 둘은 `operate` 권한(관리자)만 부르고 같은 역할은 이미 문서의 조각을 읽을 수 있다. 완전 삭제 두 길이 같은 작업 단위에서 조각의 글을 비우고, 리랭크 점수의 기록에는 지문과 점수만 있다. 기대 근거의 글귀는 문서를 완전히 지워도 질의 사본에 남아 새 경로가 내는데, 관리자가 평가용으로 직접 적은 글이고 그 열은 이 티켓 전부터 있다.

버그·성능 축: Critical 0, Major 0, Minor 3(유효 2, 보류 1). 잠금 차례에서 서로 기다리는 길은 코드 읽기로 찾지 못했다고 보고했다. 약 93MB는 `out.txt`로 다시 셈해 맞았다고 보고했다.

- 고친다: `eval_run.py` 모듈 독스트링에 다시 읽기의 상한(세 번까지)이 빠졌다. 코드 파일이라 PR 봇 리뷰 반영과 같은 커밋에 싣는다. 티켓 11의 약 93MB에는 놓친 질의의 줄을 셈에 넣지 않았다고 덧붙였다.
- 남긴다: 옛 코드로 일부 질의를 잰 실행을 이어 끝내면 `min_score`가 낮게 나온다. 셀프 리뷰 때 남긴 것과 같은 지적이고 까닭도 같다.
- 남긴다(보류): 점수 기록 삭제가 500건 묶음마다 앞에서부터 다시 훑을 수 있다. `last_used_at`에 색인이 없다. 하루 한 번 도는 작업이고 채운 표에서 재지 않았다.
- `delete_expired`가 `not_started` 실행을 지우지 않는 것은 티켓 18의 수용 기준이 이미 든다.

## 봇 리뷰 (PR 323)

- claude-review(머리 `d52a924`): 지적 없음. PR 본문의 "계약 영향" 칸에 Docker Hub 이미지 태그 답이 없다고 적었다.
- CodeRabbit: PR을 연 때에는 무료 리뷰 한도에 걸렸고, 상태는 건너뜀이라 `tools/wait_ci.py`가 "리뷰가 요청되지 않았다"로 끝났다.
- CI는 `d52a924`에서 `verify`를 비롯한 검사가 모두 SUCCESS였다.

## 회고

후보 8개: 승인 6, 기각 2, 넘김 0. 이 세션에서 반영한 것은 없고 대기열에 적었다.

- 승인: 코드를 옮긴 뒤 변이 하나가 초록이 되었고 커밋의 검사는 원문 대조만 했다("시험" 앞의 "다시 돌린 명령과 결과"). 새 항목 `mutation-table-turns-green-unnoticed` 1회차.
- 승인: 셀프 리뷰의 두 서브에이전트가 스크래치패드의 같은 폴더를 써 결과가 섞였다. 새 항목 `review-subagents-share-scratch-folder` 1회차.
- 승인: 앞 PR의 병합 뒤 dev CI가 시간을 재는 시험 하나로 빨갰다(머리 절). 만료한 `load-time-assertion-margins`를 잇는 `timing-assert-tests-red-on-dev` 4회차.
- 승인: CodeRabbit의 한도 거절을 `wait_ci`가 "요청되지 않았다"로 냈다. `wait-ci-coderabbit-file-limit` 12회차.
- 승인: 프로브 독스트링의 거짓 문장과 명령 없는 "손으로 봤다"를 리뷰가 잡았다. `measured-claim-conditions-after-guideline` 50회차.
- 승인: CSV 로그 확인의 남은 일을 done인 티켓에만 적어 리뷰가 잡았다. `handoff-receiver-unwritten-at-implement` 6회차.
- 기각: `test_admin_evidence_check`의 흔들림은 harness `evidence-check-log-test-flake`가 이미 고쳤다.
- 기각: 일지의 거짓 문장("정하지 않은 자리만")은 리뷰의 주장 검증 목록이 잡는 것이라 리뷰가 제 몫을 했다.

## 다음

- `.scratch/eval-screen/issues/12-baseline-and-comparison-api.md`: 11이 병합되면 막는 것이 없다.
- 06(CSV)은 PR 305에서 진행 중이다. 06이 병합되면 08이 열린다.
