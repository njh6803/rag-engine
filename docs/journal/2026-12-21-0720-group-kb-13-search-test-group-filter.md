# group-kb 13: 검색 시험에서 그룹으로 걸러 찾는다 · 2026-12-21

`group-kb` 기능의 열세째 티켓(`.scratch/group-kb/issues/13-search-test-group-filter.md`)을 구현한 세션의 기록이다(Sonnet 5.5). 브랜치는 `feature/13-search-test-group-filter`이고 기준은 `origin/dev`(c33d716f)다. 시험 실행은 중재 세션 `커밋 실패 중재 처리`의 슬롯 규칙에 따라 한 번에 돌린다.

## 한 일

- 서버: 검색 시험 요청에 `groups`(그룹 UUID의 목록, 선택)를 더했다. 비우거나 안 주면 그 지식베이스의 모든 그룹에서 찾고, 없는 그룹의 UUID는 오류 없이 어느 문서에도 맞지 않는다. 뜻은 MCP `filter.groups`와 같고 같은 유스케이스(`SearchRequest.groups`)를 부른다.
- 결과 항목은 `SearchTestResult`(MCP `SearchResult`에 `group_id`, `group`을 더한 모델)다. 도메인 `SearchHit`에 `group_id`와 `group`을 더했고, 후보 조회 SQL이 `groups` 표를 붙여 읽는다. MCP 검색 도구의 결과 모델은 그대로이고 그룹을 싣지 않는다.
- 계약 파일 `openapi.json`과 웹 API 코드를 다시 만들었다.
- 화면: 검색 시험에 "그룹 거르기"(여러 개 고르기 부품, 02가 지은 것)를 지식베이스 칸 아래에 더했다. 목록은 고른 지식베이스의 응답(`groups`)에서 읽고, 지식베이스를 바꾸면 비운다. 결과 카드는 근거 위치 줄 끝에 그룹 이름을 흐리게 보인다. 견본 `GroupFiltered`(화면 11)를 더했다.

## 셀프 리뷰

범위: base c33d716f, 파일 17개, 커밋 0개(전부 미커밋), 미추적 1개(이 일지). 표준 축과 명세 축을 서브에이전트 둘이 병렬로 돌았다.

표준 축의 지적과 판정:
- 살아 있는 명세에 남은 옛 문장(`.scratch/admin/spec.md` 401·403줄의 "그룹으로 거르는 칸은 두지 않는다", "결과 항목은 MCP 결과 항목과 같은 모델") → 고쳤다. 두 줄에 group-kb 티켓 13이 바꿨다는 말을 덧붙였다. 115·607줄은 "group-kb가 짓는다"는 말이라 지금도 맞아 두었고, 닫힌 티켓(`.scratch/admin/issues/14-search-test.md`)과 설계 기록(`.scratch/admin/design/screens-prompt.md`)은 기록이라 고치지 않았다.
- 사진 정답이 없다 → 이미 계획에 있다. 중재 세션의 슬롯 안에서 `visual:admin:update -g SearchTestView`로 만든다.
- `_result_of`가 덤프했다 다시 검증하는 왕복 → 고쳤다. `dict(모델)`로 풀어 안쪽 모델을 그대로 넘긴다.
- 시험 이름 "결과 카드마다 그룹 이름을 보인다"가 첫 카드만 본다 → 고친다(카드마다 서로 다른 그룹을 보게 한다).
- `group_id`와 `group`을 묶는 작은 타입(Primitive Obsession, 약함) → 남긴다. 지금은 두 칸뿐이고 묶을 필요가 생기지 않았다.

명세 축의 지적과 판정:
- 그림의 그룹 목록 항목에 있는 "문서 N건" 보조 글이 빠졌다 → 고친다(`MultiSelectOption.note`).
- 독스트링 "없는 그룹의 UUID는 오류가 아니라 빈 결과다"가 닫힌 말이다(없는 UUID와 있는 그룹을 함께 주면 있는 그룹의 결과가 나온다) → 고쳤다. "오류 없이 어느 문서에도 맞지 않는다(없는 UUID만 주면 빈 결과다)".
- `_final_select` 독스트링이 그룹 표를 붙이는 것을 말하지 않는다 → 고쳤다.
- 폴링이 고른 그룹을 지식베이스에서 뺀 응답을 가져오면 요청이 거르기 없이 나가 "넓어진 결과"가 나오고, 그 그룹이 다시 돌아오면 칸을 고치기 전까지 칩이 되살아난다 → 남긴다. 화면과 요청은 늘 일치하고 해롭지 않다.

반영으로 새로 쓴 사실 문장(PR 직전 리뷰에 밀 주장): "없는 그룹의 UUID는 오류 없이 어느 문서에도 맞지 않는다(없는 UUID만 주면 빈 결과다)"(`admin_search_api.py`의 `groups` 설명).

