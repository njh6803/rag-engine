# admin 17: 문서 하나 다시 수집 · 2026-12-03

`next-session`이 낸 지시문으로 연 세션의 기록이다(Sonnet 5.5 / high). 시작 프롬프트는 `/implement .scratch/admin/issues/17-reingest-one-document.md`이고, 브랜치는 `feature/17-reingest-one-document`, 작업은 같은 이름의 워크트리다. 범위는 PR과 병합까지다.

## 한 것

- 서버: `POST /api/v1/admin/documents/{document_id}/reingest`를 더했다. 실패했거나 건너뛴 문서(전체 상태 `failed`, `skipped`)만 받아 202와 `{document, job_id}`를 돌려주고, 그 밖의 문서는 새 오류 코드 `document_not_retryable`로 409다. 지운 원천의 문서는 409 `source_deleted`다. 새 작업 종류는 없다. 문서의 세대를 올리고 상태를 `received`로 되돌리고 오류 코드와 건너뜀 사유를 비운 뒤 색인 작업(`index_document`)을 다시 넣는다. 동기화 중이어도, 일시 중지한 원천이어도 받는다. 유스케이스는 `app/reingest_document.py`이고, 문서 요약을 만드는 `admin_queries._report`는 재사용하려고 `document_report`로 공개했다.
- 계약: 오류 코드를 Problem Details 집합(서른여섯 코드)과 권한표(`permissions.py`의 `reingest_document`), 숫자를 적은 주석과 시험(오퍼레이션 45)에 더했다. `openapi.json`, 화면의 API 코드(`generated/openapi.ts`), 계약 타입 시험(`contract.test-d.ts`)을 다시 냈다. 요청 로그의 경로 틀은 라우터에서 자동으로 나오므로 코드를 고치지 않았고, 시험(`요청_로그에_경로의_틀만_남고…`)이 지킨다.
- 화면: 문서 화면 머리에 "다시 수집" 단추를 더했다. 실패한 문서는 주 단추, 건너뛴 문서는 보조 단추(그려 둔 보드의 doc-failed, doc-skipped)이고 다른 상태에서는 없다. 누르면 요청이 가는 동안 단추가 진행 표시로 바뀌고, 응답으로 받은 문서를 다음 읽기를 기다리지 않고 바로 화면에 둔다(`usePolledRead`에 `set`을 더했다). 409면 까닭을 알리는 알림을 띄우고 문서를 다시 읽는다. 알림은 문서가 이미 다시 수집할 수 없는 상태가 되면 걷는다.
- 시험: 앱 시험 10개(`test_reingest_document.py`), HTTP 왕복 시험 12개(`test_reingest_document_round_trip.py`), 화면 시험(`DocumentPage.test.tsx`의 "다시 수집" 묶음, `api/documents/index.test.tsx`의 요청 함수, `usePolledRead.test.tsx`의 "값을 직접 두기" 5개, 훅을 직접 부르는 `view.test.tsx`), 견본 `Reingesting`과 정답 사진(바뀐 8장, 새 4장). 변이 표 `.scratch/admin/probes/reingest_screen_mutations.toml`(9개).

## 알게 된 것

- 응답에 싣는 문서는 다시 넣은 작업 단위 안에서 읽어야 한다. 커밋한 뒤 따로 읽으면 그 사이에 작업자가 작업을 잡아 202의 문서가 `ingesting`으로 나갈 수 있어, 명세의 "곧바로 `waiting`"과 어긋난다(셀프 리뷰 명세 축 2번).
- SWR의 `mutate`로 둔 값은 그때 도는 읽기의 결과가 덮지 못한다(시험이 지킨다). 단 `set`과 읽기가 같은 밀리초에 끝나면 시각만으로는 순서를 가를 수 없어, 둔 값과 다른 값이면 나중에 둔 쪽이 이기게 했다.
- 변이 표를 처음 돌렸을 때 3번이 살아남았다. 단추가 요청 중에 막혀서 화면 시험의 두 번 누르기가 훅의 겹침 방어 코드를 재지 못했다. 훅을 직접 불러 겹친 호출을 보내는 시험(`view.test.tsx`)을 더해 잡았다.
- 변이 9번의 표지를 처음 `expected <div`로 적었는데 실제 단언 문구는 `expected <p class="text-body font-semibold"></p> to be null`이었다. 도구가 "기대 빨강, 결과 빨강, 표지 없음"으로 알려 줘서 고쳤다.

