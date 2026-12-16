# group-kb 02: 그룹과 지식베이스를 이름 대신 UUID로 받고 UUID를 함께 내보낸다 · 2026-12-17

`group-kb` 기능의 둘째 티켓(`.scratch/group-kb/issues/02-uuid-for-groups-and-knowledge-bases.md`)을 `/implement`로 구현한 세션의 기록이다(Sonnet 5.5). 브랜치는 `feature/02-uuid-for-groups-and-knowledge-bases`이고 기준은 `origin/dev`다. 범위는 PR과 병합까지다.

## 준비

- 워크트리 격리 세션에서 시작했다. 티켓 01(원칙 VII의 예외, PR 207)은 dev에 병합되어 있었고 헌법은 3.0.0이다.
- 컨텍스트가 두 번 압축되어 중간부터는 요약을 이어받아 일했다.
- 먼저 이름을 받던 자리를 모두 찾아 표를 만들었다(MCP 검색 도구, 수집 API, `ingest --group`, 관리 API의 주소와 질의, 토큰 발급, 검색 시험, 원천 만들기). 입력은 UUID만 받게 하고 인자 이름은 그대로 두었다.

## 한 일

- 입력: REST는 UUID 타입 칸이라 이름을 보내면 FastAPI가 422 `validation_error`로 거부한다. MCP는 `parse_uuid`(`server/tool_support.py`)가 `invalid_argument`로 거부하고 오류에 보낸 값을 싣지 않는다. 명령 `ingest --group`은 argparse 타입(`main.py`의 `_uuid`)이 인자 오류로 끝낸다. 없는 UUID는 `knowledge_base_not_found`와 `group_not_found`이고, 검색의 그룹 거르기에서 없는 그룹은 오류 없이 빈 결과다. 적지 않으면 기본 지식베이스와 기본 그룹을 쓴다(기본 그룹은 아직 이름 `default`로 찾는다. 표시 칸은 티켓 03이 더한다).
- 저장소 포트: `get_knowledge_base_by_id`와 `list_groups_of_knowledge_base`를 더했다(`domain/ports.py`, `adapters/postgres/catalog.py`).
- 출력 칸: 그룹과 지식베이스 응답의 `id`, 지식베이스의 `is_default`, 검색 결과의 `knowledge_base_id`, 문서 정보의 `group_id`, 지식베이스 목록 도구의 `id`와 `groups`, 문서 응답의 `group_id`와 색인 줄의 `knowledge_base_id`, 원천 응답의 `group_id`, 검색 시험 응답의 `knowledge_base_id`.
- 모양이 바뀐 칸: 문서 정보 도구의 `chunk_counts`(사전에서 `{knowledge_base_id, knowledge_base, chunk_count}`의 목록)와 토큰 응답의 `knowledge_bases`(이름의 목록에서 `{id, name}`의 목록). 토큰은 지운 지식베이스를 `name: null`로 낸다. 토큰의 범위 밖 지식베이스를 목록과 문서 정보에서 빼는 규칙은 그대로다.
- 설명 글: 검색 도구의 설명에 "지식베이스와 그룹은 이름이 아니라 UUID로 가리키고, 그 UUID는 list_knowledge_bases에서 얻는다"를 더했고, `knowledge_base` 인자와 `filter.groups`의 설명도 UUID로 고쳤다.
- 계약: `format_version`은 `1.1.0` 그대로, 주소 `/api/v1`도 그대로, `operation_id`도 그대로다. `openapi.json`과 웹 API 코드를 다시 만들었다.
- 화면(웹 작업자에게 맡겼다): API 코드를 다시 만들고, 대시보드의 재색인 시작과 검색 시험과 원천 만들기 창이 UUID를 보내게 했다. 검색 시험의 첫 선택은 `is_default`로 고른다. 토큰 발급 창의 지식베이스 칸을 여러 개 고르기(`MultiSelectField`)로 짓고(앱 안에 두었다), 토큰 목록은 지운 지식베이스를 보인다. 아이콘 둘(`chevron-down`, `circle-off`)과 사진 정답 28장을 더했다. 브라우저 장면의 MCP 도우미 `searchHits`는 UUID를 받는다.
- 문서: 업그레이드 원고 `docs/release-notes/upgrade/uuid-for-groups-and-knowledge-bases.md`, 루트 README의 `ingest --group` 예시, 업그레이드 견본(`tests/upgrade/samples/0.1.0-rc.3/README.md`)의 5단계.
- 시험: 이름으로 쓰던 시험을 UUID로 고치고, 자리마다 이름은 422(`invalid_argument`), 없는 UUID의 결과, 적지 않은 호출의 기본값, 더한 UUID 칸을 본다. 시험 지원 코드(`tests/support/round_trip.py`)는 이름을 UUID로 바꿔 주는 도우미를 갖게 해 고칠 시험의 수를 줄였다.

