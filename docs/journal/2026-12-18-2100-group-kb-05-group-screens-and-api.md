# group-kb 05: 그룹을 화면에서 생성·수정·삭제한다 · 2026-12-18

`group-kb` 기능의 다섯째 티켓(`.scratch/group-kb/issues/05-group-screens-and-api.md`)을 구현한 세션의 기록이다(Sonnet 5.5). 브랜치는 `feature/05-group-screens-and-api`이고 기준은 `origin/dev`다. 형제 세션 `group-kb-04`(지식베이스 색인을 소속에 맞추는 작업)와 같은 시기에 돌았고 같은 파일을 건드리지 않게 나눴다. 세션을 시작한 쪽의 지시로 PR과 병합까지 이어서 한다.

## 한 일

- 이름 규칙(`domain/resource_names.py`): NFC 정규화, 앞뒤 공백 떼기, 이어진 공백 줄이기, 1~50자, 제어 문자와 UUID 읽기가 받아들이는 글자 거부, 대소문자를 가리는 겹침 판정(`Sales`와 `sales`는 다른 이름), 설명 500자 이하.
- 관리 API 경로 넷(`server/admin_group_api.py`): `create_group`(201), `get_group`, `update_group`(보낸 칸만 고침), `delete_group`(204). 권한 표에 줄을 더했고 계약 파일과 웹 API 코드를 다시 만들었다(오퍼레이션 67개, `OPERATION_COUNT`).
- 삭제(`app/admin_groups.py`): 비어 있을 때만 지운다. 남은 것이 있으면 409 `group_not_empty`에 수 넷과 `retention_ends_at`을 싣고, 기본 그룹은 409 `group_protected`다. 삭제 기록 행은 기본 그룹으로 옮기고 소속도 함께 지운다. 새 오류 코드 셋은 `domain/errors.py`와 화면의 코드 표(`api/failure/messages.ts`)에 같이 있고 `messages.test.ts`가 계약과 맞대 본다.
- 행 잠금: 삭제는 그룹 행을 `FOR UPDATE`로, 그룹을 골라 쓰는 쪽(수집, 원천 만들기 등)은 `FOR SHARE`로 잡는다. 순서는 원천, 그룹, 문서, 지식베이스, 작업이다.
- 화면: `/groups`(목록, 생성·수정·삭제 창, ⋯ 메뉴), `/groups/{UUID}`(정보, 든 지식베이스, 문서와 원천, 설정 저장, 삭제), 없는 UUID 안내(`GroupNotFound`), 탐색의 "그룹"(문서 다음, 검색 시험 앞), `CopyUuid`(복사 단추, 클립보드가 없거나 거절하면 직접 고르는 안내). 삭제는 `pages/GroupDelete.tsx` 하나가 목록과 상세 두 화면의 순서(조회 → 거부 창 또는 확인 창, 확인 창에서 409를 받으면 거부 창으로 전환, 404면 "이 그룹이 삭제되었습니다" 문장)를 맡는다.
- 문서 목록: 그룹 열, 그룹 거르기(값은 UUID, 이름이 보임), 주소 질의 `?group=UUID`를 읽고 쓴다(`history.replaceState`, UUID 모양이 아니면 무시). 문서 하나 화면의 사실 칸 맨 앞에 그룹 링크를 더했다.
- 파일 올리기 창: 그룹 칸(첫 선택은 기본 그룹, 기본 그룹 옆 "(기본)"), 어느 지식베이스에도 들지 않은 그룹이면 칸 아래 경고, 올리는 동안은 칸을 잠근다. 요청은 그룹 UUID를 수집 API의 `group` 칸에 싣는다. 그룹 목록을 아직 못 읽었으면 `group`을 싣지 않아 서버가 기본 그룹에 넣는다.
- 시험: 이름 규칙 표, 응용·어댑터(잠금 포함), 서버(경로 넷의 성공과 실패, 권한), 화면 단위(`GroupsPage`, `GroupPage`, `DocumentsPage`의 그룹 열·거르기·올리기 그룹 칸, `DocumentPage`, `CopyUuid`, `format/groups`, 가짜 서버 `testing/groupServer.ts`), 스토리(`GroupsView`, `GroupDetailView`, `GroupDialogs`, `CopyUuid`와 기존 `UploadDialog`, `DocumentFilters`, `DocumentHeader`).

## 확인한 것