## 셀프 리뷰(`/code-review`)

범위: base `9022585`(`origin/dev`와 같다), 수정 파일 30개(정답 사진 PNG 8장 포함), 커밋 0개, 미추적 항목 소스 5개와 새 사진 4장. 표준 축(Sonnet / high)과 명세 축을 병렬로 돌렸다.

### 표준 축의 지적(Critical 없음, Major 없음)

수 주장(서른여섯 코드, 오퍼레이션 45)과 독스트링의 서술(잠금 순서, 세대)은 반례를 찾아 밀었으나 모두 맞았다.

1. [Minor] `usePolledRead.ts`의 `set` 주석 "지금 도는 읽기는 이 값을 덮지 못하고(SWR 이 그 읽기의 결과를 버린다)"는 시험이 없는 사실 주장이다.
2. [Nit] `known.at <= cached.at`로 바꾼 줄에 까닭 주석이 없다.
3. [Minor] `index.test.tsx`의 "409 는 코드를 가진 RequestFailure" 시험이 이름과 달리 `status`만 단언한다.
4. [Nit] `DocumentPage.test.tsx`의 "두 번 눌러도 요청은 하나만"은 이름이 훅의 겹침 방어를 말하지만 실제로는 막힌 단추를 잰다. `view.test.tsx`의 이름이 함수 이름과 반환값에 묶여 있다.
5. [Nit] `isReingestable`이 `export`인데 같은 파일에서만 쓴다.
6. [Nit] `DocumentPage.tsx`가 `describeFailure(reingest.failure)`를 한 JSX 안에서 두 번 부른다.
7. [Nit] `reingest_document.py` 독스트링의 "상태를 받은 상태로 돌리는 일만 더해"가 코드와 다르다(오류 코드와 사유도 비운다).

### 표준 축 반영

**고친 것.**

- 1: 시험 `읽기가 도는 중에 둔 값을 그 읽기의 결과가 덮지 못한다`를 더했다. 처음부터 초록이었다(SWR의 `mutate`가 도는 읽기보다 앞선다는 주석이 맞다는 증거다. 구현 뒤에 짠 시험이고 빨강을 보지 못했다).
- 2: 같은 밀리초에 실패와 성공이 겹치면 캐시의 성공이 이긴다는 한 줄 주석을 달았다.
- 3: 시험 이름을 "서버가 준 오류 코드를 가진"으로 고치고 `problem.code`가 `document_not_retryable`인지도 단언한다.
- 4: 화면 시험의 이름을 "단추가 막혀 있어 두 번 눌러도"로 고쳤다. `view.test.tsx`의 이름은 훅 직접 시험이라는 성격을 그대로 두었다(남긴 것 참고).
- 5: `isReingestable`의 `export`를 뺐다.
- 6: `describeFailure`를 한 번만 불러 변수에 담는다.
- 7: 독스트링을 "세대와 작업은 `requeue_locked_document`가, 상태와 오류 코드와 사유를 비우는 일은 이 유스케이스가 한다"로 고쳤다.

**남긴 것과 이유.**

- 4의 나머지. `view.test.tsx`는 `describe("useReingestDocument")`처럼 함수 이름이 든다. 그 파일은 화면 밖에서 훅을 직접 부르는 시험이라고 머리에 적었고, `hooks/useDebouncedValue.test.tsx`도 `describe("useDebouncedValue")`로 같은 꼴이다.
- 짚어 둔 것. 쓰기 유스케이스가 읽기 모델 `document_report`로 재시도 가능 여부를 가르는 것은 `_report`를 공개로 올린 재사용이다. 보고자도 Feature Envy로 보기 약하다고 했다. 오류 코드를 더할 때 네 파일에 흩어지는 것은 이 저장소가 감수한 방식이다.

### 명세 축의 지적(티켓의 체크박스 일곱 모두 구현됨, Major 없음)