## 확인한 것

- 서버와 작업자의 로그와 오류 글에는 지식베이스나 그룹의 이름을 끼워 넣는 곳이 없다(`git grep`으로 보았다). 그래서 티켓 14번 항목(이름 뒤에 UUID를 괄호로 붙이는 로그)이 적용될 자리가 없었고, 그 꼴을 보는 단위 시험도 더하지 않았다. 준비 명령의 "재색인 필요" 줄은 03이 고친다.
- 살아 있는 문서(ADR, 헌법, PRD, 용어집, 안내)에는 옛 이름 표현이 남지 않았다. 코드의 독스트링과 주석에는 남아 있었고(`domain/entities.py`의 `SearchFilter`, `app/admin_groups.py`, `Icon.stories.tsx`의 개수) 셀프 리뷰 표준 축이 잡아 고쳤다. 닫힌 기능의 명세와 티켓은 기록이라 고치지 않았다.
- 검사: `ruff check`, `ruff format --check`, `pyright`, `lint-imports`가 초록이다. 전체 pytest는 8058개 통과, 실패 0이다(32분 7초, 다른 세션과 겹쳐 돌았다). 웹은 작업자가 `pnpm -C web verify` 통과(62개 파일 1758개 시험)와 사진 비교 정답 갱신(554건 통과)을 보고했다. 브라우저 장면(e2e)은 이 PC에서 돌리지 못했고 CI가 돈다.
- 첫 커밋 시도(02:01~02:20, 19분)가 pre-commit의 `check-mutations` 훅 하나에서 실패했다. 이 커밋이 고친 소스 때문에 변이 표 일곱 항목의 `old` 글이 소스에서 한 번도 나오지 않았다(검색 시험 화면, 토큰 화면 둘, 수집, 검색 둘, 가져오는 원천). 항목마다 새 소스 글에 맞춰 `old`와 `new`를 고쳤고(수집의 "없는 그룹을 거르지 않는다"는 `require_group`의 `if found is None`을, 검색의 그룹 변이는 `_group_ids`의 반환을 겨냥한다), `uv run python tools/mutate.py --staged`가 문제 0으로 끝나는 것을 보고 다시 올렸다. 이 명령은 pytest 없이 몇 초에 끝난다.
- 첫 전체 시험에서 69개가 실패했다. 모두 시험이 이름을 넘기거나 옛 응답 모양을 읽던 것이었고 제품 코드의 결함은 없었다.

## 회고

후보 다섯을 냈다. 승인 0, 기각 5, 넘김 0이다. 셀프 리뷰 두 축의 보고와 반영은 받는 턴에 이 일지에 옮기고, 그 결과는 이 절 뒤의 "셀프 리뷰" 절에 적는다.

1. **[Minor] 이 세션의 전체 시험이 다른 세션과 겹쳐 32분 7초가 걸렸고, 중재 세션이 겹친 실행을 알렸다.** 기각. 사건은 두 가지다. 내가 맡긴 웹 작업자가 사진 비교 정답을 갱신하는 동안 전체 pytest를 함께 띄운 것과, 그 사이 여유 메모리가 1.3GB까지 내려간 것이다. 시험은 한 건도 실패하지 않았고 잃은 작업도 없다. 같은 처방(세션 사이 한 번에 하나만 돌리기)을 든 열린 항목 `precommit-oom-under-sibling-sessions`가 프로세스가 죽는 쪽만 세고(앞 회고의 판정), 이번에는 죽은 프로세스도 흔들린 시험도 없어 회차를 더하지 않았다. 중재 세션의 슬롯 요청 규칙을 사용자가 정했으므로 그 규칙대로 따랐다.
2. **[Nit] 손으로 친 전체 pytest 뒤에 커밋의 pre-commit이 전체를 다시 돈다.** 기각. 열린 항목 `manual-full-pytest-sequential`은 병렬 없이 돌아 한 시간 가까이 걸린 일을 센다. 이번에는 `-n 4`를 붙여 돌렸고 `implement` 스킬이 끝에 전체 한 번을 요구한다. 이 항목이 세는 사건이 아니다.
3. **[Nit] 편집 도중 pyright 진단이 낡은 상태로 떴다(정의되지 않은 이름, 쓰지 않은 변수).** 기각. 낡았다고 판정하고 마지막 pyright 실행(오류 0)으로 확인했다. 열린 항목 `stale-editor-pyright-diagnostics`가 이미 같은 일을 다루고 이번에는 그 진단을 따라 잘못 고친 일이 없어 회차 사건이 아니다.

