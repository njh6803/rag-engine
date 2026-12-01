# admin 10: 화면의 틀과 로그인 화면 · 2026-12-02

`next-session`이 낸 지시문으로 연 세션의 기록이다(Sonnet 5.5 / high). 시작 프롬프트는 `/implement .scratch/admin/issues/10-app-shell-and-login-screen.md`이고, 브랜치는 `feature/10-app-shell-and-login-screen`, 작업은 같은 이름의 워크트리다. 티켓 06(계정 관리와 비밀번호 링크)과 나란히 열린 두 세션 가운데 둘째다.

## 한 것

- 서버 계약: `src/rag_engine/server/openapi_problems.py`의 `install_problem_contract`가 계약 문서를 고친다. 오류 응답의 미디어 타입은 모두 `application/problem+json`, 422는 `ValidationProblem`, FastAPI 기본 `HTTPValidationError`와 `ValidationError`는 계약에서 뺀다. `openapi.json`과 화면의 API 코드를 같은 커밋에서 다시 만들었고 `tests/server/test_openapi_contract.py`에 시험 넷을 더했다.
- 요청 층: `web/packages/api-client`에 `createAdminClient`(`openapi-fetch`)를 더하고, 앱의 `api/session/rule.ts`가 401 갱신 규칙을 한 곳에서 맡는다(한 번 갱신, 204면 처음 요청을 한 번 다시 보냄, 같은 탭의 갱신을 하나로 묶음, 갱신이 거절이면 `/login?next=…&notice=expired`). 로그인, 갱신, 첫 계정 확인, 링크로 비밀번호 정하기는 규칙을 지나지 않는다. `address.ts`는 `next`를 `new URL(next, origin)`으로 풀어 같은 출처만 받는다.
- 오류 문구: `api/failure/`에 `RequestFailure`와 계약의 오류 코드 쉰둘 모두의 사람 말(`messages.ts`), 모르는 코드는 서버가 준 제목과 글을 보인다. Problem Details가 아닌 응답은 "서버에 닿지 못했습니다. 잠시 뒤에 다시 하세요."다.
- 주기 읽기: `hooks/usePolledRead.ts`가 30초(도는 것이 있으면 5초)마다 읽고, 탭이 가려지면 멈췄다 다시 보이면 바로 한 번 읽는다. SWR은 읽기가 던지면 주기 읽기를 쉬므로, 읽기를 성공과 실패를 값으로 돌려주게 감쌌다.
- 화면: 틀(`AdminFrame`. 768px 이상은 옆 탐색 256px, 그보다 좁으면 위 막대 두 줄), 탐색(대시보드만), 계정 자리(`AccountMenu`, 로그아웃), 로그인 화면(알림 셋, 첫 계정 안내, https 아님 경고, 실패 문구 하나), 읽기 실패 알림. 화면은 서버 글을 글자로만 그린다.
- 시험: Vitest와 MSW로 요청 층 규칙, `next` 규칙, 로그인 화면 상태, 주기 읽기, 틀의 화면(합쳐 708개). Storybook 견본 28개와 사진 비교(밝은·어두운 모드, 폭 1280·320, 112장). 브라우저 첫 장면 둘(`web/apps/admin/e2e/`).
- CI: `visual` 잡과 `e2e` 잡을 더하고 `verify`가 모은다. `CLAUDE.md`의 훅·CI만 도는 게이트 줄에 두 잡을 더했다.
- 변이 표 `.scratch/admin/probes/web_session_mutations.toml`(21개).

## 알게 된 것

- 부품 패키지의 `"use client"` 문제는 이 티켓에서 생기지 않았다. 서버 쪽 파일은 `"use client"`를 단 화면 부품만 가져온다. `Button`, `Markdown`, `Switch`를 서버 쪽 파일에서 쓰는 화면이 생기는 티켓이 다시 본다.
- 접근 가능한 이름은 보이는 글자를 담아야 한다(axe `label-content-name-mismatch`). `aria-label`을 지우고 화면에서만 숨긴 글로 이름을 이었다. 그런데 jsdom은 CSS가 없어 글상자 사이의 공백이 이름에서 사라져(`열기,kim.dev시스템 관리자`) 단위 시험 셋이 빨개졌고 브라우저(e2e, 스토리)는 초록이었다. 공백 글자를 직접 넣어 두 환경의 이름을 맞췄다.
- 변이의 표지를 시험 이름으로 적으면 도구가 거른다(그 시험이 빨개지지 않아도 이름은 출력에 늘 실리기 때문). 표지를 비운 채 한 바퀴 돌려 출력 전체를 받고, 단언이 빨개질 때만 찍히는 문구(`expected 2 to be 1 …`)로 골랐다. 시각은 시간대에 따라 글자가 달라 날짜 앞부분만 썼다.
- Vitest 가짜 시계와 Testing Library `waitFor`를 함께 쓰면 60초 멈춘다. `act(advanceTimersByTimeAsync)`로 시간을 흘리고 바로 단언한다.