1. [Minor] 명세 "가져온 문서의 파일을 지운 뒤" 줄의 "다음 동기화가 그 문서를 지운다"를 시험이 보지 않는다. 시험 폴더에 파일이 하나뿐이라 지우면 빈 목록 보호에 걸려 뒷 절이 증명되지 않았다.
2. [Minor] 명세 "202이고 곧바로 `waiting`"인데 응답용 문서를 커밋 뒤 별도 작업 단위에서 읽어, 그 사이 작업자가 잡으면 `ingesting`이 나갈 수 있다.
3. [Nit] 마지막 줄("넣은 뒤 작업자가 돌기 전에 지운 문서")을 HTTP 시험은 `work() == 0`만 본다. 작업이 지워진 문서를 만나 끝나는 동작은 앱 시험이 맡는다.
4. [범위] 공용 `usePolledRead`의 실패 걷기 규칙(`<` → `<=`)과 같은 밀리초의 값 규칙을 바꿨다. `ParsedContentPanel.stories.tsx`도 고쳤다.
5. [틀림] `skipped` 문서의 단추가 그림(`doc-skipped.dc.html:32`)과 달리 주 단추다.
6. [참고] 409로 거절된 뒤 알림이 다음 시도까지 남는다. "파싱부터 다시"는 실제로는 저장된 파싱 결과를 재사용하는 길이 있다. 가져온 문서가 `source_changed`로 실패한 뒤 파일이 바뀌어도 다시 수집은 옛 해시라 같은 코드로 실패한다.
7. [교차] 동시에 두 번 다시 수집, 원천·문서 지우기와 복구, 옛 작업자는 막힌다. 동기화와 겹치면 색인 상태가 `failed`인 채라 동기화의 `_settle_unchanged`가 세대를 또 올리고 기록의 `failed` 수에 센다(숫자가 과장될 수 있다). 재색인 중 건설 중인 판에는 `pending`을 쓰지 않아 다시 수집한 문서가 채워지기 전에 판이 전환될 수 있다(일시적 누락).

### 명세 축 반영

**고친 것.**

- 1: 왕복 시험에 남는 파일(`남는.pdf`)을 두고, 원본을 지운 뒤 다시 수집한 문서가 다음 동기화로 지워지는지(`deleted`, `deleted_at`이 참)까지 본다. 처음부터 초록이었다(명세의 서술이 맞았다).
- 2: 돌린 뒤의 문서(`DocumentReport`)를 다시 넣은 작업 단위 안에서 읽어 `DocumentReingested.report`로 돌려주고, 핸들러는 그것으로 응답한다. 새로 넣은 작업을 작업자가 그 사이에 잡아도 응답은 대기다(이 문장은 처음에 "상관없이 대기"라고 썼다가 PR 직전 리뷰가 앞선 작업이 아직 도는 길에서 틀림을 짚어 고쳤다. 그 길에서는 `수집 중`이다. 아래 "PR 직전 리뷰" 1). 복구(`restore`) 핸들러는 같은 경주를 주석으로 인정한 채 두었다(이 티켓의 몫이 아니다).
- 5: `failed`는 주 단추, `skipped`는 보조 단추로 가렸다. 정답 사진 둘(`failed`, `skipped`)을 다시 냈다.
- 6의 서술. 모듈 독스트링을 "처음 단계부터 다시 거치게 한다. 내용 해시와 파서 버전이 같고 저장된 파싱 결과가 있으면 그 결과를 다시 쓴다"로 고쳤다(`index_document._ensure_parsed`가 근거다).

**남긴 것과 이유.**

- 3. 삭제가 대기 중인 작업을 지우므로 HTTP 경로에서는 작업이 문서를 만나는 순간이 없다. 그 동작은 작업을 먼저 꺼낸 앱 시험이 고정한다(명세 "다시 수집"이 요구한 것은 동작을 시험으로 고정하는 것이다).
- 4. `usePolledRead`의 두 규칙은 `set`이 같은 밀리초에 읽은 값과 겹쳐도 나중 값이 이기게 하려는 것이다(시험 둘이 지킨다). `ParsedContentPanel.stories.tsx`는 `DocumentHeader`의 새 필수 속성 때문에 고칠 수밖에 없었다.
- 6의 나머지. 409 뒤에는 문서를 다시 읽어 지금 상태를 보이고 알림은 까닭을 설명하므로 남긴다. `source_changed` 뒤의 단추는 명세가 허용한 동작이다(복구는 동기화).
- 7. 동기화 기록의 `failed` 수 과장과 건설 중인 판의 일시적 누락은 막힘이 아니다. 둘 다 명세 축이 코드를 읽어 낸 서술이고 시험으로 재 보지 않았다. 색인 상태를 `failed`인 채 두는 것은 `requeue_locked_document`를 쓰는 수집 API와 동기화의 재시도도 같다고 보아, 이 티켓에서 고치지 않고 다음 절에 적는다.