4. **[Minor] 첫 커밋 시도가 `check-mutations` 훅에서 실패했다(변이 표 일곱 항목의 `old`가 깨짐).** 기각. 훅이 커밋 자리에서 그 일을 막아 제 몫을 했고 잃은 작업도 없다. 비용은 19분의 커밋 슬롯 하나다. `implement` 스킬이 커밋 전에 `mutate.py --staged`를 시키는 문장이 이미 있어 새 지침이나 검사가 처방이 아니고, 이 세션이 그 문장을 놓친 것이다. 같은 실수의 첫 사건이라 대기열에 올리지 않고 일지에만 남긴다.

5. **[Minor] pydantic의 검증 오류 글이 보낸 입력의 글자를 되울린다(UUID 파싱 오류 `found `m` at 0`).** 기각. PR 직전 리뷰가 잡았고 이 변경에서 `validation_issue_of`에 고정 문구와 시험을 더해 고쳤다(위 "PR 직전 리뷰"). 같은 꼴(`union_tag_invalid`)은 앞서 같은 함수에서 고쳐졌고, 대기열에 이 일을 다룬 항목은 없다(`tools/queue_open_rows.py`가 맞은 항목 없음). 리뷰가 제 몫을 한 첫 사건이라 대기열에 올리지 않는다. pydantic 오류 글을 되울리는 세 번째 꼴이 나오면 입력을 실을 수 있는 `type` 목록을 검사로 세운다.

그 밖에 `sleep` 뒤 `tail`로 기다리는 명령과 `git` 복합 명령을 앱 가드가 그 자리에서 막았다(둘 다 나눠서 다시 쳤다). 막은 가드가 제 몫을 한 일이라 기각이다.

일지에만 남기는 것: 만료한 항목 둘(`probe-stub-own-limit-confounds`, `read-main-checkout-path-from-worktree`. `tools/queue_open_rows.py`와 `--ref origin/dev`가 모두 가리켰다. 상태 줄을 `만료 2026-12-17`로 고쳤다).

## 셀프 리뷰

범위: base `f9df0fbb`(origin/dev와의 merge-base), 변경 파일 약 110개(사진 제외), 커밋 0개, 미추적 7개(일지, 업그레이드 원고, `MultiSelectField` 셋, `ids.ts`와 그 시험). 표준 축과 명세 축을 나란히 돌렸다(표준 축은 sonnet·high).

**표준 축.** Critical·Major 없음. 모두 Minor 이하다.
- 고친 것: `domain/entities.py`의 `SearchFilter` 독스트링(없는 그룹 이름만 준 경우를 UUID로), `Icon.stories.tsx`의 "스물넷"(스물여섯으로), `MultiSelectField.tsx` 머리 주석의 "같은 이름이 둘일 수 있어"(이름 칸은 `unique`라 사실이 아니다. 이름은 바뀔 수 있어 `id`로 가른다고 고쳤다), `app/admin_groups.py` 독스트링과 `GroupResponse.id` 설명(원천 만들기의 `group`을 더했다. 계약 파일과 웹 API 코드를 다시 만들었다), `admin_queries.py`의 쓸모없는 별칭 `group_id = group`, `read_documents.py`의 `ChunkCount`를 쓰기 전에 정의(문자열 주석이 없어졌다).
- 중복 코드: 기본 그룹이면 `get_group(DEFAULT_NAME)`, 아니면 `get_group_by_id`로 가르고 없으면 `group_not_found`를 내던 분기가 `app/ingest.py`와 `app/pull_sources.py`에 되풀이되어 `app/default_records.py`의 `require_group` 하나로 뽑았다. 03이 "기본" 표시 칸을 더하면 이 한 곳만 고치면 된다.
- 업그레이드 원고: "고칠 곳은 다섯이다"를 "넷"으로 고쳤고(그룹이나 지식베이스를 적지 않은 호출은 고칠 것이 없다는 문장으로 내렸다), "다른 항목을 가리킬 수 있다"는 ADR 0030 Consequences와 어긋나 그 문장을 그대로 따라 고쳤다(그 UUID의 항목이 없으면 지식베이스와 수집의 그룹은 "없다" 오류, 검색의 그룹 거르기는 오류 없이 빈 결과). 원고가 길다는 지적은 한 단락 안에서 번호 붙은 넷으로 줄였다.
- 남긴 것: 웹 `TokenTable.ScopeCell`이 `format/tokens.ts`의 `deletedText`와 같은 판정(삭제된 것이 하나뿐이고 이름 있는 것이 없는가)을 따로 한다(Minor). 웹 코드를 고치면 사진 비교를 다시 돌려야 해서(약 15분, 슬롯) 이 PR에서는 두고, 삭제된 지식베이스의 화면을 짓는 티켓 10의 메모에 넘겼다. `tests/support/round_trip.py`와 `test_admin_search.py`와 `pull_source_http.py`의 "표 이름만 다른" 도우미 셋, 지식베이스 목록의 그룹 조회가 지식베이스마다 한 번씩인 것(기존 `count_live_documents`도 같은 꼴)은 Nit이라 남긴다.

