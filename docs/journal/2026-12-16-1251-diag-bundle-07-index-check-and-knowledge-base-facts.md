# diag-bundle 07: 색인 점검과 지식베이스 칸 · 2026-12-16

`diag-bundle` 티켓 묶음의 일곱째 티켓(`.scratch/diag-bundle/issues/07-index-check-and-knowledge-base-facts.md`)을 `/implement`로 구현한 세션의 기록이다(Sonnet 5.5 / high). 브랜치는 `feature/07-index-check-and-knowledge-base-facts`이고 작업은 같은 이름의 워크트리에서 했다. 티켓 08, 09, 10, 12가 나란히 돌아 `app/create_diag_bundle.py`, `domain/diag_checks.py`, `adapters/diag_create_command.py`와 그 시험에서 글자 충돌이 날 수 있다.

## 준비

- 주 체크아웃에서 시작해 지시문대로 `tidy-checkouts`를 먼저 돌고 `EnterWorktree`로 워크트리에 들어간 뒤 브랜치를 티켓 이름에 맞췄다. 06 일지 끝의 "다음" 절을 읽고 시작했다.
- 컨텍스트가 한 번 압축되었고, 그 사이 세션이 한 번 끊겨 백그라운드의 검사 러너와 셀프 리뷰 두 축이 보고 없이 멈췄다. 두 축은 다시 깨워 끝냈다.

## 한 일

- 도메인(`domain/diag_checks.py`, `domain/entities.py`): 점검 이름 `index`, 결과 코드 셋(`no_current_version`, `reindex_needed`, `no_documents`)과 원인 문장을 더했다. 읽지 못한 사실 칸의 까닭을 적는 도우미(`UnavailableReason`, `unavailable_fact`)도 처음에는 여기 지었으나, 티켓 10이 같은 일을 하는 `unavailable(ResultCode)`를 먼저 병합해 합칠 때 내 것을 지우고 그것을 썼다(아래 "dev를 합친 일"). 까닭을 잇는 글 `reindex_reasons_text`를 준비 명령과 색인 점검이 같이 쓰도록 아래 층으로 옮겼다.
- 유스케이스(`app/diag_index.py`, `app/create_diag_bundle.py`): 지식베이스 보고를 한 번 읽어 색인 점검과 사실 칸 `knowledge_bases`가 나눠 쓴다. `render_bundle`이 사실 칸을 펼쳐 싣고 `_run_checks`가 `(점검, 실패, 사실 칸)`을 낸다.
- 어댑터(`adapters/diag_create_command.py`): 엔진 하나를 모양 번호 읽기, 활동 읽기, 보고 읽기가 나눠 쓰고 끝에 한 번 닫는다(`_SharedEngine`).
- 설계 결정은 티켓의 `## Comments`에 적었다.

## 검증

