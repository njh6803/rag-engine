# admin 18: 원본 탭과 PDF 뷰어 · 2026-12-03

`next-session`이 낸 지시문으로 연 세션의 기록이다(Sonnet 5.5 / high). 시작 프롬프트는 `/implement .scratch/admin/issues/18-original-tab-and-pdf-viewer.md`이고, 브랜치는 `feature/18-original-tab-and-pdf-viewer`, 작업은 같은 이름의 워크트리다. 범위는 PR과 병합까지다. 형제 티켓 17과 22가 같은 문서 화면, Problem Details 코드 집합, `openapi.json`, admin 이미지를 만진다.

## 한 것

- 서버: `GET /api/v1/admin/documents/{document_id}/original`(`app/original.py`, `server/original_headers.py`, `server/admin_document_api.py`). 쿠키 요청만 받고 권한 표에 관리 토큰 403 줄을 더했다. 밀어 넣은 원천은 보관한 사본을, 가져오는 원천은 커넥터로 읽은 파일을 내용 해시와 대서 같을 때만 낸다(409 `original_changed`, `original_unavailable`, `source_deleted`, 503 `source_unreadable`). 응답 머리는 명세대로이고 부분 요청은 받지 않는다. Problem Details 코드 둘을 더했고 `openapi.json`과 화면의 API 코드를 다시 만들었다.
- 뷰어: pdf.js 6.5.438을 `web/tools/fetch-pdfjs.ts`가 sha256을 고정해 받아 `public/pdfjs/`에 풀고(커밋하지 않는다), `viewer.html`에 가드 스크립트(`web/apps/admin/pdfjs/guard.js`)를 끼운다. 가드는 `enableScripting`을 끄고, `file=`이 원본 경로가 아니면 읽기를 멈춘다. 뷰어 파일의 응답에는 `next.config.ts`의 `VIEWER_POLICY`가 붙는다. 개발 환경(`fetch:pdfjs`)과 `deploy/images/admin.Dockerfile`의 짓기 단계가 같은 스크립트로 받는다.
- 화면: 문서 화면에 "원본" 탭(`OriginalPanel`). PDF는 `<iframe>` 뷰어, 그 밖은 "이 형식은 화면에서 볼 수 없습니다"와 내려받기, 409와 503은 그려 둔 알림. 임시 삭제한 가져온 문서에는 탭이 없다. 조각을 고르면 `#page=N&pick=<번호>`로 쪽이 넘어간다.
- 헌법: `tech.md`에 "PDF 뷰어" 줄, 헌법 버전을 2.0.6으로(사용자가 초안대로 고치라고 했다. 2.0.5는 형제 브랜치 admin 22가 가져가 병합돼, 병합 전에 대기 문장을 지웠다).
- 시험: 서버 HTTP 시험(`tests/server/test_admin_document_original.py`), 가드 시험(`guard.test.ts`), 내려받기 스크립트 시험(`fetch-pdfjs.test.ts`), 화면 시험(`DocumentPage.test.tsx`), 견본과 정답 사진, 브라우저 e2e 장면 다섯(`original.e2e.ts`). 시험 파일 `tests/fixtures/three_articles.pdf`와 그것을 만드는 코드(`tests/support/three_articles.py`), 둘이 같은지 보는 시험.

## 알게 된 것

- pdf.js의 `validateFileURL`은 다른 출처만 막는다. 같은 출처의 `/api/v1/auth/me` 같은 경로는 `file=`으로 그대로 읽는다. 그래서 pdf.js 설정만으로는 두 번째 조건이 서지 않아 `viewer.html`에 가드를 끼웠다(티켓 Comments에 적었다).
- pdf.js의 `parseQueryString`은 키를 소문자로 접고 같은 키는 마지막 값을 쓴다. 가드가 `file`을 그대로 세었더니 `?file=<원본>&FILE=<다른 경로>`를 못 막았다(셀프 리뷰의 Major).
- 가드가 `window.stop()`으로 읽기를 멈추면 `page.goto`의 load 대기가 끝나지 않는다. 장면 4는 `waitUntil: "commit"`과 고정 대기를 쓴다.
- 뷰어는 쪽 수를 "/ ⁨3⁩"처럼 방향 문자(U+2068, U+2069)를 끼워 낸다. e2e의 쪽 수 정규식이 이를 받는다.
- 파서가 PDF에서 제목을 알아보지 못해 문단만 낸다. 조각이 쪽마다 서려면 쪽 하나가 조각 한도(512 토큰)의 대부분을 채워야 하고, 처음 만든 짧은 시험 파일은 조각이 하나로 합쳐졌다.
- 디자인 판정기는 토큰에 없는 클래스(`min-h-70`)를 견본에서 거부한다. `px-6 py-8`로 바꿨다.