- 사진 비교의 폭: 티켓은 "375 폭"이라 적었지만 이 저장소의 사진 비교는 창 두 벌(1280, 320)이다(`web/apps/admin/.storybook/viewports.ts`). 그룹 하나 화면은 한 열이라 좁은 창(320)의 사진이 그 몫을 맡는다. `stories.visual.ts`는 스토리를 저절로 찍어서 새 스토리만 더하면 되고 파일은 고치지 않았다.
- "수집이 먼저 쥐고 삭제가 기다리는" 잠금 시험은 문서의 그룹 외래 키가 이미 키 잠금을 걸어서 `FOR SHARE` 줄이 없어도 통과한다. 그래서 그 시험은 줄의 유무가 아니라 결과(삭제가 기다렸다가 `group_not_empty`로 끝나는 것)를 본다.
- 문서 목록의 그룹 거르기를 되돌릴 때(모든 그룹) 같은 거르기는 앞서 읽은 결과를 다시 써서 요청이 가지 않는다. 시험은 요청 수가 아니라 주소의 질의와 선택값으로 본다.

## 셀프 리뷰

범위: base `346e673a`(origin/dev와 같다), 변경 파일 505개(사진 580장과 생성 파일 둘 포함), 커밋 0개, 소스 미추적 파일 약 40개(일지, 새 서버·시험·화면 파일). 표준 축(sonnet·high)과 명세 축을 나란히 돌렸다.

**표준 축.** 확정 아홉, 판단(냄새) 여럿.
- 고친 것:
  - 기존 시험 `test_admin_source_folders`의 그룹 목록 칸 집합 단언이 새 칸 셋(`knowledge_bases`, `document_count`, `source_count`)을 몰라 빨강이었다. 칸 집합을 고쳤다.
  - `delete_group`의 409 응답을 `GroupNotEmptyProblem` 하나로 선언했는데 `group_protected`의 본문에는 수 칸이 없다. 모델을 `GroupNotEmptyProblem | ProblemDetails`의 합집합으로 선언하고, 계약 시험의 예외표(`EXTENDED_PROBLEMS`)를 합집합(`anyOf`)을 기대하게 바꿨다. `openapi.json`과 웹 API 코드를 다시 만들었다.
  - 가짜 서버(`testing/groupServer.ts`)의 `sameName`이 대소문자를 가리지 않았다. 명세는 "대소문자는 가린다(`Sales`와 `sales`는 다른 이름이다)"이고 서버도 그렇다. 앞뒤 공백만 떼고 글자가 같은지 본다. 일지의 같은 문장도 고쳤다.
  - 틀린 주석 셋: `readGroups`("이름 순이 아니라 서버가 준 차례"는 거짓이다. 서버가 이름 순으로 준다), `defaultGroupOf`("원천 만들기 창이 쓴다"는 거짓이다. `SourceCreateForm.effectiveGroup`이 자기 로직을 가진다), `CopyUuid`("그룹과 지식베이스 화면이 함께 쓴다"는 아직 없는 화면의 말이다).
  - 잠금 시험 둘의 이름이 내부 상태(그룹 행을 쥔 동안)를 말했다(CODING_STANDARDS "테스트 이름"). 보이는 동작("삭제가 끝나기 전에 들어온 수집은…", "수집이 끝나기 전에 들어온 삭제는…")으로 바꿨다.
  - Middle Man 둘(`api/folders`가 `readGroups`를, `hooks/queries/sources/folders`가 `useGroups`를 다시 내보냈다)을 지우고 `SourceCreatePage`, `SourceCreateForm`, `folderServer`가 직접 가져오게 했다.
- 남긴 것:
  - `Catalog.list_groups`(포트, 어댑터, 전용 시험)는 이제 REST 경로가 쓰지 않는다. 지식베이스 생성에 그룹을 넣는 06이 같은 조회를 다시 쓸지 정해지지 않았고, `ports.py`와 `catalog.py`는 형제 세션 04도 고치는 파일이라 이 PR에서 지우지 않았다.
  - 중복 몇 개(`RequestError(GROUP_NOT_FOUND, …)` 네 곳, 이름·설명 두 칸의 타입 셋, `_document_numbers`와 `_source_numbers`, 수 넷이 여러 모델을 따로 다니는 것, `retention_ends_at`을 `GroupUsage`의 메서드로 두는 것)는 이 티켓의 요구가 아니라 두었다. 칸이 하나 더 늘 때 같이 묶는다.
  - 서식 문자(U+200B 등)만 든 이름이 통과한다. 명세는 제어 문자만 거절한다고 적었고 서식 문자는 침묵한다.

