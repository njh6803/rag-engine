# group-kb 08: 지식베이스에 그룹을 넣는다 · 2026-12-21

`group-kb` 기능의 여덟째 티켓(`.scratch/group-kb/issues/08-add-group-to-knowledge-base.md`)을 구현한 세션의 기록이다(Sonnet 5.5). 브랜치는 `feature/08-add-group-to-knowledge-base`이고 기준은 `origin/dev`(c33d716f)다. 웹 화면은 서브에이전트가 짰고, 시험 실행은 중재 세션 `커밋 실패 중재 처리`의 슬롯 규칙에 따라 한 번에 돌린다.

## 한 일

- 유스케이스(`app/add_knowledge_base_group.py`): 한 작업 단위에서 그룹 행을 함께 읽는 잠금으로 잡아 있는지 보고(없으면 404 `group_not_found`), 지식베이스 행을 고치는 잠금(재색인 시작과 같은 `FOR UPDATE`)으로 잡고(없으면 404 `knowledge_base_not_found`), 소속을 더하고(`on_conflict_do_nothing`이라 다시 넣어도 같다), 그 지식베이스의 맞추기 작업을 넣는다. 문서마다의 색인 작업은 요청이 넣지 않고 맞추기 작업(04)이 묶음으로 넣는다. 잠금 순서는 그룹 행, 지식베이스 행, 작업 행이다.
- API: `PUT /api/v1/admin/knowledge-bases/{knowledge_base_id}/groups/{group_id}`(204, `add_knowledge_base_group`)를 더하고 권한 표(`_OPERATE_BY_ANY`), 계약 파일, 웹 API 코드, 오퍼레이션 수(68에서 69)를 맞췄다. `reconcile_knowledge_base.py` 독스트링의 "그 요청은 뒤 티켓이 연다"를 지금의 사실로 고쳤다.
- 시험 도우미: `RoundTrip.link_group`을 SQL 삽입에서 이 관리 API 호출로 바꿨다(06 일지가 08에 넘긴 일). 그래서 호출하는 시험 다섯 파일에 `await`를 붙였다. 소속을 SQL로 넣던 시험은 이제 맞추기 작업이 돌 때까지 문서가 "수집 중"이라 `test_admin_document_chunks.py`는 뒤에 작업자를 한 번 돌린다.
- 화면(서브에이전트가 짰다): 지식베이스 하나 화면의 "든 그룹" 절에 "그룹 넣기" 단추와 창(`KnowledgeBaseAddGroupDialog`, 화면 22). 이미 든 그룹은 "이미 들어 있음"으로 보이고 고를 수 없다. 고른 그룹마다 요청을 하나씩 차례로 보내고, 전부 성공하면 창을 닫고 화면을 다시 읽는다. 일부가 실패하면 창이 열린 채 실패한 그룹의 이름과 오류 코드별 한국어 까닭을 보이고, 성공한 그룹은 이미 든 그룹으로 바뀐다. 지식베이스가 삭제됐으면 거기서 멈춘다. `MultiSelectField`에 옵션별 `disabled`를 더했다. 새 스토리 여덟과 가짜 서버(`knowledgeBaseServer.ts`)의 PUT도 더했다.
- 시험: 유스케이스 13건(소속과 맞추기 작업, 다시 넣기, 오류 둘, 색인과 다른 그룹의 조각, 맞추기가 못 건 문서의 재연결, 실패 상태 문서, 재색인 중 두 판에 채움, 판이 먼저 전환돼도 이어서 채움, 잠금 겹침 셋과 그룹 삭제와의 겹침), 서버 7건(성공, 다른 그룹과 기본 지식베이스 검색 유지, 멱등, 404 둘, 422, 401, 403), 화면 단위 7건(`KnowledgeBasePage` 6, `MultiSelectField` 1). 변이 표(`.scratch/group-kb/probes/add_group_mutations.toml`)는 넷이다.

## 확인한 것

