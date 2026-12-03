# admin 11: 계정 화면과 비밀번호 화면 · 2026-12-03

`next-session`이 낸 지시문으로 연 세션의 기록이다(Sonnet 5.5 / high). 시작 프롬프트는 `/implement .scratch/admin/issues/11-account-and-password-screens.md`이고, 브랜치는 `feature/11-account-and-password-screens`, 작업은 같은 이름의 워크트리다. 12(토큰 화면)와 14(검색 시험)가 나란히 열린다.

## 한 것

- 운영자 계정 화면(`/accounts`)을 지었다. 목록, 계정 만들기, 비밀번호 링크 만들기, 잠금 풀기, 비활성으로 바꾸기(확인 창)와 활성으로 되돌리기, "비활성 계정도 보기" 스위치가 있다. 상태 글자는 활성, 비활성, 비밀번호 미설정이고 잠김은 겹쳐 서는 표지다. 시스템 관리자의 줄에는 메뉴가 없고 잠겼을 때만 "잠금 풀기"가 선다. 탐색의 "계정" 줄은 시스템 관리자에게만 보이고, 관리자가 주소로 열면 서버에 묻지 않고 "이 계정으로는 볼 수 없습니다" 한 줄만 보인다.
- 비밀번호 링크 창은 `<출처>/set-password#<토큰>`을 화면이 짓고 복사 단추를 둔다. 창을 닫으면 링크를 다시 볼 수 없다.
- 링크로 비밀번호 정하기(`/set-password`)는 `#` 뒤를 읽은 즉시 주소창에서 지우고(`history.replaceState`), 토큰으로 무엇도 읽어 오지 않으며 계정 이름을 보이지 않는다. 정하면 `/login?notice=password-set`으로 가고 로그인시키지 않는다. 쓸 수 없는 링크는 "이 링크는 더 쓸 수 없습니다"와 로그인 화면 링크만 보인다. 주소가 https도 localhost도 아니면 정하기 단추만 막는다.
- 내 비밀번호 바꾸기(`/password`)는 계정 메뉴의 "비밀번호 바꾸기"로 연다(항목 글은 보드 `cmp-account.dc.html`을 따른다). 지금 비밀번호가 틀리면 그 칸에, 새 비밀번호의 서버 거절은 새 칸에, 잠김은 알림으로 보인다. 바꾼 뒤 "길어야 N분 안에 끊깁니다"의 N은 `token_minutes`다.
- 비밀번호 규칙 목록(`PasswordRuleList`, `passwordRules.ts`)은 서버와 같은 정규화(NFKC)와 코드 포인트 셈으로 센다. 한글은 특수문자이고 128자를 칸의 `maxlength`로 막지 않는다.
- 요청 층에 `setPasswordByLink`, `changeMyPassword`, 계정 요청 다섯을 더했다. 링크로 정하기는 `OUTSIDE_RULE`에 들어 401을 받아도 갱신하지 않는다.
- 시험과 견본: 화면 셋의 Vitest와 MSW 시험(60개), 견본 여럿과 정답 사진 108장(기존 계정 메뉴 사진 20장은 새 메뉴 항목 때문에 바뀜), e2e 장면 둘(`accounts.e2e.ts`).
- 변이 검사 표 `.scratch/admin/probes/account_and_password_screens_mutations.toml`(10개, 모두 기대한 빨강).

## 알게 된 것

- 견본 시험의 가로 스크롤 검사가 계정 표를 잡았다. 표 머리의 `sr-only` 칸은 절대 위치라서, 위치를 정한 조상이 없으면 표의 오른쪽 끝(511px)에 선 채 문서 폭을 넓힌다. `ScrollRegion`에 `relative`를 달아 해결했다. 다른 표에는 그런 칸이 없어 드러나지 않았다.
- 표 영역은 `overflow`를 가져서 영역 안의 절대 위치 메뉴가 잘린다. 사진으로 봐서야 알았다(견본 시험은 요소가 있는지만 봐서 통과했다). popover로 올려 풀었다. 속성(`popover`)을 JSX에 두면 jsdom이 속성만으로 메뉴를 숨겨 시험이 메뉴를 못 찾는다. 이펙트에서 붙이고 `showPopover`가 있을 때만 쓴다.
- 읽지 못한 알림(`ReadFailureAlert`)은 경고라 역할이 `status`다. 견본 단언을 `alert`로 쓰면 틀린다.
- 변이 도구는 `expect_output`의 표지가 시험 원문에 글자 그대로 있으면 표 전체를 거절한다(대기열 417). 숫자만 든 표지(`15`)가 걸렸다. 실패할 때만 찍히는 문구로 바꿨다.
- 사진 비교의 정답 사진은 Docker가 있는 이 PC에서 `pnpm -C web visual:admin:update`로 찍는다(전체 약 11분, 견본 이름 필터는 `-g`).
- e2e는 이 PC에서 Docker의 테스트 PostgreSQL로 돌았다(8개, 1.9분).
- 워크트리 훅이 단순한 명령 하나씩이 아니면 거절한다. 큰 파일은 Write로 썼다.

