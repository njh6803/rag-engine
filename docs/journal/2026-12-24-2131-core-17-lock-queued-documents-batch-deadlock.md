# core 17: 대기 작업 잠금의 묶음 사이 교착을 확정하고 고친다 · 2026-12-24

`next-session` 지시문으로 연 세션이다. 브랜치 `feature/17-lock-queued-documents-batch-deadlock`는 `origin/dev`(`aac3d5dc`)에서 땄고 워크트리 `.claude/worktrees/17-lock-queued-documents-batch-deadlock`에서 했다. 티켓은 `.scratch/core/issues/17-lock-queued-documents-batch-deadlock.md`다.

## 구현

- **교착을 확정했다.** 문서 둘의 문서 ID 순서와 대기 작업 ID 순서를 반대로 두고, 제3의 연결이 앞 문서의 작업 행을 쥔 채 두 호출을 차례로 기다리게 한 뒤 놓는 시험을 먼저 썼다. 고치기 전 코드에서 `TransientFailure`로 빨갛고, 테스트 PostgreSQL 로그에 `deadlock detected`와 `ORDER BY jobs.id FOR UPDATE` 두 문장이 서로를 기다린 것이 남았다(로그를 손으로 봤다). 호출 쪽은 재색인 시작(묶음으로 나눠 잠금)과 맞추기 작업의 둘째 일(한 문장)의 모양이다.
- **고친 것.** `lock_queued_documents`가 넘겨받은 문서 ID를 정렬해 묶고, 문장 안에서도 `jobs.document_id` 순으로 잠근다. 문서마다 대기 작업은 하나뿐이라 그것이 대기 작업 행의 전체 순서다. 묶음을 없애는 길(배열 파라미터 한 문장)은 고르지 않았다. 티켓이 묶음을 전제로 순서를 고치라고 했고 고침이 작다.
- **시험.** 어댑터 시험 둘. 첫째는 위 겹침(고치기 전 빨강). 둘째는 문서 ID를 섞어 넘긴 호출로, 고치기 전에도 초록이고 정렬을 빼면 빨갛다(변이로 봤다).
- **변이 표.** `.scratch/core/probes/reindex_mutations.toml`의 묶음 변이 원문을 새 변수 이름으로 옮기고, 문장 안 순서를 되돌리는 변이와 정렬을 빼는 변이를 더했다. 그 표의 15·16·17번을 돌려 셋 모두 기대대로 빨강이었다.
- 관련 시험 다섯 파일(`test_job_queue.py`, `test_reindex.py`, `test_reconcile_knowledge_base.py`, `test_reindex_crossings.py`, `test_reindex_locking.py`)이 56건 초록이다. `ruff`, `pyright`, `lint-imports`가 초록이다.

## 셀프 리뷰

`/code-review`, 고정점 `origin/dev`(base `aac3d5dc`, 고친 파일 4, 커밋 0, 미추적 1).

### 표준 축

`ruff`, `pyright`, `lint-imports` 초록. pytest는 돌리지 않았다.

- **고친다(Major).** 17번 변이의 표지 `TransientFailure('…')`는 `mutate.py --check`가 호출 한 토막 꼴이라고 거부한다(exit 2). 그대로면 커밋이 막힌다.
- **고친다.** 16·17번 표지의 `TransientFailure`는 모든 일시 실패라 교착인지 가르지 못한다. 시험의 실패 값에 번역 전 SQLSTATE를 싣고 표지를 그것으로 바꾼다.
- **고친다.** `_wait_for_lock_waiters`가 `tests/support/reindex.py`의 `lock_waiters`와 같은 SQL이다.
- **고친다.** `_lock_overlapping` 독스트링의 "행 잠금은 기다리기 시작한 순서로 얻으므로"가 근거 없는 보편 주장이다.
- **고친다.** `job_queue.py` 주석의 "서로 기다렸다"가 운영에서 실제 일어난 일처럼 읽힌다.
- **고친다(Nit).** 변이 표 머리 주석에 core 17의 변이가 섞인 것을 적는다. 티켓의 `tests/app/test_reindex_locking.py`는 `tests/adapters/`에 있다.
- 맞는 것으로 확인된 것: 문서마다 대기 작업 하나(부분 유일 색인), 일지의 "56건", 변이 번호, 옛 주석의 말이 살아 있는 문서에 남지 않은 것.

### 명세 축

본 모델 상속. DB는 돌리지 않았다. 범위를 넘은 것은 없다고 했다.