## PR 직전 리뷰

범위: base `9022585`(`origin/dev`와 같다), 수정 파일 31개(정답 사진 8장 포함), 커밋 0개, 미추적 항목 소스 5개(일지 제외)와 새 사진 4장.

**CodeRabbit CLI는 돌리지 못했다.** `coderabbit-review` 에이전트가 설치(0.7.5)와 로그인을 확인했고(`Plan: Free`, `Seat: not assigned`), `coderabbit review --agent --include-untracked`를 불렀으나 권한 분류기가 `Sensitive Information Leakage`(코드를 외부 서비스로 보내는 일)로 거절했다. 이 명령은 `.claude/settings.json`의 허용 규칙(`Bash(coderabbit review --agent --include-untracked)`)과 글자까지 같다. 에이전트는 우회하지 않았고 CodeRabbit의 지적은 0건이다. 이 막힘은 열린 항목 `coderabbit-cli-allow-rule-missing`(사람 몫)이 이미 다루고 있어 회차를 더하지 않았다(아래 `## 회고`). 에이전트는 CLI 대신 코드를 직접 읽어 보고를 냈고(아래 1), 본 세션이 `bug-perf-review` 에이전트(아래 2)와 내장 `/security-review`(아래 3)를 돌렸다. 에이전트는 PostgreSQL이 없는 환경이라 DB가 필요한 시험과 변이는 돌리지 못했다고 밝혔다(`ruff`와 계약 시험 44개는 통과). 이 PR은 변경 파일이 많아 CodeRabbit 봇의 한도(100개)도 넘을 수 있다.

### 1. `coderabbit-review` 에이전트가 직접 읽어 낸 것(Critical·Major 없음, Minor 넷)

- [Minor, 고쳤다] 독스트링(`reingest_document.py`의 `DocumentReingested`)과 핸들러 주석이 응답 문서를 "틀림없이 대기"라고 적었다. 동기화의 재시도(`_settle_unchanged`)는 문서 상태를 그대로 두고 작업만 다시 넣으므로, 그 작업을 작업자가 잡아 도는 동안 운영자가 누르면 `has_running_job`이 참이라 응답이 `수집 중`이다. 동작은 안전하다(새 세대가 옛 작업의 쓰기를 버린다). 어긋난 것은 서술이어서 두 문장을 대기이거나 앞선 작업이 아직 도는 중이면 수집 중이라고 고쳤다(에이전트가 낸 제안의 뜻이고 글자는 코드 쪽 문장을 따랐다). 이 틀린 문장은 셀프 리뷰 반영(명세 축 2번)에서 내가 새로 쓴 것이다.
- [Minor, 고쳤다] 요청 로그가 경로의 틀을 찾는 목록은 라우터를 통째로 넘겨서(`app.py`) 자동으로 들지만, `/documents/{document_id}/reingest`의 틀이 `http_request` 로그에 남는지 보는 시험이 없었다(`chunks`와 `content`만 있다). 왕복 시험에 `요청_로그에_경로의_틀만_남고_문서_식별자는_남지_않는다`를 더했다(처음부터 초록이다).
- [Minor, 고쳤다] 이 일지의 수(수정 파일 30개, 미추적 소스 5개)가 그 뒤 작업 트리(수정 31개, 소스 6개)와 달랐다. 셀프 리뷰 절은 리뷰 시점의 범위라 그대로 두고, 이 절과 "한 것"의 수를 `git status`와 시험 출력에서 다시 세어 적었다.
- [Minor, 고쳤다] 409로 거절된 뒤 알림이 남는 문제는 내가 셀프 리뷰에서 "까닭 문구가 설명한다"며 남겼는데(위 명세 축 6), 아래 2의 첫 지적이 같은 자리를 다시 냈고 그때 고쳤다.
- 밀어 보고 맞다고 한 것: 주석과 시험의 SWR 서술(도는 읽기가 `set`의 값을 덮지 못한다), 독스트링의 파싱 결과 재사용(`_ensure_parsed`, `_is_reusable`), 문서 행을 잠근 뒤 상태를 읽는다는 것, 잠금 순서(`index_document`와 같아 교착 길이 없다), 왕복 시험 주석(`_guard_empty_list`), 변이 표 머리 주석, 권한표·Problem 코드 서른여섯·`OPERATION_COUNT = 45`의 일치.
- 짚고 남긴 것: 동기화가 도는 중에 누르는 시험은 없다(일지의 "동기화와 겹침"이 이 길이고 이 티켓에서 고치지 않기로 했다). 문서 행이 잠그는 사이에 사라지면 `RuntimeError`(500)인데, 에이전트는 영구 삭제가 `purged_at`을 세우는 방식이라 닿기 어려워 보인다고 했다(재현하지 않았다). 시험은 없다. `set`의 `at`이 클라이언트 시계라 시계가 뒤로 가면 `<=` 판정이 어긋날 수 있으나 한 탭 안의 일이라 지적으로 올리지 않았다.

