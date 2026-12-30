# 2026-12-30 eval-screen 23: LLM이 검색 결과의 관련성을 판정한다

## 구현하며 정한 것

- 판정의 상태와 작업의 ID, 모델, 지시문의 버전은 실행 행에, 판정값과 "뺀 조각" 표시는 조각의 줄에 둔다(칸은 0012 마이그레이션에 이미 있다). 마이그레이션은 더하지 않았다.
- 작업자 유스케이스는 `app/judge_evaluation.py`다. 판정기의 재시도와 거절 연속 규칙은 명령줄 도구의 `judge_with_retries`, `JUDGE_CONCURRENCY`, `PERMANENT_STREAK_LIMIT`를 함께 쓴다.
- 판정기의 실패 갈래(답 없음, 인증 실패, 사용 한도 초과, 그 밖의 거절)는 `JudgeRejected`, `JudgeUnavailable` 예외가 든다. 일시 실패의 갈래는 `settle_transient_failure`를 거쳐 실행에 적는다.
- `IndexDocumentDeps.judge`는 그대로 두고 `judge_identity`(모델, 지시문의 버전)를 옆에 더했다. 감싸는 타입을 두면 작업자 조립 시험(`test_worker_assembly.py`)을 고쳐야 해서다.

## 검사에서 본 것

- 새 규칙으로 고친 오류 코드 시험 5개가 구현 전에 빨강이었다. 옛 규칙("판정 칸은 받지 않는다")을 못 박은 시험 둘은 이 티켓이 그 칸을 여는 것이라 새 규칙으로 바꿨다.
- 브라우저 장면 20개 가운데 19개 통과. 1개(원본 내려받기)는 컨테이너의 로캘이 비어 한글 파일 이름이 `download`가 된 것이고, `LANG=C.UTF-8`로 그 파일만 다시 돌려 5개가 모두 통과했다.

## 셀프 리뷰 보고: 표준 축

확실한 위반:

1. `upgrade/evaluation-judgment.md`의 서버와 작업자 설정이 다를 때를 적은 문장(Major): `_claim`은 모델 이름과 지시문 버전만 견준다. URL이나 키가 달라도 그대로 돈다.
2. 같은 파일의 판정이 도는 조건을 적은 문장: `_queue_or_skip_judgment`는 작업자 설정만 본다. 서버에서 설정을 뺀 뒤에도 `judge`를 켠 일정은 판정을 돈다.
3. 같은 파일 "칸과 경로를 더한 것이라": `running_evaluations`·`waiting_evaluations`는 뜻도 바뀐다. PR 제목 `!`를 확인할 것.
4. `app/cleanup.py` 머리말의 지우기 전에 보는 단계를 적은 문장과 단계 목록에 판정 기록이 없다.
5. `tests/app/test_worker_assembly.py:45`의 독스트링이 판정기를 쓰는 작업이 아직 없다고 적었다.
6. `tests/support/judgment_world.py` "`failures`는": 인자 이름은 `fail`이다.
7. `domain/errors.py`의 `EVALUATION_CLOSE_CODES`, `RESTORE_CLOSE_CODES` 주석과 `processing._finish` 주석에 판정이 빠졌다.

CODING_STANDARDS.md: 출력 인자(`_judge_one`·`_recheck`·`_exclude`·`_save`가 `progress`를 고친다), 불리언 칸과 인자(`_Progress`, `StartRequest.judge`, `reset_verdicts`, `create(judge: bool)`), CQS(`_recheck`가 읽으면서 쓴다).

냄새(판단 사항): `judge`/`judge_identity`/`judge_configured` 묶음, `JudgeIdentity` 조립 중복, `last_rank` 식 중복, 판정 가능 확인 뒤 처리 중복, 시험의 `StartRequest(judge=True)` 블록 반복, `finish_judgment(category: str)`, 작업 종류 분기 흩어짐, `_evaluate`·`return_evaluation`이 판정도 다루는 이름.

## 셀프 리뷰 보고: 명세 축

- (a1) 판정이 끝난 때(`finished_at`)가 응답에 없다(spec 493행 "판정 끝남(모델 이름, 끝난 때)").
- (a2) "판정이 도는 짝의 다음 회차" 시험이 일정 회차가 아니라 손 시작을 부른다. 일정의 `judge`가 실행에 넘어가는지 보는 시험이 없다.
- (a3) 날수 정리와 걸기의 겹침 시험이 없다("판정이 걸린 실행이 남거나 요청이 404").
- (b), (c) 지적 없음.
- (d1) 취소·삭제와 보내기 전 확인의 교차: `_exclude` 뒤 `abandoned`가 서도 `eligible`을 돌려줘 요청 하나가 더 나간다.
- (d2) `saved_result_count`가 뺀 조각의 판정값을 세지 않아, 이어 돈 시도가 새로 저장해도 "나아가지 않음"이 될 수 있다.

## 셀프 리뷰 반영

