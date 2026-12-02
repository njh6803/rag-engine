# admin 19: 원천 목록과 동기화 화면 · 2026-12-02

`next-session`이 낸 지시문으로 연 세션의 기록이다(Sonnet 5.5 / high). 시작 프롬프트는 `/implement .scratch/admin/issues/19-source-list-and-sync-screen.md`이고, 브랜치는 `feature/19-source-list-and-sync-screen`, 작업은 같은 이름의 워크트리다. 티켓 15, 21, 13, 11과 나란히 열린 다섯 세션 가운데 둘째다.

## 한 것

- 서버: 원천 응답에 `change`(`{kind, job_id, status, remaining_documents}`, 지우기와 복구 작업이 대기 중이거나 도는 동안만, 그 밖에는 null)를 더했다. 포트에 `JobStore.find_active_source_job`과 `DocumentStore.count_deleted_with_source`를 더하고 PostgreSQL 어댑터가 구현한다. `openapi.json`과 화면의 API 코드를 다시 만들었다.
- 화면의 요청과 규칙: `api/sources`(읽기 셋, 동기화 시작과 취소, 일시 중지와 다시 시작, 지우기와 복구), `format/sources.ts`(종류 글자, 기록의 상태, 진행 막대의 네 갈래, 원천의 상태, 목록 거르기), `format/time.ts`, `format/schedule.ts`.
- 화면: 원천 목록(`/sources`)과 원천 화면(`/sources/<이름>`). 부품은 `StateBadge`(상태 열한 가지), `Dialog`, `SyncProgress`, `ScrollRegion`, 조직은 `SourceTable`, `SyncRecordTable`, `SourceDialogs`, `SourceFacts`, `SourceMenu`, `SourceFilters`, `SourcesView`, `SourceDetail`이다. 탐색에 "원천" 줄을 더했다.
- 주기 읽기: 원천 목록, 원천 하나, 동기화 기록이 도는 동기화나 `change`가 있으면 5초마다 다시 읽는다.
- 시험: 서버 HTTP 시험(`tests/server/test_admin_source_change.py`), Vitest와 MSW(`SourcesPage` 22, `SourcePage` 31, 규칙 26 등 웹 833건), Storybook 견본과 사진 비교(비교 112건, 정답 사진 220장), 브라우저 장면(`e2e/sources.e2e.ts`).
- 변이 표 `.scratch/admin/probes/source_screen_mutations.toml`(11개).

## 알게 된 것

- 주기 읽기 훅의 결함을 e2e가 처음 드러냈다. 탐색으로 화면을 옮기면 훅이 새로 서는데, 방금 읽은 것과 같은 읽기는 SWR이 2초 동안 합쳐 `onSuccess`가 불리지 않는다. 훅이 그 콜백에서만 값을 채워 캐시에 값이 있어도 화면은 "읽는 중"에서 멈췄다. 앞 티켓의 단위 시험은 훅을 새 캐시로만 세워 이 경우를 보지 않았다. 캐시의 최신 결과를 값과 실패로 쓰게 고쳤다.
- 변이 도구는 `.test.ts`와 `.test.tsx`를 서로 다른 vitest 프로젝트로 나눠 읽는다. 변이 표의 러너는 `--project "!admin-storybook-*"`로 둘 다 잡아야 한다(`--project admin-pages`만 주면 규칙 시험을 못 찾는다).
- 테스트 PostgreSQL 컨테이너가 떠 있어도 `RAG_TEST_DATABASE_URL`이 없으면 시험이 준비 단계에서 오류로 끝난다(손으로 칠 때). 검사 러너는 스스로 넣는다.
- 원천 응답의 칸 집합을 정확히 비교하는 서버 시험 둘(`test_admin_sources.py`, `test_admin_pull_sources.py`)이 `change`가 늘자 빨개졌다. 칸을 더한 것이라 집합에 `change`를 더하고 방금 만든 원천의 `change`가 null임을 단언했다.