**명세 축.** Critical·Major 없음.
- 확인한 것: 입력 아홉 곳이 모두 UUID만 받고(REST 422, MCP `invalid_argument`, CLI 인자 오류), 출력 칸과 모양 바뀐 칸, 설명 글, 범위 밖 지식베이스 규칙이 있다. `format_version` 1.1.0, `/api/v1`, `operation_id` 63개가 그대로다. 교차(d)에서 틀린 동작이 나는 자리는 없었다.
- 고친 것: 검색 시험 화면의 첫 선택이 `is_default`로 정해지는지 고정하는 시험이 없었다(시험 견본이 이름 `default`만 기본으로 만들어, 코드가 이름으로 되돌아가도 초록이었다). 기본 지식베이스의 이름을 `default`가 아닌 것으로 둔 시험을 `SearchTestPage.test.tsx`에 더했다. 수집 API의 빈 `group` 칸이 예전에는 기본 그룹이었고 지금은 422인 것(`test_ingest_models.py`가 빈 글자를 거부하는 것은 이미 본다)은 업그레이드 원고에 한 문장으로 적었다. `adapters/ingest_command.py` 독스트링은 core 명세와 이 기능 명세를 나눠 인용하게 고쳤다.
- 남긴 것: 티켓의 14번 항목(이름 뒤에 UUID를 괄호로 붙이는 로그와 그 꼴의 단위 시험)은 붙일 자리가 없어 `[x]`에 그 사실을 적었다. 토큰 목록의 삭제된 지식베이스 표시와 새 아이콘 `circle-off`는 티켓 문장(그 표시는 10이 짓는다)을 넘은 범위다. 응답의 `name`이 `null`이면 화면이 무엇이든 그려야 하고 그림(tok-list)이 있어 지었다. 이 PR에서 걷어 내면 사진 정답도 다시 만들어야 해서 두고, 10 티켓 끝에 새로 짓지 말고 맞는지 보고 시험만 더하라는 메모를 달았다.

다시 돌린 명령: `ruff check`, `ruff format`, `pyright`, `lint-imports`가 초록이다(독스트링과 `require_group` 반영 뒤). 고친 웹 시험 한 파일(`SearchTestPage.test.tsx`)은 26개가 통과했다. 커밋 8cc8bfcc의 pre-commit이 전체를 돌렸고 통과했다(병렬 검사 923초 안에 pytest 923초, web 395초, pyright 49초, 변이 표 점검 포함. 첫 시도는 `check-mutations`에서 막혔고 위 "확인한 것"에 적었다).

## PR 직전 리뷰

`coderabbit-review` 서브에이전트(CodeRabbit CLI 0.7.5, `Seat: not assigned`, `Plan: Free`)가 `review_completed`로 끝까지 돌았다. 범위는 base `f9df0fbb` 이후 커밋 8cc8bfcc 하나다. CodeRabbit의 지적 5건 가운데 유효 1건, 오탐 4건이었고 서브에이전트가 직접 찾은 2건을 더해 유효 3건이다. Critical·Major는 없다. 권한 경계(범위 밖 UUID로 조각 수, 그룹, 문서가 새는지), UUID 모양 이름이 다른 항목을 가리키는지, `require_group`·`_group_ids`·`parse_uuid`는 통과였다.