## 셀프 리뷰(`/code-review`)

범위: base `9022585`(`origin/dev`와 같다), 수정 파일 약 25개(정답 사진 PNG 별도), 커밋 0개, 미추적 소스 15개. 표준 축(Sonnet / high)과 명세 축을 병렬로 돌렸다.

### 지적과 판정

**고친 것.**

- [Major, 보안] 가드가 `?file=<원본>&FILE=<다른 경로>`를 막지 못한다. 시험 넷(하이픈 36개, `&FILE=` 둘째 키, `&fIlE=`, `FILE=` 하나만)을 먼저 더해 빨강 넷을 보고, 키를 소문자로 접어 `file`을 세고 UUID 꼴을 8-4-4-4-12로 좁혀 초록으로 만들었다. 장면 4에도 이 주소를 더했다.
- [Major] `VIEWER_POLICY` 주석이 정책이 "최소"인 것처럼 적혀 있었다. 지시어를 하나씩 빼 보며 가른 적이 없어서 "뷰어 `<meta>` 정책에서 좁혔고 하나씩 빼 보지는 않았다"로 고쳤고 티켓 Comments도 같게 맞췄다.
- [Minor] `Original`의 `is_pdf` 불리언 칸을 `mime`으로 바꿨다(CODING_STANDARDS의 불리언 플래그 규칙). `Content-Type`은 `original_headers`가 고른다.
- [Minor] 문구와 주석: 다섯 모양을 여섯으로, `fetch-pdfjs.ts` 경로, `Unreadable`의 안내("다른 탭에 갔다가 이 탭을 다시 여세요"), 문서 머리와 탭 견본 주석.
- [명세 축] 서버 시험 셋을 더했다: 링크로 바꾼 파일의 409 `original_changed`, `Range`를 보내도 전체를 내는 것, 원천 폴더가 통째로 사라진 503. 셋 모두 기존 동작을 고정하는 시험이라 먼저 빨강을 보이지 않았다.
- 시험 파일 생성기를 `tests/support/three_articles.py`로 커밋하고 커밋한 PDF와 바이트까지 같은지 보는 시험을 더했다. 두 번 돌려 `cmp`로 같은 것을 확인했다. e2e 머리 주석의 "8할쯤"은 잰 적 없는 수치라 뺐다.
- 티켓 Comments의 "열한 건", 장면 3의 쪽 수("/ 1"), 시험하지 않은 갈래, 명세와 다른 점을 고쳤다.

**남긴 것과 이유.**

- 서버 갈래 셋(`len(data) > max_bytes`의 `original_changed`, 밀어 넣은 문서의 `blob_path` 없음의 `original_unavailable`, 커넥터 없음의 `source_unreadable`)은 HTTP 시험에서 상태를 만들 길을 찾지 못했고 메모리 UoW 대역이 없어 시험이 없다. 티켓 Comments에 적었다.
- 문서 머리의 내려받기 단추. 보드에는 있으나 이 티켓의 수용 기준에 없고 원본 내려받기는 원본 탭이 낸다. 머리의 단추는 이 화면의 뒤 티켓의 몫이다.
- 티켓 16이 미룬 `doc-skipped` 문구 재검토, 20초라는 값을 직접 단언하는 시험 없음, `len>max_bytes` 갈래의 명세 없음은 해가 작아 남긴다.
- 원본을 서버가 두 번 읽는 비용(`probeOriginal`과 뷰어). 티켓 Comments에 적었고 시간은 재지 않았다.