### 2. `bug-perf-review`(기준 `origin/dev`, 범위 약 40개, 코드를 돌려 재현하지는 않았다고 밝혔다): Critical·Major 없음, Minor 셋, 보류 하나

1. [Minor, 고쳤다] 실패 경고가 상태가 바뀐 뒤에도 남는다. 운영자 A가 실패한 문서 화면을 열어 두고 B가 먼저 다시 수집해 문서가 성공이 되면, A가 단추를 눌러 409를 받고 "다시 수집하지 못했습니다"가 뜬다. 문서는 색인됨이라 단추가 없어 경고를 닫을 길이 없다. `DocumentPage`가 지금 문서가 다시 수집할 수 있는 상태(`isReingestable`)일 때만 경고를 보인다. 시험 `거절된 뒤 다시 읽은 문서가 이미 성공이면 닫을 길 없는 경고를 걷는다`는 고치기 전의 코드로 빨강을 확인하지는 못했고(코드를 먼저 고쳤다), 대신 변이 9번(조건을 되돌리면 빨강)이 이 시험을 지킨다.
2. [Minor, 남긴다] `RequestFailure`가 아닌 예외를 훅이 다시 던지고 `void run()`이 받지 않아 처리되지 않은 거절이 된다. 요청 함수가 모든 실패를 `RequestFailure`로 감싸서(`unreachable()`) 지금 길로는 닿기 어렵고, 증상은 단추가 조용히 풀리는 것뿐이다. 보고자도 허용할 수 있는 수준이라 했다.
3. [Minor, 남긴다] `document_report`를 한 작업 단위 안에서 두 번 부른다(재시도 가능 여부 판정, 돌려줄 문서). 둘 다 지식베이스와 판마다 읽어서 잠금을 쥔 시간이 길어질 수 있다. 지식베이스 수가 적고 문서 목록 경로가 같은 읽기를 쓴다고 보고자가 적었다. 시간을 재지는 않았다. 첫 판정을 가벼운 판으로 바꾸는 것은 읽기 모델(`admin_queries`)을 건드리는 일이라 이 티켓에서 하지 않는다.
4. [보류, 남긴다] `usePolledRead.set`이 `keyText`를 닫는데 SWR의 묶인 `mutate`가 호출 시점의 현재 키로 쓰는지는 보고자가 소스로 확인하지 못했다. `set`을 쓰는 곳은 문서마다 `Content key={id}`로 다시 서는 문서 화면뿐이라 지금은 닿지 않는다. 다른 화면이 `set`을 쓰기 시작하면 그때 `web/node_modules/swr`의 구현을 본다.
5. 밀어 보고 오탐으로 닫은 것: 같은 연결의 같은 작업 단위라 `documents.get`이 자기 쓰기를 본다, 문서를 옮기면 훅 상태가 새로 선다, 같은 밀리초 분기가 무한 루프를 만들지 않는다. 참고로 성공하면 단추가 사라져 포커스가 body로 가는 것을 적어 두었다.

### 3. 내장 `/security-review`: 확신 8 이상의 지적 없음

