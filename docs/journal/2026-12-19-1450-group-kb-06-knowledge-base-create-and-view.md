# group-kb 06: 지식베이스를 화면에서 생성하고 목록과 하나 화면에서 본다 · 2026-12-19

`group-kb` 기능의 여섯째 티켓(`.scratch/group-kb/issues/06-knowledge-base-create-and-view.md`)을 구현한 세션의 기록이다(Sonnet 5.5). 브랜치는 `feature/06-knowledge-base-create-and-view`이고 기준은 `origin/dev`(501e8a3d)다. 웹 화면은 포크 서브에이전트가 짰고, 시험 실행은 중재 세션 `커밋 실패 중재 처리`의 슬롯 규칙에 따라 한 번에 돌린다.

## 한 일

- 규칙(`domain/knowledge_base_rules.py`): 청킹(전략 `structure_first`, 조각 최대 크기 64~8192, 겹침 0~최대의 절반), 최소 점수 0~1(`nan`과 무한대 거부), 리랭커 규칙(`reranker_not_installed`, `min_score_requires_reranker`), `search_blocked`. 두 값을 건드리지 않은 요청은 받는다. 오류 코드 셋(`knowledge_base_name_taken` 409, 나머지 둘 422)을 `errors.py`와 `server/problems.py`에 더했다.
- 생성(`app/create_knowledge_base.py`): 작업 단위 맨 앞에서 준비 명령과 같은 어드바이저리 잠금을 잡고, 그룹 행을 `FOR SHARE`로 잠가 있는지 본 뒤, 기본 지식베이스의 임베딩 값(주소, 모델, 차원)을 잠금 없이 읽어 베낀다. 지식베이스와 첫 현재 판, 소속, 맞추기 작업을 한 작업 단위에서 만든다. 벡터 색인은 맞추기 작업이 만든다. 같은 이름은 `Catalog.create_knowledge_base`의 고유 키 위반을 `knowledge_base_name_taken`으로 바꾼다.
- 읽기: 지식베이스 응답에 `groups`(그룹마다 문서 수와 조각 수)와 `search_blocked`, 설정에 `reranker_enabled`와 `min_score`, 목록과 하나의 응답에 `installation`(`app/installation.py`)을 더했다. 조각 수는 조각 표를 세지 않고 `document_index_states.chunk_count`의 합이다(`DocumentStore.count_live_documents_by_group`, `VectorIndex.sum_chunks_by_group`). 지식베이스의 `chunk_count`, 그룹마다의 수, 대시보드의 `chunks`가 같은 합을 쓴다.
- API: `POST /api/v1/admin/knowledge-bases`(201, `create_knowledge_base`)를 더하고 권한 표, 계약 파일, 웹 API 코드, 오퍼레이션 수(68)를 맞췄다.
- 진단 묶음: 색인 점검이 `no_documents`를 지식베이스마다가 아니라 설치 전체로 가린다(모든 지식베이스의 문서 수가 0이고 다른 문제가 없을 때만). 문장은 이름 없이 "설치에 문서가 하나도 없습니다. …"다. `diag-bundle` 명세의 해당 줄도 고쳤다.
- 시험 도우미: 둘째 그룹(`RoundTrip.add_group`)과 둘째 지식베이스(`add_group_with_knowledge_base`)를 관리 API로 만든다. 지식베이스는 만든 직후 맞추기 작업을 한 번 돌려 끝낸다. 현재 판이 없는 행(`add_knowledge_base`)과 소속(`link_group`)은 API가 없거나 08번 티켓이라 SQL로 남는다.
- 화면(포크 서브에이전트가 짰다): `/knowledge-bases`(목록, 생성 창), `/knowledge-bases/{UUID}`(정보, 설정 읽기, 재색인 경고와 시작, 든 그룹), 없는 UUID 안내, 탐색의 "지식베이스", 그룹 하나 화면의 지식베이스 링크, 대시보드 색인 표를 지식베이스마다 한 줄로, "확인 필요"에 검색 멈춤과 모델 변경, 문서 하나 화면의 지식베이스별 색인 상태와 조각 목록의 지식베이스 고르기, 오류 코드 문장 셋.
- 시험: 규칙 표(경계값), 응용(생성, 끼어들기 셋: 준비 명령이 잠금을 쥔 때, 생성이 쥔 때, 재색인 시작이 기본 지식베이스 행을 쥔 때), 조각 수 합산, 서버(생성의 성공과 실패, 리랭커 없는 서버, 검색 멈춤), 화면 단위(`KnowledgeBasesPage`, `KnowledgeBasePage`, `DocumentPageKnowledgeBases`, `format/knowledgeBases`, 대시보드와 문서 형식), 새 스토리 스물다섯.
- 05가 넘긴 정리: 그룹 이름을 읽는 `Catalog.list_groups`(포트와 어댑터)와 그 시험 파일(`tests/adapters/test_catalog_list_groups.py`)을 지웠다. `src`에서 아무도 부르지 않고 시험 하나만 쓰던 것이다(`git grep "\\.list_groups()"`). REST의 `list_groups` 경로는 따로 있다. 05 일지 "다음"이 "06이 같은 조회를 쓰지 않으면 지운다"고 넘긴 일이다.

