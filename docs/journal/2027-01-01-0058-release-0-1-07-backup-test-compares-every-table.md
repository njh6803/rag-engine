# release-0-1 07: 백업 시험이 모든 표를 견준다 · 2027-01-01

티켓 `.scratch/release-0-1/issues/07-backup-test-compares-every-table.md`. 브랜치는 `feature/07-backup-test-compares-every-table`(`origin/dev` `a298222e`에서 땄다), 작업은 워크트리 `.claude/worktrees/07-backup-test-compares-every-table`에서 한다. 나란히 여는 묶음의 둘째 세션이라 `tidy-checkouts`는 돌지 않았다(첫 세션이 돈다). 요청 범위는 PR과 병합까지다.

## 한 일

- **비교 방법.** `tests/test_backup_restore_command.py`가 손으로 적은 표 아홉 대신 데이터베이스의 모든 표(`pg_tables`, 시스템 스키마 제외)를 견준다. 빼는 것은 백업이 내용을 담지 않는 `search_copies`와 `search_copy_marks`, 그리고 복원이 바꾸는 칸(`restore_touch.py`)이다. 복원이 바꾸는 표는 통째로 빼지 않고 칸만 뺐다.
- **만들기 뒤에 읽는다.** "백업한 때"의 요약은 `backup create` 뒤에 읽는다. 덤프에는 이 백업을 만든 작업의 행이 들어 있어, 만들기 전에 읽으면 `jobs`의 행 수가 하나 어긋난다. 만들기가 덤프 뒤에 고치는 칸(작업 행의 상태, 오류 코드, 끝난 시각, 기한)은 복원이 바꾸는 칸에 든다(`app/create_backup.py`를 읽었다).
- **행이 있어야 견준 것이다.** 견주는 표에 행이 없으면 실패한다. 자료를 채우지 못한 표의 목록(`LEFT_EMPTY`)은 비어 있다. 준비(`_seed_product_rows`)가 모든 표에 행을 둔다.
- **빨강 먼저.** 자료를 채우기 전의 새 비교로 `uv run pytest tests/test_backup_restore_command.py -k 모든_표와_원본`을 돌려, 검색 사본이 비어 빨갛고(1 failed), 사본 두 행만 채운 뒤에는 빈 표의 목록(`tokens`, `archived_chunks`, 평가 표 등)이 빨간 것을 봤다. 그 뒤 채워 `tests/test_backup_restore_command.py` 전체가 초록이었다(종료 코드 0).
- **시험 DB.** `netsh interface ipv4 show excludedportrange protocol=tcp`가 보인 윈도 예약 범위 55424~55523이 55432를 덮어, `-p rag-engine-07`로 45437(PostgreSQL)과 46337(Qdrant)에 따로 띄웠다.
- **변이 일곱.** `.scratch/release-0-1/probes/backup_compare_mutations.toml`이 모두 기대대로였다. 첫 실행은 기준선이 시간 제한 300초를 넘겨 변이를 넣지 못하고 1로 끝났다(그때 시험이 실패 표시(F)를 냈는데 까닭은 확인하지 못했다). 그 시험만 위 `pytest -k` 명령으로 직접 돌리면 80초(pytest 요약 줄)에 초록이었고, 다른 세션의 컨테이너와 시험이 함께 돌던 때였다. 제한을 900초로 늘려 다시 돌렸고 기준선이 27초에 초록이었다(`uv run python tools/mutate.py <표>`의 기준선 줄).
- **검사.** `ruff check .`, `ruff format --check .`, `pyright`, `lint-imports`가 0으로 끝났다. 전체 pytest는 커밋의 pre-commit이 돈다.

## 셀프 리뷰: 표준 축 (base `a298222e`, 파일 3 + 미추적 2, 커밋 0)