## PR 직전 리뷰(`coderabbit-review`, CodeRabbit CLI 0.7.5가 끝까지 돎)

변경 파일 112개를 한 번에 돌렸고(사진 64장 포함) `Seat: not assigned`(Plan: Free)에서도 끝까지 돌았다. CLI의 지적은 셋이고(유효 하나, 오탐 둘), 에이전트가 직접 읽어 더한 Minor가 다섯이다. Critical과 Major는 없다. 밀 주장 여섯 가운데 다섯은 코드로 맞다고 확인했고, 여섯째(시험하지 않은 갈래 셋 중 `blob_path` 없음과 커넥터 없음을 만들 길이 정말 없는지)는 확인하지 못했다고 했다. 이 변경이 쓴 "만들 길을 찾지 못했다"는 확인한 문장이 아니라 찾지 못했다는 문장이다.

1. [Minor, 고쳤다] `original.test.tsx`의 끊기 시험이 `.catch((e) => e)`로 오류를 값으로 바꾼 뒤 `RequestFailure`가 아니라는 것만 봐서, `probeOriginal`이 던지지 않고 끝나도 통과했다. 정상 종료를 따로 구분하고 오류 이름이 `AbortError`인지 보게 했다. 시험은 초록이고, 고치기 전에 빨강을 보이지 않았다(기존 동작을 고정하는 시험).
2. [Minor, 남긴다] 원본 탭이 서버에서 원본을 두 번 읽는다(`probeOriginal`과 뷰어). 훅 주석과 티켓 Comments에 적은 의도된 비용이다. 서버에 검증 결과를 잠깐 기억해 두는 방법이나 PDF의 `probeOriginal`을 없애는 방법이 있으나, 크기와 지연을 재지 않고 설계를 바꾸지 않는다. 큰 파일을 가져오는 설치에서 문제가 되면 그때 정한다.
3. [Minor, 남긴다] `probeOriginal`과 뷰어 읽기 사이에 파일이 바뀌면 뷰어가 409의 JSON을 받아 pdf.js의 오류가 뜬다. 시간 틈이 좁다. 다음 동기화가 반영하기 전까지의 한 번이다.
4. [Minor, 남긴다] 원본 읽기에 동시 요청 수 제한이 없다. 요청마다 파일 크기(기본 상한 100MB)만큼 메모리를 올린다. 쿠키로 로그인한 운영자만 부를 수 있고 DB 연결은 읽기 전에 닫는다.
5. [Minor, 남긴다] 파일 이름에서 제어 문자(Cc)만 뺀다. 방향 덮어쓰기(U+202E) 같은 서식 문자(Cf)는 `filename*=`에 퍼센트 인코딩되어 나간다. 명세가 정한 것이 제어 문자라서 명세를 넘지 않았고, 머리를 깨는 길(따옴표, 역빗금, `;`, CR/LF, `%00`)은 막혀 있다고 에이전트가 직접 쳐서 확인했다. 필요하면 명세와 함께 넓힌다.
6. [Minor, 남긴다] `.installed` 표지가 버전, zip sha256, 가드 sha256만 담아, 패치 로직이 바뀌어도 표지가 같으면 옛 패치가 남는다. 바뀌는 곳은 이 파일 하나이고 개발 PC에서는 풀린 폴더를 지우면 되며 이미지는 매번 새로 푼다.
7. [오탐] `app/original.py`의 `_fetch`에 상한이 없다는 지적. 서버 폴더 커넥터가 `read_file(..., self._limit_bytes)`로 상한을 쓰고 넘으면 `too_large`가 `original_changed`로 간다.
8. [오탐] `fetch-pdfjs.ts`의 같은 대상 동시 설치 잠금. e2e 준비, Dockerfile, 개발 PC가 순차로 한 번씩 부르고 동시에 부르는 길을 찾지 못했다.

## 두 번째 `origin/dev` 합치기(admin 14)