**명세 축.** Critical 둘, Major 하나, 나머지는 (d)·(a)·(b)에서 나왔다.
- 고친 것:
  - Critical, `tests/domain/test_errors.py`의 `SPEC_PROBLEM_CODES`가 46개 그대로라 새 코드 셋이 빠져 두 시험이 빨강이었다. 셋을 더하고 시험 이름을 "마흔아홉"으로 고쳤다. 앞서 이 이름을 "다른 뜻의 이름"이라며 두었던 판단이 틀렸다.
  - Critical, 보고가 본 `openapi.json`은 409 모델을 합집합으로 바꾸기 전의 중간 상태였다. 지금은 다시 내보냈고 시험이 같은지 본다(커밋 전 pre-commit이 판정한다).
  - Major, 409 응답이 `group_protected`의 본문을 거짓으로 선언했다(위 표준 축 둘째 항목과 같은 수정).
  - (d) 올리기 창에서 고른 그룹이 그사이 삭제돼도 요청이 그 UUID로 가 계속 404였다. 고른 그룹이 목록에 없으면 고르지 않은 것으로 보아 기본 그룹을 쓴다(`DocumentsPage`의 `chosenGroup`). 목록을 다시 읽은 뒤의 올리기를 시험으로 본다.
  - (d) 그룹 하나 화면은 처음 읽을 때만 404를 안내 화면으로 바꿨다. 화면을 연 사이 삭제되면 낡은 값과 읽기 실패 알림만 보였다. 이제 다시 읽다 404를 받으면 어느 때든 "그룹을 찾을 수 없습니다" 화면이다. UUID 모양이 아닌 주소는 서버에 묻지 않고 같은 화면을 보인다(서버가 422로 답하던 것). 시험 둘을 더했다.
  - (a) 서버 시험이 원천 수를 HTTP로 보지 않았다. 새 파일 `tests/server/test_admin_group_source_counts.py`가 가져오는 원천만 세는 것, 밀어 넣는 원천이 어느 그룹에도 세지 않는 것, 지운 뒤 보관 중인 원천이 따로 세지고 그룹 삭제를 `group_not_empty`로 막는 것을 본다.
  - (a) 티켓 본문에 `OPERATION_COUNT` 67과 사진 폭 320의 갈음을 덧붙였다(티켓의 68과 375 폭은 쓸 때의 어림이었다).
- 남긴 것:
  - (d) 그룹 목록 읽기가 실패하면 문서 목록의 그룹 거르기 칸은 주소에 `?group=`이 있을 때만 "그룹을 읽는 중"으로 남고, 올리기 창의 그룹 칸은 꺼진다. "모든 그룹"으로 거르기와 올리기(서버가 기본 그룹에 넣는다)는 그대로 된다. 알림을 더하는 것은 이 티켓의 범위를 넘어 두었다.
  - (b) 동기화(`ingest_pulled`)도 `_record_in`에서 그룹을 `FOR SHARE`로 잡는다. 명세는 동기화가 그룹을 따로 잠그지 않는다고 적었다. 수집 길이 같은 도우미를 지나서 생긴 것이고, 원천이 있는 그룹은 어차피 비어 있지 않아 삭제와 겹치지 않아 해가 없다.
  - (b) `DESCRIPTION_RULE`("설명은 500자 이하로 적습니다.")는 명세의 오류 문장 표에 없는 새 문장이다. 이름 규칙 문장과 짝이 되는 칸 아래 문장이라 두었다.
  - (a) 화면의 "원천의 그룹은 원천 설정에서 바꿉니다"(11번 티켓)와 "지식베이스 화면에서 넣습니다"(06·08번 티켓)는 그림 원문의 문장이다. 아직 없는 기능을 안내하는 중간 상태이고, 둘 다 해당 티켓이 열 때 맞아진다.