- 시험은 구현보다 먼저 썼다. 도메인, 유스케이스(`tests/app/test_diag_index.py`와 `test_create_diag_bundle.py`), 명령 시험(`tests/test_diag_create_command.py`)에 더했다.
- 변이 표 `.scratch/diag-bundle/probes/diag_index_mutations.toml`(변이 열다섯)이 모두 기대대로 빨개졌다. 처음 셋이 초록이어서 시험을 더했다(사실 칸의 `reindex_needed`를 까닭 목록으로 바꾸는 변이, 막힌 읽기의 사실 칸 까닭을 가르는 시험). `_check_index`의 `shield`를 빼는 변이는 생성 전체의 한도가 모든 태스크를 함께 취소해 결과가 같아 표에서 뺐다. 05, 06의 변이 표는 코드가 바뀌어 원문 둘과 표지 둘을 현재 출력에 맞추고 다시 돌려 모두 기대대로다.
- 린트와 서식, `uv run pyright`(0 errors), `uv run lint-imports`(계약 둘 유지)는 초록이다.
- `tools/run_checks.py`는 2859초 만에 끝났고 7906개 통과, 25개 실패, 2개 오류였다. 실패는 모두 `tests/server/`와 `tests/contract/`이고 `httpx.ReadTimeout`이다. 같은 때 CPU 사용률이 100%였고 가짜 임베딩 서버가 4.4초 걸린 시험도 있었다. 변경이 없는 기준 코드에서 같은 시험을 돌려 가르려 했으나 작업 폴더 규칙 때문에 주 체크아웃으로 옮기지 못했다. 실패한 열두 파일을 한 번에 다시 돌렸더니 1816초 만에 끝났고 132개 통과, 6개 실패, 1개 오류였다. 실패한 시험의 일부는 처음 실패 목록에 없던 것이고 처음 실패한 시험 여럿은 통과했다. 원인은 `ReadTimeout`이 여덟 번이고 하나는 작업자가 시간 안에 문서를 다 처리하지 못한 경합이다. `src/rag_engine/server`는 이번에 바꾼 모듈을 하나도 부르지 않는다. 때마다 다른 시험이 부하로 실패하는 모양이라 이 변경 때문이라고 보지 않지만, 기준 코드와의 대조는 하지 못했다. 병합 전 CI의 결과로 확인한다.
- 셀프 리뷰 반영 뒤 시험 세 파일(189개)과 변이 표(16개째)를 다시 돌려 초록과 기대대로를 보았다.

## 셀프 리뷰

범위는 기준 SHA `fc641bc8`(= `origin/dev`), 수정 11개, 미추적 4곳, 커밋 0개다. 표준 축(sonnet·high)과 명세 축이 따로 봤다.

표준 축 보고(Critical·Major 없음, 하드 위반 없음, Minor 5, Nit 4):
- Minor: `domain/diag_checks.py` 머리 독스트링이 거짓이 됐다. "지금은 … 줄이 있다" 목록에 색인의 세 코드가 없고, 문장에 넣는 값 목록에 재색인 까닭(코드)이 없다.
- Minor: `app/diag_index.py` 머리 독스트링의 "`list_knowledge_base_reports`를 그대로 부르므로"는 이 모듈이 하는 일이 아니다. 부르는 것은 `adapters/diag_create_command.py`의 조립이다.
- Minor: `ReadBlocked.code`가 `ResultCode` 전체를 받지만 유효한 값은 둘뿐이고, `_BLOCKED_REASONS`가 두 열거를 잇는 평행 표다(Primitive Obsession).
- Minor: `test_사실_칸은_빈_목록이면_읽었는데_없다는_뜻이다`는 이름이 말하는 것과 달리 길이만 단언한다.
- Minor: 엔진 생성 실패 명령 시험은 마이그레이션만 본다. `_SharedEngine.get` 독스트링은 "그 점검이 `internal_error`"라고 한다. 색인과 사실 칸이 `blocked_by_migration`으로 적히는 길은 명령 시험이 밟지 않는다.
- Nit: `_check_index`와 `_read_knowledge_bases` 독스트링의 `shield` 보호("이 점검만 취소돼도 …")는 지금 일어날 수 없는 경우를 막는 장치라 약속이 과하다(변이 표에서 뺀 것과 같은 까닭). `knowledge_base_code`와 `_fact`의 Feature Envy 기미(앱 층이라 허용 범위), `_run_checks`의 이름이 하는 일보다 넓은 것, `_report`의 중복된 `is not None` 검사.
- 주장 검증: 흐름 서술, 변이가 동등하다는 주장, 티켓 Comments는 코드와 맞았다. 앞 티켓의 "아직 부르는 점검은 없다"는 이번 변경이 고쳤고 잔존은 0이다.