## 확인한 것

- 슬롯 안에서 순서대로 돌렸다(중재 세션 `커밋 실패 중재 처리`의 신호). 전체 pytest(`-n 8`)는 8606건이 모두 통과했다(21분 41초). `pnpm -C web verify`는 처음에 vitest 2건이 빨개서 고친 뒤 다시 돌려 71개 파일 1969건이 통과했다(6분 5초).
  - 빨간 2건은 시험 쪽 결함이었다. 하나는 시험 자료가 현재 판의 청킹 전략(`heading`)과 다른 값(`structure_first`)으로 덮어 "청킹 전략" 변경 문장이 하나 더 붙은 것이고, 하나는 `getAllByRole("option", { selected: true })`가 지식베이스를 고르는 `<select>`의 선택된 `<option>`까지 센 것이다(조각 목록 `listbox` 안으로 범위를 좁혔다).
  - 사진 정답은 `pnpm -C web visual:admin:update`로 갱신했다(22분 34초). 새 스토리 정답 64장과 탐색에 "지식베이스" 항목이 생겨 바뀐 기존 정답 432장이다. 갱신 중 `KnowledgeBaseDetailView` 스토리 아홉이 "디자인 토큰에 없는 클래스를 그렸다: 임의값 클래스 `grid-cols-[…]`"로 그리다 예외가 났다. vitest는 이 검사를 보지 않아 사진 단계에서야 드러났다. 설정과 설치 절의 `dl`을 그룹 하나 화면과 같은 행(`flex flex-wrap` 안에 `min-w-cell-min` 항목 이름)으로 바꾸고 그 스토리만 다시 찍었다. 비교 모드(`visual:admin -g knowledgebase`) 44건이 통과했다. 정답 전체를 비교 모드로 한 번 더 돌리지는 않았다(CI의 `visual` 잡이 본다).
  - CI의 `visual` 잡이 앞 두 푸시(`e7f72a71`, `2d078d8a`)에서 모두 빨갰다. 사진 비교가 아니라 같은 잡의 `pnpm test:storybook`이 `KnowledgeBaseCreateDialog`의 `CreateFilled`(넓은 화면과 좁은 화면 둘)에서 "같은 글 `설비 매뉴얼`을 가진 요소가 여럿"이라며 멈췄다. 그룹 목록을 연 채라 고른 칩과 목록 항목이 같은 이름을 가졌는데, 그 스토리의 `play`가 글로 하나를 찾았다. 칩의 빼기 단추(`설비 매뉴얼 빼기`)를 이름으로 찾도록 고쳤고, 그 스토리 파일만 `pnpm -C web exec vitest run --project "admin-storybook-*" KnowledgeBaseCreateDialog`로 돌려 16건이 통과했다. 로컬에서 돌린 사진 비교(`visual:admin -g knowledgebase`)는 이 단언 실패를 빨강으로 내지 않아 놓쳤다.
  - 변이 프로브 3·4(`diag_index_mutations.toml`)를 돌려 둘 다 기대대로 빨개졌다. 변이 3의 `expect_output`이 시험이 실제로 찍는 글이 아니어서 `At index 0 diff: <CheckStatus.PROBLEM: 'problem'> != <CheckStatus.OK: 'ok'>`로 고쳤다.