## 검사

- `pnpm -C web verify` 초록(단위 시험 1203개, 파일 38개), 견본 시험 372개(파일 78개), e2e 8개(새 장면 둘 포함) 초록. 372는 견본 시험(Vitest)이, 368은 사진 비교(Playwright)가 각자 센 시험 수라서 서로 다른 수다. 사진 비교는 정답 사진을 새로 찍고 통과했다. 셀프 리뷰 반영 뒤에는 메뉴 글이 바뀐 계정 메뉴 사진 12개 시험(사진 24장)만 다시 찍었고, 전체 비교는 PR의 CI가 돈다.
- 파이썬 소스는 바꾸지 않았다. 셀프 리뷰 반영 뒤에 `ruff`와 `run_checks.py`는 다시 돌리지 않았다(PR 직전 리뷰 뒤와 커밋의 pre-commit이 돈다).
- 파이썬 쪽 `ruff check`, `ruff format --check`와 `tools/run_checks.py`(pytest 포함) 초록. 이 변경은 파이썬 소스를 바꾸지 않았다.
- 변이 검사: 표 10개 모두 기대한 대로 빨강.

## 셀프 리뷰

범위는 base `9d913ee`(`origin/dev`) 이후의 커밋하지 않은 변경 전체와 새 파일이다. 표준 축과 명세 축을 나란히 돌렸고(명세는 이 티켓의 수용 기준), 두 축의 지적을 아래처럼 판정했다.

### 고친 것

- 계정 메뉴 항목의 글이 보드와 달랐다(명세 축). 보드 `cmp-account.dc.html:18`, `cmp-topbar.dc.html:33`, `screens-prompt.md:134`가 모두 "비밀번호 바꾸기"인데 "내 비밀번호 바꾸기"로 썼다. 항목 글, 견본 단언, 머리 주석을 바꾸고 계정 메뉴 사진을 다시 찍었다.
- `CreateAccountDialog.submit`과 `DisableAccountDialog.confirm`의 `try`가 요청 뒤의 화면 처리까지 감쌌다(표준 축). 이제 요청 한 줄만 `try`에 있고 결과 처리는 밖에 있다. 요청 뒤의 처리가 던지면 "계정을 만들지 못했습니다"로 잘못 보이던 길이 없어진다.
- 비활성 확인 창의 제목이 "kim.dev을 비활성으로 바꿉니다"처럼 받침 없는 이름에서 조사가 틀렸다(표준 축). `format/korean.ts`에 `withObjectParticle`(을/를)을 더해 제목에 쓰고, 시험 여덟 개(`format/korean.test.ts`)와 `AccountsPage.test.tsx`의 단언 셋을 맞췄다.
- 읽기 요청 함수 이름 `listAccounts`를 `readAccounts`로 바꿨다(표준 축. 다른 읽기 함수가 `read…`로 시작한다).
- `e2e/accounts.e2e.ts`의 죽은 단언을 걷고, 비밀번호를 정하는 요청이 요청 목록에 정확히 한 건 있다는 단언을 더했다. 이 단언이 없으면 "토큰이 요청 주소에 없다"가 요청이 없어도 통과한다.
- 주석과 시험 이름의 사실 오류를 고쳤다. `PasswordRuleList.stories.tsx`는 존재하지 않는 `passwordRules.test`를 가리켰고, `PasswordPage.test.tsx`의 시험 이름은 자모 열세 자가 일곱 자가 되는 것을 "아홉 자"로 적었다.
- 티켓 Comments의 틀린 문장을 고쳤다. `ScrollRegion`을 쓰는 표는 원천 표, 대시보드 원천 표, 동기화 기록 표다(문서 표는 쓰지 않는다). 잠김 알림은 "보드에 잠긴 상태가 없어" 직접 썼다. 511px은 시험이 낸 값을 손으로 읽은 것이다.