- 훅 파일을 고치면 앞 티켓의 변이 표(`web_session_mutations.toml`)에서 그 파일을 가리키던 원문이 사라진다. 첫 커밋 시도에서 pre-commit의 변이 표 확인이 `usePolledRead.ts`의 원문 둘(`since: current?.since ?? new Date()`와 `return { ok: false, error }`)이 0번이라고 막았다. 원문을 새 코드에 맞추고 그 둘을 다시 돌려 기대한 빨강을 봤다. 검사 러너의 pytest(1018초)와 웹 검사(155초)를 지난 뒤에야 나온 실패라 한 바퀴가 길었다.

## 판단

- `change`는 서버가 센다. 화면이 작업 목록을 따로 읽어 맞추면 두 번 읽는 사이에 어긋난다. 목록은 늘 `include_deleted=true`로 읽고 화면이 거른다. 서버는 지우기를 요청하는 자리에서 지운 표시를 붙이고 복구를 요청하는 자리에서 걷으므로, 그래야 지우는 중인 원천이 스위치와 상관없이 보인다(복구하는 중인 원천은 지운 표시가 걷혀 늘 보인다).
- 보드와 명세가 다르면 명세를 따랐다. 취소 확인 창의 두 문장은 명세의 글이고, 복구의 진행은 "남은 문서 N건"이다.
- 좁은 폭의 원천 목록은 보드의 카드 목록 대신 가로 스크롤 표다(`role=region`, 키보드로 닿는다). 사진 비교와 axe가 초록이다.
- 티켓 20의 몫인 목록 머리의 개수와 "원천 만들기", 설정 탭, 연결 확인은 그리지 않았다. 문서 화면(15)이 없어 원천에서 문서로 가는 링크도 두지 않았다. 보관 기간 일수는 명세에서 확인하지 못해 적지 않았다.

## 검사

- 손으로 친 것: `uv run ruff check .`, `uv run ruff format --check .`, `pnpm -C web verify`(21개 파일, 837건), `pnpm -C web run test:storybook`(28개 파일, 116건), `pnpm -C web run visual:admin`(112건), `pnpm -C web run e2e`(3건)가 초록이다. 사진은 `visual:admin:update`로 다시 찍은 뒤 비교했다.
- 훅과 CI만 도는 게이트: `uv run python tools/run_checks.py`에서 pytest가 둘 실패했다(`change` 칸이 늘어 칸 집합을 비교하는 서버 시험 둘). 고친 뒤 그 둘과 새 시험을 합친 83건이 초록이다. 나머지 6467건과 pyright, lint-imports, 지침 검사는 그 실행에서 초록이었다.
- 변이(`.scratch/admin/probes/source_screen_mutations.toml`): 열둘이 모두 기대한 까닭(표지)으로 빨강이다(PR 직전 리뷰 뒤 열하나에서 하나를 더했다).

## 낡은 문장

- 이 티켓이 새로 만든 낡은 문장은 없다. `docs/constitution/tech.md:22`의 웹 검사 칸이 Storybook과 Playwright를 "아직 돌지 않는다"고 적은 것은 앞 티켓(10)이 남긴 것이고 헌법 문서라 승인 뒤에 고친다.

## 셀프 리뷰

범위는 기준 `f8bbe48`(`origin/dev`의 끝)과 같은 `HEAD` 위의 미커밋 작업(수정 16개, 사진 제외)과 미추적 파일 약 45개다. 커밋은 0개다. 표준 축은 sonnet·high, 명세 축은 본 세션 모델로 돌렸다. 두 축 모두 Critical은 없었다.

명세 축이 낸 것(판정은 아래 "고친 것"과 "남긴 것"):

