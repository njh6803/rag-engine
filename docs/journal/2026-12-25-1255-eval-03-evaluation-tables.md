# 2026-12-25 eval-screen 03: 평가를 저장할 표와 평가 세트의 관리 API

## 셀프 리뷰

고정점 `aa45f423`, 고친 파일 26개와 미추적 9개, 커밋 0개. pytest를 돌리기 전의 변경을 봤다.

### 표준 축

Critical 0, Major 0. 나머지는 Minor와 Nit이다.

고친 것:

- `test_작업의_종류는_여덟이다`가 거짓이 됐다. `열이다`로 바꾸고 새 종류 둘을 사례에 더했다.
- 내리기 시험 둘의 주석이 옛 머리 번호를 말했다.
- 저장소의 `rename`이 설명도 바꾸는데 이름과 예외의 독스트링이 어긋났다. `update`로 바꿨다.
- 없는 명세 절("평가 세트와 지식베이스", "오류 코드와 로그")을 인용했다. "평가 세트", "관리 API"로 바꿨다.
- 설정의 주석이 보관 날수의 대상에서 판정의 기록을 뺐다.
- 09 티켓의 메모가 "같은 실행의 같은 종류"를 "같은 실행"으로 적었다.
- 설명의 검사는 `knowledge_base_checks.checked_description`을 쓰고 사본을 걷었다.
- 지운 세트를 기준으로 이어 읽는 시험을 더했다.
- 업그레이드 원고의 "질의를 넣는 기능은 아직 없다"는 뒤 티켓이 같은 릴리스에 실리면 거짓이라 뺐다.
- Nit 셋(행 수를 담은 `tables` 변수, 판정 작업이 빠진 시험, 탭도 거절하는데 줄 바꿈만 적은 API 설명).

남긴 것: 없다.

### 명세 축

Critical과 Major 표시는 없었다. 빠진 것 셋(하나는 약함, 하나는 가벼움), 틀린 것 다섯, 전이의 교차를 냈다. 범위 넘침은 없다.

고친 것:

- 판정이 끝난 때를 담을 칸이 없었다(명세 "그때의 설정" 탭의 판정 줄). `eval_runs.judgment_finished_at`을 더했다. 뒤 티켓은 마이그레이션을 더하지 않는다.
- 판정에서 뺀 조각의 표시가 없었다. `eval_run_hits.judgment_excluded`를 더했다. 명세가 칸을 적지 않은 것을 더한 판단이다.
- 평가 설정 둘이 0을 거절하는 시험을 더했다.
- `ports.py` 머리말이 작업 단위의 포트를 "일곱뿐"이라 했다. 여덟으로 고쳤다.
- 나머지 틀린 것 넷은 표준 축의 지적과 같아 이미 고쳤다.
- 작업 재예약의 겹침 메모가 09에만 있었다. 23에도 적었다.

남긴 것: 없다.

## 시험의 빨강과 초록

중재 세션에서 차례를 받아 두 번 돌렸다. 시험 DB는 45433에 자기 compose 프로젝트(`rag-engine-eval03`)로 띄우고 끝나면 내렸다.

- 첫 차례(13:07~13:10): 초록 확인이 8 failed, 442 passed였다. `server/problems.py`에 새 코드 둘의 HTTP 상태와 제목이 없어 404와 409가 500으로 나갔다. 넣었다. 화면의 말 시험은 9 passed였다. 빨강 확인은 돌지 않았다. 고치기 전 `src` 사본을 `PYTHONPATH`로 끼웠는데 `conftest.py`가 다른 체크아웃의 코드라며 멈췄다.
- 둘째 차례(13:45~13:49): 고치기 전 커밋의 사본(자기 `.venv`)에 새 시험과 `openapi.json`만 얹어 93 failed, 252 passed. `test_migrations_evaluation.py`의 시험 함수 25개와 `test_admin_evaluation_sets.py`의 17개는 모두 실패에 들었다. 고친 코드에서는 `test_admin_evaluation_sets.py`, `test_permission_table.py`, `test_problems.py`가 47 passed.

첫 차례에 `test_problems.py`를 고르지 않았다. 코드 목록을 더할 때 닿는 시험이라 둘째 차례에 넣었다.

## PR 직전 리뷰

`coderabbit-review` 서브에이전트. CodeRabbit CLI 0.7.5가 `--base origin/dev`로 `review_completed`를 냈고 지적은 0건이다. `Plan: Free`, `Seat: not assigned`. 커밋 전의 수정 파일과 미추적 파일 38개가 모두 리뷰한 목록에 있었다. 고친 것과 남긴 것은 없다.

## 커밋