### 남긴 것과 이유

- 링크로 정하기 요청의 422가 token 칸을 가리킬 때의 따로 된 처리는 더하지 않았다. 화면은 빈 토큰을 보내지 않고, 그 칸의 422는 일반 실패 알림으로 흐른다(Minor).
- `AccountList.tsx`의 `usePopoverPlacement`을 `hooks/`로 옮기는 것은 하지 않았다. 파일이 약 480줄이지만 한 모듈로 읽히고, 원천 표의 `SourceMenu`도 같은 모양이 필요해질 때 둘이 함께 옮기는 편이 낫다(Minor).
- 보드에 사진이 없는 상태 둘(두 칸이 다를 때, 128자를 넘을 때)의 견본과 사진은 더하지 않았다. 시험은 있다(`SetPasswordPage.test.tsx`, `PasswordPage.test.tsx`)(Minor).

### PR 직전 리뷰에 밀 주장

반영으로 새로 쓴 사실 문장이다. 원문 그대로 옮긴다.

- "`ScrollRegion`을 쓰는 표는 원천 표(`SourceTable`, 대시보드의 `DashboardSources`)와 동기화 기록 표(`SyncRecordTable`)와 계정 표다." 그리고 "위 세 표에는 `sr-only` 칸이 없다."
- "`withObjectParticle`은 받침이 있으면 을, 없으면 를을 붙이고 받침을 가르는 방법은 `withSubjectParticle`과 같다." 그리고 "`kim.dev`는 끝소리가 v라 받침이 없어 `kim.dev를`이 된다."
- "메뉴 항목 글 '비밀번호 바꾸기'는 보드 `cmp-account.dc.html:18`, `cmp-topbar.dc.html:33`, `screens-prompt.md:134`를 따른다."
- "372는 견본 시험(Vitest)이, 368은 사진 비교(Playwright)가 각자 센 시험 수다."
- "`CreateAccountDialog`와 `DisableAccountDialog`는 요청이 실패했을 때만 실패 알림을 보인다. 요청 뒤의 화면 처리가 던지는 오류는 실패 알림으로 바뀌지 않는다."

## PR 직전 리뷰(CodeRabbit CLI 0.7.5)

종료 코드 0으로 끝까지 돌았고 지적은 6건이다(좌석 없이 Free 계획으로 돌았다). 다섯은 유효한 Minor이고 하나는 오탐이다. 다섯을 모두 고쳤다.

### 고친 것

- `AccountList.tsx`: 링크를 만드는 요청이 가는 동안 "계정 만들기"를 막는다(`disabled={working}`). 그전에는 발급을 눌러 둔 채 만들기 창을 열어 이름을 적던 중 응답이 오면 그 창이 링크 창으로 덮였다. 시험은 `AccountsPage.test.tsx`의 "링크를 만드는 요청이 가는 동안은 계정 만들기가 막혀…"다.
- `AccountList.tsx`의 `usePopoverPlacement`: 단추 아래에 메뉴가 들어갈 자리가 모자라고 위에는 있으면 단추 위로 올린다. 열려 있는 동안은 스크롤하면 닫히므로 스크롤로 꺼낼 수 없어서다. jsdom은 레이아웃을 재지 못해 시험이 없고, 견본 사진도 이 갈래를 타지 않는다(영향받은 견본의 사진 40개는 정답과 같았다).
- `CreateAccountDialog.tsx`: 요청이 가는 동안 이름 칸을 잠근다(`disabled={pending}`). 늦게 온 "이미 있음" 응답이 그 사이에 고친 이름에 붙는 것을 막는다. 시험은 "요청이 가는 동안은 이름 칸을 잠가…"다.
- `ChangePasswordForm.tsx`, `SetPasswordForm.tsx`: 서버가 새 비밀번호 칸에 단 422 글이 칸을 고쳐도 다음 제출까지 남았다. 지금 비밀번호 칸과 같은 `edited` 처리를 더했고 클라이언트의 128자 오류는 그대로 둔다. 시험은 "서버가 새 칸에 단 글은 그 칸을 고치면 걷힌다"와 "서버가 첫째 칸에 단 문구는 그 칸을 고치면 걷힌다"다.