- **넘긴다.** `lock_queued_documents` 뒤의 `enqueue`가 전체 순서 밖에서 행을 잡아, 교착하는 길이 둘 더 있다(보고는 코드를 읽어 세웠다). 문서 X<Y일 때다. (1) 맞추기 작업이 대기 중인 Y를 잠근 뒤 수집이 X의 작업을 커밋하고, 재색인 시작이 X를 잠그고 Y를 기다리는데 맞추기의 `enqueue(X)`가 재색인을 기다린다. (2) 그룹 옮기기가 X의 작업을 넣고(미커밋), 맞추기가 Y를 잠근 뒤, 옮기기의 `enqueue(Y)`와 맞추기의 `enqueue(X)`가 서로 기다린다. 판정: 둘 다 이 변경 전부터 있었고 장치가 다르다(`enqueue`의 순서, 곧 부르는 쪽의 설계). 이 PR에서 고치지 않고 후속 티켓을 만든다. 주석과 PR 본문에는 남는 길이 있음을 적는다.
- **고친다.** 티켓의 "맞추기 작업과 재색인 시작 각각에서 이것이 실제로 안전하게 수습되는지도 시험이 보여야 한다"를 채우는 시험이 없다. 두 쪽의 수습 시험을 더한다.
- **고친다.** 주석의 "서로 기다렸다"를 일반 서술로 바꾸고, 옛 주석에 있던 수습 안내(일시 실패로 번역)와 남는 `enqueue` 교착을 적는다.
- **고친다.** 티켓의 `tests/app/test_reindex_locking.py` 경로.

반영한 것.

- 표준 축: 어댑터 시험의 실패 값을 `실패 <SQLSTATE>`로 내고 16·17번 표지를 `실패 40P01`로 바꿨다. `lock_waiters`가 엔진을 받게 해 두 곳이 함께 쓴다. `_lock_overlapping` 독스트링은 잠금 순서를 전제로 적었다. 변이 표 머리 주석을 고쳤다.
- 남는 교착 두 갈래는 후속 티켓 `.scratch/core/issues/20-enqueue-order-deadlock.md`로 적었다. 19번은 옆 워크트리 `18-nested-table-text`가 커밋하지 않은 티켓이 이미 쓰고 있어 건너뛰었다(파일 목록을 손으로 봤다).
- 명세 축: 작업 단위를 커밋 직전에 일시 실패시키는 `FailingCommitUnitOfWork`를 더하고, 재색인 시작과 맞추기 작업의 수습 시험을 하나씩 썼다. 실제 교착을 내는 시험이 아니라 어댑터가 교착에서 올리는 것과 같은 예외를 던지는 시험이다(교착이 그 예외가 되는 것은 `test_postgres_error_translation.py`가 잰다). 시험을 코드 뒤에 썼으므로 작업 단위가 문장마다 커밋하는 변이 둘을 변이 표에 더했다.

## 재실행과 커밋

커밋 전에 `origin/dev`(`467ee2bd`)를 fast-forward로 받았다. 들어온 커밋 셋은 이 브랜치가 고친 파일과 겹치지 않는다. 그 가운데 #266이 "커밋 직전의 손 전체 시험"을 뺐으므로, 전체 pytest는 커밋의 pre-commit에 맡긴다.