- 커밋의 pre-commit(훅 건너뛰기 없음): 첫 커밋 `16af685b`은 21분 50초(전체 pytest 1287초, 웹 525초)로 모두 통과했다. 리뷰 반영 커밋은 첫 시도가 변이 표 검사(`mutation tables`)에서 막혔다. 표지가 pytest가 단언을 풀어 쓴 줄이라 다른 까닭의 빨강과 가려지지 않는다는 규칙이다. 단언에 받은 값이 든 메시지를 싣고 그 글을 표지로 고쳐 다시 돌려 통과했다(전체 pytest 1285초). 둘째 커밋은 `e7f72a71`(원천이 지워진 문서 건)이다. 셋째 커밋 `2d078d8a`(`list_groups` 정리와 일지 마무리)도 전체 pre-commit을 통과했다(전체 pytest 1158초). 넷째 커밋(스토리 `play` 수정)의 pre-commit 결과는 일지에 적을 수 없어 PR 본문에 적는다.
- 시험 서버를 `run_server`로 띄우는 길은 이벤트 루프를 돌리므로 비동기 시험 안에서 부르면 `Runner.run() cannot be called from a running event loop`가 난다. 리랭커 없는 서버는 동기 픽스처에서 띄운다.
- 수집 API의 `group` 칸은 이름이 아니라 UUID를 받는다. 이름을 넣은 시험은 422였다.
- `start_reindex`의 두 번째 `begin()`이 기본 지식베이스 행을 고치는 잠금으로 쥔다. 끼어들기 시험은 그 작업 단위를 `pause_on=2`로 멈춘다.

## 셀프 리뷰

범위: base `501e8a3d`(origin/dev와 같다), 변경 파일 54개(추적), 미추적 28줄(폴더 포함), 커밋 0개. 표준 축(sonnet·high)과 명세 축을 나란히 돌렸다.

**표준 축.** 확정에 가까운 것 넷, 냄새(판단) 여럿.
- 고친 것:
  - 지식베이스 하나 화면의 설정 절 문장 "설정을 고치는 칸은 이어서 열립니다."가 아직 없는 티켓 07을 화면에서 약속했다. 문장을 지웠다(`KnowledgeBaseDetailView.tsx`).
  - 낡은 미래형 둘: `.scratch/diag-bundle/spec.md`의 "어느 쪽이 먼저 지어질지는 정해지지 않았고 …"와 `.scratch/diag-bundle/plan.md`의 "…판정을 짓거나 고치는 티켓이 함께 한다". 07이 먼저 지어졌고 06이 판정을 고쳤다는 말로 바꿨다.
  - `cause_sentence(NO_DOCUMENTS, other_knowledge_bases=2)`가 "설치에 문서가 하나도 없습니다 … 다른 문제가 있는 것이 2개 더 있습니다."를 냈다. `no_documents`는 다른 코드가 하나도 없을 때만 점검의 코드가 되므로 모순이다. 이 코드에서는 "더 있다"를 붙이지 않게 고치고 독스트링과 시험(`test_문서가_없는_문장은_이름_없이_…`)을 맞췄다.
  - `check_reranker_rules`의 독스트링과 명세("이미 어긋난 지식베이스에서 이름만 고치는 요청은 받는다")가 코드와 어긋났다. 리랭커가 있는 설치에서는 이름만 고쳐도 `min_score_requires_reranker`로 거부됐다. 두 값을 건드리지 않은 요청은 설치와 상관없이 받게 고치고 표 시험에 줄 셋을 더했다.
- 남긴 것:
  - Duplicated Code: 첫 판 `IndexVersion(...)` 조립(`create_knowledge_base`와 `default_records`), 그룹별 조각 수 합산 3줄(`admin_dashboard`와 `_report`. 대시보드는 지식베이스마다 질의한다), 제품 기본 청킹 512/64가 `DEFAULT_CHUNKING`과 `adapters/settings.py`에 둘 다 있는 것, 화면 `format/knowledgeBases.ts`와 `format/groups.ts`의 뼈대. 07~10이 같은 자리를 다시 만지므로 그때 묶는다. 기본 청킹 둘은 뜻이 다르다(설정 파일의 값은 기본 지식베이스를 처음 만들 때만 쓰고 제품 기본값은 생성 창이 채운다).
  - `NewKnowledgeBase.reranker_enabled: bool | None`(세 값), 청킹 세 값이 풀렸다 다시 묶이는 것: 07이 수정 요청을 같은 모양으로 받을 때 함께 다듬는다.
  - `create_knowledge_base` 한 함수가 검증, 기본값, 트랜잭션, 엔티티 조립을 다 한다(Minor).
  - `_no_documents_check`가 코드를 버리고 이름만 쓰는 것(Nit).

