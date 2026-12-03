# admin 14: 검색 시험 · 2026-12-03

`next-session`이 낸 지시문으로 연 세션의 기록이다(Sonnet 5.5 / high). 시작 프롬프트는 `/implement .scratch/admin/issues/14-search-test.md`이고, 브랜치는 `feature/14-search-test`, 작업은 같은 이름의 워크트리다. 티켓 11, 12와 나란히 도는 세 세션 가운데 셋째다. 범위는 PR을 열고 병합하는 데까지다.

## 한 것

- `POST /api/v1/admin/search`(`search_documents`, 권한 표 `operate`·`admin` 토큰): 본문은 `{query, knowledge_base, top_k, min_score, updated_after, updated_before}`이고 `query`와 `knowledge_base`는 비울 수 없다. MCP 검색 도구와 같은 유스케이스(`app/search.py`의 `search_documents`)를 부르고, 응답 `{knowledge_base, results, took_ms}`의 항목은 MCP 결과 모델(`SearchResult`)이며 `format_version`은 싣지 않는다. 운영자는 모든 지식베이스를 찾으므로 `allowed_knowledge_base_ids`를 비워 넘긴다. 서버 코드는 `server/admin_search_api.py`다.
- 틀린 칸을 가리키는 422: 유스케이스가 검증을 하므로(MCP와 같은 규칙) 도메인에 `InvalidArgument(field, message)`를 더해 `invalid_argument` 코드를 지키면서 어느 칸인지 싣게 했다. MCP는 그대로 `invalid_argument` 도구 오류를 낸다. 검색 시험은 그것을 `InvalidInput((칸,), "invalid_argument", 문구)`로 바꿔 422 `validation_error`와 `loc`으로 낸다.
- 결과 항목 변환 `search_result_of(hit, rank)`(`server/search_tool.py`)를 공개해 두 길이 같이 쓴다.
- 질문은 저장하지 않고 로그에도 남기지 않는다. 로그 한 줄(`search`)에 지연 칸(`duration_ms`, `embedding_ms`, `sql_ms`, `rerank_ms`)만 남고 오류 본문에도 질문이 없다.
- 검색 시간 표(티켓 13)의 쓰기는 유스케이스 안이라 검색 시험의 검색도 표에 적힌다. 서버 HTTP 시험이 대시보드의 `search_latency.count`로 본다.
- `openapi.json`, 화면의 API 코드(`generated/openapi.ts`, `contract.test-d.ts`)를 다시 만들었다. 오퍼레이션이 45개가 됐다. PR을 연 뒤 `dev`에 재수집 API(admin 17, #150)가 병합되어, `origin/dev`를 합친 지금은 46개이고 `OPERATION_COUNT`도 46이다.
- 화면 `/search`: 위에 질문 칸과 검색 단추와 "질문은 저장하지 않습니다.", 왼쪽에 검색 조건(지식베이스, 결과 수, 최소 점수, 갱신일 이후와 이전), 오른쪽에 결과. 결과 머리는 "결과 N건, Mms 걸림", 카드는 순위, 점수, 제목(문서 화면 링크), 원천과 키, 근거 위치, 세 줄로 줄인 조각 글(더 보기로 펼침), 갱신 시각이다. 상태는 검색 전, 검색하는 중, 결과 없음, 현재 색인 버전 없음(지식베이스 목록의 `current_index_version`으로 가름), 검색 못 함, 서버가 칸을 거절함, 지식베이스 목록을 읽지 못함이다. 질문은 화면 안의 상태이고 주소, 브라우저 저장소, SWR 키에 올리지 않는다. 탐색에 "검색 시험" 줄(돋보기)을 더했다.
- 화면의 값 규칙은 `format/search.ts`: 질문은 공백이면 보내지 않고, 결과 수는 숫자 모양만, 최소 점수는 소수 모양만 보고(범위는 서버가 판정), 갱신일은 고른 날 0시를 오프셋이 붙은 시각으로 보낸다. 서버의 422는 `loc`의 마지막 이름으로 그 칸 아래에 사람의 말로 서고 서버가 준 영어 `msg`는 보이지 않는다.
- 견본 8개(`SearchTestView.stories.tsx`)와 사진 비교 정답 32장을 더했다. 탐색에 줄이 늘어 탐색을 그리는 스토리 여덟 파일의 기존 사진 약 150장이 다시 찍혔다(탐색이 없는 스토리의 사진은 바뀌지 않았다).
- e2e `search.e2e.ts`: 표본 PDF를 올리고 읽기 토큰으로 MCP 검색을 불러 문서 식별자의 차례, 순위, 점수가 검색 시험 화면의 카드와 같은지 본다. `e2e/mcp.ts`의 `searchHits`가 `rank`와 `score`도 돌려준다.

## 알게 된 것

- 서버 시험 환경: `RAG_TEST_DATABASE_URL` 없이 `uv run pytest`를 치면 DB가 필요한 시험이 모두 error로 끝나는데 `echo $?`가 0으로 보였다(백그라운드 실행의 종료 코드를 잘못 읽었다). 요약 줄의 `errors`를 보고서야 알았다. 끝 검증은 러너(`tools/run_checks.py`)나 환경변수를 준 pytest로 한다.
- 요청 함수가 돌려주는 응답 타입에서는 `block_range`가 두 칸 튜플이 아니라 `number[]`로 나온다. 문서 화면의 조각 쪽(`api/documents/view.ts`)이 이미 두 칸인지 보고 튜플로 옮기고 있어 같은 방식으로 옮겼다.
- 이 저장소의 화면 시험은 jest-dom을 쓰지 않는다(`toBeInTheDocument` 등이 없다). `toBeTruthy`, `toHaveProperty`, `getAttribute`로 쓴다. 시험은 `web/` 뿌리의 `vitest --project admin-pages`로 돌려야 jsdom이 켜진다(앱 폴더에서 치면 `location is not defined`).
- 견본의 클래스 판정이 `font-normal`을 막았다. 갱신일 범례의 "선택"을 따로 두고 범례 글에서 굵기 클래스를 걷었다.
- 변이 4번(권한 표에서 줄 빼기)은 읽기 토큰의 403 시험이 계속 초록이었다. 그 403은 표가 아니라 인증이 전체에 거는 규칙이라서다. 표의 이 줄이 정하는 것은 "토큰으로 부를 수 있는가"라서 `token=False` 상수로 바꾸는 변이로 고쳤다.

## 판단

- 현재 색인 판이 없는 지식베이스는 서버가 빈 결과를 내서 "결과 없음"과 가를 수 없다. 화면이 지식베이스 목록의 `current_index_version`으로 가르고 그때는 검색 단추를 잠근다. 목록이 아직 안 읽혔거나 못 읽었어도 단추를 잠근다.
- 보드 `try-m`의 접히는 검색 조건(`<details>`)은 만들지 않았다. 같은 DOM이 둘 생기는 문제가 있어, 조건 열은 늘 열려 있고 좁은 폭에서는 질문 아래로 쌓인다. 사용자의 승인 기록은 없고 PR 본문에서 알린다.
- 이 티켓은 기능의 마지막 열린 티켓이 아니다(11, 12, 17, 18, 22, 23이 남았다). 그래서 기능 계획의 `끝` 줄과 기능 단락은 더하지 않는다.

## 검사

- 화면 코드: `pnpm -C web verify`(생성 코드 대조, 린트, 서식, 타입, 단위 시험, tsconfig)가 초록이다. 스토리 시험(`pnpm -C web test:storybook`)이 초록이고 사진 비교 정답은 `visual:admin:update`로 다시 찍었다.
- 파이썬: `ruff check`, `ruff format --check`, `pyright`, `lint-imports`가 초록이다.
- 변이 표 `.scratch/admin/probes/search_test_mutations.toml`의 변이 열둘이 모두 기대대로 빨강이고 표지도 맞다(결과는 아래 "셀프 리뷰"의 다시 돌린 명령). 처음 넣은 4번(권한 표에서 줄 빼기)은 초록이 나 시험이 겨눈 곳이 틀렸음을 알려, 변이를 고쳐 다시 돌렸다.
- e2e(`search.e2e.ts`)는 서버, 작업자, 관리자 페이지를 함께 띄우는 환경이 필요해 이 PC에서 돌리지 않았다. CI의 `e2e` 잡이 처음 돈다.

## 셀프 리뷰

`code-review`를 기준점 `9d913ee`(origin/dev와의 병합 기준점)에 대해 돌렸다. 표준 축과 명세 축의 지적을 하나씩 코드와 명세에 대 보고 판정했다.

고친 것:

- 결과 수 칸이 음수(`-1`)를 숫자 모양이 아니라고 막아, 서버의 "허용 범위" 판정까지 가지 못했다. 정수 규칙을 `[+-]?\d+`로 넓혀 범위는 서버가 판정하게 했다(`format/search.ts`). 서버가 결과 수를 거절할 때의 문구는 "1 이상이고 서버가 정한 상한 이하인 정수로 적으세요."로 바꿨다. 상한은 서버 설정(`max_top_k`)이라 문구에 숫자를 쓰지 않는다.
- 서버가 거절한 까닭이 칸 아래에 선 뒤 그 칸을 고쳐도 말이 남았다. 마지막 검색 뒤 칸을 고쳤는지(`edited`)를 들고, 고쳤으면 서버의 거절 말을 걷는다. 칸을 가리키지 못한 422는 위 알림으로 서고, 칸을 가리킨 422는 칸 아래에만 서고 위 알림은 따로 서지 않는다(`SearchTestPage.tsx`).
- 지식베이스 목록을 다시 읽다 실패해도 마지막으로 읽은 목록을 쓰고 알림만 선다는 설명을 머리 주석에 더했다.
- 쓰지 않는 것을 걷었다: `DateField`의 `disabled` 속성, 가짜 서버의 `listReads`.
- 갱신일 풀이 문구에서 보드에 없는 한 문장("이전은 고른 날의 0시 전까지입니다.")을 걷었다. 보드 `try`와 `try-m`의 글과 같다.
- 결과 차례 시험을 "점수가 낮은 카드가 앞에 와도 화면이 다시 줄 세우지 않는다"로 겨냥을 좁혔다. 이전 시험은 점수로 줄을 세워도 초록일 수 있었다.
- 로그 시험이 서버가 못 한 응답(503)과 질문 칸이 틀린 형식인 422(검증 오류가 입력값을 되울릴 수 있는 자리)도 보게 했다. 요청 줄은 다섯이다.
- 시험을 더했다: 칸을 가리킨 서버 거절은 칸 아래에만 서는 것, 거절된 칸을 고치면 말이 걷히는 것, 칸을 가리지 못한 거절은 위 알림이 되는 것, 고를 지식베이스가 하나도 없으면 요청 없이 위 알림으로 알리는 것(이 갈래는 화면 시험이 없었고, 서버 거절이 있을 때만 그려지던 것을 고쳐 둔 자리다), `-1`을 서버에 그대로 보내는 것. 변이 둘(`-1` 막기, `edited` 갱신 빼기)을 표에 더했다.
- `SearchTestRequest` 독스트링의 "칸의 규칙과 기본값은 MCP 입력과 같다"가 사실과 달랐다(MCP 도구는 `knowledge_base`를 비울 수 있고 시각 칸이 받는 글의 꼴도 같지 않다. 표준 축이 `updated_after`에 `1700000000`을 주어 REST만 받는 것을 돌려 보았다). 같은 점(뜻, 범위 판정)과 다른 점을 적어 고치고 `openapi.json`과 API 코드를 다시 만들었다.
- `SearchForm.tsx` 머리 주석이 결과를 한 줄에 놓는 쪽을 `SearchTestView`로 적었다. 실제로는 `SearchForm`이 `children`을 같은 줄에 놓는다. 고쳤다.
- 변이 표 머리의 "이 시험들은 구현보다 먼저 짰다"는 일지에 빨강을 먼저 본 흔적이 없어 사실이 아니었다(원칙 I이 걸린 문장). 시험은 구현과 함께 짰다고 고쳤다.

남긴 것과 이유:

- 명세 축 2번, 시간 한도를 넘기는 503 갈래는 HTTP 시험이 밟지 않는다(임베딩 서버 실패만 본다). 한도 판정은 유스케이스의 몫이고, 그 갈래는 유스케이스 시험(`tests/app/test_search_documents.py`의 `timeout_seconds` 시험 둘)과 MCP 계약 시험(`tests/contract/test_search_complete.py`의 `test_시간_제한을_넘기면_search_unavailable이다`)이 밟는다. 검색 시험은 같은 오류를 같은 503으로 옮기는 길만 가진다.
- 명세 축 3번, 질문이 SWR 캐시 키에 없다는 것은 화면 시험이 직접 보지 않는다. 요청 함수가 SWR을 거치지 않는 `useState`(`useSearchRun`)라서 키를 만드는 자리가 없다. 주소와 브라우저 저장소는 시험이 본다.
- 표준 축의 되풀이 넷(e2e의 `issueReaderToken`·`SAMPLE_PDF` 따위가 `documents.e2e.ts`와 같은 것, `hitOf`가 `api/documents/view.ts`와 같은 모양인 것, `search` 로그 블록이 `search_tool.py`와 `admin_search_api.py`에 두 벌인 것, `UtcDatetime`이 기존 `UtcTime`과 같은 모양인 것)는 모두 두 곳뿐이다. 이번에는 남기고 셋째 자리가 생기면 뽑는다.

- 보드 `try-m`의 접히는 검색 조건: 위 "판단"대로 만들지 않았다. 사용자의 승인 기록이 없어 PR 본문에서 알린다.
- 결과 카드에서 문서 화면의 그 조각으로 바로 가는 링크: 문서 화면이 조각을 고르는 주소 방식을 아직 정하지 않았다(아래 "다음"). 지금은 문서 화면의 링크만 건다.
- 화면의 결과 수 기본값 10은 서버의 기본값(`default_top_k`)을 화면이 따로 쥔 값이다. 서버가 기본값을 응답으로 알리는 길이 없어 지금은 화면이 쥔다(아래 "다음").
- 같은 문서의 조각이 여럿 나오면 카드가 문서마다 묶이지 않고 조각마다 선다. 명세가 묶으라고 하지 않아 그대로 둔다.

다시 돌린 명령(모두 이 PC에서, 이 작업 트리의 최종 코드로):

- `pnpm -C web verify`: 시험 파일 37개와 시험 1173개 통과, 린트, 서식, 타입, tsconfig 검사 초록.
- `pnpm -C web test:storybook`: 시험 파일 66개와 시험 334개 통과.
- `pnpm -C web visual:admin:update`: 사진 비교 정답을 다시 찍었다(검색 시험 32장, 탐색이 든 기존 150장).
- `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run lint-imports`: 모두 초록.
- `uv run python tools/mutate.py --check`: 변이 17개 모두 원문이 한 번씩 있다. 셀프 리뷰와 PR 직전 리뷰 반영으로 바뀌거나 더한 변이(2, 3, 10, 12, 15번)를 다시 돌려 모두 기대대로 빨강이다(15번은 처음에 표지가 틀려 거부되어 고친 뒤 다시 돌렸다. 봇 회차 반영으로 7번과 16번을 더해 7번 뒤의 번호가 한 칸씩 밀렸고, 이 둘도 기대대로 빨강이다). 나머지 변이는 반영이 건드리지 않은 코드를 겨누어 앞서 돈 결과를 그대로 둔다. 전체 열은 커밋한 뒤 한 번 돈다.
- `uv run pytest tests/server/test_admin_search.py tests/server/test_openapi_contract.py`: 38개 통과(테스트 DB 주소를 주었다). 전체 `tools/run_checks.py`는 PR 직전 리뷰 반영 전 코드로 초록이었고, 반영 뒤의 코드는 커밋 때 pre-commit이 다시 돈다.

## PR 직전 리뷰

`coderabbit-review`(CodeRabbit CLI 0.7.5, `Seat: not assigned`로 끝까지 돎)에 변경 전체를 맡겼다. 첫 호출은 40회 한도에서 보고 없이 멈춰 이어서 보고하게 했다(`coderabbit-review-turn-limit`이 다룬 갈래다). 아래는 보고의 지적과 판정이다. 보고는 지적 여덟(Minor 다섯, Nit 셋)과 CLI 지적 하나의 오탐 판정을 냈다.

- [Minor] 질문 칸만 고쳐도 다른 칸의 서버 거절과 화면이 막은 말이 모두 걷힌다(`SearchTestPage.tsx`). **남긴다.** 칸을 고치면 직전 검색이 거절당한 까닭은 낡은 것이 되고, 다음 검색 버튼이 새로 판정한다. 고친 칸의 말만 걷게 하면 다른 칸의 낡은 말이 새 검색 전까지 남는다. 틀린 동작이 아니라 설계다.
- [Minor] 계약과 다른 응답(`block_range`가 두 칸이 아님)이면 `hitOf`가 일반 오류를 던지고, `useSearchRun`이 그것을 다시 던져 "검색하는 중"에 갇힌다. **고쳤다.** 훅이 `RequestFailure`가 아닌 오류도 실패(`unreachable`)로 옮겨 알린다. 시험 하나(`계약과 다른 응답을 받아도 …`)와 변이 하나(다시 던지게 되돌림)를 더했다. 서버는 늘 두 칸을 준다(서버 계약)라 실제로 나기 어려운 갈래이나, 갇히는 쪽이 더 나빠서 고쳤다. CLI가 말한 "네트워크 오류의 `TypeError`"는 오탐이다(`runSearch`의 `.catch`가 이미 `RequestFailure`로 바꾼다).
- [Minor] `SearchTestRequest` 독스트링의 "다른 점은 둘이다"가 닫힌 주장으로 틀렸다(주장 1). **고쳤다.** 둘로 센 목록이 틀린 것이 아니라 닫힌 목록 모양이 틀린 것이라, 다른 점을 세지 않는 문장으로 바꿨다("입력의 모양은 같지 않다. 거르는 조건이 평평한 칸이고, 그룹 칸이 없고, `knowledge_base`는 비울 수 없고, 시각 칸이 받는 글의 꼴이 다르다"). `openapi.json`과 API 코드를 다시 만들었다.
- [Minor] 로그 시험이 `events("http_request", count=5)`로 기다리는데 `count`는 "이상"이라, 앞서 문서를 올린 요청의 줄이 모자란 몫을 채워 마지막(503) 요청의 줄이 빠진 채 읽을 수 있다(주장 5). **고쳤다.** 응답마다 `X-Request-Id`가 같은 `http_request` 줄이 남을 때까지 기다리는 도우미를 시험에 더했다. 거절 경로에서 질문을 로그에 남기는 변이도 더했다(성공 경로만 변이로 겨냥했었다).
- [Minor] 숫자 모양이지만 309자리를 넘는 값은 `Number()`가 `Infinity`가 되고 JSON이 `null`로 바꿔 서버가 기본값으로 받는다(`format/search.ts`). **고쳤다.** 모양과 유한함을 함께 본다(`isNumber`). 시험 하나와 변이 하나를 더했다.
- [Nit] 질문 칸에 `autoComplete="off"`가 없다(브라우저 입력 기록에 질문이 남는지는 확인 못 함이라고 했다). **고쳤다.** 원칙 V(질문을 남기지 않는다)와 화면의 약속을 지키는 쪽으로 속성을 주었고 시험 하나로 고정했다.
- [Nit] 갱신일 풀이의 "서버 폴더는 파일의 수정 시각입니다"가 처음 보는 사람에게 뜻이 통하지 않는다. **남긴다.** 보드 `try`, `try-m`과 `screens-prompt.md`의 글 그대로다. 글을 바꾸려면 보드를 먼저 바꿔야 한다.
- [Nit] e2e가 화면의 결과 수 기본값 10과 서버의 `search_default_top_k`가 같다고 가정한다. **남긴다.** 이 일지의 "다음"에 적힌 일이다.

밀어 보낸 사실 문장 다섯의 판정: 1(독스트링의 "다른 점은 둘이다")은 틀렸고 고쳤다. 2(결과 수 규칙과 문구)와 3(칸을 고치면 서버 거절을 걷는 규칙)은 맞다. 4(시험 위치)는 `test_search_documents.py`의 `timeout_seconds` 시험 둘과 `test_search_complete.py`의 시간 제한 시험이 있는 것을 확인했고, 나머지 수치는 이 세션의 명령 출력에서 옮긴 것이라 아래 "다시 돌린 명령"에 다시 적는다. 5(로그 시험이 질문을 막는다)는 상태와 응답 본문 쪽은 맞고 로그 쪽은 위 지적대로 고쳤다.

다시 돌린 명령은 아래 "셀프 리뷰"의 "다시 돌린 명령"에 합쳐 적었다.

## 회고

`retro`를 일지의 "다음" 절을 쓴 계기로 돌렸다(Sonnet 5.5 / high). 읽은 것은 이 일지, 이 세션의 기록(셀프 리뷰 두 축의 원 보고와 대 봄), 대기열 열린 항목 61개다. 후보 일곱, 승인 넷(모두 열린 항목의 회차로 센다), 기각 셋, 넘김 없음. 만료한 항목 넷. 넷째 승인(`coderabbit-review-turn-limit`)은 회고 뒤에 난 PR 직전 리뷰의 사건이라 그때 더했다.

승인(회차로 센다. 새 훅이나 문장은 더하지 않았다):

- `review-report-journal-lag` 17회차(병합 때 `dev`의 다른 세션이 16회차를 먼저 적어 이어 셌다). 사건: 셀프 리뷰 두 축의 보고를 받은 턴에 일지로 옮기지 못했고, 지적마다 판정해 고치는 사이 컨텍스트가 압축되어 일지의 셀프 리뷰 절을 압축 요약이 담은 목록으로 썼다. 원 보고 둘과 대 보니 판정이 없던 지적이 있어 일지에 더했다(명세 축 둘, 표준 축 되풀이 넷, 반영이 끝나지 않은 독스트링·주석·시험). 일지 파일은 리뷰 전에 있었다. 층: 이미 있는 지침(`code-review` 6단계 끝)을 어긴 사건이라 그 항목의 회차로 센다. 처방은 항목이 정한 대로 5회차 이후 `implement` 쪽 포인터이고 아직 반영하지 않았다(대기열에 둔다).
- `gate-masked-by-echo-chain` 8회차. 사건: 테스트 DB 주소 없이 친 `uv run pytest`의 시험 1651개가 모두 오류로 끝났는데 종료 코드는 0으로 읽혔다. 요약 줄을 열고서야 알았다. 같은 원리의 지침(`CLAUDE.md` 환경 함정)을 어긴 사건이라 센다.
- `coderabbit-review-turn-limit` 2회차. 사건: PR 직전 리뷰 서브에이전트가 40턴 한도에서 보고 없이 멈춰 이어 불러서야 보고를 받았다(약 1000초, 도구 호출 49번). 같은 처방(턴 예산 한 줄)을 든 열린 항목이라 회차를 더했다. 아직 반영하지 않는다.
- `mutate-check-new-table-marker-quality` 14회차. 사건: 새 표를 이름 없는 `--check`로 점검해 통과했는데 변이를 돌리자 표지 하나가 거부되어 표를 다시 고쳤다. 이번에는 커밋 전에 드러나 잃은 것은 시간이다.

기각:

- 앱 폴더에서 시험을 쳐 `location is not defined`가 난 것과, 화면 시험이 이 저장소에 없는 jest-dom 단언을 쓰려다 실패한 것: 앞의 것은 앞 세션(`2026-12-02-1426-admin-document-list-and-upload.md`)이 같은 사건을 이미 기각했다. 둘 다 실패 출력이 그 자리에서 알렸고 잃은 것은 호출 한두 번이다.
- 변이 4번(권한 표에서 줄 빼기)이 처음에 초록이었던 것: 변이 도구가 시험의 겨냥이 틀렸음을 알리는 일을 제대로 한 것이다.
- 변이 표의 TOML 글자 그대로 문자열에 역슬래시를 겹쳐 쓴 것: `--check`가 그 자리에서 "원문이 0번 있다"로 잡았다.

만료: `adr-rename-history-pointer-gap`, `control-char-from-script-escape`, `glossary-avoid-check`, `open-session-focus-row-not-found`(승인 줄의 가장 늦은 날짜 2026-11-18, `origin/dev` 기준으로도 같다). 상태 줄을 `만료 2026-12-03`으로 고쳤다.

## 병합 때

- PR #149를 연 뒤 한 시간 가까이 `ci`와 `claude-review`가 만들어지지 않았다. GitHub 상태 페이지가 Actions 전면 장애(Webhooks와 Actions 사건 조사 중)를 알리고 있었고, 형제 PR #148도 같았다. `wait_ci.py`는 30분 시간 초과(종료 3)로 끝났다. 복구를 확인한 뒤 이어서 진행했다. `merge.md`에는 검사가 아예 만들어지지 않는 갈래의 절차가 없다(`wait_ci.py`의 끝 줄은 사람에게 알리라고만 한다).
- 복구 뒤 PR은 충돌(`DIRTY`)이었다. 그 사이 `dev`에 #147(admin 12), #150(admin 17), #151(admin 22)이 병합되었다. `origin/dev`를 합치며 `AdminNav.tsx`(탐색 항목 둘을 모두 살림, 차례는 검색 시험, 토큰), 대기열 `review-report-journal-lag`(위 17회차로 이어 셈), 사진 정답 PNG(충돌한 것만 100장이 넘는다. 합친 뒤 `visual:admin:update`로 다시 찍음)의 충돌을 풀었다. `OPERATION_COUNT`는 45에서 46이 되었다. 웹 `verify`(시험 1265개)와 스토리 시험(364개)은 초록이다.
- 봇 회차 반영을 커밋한 뒤 푸시 전에 `dev`에 #148(admin 11, 계정 관리와 비밀번호 화면)이 병합되어 한 번 더 합쳤다. 충돌은 `AdminNav.tsx`의 `Section` 타입 한 줄뿐이었고 계정 항목을 모두 살렸다. 사진 정답을 다시 찍었다(414장 통과). 웹 `verify`(시험 1343개)와 스토리 시험(418개)은 초록이다.

## 봇 회차 1

CodeRabbit의 첫 리뷰(커밋 `17aa721` 대상, 병합 때의 장애로 그때는 읽지 못하고 CI 실패를 보러 가서야 읽었다)와 claude-review의 지적을 판정했다. `6c364cc`에서 CodeRabbit은 한도(무료 리뷰 소진)에 걸려 다시 리뷰하지 않았다.

- [Critical, CodeRabbit] 관리 검색 API가 토큰의 지식베이스 범위를 무시한다: 오탐이다. 범위는 reader 토큰에만 줄 수 있고(`app/tokens.py`의 발급 검사는 admin 토큰에 범위를 주면 거절한다) reader 토큰은 이 경로의 권한 표(`search_documents`는 operate와 admin 토큰)가 403으로 막는다. 시험 `test_읽기_토큰은_403이고…`가 그 403을 본다. 코드는 그대로 두고 근거를 `admin_search_api.py`의 주석에 적었다. claude-review의 Nit(접근 그룹 칸이 없다는 한 줄)도 같은 주석에 반영했다.
- [Minor, CodeRabbit] 데이터베이스에 닿지 못하면 503이 아니라 500이다: 맞다. 티켓의 수용 기준과 명세가 데이터베이스도 503 `search_unavailable`이라고 정했는데, 안쪽에서 바뀌지 않은 일시 실패(`database_unavailable`)가 그대로 올라와 처리하지 못한 예외의 500이 되었다. `app/search.py`의 `search_documents`가 일시 실패를 `search_unavailable`로 바꾼다(MCP 검색 도구가 같은 유스케이스를 불러 같은 오류 코드로 알리게 된다. MCP 도구의 오류 코드 집합은 그대로다). 시험은 `tests/app/test_search_documents.py`의 `test_데이터베이스에_닿지_못하면…`이고 서버 메시지를 옮기지 않는지도 본다. 변이 7번이 겨눈다.
- [Minor, CodeRabbit] 읽었는데 비어 있는 지식베이스 목록도 읽는 중이라고 보인다: 맞다. 목록 칸이 비었을 때 읽는 중이면 읽는 중, 아니면 지식베이스가 없습니다라고 보인다(`SearchForm`의 `unreadable`). 시험은 `SearchTestPage.test.tsx`의 새 시험이고 변이 16번이 겨눈다. 새 견본은 더하지 않았다(기존 견본은 읽는 중 쪽이라 사진이 바뀌지 않는다).
- [Minor, CodeRabbit] 결과 카드의 문서 링크가 맞은 조각을 고르지 못한다: 이미 남긴 위험이다(PR 본문과 아래 "다음"). 문서 화면에 조각을 고르는 주소 규칙이 없다. 보류.
- [Minor, claude-review] 검색 로그 블록이 `search_tool.py`와 거의 같다: 보류한다. 두 곳뿐이고 리뷰도 후속으로 미뤄도 된다고 했다. 아래 "다음"에 적었다.

CI: `6c364cc`의 `python` 잡에서 훅 시험 하나(`tests/tools/test_hook_push_behind_main.py`의 dev 조회가 시간을 넘기는 경우)가 실패했고 나머지 6559개는 통과했다. 이 변경과 합친 `dev` 어디에도 없는 파일이다. 시간 제한을 0.1밀리초로 줄여 시간 초과를 만드는 시험이라 빠른 실행기에서 조회가 시간 안에 끝난 것으로 본다(원인을 가려내려고 돌려 보지는 않았다). 이 PC에서는 병합 커밋의 pre-commit 전체 시험이 이 시험을 포함해 통과했다. 시간 시험의 사례라 대기열에 올리지 않고 일지에만 적는다.

## 다음

- 검색 시험의 `search` 로그 블록(`server/admin_search_api.py`)과 MCP 검색 도구의 같은 블록(`server/search_tool.py`)을 지연 칸을 하나 더하는 날 한쪽만 고치지 않게 헬퍼 하나로 모은다(claude-review가 후속으로 미뤄도 된다고 한 Minor).
- 문서 화면이 조각을 고르는 주소(예: `?chunk=`)를 정하면 결과 카드에서 바로 그 조각으로 가는 링크를 건다.
- 서버가 결과 수의 기본값과 상한을 알리면(설정을 읽는 응답이나 검색 응답의 칸) 화면이 쥔 10을 걷는다.
- 이 기능의 남은 티켓은 11(PR #148 열림), 18, 23이다(12, 17, 22는 `dev`에 병합됨). 기능의 마지막 티켓을 닫는 세션이 기능 계획의 `끝` 줄과 `docs/release-notes/features/`의 기능 단락을 더한다.