새 경로는 `_OPERATE_BY_ANY`(쿠키는 운영 권한, 토큰도 받는 줄. 같은 줄을 `restore_document`와 `get_document`도 쓴다)로 권한표에 들었고 reader 토큰은 403이다(왕복 시험 `test_reader_토큰은_403이다`). 요청 본문이 없고 경로의 문서 식별자는 UUID로 파싱된다. 요청 로그에는 경로의 틀만 남는다. 화면은 서버가 준 글을 글자로만 그린다.

### 판정과 반영

- 고친 것: 위 1의 셋(응답 서술 두 곳, 요청 로그 시험, 일지의 수)과 2의 1번(경고 잔존, `DocumentPage.tsx`와 시험 하나, 변이 9번. 1의 넷째와 같은 자리다).
- 남긴 것: 위 1의 "짚고 남긴 것"(동기화 중 시험, 행이 사라지는 500, 시계)과 2의 2·3·4번. 이유는 각 줄에 적었다. 받는 쪽은 없다(막힘이 아니고 지금 길로 닿지 않는다).

**다음 층에 밀 주장(이 절에서 새로 쓴 사실 문장).**

- 일지: "요청 로그의 경로 틀은 라우터에서 자동으로 나오므로 코드를 고치지 않았다."
- 일지: "`set`을 쓰는 곳은 문서마다 `Content key={id}`로 다시 서는 문서 화면뿐이다."

## 검사

(아래는 커밋 전에 손으로 친 것이다. 커밋이 부르는 pre-commit의 결과는 커밋 뒤에 PR 본문에 적는다.)

- `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run lint-imports`: 모두 초록.
- `pnpm -C web verify`: 초록(시험 1207개, 파일 39개). `pnpm -C web test:storybook`: 초록(348개, 파일 68개). 사진 비교 `pnpm -C web visual:admin -g documentheader`: 18개 초록(`failed`, `skipped`, `reingesting` 등 문서 머리 견본이 1280·320 폭, 밝은·어두운 모드).
- 변이 검사: 표 9개 모두 표지와 함께 기대한 대로 빨강. 처음 돌린 표에서 3번이 살아남아 훅을 직접 부르는 시험을 더했고, 9번의 표지는 첫 줄이 실제 단언 문구와 달라 고쳤다. 이 PR이 `DocumentPage.tsx`와 `usePolledRead.ts`의 줄 모양을 바꿔 다른 표 둘의 원문이 어긋났다(`document_view_mutations.toml`의 12번, `source_screen_mutations.toml`의 8번). 첫 커밋 시도가 막혀 원문을 지금 모양에 맞추고 두 변이를 다시 돌려 빨강을 확인했다. `--check`로 세 표의 원문(변이 12, 12, 9)이 한 번씩 있음을 본다.
- 파이썬 전체 시험: `uv run pytest -q -x -n 4`가 6539개 통과, 경고 1개(1225초). 10분 제한을 넘겨 백그라운드로 돌렸다. 이 실행은 독스트링·주석·왕복 로그 시험을 고친 뒤에 시작했고 그 뒤 소스는 바꾸지 않았다. 일지의 회고 절과 대기열 파일은 이 실행 뒤에 고쳤으므로 그 파일을 보는 저장소 상태 시험은 커밋이 부르는 pre-commit이 다시 본다. 커밋이 부르는 pre-commit의 전체 검사 결과는 커밋 뒤 PR 본문에 적는다.

## 회고

후보 일곱을 냈다. 판정은 승인 5(기존 항목 넷에 회차를 더하고 새 항목 하나), 기각 2, 넘김 0이다. 넘긴 것이 없어 사용자에게 묻지 않았다. 새 항목을 쓰기 전에 `queue_open_rows.py --search`로 같은 일을 다룬 항목을 찾았다(`coderabbit`, `분류기`, `journal-counts`, `새로.쓴.사실.문장`, `reentry`, `알림.*남`). 만료할 항목은 없었다.

