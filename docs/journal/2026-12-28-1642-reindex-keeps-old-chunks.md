# qdrant-search 01: 재색인에서 실패한 문서를 옛 조각으로 계속 검색되게 하고, 모두 실패하면 옛 색인을 둔다 · 2026-12-28

`next-session` 지시문으로 연 세션이다(나란히 여는 2 중 1, 다른 하나는 qdrant-search 07). `tidy-checkouts`를 먼저 돌고 워크트리 `.claude/worktrees/01-keep-old-chunks-when-reindex-fails`에서 브랜치 `feature/01-keep-old-chunks-when-reindex-fails`를 `origin/dev`(`aa28ea14`)에서 땄다. 티켓은 `.scratch/qdrant-search/issues/01-keep-old-chunks-when-reindex-fails.md`다.

## 구현과 시험

- 실패를 적는 함수 `app/index_failure.py`의 `mark_version_failed`에 규칙을 모으고, 전환 검사에 "물리기"를 더하고, 조각에 `old_settings` 칸(마이그레이션 0013)을 두었다.
- 빨강 확인은 `git archive origin/dev`의 `src`에 마이그레이션과 `tables.py`만 얹은 코드로 했다. `PYTHONPATH`로 그 `src`를 앞세우는 길은 `tests/conftest.py`의 체크아웃 가드가 막아, 저장소의 사본을 스크래치에 만들어 그 `src`를 바꿨다. 새 시험 19건 가운데 12건이 실패했다. 통과한 7건 가운데 하나는 아래의 빈 시험이었고, 나머지 6건은 옛 코드에서도 결과가 같은 동작이다. 복구 시험은 복구를 고치기 전 코드에서 따로 실패를 봤다(손으로 돌려 봤다).
- 그 빨강 확인에서 빈 시험 하나를 찾았다. 다시 맡은 문서의 `pending`을 보는 시험이 구현 전 코드에서도 통과했다. 끼어드는 함수 안의 `assert`를 작업자가 삼켰다. 본 값을 모아 밖에서 단언하게 고치고 빨강과 초록을 다시 봤다.

- 낱말만 다시 뽑는 재색인의 새 조건(옛 설정의 조각은 재료로 쓰지 않는다)을 뺀 사본에서 그 시험이 빨강이었다(손으로 돌려 봤다).
- 커밋 차례를 기다리는 사이 `origin/dev`가 두 번 전진해(`aa28ea14`에서 `919fd80d`까지) 두 번 맞췄다. 겹친 파일 가운데 회고 대기열 항목은 두 번 모두 dev의 내용에 이 브랜치의 문장만 다시 넣었다.

- 커밋 전 `tools/mutate.py --staged`가 옛 변이 표 넷의 원문 6곳이 이번 변경으로 사라졌다고 냈다. 재는 뜻은 두고 새 코드 줄을 가리키게 고쳤고, 여섯 변이를 돌려 모두 기대대로 빨강이었다(`final_failure` 3, `ingest_updates` 15, `parsers_isolation` 1·2·3, `retries` 16).

## 셀프 리뷰

`/code-review`. 기준 `aa28ea14`, 커밋 0개, 미추적 0개(새 파일 셋은 intent-to-add). 두 축 모두 pytest는 돌리지 않았다.

**표준 축** (Critical 0, Major 1, 나머지 Minor·Nit)