- 고친다: 표준 1(Major), 2, 3, 4~7, 명세 (a1)~(a3), (d1), (d2), 출력 인자(`progress`를 클래스의 상태로), 불리언 칸(`_Progress`는 열거, `reset_verdicts`는 메서드 분리, `create(judge)`는 `Switch`), CQS(`_recheck`), `last_rank` 중복, `category: str`.
- 남긴다(Minor): `StartRequest.judge`가 불리언인 것은 `EvaluationRun.rerank`, `EvaluationSchedule.rerank`와 같은 꼴이라 둔다. `judge`/`judge_identity` 묶음, `JudgeIdentity` 조립 두 곳, 작업 종류 분기, `return_evaluation`의 이름은 둔다(`EVALUATION_JOB_KINDS`가 판정까지 "평가 작업"으로 센다).
- 반영하며 새로 쓴 사실 문장(PR 직전 버그 리뷰가 밀 주장): 업그레이드 원고의 "걸 수 있는지는 서버의 설정으로, 판정을 도는 것은 작업자의 설정으로 정해집니다. 작업자의 모델 이름이 서버와 다르면 판정은 요청 없이 `evaluation_settings_changed`로, 작업자에 설정이 없으면 `judge_not_configured`로 실패합니다.", "그 밖에는 이 기능이 질의와 조각의 글을 설치 밖으로 보내지 않습니다.", `count_verdicts`의 "한 판정 작업이 도는 동안에는 줄지 않아".

## 반영 뒤에 다시 본 것

- 새로 더한 시험 가운데 4개(취소와 보내기 전 확인의 교차, 뺀 조각과 시도 횟수, 일정 API의 새 모양, 끝난 때)는 고치기 전에 빨강, 고친 뒤 초록이다. 날수 정리와 걸기의 겹침 시험 2개는 처음부터 초록이었고 아래 변이로 빨강을 봤다.
- 영향받는 시험 1233개 통과. ruff, ruff format, pyright, lint-imports, 타입 우회 검사, `pnpm -C web verify` 통과.
- 변이 표 `.scratch/eval-screen/probes/judgment_mutations.toml`의 9개가 모두 표지까지 기대대로 빨강이다.

## 첫 커밋 시도가 거절한 것

pre-commit의 전체 테스트(10,671개 통과, 1개 실패, 36분 52초)와 변이 표 검사가 커밋을 거절했다.

- `judge_with_retries`의 반환이 `bool | None`이었다(`check_instructions`). 보내지 않은 것을 `SendWithheld` 예외로 알리고 반환을 `bool`로 뒀다.
- 내 변경이 다른 변이 표 셋의 원문 5곳을 옮겼다(`cancel_evaluation` 2, `run_evaluation` 2, `eval_judge` 1). 새 코드에 맞춰 고치고 `--since origin/dev`로 그 5개를 돌려 모두 기대대로 빨강을 봤다.
- 내 변이 표의 표지 4개가 pytest가 단언을 풀어 쓴 줄이었다. 시험의 단언에 메시지를 달고 표지를 그 문구로 바꾼 뒤 표 전체 9개가 기대대로 빨강이었다.
- 인용 대조 경고 4건은 위 표준 축 보고가 고치기 전의 문장을 따옴표로 옮긴 것이라, 따옴표 대신 무엇을 적은 문장인지로 바꿨다.

## PR 직전 리뷰: 버그·성능 축

CodeRabbit CLI가 설치돼 있지 않아 `bug-perf-review` 서브에이전트를 돌렸다(기준 4844ad0e, 62개 파일, 유효 2건, 오탐 2건).

- [Major] `judgment_record_store.py`의 `save`가 모든 쌍을 INSERT 한 문장에 실었다. 행마다 바인드 파라미터가 7개라 9,362쌍을 넘으면 psycopg의 한도(65,535)를 넘고, 일시 실패 `database_unavailable`로 보여 시도를 다 쓴 뒤 그 판정이 늘 실패한다.
- [Major] 업그레이드 원고의 "작업자의 설정이 다르면 실패한다"는 문장이 `judge`로 걸어 둔 판정에는 틀렸다. 그 판정은 작업자의 모델로 줄을 서고, 작업자에 설정이 없으면 건너뛴다.
- 오탐 2건: 남은 쌍이 다섯 개보다 적고 모두 거절되면 끝남이 되는 것(명세의 "연이어 다섯 번" 그대로), 판정을 실패로 끝내기로 한 뒤 다른 요청의 재시도가 나가는 것(요청마다 세 번으로 끝나고 보낼 때마다 다시 확인한다).

고친 것:

- 판정 기록의 `save`와 `find`를 1,000쌍씩 나눠 보낸다. 실행 저장소의 `set_verdicts`, `mark_judgment_exclusions`, `read_judgment_candidates`는 조각 ID를 배열 파라미터 하나로 보낸다. 33,000쌍과 66,000줄로 부르는 시험이 고치기 전에 `TransientFailure`로 빨강이었고 고친 뒤 초록이다.
- 업그레이드 원고의 문장을 API로 건 판정과 `judge`로 걸어 둔 판정으로 나눠 적었다.
- 남긴 것: 없음.