1. **일지의 수가 이후 편집으로 낡았다: 승인(`journal-counts-stale-after-late-edits`의 2회차).** 사건은 이 세션에서 났다. 일지가 적은 수정 파일 30개와 미추적 소스 5개가 그 뒤 편집으로 31개와 6개가 되었는데 다시 대 보지 않았고 `coderabbit-review`가 짚었다. 셀프 리뷰 절의 수는 리뷰 시점의 범위라 틀리지 않았으나 같은 일지의 다른 수는 낡았다. 층은 지침(수는 자유 서술이라 검사로 옮길 길이 없다)이고 열린 항목이 이미 그 처방을 든다. 다섯 번째에 반영한다.
2. **리뷰를 반영하며 새로 쓴 응답 서술이 앞선 작업이 도는 갈래에서 틀렸다: 승인(`review-fix-sentence-overstates-adr`의 5회차).** 사건은 이 세션에서 났다. 셀프 리뷰 명세 축 2번을 고치며 "작업자가 잡는 시점과 상관없이 응답이 대기다"를 독스트링, 핸들러 주석, 일지에 새로 썼는데, 동기화의 재시도가 문서 상태를 그대로 둔 채 넣은 작업이 도는 동안 눌리면 `수집 중`이다. `coderabbit-review`가 `has_running_job`을 따라가 잡았다. `code-review` 6단계 1의 새로 쓰는 문장은 근거를 끝까지 열고 쓴다는 지침을 어긴 사건이라 회차로 센다. 5회차에 이르러 chore 배치 조건이다. 이 PR이 화면 구현이라 스킬을 고치는 일은 chore로 묶는다(앞 회고의 `handoff-receiver-unwritten-at-implement`와 같다).
3. **화면 시험을 구현 뒤에 써서 처음부터 초록이었다: 승인(`surface-tests-after-implementation`의 8회차).** 사건은 이 세션에서 났다. 서버 시험은 구현 전에 빨강을 봤으나 화면 시험(`DocumentPage.test.tsx`, `usePolledRead.test.tsx`)은 구현 뒤에 써서, 변이 표로 빨강을 확인했고 처음 돌린 표에서 3번이 살아남았다. 항목의 처방(구현 전에 표면 시험을 쓰고 빨강을 한 번 본다)을 어긴 사건이다. 이미 7회차라 chore 배치 조건에 닿아 있다.
4. **거절된 쓰기 동작의 알림이 동작이 불가능해진 뒤에도 남는다: 승인(새 항목 `write-failure-alert-outlives-action`, 1회차).** 사건은 이 세션에서 났다. 다시 수집이 409로 거절된 뒤 문서가 이미 성공이 되면 단추는 사라지고 알림만 남아 새로고침 전까지 닫을 길이 없었다. 셀프 리뷰는 "까닭 문구가 설명한다"며 남겼고 PR 직전 리뷰 둘이 다시 냈다. 리뷰가 잡도록 둔 기준 목록(`CODING_STANDARDS.md`)에 이 판단이 없었으므로 회차로 센다. 층은 `CODING_STANDARDS.md`의 줄이다(판단 기준이라 검사로 옮길 길이 없다). 더하는 것이라 다섯 번째에 반영한다. 같은 쓰기 화면의 `submit-reentry-guard-unstated`와 함께 올릴 후보다.
5. **`review-report-journal-lag`의 16회차: 승인.** 사건은 이 세션에서 났다. PR 직전 리뷰 두 보고(`coderabbit-review`, `bug-perf-review`)가 온 뒤 일지로 옮기기 전에 컨텍스트가 압축되어, 압축 요약만으로 일지의 PR 직전 절을 쓰기 시작했다. 그 초안은 `coderabbit-review`의 직접 읽기 지적을 본 세션이 읽은 것처럼 적었고 지적 넷의 내용도 요약에 없었다. 세션 기록을 열어 원 보고와 대 보고서야 출처와 지적을 바로잡았다. 잃은 판정은 없다. 항목이 말하는 보고 직후에 압축이 끼는 갈래(10회차)와 같다.
6. **CodeRabbit CLI가 허용 규칙과 글자까지 같은 명령도 거절당했다: 기각(회차를 더하지 않는다).** 열린 항목 `coderabbit-cli-allow-rule-missing`(사람 몫)이 같은 일을 다루고 이미 2회차까지 있다. 사람 몫은 다시 보아도 회차를 더하지 않는다. 사용자가 `Bash(coderabbit review:*)`를 더할지, 더하지 않고 `coderabbit-review.md`를 대체 둘로 곧바로 가게 고칠지 정하는 것이 남아 있다(최종 보고에서 알린다).
7. **변이 표의 9번 표지가 실제 단언 문구와 달랐다, 고친 코드를 겨누던 다른 변이 표 둘의 원문을 커밋 전에 보지 않았다, 저장소 안에 로그 파일을 만들었다, 훅이 복합 명령과 `cd`를 거절했다: 기각.** 변이 도구가 "표지 없음"으로 그 자리에서 알렸다. 첫 커밋 시도는 pre-commit의 변이 표 검사(`mutate.py --staged`)가 `document_view_mutations.toml`과 `source_screen_mutations.toml`의 원문이 어긋났다며 막았고(`implement`의 "고친 코드를 겨누던 변이 파일을 `--check`로 본다"를 내가 놓쳤다), 그 자리에서 원문을 고치고 두 변이를 다시 돌려 기대대로 빨강을 확인했다. 닫힌 항목 `mutation-rerun-after-code-fix`는 원문은 맞는데 결과만 거짓이 되는 다른 사건이라 잇지 않았다. 로그 파일은 만들자마자 지웠고(`.scratch/prettier.log` 등. 스크래치 폴더에 쓰도록 바꿨다), 훅이 그 자리에서 막았다.