**명세 축.** (a) 다섯, (b) 하나, (c) 넷, (d) 틈 없음.
- 고친 것:
  - 대시보드 "확인 필요"가 임베딩 모델이 바뀐 까닭에 옛 문장("임베딩 모델 설정이 바뀌었습니다.")에 "지금의 색인 버전으로 답합니다"를 붙였다. 명세는 화면 16의 경고와 같은 글을 쓰라고 한다. `EMBEDDING_CHANGED_TEXT` 한 상수를 두 화면이 쓰고, 그 까닭이 든 지식베이스에는 검색 문장을 붙이지 않게 했다(`format/dashboard.ts`, `format/knowledgeBases.ts`와 시험).
  - 생성 때 이미 문서가 든 그룹의 문서가 작업자가 돈 뒤 새 지식베이스의 검색에 나오는지 보는 서버 시험이 없었다. `test_생성_때_이미_문서가_든_그룹의_문서가_…`를 더했다.
  - 둘째 그룹 도우미 `RoundTrip.add_group`이 SQL 직접 삽입이었다. 관리 API(`POST /groups`)로 만들게 바꾸고 호출 셋(`test_admin_api`, `test_search_complete`, `test_read_tools`)에 `await`를 붙였다. 소속을 넣는 `link_group`은 그 API가 08번 티켓이라 SQL로 남는다.
  - 범위 넘침 (b): 설정 절의 "설정을 고치는 칸은 이어서 열립니다."를 지웠다(표준 축 첫째와 같다).
  - 낡은 설명: 지식베이스 응답의 `chunk_count`, 대시보드의 `chunks`가 "현재 판에 든 조각"이라고 적혀 계약 설명에도 실렸다. 그룹 문서의 색인 상태 합이라고 고치고 계약 파일과 웹 API 코드를 다시 내보냈다(`check:api-client` 통과).
- 남긴 것:
  - (a) 대시보드의 "검색이 멈췄습니다" 줄에 최소 점수 값(그림은 0.25)을 싣지 않는다. 목록 응답에 `min_score`가 없어서다. 값을 싣자면 목록 응답에 칸을 더해야 한다. 지식베이스 하나 화면에는 값이 보이므로 링크로 이어 본다. 설정 수정을 짓는 07이 목록 응답을 다시 만지며 정한다.
  - (a) 문서 하나 화면은 지식베이스가 둘 이상에 든 문서에서만 판 번호와 고르기를 보인다. 하나에만 든 문서는 이전 모양 그대로다. 그림(`doc-view.dc.html`)이 한 지식베이스일 때를 따로 그리지 않아 이전 모양을 유지했다.
  - (a) `add_knowledge_base`(현재 판이 없는 지식베이스 행)는 관리 API로 만들 수 없다. 이 API는 첫 현재 판을 함께 만든다. 범위 판정과 "현재 판 없음" 시험이 쓰므로 SQL로 남긴다.
  - (c) `.scratch/diag-bundle/probes/diag_index_mutations.toml`의 변이 3·4가 옛 판정 코드를 `old`로 찾아 더는 맞지 않았다. 새 코드(`none_has_documents`, 두 칸의 `_ORDER`)에 맞게 고쳤다. 슬롯 안에서 `uv run python tools/mutate.py <표> 3 4`로 돌려 둘 다 기대 빨강을 봤다("확인한 것").
  - 지식베이스 하나 화면 설정 절에서 가장 긴 항목 이름 "최소 점수 기본값"이 항목 이름 칸의 최소 폭 토큰(`cell-min` 96px)보다 길어 값 열이 몇 픽셀 밀린다(사진 정답에 그대로 있다). 폭 토큰을 새로 만들 만한 차이가 아니라 남긴다.
  - (c) `min_score: true`가 1.0으로 받아지고 `-0.0`이 저장된다. 영향이 없는 값이라 남긴다.
  - (c) 리랭커 없는 설치의 생성 창에서 최소 점수 칸이 켜져 있다. 입력하면 서버가 `reranker_not_installed`로 거부한다. 명세가 이 칸의 모양을 정하지 않았다.
  - (d) 맞추기 작업이 끝내 실패하면 새 지식베이스는 벡터 색인이 없는 채로 남는다. 다시 잇는 길(그룹 다시 넣기)은 티켓 08이다. 201 응답은 커밋 뒤 따로 읽으므로 그사이 삭제되면 404다. 지식베이스 삭제는 아직 없다.

