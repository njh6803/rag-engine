# core 20: 작업을 넣는 순서 때문에 남은 교착 두 갈래를 확정하고 없앤다 · 2026-12-27

`next-session` 지시문으로 연 세션이다. 브랜치 `feature/20-enqueue-order-deadlock`는 `origin/dev`(`9e6e4291`)에서 땄고 워크트리 `.claude/worktrees/20-enqueue-order-deadlock`에서 했다. 티켓은 `.scratch/core/issues/20-enqueue-order-deadlock.md`다.

## 구현

- **두 갈래 모두 교착이 났다.** `tests/adapters/test_reconcile_interleaving.py`에 시험 둘을 먼저 쓰고 원래 코드에서 돌렸다. 둘 다 `실패 40P01`로 빨갰다(문서 다시 올리기와 재색인 시작 갈래는 재색인 시작이, 그룹 옮기기 갈래는 그룹 옮기기가 교착으로 끝났다). 제3의 연결이 뒤 문서의 대기 작업 행을 쥔 채 맞추기 작업과 다른 요청을 차례로 잠금에서 기다리게 하는 모양이다.
- **고친 것.** `lock_queued_documents`(있는 대기 작업 행을 잠그기)와 그 뒤의 `enqueue` 반복(없는 문서에 넣기)을 `JobQueue.enqueue_missing` 하나로 합쳤다. 문서 ID 순으로 문서마다 넣거나 잠근다(`INSERT … ON CONFLICT DO UPDATE … WHERE false`). 재색인 시작과 맞추기 작업이 부른다. 그룹 옮기기와 원천 복구는 이미 문서 ID 순으로 `enqueue`를 부르고 있어 고치지 않았다.
- **고른 까닭.** 티켓이 든 후보 가운데 작업을 넣는 쪽 모두가 같은 순서를 지키게 하는 길을 골랐다. 맞추기 작업이 지식베이스 행을 잠그는 길은 재색인 시작과 그룹 옮기기를 맞추기 작업 동안 기다리게 하는 부르는 쪽 설계 변경이라 고르지 않았다. 두 부르는 쪽이 다른 행을 잠그는 차례는 바꾸지 않았고, 있는 대기 작업은 두고 없는 문서에만 넣는 결과도 같아 사용자에게 먼저 묻지 않았다. 다만 잠그기와 넣기 사이에 남이 넣은 대기 작업은 이제 다시 쓰지 않고 세지 않는다(옛 코드는 `run_after`와 요청 ID를 다시 쓰고 셌다. 코드를 읽었다).
- **시험.** 겹침 시험 둘(고치기 전 빨강). 어댑터 시험은 옛 잠금 시험 셋 가운데 둘(바인드 파라미터 한도, 섞은 ID의 겹침)을 `enqueue_missing`에 맞게 다시 쓰고, core 17의 묶음 경계 시험 하나를 빼고, 있는 작업은 고치지 않고 알림을 보내는 시험 하나를 새로 넣었다. 뺀 시험은 작업 ID 순과 문서 ID 순을 뒤집어 놓고 잠금 순서를 재던 것인데, 새 코드에는 `ORDER BY`가 없어 지킬 것이 없다.
- **변이 표.** `.scratch/core/probes/reindex_mutations.toml`의 옛 잠금 변이를 새 코드에 맞춰 바꿨다. 새로 바꾼 변이와 롤백 변이 둘(5, 15~20번)이 모두 기대대로 빨강이었다.
- **명세.** `.scratch/core/spec.md`의 재색인 시작 잠금 문장과 `.scratch/group-kb/spec.md`의 잠금 차례에 문서 ID 순을 적었다.
- 관련 시험 파일 열 개가 94건 모두 초록이다. `ruff`, `pyright`, `lint-imports`가 초록이다. 전체 pytest는 커밋의 pre-commit에 맡긴다.

## 셀프 리뷰

`/code-review`. 기준 `9e6e4291`(`origin/dev`), 파일 12개(318줄 추가, 153줄 삭제), 커밋 0개, 미추적 1개(이 일지). 두 축 모두 Critical과 Major는 없었다. 두 축 모두 pytest는 돌리지 않았다.

**표준 축 보고**
1. Minor. `core/spec.md`와 `ports.py`의 문서 여럿의 작업 행을 잡는 작업 단위를 모두 늘어놓은 목록에 원천 삭제(`delete_queued` 반복)와 정리 작업(`delete_jobs_of_documents`, 한 문장 `DELETE`)이 빠졌다.
2. Minor. 일지의 "core 17의 잠금 시험 셋": 바인드 파라미터 한도 시험은 core 14(`e95006cc`)가 넣었다.
3. Nit. 일지의 따옴표 인용 둘이 원문과 다르다.
4. Nit. 변이 5의 이름 "작업을 더 넣는다"가 새 변이와 맞지 않는다.
- 냄새(판단): `enqueue_missing`과 `enqueue`의 값 묶음 중복, 두 시험 파일의 성공·실패 판정 중복. `start_until_blocked`는 작업이 끝나도 돌아와, 새 겹침 시험이 실제로 기다렸는지 단언하지 않는다.
- 확인한 것: 행마다 바인드 파라미터 7개, 그룹 옮기기와 원천 복구의 문서 ID 순, `mutate.py --check` 통과, 살아 있는 문서의 옛 이름 잔존 0.