- 첫 시도(14:06~14:35)는 실패했다. `pnpm -C web verify`(2071 passed)와 셀프 리뷰 뒤에 더한 시험 둘의 변이 2건은 기대대로였다. pre-commit의 전체 시험이 1 failed, 8994 passed였다. `test_deploy_guide.py`가 `.env.example`의 새 환경 변수 둘이 설치 안내에 없다고 냈다. 안내 3-1에 한 문장을 적고 17 티켓에 메모했다.
- 같은 시도에서 변이 표 확인(`tools/mutate.py --staged`)도 실패했다. `backup_worker_mutations.toml`의 "백업 종류를 먼저 꺼내는 묶음에서 뺀다"가 `NON_INDEX_JOB_KINDS`의 닫는 괄호까지 원문으로 적어, 종류를 더하자 원문이 0번이 됐다. 괄호를 빼고 두 줄만 남겼다. 뺀 것(`JobKind.BACKUP`)은 같다.
- 시도 전에 `origin/dev`가 `545ace81`(core 17)로 움직여, 커밋이 없던 브랜치를 그 위로 올렸다. `job_queue.py`는 서로 다른 자리를 고쳤다.
- 둘째 시도(15:01~15:27)는 통과해 `5553f9d7`이 됐다. 설치 안내 시험 14 passed, 고친 변이 1건은 기대대로 빨강, pre-commit은 `pytest` 1379초와 `web` 644초를 포함해 모두 통과했다.

## CI와 봇 회차

PR #269(`dev`), 헤드 `5553f9d7`.

- CI의 `python` 잡이 시험 하나로 실패했다(`1 failed, 8992 passed`). `test_worker가_알림으로_깨어나_작업을_처리하고_종료_신호에_나간다`가 색인 작업 둘을 보고 60초를 기다리다 끝났다. 대기열 `worker-command-test-two-index-jobs`와 같은 문구다. 그 항목은 이 PR보다 앞서 문서만 바꾼 PR에서 났고, 이 PR이 바꾼 인덱스 조건은 색인 작업에 닿지 않는다. 시험은 고치지 않고 `gh run rerun 51739675504 --failed`로 실패한 잡만 다시 돌렸다.
- claude-review는 지적이 없었다.
- CodeRabbit 첫 회차는 Minor 하나였다. 이름이나 설명에 짝 없는 서로게이트(`\ud800`)를 보내면 422가 아니라 500이 난다. 요청 검증을 지나 저장할 때 `UnicodeEncodeError`가 나는 것을 불러 봐서 확인했다. 고쳤다. `resource_names`의 이름 다듬기와 설명 검사가 `Cs` 범주를 거절한다. 그룹과 지식베이스도 같은 함수를 써 두 곳도 500 대신 422가 된다. 저장에 성공하던 요청은 바뀌지 않는다.
- 고친 것의 시험: `test_resource_names.py`와 `test_admin_evaluation_sets.py`가 64 passed. 검사를 뺀 변이 2건(이름, 설명)은 기대대로 빨갰다.
- 다시 돌린 `python` 잡의 결과는 `success`다.

## 회고

후보 여섯을 냈다. 회차를 더한 것 둘, 새 항목 하나, 기각 셋, 넘김 없음. 이 세션에서 바로 반영한 것은 없다. 만료할 항목은 없었다.

- **변이 표의 낡은 원문이 전체 pytest가 다 돈 뒤에야 막혔다.** 회차(열린 항목이 처방한 사건). 대기열 `precommit-mutations-after-tests` 18회차.
- **작업자 시험이 CI에서 색인 작업 둘을 보고 실패했다.** 회차. 대기열 `worker-command-test-two-index-jobs` 2회차.
- **요청의 글 칸에 짝 없는 서로게이트를 보내면 500이 났다.** 승인(사건은 PR 봇의 지적, 층은 `tests/server/`의 시험, 되돌림은 PR 하나). 더하는 것이고 첫 번째라 새 항목 `request-text-surrogate-500` 1회차. 제품 쪽은 이 PR에서 평가 세트, 그룹, 지식베이스의 이름과 설명을 고쳤다.
- **새 환경 변수가 설치 안내에 없었다.** 기각. 있는 시험(`test_deploy_guide.py`)이 잡았다.
- **새 오류 코드에 HTTP 상태가 없었다.** 기각. 있는 시험이 잡았다.
- **새 시험의 빨강 확인을 `PYTHONPATH` 사본으로 하려다 멈췄다.** 기각. `conftest.py`의 가드가 그 자리에서 막았다.

## 다음

- eval-screen에서 지금 막는 티켓이 없는 것은 01(`01-document-ratio-and-document-only-evidence.md`)과, 이 PR이 병합되면 풀리는 04(`04-evaluation-query-api.md`)다. 뒤의 티켓은 마이그레이션을 더하지 않는다.
- 다른 요청의 글 칸(수집 API의 칸, 검색 질의, 계정과 토큰의 이름 등)이 짝 없는 서로게이트를 받으면 500이 나는지는 재지 않았다(대기열 `request-text-surrogate-500`).
- 평가·판정 작업의 재예약이 같은 실행의 대기 작업을 보지 못하는 것은 09와 23의 `## Comments`에 있다. 지금은 그런 작업을 넣는 길이 없다.
- 주 체크아웃 미갱신: 루트는 dev
