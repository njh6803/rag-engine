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