- 고친 것(Minor, 둘):
  - UUID가 아닌 입력의 422 오류 글에 pydantic이 `found `m` at 0`처럼 보낸 글자와 길이를 되울린다(`server/problems.py`의 `validation_issue_of`). 원칙 V와 ADR 0015의 "입력 값은 싣지 않는다"에 어긋난다. 직접 돌려 확인했다(입력 `my-secret-name`이 `found `m` at 0`으로 돌아왔다). 갈래 값을 되울리는 `union_tag_invalid`를 같은 함수가 이미 고정 문구로 바꾸고 있어 같은 자리에 `uuid_parsing`을 더했다. 시험(`tests/server/test_problems.py`)을 먼저 써서 빨강을 보고 고쳤다. 이름 칸이 UUID 타입이 되며 노출면이 넓어졌으므로 이 PR에서 고친다.
  - `MultiSelectField`의 모두 빼기가 `picked.length === 0`이면 꺼져, 값에는 있지만 목록에 없는 UUID(고른 뒤 지워진 지식베이스)만 남으면 비울 수 없었다. 기준을 `value.length === 0`으로 고쳤다. 시험을 먼저 써서 빨강을 보고 고쳤다. 이야기(stories)의 값은 모두 목록 안에 있어 사진 정답은 바뀌지 않는다.
- 남긴 것: `list_knowledge_bases`가 지식베이스마다 `count_live_documents`와 `list_groups_of_knowledge_base`를 따로 부르는 N+1(Minor). 기존 `count_live_documents`가 이미 같은 꼴이고 지식베이스 수가 적어 두었다. 한 장소에 모아 부르는 일은 지식베이스 목록을 다시 만지는 티켓에서 한다.
- 오탐 넷: 그룹 생략이 문자열 `default`로 넘는다는 것(`default_records.py`, 진입점이 `None`을 넘긴다), `admin_knowledge_bases.py`에 이름이 넘어온다는 것(호출부가 `UUID`를 넘긴다), `chunk_counts` 소비자가 안 바뀌었다는 것(`read_tools.py`가 `ChunkCountItem`으로 옮긴다), 검색 시험 화면이 이름을 보낸다는 것(`known`과 `chosen` 모두 `id`로 간다).
- 서브에이전트가 짚은 참고: `UUID()`는 중괄호, `urn:uuid:`, 하이픈 없는 32자도 받아 한 UUID에 표기가 여럿이다. 무해해서 두었다.

고친 뒤 다시 돌린 것: `tests/server/test_problems.py` 16개와 `MultiSelectField.test.tsx` 8개가 통과했다. 커밋의 pre-commit 전체는 이 고침을 싣는 두 번째 커밋이 돌고, 그 결과는 PR 본문에 적는다.

## 다음

**다음 작업은 group-kb 03이다**(`.scratch/group-kb/issues/03-default-flag-and-bootstrap-keeps-settings.md`. 그룹의 "기본" 표시와 준비 명령). 02가 병합되면 03이 막힌 것이 없다. 새 세션에서 `/implement`로 연다.

03이 02에서 넘겨받는 것:
- 기본 그룹은 아직 이름 `default`로 찾는다(`app/ingest.py` 등의 기본 그룹 찾기). 03이 "기본" 표시 칸을 더하면 그 찾기를 표시로 바꾼다.
- 준비 명령(`migrate`)이 찍는 "재색인 필요" 한 줄의 이름 뒤에 UUID를 붙이는 일은 03이 한다.
- 지식베이스 응답의 `is_default`는 02가 더했다. 화면의 검색 시험은 이것으로 첫 선택을 고른다.

이어받을 상태:
- 병합은 워크트리에서 하므로 이 세션은 주 체크아웃을 당기지 않는다. 새 세션이 워크트리에 들어가기 전에 `tidy-checkouts`를 먼저 돈다.
- `14-reindex-version-switch` 워크트리는 사람에게 넘긴 상태다(앞 일지). 이 세션이 지운 워크트리는 없다.
- 이 PC에서 다른 세션이 검사를 겹쳐 돌리면 커밋이 흔들린다. 한 번에 한 세션만 무거운 실행을 돌리는 순서를 중재 세션이 정했다(전체 pytest, 커밋, 사진 비교 정답 갱신은 먼저 슬롯을 요청한다). 훅은 건너뛰지 않는다.
- 글자 충돌 후보: 워크트리 `glossary-release-number-names`가 이 PR과 같은 서버·시험 파일을 많이 고치고 있다(`tools/sibling_overlap.py` 출력). 나중에 병합하는 쪽이 푼다.