리뷰 반영을 푸시하려는데 `origin/dev`에 admin 14(`a01ea37`, 검색 시험)가 새로 병합돼 있어 한 번 더 합쳤다. 충돌은 `openapi.json`, `generated/openapi.ts`, 사진 넷(`organisms-parsedcontentpanel--in-frame-*`)이었다. 앞 합치기와 같게 생성 파일은 dev의 것으로 되돌려 다시 만들었다. 탐색에 줄이 늘어 dev가 사진 약 150장을 새로 냈고, 이 브랜치가 고친 `in-frame` 사진 넷은 양쪽이 바꿔 이진 충돌이어서 dev의 것을 받은 뒤 `visual:admin:update -g parsedcontentpanel`로 합친 화면에서 다시 찍었다.

- 또 같은 자리: `OPERATION_COUNT`를 양쪽이 46으로 바꿔 자동 병합이 지나갔고 합치면 47이다. 고쳤다. 이 값은 형제가 경로를 더할 때마다 이 모양으로 어긋난다.
- 합친 뒤 다시 돌린 것: `ruff check`, `pyright` 초록. 겹친 서버 시험(`test_errors`, `test_openapi_contract`, `test_permission_table`, `test_admin_document_original`, `test_admin_search`, `test_search_documents`, `test_plan_status`) 초록. `pnpm -C web verify` 초록(시험 파일 49개, 1411건). 사진 비교 432건 통과(12.6분). e2e 14건 모두 통과(앞 합치기에서 한 번 실패한 `documents.e2e.ts`도 이번에는 통과했다).

## 검사

리뷰 반영을 끝낸 뒤 다시 돌렸다.

- 서버: `ruff check`, `ruff format --check`(고친 파일 하나를 `ruff format`으로 맞춘 뒤), `pyright`, `lint-imports` 초록. 전체 `pytest`(테스트 PostgreSQL, `RAG_TEST_DATABASE_URL`을 `postgresql://rag_test:rag_test@127.0.0.1:55432/rag_test`로 줬다)는 6536건이 통과했고 경고 하나는 JWT 키 길이 경고(`test_login_token_codec.py`, 이 변경과 무관)다. 처음에는 환경 변수 없이 돌려 시험 설정 단계에서 막혔다.
- 웹: `pnpm -C web verify` 초록(시험 파일 41개, 1254건). 처음 돌렸을 때 Prettier가 `guard.test.ts` 서식을 지적해 `prettier --write`로 고친 뒤 다시 돌렸다.
- 사진 비교: `pnpm -C web visual:admin:update`로 전체를 새로 내고 360건이 통과했다(16분). 바뀐 기존 사진은 `ParsedContentPanel` 견본 28장(탭 줄이 늘었다)이고 새 사진은 `OriginalPanel` 28장과 `ParsedContentPanel`의 두 견본(원본 탭을 고른 모양과 원본 없는 모양) 8장이다.
- 브라우저 e2e: `pnpm -C web run e2e original` 11건 초록(원본 장면 다섯과 폴더명에 걸려 같이 도는 여섯).
- 이미지: `docker buildx bake`로 지은 admin 이미지를 손으로 열어 뷰어 파일과 가드의 sha256, 응답 머리와 실행 사용자(10001)를 보았다(티켓 Comments). 이 반영 뒤에는 이미지를 다시 짓지 않았다. 뒤의 변경은 가드 파일과 `viewer.html` 끼움 규칙이 아니라 가드의 판정식이고, e2e가 `fetch:pdfjs`로 가드를 다시 풀어 시험한다.
- 변이 확인: 가드를 빈 파일로 바꾸면 장면 3과 4가 빨강이 되고 알림 창이 실제로 뜬다. 가드를 되돌린 뒤 `cmp`로 원본과 같은 것을 확인했다.
- 커밋 `58b8dd0`: pre-commit이 전체를 다시 돌고 통과해 커밋이 만들어졌다.

## 병합 전 `origin/dev` 합치기