- 슬롯 안에서 돌렸다(중재 세션 `커밋 실패 중재 처리`의 신호). 아래 "셀프 리뷰" 끝의 "다시 돌린 명령과 결과" 둘에 적었다. 웹 검증, 새 파이썬 시험, 변이, 새 스토리의 play는 통과했다. 사진 정답 갱신은 바로 아래 줄에 적었고, 커밋의 pre-commit 결과는 "PR 직전 리뷰" 절 앞의 "커밋과 pre-commit" 절에 적는다.
- 사진 갱신(`pnpm -C web visual:admin:update`, 슬롯을 받아 한 번): 688건 통과, 종료 코드 0, 약 21분. 그 전에 새 스토리만 비교(`visual:admin -g AddGroupDialog`)해 16건이 모두 "정답 사진이 없다"는 이유로만 실패하고 렌더 오류(임의값 클래스 검사 등)가 없음을 확인했다. 새 사진 32개는 전부 화면 22(`KnowledgeBaseAddGroupDialog` 스토리 8개, 해상도 2, 밝기 2)이고, 바뀐 사진 36개는 전부 `KnowledgeBaseDetailView` 스토리 9개(든 그룹 절에 "그룹 넣기" 단추가 생겨 의도한 변경)다. 그 밖의 사진 변경은 없다.
- `origin/dev` 합치기(커밋 슬롯 안): 슬롯을 받았을 때 `origin/dev`에 티켓 13(03c200dd)과 07(4b186bcd)이 병합돼 있었다. 커밋이 없는 브랜치라 변경을 고유 태그 stash로 치우고 `origin/dev`로 당긴 뒤 얹었다. 소스 충돌 7개(`admin_knowledge_base_api.py`, `permissions.py`, `knowledgeBases/index.ts`, `KnowledgeBaseDetailView.tsx`, `KnowledgeBasePage.tsx`, `knowledgeBaseServer.ts`, 생성 파일)는 양쪽 변경을 모두 살려 풀었고(07의 수정 `PATCH`와 이 티켓의 `PUT`, 설정 칸과 그룹 넣기 창, 가짜 서버의 두 처리기), 생성 파일 둘은 손으로 합치지 않고 `export_openapi.py`와 `generate:api-client`로 다시 만들었다. 작업 개수는 양쪽이 같은 줄을 69로 올려 git이 합쳤지만 실제는 70이라 시험의 기대값을 70으로 맞췄다. 합친 뒤 `pnpm -C web verify`(72개 파일 2019건)를 돌려 통과했고, 사진은 다시 찍었다(상세 화면 스토리 56개 갱신, 화면 22 새 사진 32개. 앞의 사진 갱신 줄은 합치기 전 결과다).
- 형제와 겹침(`tools/sibling_overlap.py`, 2026-12-21): 이 브랜치가 새로 쓴 ADR 번호와 헌법 버전은 없다. 글자 충돌 후보는 둘이다. 워크트리 `relaxed-grothendieck-e892b9`(티켓 07로 보인다)가 `openapi.json`, `admin_knowledge_base_api.py`, `permissions.py`, `test_openapi_contract.py`(오퍼레이션 수), `knowledgeBases/index.ts`, `KnowledgeBaseDetailView.tsx`(와 스토리), `KnowledgeBasePage.tsx`(와 시험), `format/knowledgeBases.ts`, `knowledgeBaseServer.ts`, `contract.test-d.ts`, `generated/openapi.ts`를 함께 고친다. 워크트리 `glossary-release-number-names`가 `admin_knowledge_base_api.py`, `test_admin_api.py`, `test_admin_knowledge_bases.py`, `round_trip.py`를 고친다. `openapi.json`과 `generated/openapi.ts`와 오퍼레이션 수는 나중에 병합하는 쪽이 다시 내보내 맞춘다. `git fetch origin dev` 시점에 `origin/dev`는 기준 커밋과 같았다(형제의 병합 없음).

## 셀프 리뷰 (code-review, 기준 c33d716f, 변경 21개 파일, 커밋 0개, 미추적 6개 파일)

### 표준 축 보고 (sonnet, high, 정적 읽기만)

하드 위반(원칙 II 타입 우회, server.md, tests.md, CODING_STANDARDS 판단 기준)은 없었다. `operation_id`, 권한 표 줄, `OPERATION_COUNT`, 테스트 이름은 규칙을 따른다. 아래는 모두 판단 항목이다.

주장 검증:
1. 잠금 순서 "그룹 행, 지식베이스 행, 작업 행"은 맞다. `lock_group_shared`, `lock_knowledge_bases(UPDATE)`, `enqueue_reconcile`(ON CONFLICT DO UPDATE는 대기 행만 잡는다) 순이고 `default_records.lock_group_shared`의 순서와도 맞는다. "재색인 시작과 같은 FOR UPDATE"와 "그때의 소속으로 문서를 고른다"도 `reindex.py`(`list_live_document_ids`)와 맞는다.
2. 독스트링 "색인 상태가 실패로 적힌 문서는 이 길로 다시 돌지 않는다"는 닫힌 주장이고 반례가 있다. `list_document_ids_missing_state`는 살아 있는 판(현재와 건설 중) 중 하나라도 그 문서의 상태 행이 없으면 넣는다. 현재 판에는 실패로 적혔어도 건설 중인 판에 상태가 없는 문서(재색인 중에 그룹을 넣은 경우)는 다시 돈다. "그 판에 상태가 있는 문서는"이라고 좁히면 맞다. 시험은 판이 하나인 경우만 본다.
3. `reconcile_knowledge_base.py` 독스트링의 "그룹 넣기, 지식베이스 생성, 하루 한 번 도는 정리 작업이 이 작업을 넣는다"는 맞다(`create_knowledge_base.py:153`, `cleanup.py:332`). 다만 같은 독스트링 끝의 "소속을 바꾸는 요청과 겹치는 틈은 그 요청을 여는 티켓의 잠금 차례가 맡는다"는 요청이 생겼는데도 안 고쳐져 낡았다(Minor).
4. `KnowledgeBaseAddGroupDialog.tsx`의 `groupsHelp` JSDoc은 "읽었으면 넣은 그룹이 어떻게 되는지를 말한다"고 쓰지만 함수는 `undefined`일 때 `""`를 낸다. 거짓 서술이다.
5. 한계: 오류 메시지의 "코드마다 정해 둔 문장"은 `RequestFailure.message`의 출처를 끝까지 따라가 보지 않았다.