| 지적 | 판정 |
|---|---|
| Major. 업그레이드 원고의 인과가 거꾸로다(옮기지 못해서 `chunk_count`가 0이 아닌 것처럼 읽힌다) | 고침. 원고의 첫 단락을 다시 썼다 |
| Minor. `_record_permanent_failure` 독스트링이 `source_changed`를 빠뜨렸다 | 고침 |
| Minor. `core` 명세의 표시 둘이 ADR 0008 이력 2026-12-24를 가리키는데 규칙은 2026-12-27에 있다 | 고침(ADR 원문을 읽었다) |
| Minor. 임베딩 영구 실패의 표시에 "모델·차원이 그대로면"이 빠졌다 | 고침 |
| Minor. 새 시험이 `pytest.raises(PermanentFailure)`만 하고 코드를 보지 않는다 | 고침(`_fail_next_parse`) |
| Minor. 설치 안내의 되돌리기 줄이 "모든 문서가 실패"라고 좁게 적었다 | 고침 |
| Nit. `ports.py`·`previous_result.py`·`drop_stale_results`의 문장, 원고·`group-kb`·`source-sync`의 물림 조건, 시험 이름의 "옛 조각" | 모두 고침 |
| 판단. CQS(복사가 수를 돌려준다) | 고침. 복사는 값을 내지 않고 `count_chunks`로 센다 |
| 판단. `check_failed_switches`라는 이름 | 고침(`check_building_switches`) |
| 판단. 중복 넷(`pending` 상태 짓기 둘, 전환 검사 고리, 현재 버전 찾기 둘, 시험 대역) | 남김. 서너 줄씩이고 바뀌는 까닭이 서로 다르다 |

**명세 축** (Critical 0, Major 0, Minor 2, Nit 3)

| 지적 | 판정 |
|---|---|
| Minor. 업그레이드 원고의 인과(표준 축과 같다) | 고침 |
| Minor. 파일을 읽지 못한 문서를 지웠다 복구하면 조각만 돌아오고 '실패' 표시가 사라진 채 작업이 없다 | 고침. `restore_chunks`가 문서 상태가 `failed`면 작업을 넣고, 시험 하나를 더했다 |
| Nit. 설치 안내의 "모든 문서가 실패" | 고침 |
| Nit. 대기열 항목의 PR 286 문장은 티켓과 무관하다 | 남김. 지시문이 요청한 덧붙임이다 |
| Nit. 여러 문서를 한 작업 단위에서 빼면, 첫 문서를 뺄 때의 전환 검사가 곧 빠질 문서의 조각을 "검색할 조각"으로 센다 | 남김. 지식베이스의 문서가 모두 한 묶음에 든 때에만 나고 재색인을 다시 시작하면 풀린다 |

PR 직전 리뷰에 밀 주장(반영하며 새로 쓴 문장):
- "문서 상태가 `failed`인 문서는 조각이 모두 돌아와도 작업을 넣는다."
- "조각을 남기므로 관리 API 문서 응답의 `indexes`에서 `failed`인 줄의 `chunk_count`가 0이 아닐 수 있습니다."
- "실패한 문서가 있는데 새 설정으로 조각을 만든 문서가 하나도 없고 지금 색인에 검색할 조각이 있으면 … 옛 색인이 남습니다."

## PR 직전 리뷰

커밋 `c5326a0c`는 pre-commit(전체 pytest 포함)을 통과했다. CodeRabbit CLI 0.7.5를 `coderabbit-review` 서브에이전트로 돌렸다(`--base-commit 919fd80d`, 34개 파일, 지적 4건).

| 지적 | 판정 |
|---|---|
| `has_searchable_chunks`가 지움 표시가 선 원천의 조각도 검색할 조각으로 센다 (Minor) | 남긴다. 원천 삭제 작업이 조각을 치우기 전에 모두 실패한 재색인이 끝나는 좁은 때에만 나고, 남는 것은 옛 버전이며 재색인을 다시 하면 풀린다 |
| 재시도 소진의 문서 상태 판정이 조각의 글과 벡터를 모두 읽는다 (Minor) | 남긴다. 재시도를 다 쓴 때에만 도는 길이라, 포트에 메서드를 더할 만큼의 비용으로 보지 않았다 |
| 옛 설정의 조각을 지닌 문서를 복구하면 색인 작업이 들어가지 않는다 (CLI는 Major) | 이 PR에서 고치지 않는다. qdrant-search 02의 수용 기준이 이 일을 갖고 있다(`02-skip-versions-already-built.md`의 "지웠다가 복구" 줄) |
| 전환 검사를 `index_failure` 안에 두라 | 오탐. `check_building_switches`가 그 모듈의 `check_version_switch`를 부른다 |