### 오탐

- `SetPasswordPage.tsx:35`의 "안전하지 않은 주소에서 Enter로 제출이 새어 나간다"는 오탐이다. 제출 단추가 하나뿐이고 네이티브 `disabled`(`insecure`)라서 HTML의 암묵 제출 규칙상 Enter로도 제출되지 않는다(`LoginForm`도 같은 방식). 시험은 단추 클릭만 보지만 결함은 아니다.

### 다시 돌린 것

- `pnpm -C web verify` 초록(단위 시험 1203개), 견본 시험 372개, 영향받은 견본 사진 비교 40개, e2e 8개 초록. 새 시험 넷은 수정 뒤에 쓴 것이라 수정 전 코드에서 빨강이 되는지는 재지 않았다.

## origin/dev와 합침(PR 뒤)

GitHub Actions 장애로 PR의 검사가 시작되지 못하는 동안 `origin/dev`에 토큰 화면(12), 문서 하나 다시 수집(17), 단독 compose의 관리 포트(22)가 들어와 PR이 충돌 상태가 됐다. `origin/dev`를 이 브랜치에 합쳤다.

- 글자 충돌 둘: `AdminNav.tsx`는 구역에 `"tokens"`와 `"accounts"`를 함께 두고 줄은 보드 차례(토큰, 계정)로 세웠다. `format/time.ts`는 12가 같은 일을 하는 `fullTime`을 먼저 넣어서, 이쪽의 `dateTime`을 없애고 `AccountList`와 `PasswordLinkDialog`가 `fullTime`을 쓰게 했다.
- 사진 충돌 10장: 계정 메뉴의 1280px 사진이다. 이쪽은 메뉴 글, 12는 탐색의 토큰 줄을 바꿨기 때문에 합친 상태에서 다시 찍었다. 전체 사진 비교에서 어긋난 것은 이 다섯 시험(사진 10장)뿐이었고(393개 통과), 다시 찍은 뒤 계정 메뉴 12개 시험이 통과했다.
- 합친 뒤 검사: `pnpm -C web verify` 초록(단위 시험 1295개, 파일 43개), 견본 시험 402개(파일 82개) 초록, `tests/test_plan_status.py` 13개 초록.

## PR 봇 첫 회차(CodeRabbit)

`claude-review`는 지적이 없었다. CodeRabbit은 Minor 1건을 냈다(`AccountList.tsx`의 메뉴 배치). 단추 아래에도 위에도 메뉴가 들어갈 자리가 없으면 메뉴 아랫부분이 화면 밖에 남고, 열려 있는 동안 스크롤하면 닫히니 그 항목을 고를 수 없다는 지적이다.

- 판정: 맞다. 화면 높이가 메뉴 높이의 두 배에 단추 높이를 더한 값보다 낮을 때만 생기는 좁은 경우지만(가로로 눕힌 작은 화면 등) 고치기가 한 줄이라 고쳤다.
- 고친 것: 위치 계산을 순수 함수 `menuTop`(`menuPlacement.ts`)으로 떼어, 위아래 모두 모자라면 단추를 가리더라도 메뉴 전체가 화면 안에 들도록 조인다. 메뉴가 화면보다 크면 맨 위 항목이 보이게 위 끝을 여백(8px)에 둔다. 시험 5개(`menuPlacement.test.ts`)를 먼저 쓰고 함수가 없는 빨강을 본 뒤 고쳤다.
- 다시 돌린 것: `pnpm -C web verify` 초록(단위 시험 1300개), 견본 시험 402개 초록, 계정 목록 사진 비교 12개 통과(사진은 그대로다).
- 남긴 것: `menuTop`을 `usePopoverPlacement`가 바르게 부르는지(실제 브라우저에서 낮은 화면 높이로 메뉴를 여는 장면)는 시험이 없다. 순수 계산만 시험으로 닫았다.
