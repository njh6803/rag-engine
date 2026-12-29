# qdrant-search 06: 실패한 문서를 한꺼번에 다시 수집 (2026-12-29)

## 구현과 시험

- 새 경로 `POST /api/v1/admin/documents/reingest-failed`(권한 `operate`)는 `app/reingest_failed_documents.py`가 맡는다. 문서마다 하는 일은 `reingest_document.reingest_locked_document` 하나를 하나씩 누를 때와 함께 쓴다. 묶음은 원천, 문서, 지식베이스 행을 모두 잠근 뒤에 고치므로 `requeue_locked_document`에 `holds_knowledge_bases`를 더했다.
- 대시보드 응답의 `failed_documents`는 `VectorIndex.tally_failed_documents`가 질의 하나로 세고 `admin_dashboard`가 까닭을 다섯까지 묶는다.
- 화면은 대시보드의 실패 줄, '모두 다시 수집' 단추, 끝난 뒤의 알림, 스토리 셋, 사진 12장이다. 새 부품 시험 13개는 화면을 짓기 전에 12개가 실패하고 1개가 통과했다(손으로 봤다).
- 서버 시험은 구현을 망가뜨려 빨강을 봤다(`.scratch/qdrant-search/probes/reingest_failed_mutations.toml`, 10개 모두 빨강).
- '모두 다시 수집'과 문서 삭제의 겹침 시험은 처음에 아무것도 지키지 못했다. 쓰던 관문(`after_version_lock`)은 삭제가 지식베이스를 잠근 뒤에 멈춰, 문서 하나씩 잠그게 망가뜨려도 교착이 생기지 않는다. 지식베이스를 잠그기 직전의 관문(`before_knowledge_base_lock`)을 더했고 그 변이가 `40P01`로 빨갛다. 이 구멍은 변이를 짜면서 코드를 읽다가 찾았다.
- 대시보드의 실패 세기는 처음에 문서 10,000건에서 몇 분씩 걸렸다. PostgreSQL이 '실패' 조건에 걸리는 문서를 1건으로 어림해, 고른 목록(CTE)을 자기 자신과 잇고 색인 상태 표를 문서마다 처음부터 읽었다. 목록을 한 번만 읽고 색인 상태를 한 줄씩 찾게 고쳐 `EXPLAIN ANALYZE`의 실행 시간이 4.2초(앞의 고침만 한 때)에서 0.18초가 됐다(`EXPLAIN (ANALYZE)`를 커밋하지 않은 스크립트로 손으로 봤다). 기존 시험은 문서가 적어 이 느림을 보지 못했다.
- 잰 값(`probes/reingest-failed/results.txt`): `read_dashboard` 가운데값 289ms, 그 가운데 실패 세기 163ms, '모두 다시 수집'은 묶음 50건에서 20초에 2,350~2,750건. `REINGEST_BATCH`는 50 그대로다. 셀프 리뷰 반영 전의 첫 실행은 3,600건이었고 반영 뒤의 세 실행은 2,150~2,800건이다. 문서 하나에 보내는 질의는 반영 전후가 같아(코드를 읽었다) 차이의 까닭은 확인하지 못했다.
- 바꾼 기존 시험: `tests/server/test_admin_dashboard.py`의 응답 키 목록에 `failed_documents`, `test_openapi_contract.py`의 경로 수에 하나를 더함(`dev`를 합친 뒤 92에서 93), `contract.test-d.ts`의 작업 이름과 경로, `format/dashboard.test.ts`의 넷째 인자와 줄을 글로 옮기는 도우미 `linesOf`. 모두 명세가 칸과 경로를 더해서이고 단언의 뜻은 바꾸지 않았다. `test_reindex_failures.py`의 모델 교체 시험에는 '모두 다시 수집'의 단언을 더했다(티켓 항목).
- 감사 기록 기능(change-log)은 아직 병합되지 않아 할 일이 없다. change-log 티켓 11이 이 요청을 기록 대상에 넣는다.

## 셀프 리뷰

`/code-review`. 기준 `9fbf308a`, 커밋 0개, 모두 미커밋(추적 파일 32개 수정, 미추적 항목 20개). 두 축 모두 시험은 돌리지 않았다.