병합 직전 `origin/dev`에 형제 셋(admin 11 `96c09e9`, 22 `de82181`, 17 `3822c1e`)이 병합돼 있어 이 브랜치에 합쳤다. 충돌은 아홉 파일이었다.

- `errors.py`, `test_errors.py`, `permissions.py`, `admin_document_api.py`, `messages.ts`, `contract.test-d.ts`: 서로 다른 항목을 같은 자리에 더한 충돌이라 둘 다 살렸다. `PROBLEM_ERROR_CODES`는 서른여덟(dev의 서른여섯에 이 변경의 `original_changed`, `original_unavailable`)이고 주석과 시험 이름의 수를 맞췄다. `DocumentHeader.tsx`는 dev의 "다시 수집" 단추를 받고 머리 주석에 원본 내려받기는 원본 탭이 낸다고만 남겼다.
- `openapi.json`, `generated/openapi.ts`: dev의 것으로 되돌린 뒤 `export_openapi.py`와 `generate:api-client`로 다시 만들었다.
- `docs/constitution/README.md`: 버전은 2.0.6 그대로이고, 2.0.5를 admin 22가 이미 가져가서 "2.0.5는 형제 브랜치 admin 22가 가져간다" 문장을 지웠다(그 파일이 정한 규칙).
- 합친 뒤 다시 돌린 것: `ruff check`, `ruff format --check`, `pyright` 초록. 겹친 서버 시험(`test_errors`, `test_openapi_contract`, `test_permission_table`, `test_admin_document_original`, 다시 수집의 두 시험, `test_plan_status`)이 초록. `pnpm -C web verify` 초록. 사진 비교 416건 통과(12.6분, 사진을 새로 내지 않았다). e2e 전체는 12건 중 11건이 통과했고 `documents.e2e.ts`의 "표본 PDF를 올리면 목록에 대기나 수집 중으로 나타나고 성공으로 바뀐다"가 처음에 5초 안에 "대기"나 "수집 중"을 보지 못해 실패했다. 그 시험만 다시 돌리니 통과했다. 이 변경은 문서 목록을 건드리지 않았고, 수집이 빨리 끝나면 중간 상태를 놓치는 간헐 실패로 보이나 원인을 재 보지는 않았다(전체 서버 시험은 합치기 전 상태에서 돌았고, 합친 뒤에는 겹친 파일의 시험만 돌렸다).
- 충돌 없이 합쳐졌지만 틀린 값이 하나 있었다. `tests/server/test_openapi_contract.py`의 `OPERATION_COUNT`를 양쪽이 같은 값 45로 바꿔 자동 병합이 지나갔고, 합치면 46이다. 시험 파일을 돌려 보기 전에 두 쪽의 값을 대 보고 46으로 고쳤다.

## PR

PR #152를 열었다. 변경 파일이 CodeRabbit 한도(100개)를 넘어 `@coderabbitai review`는 남기지 않았다(CodeRabbit은 "수동 요청이 필요하다"며 건너뜀). 머리 `d88f8bc`의 검사는 모두 초록이었고 claude-review도 지적이 없었다. 병합은 이 일지를 싣는 커밋의 검사가 끝난 뒤 한다.

## 회고

후보 7개를 냈다. 판정은 승인 2, 기각 5, 넘김 0이다. 넘긴 것이 없어 사용자에게 묻지 않았다. 승인 둘은 같은 일을 다룬 열린 항목이 있어(`queue_open_rows.py --search`로 찾았다) 새 항목 없이 회차만 더했다. 만료할 항목은 없었다(`--ref origin/dev`로 한 번 더 돌려도 같다).