PR 직전 리뷰에 밀 주장(반영으로 새로 쓴 사실 문장의 원문):
- `format/groups.ts`: 그룹 하나 화면의 주소가 UUID 모양인가. 아니면 서버에 묻지 않고 "찾을 수 없습니다"를 보인다(서버는 UUID 가 아닌 글에 422 로 답한다).
- `testing/groupServer.ts`: 앞뒤 공백을 뗀 글자가 모두 같은 이름인가. 대소문자는 가린다(`Sales` 와 `sales` 는 다른 이름이다. 서버의 겹침 판정과 같다).
- `admin_group_api.py`: 기본 그룹은 지울 수 없다(`group_protected`, 본문은 `ProblemDetails`). … 남았다(`group_not_empty`, 본문은 `GroupNotEmptyProblem`이라 남은 것의 수 넷과 보관 기간이 끝나는 때를 싣는다)
- `DocumentsPage.tsx`: 고른 그룹이 목록에 없으면(그사이 삭제됐다) 고르지 않은 것으로 보아 기본 그룹을 쓴다.

pre-commit 결과: 네 번째 시도가 통과했다(커밋 `ecf82d8d`, 약 20분. pytest 전체, 웹 검증, pyright, 경계 검사 포함). 앞의 세 시도는 시간 안의 기다림 시험, 병렬 시험의 무작위 식별자, 옛 탐침 파일의 CRLF와 계약 시험의 `title`로 빨강이었고 모두 고쳤다.

다시 돌린 명령: `ruff check`, `ruff format --check`, `pyright`(오류 0), `lint-imports`(2 kept), `pnpm -C web run typecheck`, `pnpm -C web run lint`가 초록이다. 웹 전체 검증(1864개 중 탐색 순서 시험 하나가 빨강이어서 고쳤다)과 사진 정답 갱신(622개 통과)을 이 PC의 슬롯에서 한 번씩 돌렸다. 리뷰 반영 뒤의 pytest와 vitest는 슬롯을 다시 받아 돌리고, 전체는 커밋이 부르는 pre-commit의 결과로 갈음한다.

## PR 직전 리뷰

범위: `origin/dev` 기준 스테이지된 변경. 코드래빗 CLI(0.7.5)는 두 번 모두 연결 단계에서 `WebSocket closed`로 끊겨 리뷰가 시작되지 않았다(좌석이 배정되지 않았고, 스테이지된 파일이 660개라 150개 한도에도 걸릴 수 있다). 그래서 `bug-perf-review`와 내장 `/security-review`로 대신했다. 두 리뷰와 서브에이전트 모두 시험을 돌리지 않고 코드를 읽어 판정했다.

- 보안 리뷰: 확신 8 이상의 지적 없음. 새 경로 넷은 `guard` 의존성 아래에 있고 권한 표는 `create_source`와 같은 `_OPERATE_BY_ANY`다. SQL을 글자로 이어 붙인 곳이 없다.
- 버그·성능 리뷰: 유효 3건, 보류 1건, 즉시 고칠 것은 없음. 잠금 순서와 교착 경로는 못 찾았다. 기본 그룹은 삭제만 막히고 이름 바꾸기는 된다(명세 28행. 처음 브리프의 "이름 바꾸기도 막힌다"는 틀린 문장이었고 코드가 맞다).
- 고친 것: 설명(`description`)에 NUL이 들어오면 PostgreSQL이 담지 못해 500이 나던 것을 `check_description`이 422로 막는다(`resource_names.py`, 시험 `test_설명에_NUL이_있으면_받지_않는다`). 같은 저장소의 `_ensure_filename_storable`이 파일 이름에서 같은 일을 막는 선례다.
- 남긴 것과 이유:
  - 올리는 사이 고른 그룹이 지워지면 남은 파일이 모두 "그룹을 찾을 수 없습니다."로 거절되고, 그룹 목록은 30초 폴링 때까지 낡은 채다. 거절 자체는 맞고 사유 글도 있다. 거절 뒤 목록을 바로 다시 읽는 것은 UX 보강이라 이 티켓의 수용 기준에 없어 남긴다.
  - `documents.group_id`에 색인이 없어 그룹 목록·삭제 판정의 수 세기가 문서 표를 훑는다. 색인은 마이그레이션이라 이 티켓의 범위를 넘고 규모를 재야 정할 수 있어 남긴다. 실측은 하지 않았다.
  - `/documents?group=A`에서 상단 메뉴의 "문서"로 가면 주소에는 그룹이 없는데 화면 거르기는 A로 남을 수 있다. `AdminNav`가 `next/link`로 이동해 같은 페이지가 유지되는 길이 있어 보이나 시험을 돌리지 못해 확인하지 못했다. 거르기 자체는 맞고 주소에 싣는 것은 편의라 남긴다.