냄새(판단 항목):
- `admin_knowledge_base_api.py`: 문제 없음. 핸들러 이름 `add_group`은 operation_id와 다르지만 규칙은 함수 이름을 묶지 않는다.
- `add_knowledge_base_group.py`: 그룹 잠금을 `default_records`에서 가져다 쓴다. 모듈 이름이 용도를 못 말하는 Mysterious Name이지만 `create_knowledge_base`와 수집도 같은 길이라 새 문제는 아니다.
- `KnowledgeBasePage.tsx`: 머리 주석이 그룹 넣기 창을 말하지 않는다(낡음). `AddGroupDialog.submit`은 약 50줄에 중첩 try, 상태 갱신 다섯 곳, 제어 흐름(`gone`, `break`)이 섞였다. `groupsStatus`는 중첩 삼항이다. `gone` 불리언과 `"reading"|"failed"|undefined`는 Primitive Obsession이다.
- `MultiSelectField.tsx`: `option.disabled === true`가 다섯 번 반복된다(Duplicated Code).
- `KnowledgeBasePage.test.tsx`의 `Rejections` 타입은 `knowledgeBaseServer.ts`의 `Served.rejected` 타입 리터럴을 복제한다. 가짜 서버의 검사 순서(지식베이스, 그룹)는 실제 서버(그룹, 지식베이스)와 거꾸로이고 둘 다 없는 경우의 응답이 다르다.
- `tests/support/round_trip.py`: `add_group`과 `link_group`이 각각 httpx 클라이언트를 연다(사소).
- 테스트 이름 "…함께_읽는_잠금으로_쥐면…"에 구현 용어가 들어갔다(Nit). 행동은 맞게 재고 있다.
- 프로브 표: 표지 문자열은 실제 단언 메시지와 일치한다(`잠금을 기다리지 않고 끝났다`는 `tests/support/reindex.py:171`).

### 명세 축 보고 (정적 읽기만)

큰 결함은 없었다. 모두 Minor 이하다.

(a) 빠졌거나 부분:
1. 서버 시험의 권한이 부분이다. 티켓은 "…와 권한을 보고", 명세 457줄은 "읽기 토큰은 403, 인증이 없으면 401인지 보고"라 했다. `test_admin_knowledge_base_add_group.py`는 리더 403만 본다. 401(인증 없음)과 관리 토큰·쿠키 역할 열림은 전수 시험 `test_permission_table.py`에 기댄다.
2. 명세 199줄 "그룹 행의 잠금이 차례를 정한다"는 시험도 변이도 없다. `lock_group_shared`를 읽기 잠금 없이 바꿔도 `add_group_mutations.toml`의 세 변이는 잡지 못한다. 그룹 삭제와 그룹 넣기가 겹치는 시험도 없다.
3. 티켓 셋째 항목 "건설 중인 판에 미리 적지 않는다"는 요청 직후(맞추기 작업 전)에만 단언한다. 맞추기 작업이 돈 뒤에는 보지 않는다.

(b) 범위 넘침: `AddGroupDialog.onSomeAdded`는 일부 성공 때 뒤 화면을 다시 읽는다. 티켓 "다 성공하면 … 다시 읽는다"에는 없다. 무해하다.

(c) 틀려 보이는 것:
- `KnowledgeBaseDetailView.tsx` 5~6줄이 "그룹을 넣고 빼는 단추(티켓 08, 09)… 그 일을 짓는 티켓이 더한다"고 적었다. 08 단추는 이 diff가 더했으니 낡은 문장이다.
- `reconcile_knowledge_base.py` 독스트링 끝의 "그 요청을 여는 티켓의 잠금 차례가 맡는다"가 낡았다(표준 축 보고와 같은 지적).
- `add_group_mutations.toml` 머리말은 "넣는 요청이 하는 세 가지"라 했는데 명세는 네 가지다(그룹 행 잠금이 빠졌다). (a)2와 같은 뿌리다.
- 나머지 사실 주장은 코드와 맞았다. 잠금 순서(그룹, 지식베이스, 작업 행), `FOR UPDATE`가 재색인 시작과 같다는 것, `on_conflict_do_update`의 작업 행 잠금, 변이의 `expect_output` 문자열이 시험 단언 문구와 글자 그대로 같은 것, 화면 22에서 `sub`가 `note`로 대체되는 것.