## PR 직전 리뷰: 보안 축

내장 `/security-review`(범위 `origin/HEAD`=`origin/dev`부터, 8b21deff)를 돌렸다. High·Medium 지적 없음(읽어서 판정했고 실행으로 재현하지는 않았다). 따라간 것은 새 경로 둘의 권한, 보내기 전의 허용·접근 그룹 확인(다시 보낼 때 포함), 로그·작업 기록·응답에 글이 실리는지, API 키, 새 SQL, 화면의 고정 문구다.

참고(지적으로 세지 않음): 판정기에 보내는 글은 평가 때 저장한 조각의 사본이다. 원천에서 고쳐 다시 색인해도 문서를 지우지 않았으면 옛 글이 나간다. 지운 문서와 그룹에서 빠진 문서는 걸러진다. 티켓 23의 "글이 비워진 조각은 보내지 않는다"는 지운 문서를 말하므로 그대로 둔다.

## PR 봇 리뷰 (PR #348, 첫 회차)

claude-review: Minor 3건, Nit 1건. CodeRabbit: Minor 3건(인라인 2, 덧붙임 1). Critical·Major는 없다.

고친 것:

- CodeRabbit "제외 처리가 끝난 뒤 전송 조건을 다시 확인하세요": 뺀 줄을 적는 사이에 허용을 끄면 요청 하나가 더 나갔다. 셀프 리뷰에서 고친 것은 취소만 막았다. 새 시험이 "허용을 끈 뒤에 보낸 요청의 수: 1"로 빨강이었고, 뺀 줄을 적은 뒤에는 실행·허용·문서를 다시 읽게 고쳤다. 변이 하나를 더해 표 10개가 모두 기대대로 빨강이다.
- CodeRabbit의 시험 장벽: 동시 요청이 줄면 시험이 멈추므로 `gather_at`이 60초만 기다린다.
- claude-review의 Nit(`claude_judge.py` 머리 설명의 줄바꿈).
- 머리 5b452736의 CI `python` 잡이 시험 하나로 빨갰다(`test_뺀_조각이_생긴_시도도_…`, 판정 수 3 != 4). 복지 쌍의 실패가 먼저 끝나면 남은 쌍을 더 보내지 않는데(의도한 동작) 시험이 늘 넷이 끝난다고 가정했다. 다른 요청을 0.5초 늦춰 같은 실패를 재현했고, 단언은 그대로 두고 복지 쌍의 실패를 나머지 넷이 저장된 뒤로 고정했다. 로컬의 전체 실행에서는 통과하던 것이다.

남긴 것과 이유:

- `get_evaluation_run`이 실행 상태와 판정 집계를 두 문장으로 읽는 것: 그 사이에 다시 판정을 걸면 응답 하나가 어긋나 보이고 다시 조회하면 사라진다. 저장되는 값은 없다.
- `_recheck`의 CQS, `_halted()`, `judge`의 불리언, `JudgeIdentity` 조립 두 곳: PR 코멘트에 이유를 남겼다.

## 회고

후보 6건: 승인 3(모두 회차), 기각 3, 넘김 0. 새 대기열 항목은 없고 이 PR에서 반영한 것도 없다. 만료할 항목은 없었다.

- 승인(회차): 값싼 검사(변이 표, `check_instructions`)의 실패가 전체 `pytest` 36분 뒤에야 보였다. `precommit-mutations-after-tests` 24회차.
- 승인(회차): 반영하며 새로 쓴 업그레이드 원고의 문장이 틀렸다. `review-fix-sentence-wrong-after-rule` 55회차.
- 승인(회차): 클라우드 컨테이너의 빈 로캘로 브라우저 장면 하나가 실패했다. `cloud-container-no-locale` 2회차.
- 기각: 한 문장 파라미터 한도 초과는 PR 직전 리뷰가 제 몫으로 잡았다.
- 기각: 뺀 줄을 적은 뒤의 허용 재확인은 PR 봇 리뷰가 제 몫으로 잡았다.
- 기각: 인용 대조 경고는 이미 있는 검사가 그 자리에서 알렸다.

## 다음

- eval-screen 14(결과 화면)와 19(확인 필요 API)는 각각 다른 클라우드 세션이 맡고 있다(제목 `feature/14-result-screen`, `feature/19-drop-and-failure-attention-api`). 이 티켓 뒤에 막힘이 풀리는 eval-screen 티켓은 지금 없다. 14가 병합되면 15가, 16과 19가 끝나면 20이, 20과 이 티켓이 끝나면 24가 풀린다.
- 티켓 24가 이어받을 것: 판정 값은 실행 하나를 읽는 응답에만 있고, 지금 화면의 삭제 창은 도는 판정을 "대기 중인 평가"로 보이며 그 창의 취소는 `evaluation_not_running`으로 실패한다(티켓 24의 Comments).
- 다른 기능에서는 qdrant-search 14(재색인이 사본을 기다린다)가 막힌 것이 없다.