PR 직전 리뷰에 밀 주장(반영으로 새로 쓴 사실 문장의 원문):
- `knowledge_base_rules.py`: 두 값(리랭커 사용, 최소 점수)을 건드리지 않은 요청은 설치에 리랭커가 있든 없든 받는다. 최소 점수가 있는데 리랭커가 꺼져 있고 두 값 가운데 하나를 건드렸으면 `min_score_requires_reranker`다.
- `diag_checks.py`: `no_documents`는 설치 전체의 코드라 이름도 `other_knowledge_bases`도 받지 않는다. 다른 코드가 하나라도 있으면 점검의 코드가 되지 않는다.
- `format/dashboard.ts`: 임베딩 모델이 바뀐 까닭이 든 지식베이스에는 "재색인하는 동안 검색은 지금의 색인 버전으로 답합니다" 문장을 붙이지 않는다. 그 까닭의 문장이 검색이 어떻게 되는지까지 말한다.
- 계약 설명: 지식베이스의 `chunk_count`와 대시보드의 `chunks`는 현재 색인 판에서 그 지식베이스에 든 그룹의 문서가 가진 조각 수(색인 상태에 적힌 수)의 합이다.

## PR 직전 리뷰

CodeRabbit CLI 0.7.5(`coderabbit-review` 서브에이전트). 한 번에 보는 파일 150개 한도(변경 파일 622개, 사진 정답 532장)로 `--committed --base origin/dev --dir <폴더>`를 폴더 여덟(`src/rag_engine`, `tests`, `web/apps/admin`의 `components`·`api`·`format`·`hooks`·`testing`·`app`)에 돌렸고 모두 `review_completed`로 끝났다. 좌석 `Seat: not assigned`에서도 끝까지 돌았다. 보고의 요약은 열두 건(Critical 1, Major 6, Minor 5) 가운데 유효 셋, 보류 둘, 오탐 일곱이라 적었으나 본문에 오른 오탐은 여섯이다(건수가 하나 맞지 않는 까닭은 확인하지 못했다). `--dir`가 닿지 않은 몫은 `web/packages/api-client`(생성 코드), `openapi.json`, `.scratch`, 일지다. 앞의 둘은 계약 파일을 내보내는 명령이 만든 생성물이고, 이 PR의 `openapi.json` 변경은 본 세션이 `v0.1.0-rc.5`의 계약 파일과 오퍼레이션·스키마 칸 단위로 견줘 봤다(PR 본문 "계약 영향"). 남은 몫이 생성물과 문서뿐이라 대체 둘(`/security-review`, `bug-perf-review`)은 돌리지 않았다.

- 고친 것:
  - [Major] `count_live_documents`, `count_live_documents_by_group`, `sum_chunks_by_group`가 `documents.deleted_at`만 보고 원천에 지움 표시가 선 문서(`of_deleted_source`)를 셌다. 대시보드의 문서 상태 집계(`overall_status._is_live`)와 어긋나 원천을 지운 뒤 정리가 돌기 전까지 지식베이스 목록과 하나 화면의 문서 수와 조각 수가 많게 나온다. 세 곳에 `~of_deleted_source()`를 더하고 포트 독스트링(`domain/ports.py`)에 같은 뜻을 적었다. 어댑터 시험 셋(`tests/adapters/test_read_queries.py`의 `test_삭제된_원천의_문서는_…`)을 더하고 조건을 지워 빨강을 보는 변이 프로브(`.scratch/group-kb/probes/read_counts_mutations.toml`)를 남겼다. CodeRabbit은 앞의 둘만 짚었고 `count_live_documents`는 서브에이전트가 같은 구멍으로 확인해 더했다.