## 판단

- 요청 층은 한 군데의 중간 층(`openapi-fetch` 미들웨어)에 둔다. 화면마다 갱신을 다르게 쓰지 못하게 하려는 것이고, 갱신하고 다시 보내는 일이 SWR이 결과를 받기 전에 끝나 SWR은 401을 보지 못한다.
- 로그인한 적이 없는 탭이 "지금 누구인지"에서 쫓겨날 때는 알림 없이 `next`만 달아 보낸다. 로그인하지 않고 주소를 연 사람에게 "로그인이 끝났습니다"를 알릴 일이 아니다.
- 부품 패키지는 고치지 않았다. `COPIED_FROM.md`는 그대로다.

## 검사

- 손으로 친 것: `uv run ruff check .`, `uv run ruff format --check .`, `pnpm -C web verify`(713개), `pnpm -C web run test:storybook`(18개 파일, 62개), `pnpm -C web run visual:admin`(58개), `pnpm -C web e2e`(2개)가 초록이다.
- 훅과 CI만 도는 게이트: `uv run python tools/run_checks.py`가 종료 코드 0이다(pytest, pyright, lint-imports, 지침 검사 포함).
- 첫 커밋 시도에서 pre-commit의 pytest가 2개 실패했다(`test_admin_document_overall_status.py`, `test_tool_errors.py`가 서버 응답을 5초 안에 못 받은 `ReadTimeout`). 훅이 웹 검사(219초)와 pytest를 함께 돌려 부하가 걸린 때였다. 두 파일은 테스트 DB를 띄우고 단독으로 돌리면 통과했고, 같은 시험이 앞서 검사 러너(`run_checks.py`)에서도 통과했다. 이 변경이 닿지 않은 시험이라 고치지 않고 훅을 다시 돌렸다. 되풀이되면 부하에 약한 시험으로 따로 본다.
- PR을 연 뒤 `origin/dev`에 06(#139)이 병합돼 합쳤다. 글자 충돌은 없었지만 계약 파일을 다시 내보내자 06이 더한 경로의 오류 응답이 `problem+json`과 `ValidationProblem`으로 바뀌었고(이 PR의 `install_problem_contract`가 새 경로에도 적용된 것이다), 화면의 API 코드도 같이 다시 만들었다. 06이 더한 오류 코드 여섯(`account_not_found`, `account_already_exists`, `account_protected`, `account_disabled`, `account_locked`, `link_unusable`)에는 화면 문구가 없어 `messages.test.ts`가 빨갛게 잡았고, `messages.ts`에 문구를 더했다(`link_unusable`은 명세의 "이 링크는 더 쓸 수 없습니다"). 합친 뒤 `pnpm -C web verify`가 초록이다.
- 변이(`.scratch/admin/probes/web_session_mutations.toml`): 리뷰 반영 뒤 최종 코드로 스물일곱 가운데 스물일곱이 기대대로 빨강이다(요청 층 13, 돌아갈 곳 5, 주기 읽기 7, 로그인 화면 1, 서버 계약 1).
- 이 PC는 윈도라서 CI 리눅스 러너에서 `visual`과 `e2e` 잡이 서는 것은 PR에서 처음 본다. `visual` 잡의 `timeout-minutes`는 20분이다.

## 낡은 문장

- `docs/constitution/tech.md:22`의 "웹 검사" 칸이 Storybook과 Playwright를 "아직 돌지 않는다(…admin 10이 연다)"고 적고 있다. 이 PR이 열었으므로 낡았다. 헌법 문서라 승인 뒤에 고친다(CLAUDE.md 지도표). 이 PR은 고치지 않았다.
- `.claude/skills/next-session/merge.md:91`의 필수 검사 목록(`python`, `image`, `ticket`, `verify`)이 `web`, `visual`, `e2e` 잡을 빼고 있었다. 이 PR이 고쳤다.

## 셀프 리뷰

범위는 기준 `63f0606`(`origin/dev`의 끝)과 같은 `HEAD` 위의 미커밋 작업(수정 20개)과 미추적 파일 약 60개(사진 제외)다. 커밋은 0개다. 표준 축은 sonnet·high, 명세 축은 본 세션 모델로 돌렸다.

고친 것:

- 명세 축 (c), `signedInSeen`이 갱신 뒤 다시 보낸 "지금 누구인지"의 200을 세지 않았다. 탭을 연 뒤 30초 안에 로그인이 끝나면 "로그인이 끝났습니다" 알림 없이 쫓겨난다. 다시 보낸 응답이 200이면 켜고, 시험과 변이를 더했다.
- 명세 축 (d), 갱신 중의 로그아웃. 두 이동(`expired`, `logged-out`)이 같은 갱신을 기다려 마지막 이동이 이기는 순서에 기댔고, 로그아웃이 끝난 뒤 늦게 온 401이 `logged-out`을 덮을 수 있었다. 로그아웃이 끝났다는 기록(`loggedOut`)을 두어 그 뒤의 이동을 막고, 204와 갱신 거절 두 길의 시험과 변이 둘을 더했다.
- 명세 축 (b), `notice=password-set`이면 로그인한 채여도 보내지 않는 예외는 명세에 없었다(명세 "로그인한 채 로그인 화면을 열면 `next`나 `/`로 보낸다"). 예외를 걷고 시험을 바꿨다. 비밀번호 정하기 화면은 11의 몫이다.
- 표준 축 Major, `usePolledRead`의 "다시 보이면 바로 한 번 읽는다"가 짧게 가렸다 돌아온 경우(5초 안)에 거짓이었다. SWR의 `focusThrottleInterval` 기본이 5초다. 0으로 풀고 시험(가린 지 2초 만에 복귀)과 변이를 더했다.
- 명세 축 (c), Comments의 "오류 코드 쉰둘"은 쉰하나가 맞다(`openapi.json`의 `ErrorCode`와 `messages.ts` 모두 51개). "부품 패키지의 `device-sample`을 지웠다"는 부품 패키지에 있던 것이 아니라 사진 비교를 처음 세울 때 앱에 만든 확인용 견본이었다. 둘 다 고쳤다.
- 명세 축 (a), 티켓의 `Status: done`과 마지막 체크박스가 어긋났다. 마지막 검사가 초록인 뒤에 체크한다. 병합 직전 목록(`merge.md:91`)이 `web`, `visual`, `e2e`를 빼고 있어 더했다.
- 표준 축 Minor, `rule.ts`의 "(agent-os 가 쟀다)"는 이 저장소에 커밋한 프로브가 아니어서 "agent-os 의 관리 화면에서 본 동작이고 이 저장소에서 따로 재지는 않았다"로 고쳤고, `usePolledRead.ts` 머리에도 같은 단서를 달았다. `AdminScreen.tsx`의 "organisms 는 훅도 가져오지 않는다"는 `AccountMenu`의 `usePopupMenu`가 반례라 "요청 함수와 서버의 값을 읽는 훅을 가져오지 않는다"로 좁혔다. `web/eslint.config.mjs`의 "(admin 10)이 더한다"와 `COPIED_FROM.md`의 "뒤 티켓(admin 10)이 연다"는 미래형 잔존이라 지금 상태로 고쳤다.
- 표준 축 Nit, `.scratch/run-checks.log`가 미추적 파일로 남지 않게 지운다(마지막에 지운다).

남긴 것과 이유:

- 명세 축 (c), `ReadFailureAlert`가 서버에 닿지 못했을 때 보이는 "서버에 닿지 않습니다 … 서버가 돌고 있는지 확인하세요"는 티켓의 "서버에 닿지 못했습니다. 잠시 뒤에 다시 하세요"와 다르다. 그려 둔 보드 `dash`의 글이 앞의 것이고 명세의 문장은 양식과 `FailureAlert`가 쓴다. 두 문구가 서로 다른 자리의 것이라 보드를 따랐다.
- 명세 축 (d) 2, 갱신 응답을 잃으면 서버가 번호를 바꾼 뒤라 10초 뒤의 다음 갱신이 재사용으로 로그인이 끊긴다. 서버 설계의 모서리이고 명세가 침묵한다. 클라이언트가 막을 수 없다.
- 명세 축 (d) 3, 갱신 요청에 시간 제한이 없고 중계의 30초 한도에 기댄다. 중계를 거치지 않는 길이 없다.
- 명세 축 (d) 4와 CodeRabbit의 같은 지적, `usePolledRead`의 `last`와 `failure`가 `useState`라 화면이 다시 서면 비고, 같은 키를 2초 안에 다시 읽으면 `onSuccess`가 불리지 않아 값이 없는 틀이 설 수 있다. 화면이 하나뿐이라 지금은 재현되지 않는다. 받는 쪽인 11의 수용 기준에 적었고(11은 10을 기다린다) 11이 둘째 화면을 처음 만든다.
- 명세 축 (a), e2e가 명세의 임베딩 서버 스텁과 표본 문서 없이 돈다. 첫 장면에 필요 없어 의도한 생략이고 티켓 Comments에 적었다.
- 표준 축 Minor, `admin.css`의 전역 `padding-bottom: 2px !important`(`select`, `[role="tab"]` 포함)는 그려 둔 보드가 정한 어림이다. 앱의 CSS라 복사본(`COPIED_FROM.md`)에 적을 일이 아니다.
- 표준 축 smell. `usePopupMenu`의 `close`와 `choose`는 지금 쓰는 곳이 없지만 agent-os에서 복사한 훅이고 다음 화면이 쓴다(Speculative Generality 판단, 복사본을 갈라 두지 않는다). `LoginPage`가 `state={attempt}`와 `onSubmit={attempt.submit}`을 함께 넘기는 것은 폼이 상태를 읽기 전용으로 받으려는 모양이다. `e2e/stack.ts`의 길이와 `renderedAs`의 이름은 시험 도구라 그대로 둔다.

## PR 직전 리뷰

`coderabbit-review` 에이전트가 CodeRabbit CLI(`--uncommitted --include-untracked --base origin/dev`)를 끝까지 돌렸다. 지적 5건, Critical과 Major는 없다. 좌석은 `Seat: not assigned`(Plan: Free)였지만 리뷰는 `review_completed`로 끝났다.

고친 것:

- [Minor, 유효] `signedInSeen`이 갱신 뒤 다시 보낸 읽기의 200을 세지 않는다. 셀프 리뷰 명세 축과 같은 지적이라 위에서 함께 고쳤다.
- [Minor, 유효] `useLogIn`이 성공해 `goTo`를 부른 뒤에도 `finally`가 `setPending(false)`를 불러 이동 전에 로그인 단추가 다시 눌린다. 이동 중에는 풀지 않게 하고 시험과 변이를 더했다.
- [Minor, 보고에 더한 것] `openapi_problems.py`가 경로 항목의 모든 키를 오퍼레이션으로 보아 경로 수준의 `parameters`나 `summary`가 생기면 문서 생성이 깨진다. HTTP 메서드 키만 고치게 하고 시험과 변이를 더했다.
- [Minor, 유효] `e2e/stack.ts`의 `accepts()`에 시간 제한이 없었다. 3초에서 끊는다. 띄우기가 실패한 뒤 정리가 또 실패하면 처음 오류가 가려졌다. 정리의 실패를 따로 남기고 처음 오류를 던진다.

남긴 것과 이유:

- [Minor, 유효, 보류] `FirstAccountGuide`의 복사 단추가 `<계정 이름>`이 든 글자를 그대로 복사해 셸에서 붙여 넣으면 `<`가 문법 오류가 된다. 티켓이 화면에 이 글자를 보이라고 했고 복사는 보이는 그대로다. 고치지 않고 실행하면 문법 오류로 끝날 뿐 계정은 만들어지지 않는다.
- [Minor, 보류] `usePolledRead`의 재마운트에서 `onSuccess`가 안 불리는 추정. 위 셀프 리뷰의 (d) 4와 같은 자리이고 11의 수용 기준에 적었다.
- [Minor, 보류] `next.config.ts`의 CSP가 `frame-ancestors 'self'` 하나다. 01의 프로브 S가 `script-src 'self'`가 하이드레이션을 깨뜨렸다고 적어 둔 알려진 선택이다.
- [보류] 갱신이 끝나 `running`이 비워진 뒤 갱신 전의 요청에서 늦은 401이 오면 갱신을 한 번 더 보낸다. 두 번째 갱신은 새 쿠키로 나가 성공하고 번호를 다시 쓰는 것이 아니라 새 번호로 바꾸는 것이라 해가 없다.
- [오탐] `web/apps/admin/package.json`, `web/package.json`의 의존성이 잠금 파일에 없다는 Major 지적 둘. `pnpm install --frozen-lockfile --lockfile-only`가 `Already up to date`이고 잠금 파일에 해당 importer가 이미 있다.
- [오탐] `trace: "retain-on-failure"` 아티팩트에 로그인 본문이 든다는 지적. 시험 전용 계정이고 비밀번호가 저장소에 이미 있는 값이라 비밀이 아니다. 원칙 V의 대상(질문, 연결 정보, 원본 문서)이 아니다.
- [오탐] `actions/checkout@v4` 같은 태그 고정. `.github/zizmor.yml`이 `actions/*`의 ref-pin을 허용한다.

다시 돌린 명령과 결과는 위 "검사"에 적었다.

## PR

[#140](https://github.com/njh6803/rag-engine/pull/140)을 `dev`로 열었다. CI의 `visual`, `e2e`, `web`을 포함한 12개 검사가 모두 SUCCESS였고(리눅스 러너에서 처음 도는 두 잡도 통과했다), claude-review는 지적이 없었다. CodeRabbit은 무료 한도(`Review rate limited`)로 리뷰가 없었다. 푸시한 커밋은 `786a1b5`다.

## 회고

후보 6건을 냈고 승인 0, 넘김 0, 기각 6이다. 대기열에 더한 항목과 회차를 더한 항목은 없다. 만료할 항목은 없었다(`tools/queue_open_rows.py --ref origin/dev`).

- 커밋 훅의 pytest가 웹 검사와 함께 돌아 서버 응답 5초 초과가 두 건 났다(위 "검사"). 기각. 부하에서만 빨간 시간 시험 종류는 2026-11-15에 사용자가 닫힌 채 두기로 했다. 이 사례는 일지에만 적고 다시 묻지 않는다.
- 훅이 부른 두 번째 전체 검사(약 18분)가 앞서 손으로 돌린 검사 러너와 같은 일을 되풀이했다. 기각. 먼저 돌리는 순서는 훅에서 빨강이 나기 전에 거르려는 의도이고, 이번에는 부하로 훅에서만 실패했다. 빼자는 쪽은 `implement`의 검사 단계를 좁히는 것이라 넘김 감이지만 사건이 비용뿐이라 후보로 세우지 않았다.
- "다음" 절에 `password-set` 예외가 이미 되어 있다고 거꾸로 적었다. 기각. 쓴 직후 이 세션이 근거(`LoginPage`의 코드)를 다시 열어 바로 고쳤다. 리뷰가 잡은 사건이 아니라 회차로 세지 않는다.
- 일지의 따옴표 인용 넷이 저장소에 글자 그대로 없다는 `check-quotes` 경고(셋은 지운 옛 문구의 이력 인용이라 맞고, 하나는 코드와 달라 고쳤다). 기각. 이미 있는 검사가 알렸고 막지 않는 경고로 설계된 대로 돌았다.
- 복합 `git` 명령(`git fetch; for … grep`)을 워크트리 가드가 거부했고, 파이프(`| tail`)는 훅이 종료 코드가 가려진다고 알렸다. 기각. 둘 다 그 자리에서 막거나 알려 이 세션이 바로 갈랐다.
- 테스트 DB 주소 없이 돌린 `pytest`가 설정 단계에서 오류가 났다. 기각. 오류 문구가 띄우는 법과 주소 값을 알려 주어 한 번에 풀렸다.

## 다음

- 10이 병합되면 선행이 10뿐인 티켓이 열린다: 12(토큰 화면), 14(검색 시험), 21(관리 화면 이미지와 릴리스). 13(대시보드)과 15(문서 목록과 올리기)는 08과 10이 선행이고 08은 끝났으니 함께 열린다. 19(원천 목록과 동기화 화면)는 07과 10, 둘 다 끝났다.
- 11(계정과 비밀번호 화면)은 06을 기다린다. 06은 나란히 도는 다른 세션이 하고 있고 이 PR과 `openapi.json`, `server/app.py`, `tests/server/test_openapi_contract.py`, `web/packages/api-client/src/generated/openapi.ts`를 함께 고친다. 늦게 병합하는 쪽이 글자 충돌을 푼다(생성 파일은 손으로 합치지 않고 `pnpm -C web run generate:api-client`로 다시 만든다).
- 11이 이어받을 것: `usePolledRead`가 화면이 다시 서도 마지막 값을 가지는지 확인한다(11의 수용 기준 끝에 적었다). 로그인 화면은 알림(`notice`)이 무엇이든 로그인한 채면 `next`나 `/`로 보낸다(명세대로이고, `password-set`만 남기던 예외는 이 PR이 걷었다). 비밀번호를 정한 뒤 로그인 화면에서 그 알림을 보여야 한다면, 로그인하지 않은 상태로 오게 로그아웃을 거친 뒤 옮기는 쪽으로 푼다.
- 헌법 `docs/constitution/tech.md:22`의 "웹 검사" 칸이 낡았다. 사용자 승인 뒤에 "Storybook과 Playwright가 돈다"로 고친다(CLAUDE.md 작업 규약 5, 이 PR은 건드리지 않았다).
- 이 PC(윈도)에서 커밋 훅의 pytest가 웹 검사와 함께 돌 때 서버 응답 5초 초과가 두 건 났다. 되풀이되면 부하에 약한 시험으로 따로 본다.