**명세 축 보고**
- (a) 빠진 요구와 (b) 요청 밖 동작은 없었다.
- (c) Minor: 위 목록 누락(`group-kb/spec.md`의 "여럿이면"은 문서 ID가 없는 작업 행까지 말한다). 일지의 시험 설명 "셋을 셋으로"가 틀렸다. 따옴표 인용 둘. "부르는 쪽의 동작은 그대로"는 남이 그사이 넣은 작업을 옛 코드가 다시 쓰던 것을 빠뜨렸다.
- (c) Nit: 행 잠금이 `FOR NO KEY UPDATE`로 약해진 것으로 보인다(실측 아님). 중복 ID를 넘기면 오류가 날 것이다. 변이 5 이름.
- (d) 기존 틈(이번 변경이 아님, Minor): 일시 실패한 색인 작업의 다시 예약과 맞추기 작업의 넣기가 겹치면 유일 위반이 잡히지 않는다. 새 교착, 되살아남, 전환이 막히는 자리는 못 찾았다.

**고친 것**
- 목록: 반례 둘을 덧붙이지 않고 조건을 "문서의 대기 작업 행을 둘 이상 하나씩 잡는 쪽"으로 바꾸고 목록은 예시로 두었다(`core/spec.md`, `group-kb/spec.md`, `ports.py`, 티켓 Comments). 한 문장 `DELETE`는 하나씩 잡는 것이 아니라 조건 밖이다.
- 일지의 시험 설명, 따옴표 인용, "동작은 그대로"(이 절 위), 티켓 Comments의 같은 말.
- 변이 5 이름을 "재색인 시작이 대기 작업이 있는 문서도 새로 넣은 수에 센다"로.
- 중복 둘: `job_queue.py`의 `_new_index_job`, `tests/support/reindex.py`의 `outcome_of`(`failure_of`를 대신한다).
- 두 겹침 시험이 잠금에서 기다리는 호출만 있는지 단언한다.

**남긴 것**
- `FOR NO KEY UPDATE`: 꺼내기(`FOR UPDATE SKIP LOCKED`)와 지우기는 여전히 막혀 영향이 없다(코드를 읽고 PostgreSQL의 잠금 규칙에 비춘 어림).
- 중복 ID: 부르는 쪽 둘은 문서 표의 기본 키를 읽어 넘겨 겹치지 않는다. 쓰는 곳이 없는 장치는 더하지 않았다.
- (d)의 기존 틈: 코드를 읽어 보니 작업자 프로세스가 끝날 수 있는 모양이라 `.scratch/core/issues/21-reschedule-meets-reconcile-insert.md`를 썼다(`ready-for-agent`, 재현하지 않았다).

**다시 돌린 것**
- `ruff check`, `ruff format`, `pyright`(0 errors), `lint-imports`(2 kept), `mutate.py --check`(변이 28 모두 원문 확인) 초록. `tools/plan_table.py`는 `.scratch/plan.md`를 바꾸지 않았다.
- 시험과 변이 실행은 이 고침 뒤에 다시 돌리지 않았다. 전체 pytest는 커밋의 pre-commit이 돌린다. 변이(5, 15~20번)의 빨강은 고치기 전 실행의 결과다.
- 커밋 `b4f3879a`의 pre-commit은 모든 검사를 통과했다(pytest 1734.5초, 16:09~16:38).

## PR 직전 리뷰

`coderabbit review --agent --include-untracked --base origin/dev`(CLI 0.7.5, `review_completed`, `Seat: not assigned`). 대상은 커밋 전 작업 트리 14개 파일(`origin/dev` `63610003` 대비)이다. 지적 1건, 유효 0, 보류 0, 오탐 1.

- 오탐 (CodeRabbit 표기 minor) `tests/support/reindex.py`의 `start_until_blocked`와 새 겹침 시험 둘: 실패 경로에서 작업을 취소하거나 회수하지 않는다. 이미 빨간 시험에서만 생기는 일이다. 예외가 나면 `_held_queued_job`의 트랜잭션이 롤백돼 잠금이 풀리고, 시험 DB는 `WITH (FORCE)`로 지워진다(`tests/conftest.py`). 기존 끼어들기 시험도 같은 꼴이다. 고치지 않는다.