**표준 축** (Critical 0, Major 0)

| 번호 | 지적 |
|---|---|
| 1 | Minor. 왕복 시험의 독스트링은 403을 `test_permission_table.py`가 본다고 적었지만 그 파일은 이 경로의 403을 보지 않는다. 티켓의 "권한이 없으면 403" 시험이 없다 |
| 2 | Minor. `holds_knowledge_bases: bool`은 `CODING_STANDARDS.md`의 "불리언 플래그 인자를 만들지 않는다"를 어긴다 |
| 3 | Minor. 다시 부르면 남은 실패 문서부터 이어 간다가 거짓일 수 있다. ID 순으로 새로 고르므로 그 사이 다시 실패한 앞 문서가 먼저 잡힌다 |
| 4 | Minor. "대시보드 응답 239ms"는 `read_dashboard`만 잰 값이다. 200건과 1,000건은 20초를 더 넘겼다는 1,000건 2번째(20.2초)와 어긋난다 |
| 5 | Minor. `vector_index.py` 주석의 어림 주장, 일지의 4.2초와 0.18초, "12개 실패"에 근거 표기가 모자란다 |
| 6 | Minor. 일지의 "바꾼 기존 시험"에 `test_reindex_failures.py`와 `linesOf`가 빠졌다 |
| 7 | Nit. 시험 독스트링의 "임베딩 서버만 `TeiStub`"(파서도 바꾼다), 프로브의 "절반은 색인 상태가 실패"(모두 실패다) |
| 냄새 | Minor 이하. 실패 고르기 규칙의 SQL 사본, `_lock_knowledge_bases`와 `_listed_as_failed`의 중복, 상태 집계가 `PostgresVectorIndex`에 있다. 옛 실패 알림을 지우는 효과를 보는 시험이 없다 |

**명세 축** (Critical 0, Major 1, Minor 2, Nit 3, 범위 넘침 0)

| 번호 | 지적 |
|---|---|
| 1 | Minor. 새 경로의 403을 보는 시험이 없다(표준 1과 같다) |
| 2 | Major. 누를 때마다 실패 문서를 ID 순으로 새로 고른다. 앞서 건 문서가 다시 실패하면 또 먼저 잡혀, 뒤 문서가 영영 다시 수집되지 않을 수 있다 |
| 3 | Nit. 다시 실패한 문서가 생겨도 앞의 성공 알림이 남는다 |
| 4 | Minor. "대시보드 응답 전체는 239ms"는 `read_dashboard`만 잰 값이다(표준 4와 같다) |
| 5 | Nit. "20초를 더 넘겼다"는 1,000건 2번째와 맞지 않는다(표준 4와 같다) |
| 6 | Nit. 독스트링의 "하나씩 눌러도 거절될 문서"에는 그사이 '건너뜀'이 된 문서라는 반례가 있다 |
| (d) | 걸리는 교차는 지적 2뿐이다. 지운 것이 되살아나거나 새 교착이 나는 자리는 찾지 못했다 |

### 반영

- 표준 1, 명세 1: 고침. 왕복 시험에 `reader` 토큰 403 시험을 더하고 틀린 독스트링을 고쳤다.
- 표준 2: 고침. 불리언 인자를 없애고 `requeue_locked_document`와 `requeue_within_locks`로 나눴다. `reingest_locked_document`는 쓰지 않고 판정만 하는 `reset_for_reingest`가 됐다.
- 표준 3, 명세 2(Major): 고침. 고친 시각이 오래된 문서부터 고르고 잠금은 묶음 안에서 ID 순이다. 다시 실패한 문서가 있어도 손대지 않은 문서를 먼저 거는 시험을 더했고 고치기 전에 빨갰다. 명세의 20초 항목에 차례를 적었다. API 설명 "남은 실패 문서부터 이어 간다"는 이 고침으로 맞는 말이 됐다.
- 표준 4, 명세 4, 5: 고침. 239ms는 `read_dashboard`의 값이라고 적고, 묶음 크기의 근거 문장을 세 실행의 출력대로 다시 썼다.
- 표준 5: 고침. 주석과 일지에 손으로 본 것이라고 적었다.
- 표준 6, 7, 명세 6: 고침.
- 냄새: 옛 실패 알림을 지우는 효과의 부품 시험을 더했다(그 조건을 망가뜨리면 빨갛다, 손으로 봤다). 나머지는 남겼다. 실패 고르기의 SQL 사본은 건수를 세려면 필요하고 문서 조회와 대 보는 시험이 있다.
- 명세 3: 남김. 앞의 성공 알림은 다음에 단추를 누르거나 화면을 벗어날 때까지 남는다. 명세는 이 알림이 언제 사라지는지 정하지 않았다.
- 고친 뒤 `origin/dev`(7bb9fc79, eval-screen 06)를 합쳤다. 충돌은 `test_openapi_contract.py`의 경로 수 하나였고 93으로 정했다. 계약 파일과 화면의 API 코드는 다시 만들어도 같았다.