- (a) 원천 화면의 읽는 중 상태가 없다. 기록 읽기만 실패하면 알림 없이 "동기화 기록을 읽는 중"이 남는다. 복구 쪽 `source_change_in_progress` 시험이 없다. `.scratch/source-sync/spec.md:342`의 "원천 응답의 칸은 …"이 `change`가 늘어 닫힌 목록이 아니게 됐다.
- (b) `change`가 있으면 지금 동기화, 취소, 일시 중지, 다시 시작까지 막았다. 명세는 지우기와 복구만 막으라고 했다.
- (c) 시험과 견본의 모양이 서버와 거꾸로다. 서버는 지우기 요청에서 `deleted_at`을 채우고 복구 요청에서 비운다. 대기 중 기록에도 "목록을 받는 중" 막대가 그려진다. 취소 확인 때 `running`이 이미 없으면 창이 말없이 닫힌다. 브라우저 시간대와 서버 일정의 시간대가 다를 수 있다.
- (d) 취소 창을 열어 둔 사이 앞 동기화가 끝나고 새 동기화가 시작되면 확인 때 새 것을 취소한다. 복구의 둘째 단계에서는 남은 문서가 0인데 `change`가 남는다(표시만 어색하다).

표준 축이 낸 것: 서버 시험이 `queued`만 본다(`running`, 재시도를 다 쓴 `failed`가 null이라는 약속이 시험에 없다). 가짜 서버의 `pause`·`resume`·`cancel` 응답이 204인데 계약은 200이다. `decodeURIComponent`가 `%`만 든 주소에서 던진다. `usePolledRead`가 키가 바뀌어도 앞 값을 둔다. 낡은 주석(`Dialog.tsx`의 Esc, `time.ts`의 12분째), `e2e/env.ts`의 상수 자리, 일지의 장수. 냄새 판단 항목은 `Head`와 `Mono`와 "남은 문서 N건" 문장의 중복, 상태를 배지로 옮기는 세 곳, 종류 글자의 세 곳이다.

고친 것:

- (명세 c) 시험과 견본이 서버와 거꾸로였다. 서버는 지우기 요청 자리에서 `deleted_at`을 채우고 복구 요청 자리에서 비운다. 시험과 견본(`SourcePage`, `SourcesPage`, `format/sources`, `SourceDetail`, `SourcesView`)을 그 모양으로 바꾸고, 서버 시험에 두 모양을 단언으로 더했다. 티켓 Comments의 "복구하는 중인 원천이 스위치와 상관없이 보인다"도 바로잡았다(지우는 중인 원천이 스위치와 상관없이 보인다).
- (명세 b) `Actions`가 `change` 동안 지금 동기화, 취소, 일시 중지, 다시 시작도 막던 것을 걷었다. 명세는 지우기와 복구만 막는다. 복구하는 중에는 동기화와 일시 중지를 누를 수 있고 지우기만 막힌다(시험 하나, 변이 하나).
- (명세 a) 원천 화면의 읽는 중 표시를 더했다(`원천을 읽는 중`). 기록 읽기만 실패해도 알린다(`source.failure`가 없으면 `records.failure`). 복구의 `source_change_in_progress`(409) 시험을 더했다.
- (명세 d) 취소 창을 열 때 본 동기화의 식별자를 쥔다(`cancelTarget`). 창을 열어 둔 사이 새 동기화가 시작돼도 보던 것만 취소하고, 이미 끝났으면 서버의 409로 "이미 끝난 동기화입니다"가 선다. 창을 연 때 도는 동기화가 없었으면 창을 말없이 닫지 않고 같은 알림을 낸다(시험 하나, 변이 하나).
- (명세 c) 대기 중 기록에는 진행 막대를 그리지 않는다("목록을 받는 중"이 틀렸다).
- (명세 a) `.scratch/source-sync/spec.md`의 원천 응답 칸 문장에 `change`를 더했다고 한 줄 달았다.
- (표준) 서버 시험에 `running`일 때의 `change`와 재시도를 다 쓰고 멈춘 작업이면 null이라는 시험을 더했다. 가짜 서버의 일시 중지, 다시 시작, 취소 응답을 계약대로 200과 본문으로 맞췄다. `decodeURIComponent`가 던지지 않게 했다. `SourcePage`에 `key={name}`을 달아 이름이 바뀌면 앞 값을 버린다. 낡은 주석(`Dialog.tsx`, `time.ts`), `e2e/env.ts`의 상수 자리, 시험 이름 "열 일곱", 일지의 장수와 낯선 말을 고쳤다.