- 남긴 것:
  - [Minor, 뒤에 고침] `DocumentPage.tsx`: 고른 지식베이스가 문서의 목록에서 사라지면 `trail`(쪽 커서)과 `picked`가 이전 지식베이스의 것인 채로 남는다. 여기서는 "이 PR에는 그 길이 없다"며 09로 넘겼으나 틀렸다. 같은 문서를 다른 그룹으로 다시 수집하면(`ingest`의 그룹 바꾸기) 지금도 그 길이 열린다. PR 봇 리뷰가 다시 짚어 이 PR에서 고쳤다(아래 "PR 봇 리뷰").
  - [Minor] `tests/app/test_create_knowledge_base.py`의 끼어들기 시험 셋이 `release.set()`과 작업 회수를 `try/finally`로 묶지 않았다. 같은 도우미를 쓰는 기존 시험(`tests/adapters/test_reconcile_interleaving.py`)이 모두 이 모양이라 그 관례를 따랐다. 중간 단언이 실패하면 정리가 멈출 수 있으나 평소 초록일 때는 영향이 없다.
  - [보류, Minor. 뒤에 PR 봇 리뷰가 다시 짚어 고침] `format/dashboard.ts`의 `reindexSearchText`는 검색이 멈춘(`search_blocked`) 지식베이스에도 "재색인하는 동안 검색은 지금의 색인 버전 N으로 답합니다"를 붙인다. 바로 아래에 "검색이 멈췄습니다" 줄이 따로 선다. 이 문장은 이 티켓 앞에 이미 있던 대시보드 줄이고(옛 문장도 같았다), 멈춘 까닭(최소 점수는 있는데 리랭커가 없음)과 재색인은 서로 상관이 없어 두 줄이 같이 서도 거짓말은 아니다. 두 줄을 한 줄로 합치는 것은 07이 목록 응답에 `min_score`를 더하며 함께 정한다.
  - [보류, Minor] `strategyLabel`과 `strategyHelp`가 `Record`를 키로 바로 조회해 `"constructor"` 같은 상속 속성이 나올 수 있다. 전략 이름은 서버가 주는 값이고 지금은 `structure_first` 하나뿐이라 닿지 않는다. 전략이 늘 때(`installation.chunking_strategies`) `Map`으로 바꾼다.
  - 오탐 여섯(근거는 서브에이전트가 코드에서 확인해 보고에 적은 것이다): 오류 문장에 연결 문자열이 샌다는 Critical(알려진 코드는 `messages.ts`의 고정 문장이고 `problems.py`가 `detail`에 질의나 문서 내용을 넣지 않는다), 식별자를 두 번 푼다는 지적(같은 꼴이 `groups/[id]/page.tsx`에 있고 UUID에는 `%`가 없다), UUID를 바꿀 때 이전 데이터가 남는다는 지적(`usePolledRead`가 키별로 값을 둔다), `add_group`이 그룹을 `default` 지식베이스에 자동으로 잇는다는 지적(연결은 `add_group_to_knowledge_base`뿐이고 그룹 생성 API는 잇지 않는다), `add_group_with_knowledge_base`의 `work()`가 수집 작업을 먼저 처리한다는 지적(호출처 다섯을 확인했고 모두 수집 전이다), 대시보드 시험이 구현의 상수를 기대값에 다시 쓴다는 지적(문장을 한 곳에서 공유하는 것이 의도다).
- 다시 돌린 명령과 결과: 정적 검사(ruff, pyright)가 통과했다. 변이 프로브 `read_counts_mutations.toml`은 셋 모두 기대 빨강이다. 이 변경이 닿는 시험(`tests/adapters/test_read_queries.py`, `tests/app/test_knowledge_base_chunk_counts.py`, `tests/server/test_admin_knowledge_bases.py`, `tests/server/test_admin_knowledge_base_create.py`, `tests/server/test_admin_api.py`) 68건이 통과했다(4분 54초). 전체 pytest는 이 수정 뒤 다시 돌리지 않고 커밋의 pre-commit(`pytest` 전체 포함)이 갈음한다.

PR 직전 리뷰에 밀 주장(반영으로 새로 쓴 사실 문장의 원문):
- `document_store.py`·`vector_index.py`·`ports.py`: 문서의 원천이 지워졌으면 문서 행이 그대로여도 `count_live_documents`·`count_live_documents_by_group`·`sum_chunks_by_group`의 수에 들지 않는다. 대시보드의 문서 상태 집계(`_is_live`)와 같은 기준이다.

## PR 봇 리뷰