## 커밋 전에 돌린 검사

- `dev`를 합친 뒤 `ruff`, `pyright`(0 errors), `lint-imports` 통과. `pnpm -C web verify` 통과(파일 81, 시험 2255).
- 사진은 `dev`를 합치기 전에 새 스토리를 `visual:admin:update`로 만들었고 기존 사진은 바뀌지 않았다. 합친 뒤의 비교는 CI가 본다.
- 전체 pytest와 변이 표 검사는 커밋의 pre-commit이 돈다.

## PR 직전 리뷰

- CodeRabbit CLI는 이 컨테이너에 없어 `bug-perf-review`와 내장 `/security-review`를 돌렸다.
- `/security-review`: 높음과 중간 지적 없음. 코드를 읽어 확인한 것이다.
- `bug-perf-review`: 1건(Minor). 명세가 반영 전 코드의 3,600건을 실행마다의 흔들림으로 적었다. 고침: 같은 코드의 실행만 흔들림의 근거로 들고, 3,600건과의 차이는 까닭을 확인하지 못했다고 적었다. 그 전에 묶음 50건만 한 번 더 재 `results_other_runs.txt`에 더했다(2,700~2,800건).
- 리뷰 뒤 `origin/dev`(6e1e11e3, qdrant-search 02)를 합쳤다.
- 변이 표 `reingest_failed_mutations.toml`: 커밋 `4ab53df1`에서 10개가 모두 기대대로 빨강이었다.
- PR 325를 열었다.

## 회고

후보 6개: 승인 1(회차로 센 것), 기각 5, 넘김 0.

| 후보 | 판정 | 근거 |
|---|---|---|
| 측정 문장이 잰 조건을 빠뜨리거나 넘겨 적었다(두 번) | 승인(회차) | `docs/agents/issue-tracker.md`의 프로브와 근거 절을 어겨 리뷰가 잡았다. 열린 `measured-claim-conditions-after-guideline`에 50, 51회차를 더했다 |
| ID 순으로 골라 뒤 문서가 밀리는 결함 | 기각 | 셀프 리뷰가 제 몫을 했다 |
| 키워드 전용 불리언 인자 | 기각 | `CODING_STANDARDS.md` 위반을 셀프 리뷰가 잡았다. AST 검사는 정상인 거르기 인자까지 잡을 것으로 본다(어림) |
| 겹침 시험의 문이 잠금 뒤에 있어 아무것도 지키지 않았다 | 기각 | 이미 있는 `tools/mutate.py`가 잡았다 |
| 대시보드 실패 세기가 10,000건에서 몇 분 걸렸다 | 기각 | 티켓이 요구한 측정이 병합 전에 드러냈다 |
| 커밋을 `sleep`으로 기다리며 여러 번 확인했다 | 기각 | 손상이 없고, 실행 환경의 안내가 이미 끝 알림을 기다리라고 한다 |

만료할 항목은 없었다(`tools/queue_open_rows.py`).

## 다음

- qdrant-search의 남은 티켓을 잇는다. 고르는 것은 `next-session` 결정표가 정한다.
- 넘긴 일: 없음. 이 PR의 남긴 위험은 PR 325 본문이 원천이다.