- **Major, 변이 5 "빼는 표의 옛 이름이 목록에 남는다"가 가드를 재지 않는다.** 주 시험이 `_create` 전에 `NOT_DUMPED`의 행 수를 읽다가 옛 이름에서 `KeyError`가 나, `_require_known_exclusions`에 닿지 않는다. 표지가 이름 문자열뿐이라 `KeyError`와도 맞는다. 판정: 맞다. 고친다.
- **Minor, 일지의 잰 값에 친 명령이 없다**(`55424~55523`, 80초, 27초, 1 failed). 판정: 고친다.
- **Minor, `_backed_up_digests`라는 이름**이 `_digests_at_backup`과 헷갈린다(망가뜨린 뒤와 복원 뒤의 현재 DB도 읽는다). 판정: `_comparable_digests`로 바꾼다.
- **Nit, `_digests(url)[table][0] for table in NOT_DUMPED`**가 행 수를 보려고 표마다 DB 전체를 다시 요약하고, `[0, 0]`은 목록 길이에 묶인다. 판정: 고친다.
- **Nit, "기준선의 F 까닭"**과 **"작업 행의 상태와 기한"**(`finish`는 `finished_at`, `last_error_code`도 쓴다). 판정: 두 문장을 고쳐 쓴다.
- **Nit, 변이 2는 복원 전 빈 표 단언에서 빨개져** `_UNDUMPED_DATA` 편집이 결과에 영향이 없다. 판정: 남긴다. 변이 2는 "빈 새 표" 갈래를 재고, "백업에서 빼도 빨갛다"는 변이 3이 잰다.
- 확인해서 맞은 주장: `CHANGED_BY_RESTORE`의 칸과 주석, 백업 작업이 덤프 중 `running`이라는 것, 옛 시험 이름의 잔존 없음, `backup_restore_mutations.toml`의 `-k`가 새 이름에도 걸림.

## 셀프 리뷰: 명세 축 (같은 범위)

Critical·Major 없음. 빠진 요구와 범위 넘침도 없음.

- **Minor, 변이 5는 "옛 이름" 검사를 재지 않는다.** 표준 축의 Major와 같은 자리다. 판정: 고친다.
- **Minor, "백업 앞" 읽기를 만들기 뒤로 옮겨 놓치는 결함이 있다.** `backup create`가 덤프 전에 행을 지우거나 바꾸면 덤프와 요약이 함께 틀려 초록이다. 판정: 맞다. 고친다.
- **Nit, `to_jsonb`는 SQL NULL과 jsonb `null`을 같은 `null`로 낸다.** 옛 시험의 `t::text`보다 느슨하다. 판정: 고친다.
- **Nit, `spec.md`의 "지금은 손으로 적은 표 아홉만"이 이 변경으로 옛말이 된다.** 판정: 남긴다. 결정 때의 상태를 적은 까닭 문장이고, 이 명세는 고치기 전 상태를 같은 꼴로 적는다("지금은" 12곳).

## 셀프 리뷰 반영

- 주 시험이 만들기 앞에서 `_comparable_digests`를 먼저 읽는다. 빼는 이름의 검사가 다른 읽기보다 먼저 돈다.
- 만들기 앞뒤의 요약이 작업 표를 빼고 같은지 단언한다(`_without_jobs`).
- 행 글을 `ROW(칸들)::text`로 바꿨다.
- `_backed_up_digests`를 `_comparable_digests`로 바꾸고, 사본 두 표의 행 수는 요약을 한 번만 읽어 이름별로 견준다.
- 변이 표: 4, 5, 6의 표지를 그 단언만 내는 말로 좁히고, 만들기가 덤프 전에 자료를 바꾸는 변이(8)를 더했다.
- 반영 뒤 다시 돌린 것: `uv run pytest tests/test_backup_restore_command.py` 23 passed(394초, 다른 세션의 작업이 함께 돌던 때), 변이 여덟 모두 기대대로(`tools/mutate.py`), `pyright tests/test_backup_restore_command.py`, `ruff check .`, `ruff format --check .` 0. 전체 검사는 커밋의 pre-commit이 돈다.

## 첫 커밋 시도: pre-commit의 pytest가 시간 제한을 넘겼다