남긴 것과 이유:

- (명세 c) 복구의 둘째 단계에서 남은 문서가 0인 채 `change`가 남는 표시("복구하는 중, 남은 문서 0건")는 표시만 어색하고 막히지 않는다. 작업이 끝나면 사라진다. 명세가 "남은 문서의 수"를 그대로 보이라고 해서 고치지 않았다.
- (명세 c) 다음 실행 시각은 브라우저 시간대이고 일정 글은 서버가 준 일정 문구다. 두 시간대가 다를 때를 알리는 줄은 명세에 없어 그대로 둔다.
- (표준) 냄새 판단 항목(`Head`·`Mono`·"남은 문서 N건" 문장의 중복, 상태를 배지로 옮기는 세 곳, 종류 글자의 세 곳, `PROTECTED`의 복사)은 기능을 바꾸지 않고 티켓 20이 같은 파일을 만질 때 함께 모으는 편이 싸다. 이 티켓에서는 뺀다.

다시 돌린 명령(고친 뒤): `pnpm -C web verify`(21개 파일, 837건), `pnpm -C web run test:storybook`(28개 파일, 116건), `pnpm -C web run visual:admin:update`로 다시 찍은 뒤 `visual:admin`(112건), `pnpm -C web run e2e`(3건), 변이 열하나 모두 기대대로, 서버 시험 `test_admin_source_change.py`(5건)가 초록이다. 파이썬 전체와 pyright 등은 커밋이 부르는 pre-commit이 돌린다.

## PR 직전 리뷰

기준 `f8bbe48`과 `HEAD` `7dfa1d2`(커밋 하나, 미커밋 변경 없음)를 CodeRabbit CLI로 봤다(좌석이 배정되지 않은 무료 계정이었지만 리뷰는 끝까지 돌았다). 지적 둘(둘 다 `usePolledRead`)에 에이전트가 직접 찾은 둘을 더해 넷이고, 넷 모두 코드로 확인해 맞았다. 오탐은 없다. 밀어 준 주장 넷 가운데 둘(취소 창이 연 때의 식별자를 쓴다, 서버가 지우기 요청 자리에서 `deleted_at`을 붙이고 복구 요청 자리에서 걷는다)은 맞았고 둘은 틀린 문장이 있었다. 서버의 남은 문서 수 계산과 `find_active_source_job`, 화면에 HTML을 그대로 넣는 자리가 없다는 것, 주소의 이름을 인코딩하는 것도 이상이 없었다.

고친 것:

- (Major) `testing/sourceServer.ts` 머리 주석이 "동기화 시작, 지우기, 복구는 202에 본문이 없다"고 적었다. 계약은 세 응답 모두 본문을 적는다(`SyncRequestedResponse`, `SourceDeletionResponse`, `SourceRestorationResponse`). 주석을 고치고, 가짜 서버가 세 응답을 생성 타입의 값으로 돌려주게 했다(계약이 바뀌면 컴파일에서 깨진다).
- (Major) `SourceDetail.tsx` 머리 주석이 "지우기, 복구, 지금 동기화가 모두 막힌다"고 적었다. 코드는 지우기와 복구만 막고 서버도 동기화 요청에서 그 작업을 막지 않는다. 주석을 코드에 맞췄다.
- (Minor 둘) `usePolledRead`가 캐시에서 되살린 값과 실패를 상태에 담지 않고 보이기만 했다. 다시 선 뒤 첫 읽기가 실패하면 캐시가 실패로 바뀌어 마지막으로 읽은 값을 잃었고, 캐시에 있던 실패 위에 실패가 이어지면 실패가 시작된 때가 새 시각으로 밀렸다. 렌더 도중에 캐시 결과를 상태로 옮겨 담게 고치고, 시험 둘(`다시 선 뒤 첫 읽기가 실패해도 지워지지 않는다`, `되살린 실패가 이어지면 시작된 때는 그대로다`)을 먼저 써서 빨강을 본 뒤 초록으로 만들었다. 변이 표의 8·9번 원문을 새 코드에 맞추고 10번(실패의 시작을 지금으로 바꾼다)을 더했다. 셋 모두 기대한 까닭으로 빨강이다.