- 전용 compose 프로젝트 `rag-engine-test-17`(45437 포트)에서 관련 시험 파일 열 개가 112건 모두 초록이다(145초).
- 변이 표의 15·16·17·18·19번이 모두 기대대로 빨강이다. 16·17번은 `실패 40P01` 표지로, 18·19번은 롤백 시험의 assert 문구로 확인됐다.
- 반영 뒤의 `ruff check`, `ruff format --check`, `pyright`, `lint-imports`, `mutate.py --check`는 초록이었다(dev를 받기 전).
- 첫 커밋 시도는 pre-commit의 pytest에서 하나가 실패해 멈췄다(8880 통과, 1 실패). 실패한 것은 `tests/app/test_create_backup.py::test_백업이_도는_동안_작업_담당_기록의_기한이_늘어난다`이고, 0.6초를 기다린 뒤에도 `leased_until`이 처음 값 그대로였다. 단독으로는 통과했다(1.23초). 이 시험의 경로는 이번에 고친 `lock_queued_documents`를 부르지 않는다(호출하는 곳은 `reindex.py`와 `reconcile_knowledge_base.py`다). 나눠 도는 부하에서 갱신이 늦은 것으로 보지만 따로 재지는 않았다. 시험은 고치지 않고 커밋을 한 번 다시 시도했다.
- 두 번째 시도(03:19~03:36)도 같은 시험 하나가 같은 값으로 실패했다(8880 통과, 1 실패). 허용받은 재시도가 한 번이어서 DB를 내리고 슬롯을 반납했고, `CLAUDE.md` 작업 규약 6에 따라 diagnosing-bugs 스킬을 따랐다.
- **실패하는 기제.** 시험의 가짜 시계는 첫 호출이 0초라 첫 갱신이 처음 기한과 같은 값을 쓴다. 그래서 0.6초 안에 갱신이 두 번 끝나야 초록이다. 일회용 스크립트(스크래치패드의 `lease_repro.py`, 커밋하지 않음)로 진짜 `_keep_lease`를 가짜 저장소 위에서 돌리니, 갱신 한 번이 0.15초까지면 초록이고 0.25초와 0.4초에서는 실패와 같은 값(기한 0.3 그대로)이 났다. 전체 실행에서 갱신 한 번이 실제로 몇 초 걸렸는지는 재지 않았다.
- dev의 CI(`467ee2bd` 푸시 실행, Ubuntu)는 성공이었다. 일지를 grep해 이 시험이 전에 실패했다는 기록은 찾지 못했다.
- 이 시험은 이번 티켓의 것이 아니다. 실패한 시험은 고치지 않고 멈춰 보고한다는 원칙 I에 따라, 고칠지와 어디서 고칠지를 사용자에게 묻고 멈췄다. 커밋은 아직 없고 변경은 모두 스테이지에 있다.
- 사용자가 이 브랜치에서 시험을 고치는 길을 승인했다. 고정 `sleep(0.6)`을 기한 값이 바뀔 때까지 0.05초마다 보는 반복(최대 600번)으로 바꿨고, 단언은 그대로다.
- `origin/dev`가 `aa45f423`(#264)으로 나가 있었다. 그 커밋도 `job_queue.py`를 고쳐서, 내 변경을 패치로 저장하고 되돌린 뒤 fast-forward하고 `git apply --3way`로 다시 얹었다(충돌 없음). `lock_queued_documents`를 부르는 곳은 두 곳 그대로다.
- 고친 시험의 확인(45437의 전용 DB). 그대로 세 번 모두 통과했다. `_extend`에 0.3초 지연을 잠깐 넣으면 옛 시험은 전체 실행과 같은 값(기한 0.3 그대로)으로 실패하고 새 시험은 통과했다. `extend_lease` 호출을 뺀 변이에서는 새 시험이 같은 단언으로 실패했다(36초). 두 임시 변경은 되돌렸다. 이 시험 변경은 셀프 리뷰 뒤에 한 것이라 PR 직전 리뷰에서 본다.
- 세 번째 커밋 시도가 모든 검사를 지나 `1a40d2cb`가 됐다(26분).

## PR 직전 리뷰

- `coderabbit-review`(CLI 0.7.5, `--base origin/dev`, 스테이지의 파일 11개): `review_completed`, 지적 0건. 좌석 상태는 `Seat : not assigned`(`Plan : Free`)였다. CLI 축이 돌았으므로 대체 둘은 돌리지 않았다.
- 같은 서브에이전트가 백업 기한 시험 변경을 코드를 읽어 확인했고 문제를 찾지 못했다(CodeRabbit의 판정이 아니라 서브에이전트가 읽은 것이다). 고친 것과 남긴 것은 없다.

## 회고

후보 5건을 냈다. 승인 0, 기각 4, 넘김 0, 일지에만 1.

- **일지에만.** 백업 기한 시험이 전체 실행에서만 실패해 커밋 두 번(각각 18분 안팎)을 버렸다. 부하에서만 빨간 시간 시험은 닫힌 항목 `token-expiry-test-load-margin`이 위험을 받아들인 종류이고, 새 사례는 일지에만 적고 다시 묻지 않기로 되어 있었다(2026-11-15 사용자 결정, 일지 `2026-11-14-2150-release-image-after-agent-os.md`). 이번 세션은 그 결정을 놓치고 고칠지를 물었고, 사용자가 이 사례를 고치는 것을 승인해 고쳤다. 그 승인은 이 시험 하나에 대한 것이고 종류를 다시 연 것이 아니다.
- **기각.** 변이 표의 표지를 호출 꼴로 적어 `mutate.py --check`가 거부했다. 이미 있는 검사가 커밋 전에 잡았다.
- **기각.** 수습 시험 누락(명세 축), 근거 없는 보편 주장과 중복 도우미(표준 축). 리뷰가 제 몫을 한 것이다.
- **기각.** `ruff`·`pyright` 실패, 긴 heredoc과 파이프 훅, `.env`에 닿는 Grep glob 거부. 이미 있는 검사와 훅이 그 자리에서 알렸다.
- **기각.** `coderabbit-review` 정의의 명령에 `--base`가 없어 서브에이전트가 더해 돌렸다. 빠진 탓에 난 사건이 없다(기본 기준이 무엇인지는 재지 않았다).

만료: `ui-fixtures-diverge-from-server-shape`(승인 줄의 가장 늦은 날짜 2026-12-10)를 닫았다.

## 다음

- core에 `ready-for-agent` 티켓이 둘 남았다. 19(`.scratch/core/issues/19-docx-wrapped-text.md`)와 이번에 만든 20(`.scratch/core/issues/20-enqueue-order-deadlock.md`)이다. 둘 다 막는 티켓이 없으면 나란히 열 수 있다.
- core 20은 이번에 고친 `lock_queued_documents` 밖에 남은 교착 두 갈래다. 코드를 읽어 세운 의심이라 시험으로 먼저 확정한다.
- 출시 조건은 차 있지 않다(`origin/main`에 없는 끝 줄 커밋이 없다, 2026-12-25).