- 검사 러너의 pytest만 빨강이었다. 4200초 제한을 넘겨 프로세스 트리가 끝났고(진행 표시 91%를 지난 자리), 나머지 검사는 통과했다. 그 전에 실패 표시(F)가 열두 개 찍혔는데, 요약이 나오기 전에 끝나 실패한 시험의 이름은 남지 않았다.
- 끝난 뒤(03:00) 이 PC의 CPU 사용률은 96%였고, agent-os의 커밋 검사(pytest -n 8)와 티켓 01 워크트리의 vitest가 돌고 있었다. 제 커밋이 도는 동안 무엇이 겹쳤는지는 재지 않았다.
- 차례를 나눠 주던 "커밋 실패 중재 처리" 세션은 세션 목록에 없었다. 그래서 다른 pytest·vitest가 없어진 것을 보고 다시 커밋한다.
- 다시 커밋하려고 걸어 둔 대기는 두 번 모두 시작하지 못했다. 첫 조건(다른 pytest·vitest가 3분 동안 없음, 마감 없음)은 03:02부터 11:24까지 맞지 않았고, 바꾼 조건(전체 검사가 없고 빈 메모리 8GB 이상, 60분)은 11:25부터 12:25까지 전체 검사가 한 번도 비지 않았다. 그동안 PR 직전 리뷰를 먼저 돌린다.

## PR 직전 리뷰 (`coderabbit-review`, base `a298222e`, 스테이지의 파일 5개, 커밋 전)

- CodeRabbit CLI 0.7.5가 끝까지 돌았고 지적은 0건이다. 좌석은 `not assigned`(Free)였다. 아래는 리뷰 에이전트가 코드를 읽어 찾은 것이고 Critical·Major는 없다.
- Minor 1(만들기 앞뒤의 비교가 좁다: 복원이 바꾸는 칸과 작업 표 전체를 빼서, 만들기가 그것을 바꿔도 초록): 고친다. 구멍을 보이는 변이 둘을 변이 표에 먼저 더했다.
- Minor 2(전체 시험이 초록인 적이 없는데 티켓의 "검사 넷이 초록"에 체크): 고쳤다. 체크를 풀었고, 커밋의 전체 검사가 초록인 것을 본 뒤에 다시 한다.
- Nit(일지에 "다음" 절이 없다): 단계를 닫을 때 적는다.

## PR 직전 리뷰 반영 (Minor 1)

- 고치기 전에 변이 9(만들기가 가져오는 원천을 일시 중지), 10(만들기가 백업 작업이 아닌 작업 행을 바꿈)을 돌려 둘 다 초록(시험이 놓침)인 것을 봤다. 변이 9는 첫 글에서 모든 원천을 일시 중지해 DB 제약에 걸려 만들기가 실패했고, 복원처럼 `pull` 원천만 바꾸게 고쳤다.
- 고친 것: 만들기 뒤에 모든 칸을 다시 읽어 작업 표만 빼고 만들기 앞과 견준다. 백업 작업이 아닌 작업 행은 `_other_jobs`로 따로 견준다.
- 반영 뒤: 기준선 초록, 변이 9·10 기대대로(`tools/mutate.py <표> 9 10`), `pyright tests/test_backup_restore_command.py`, `ruff check .`, `ruff format --check .` 0. 표지는 처음에 시험 원문의 단언 줄을 골라 도구가 거절해, 실패할 때에만 찍히는 말로 바꿨다. 전체 변이 표는 커밋한 뒤에 한 번 돌린다(`tools/mutate.py`의 "언제 전체를 돌리나").
- 커밋 차례: 사용자가 다른 세션에 부탁하기로 했고, 티켓 01, agent-os의 feature/02와 precommit-mutation-check-first 세션이 "반납"까지 새 전체 실행을 미루겠다고 답했다.

## 커밋 `68c00934`

- 네 세션이 차례를 양보한 뒤 13:11에 시작해 13:52에 통과했다. pre-commit의 검사 러너가 모두 초록이고 pytest는 2452초였다. 첫 시도의 실패 표시 열두 개는 나오지 않았다. 그 열두 개가 어느 시험이었는지는 남지 않아 까닭은 확인하지 못했다.
- 끝난 뒤 세 세션에 반납을 알렸다(precommit-mutation-check-first는 필요 없다고 했다).

## 티켓 닫기

- 전체 변이 표를 `68c00934` 뒤에 돌렸고 열 모두 기대대로였다(`tools/mutate.py`).
- `origin/dev`(`e4e27ffc`)를 충돌 없이 합쳤다. 겹친 파일은 `.scratch/release-0-1/probes/README.md` 하나였다.
- 티켓 07을 `done`으로 바꾸고 `tools/plan_table.py`를 돌렸다.

## PR과 병합