(d) 전이 교차와 실패 뒤 상태:
- 넣기와 같은 지식베이스 삭제: 지식베이스 행 잠금이 차례를 정한다. 되살아남은 없다.
- 넣기와 그룹 삭제: 그룹 `SHARE`와 `UPDATE`가 차례를 정한다. 삭제가 먼저면 `group_not_found`다. 넣기가 먼저면 삭제가 빈 그룹의 소속을 조용히 지우고 남은 맞추기 작업은 무해하다(시험은 없다, (a)2).
- 넣기와 실행 중인 맞추기 작업(빼기 뒤 정리 중에 다시 넣는 경우): 3단계 정리 묶음이 소속을 다시 읽으므로 되살아남이 없다. 다만 반쯤 지워진 문서는 새 맞추기 작업이 색인 작업을 다시 걸 때까지 일부 조각만 검색에 나온다. 빼기 티켓 09의 몫이다.
- 맞추기 작업이 재시도 바닥으로 실패한 뒤: 소속은 남고 문서는 "수집 중"에 머문다. 명세 258줄은 다시 넣기를 그 손잡이로 쓰라고 한다. 그런데 화면 22와 이 구현은 이미 든 그룹을 비활성("이미 들어 있음")으로 두어 화면에서는 손잡이에 닿을 수 없다. 명세는 이 점에 침묵한다.
- 화면의 순차 PUT 중 일부 실패: 성공분은 `added`에 쌓이고 재시도는 멱등이다. 다만 지워진 그룹(`group_not_found`)은 그룹 목록이 다시 읽히기 전까지 칩으로 남아 같은 실패를 반복한다. 영구 막힘은 아니다.

받는 본 세션에게: 일지를 쓰는 세션이면 이 보고를 받은 이 턴에 일지로 옮긴다. 고친 것과 남긴 것은 지적마다 판정한 턴에 옮긴다(code-review 6단계 끝).

### 표준 축 판정

고친 것:
- 주장 검증 2(실패 문서의 닫힌 주장): `list_document_ids_missing_state`가 "살아 있는 판 가운데 하나라도 상태가 없는" 문서를 고르는 것을 쿼리(`document_store.py` 240~278행)와 포트 독스트링에서 확인했다. 그래서 `add_knowledge_base_group.py` 독스트링을 "살아 있는 판 모두에 상태가 있는 문서는(실패로 적힌 문서도) 이 길로 다시 돌지 않고, 재색인 중에 판 하나에만 상태가 없는 문서는 다시 돈다"로 좁혔다. 그 문서가 어느 판을 다시 채우는지는 열어 보지 않아 쓰지 않았다.
- 주장 검증 3(낡은 문장): `reconcile_knowledge_base.py` 독스트링 끝을 "소속을 바꾸는 요청과 겹치는 틈은 그 요청의 잠금 차례(그룹 넣기는 그룹 행, 지식베이스 행, 작업 행)가 맡는다"로 고쳤다.
- 주장 검증 4: `KnowledgeBaseAddGroupDialog.tsx`의 `groupsHelp` JSDoc을 "그룹 목록을 읽는 중이거나 읽지 못했을 때의 안내. 읽었으면 빈 문자열이다"로 고쳤다.
- `KnowledgeBasePage.tsx` 머리 주석에 그룹 넣기 창의 동작(고른 그룹마다 요청 하나씩, 전부 성공하면 닫고 다시 읽음, 일부 실패면 연 채 이름과 까닭, 삭제됐으면 멈춤)을 더했다.

남긴 것과 이유:
- `AddGroupDialog.submit`이 길고 흐름이 섞였다는 지적, `groupsStatus` 중첩 삼항, `gone`과 상태 문자열의 Primitive Obsession은 Minor이고 동작을 바꾸지 않는 정리다. 이 PR은 명세가 정한 화면 동작을 닫는 것이 목적이라 뒤로 미룬다. 회고 후보로 둔다.
- `MultiSelectField`의 `option.disabled === true` 다섯 번 반복은 Minor이고 이번 변경 이전부터 있던 패턴을 따랐다. 남긴다.
- `Rejections` 타입 복제와 가짜 서버의 검사 순서(지식베이스, 그룹)가 실제 서버(그룹, 지식베이스)와 거꾸로인 점은 시험 보조 도구의 일이다. 두 경우의 응답이 다른 자리(둘 다 없는 경우)를 시험이 밟지 않으므로 지금은 동작에 영향이 없다. 남긴다.
- `round_trip.py`의 httpx 클라이언트 둘, `default_records` 모듈 이름, 테스트 이름의 "함께 읽는 잠금"은 Nit이다. 테스트 이름은 변이 표가 `-k`로 가리키고 있어 바꾸지 않는다.
- 주장 검증 5(오류 메시지 출처)는 한계로 남긴 것이다. 화면 쪽 문장은 `format/knowledgeBases.ts`의 `addGroupMessage`가 오류 코드마다 정한 한국어 문장이며, 서버가 낸 글을 그대로 보이지 않는다는 것은 서브에이전트가 만든 시험(`KnowledgeBasePage.test.tsx`)이 단언한다. 시험 실행 결과는 웹 검증 뒤에 적는다.

### 명세 축 판정