승인된 것은 모두 이 세션에서 반영하지 않았다. 항목의 처방이 스킬·지침을 고치는 일이어서 chore가 묶어 반영한다(`review-fix-sentence-overstates-adr`와 `surface-tests-after-implementation`은 이미 chore 배치 조건이다).

## 다음

- 막힌 것이 없는 `ready-for-agent` 티켓은 18(원본 탭과 PDF 보기)과 22(독립 실행 설치의 관리 화면 포트)다(앞 일지 `2026-12-03-0041-admin-token-screen.md` 기준이고 이 세션이 17을 끝낸다). 11(계정과 비밀번호 화면, PR 148)과 14(검색 시험, PR 149)는 이 세션과 나란히 열려 있다. 23(인수 장면)은 11, 12, 14, 17, 18, 22가 끝나야 한다.
- 18은 같은 문서 화면(`DocumentPage`, `DocumentHeader`)과 Problem Details 코드 집합과 `openapi.json`을 고친다. 이 PR을 병합한 뒤 `origin/dev`를 합쳐 충돌을 풀고, 문서 머리의 단추 자리와 오류 코드 수(서른여섯)를 다시 대 본다.
- 이 PR의 병합은 11과 14가 같이 고치는 `AdminNav.tsx`, `format/time.ts`, `contract.test-d.ts`, `generated/openapi.ts`, `openapi.json`, 정답 사진과 겹친다. 먼저 병합하는 쪽이 아니면 `origin/dev`를 합쳐 충돌을 푼다.
- 이 티켓에서 고치지 않은 것(위 셀프 리뷰·PR 직전 리뷰의 "남긴 것"): 동기화와 겹칠 때 동기화 기록의 `failed` 수가 과장될 수 있고(`_settle_unchanged`가 세대를 또 올린다), 재색인 중 건설 중인 판에는 `pending`을 쓰지 않아 다시 수집한 문서가 채워지기 전에 판이 전환되면 일시적으로 빠질 수 있다(둘 다 코드를 읽어 낸 것이고 재 보지 않았다). `document_report`를 한 작업 단위에서 두 번 부른다. 훅이 `RequestFailure`가 아닌 예외를 다시 던져 `void run()`이 처리되지 않은 거절로 남는다. `usePolledRead.set`이 키를 닫는 방식은 다른 화면이 `set`을 쓰기 시작하면 SWR 구현과 대 본다.
- 사용자 결정 대기: CodeRabbit CLI의 허용 규칙을 넓힐지(열린 항목 `coderabbit-cli-allow-rule-missing`). 이번 PR에서도 같은 명령이 거절당해 직접 읽기와 `bug-perf-review`, `/security-review`로 갔다.
- 회고가 올린 chore 배치 조건: `review-fix-sentence-overstates-adr`(5회차), `surface-tests-after-implementation`(8회차)과 이미 5회차를 넘은 항목들. 두 항목은 같은 대상 파일(`.claude/skills/code-review/SKILL.md`, `.claude/skills/implement/SKILL.md`)을 고친다.