- PR https://github.com/njh6803/rag-engine/pull/375 (base dev)를 열었다. 병합은 검사와 봇 리뷰를 본 뒤에 이 세션이 한다.
- 주 체크아웃 미갱신: 루트는 dev.

## 회고

후보 10개를 냈고 승인 5, 기각 5, 넘김 0이다. 만료할 대기열 항목은 없었다(`uv run python tools/queue_open_rows.py`를 그대로 한 번, `--ref origin/dev`를 붙여 한 번 쳤고 두 출력이 같았다).

승인(모두 대기열에 두고 이 PR에서는 반영하지 않는다):

1. **전체 검사가 겹쳐 첫 커밋의 pytest가 4200초를 넘겼다.** 실패 표시 열두 개의 이름도 남지 않았다. 사건이 있고, 검사 러너에서 고치는 것이 가장 높은 층이며, PR 하나로 되돌린다. `full-checks-overlap-hits-time-limit`을 3회차로 했다. 열린 PR 372가 비슷한 항목 `sibling-load-exceeds-check-time-limit`을 새로 더한다.
2. **마감 없는 대기를 걸어 8시간을 보냈다.** "다른 pytest·vitest가 3분 동안 없음"을 기다린 03:02~11:24 동안 아무것도 알리지 않았고, 사용자가 "왜 멈춰있어?"라고 물었다. 새 항목 `background-wait-without-deadline`(1회차).
3. **시험 DB 기본 포트 55432가 윈도 예약 범위에 들었다.** `test-db-port-excluded-by-windows`를 20회차로 했다.
4. **일지의 잰 값에 친 명령이 없었다**(셀프 리뷰 표준 축). 이미 있는 지침을 어긴 사건이다. `measured-claim-conditions-after-guideline`의 본문에 64회차로 적었다(62회차는 dev에, 63회차는 열린 PR 374에 있다).
5. **전체 시험이 초록인 것을 보기 전에 티켓의 "검사 넷이 초록"에 체크했다**(PR 직전 리뷰). `pr-body-check-claimed-before-run`을 2회차로 했다.

기각:

- 변이 5가 `KeyError`로 빨개져 가드를 재지 않았다: `CODING_STANDARDS.md`의 "실패를 기대하는 테스트는 실패의 까닭까지 단언한다"를 어긴 것을 리뷰가 잡았다. 리뷰가 제 몫을 했다.
- 비교를 좁게 잡아 만들기가 바꾼 것을 놓칠 수 있었다(셀프 리뷰 명세 축, PR 직전 리뷰): 리뷰가 잡았고, 이 비교 하나의 설계라 표준에 더할 기준으로 보지 않았다.
- `sibling_overlap.py`를 파이프로 돌린 것, `origin/dev:경로`가 Git Bash에서 바뀐 것: 훅이 그 자리에서 알렸다.
- 변이 표지를 시험 원문에서 고른 것, 변이 9의 첫 글이 DB 제약에 걸린 것: `tools/mutate.py`가 그 자리에서 알렸다.
- 차례를 나눠 주던 세션이 없었다: 저장소의 환경이 아니다.

## 다음

- **PR 375를 dev에 합친다.** 사용자 지시가 병합까지다.
- **release-0-1에서 함께 돌던 01과 05는 PR이 열려 있다**(PR 372, 374). 02와 03은 01이 합쳐진 뒤에 시작한다. 08부터는 01~05와 eval-screen 26, qdrant-search 24를 기다린다.
- **PR 365(qdrant-search 22)가 같은 시험 파일을 고친다.** 그 PR이 뒤에 합쳐지면 `test_진짜_백업으로_되돌리면_…`의 마지막 단언 둘레를 dev에 맞춰야 할 수 있다.
- **표를 더하는 티켓은 이제 이 시험이 본다.** 새 표를 더하면 `tests/test_backup_restore_command.py`의 `_seed_product_rows`에 그 표의 행을 더해야 초록이다.
- **이 PC의 검사 차례.** 차례를 나눠 주던 세션이 없어, 겹치면 pytest가 4200초 제한을 넘길 수 있다. 커밋 전에 다른 pytest를 보고, 막히면 다른 세션에 차례를 부탁하는 것은 사용자의 선택으로 했다.