리뷰 반영 뒤 화면에 더한 것: 그룹 고르기 목록의 이름 옆에 "문서 N건"(그림 `try.dc.html`의 `groupItems`). 시험은 카드마다 다른 그룹을 서버가 돌려주고 각 카드가 자기 그룹을 보이는지 본다.

## PR 직전 리뷰

CodeRabbit CLI는 이 PC에서 로그인이 없어 돌지 못했다. 그래서 내장 `/security-review`(보안)와 `bug-perf-review` 서브에이전트(버그·성능)를 대신 돌렸다.

- 보안: 지적 없음. SQL에는 사용자 글이 닿지 않고(`groups`는 `list[UUID]`), 권한 범위는 넓어지지 않고, 화면은 그룹 이름을 글자로만 그린다.
- 버그·성능: Critical·Major 없음. 겨냥한 주장 넷(없는 UUID, MCP 결과에 그룹 칸 없음, JOIN이 조각을 잃지 않음, 지식베이스를 바꾸면 그룹이 빔)이 모두 맞다고 봤다.
- Minor 둘을 고쳤다. 명세 `.scratch/admin/spec.md` 401줄의 본문 칸 목록에 `groups`를 넣고 모순되던 "두지 않는다" 문장을 풀어 썼다. 시험에 "없는 UUID가 섞여도 있는 그룹의 결과는 그대로 나온다"를 더했다(`tests/server/test_admin_search.py`, 그 시험 초록).
- Nit 하나는 남긴다. `groups`에 길이 상한이 없다. 서로 다른 UUID를 수천 개 줘도 SQL 배열이 될 뿐이고, 로그인한 운영자와 관리 토큰만 닿는 경로라 영향이 작다.

## 확인한 것

- 서버: `tests/server/test_admin_search.py` 30개 초록(약 4분). 새 시험 다섯(결과 칸, 그룹으로 거르기, 비우거나 안 줌, 없는 UUID, UUID가 아닌 글 422).
- 화면: 단위 시험 두 파일 48개 초록. 지식베이스를 바꾸면 거르기가 비는 시험은 `SearchForm`의 `groups: []`를 지우면 빨강이 되는 것을 봤다(두 지식베이스에 함께 든 그룹을 골라 바꾼다. 한 지식베이스에만 든 그룹이면 `groupsWithin`이 따로 걸러 이 줄이 없어도 초록이라 그 경우는 못 가린다).
- 중재 세션의 슬롯(07:19 시작): `pnpm -C web verify` 초록(71개 파일, 1980개 시험, 약 10분), 견본 `play` 18개 초록, 사진 정답 갱신(`visual:admin:update -g SearchTestView`) 약 2분에 36장(기존 32장 갱신, 새 견본 `GroupFiltered` 4장). 마지막 수정 뒤 린트·서식·타입 검사·계약 일치도 다시 초록.
- 파이썬: pyright 0건, import 경계 2계약 유지. 전체 pytest와 나머지 검사는 커밋의 pre-commit이 돈다.

## 다음

- 이 티켓은 기능의 마지막이 아니다(14번 설치 안내와 수락 장면이 남는다). 기능 단락과 `끝` 줄은 14번이 닫을 때 싣는다.
- 형제 07·08·12도 `openapi.json`과 `web/packages/api-client/src/generated/openapi.ts`를 고친다(`tools/sibling_overlap.py`가 알렸다). 나중에 병합하는 쪽이 dev를 합친 뒤 `uv run python tools/export_openapi.py`와 `pnpm -C web run generate:api-client`로 다시 만들어 푼다. `entities.py`와 `vector_index.py`는 `glossary-release-number-names`도 고친다.
- PR 봇(CodeRabbit 첫 회차, Minor)의 지적을 뒤로 넘겼다. 그룹 거르기 목록의 "이름으로 찾기" 칸(`MultiSelectField`)에서 Enter를 누르면 감싼 `<form>`이 제출되어 검색이 한 번 더 나간다. 읽기 검색 한 번이 늘 뿐이고 값은 어긋나지 않는다. 같은 부품을 쓰는 토큰 대화상자와 지식베이스 만들기 대화상자(`TokenDialogs.tsx`, `KnowledgeBaseCreateDialog.tsx`)에서도 똑같이 일어나므로 이 티켓에서 한 화면만 고치지 않고, 부품에서 Enter의 기본 동작을 막는 고침을 한 번에 한다. 새 티켓이나 대기열 항목으로 올릴 일이다.
- `.scratch/admin/spec.md`의 115·607줄("group-kb가 짓는다")은 14번까지 지나야 지난 일이 되므로 그대로 두었다.