명세 축 보고(Critical 없음, 요구 누락 없음):
- 원인 문장 셋, 코드 차례, 사실 칸의 열 개 키와 `null` 규칙, 한 번만 읽기, `blocked_by_*` 판정이 명세와 맞았다. 관련 시험 208개가 통과했다.
- (b) `details`를 `{"knowledge_bases": [...]}`로 감싼 것과 문제 없는 지식베이스의 코드로 `"ok"`를 적은 것은 명세가 정하지 않은 자리다. 까닭의 합집합 문장은 어느 지식베이스가 어느 까닭인지 문장에도 `details`에도 없다.
- (c) `_knowledge_bases_fact`가 `knowledge_bases_fact_of(task.result())`를 `_guarded` 밖에서 부른다. 이 함수에서 예외가 나면 사실 칸이 `internal_error`가 되지 않고 `_run_checks` 전체가 실패해 묶음이 안 써진다(묶음은 늘 쓴다는 규칙과 어긋난다). 지금 입력에서는 나지 않을 것으로 보인다.
- (c) `PostgresSchemaRevisionReader`의 `dispose`를 쓰는 곳이 없어졌다.
- (d) 한도 초과, 취소, 읽기 오류, 막힘에서 점검과 칸은 같은 읽기 결과를 본다. 낮은 경합 하나: 생성 전체의 한도에서 `wait`이 돌아오기 직전에 읽기 태스크가 막 끝났고 색인 태스크가 다음 틱을 못 받았으면, 색인 점검은 `timed_out`이고 사실 칸은 값이 실린다. 한 틱 안의 창이다.
- 주장 검증: 변이 열다섯, 05와 06 표의 수정, group-kb 인용 둘, group-kb 티켓 열네 개가 모두 `ready-for-agent`인 것이 맞았다.

판정(이 턴에 정함):
- 고친 것: `diag_checks.py` 머리 독스트링에 색인의 세 코드와 재색인 까닭을 더했고, `diag_index.py` 머리 독스트링에서 `list_knowledge_base_reports`를 부르는 곳을 조립하는 쪽으로 바로잡았다. `_check_index`와 `_read_knowledge_bases`의 `shield` 독스트링은 "방어이고 지금은 결과가 같다"로 줄였다. `_knowledge_bases_fact`는 읽은 값을 칸으로 옮기다 난 오류를 그 칸의 `internal_error`로 가두게 하고(번호 표가 빈 보고로 시험을 먼저 써 빨강을 본 뒤 고쳤고, 이 줄을 받치는 변이를 표에 더했다) 묶음은 쓴다. 시험 이름 하나를 단언과 맞췄고, 엔진을 만들지 못하는 주소의 명령 시험이 색인과 사실 칸의 `blocked_by_migration`도 보게 했다. 티켓 Comments 10번에 명세가 정하지 않은 자리 셋(`details`의 키, `"ok"`, 까닭의 합집합)을 적었다.
- 남긴 것: `ReadBlocked.code`가 `ResultCode`를 받고 `_BLOCKED_REASONS`가 두 열거를 잇는 것(유효한 값이 둘뿐인 것은 맞다. 08~10도 같은 읽기 막힘을 쓰므로 그들이 같은 모양을 더할 때 모은다), `knowledge_base_code`와 `_fact`의 Feature Envy 기미(앱 층의 보고 읽기라 허용 범위), `_run_checks`의 이름이 하는 일보다 넓은 것, `PostgresSchemaRevisionReader.dispose`를 쓰는 곳이 없어진 것(06이 지은 공개 면이고 시험이 있다), 생성 전체의 한도에서 `wait`이 돌아오기 직전에 읽기가 막 끝난 한 틱 안의 경합(색인 점검은 `timed_out`이고 칸에는 값이 실린다. 결과가 거짓이 되지는 않고 08~10도 같은 모양이다). `_report`의 `is not None` 중복은 지우면 타입 검사가 막아(빌드 진행이 없을 때를 좁히려는 것) 되돌렸다.
- 새로 쓴 사실 문장(PR 직전 리뷰에 밀 주장): `shield`는 지금 한도가 모든 태스크를 함께 취소하므로 있든 없든 결과가 같다, 읽은 값을 칸으로 옮기다 난 오류는 그 칸만 `internal_error`로 적히고 묶음은 쓴다, `diag_checks.py` 머리 독스트링의 문장에 넣는 값에 재색인 까닭이 든다, `diag_index.py`는 보고를 읽는 유스케이스를 직접 부르지 않는다.