## PR과 봇 회차

PR 296(base `dev`)의 CI는 `verify`를 포함해 모두 통과했다.

- claude-review: Minor 1, Nit 2. 모두 보류하고 이유를 PR 코멘트에 적었다(HTTP 층의 `chunk_count` 시험, 독스트링 두 곳의 줄 나눔, `_write_document_outcome`가 조각을 모두 읽는 것).
- CodeRabbit: `@coderabbitai review` 두 번이 모두 무료 한도에 걸렸다(답 코멘트는 처음 10분, 다음 54분 뒤에 풀린다고 했다). PR 봇의 리뷰 없이 병합한다. 같은 변경은 PR 직전에 CLI가 리뷰했다.

## 회고

후보 7개: 승인 4, 기각 3, 넘김 0.

| 후보 | 판정과 근거 | 간 자리 |
|---|---|---|
| PR의 CodeRabbit 요청이 두 번 모두 한도에 걸려 봇 리뷰 없이 병합한다 | 승인(회차) | 대기열 `coderabbit-limit-leaves-reflect-commit-unreviewed` 34회차 |
| 요청이 한도로 거절됐는데 `wait_ci`가 다시 요청하라고 끝났다 | 승인(고침). 도구와 시험을 고치는 별도 일이고 이미 chore 조건을 채운 항목이라 이 PR에 싣지 않는다 | 대기열 `wait-ci-coderabbit-file-limit` 9회차 |
| 커밋 차례를 기다리는 사이 dev가 전진해 대기열 승인 줄이 두 번 충돌했다 | 승인(회차) | 대기열 `queue-round-collision-after-expiry` 19회차 |
| 끼어드는 함수 안의 `assert`를 작업자가 삼켜 새 시험이 빈 시험이었다 | 승인(사건, 지침 층, PR 하나로 되돌림) | 새 항목 `assert-inside-worker-callback-swallowed` 1회차 |
| 코드 변경으로 옛 변이 표의 원문 6곳이 사라졌다 | 기각: pre-commit의 `mutate.py --staged`가 그 자리에서 알렸다 | 일지만 |
| 빨강 확인에서 `PYTHONPATH`가 체크아웃 가드에 막혔다 | 기각: 가드가 의도대로 막았고 저장소 사본 하나로 풀렸다 | 일지만 |
| 파이프·체인 뒤의 `$?`, 뒤처진 브랜치의 푸시 | 기각: 있는 훅이 알리고 막았다 | 일지만 |

시험은 구현보다 먼저 썼고, 빨강은 실행 차례를 받은 뒤 옛 코드의 사본으로 확인했다. 만료할 대기열 항목은 없었다.

## 다음

- PR 296을 이 커밋 뒤에 병합한다. 병합하면 qdrant-search의 02, 03, 09가 막힘에서 풀린다(셋 다 01만 기다렸다). 07은 다른 세션이 맡고 있다.
- 02가 이어받는 일: 옛 설정의 조각을 지닌 문서를 지웠다가 복구해도 색인 작업이 들어가지 않는다. 02의 수용 기준 "지웠다가 복구" 줄이 이 일이다.
- 남긴 위험은 PR 296 본문의 "남긴 위험"에 있다.
- 주 체크아웃 미갱신: 루트는 `dev`(`dd110d9f`). 다음 새 세션의 `tidy-checkouts`가 당긴다. `.claude/worktrees/.tidy-trash/`의 `19-docx-wrapped-text~~.venv`는 파이썬 프로세스 둘(pid 64328, 35920)이 쥐고 있어 남았다.