PR [#221](https://github.com/njh6803/rag-engine/pull/221). 봇은 CodeRabbit(리뷰를 요청해야 돈다)과 claude-review다. 첫 회차는 지적마다 Minor·Nit도 판정하고, 둘째 회차부터는 Critical·Major만 고친다.

- CodeRabbit 1회차(열두 건, 모두 Minor). 고친 것:
  - 조각 수의 합계가 0인 그룹을 맵에 담았다. 포트는 조각이 없는 그룹을 맵에서 뺀다고 정한다. `sum_chunks_by_group`에 `HAVING sum(chunk_count) > 0`을 더했다(`tests/adapters/test_read_queries.py`의 `test_조각이_하나도_없는_그룹은_…`이 0으로 담김에서 빨강이었다).
  - 검색이 멈춘(`search_blocked`) 지식베이스에 "지금의 색인 버전" 문장을 붙이던 두 곳(`format/dashboard.ts`의 `reindexSearchText`와 `rebuildingText`, `format/knowledgeBases.ts`의 `reindexWarningText`)이 그 문장을 빼게 했다. 앞서 "보류"로 남겼던 대시보드 줄의 판단을 바꾼 것이다(멈춘 지식베이스는 지금의 색인으로 답하지 않는다).
  - 재색인 시작이 409로 거절된 뒤 읽기가 다른 운영자의 재색인(진행 줄)을 보이면 옛 거절을 걷는다. 걷지 않으면 그 재색인이 끝나는 순간 옛 알림이 되살아난다(`KnowledgeBasePage.test.tsx`).
  - 문서 하나 화면에서 고른 지식베이스가 문서의 목록에서 빠지면 고른 값과 쪽 커서를 비운다(`DocumentPageKnowledgeBases.test.tsx`).
  - 생성 창이 그룹 목록을 읽지 못했을 때 "그룹이 없습니다"라 하지 않고 "그룹을 읽지 못했습니다"를 보이며 그룹 고르기를 막는다(그룹 없이도 생성할 수 있다). 읽는 중에도 같다(`KnowledgeBasesPage.test.tsx`).
  - 고른 그룹을 다른 운영자가 지워 목록에서 사라지면 창의 칩과 요청에서 뺀다(`KnowledgeBasesPage.test.tsx`).
  - 진단 변이 프로브(`diag_index_mutations.toml`)의 기대 문구가 시험 출력이 바뀐 뒤 어긋나 있었다. 단언 메시지에 받은 값을 넣고 그 문구를 기대값으로 삼았다(열여섯 변이 모두 기대 빨강).
- CodeRabbit 1회차에서 보류한 것:
  - [Minor] 생성 경로의 422(`min_score_requires_reranker`, `reranker_not_installed`)를 계약 파일에 선언하자는 지적. 계약 시험이 모든 422를 `ValidationProblem`으로 고정하고(`tests/server/test_openapi_contract.py`) 오류 문서를 심는 `install_problem_contract`는 409의 다중 모양만 선례가 있다. 수정 경로(07)가 같은 두 거부를 내므로 둘을 한 방식으로 07이 선언한다(07의 수용 기준에 받는 쪽으로 적었다).
  - [Minor] 재색인 줄의 색인 버전 번호가 응답에 없어 화면이 `current_index_version`의 번호로 말한다는 지적. 번호를 응답에 싣는 것은 계약 칸을 더하는 일이라 이 PR 밖이다. 아래 "다음"에 적었다.
  - [Minor] `BLOCKED_TEXT`(검색이 멈췄다는 문장)를 한 곳에서 공유하자는 지적. 07이 설정 절에서 같은 문장을 다시 쓰므로 그때 합친다(07의 수용 기준 15번이 문장을 이미 정했다).
- claude-review(마지막 리뷰 2d078d8): Critical·Major 없음. Minor·Nit은 보류한다. `RerankerServer`가 `create_knowledge_base` 모듈에 있는 것은 07이 그 모듈을 다시 열 때 옮긴다. `reranker_enabled: bool | None` 세 값과 첫 판 조립의 중복은 07~10이 수정·그룹 넣기 길을 지으며 함께 다듬는다(아래 "다음"에 이미 적었다). `RuntimeError("기본 지식베이스가 없다")` 문장이 두 곳(`create_knowledge_base.py`, `installation.py`)에 같이 있는 Nit은 같은 이유로 그때 합친다.
- 이번에 새로 안 사실: SWR은 `refreshInterval`을 함수로 받으면 그릴 때마다 주기 타이머를 처음부터 다시 건다(SWR 2.5.1 `use-swr`의 효과가 그 함수를 의존 목록에 둔다). `usePolledRead`가 함수를 넘기므로 부모가 주기보다 자주 다시 그리면 그 읽기는 주기로는 읽히지 않는다. 생성 창의 그룹 목록이 그렇다(뒤의 지식베이스 목록이 5초마다 창을 다시 그린다). 탭에 돌아올 때의 읽기는 되므로 이 PR은 그 길로 시험했고 고치지는 않았다.

## 다음

**다음 작업은 group-kb 07이다**(`.scratch/group-kb/issues/07-knowledge-base-settings-edit.md`. 지식베이스의 이름과 설정 수정). 06이 병합되면 07, 08, 12, 13의 막힘이 풀린다. 09(그룹 빼기), 10(삭제), 11(원천의 그룹 옮기기)은 08, 09, 10을 차례로 기다린다. 14(설치 안내와 수락 장면)는 07과 10을 포함한 앞 티켓 뒤다.

이어받을 상태:
- 07은 수정 요청이 리랭커 규칙(`check_reranker_rules`)을 같은 모양으로 받는다. 지금 `NewKnowledgeBase.reranker_enabled: bool | None`(세 값)과 청킹 세 값이 풀렸다 다시 묶이는 것을 그때 함께 다듬는다(일지 "셀프 리뷰"의 남긴 것).
- 07은 목록 응답에 `min_score`를 더할지 정한다. 대시보드 "검색이 멈췄습니다" 줄에 최소 점수 값(그림은 0.25)을 싣지 못하는 까닭이다. 같은 줄과 재색인 줄이 함께 서는 문장도 그때 정한다(일지 "PR 직전 리뷰"의 보류).
- 08은 `RoundTrip.link_group`(시험 도우미의 SQL 소속 삽입)과 맞추기 작업이 끝내 실패해 벡터 색인이 없는 지식베이스를 다시 잇는 길을 맡는다. `add_knowledge_base`(현재 판이 없는 행)는 관리 API로 만들 수 없어 SQL로 남는다.
- 문서 하나 화면의 `picked`·`trail` 비우기는 06이 지었다. 09의 수용 기준은 그 시험이 그룹을 빼는 길에서도 초록인지만 본다.
- 07은 생성과 수정의 리랭커 거부 422를 계약 파일에 함께 선언한다(07의 수용 기준에 적었다).
- 지식베이스 하나 화면의 재색인 줄이 "색인 버전 N"의 번호를 현재 색인 판의 값에서 가져와 말한다. 건설 중인 판의 번호와 현재 판의 번호가 서로 다르게 읽힐 수 있는 자리가 남아 있다. 번호를 응답 칸으로 싣는 일은 계약 칸을 더하는 일이라 07~10 가운데 응답 모양을 건드리는 티켓이 정한다.
- `usePolledRead`의 `refreshInterval`이 그릴 때마다 새 함수라 부모가 자주 다시 그리면 주기 읽기가 밀린다("PR 봇 리뷰"의 새로 안 사실). 화면 읽기를 만지는 티켓이 `useCallback`으로 고정할지 정한다.
- 06에서 이어진 화면 모양 하나: 지식베이스 하나 화면 설정 절에서 "최소 점수 기본값"이 항목 이름 칸의 최소 폭(`cell-min` 96px)보다 길어 값 열이 몇 픽셀 밀린다. 사진 정답에 그대로 있다. 설정 칸을 여는 07이 이 절을 다시 그릴 때 고칠 수 있다.
- 형제 워크트리 `glossary-release-number-names`가 `catalog.py`, `vector_index.py`, `admin_knowledge_bases.py`, `ports.py`, `admin_knowledge_base_api.py`, `admin_knowledge_base_models.py`, `tests/adapters/test_read_queries.py`, `tests/server/test_admin_knowledge_bases.py`, `tests/support/round_trip.py`를 함께 고친다(`tools/sibling_overlap.py`가 알렸다). 나중에 병합하는 쪽에서 글자 충돌이 날 수 있다.
- 이 PC의 무거운 실행(전체 pytest, 커밋의 pre-commit, 웹 검증, 사진 정답 갱신)은 한 번에 한 세션만 돈다. 슬롯은 중재 세션(`커밋 실패 중재 처리`)에 요청한다. 이번에 실제로 걸린 시간은 전체 pytest 21분 41초, `pnpm -C web verify` 6분, 사진 정답 갱신 22분 34초, 커밋의 pre-commit 약 21분이다.
- 사진 정답을 새로 찍을 때 `KnowledgeBaseDetailView`의 임의값 클래스(`grid-cols-[…]`)처럼 vitest가 보지 않고 스토리 렌더에서만 걸리는 디자인 토큰 검사가 있다. 화면을 새로 그리면 사진 정답 전체를 찍기 전에 새 스토리 하나를 `pnpm -C web visual:admin -g <스토리 이름>`으로 먼저 돌려 본다(전체는 22분 걸리고 이 검사는 그 안에서 처음 드러났다). 스토리의 `play` 단언은 `pnpm -C web test:storybook`이 판정한다. 로컬의 `visual:admin`은 이 실패를 빨강으로 내지 않았고 `pnpm -C web verify`에도 들지 않으니, 새 스토리의 `play`는 푸시 전에 `pnpm -C web exec vitest run --project "admin-storybook-*" <스토리 파일 이름>`으로 그 파일만 돌려 본다(이번 `CreateFilled`는 12초였다).