## dev를 합친 일

PR 전에 `origin/dev`를 받았더니 티켓 10(#204)과 12(#203)가 먼저 병합되어 있었다. 브랜치가 두 커밋 뒤처져서 stash로 작업을 맡겨 두고 fast-forward한 뒤 적용했고, 글자 충돌 다섯 파일을 손으로 풀었다.

- 합친 모양: `_run_checks`는 보고를 읽는 태스크와 색인 점검에 사실 칸 셋의 `_guarded_fact`를 더한 것이다. 사실 칸의 차례는 업스트림의 `FACT_ORDER`(`knowledge_bases`가 첫째)를 쓰고 `render_bundle`의 `**facts` 펼침은 지웠다. 엔진은 모양 번호 읽기, 활동 읽기, 보고 읽기가 하나를 나눠 쓰고 끝에 한 번 닫는다.
- 내 `UnavailableReason`과 `unavailable_fact`는 티켓 10의 `unavailable(ResultCode)`와 같은 일이라 지웠다(표준 축 리뷰가 짚은 평행 열거 `_BLOCKED_REASONS`도 함께 없어졌다). 그 시험 둘은 업스트림이 이미 갖고 있다.
- 업스트림 `dev`의 `server/app.py`는 `CreateDiagBundleDeps`를 만들면서 `activity`를 넘기지 않았다. 티켓 10이 그 칸을 필수로 더했고 티켓 12가 서버 조립을 더하면서 서로 몰랐다. 읽기만으로 확인했고 `dev`에서 서버를 띄워 터지는 것은 보지 못했다. 이 PR이 `activity`와 `knowledge_base_reports`를 둘 다 채운다.
- 시험이 점검 셋과 사실 칸 넷으로 바뀐 것을 기대값에 반영했다: `tests/app/test_create_diag_bundle.py` 둘, `tests/app/test_diag_activity_facts.py` 둘, `tests/server/test_admin_diag_bundles.py` 하나(시험 DB의 기본 지식베이스에 문서가 없어 색인 점검이 `problem`, `no_documents`다). `CreateDiagBundleDeps`를 직접 만드는 시험 둘에는 `knowledge_base_reports`를 넘겼다.
- 합친 뒤 변이 표 넷(내 표 16, 05의 20, 06의 19, 10의 18)을 다시 돌렸다. 둘(내 표 12번, 06 표 6번)만 빨강인데 표지 글이 출력에 없어 어긋났다. 합치면서 기대값을 바꾼 시험이 먼저 걸리는 자리가 바뀌어서였고, 표지를 현재 출력의 줄로 바꿔 두 변이만 다시 돌려 기대대로를 봤다.
- 합친 뒤 겨냥한 시험 285개 가운데 5개가 위의 옛 기대값 때문에 빨개졌고 고친 뒤 128개(그 세 파일)가 초록이다. 그 전에 같은 모음을 한 번 돌렸을 때 pytest가 100%를 찍고도 끝나지 않아 멈추고 다시 돌렸다. 멈춘 까닭은 보지 못했다.

## 병합

- PR 208을 `b842d4bc`로 열었다. 그사이 dev가 티켓 13(PR 206)을 병합해 `server/app.py` 한 곳이 충돌했다. 티켓 13은 그 파일에 릴리스 라우터 두 줄만 더했으므로 `CreateDiagBundleDeps(...)` 안의 칸 둘(`activity`, `knowledge_base_reports`)을 그대로 두고 풀었다. 합친 뒤 ruff, `uv run pyright`(0 errors), `tests/test_plan_status.py`를 직접 돌렸다.
- 합친 병합 커밋 `dd39ef02`의 pre-commit(전체 pytest 포함)은 다른 세션의 검사를 한 번에 한 세션씩 돌리도록 순서를 정한 중재 세션이 알려 준 때에 혼자 돌려 통과했다(pytest 1115.7초, 전체 18분 40초). 푸시하려 하자 dev가 PR 207(`f9df0fbb`) 하나만큼 더 앞서 푸시 훅이 막았고, 다시 합쳤다. 충돌이 없는 합치기라 pre-commit은 돌지 않았고 머리는 `d145d75f`가 됐다.
- 머리 `d145d75f`에서 CI 열두 잡이 모두 초록이었고 CodeRabbit도 끝났으며 인라인 댓글과 리뷰 본문이 모두 비어 있었다. claude-review도 지적이 없었다. squash로 병합했고(병합 커밋 `a0b9c0c3`) 원격 브랜치는 자동으로 지워지지 않아 `git push origin --delete`로 지웠다.
- 주 체크아웃 미갱신: 루트는 dev(`f9df0fbb`)이고 병합 커밋보다 뒤다.
- 위 "dev를 합친 일"에서 "읽기만으로 확인했다"고 적은 서버 조립의 어긋남은 병합 뒤 CI로 확인됐다. 티켓 12를 병합한 dev 푸시 실행(49730691021)이 `uv run pyright`, `image`, `e2e`에서 빨갰고 티켓 10을 병합한 실행(49730394386)은 취소됐다. 티켓 10과 12는 2분쯤 사이로 병합됐다.
- 이 티켓의 병합 커밋 `a0b9c0c3`의 dev 푸시 실행(49853153592)은 모든 잡이 초록으로 끝났다. 앞의 빨강이 이 병합으로 풀린 것인지, 그 사이 다른 PR이 고친 것인지는 가르지 않았다.

## 회고

후보 여섯을 냈고 승인 둘, 기각 넷, 넘김 없음이다.

1. **회고를 병합 전에 마치지 않고 병합했다**: 승인(새 항목 `merge-without-retro-section`, 1회차). 사건은 이 세션이다. `merge.md` "병합 전" 3은 단계를 닫는 세션이 회고와 "다음"까지 마친 일지를 병합 전에 푸시하라고 한다. 컨텍스트가 압축된 뒤 요약이 "일지와 회고는 이미 푸시했다"고 적었고, 일지를 열어 `## 회고` 절이 있는지 보지 않은 채 병합했다. 절이 없다는 것은 병합 뒤 일지의 제목을 찍어 보고서야 알았고, 그래서 회고를 새 PR(`docs/diag-bundle-07-retro`)로 싣는다. 판정은 층과 되돌림을 본 것이다. 일지에 `## 회고` 절이 있는지는 기계가 가를 수 있으므로 병합 명령을 막는 훅이 맞는 층이다. 더하는 것이고 작업을 잃지 않아 손상이 아니므로 반영하지 않고 회차를 센다.
2. **ReadTimeout이 이 세션에서도 났다**: 승인(`server-test-readtimeout-under-load`의 11회차). 손으로 돌린 전체 러너가 2859초 끝에 25개 실패와 2개 오류로 끝났고 사유는 `httpx.ReadTimeout`이었다. 기능 커밋의 첫 시도는 3648초 끝에 `tests/server/`의 시험 넷(`test_permission_table.py` 둘, `test_delete_source_round_trip.py`, `test_ingest_sources.py`)으로, 둘째 시도는 2108초 끝에 19개 실패와 2개 오류(uvicorn 시작 시간 초과, `VirtualProtect failed`)로 막았다. 첫 시도의 세 파일을 혼자 돌리자 43개가 통과했다. 다른 세션이 검사를 한 번에 한 세션씩 돌도록 중재 세션이 순서를 정한 뒤에는 같은 변경의 기능 커밋이 1041.95초, 병합 커밋이 1115.7초에 통과했다. 이 변경은 서버를 건드리지 않았다. 처방은 항목이 정한 대로 종류 전체를 한 곳에서 없애는 고침이고, 이 세션의 관찰은 그 판단에 더해지는 한 번의 사례다(재지는 않았다).
3. **dev가 빨개진 일**: 기각. 티켓 10과 12가 2분 사이로 병합돼 dev의 푸시 실행이 빨갰다. 이 사건은 `post-merge-base-push-ci-unchecked`의 2회차로 이미 세어졌고, 그 반영(`merge.md` "병합 방법"의 병합 뒤 푸시 실행 확인)이 이 브랜치에 들어와 있어 이 세션은 병합 직후 그 절차대로 푸시 실행을 기다렸다. 이미 있는 지침이 맡은 사건이라 회차를 더하지 않는다.
4. **CodeRabbit CLI를 권한 분류기가 거절한 일**: 기각. `coderabbit-cli-allow-rule-missing`(2회차)이 이미 같은 일을 다루는 사람 몫 항목이라 회차를 더하지 않는다(회고 4단계, 사람 몫은 다시 보아도 회차를 더하지 않는다). 이 세션도 우회하지 않고 `bug-perf-review`와 `/security-review`로 갔다.
5. **충돌 없는 합치기에 pre-commit이 돌지 않은 일**: 기각. 푸시 훅이 안내하는 설계이고, 이번 합치기가 실은 변경은 문서, 서버 모델의 독스트링과 검색 도구 버전 칸의 설명 글, 노트 검사 도구의 독스트링과 시험 이름(PR 207)이고, 푸시한 뒤 CI가 모두 초록으로 확인했다.
6. **전체 시험 모음이 100%를 찍고도 끝나지 않고 멈춘 일**: 기각. 한 번 났고 다시 돌리자 끝났으며 원인을 보지 못했다. 처방을 고를 사건이 아니라 일지에만 남긴다.

대기열 쪽은 `server-test-readtimeout-under-load`에 11회차를 더했고 `merge-without-retro-section`을 새로 썼다. 같은 일을 다룬 항목은 `--search 회고`, `병합.전`, `retro`로 찾았고 `retro-candidates-lost-in-compaction`(회고 후보를 난 턴에 일지에 적지 않은 일, 닫힘)만 가까웠으나 처방이 달라 새로 썼다.

만료 후보는 `queue_open_rows.py`와 `--ref origin/dev` 두 출력에 모두 든 항목 둘(`probe-stub-own-limit-confounds`, `read-main-checkout-path-from-worktree`. 승인 줄의 가장 늦은 날짜가 둘 다 2026-12-02이고 1회차다)이다. 열린 PR 209가 같은 두 줄을 이미 `만료 2026-12-17`로 고치고 있어(겹침 검사 `sibling_overlap.py`가 알렸다), 같은 줄을 다시 고쳐 병합 때 충돌하지 않도록 이 PR에서는 고치지 않았다.

## 다음

- group-kb 길이 dev에 들어왔는지는 dev를 합친 뒤 다시 봤고(`.scratch/group-kb/issues/`의 열네 티켓이 모두 아직 `ready-for-agent`다) 아직 들어오지 않았다. group-kb가 들어오면 나중에 병합하는 쪽이 색인 점검을 그 명세의 판정(설치 전체에서 문서가 든 지식베이스가 하나도 없을 때만 `no_documents`이고 이름 없는 문장 "설치에 문서가 하나도 없습니다. 문서를 올리거나 원천을 동기화하세요.")으로 고친다.
- 티켓 08과 09(열린 PR #205)는 사실 칸 `sources`와 `settings`를 `document_facts`에 키 하나로 더하고, 읽지 못한 칸은 `unavailable(ResultCode.…)`(`app/diag_activity_facts.py`)로 적는다. 보고를 읽는 `_read_knowledge_bases`와 `_check_index`, 사실 칸 셋의 `_guarded_fact`가 연결과 마이그레이션 태스크를 기다려 `table_read_block`으로 읽을지 가르는 모양을 그대로 본뜬다. `_run_checks`, `CreateDiagBundleDeps`, `server/app.py`, `adapters/diag_create_command.py`가 이 PR에서도 바뀌어 08, 09와 글자 충돌이 난다. 나중에 병합하는 쪽이 풀고, 새 필수 칸을 서버와 명령 조립 둘에서 채운다(서버 조립이 이번에 빠져 있던 것이 이 모양의 사고였다. "dev를 합친 일" 참고).
- 병합 CI는 이 일을 답했다. PR 머리 `d145d75f`의 `python` 잡이 `tests/server/`와 `tests/contract/`를 포함해 초록이었으므로 손으로 돌린 전체 시험의 `ReadTimeout`은 이 변경 때문이 아니라 부하 때문이다. 기준 코드에서 같은 시험을 따로 돌려 견주지는 않았다.
- 아직 닫지 않은 티켓 08(다른 세션의 워크트리에 스테이징까지 마친 작업이 있다)과 09(PR 205)는 `origin/dev`(`a0b9c0c3`)를 합칠 때 `app/create_diag_bundle.py`, `domain/diag_checks.py`, `adapters/diag_create_command.py`, `server/app.py`와 그 시험에서 글자 충돌이 난다. 합치는 쪽이 풀고 새 필수 칸은 서버 조립과 명령 조립 둘에서 채운다. 이 세션은 병합 직후 중재 세션에 이 점을 알렸다.

## PR 직전 리뷰

CodeRabbit CLI(`coderabbit-review` 에이전트)는 실행하지 못했다. 자동 모드의 권한 분류기가 `coderabbit review --agent --include-untracked`를 "민감한 정보의 유출"로 거절했고(미추적 파일과 변경이 외부 서비스로 나가기 때문으로 보인다), 에이전트가 우회하지 않아 CLI는 한 번도 돌지 않았다(`Plan: Free`, `Seat: not assigned`). 대체로 절차가 정한 둘을 돌렸다.

- 에이전트가 CLI 대신 코드를 읽고 낸 참고 보고(CodeRabbit 결과 아님): Critical·Major 없음, Minor 셋. 겨냥한 주장 넷은 모두 맞았고 원칙 V의 새는 길은 찾지 못했다.
  - Minor: 읽은 값을 칸으로 옮기다 난 오류는 칸에만 `internal_error`로 남고 실패 기록과 로그에는 오르지 않는다. 그런데 `_knowledge_bases_fact` 독스트링은 "점검 쪽이 이미 기록한다"고만 적었다.
  - Minor(보류): `PostgresSchemaRevisionReader.dispose`를 시험만 부른다.
  - Minor(보류): 5초 한도는 지식베이스 수와 상관없이 보고 읽기 전체에 걸린다. 티켓이 "보고를 읽는 일은 06의 읽기 한도(5초) 아래에서 돈다"고 정했다. 참고로 연결 점검 5초, 마이그레이션 읽기 5초+1초, 보고 읽기 5초+1초가 이어지면 약 17초라 서버 경로의 20초에 3초 여유뿐이다.
- `bug-perf-review` 에이전트: 이슈 0건(오탐 4). 밀 주장 셋을 코드를 불러 대 봤다. `asyncio.shield`를 항등 함수로 바꿔 `test_create_diag_bundle.py` 63개가 모두 통과했고, 합집합 문장은 지식베이스 셋으로 불러 글자를 확인했다. 읽기가 오류를 내는 순간 바깥이 취소되는 순서 360가지(취소 시점, 읽기 지연, 한도)를 돌려 `never retrieved`가 0건이었고 예외의 글이 샌 곳도 없었다.
- `/security-review`: 확신 8 이상의 취약점 없음. 이 변경은 요청 입력, 파일 경로, 서브프로세스, 새 SQL을 더하지 않는다. 스킬이 넘긴 diff 블록이 비어 있어 변경 파일을 직접 읽었다.

판정:
- 고친 것: `_knowledge_bases_fact` 독스트링에 "읽기 자체가 실패한 오류만 점검이 기록하고, 칸으로 옮기다 난 오류는 칸에만 남는다"를 적었다.
- 남긴 것: 위 Minor 둘(`dispose`는 06이 지은 시험 있는 공개 면이고, 5초 한도는 티켓이 정한 것이다). 17초 합산은 티켓 12(서버 경로)가 이미 병합되어 그쪽에서 `CreateDiagBundleDeps`를 채울 때 다시 볼 일이다.