PR 봇 첫 회차(PR 220): claude-review는 지적 없음이고, CodeRabbit이 Major 1건과 Minor 4건을 냈다.
- 고친 것: `GroupPage.tsx`가 이름만 고치는 사이 주기 읽기가 가져온 다른 운영자의 새 설명을 옛 값으로 되돌려 보내던 것(Major). 고친 칸만 따로 들고, 안 고친 칸은 최신 읽은 값을 따라가며, 저장은 읽은 값과 다른 칸만 보낸다(시험 `이름을 고치는 사이 다른 운영자가 설명을 바꿔도 저장은 이름만 보낸다`). `DocumentsPage.test.tsx`의 "올리는 동안에는 그룹을 바꾸지 못한다" 시험이 200ms 고정 지연에 기대던 것을, 같은 파일의 응답 해제 방식으로 바꿨다(Minor, 부하가 있는 실행에서 흔들릴 수 있었다).
- 남긴 것과 이유:
  - `GroupDetailView.tsx`의 "원천의 그룹은 원천 설정에서 바꿉니다" 안내(Minor)는 지금 원천 설정이 그룹을 바꾸지 못하게 막는 중간 상태와 어긋난다. 이 문장은 그려 둔 보드의 원문이고, 원천의 그룹을 바꾸는 기능은 11번 티켓이 열 때 맞아진다. 위 "남긴 것"에 이미 적은 항목이다.
  - 올리는 묶음이 도는 중 고른 그룹이 지워지면 창은 기본 그룹을 보이는데 도는 묶음은 시작 때의 그룹으로 보내는 어긋남(Minor)은 서버가 지워진 그룹을 거절해 잘못된 그룹에 저장되지는 않는다. 거절 사유 글이 파일마다 보이고 다음 묶음부터 기본 그룹으로 가므로 드문 장면의 표시 문제라 이 티켓에서 남긴다.
  - 날짜 단언이 실행 환경의 시간대(예: `Pacific/Auckland`)에서 흔들릴 수 있다는 지적(Minor)은 CI(UTC)와 이 PC(KST)에서 초록이고 운영 화면은 로컬 날짜를 보이는 것이 맞아, 시험의 시간대 고정은 하네스 쪽 결정이라 이 티켓에서 남긴다.

PR 직전 리뷰에 밀 주장(반영으로 새로 쓴 사실 문장의 원문):
- `GroupPage.tsx`: 고치지 않은 칸은 주기 읽기가 가져온 최신 값을 따라가고, 저장하면 읽은 값과 다른 칸만 보낸다.
- `resource_names.py`: 설명이 500자 이하이고 NUL이 없는지 본다. 비어도 되고 줄 바꿈을 품어도 된다. PostgreSQL의 text 칸은 NUL을 담지 못하므로 저장 전에 막아 500 대신 422가 나게 한다.

## 다음

**다음 작업은 group-kb 06이다**(`.scratch/group-kb/issues/06-knowledge-base-create-and-view.md`. 지식베이스 생성과 화면). 06은 04와 05가 모두 병합돼야 막힘이 풀린다. 05가 병합되면 06이 05의 `/groups` 화면과 `CopyUuid`, 그룹 목록 조회를 쓴다.

이어받을 상태:
- 06은 그룹 하나 화면의 "든 지식베이스" 이름(지금은 링크 없는 글자)을 지식베이스 하나 화면으로 가는 링크로 바꾼다(티켓 05의 일곱째 수용 기준).
- 06과 08은 같은 그룹 행 잠금(`lock_group_shared`)을 건다(티켓 05의 넷째 수용 기준). 그룹 목록 조회 `Catalog.list_groups`는 지금 REST 경로가 쓰지 않는다. 06이 같은 조회를 쓰지 않으면 지운다.
- 형제 세션 `group-kb-04`(PR 219)가 먼저 병합돼 `origin/dev`를 이 브랜치에 병합했다. 글자 충돌은 없었다. `ports.py`, `entities.py`, `document_store.py`, `openapi.json`, 웹 API 코드를 합친 뒤 `export_openapi.py`와 `generate:api-client`로 다시 만들어 보니 차이가 없었고, 04는 오퍼레이션을 더하지 않아 `OPERATION_COUNT`는 67 그대로다.
- 이 PC의 무거운 실행(전체 pytest, 커밋의 pre-commit, 웹 검증, 사진 정답 갱신)은 한 번에 한 세션만 돈다. 슬롯은 중재 세션(`커밋 실패 중재 처리`)에 요청한다.