고친 것:
- (a)1: 서버 시험에 `test_인증_없는_요청은_401이다`를 더했다(관리 토큰과 쿠키로 열리는 쪽은 전수 시험 `test_permission_table.py`가 맡는다).
- (a)2: 명세 199줄의 그룹 행 잠금을 시험으로 닫았다. `test_그룹_삭제가_그룹_행을_쥐면_그룹_넣기는_기다린_뒤_group_not_found가_된다`가 삭제하는 작업 단위를 열어 둔 채 넣기를 돌려, 넣기가 기다리고 끝나면 404 `group_not_found`이며 소속이 늘지 않는 것을 본다. 그룹 수정과 삭제는 그룹 행을 `FOR UPDATE`로 잡는다(`catalog.lock_group`의 `read=False`). 변이 표에는 네 번째 변이(그룹 행 잠금 호출 삭제, 기대 출력 `violates foreign key constraint`)와 "네 가지"로 고친 머리말을 더했다. 이 시험과 변이는 아직 실행하지 않았다(실행은 시험 슬롯을 받은 뒤).
- (c): `KnowledgeBaseDetailView.tsx` 머리 주석의 낡은 문장을 "든 그룹 절의 '그룹 넣기' 단추는 창을 여는 처리기로 받고(티켓 08), 그룹을 빼는 단추(티켓 09)와 삭제 절(티켓 10)은 그 일을 짓는 티켓이 더한다"로 고쳤다. `reconcile_knowledge_base.py`의 낡은 문장은 표준 축 판정에서 고쳤다.

남긴 것과 이유:
- (a)3: 건설 중인 판에 미리 적지 않는다는 항목은 요청 직후만 단언한다. 맞추기 작업이 돈 뒤의 모습은 `재색인_중에_넣은_그룹의_문서는_살아_있는_판_둘에_채워진다`가 이미 본다. 남긴다.
- (b): 일부만 성공했을 때 뒤 화면을 다시 읽는 것은 성공한 그룹이 "이미 들어 있음"으로 바뀌어 보이게 하려는 동작이다. 티켓에는 없지만 해가 없고 시험이 있다. 남긴다.
- (d) 재시도 바닥으로 실패한 뒤 화면에서 다시 넣기에 닿을 수 없다는 점: 명세 258줄(다시 넣기가 손잡이)과 화면 22(이미 든 그룹은 비활성)가 어긋난다. API로 다시 넣기는 멱등이라 그대로 되고(시험이 있다), 화면에서 닿게 하는 것은 화면 22의 설계를 바꾸는 일이라 이 티켓이 정하지 않는다. 다음 절에 적고 PR 본문 "남긴 것"에 올린다.
- (d) 지워진 그룹의 칩이 그룹 목록을 다시 읽기 전까지 같은 실패를 되풀이하는 점은 영구 막힘이 아니다. 남긴다.
- (d) 빼기 뒤 정리 중에 다시 넣을 때 반쯤 지워진 문서의 일부 조각만 검색에 나오는 점은 티켓 09의 몫이다.

### 다시 돌린 명령과 결과(1)

- `pnpm -C web verify`(슬롯을 받아 한 번): 종료 코드 0, 약 6분 40초. API 코드가 계약 파일과 같은지(`check:api-client`), eslint(경고 0), prettier, 타입 검사, vitest 71개 파일 1983건, tsconfig 검사가 모두 통과했다. 이 명령은 `admin-storybook-*` 프로젝트(스토리의 play)를 뺀다. 이 실행 중에 고친 `KnowledgeBaseDetailView.tsx`의 머리 주석은 검사 뒤의 변경이라 커밋의 pre-commit이 다시 본다.

### 다시 돌린 명령과 결과(2)

- 파이썬 시험 파일 둘(`tests/app/test_add_knowledge_base_group.py` 13건, `tests/server/test_admin_knowledge_base_add_group.py` 7건): 20건 통과, 약 68초. 리뷰 반영으로 더한 시험(그룹 삭제와 겹치기, 401)도 여기서 처음 돌아 통과했다.
- 변이 4건(`.scratch/group-kb/probes/add_group_mutations.toml`): 기준선 셋 초록, 변이 넷 모두 기대 빨강. 넷째(그룹 행 잠금 호출 삭제)는 `violates foreign key constraint`로 빨개졌다. 변이 도구가 원본을 되돌린 것도 확인했다.
- 새 스토리 play 시험(`vitest run --project "admin-storybook-*" KnowledgeBaseAddGroupDialog`): 2개 파일 16건 통과, 약 11초.

### PR 직전 리뷰에 밀 주장(이번 반영으로 새로 쓴 문장 원문)

- `add_knowledge_base_group.py`: "맞추기 작업은 살아 있는 판 가운데 하나라도 색인 상태가 없는 문서에 색인 작업을 넣는다. 그래서 살아 있는 판 모두에 상태가 있는 문서는(실패로 적힌 문서도) 이 길로 다시 돌지 않고, 재색인 중에 판 하나에만 상태가 없는 문서는 다시 돈다."
- `reconcile_knowledge_base.py`: "소속을 바꾸는 요청과 겹치는 틈은 그 요청의 잠금 차례(그룹 넣기는 그룹 행, 지식베이스 행, 작업 행)가 맡는다."
- `KnowledgeBaseAddGroupDialog.tsx`: "그룹 목록을 읽는 중이거나 읽지 못했을 때의 안내. 읽었으면 빈 문자열이다."
- `KnowledgeBasePage.tsx` 머리 주석의 그룹 넣기 절(위 "고친 것" 넷째 줄의 서술과 같다).

## 커밋과 pre-commit