남긴 것과 이유: 목록 응답이 원천마다 `find_active_source_job`을 더 부르는 것(복구 중이면 count도 하나 더)은 기존 모양이 원천마다 쿼리를 도는 것이고 원천 수가 한정돼 지금은 그대로 둔다(Minor).

다시 돌린 명령(고친 뒤): `pnpm -C web verify`(21개 파일, 839건), 변이 8·9·10, 두 변이 표의 `--check`가 초록이다.

밀어 준 주장으로 일지의 고친 문장 원문: "`testing/sourceServer.ts` 머리 주석: 본문이 있는 쓰기 응답(일시 중지, 다시 시작, 취소, 동기화 시작, 지우기, 복구)의 본문은 모두 생성 타입의 값이라 계약이 바뀌면 컴파일에서 깨진다." / "`SourceDetail.tsx` 머리 주석: 지우거나 복구하는 작업이 도는 동안에는 지우기와 복구만 막힌다(서버도 동기화 요청과 일시 중지에서는 그 작업을 막지 않는다)."

## 회고

후보 다섯을 냈다. 승인 둘(이 세션에서 반영 하나, 대기열 하나), 기각 셋, 넘김 0이다. 만료할 대기열 항목은 없었다(`tools/queue_open_rows.py`).

- 승인, 고침 · 주기 읽기 훅이 화면을 옮긴 직후 비어 있었다. 사건: 앞 티켓(10)의 단위 시험은 같은 캐시로 훅을 다시 세우는 경우를 보지 않아, 이 티켓의 e2e에서야 원천 화면이 "읽는 중"에서 멈췄다. 층: 시험과 변이로 고정했다(`usePolledRead.test.tsx` 넷, 변이 표 8·9·10). 되돌림: PR 하나. 이 세션에서 반영했고 티켓에 `회고 반영` 줄을 달았다.
- 승인, 더하는 것 · 화면 시험과 견본의 상태 값이 서버의 실제 모양과 거꾸로였다(지우기 요청에서 `deleted_at`이 채워지고 복구 요청에서 걷히는데 반대로 지었다). 셀프 리뷰 명세 축이 서버 코드를 읽고서야 짚었다. 검사로 옮길 길이 없어 `CODING_STANDARDS.md` 줄 후보로 대기열 `ui-fixtures-diverge-from-server-shape`에 1회차로 뒀다.
- 기각 · 손으로 `pytest`를 칠 때 `RAG_TEST_DATABASE_URL`이 없어 오류로 끝났다. `CLAUDE.md`의 검증 명령 줄과 `conftest.py`의 오류 문구가 이미 값을 알려 주고, 한 번 읽고 바로 고쳤다.
- 기각 · 응답의 칸 집합을 정확히 비교하는 서버 시험 둘이 `change` 칸을 더하자 빨개진 것. 검사 러너의 전체 pytest가 잡았고 그 자리에서 고쳤다. 이미 있는 검사가 제 몫을 했다.
- 기각 · 변이 표의 러너가 `.test.ts`를 못 찾아 한 바퀴를 더 돌린 것. 이미 있는 표(`web_session_mutations.toml`)의 러너 줄이 답이었고 한 번의 시행착오였다.

## 다음

- 티켓 20(원천 만들기와 설정 탭, 폴더 고르기, 연결 확인)이 이 화면의 머리 개수와 "원천 만들기" 단추를 더한다.
- 문서 화면(15)이 서면 원천 화면에서 그 원천의 문서로 가는 링크를 더한다.