1. **구현 뒤에 시험의 틈을 메웠고 처음부터 초록이었다: 승인(`surface-tests-after-implementation`, 9회차).** 사건은 이 세션에서 났다. 셀프 리뷰 명세 축이 낸 서버 시험 틈 셋과 PR 직전 리뷰가 낸 끊기 시험의 틈을 시험으로 메웠고, 기존 동작을 고정하는 시험이라 먼저 빨강을 보이지 않았다(위 반영 절이 스스로 적었다). 층은 지침이고 더하는 것이라 대기열에 두며, 이미 5회차를 넘어 chore 계기다.
2. **손으로 친 전체 `pytest`가 병렬 없이 돌아 1시간 19분이 걸렸다: 승인(`manual-full-pytest-sequential`, 4회차).** 사건은 이 세션에서 났다. 커밋의 pre-commit이 같은 시험을 다시 돌았다. 그 80분은 같은 PC에서 사진 갱신과 웹 검사가 함께 돈 시간이라 순수한 비교는 아니다. 더하는 것이라 대기열에 둔다(다섯 번째에 반영).
3. **`OPERATION_COUNT`를 양쪽이 같은 값으로 바꿔 자동 병합이 지나갔다(두 번): 기각.** 시험(`test_openapi_contract.py`)이 그 값이 틀리면 실패한다. 이 세션은 시험을 돌리기 전에 두 쪽의 값을 대 보고 고쳤지만, 놓쳤어도 커밋 전 검사가 빨갛다. 이미 있는 검사가 잡는 것이다.
4. **잰 적 없는 수치("8할쯤"), 틀린 사실("열한 건"의 범위, 장면 3의 쪽 수)을 근거처럼 적었다: 기각.** 셀프 리뷰의 표준 축과 명세 축이 `code-review`의 주장 검증 목록(근거의 종류)으로 잡았다. 리뷰가 잡도록 둔 기준을 어겨 리뷰가 잡은 사건이라 회차로 세지 않는다.
5. **훅의 거부(복합 git 명령, `.env`에 닿는 glob, 뒤처진 브랜치 푸시)와 `RAG_TEST_DATABASE_URL` 없는 서버 시험의 오류: 기각.** 훅과 시험의 오류 문구가 그 자리에서 막거나 알렸다. 환경 변수는 `CLAUDE.md`에 적혀 있다.
6. **`documents.e2e.ts`의 시간 안에 못 본 단언이 한 번 실패하고 다시 돌려 통과했다: 기각.** 사용자가 닫은 채 두기로 한 부하 시간 시험 종류의 새 사례라 이 일지에만 적는다(위 합치기 절).
7. **`origin/dev`가 두 번 앞서 사진 전체 비교(12분)와 e2e를 두 번 다시 돌렸다: 기각.** 나란히 도는 티켓에서 생기는 비용이고 잘못된 일이 아니다. 사건이 없다.

## 다음

- 막힌 것이 없는 티켓은 23(인수 장면)이다. 11, 12, 14, 17, 18, 22가 모두 병합됐다.
- 원본을 서버가 두 번 읽는 비용(원본 탭의 확인 요청과 뷰어의 읽기)은 재 보지 않았다. 큰 파일을 가져오는 설치에서 문제가 되면 서버가 확인 결과를 잠깐 기억하거나 첫 읽기의 본문을 뷰어에 넘기는 방법을 따진다.
- 서버 시험이 없는 갈래 셋(읽은 크기가 상한보다 큼, 밀어 넣은 문서의 `blob_path` 없음, 커넥터 없는 원천)은 데이터베이스 없이 쓰는 메모리 UoW 대역이 생기면 유스케이스(`app/original.py`)를 따로 불러 시험한다.
- 문서 머리(`DocumentHeader`)의 원본 내려받기 단추는 만들지 않았다. 보드(`doc-view`)에는 있고 원본 탭이 같은 내려받기를 낸다.
- 형제가 경로를 더할 때마다 `tests/server/test_openapi_contract.py`의 `OPERATION_COUNT`가 양쪽이 같은 값으로 바뀌어 자동 병합을 지나간다. 이 세션에서 두 번 틀렸다(46, 47). 병합 전 `origin/dev`를 합칠 때 그 값을 `grep -c operation_id`처럼 세어 맞대 본다.
- `documents.e2e.ts`의 "대기나 수집 중" 단언이 한 번 실패했다가 다시 돌려 통과했다. 이 PR과 상관없어 보이나 원인은 재 보지 않았다. 되풀이되면 그 시험의 5초 기다림을 따진다.