- 커밋 `b17b0257`(`feat: 지식베이스에 그룹을 넣는다 (group-kb 티켓 08)`)을 훅 건너뛰기 없이 전체 pre-commit으로 만들었다. 모두 통과했다: ruff check, ruff format, 검사 러너(`test-db`, `check-ticket`, `check-notes`, `zizmor`, `lint-imports`, `check-instructions`, `check-type-escapes`, `pyright`, `pyright-linux`, `run-hooks`, `web` 590.7초, `pytest` 1280.9초), 마크다운 표, 줄 구분자, 변이 표(`mutation tables`), 따옴표 인용, 커밋 메시지. 헌법 버전 검사는 대상 파일이 없어 건너뛰었다. 변이 표의 넷째 표지(`violates foreign key constraint`)도 이 검사를 통과했다.

## PR 직전 리뷰 (`b17b0257`, 기준 `origin/dev`, 정적 읽기만)

두 갈래를 돌렸다. CodeRabbit CLI 갈래(`coderabbit-review`, CLI 0.7.5, 좌석 없음, 종료 코드 0, `review_completed`)와 버그·성능 갈래(`bug-perf-review`. 반영 때 새로 쓴 문장 넷을 밀 주장으로 넘겼다. 호출 예산 40을 한 번 넘겨 시험 파일, 가짜 서버, 스토리, 변이 표는 따라가지 못했다고 밝혔다).

### 버그·성능 갈래 보고

- 지적 4건, 모두 Minor. 잠금 순서와 교착은 이 변경이 만든 문제를 찾지 못했다(그룹 넣기끼리, 그룹 삭제, 재색인 시작, 설정 저장, 수집, 작업 행을 짝으로 따라갔다).
- (1) `KnowledgeBasePage.tsx`의 그룹 넣기 창은 지식베이스가 삭제됐거나 응답이 끊겼을 때 뒤 화면을 다시 읽지 않고, `group_not_found` 뒤에 그룹 목록도 다시 읽지 않는다. 삭제된 화면이 다음 주기(30초)까지 남고 단추가 살아 있으며, 지워진 그룹이 고를 수 있는 항목으로 남는다.
- (2) 밀 주장 2(`reconcile_knowledge_base.py`의 "소속을 바꾸는 요청과 겹치는 틈은 그 요청의 잠금 차례가 맡는다")는 과장이다. 둘째 일은 지식베이스 행을 잠그지 않으므로 그 틈은 잠금이 아니라 요청이 커밋 뒤에 넣는 새 맞추기 작업이 메운다(실행 중인 작업은 대기 중인 것으로 세지 않는다).
- (3) `KnowledgeBaseAddGroupDialog.tsx`와 `addGroupMessage`의 "서버가 낸 글을 그대로 보이지 않는다"는 과장이다. 화면이 모르는 코드는 서버가 준 제목과 문구를 그대로 보인다(`api/failure/index.ts` 머리 주석).
- 보류: `job_queue.py`의 `lock_queued_documents` 주석이 한정한 "그룹 하나가 든 두 지식베이스를 동시에 재색인할 때" 말고도, 문서가 1만 개(`_LOCK_BATCH`)를 넘는 지식베이스에서 재색인 시작(묶음으로 나눠 잠금)과 맞추기 작업 둘째 일(500개 묶음)이 겹치면 작업 행을 반대 순서로 잡아 `40P01`이 날 수 있다는 의심. 시험으로 부르기 전에는 확정하지 못한다.
- 밀 주장 판정: 1 맞음(`document_store.py:240-278`이 살아 있는 판 가운데 하나라도 상태가 없는 문서를 고른다. 실패로 적힌 문서도 상태 행이 있어 빠진다), 2 과장, 3 맞음, 4 맞지만 "삭제되면 멈춘 뒤 화면을 다시 읽는다"는 말이 빠졌다.
- 접은 오탐 넷: 설정 저장(07)의 `knowledgeBase.set`이 그룹 넣기 뒤 읽기를 덮는 경쟁(창이 화면을 덮는 구조라 닿기 어렵다), 맞추기 작업 둘째 일이 실행 중인 색인 작업의 문서에 한 번 더 넣는 낭비(결과는 맞다), 다시 예약할 때의 유일 색인 충돌(`reschedule`이 저장점으로 막는다), 같은 PUT 반복(대기 작업이 하나로 합쳐진다).

### CodeRabbit 갈래 보고

- 지적 4건: 유효 0, 보류 1(Minor), 오탐 3.
- 보류: `KnowledgeBasePage.test.tsx`의 `pick` 도우미가 그룹 목록을 읽는 동안 비활성인 "그룹 고르기" 단추를 기다리지 않고 누른다. user-event는 비활성 단추 클릭을 조용히 건너뛰므로 가짜 서버가 늦으면 시험이 흔들릴 수 있다.
- 오탐(서버 쪽 Major 둘과 화면 시험의 Major 하나): 실행 중인 맞추기 작업에 합쳐져 새 그룹이 빠진다는 지적은 틀렸다(합치기 색인이 `queued` 행에만 걸린다. `job_queue.py:56-57,170-171`, 포트 독스트링 `ports.py:700`). `link_group`이 맞추기 작업을 넣어 현재 판 없는 지식베이스의 동작이 달라졌다는 지적도 틀렸다(판이 없으면 `list_document_ids_missing_state`가 아무 문서도 고르지 않는다. `document_store.py:257-272`). 선택기가 열려 있는데 단추를 또 눌러 닫힌다는 지적도 틀렸다(앞의 "그룹 넣기" 클릭의 mousedown이 `rootRef` 밖이라 `closeOnOutside`가 목록을 이미 닫는다. `MultiSelectField.tsx:76-89`).