## PR과 봇 회차

[PR 273](https://github.com/njh6803/rag-engine/pull/273)을 `dev`를 대상으로 열었다. 머리 `b4f3879a`에서 CI 검사가 모두 통과했고 claude-review는 지적이 없었다. CodeRabbit은 첫 요청(07:39 UTC)이 무료 리뷰 한도에 걸렸고 53분 뒤에 풀린다고 답했다. 이 기록을 푸시한 머리에 한도가 풀린 뒤 다시 부른다. 08:56 UTC에 다시 부른 요청도 한도에 걸렸다(37분 뒤에 풀린다). 더 기다리지 않고 병합한다. 같은 코드를 PR 직전에 CodeRabbit CLI가 리뷰했고, 그 뒤 이 브랜치의 변경은 일지, 대기열, `dev` 합치기뿐이다. 그사이 병합된 #265가 `check-quotes-verbatim-paste`의 같은 줄에 회차를 더해 충돌했다. 충돌을 푼 병합 커밋은 전체 시험을 돌게 하므로, 이 브랜치의 줄을 되돌리고 합친 뒤 다시 더했다.

병합을 기다리는 동안 `dev`에 #275(`core` 19)와 #274가 차례로 들어왔다. #275는 겹치는 파일이 없어 합치기만 했고, #274는 `merge-md-exceeds-read-cap`의 같은 줄에서 충돌해 위와 같은 방법으로 풀었다.

머리 `1e977a83`의 첫 CI에서 `python` 잡이 `tests/app/test_backup_worker.py`의 기한 시험 하나로 실패했다(9001개 통과, 1개 실패). 잠금 기한을 0.3초로 둔 시험이라 CI 부하에서 기한 늘리기가 늦은 것으로 어림한다. 이 PR은 백업 작업의 길을 바꾸지 않았고, 실패한 잡만 다시 돌려 통과했다. 부하에서만 빨간 시간 시험의 새 사례라 일지에만 적는다.

## 회고

후보 열 개다. 승인 다섯(모두 열린 대기열 항목의 회차), 기각 다섯, 넘김은 없다. 승인한 것은 이 세션에서 반영하지 않는다.

**승인(회차)**
1. `wait_ci`가 시간당 한도로 건너뛴 리뷰를 요청하지 않았다고 안내했다. `wait-ci-coderabbit-file-limit` 7회차.
2. 첫 CodeRabbit 리뷰 요청이 사용 한도에 걸렸다. `coderabbit-limit-leaves-reflect-commit-unreviewed` 22회차.
3. `merge.md`가 길어 병합 절차를 나눠 읽었다. `merge-md-exceeds-read-cap` 6회차.
4. 일지의 따옴표 인용이 원문과 달랐다. `check-quotes-verbatim-paste` 28회차.
5. 일지의 시험 수와 설명이 틀려 셀프 리뷰가 잡았다. `journal-counts-stale-after-late-edits` 15회차.

**기각**
1. 슬롯 답을 받기 전에 전용 compose를 한 번 띄웠다가 18초쯤 뒤에 내렸다(15:13). pytest는 돌리지 않았고 중재 세션에 알렸다. 잃은 것이 없고, 저장소의 지침을 어긴 것도 아니다.
2. 40줄이 넘는 heredoc을 두 번 쳤다. 훅이 그 자리에서 막았다.
3. PR 본문 끝의 도구 표기 줄을 빠뜨리고 PR을 열었다. 손상이 없고 저장소의 규칙이 아니며, 같은 세션에서 본문을 고쳤다.
4. 셀프 리뷰를 반영한 뒤 변이를 다시 돌리지 않고 `--check`만 했다. `implement` 지침대로이고, 고친 것이 값 묶음을 함수로 뽑은 것이라 변이가 겨누던 갈래를 대신 받지 않는다.
5. 명세와 독스트링의 목록에 반례가 있었다. 리뷰 브리프의 주장 검증이 잡도록 둔 기준이라 회차로 세지 않는다.

만료할 대기열 항목은 없었다(`tools/queue_open_rows.py`).

## 다음

- 다음 작업은 `core` 21(`.scratch/core/issues/21-reschedule-meets-reconcile-insert.md`)이다. 색인 작업의 다시 예약이 맞추기 작업의 넣기와 겹치면 작업자 프로세스가 끝날 수 있다. 코드를 읽고 쓴 것이라 시험으로 재현하는 것부터 한다.
- `core` 19는 이 PR이 열린 동안 병합되었다(#275).
- 이 PR이 바꾼 동작 하나: 재색인 시작과 맞추기 작업은 잠그기와 넣기 사이에 남이 넣은 대기 작업을 다시 쓰지 않고 세지 않는다.