받는 본 세션에게: 일지를 쓰는 세션이면 이 보고를 받은 이 턴에 일지로 옮긴다. 고친 것과 남긴 것은 지적마다 판정한 턴에 옮긴다(code-review 6단계 끝).

### 판정

고친 것(후속 커밋으로 싣는다. 시험은 다음 슬롯에서 돌린다):

- (1) 그룹 넣기 창이 다 넣지 못한 채 끝나는 모든 경우(일부만 넣음, 모두 실패, 삭제, 응답 끊김)에 뒤 화면을 다시 읽고(`onSomeAdded`를 `onUnfinished`로 바꾸고 조건을 없앴다), 실패가 있으면 그룹 목록도 다시 읽는다. 삭제되면 다시 읽기가 404를 받아 "찾을 수 없습니다" 화면이 선다. 시험을 먼저 더했다: 삭제 시험에 `detailReads() >= 2`, 새 시험(하나도 못 넣어도 화면과 그룹 목록을 다시 읽는다. 그룹 목록 읽은 횟수는 MSW가 값을 안 돌려주면 다음 처리기로 넘기는 성질을 써서 센다). 머리 주석의 그룹 넣기 문단에도 다시 읽는 때를 적었다.
- (2) `reconcile_knowledge_base.py` 독스트링을 고쳤다(아래 밀 주장 1).
- (3) 두 군데의 "서버가 낸 글을 그대로 보이지 않는다"를 고쳤다(아래 밀 주장 2, 3).
- CodeRabbit의 `pick` 불안정 가능성: `openGroupList` 도우미를 더해 단추가 활성이 되기를 기다린 뒤 누르게 했고, 직접 누르던 두 자리도 그 도우미를 쓰게 했다. 이 불안정은 재현을 본 적이 없고 이 PC의 웹 검증은 두 번 통과했지만, 비활성 단추 클릭이 조용히 건너뛰어지는 성질에 기댄 순서 의존이라 싼 값에 고쳤다.

남긴 것과 이유:

- 보류한 `lock_queued_documents`의 묶음 사이 교착 의심. 이 변경이 더한 호출이 아니고(함수는 재색인 core 14가 만들었고 맞추기 작업의 둘째 일이 티켓 04에서 부르기 시작했다. `git log -S` 로 확인했다), 문서가 1만 개를 넘는 지식베이스에서 두 연결이 엇갈려 잡는 시험이 있어야 확정된다. PR 본문 "남긴 것"에 올리고 따로 티켓으로 다룬다(받는 쪽은 아직 없다. 본 세션이 정한다).
- 오탐 7건(위에 적었다)은 코드를 근거로 닫았다.

### 이번 반영으로 새로 쓴 문장(다음 층에 밀 주장)

1. `reconcile_knowledge_base.py` 독스트링 끝: "소속을 바꾸는 요청과 겹치는 틈 가운데 첫째 일과 셋째 일은 그 요청의 잠금 차례(그룹 넣기는 그룹 행, 지식베이스 행, 작업 행)가 맡는다. 둘째 일은 지식베이스 행을 잠그지 않으므로, 둘째 일이 도는 중에 들어온 그룹은 그 요청이 커밋 뒤에 넣는 새 맞추기 작업이 맡는다(대기 작업의 유일 색인은 `queued`만 세므로, 실행 중인 작업 옆에 새 대기 작업이 따로 선다)." 근거는 `ports.py:700`, `job_queue.py:57`, `tables.py:323`을 직접 열어 확인했다.
2. `KnowledgeBaseAddGroupDialog.tsx` 머리 주석: "알림의 까닭은 오류 코드마다 정해 둔 한국어 문장이고, 화면이 모르는 코드이면 서버가 준 제목과 문구다. 응답이 없었으면 "서버에 닿지 못했습니다" 다."
3. `format/knowledgeBases.ts`의 `addGroupMessage` 설명: "그 밖의 실패는 `describeFailure` 의 말이다(오류 코드마다 정해 둔 문장, 화면이 모르는 코드는 서버가 준 제목과 문구, 응답이 없었으면 "서버에 닿지 못했습니다")." 근거는 `api/failure/index.ts`의 `describeFailure`와 머리 주석이다.
4. `KnowledgeBasePage.tsx`의 `onUnfinished` 설명과 머리 주석: "다 넣지 못한 채 끝났다(일부만 넣었거나, 모두 실패했거나, 삭제됐다)", "다 넣지 못한 채 끝나면(일부만 넣었거나, 모두 실패했거나, 삭제됐거나, 응답이 끊겼거나) 창은 두고 뒤 화면을 다시 읽고, 실패가 있으면 그룹 목록도 다시 읽는다." 응답이 끊긴 경우는 `catch`에서 `RequestFailure`(상태 없음)로 `failed`에 들어가 같은 길로 간다.

### 다시 돌린 명령과 결과(3)

- 슬롯 안에서 `vitest run --project admin-pages KnowledgeBasePage.test.tsx` 단독: 25건 통과(약 13초). 새 시험이 고친 동작을 잡는지 보려고 `groups.refresh()` 한 줄을 잠깐 빼고 돌리자 그 시험 하나만 빨개졌고(24 통과, 1 실패) 원래대로 돌리자 통과했다. 슬롯 전에 정적 검사(ruff check, ruff format --check, eslint, prettier, `pnpm -C web run typecheck`)는 모두 통과했다. `origin/dev`는 이 커밋 직전에 새 병합이 없었다. 후속 커밋의 pre-commit 결과는 PR 본문에 적는다(일지에 다시 쓰려면 또 커밋이 든다).

## PR 봇 리뷰

PR [#225](https://github.com/njh6803/rag-engine/pull/225)(머리 `351655f2`).

- 1회차 claude-review: 지적 없음. 층 경계(app이 포트만 부른다), MCP에 도구를 더하지 않음(원칙 IV), 계약 영향 칸(새 경로 추가, 정식 릴리스 태그 없음), 제목 접두(`feat:`에 느낌표가 없는 것이 맞다)를 확인했다. 참고로 PR 본문의 남긴 위험 둘(명세 258줄과 화면 22의 어긋남, `lock_queued_documents` 교착 의심)은 사용자 판단이나 후속 티켓으로 다뤄야 한다고 적었다.
- CodeRabbit PR 리뷰: 무료 한도에 걸려 건너뛰었다("Review limit reached", "Next included review available in 33 minutes"). 한도에 걸린 푸시는 회차로 세지 않는다. 같은 변경은 PR 직전에 CLI로 이미 리뷰했다(위 "PR 직전 리뷰").
- CI: 처음 실행에서 `python` 잡이 잡의 `timeout-minutes: 15`에 걸려 취소됐고(`pytest` 스텝 13분 37초 뒤 `run_hooks` 스텝에서 15분 10초째) 필수 검사 `verify`가 빨갰다. 코드 실패가 아니고 시간 제한이다. 직전 dev 푸시 실행(`4b186bcd`)의 `python` 잡이 14분 39초였으니 제한이 이미 거의 찬 상태다. 실패한 잡만 다시 돌려 모두 초록을 확인했다.
- 병합 직전에 티켓 12(b4c09fe2, #222)가 `origin/dev`에 병합돼 합쳤다(충돌 없음). 생성 파일 둘은 다시 내보내도 차이가 없고 작업 개수는 70 그대로다.

## 다음

- 티켓 09(지식베이스에서 그룹을 빼고, 일이 겹쳐도 뺀 그룹의 조각이 되살아나지 않게 한다)가 이 티켓에 막혀 있었고 이제 열린다. 09는 "든 그룹" 절의 그룹을 빼는 단추를 더하고, 빼는 요청과 이 티켓의 그룹 넣기가 겹치는 자리(빼기 뒤 정리 중에 다시 넣는 경우)를 맡는다. 이 티켓의 잠금 순서(그룹 행, 지식베이스 행, 작업 행)와 `reconcile_knowledge_base.py` 독스트링의 "소속을 바꾸는 요청과 겹치는 틈" 문장을 09가 이어받는다.
- 열린 설계 사항(사용자 판단이 필요하다): 명세 258줄은 이미 든 그룹을 다시 넣는 것을 "맞추기 작업이 끝까지 돌지 못한 문서를 다시 잇는 손잡이"로 정하는데, 화면 22는 이미 든 그룹을 "이미 들어 있음"으로 보이고 고를 수 없게 한다. 그래서 화면에서는 그 손잡이에 닿을 수 없다. API로는 다시 넣기가 멱등이라 그대로 되고 시험이 있다. 화면에서도 닿게 하려면 화면 22의 설계를 바꿔야 하므로 이 티켓이 정하지 않았다. 명세를 고칠지 화면을 고칠지는 사용자가 정한다.
- 형제와 겹침은 해소됐다. 티켓 13(#223), 07(#224), 12(#222)가 모두 이 PR보다 먼저 병합돼 `origin/dev`를 합쳤고 계약 파일과 오퍼레이션 수(70)를 다시 맞췄다. 남은 형제는 워크트리 `glossary-release-number-names`(`admin_knowledge_base_api.py`, `test_admin_api.py`, `test_admin_knowledge_bases.py`, `round_trip.py`를 함께 고친다)뿐이다.
- 하네스 후보(사용자 판단): CI의 `python` 잡 `timeout-minutes: 15`가 거의 찼다(이 PR에서 한 번 걸렸다. 직전 dev 푸시 실행은 14분 39초였다). 워크플로 변경이라 이 PR에 섞지 않았고, 제한을 늘릴지 시험을 나눌지 따로 정할 일이다.
- 후속 티켓 후보: `lock_queued_documents`의 묶음 사이 교착 의심(위 "남긴 것"). 같은 문서 ID에 걸친 두 묶음을 두 연결에서 엇갈려 잡는 시험으로 부르는 것이 첫 일이다. 받는 쪽 티켓은 아직 없다.
