# group-kb 12: 검색에 나오지 않는 문서를 "지식베이스 없음"으로 보인다 · 2026-12-21

`group-kb` 기능의 열두째 티켓(`.scratch/group-kb/issues/12-no-knowledge-base-status.md`)을 구현한 세션의 기록이다(Sonnet 5.5). 브랜치는 `feature/12-no-knowledge-base-status`이고 기준은 `origin/dev`(c33d716f)다.

## 한 일

- 서버: 문서 상태(`OverallStatus`)에 `no_knowledge_base`를 더했다. 지워지지 않았고 파싱을 마친 문서 가운데 볼 판이 하나도 없으면 이 값이고, 볼 판이 있고 모두 색인이 끝났으면 `indexed`다. SQL 조건(`adapters/postgres/overall_status.py`)과 파이썬 규칙(`app/admin_queries.py`) 두 쪽을 함께 고쳤다. 대시보드의 문서 수와 응답에 `no_knowledge_base`를 더했고 `total`은 여섯 값의 합이다. 계약 파일과 웹 API 코드를 다시 만들었다. "다시 수집"의 열린 상태(실패, 건너뜀)는 그대로라 새 상태에서는 거절된다.
- 화면: 상태 표지에 "지식베이스 없음"(점선 원 아이콘과 점선 테두리), 문서 목록의 상태 거르기 선택지와 기본 읽기 상태, 그룹으로 거른 목록 위의 안내 줄(`NoKnowledgeBaseNote`), 대시보드의 숫자 카드(점선 원 아이콘과 수, 문서 화면으로 가는 링크), 문서 하나 화면의 조각 자리 알림(`NoKnowledgeBasePanel`, 화면 6)을 더했다. 안내 줄과 알림의 "그룹을 지식베이스에 넣기"는 지식베이스 목록(`/knowledge-bases`)으로 간다.
- 시험: `tests/app/test_overall_status.py` 한 표에 "지식베이스 없음" 줄과 건너뜀·실패·대기·지움 줄을 더했고 현재 판이 없는 지식베이스만 든 그룹도 넣었다. 서버 시험은 대시보드의 일곱 칸(`tests/server/test_admin_dashboard.py`)과 문서 목록의 상태 거르기(`tests/server/test_admin_document_overall_status.py`), 다시 수집 거절(`tests/app/test_reingest_document.py`)이다. 화면 단위 시험은 문서 목록, 문서 하나, 대시보드 페이지 시험과 새 스토리 여섯이다.

## 셀프 리뷰

범위: base `c33d716f`(origin/dev와 같다), 변경 파일 31개(추적), 미추적 6개, 커밋 0개. 표준 축(sonnet·high)과 명세 축을 나란히 돌렸다. 표준 축 서브에이전트가 시험(vitest)을 직접 돌렸다. 중재 세션의 슬롯 규칙 밖이라 브리프에 시험 금지를 적지 않은 내 잘못이다(다음 리뷰부터 브리프에 적는다).

**표준 축.**
- 고친 것:
  - `web/apps/admin/api/documents/index.test.tsx`가 "지우지 않은 다섯 상태"를 기대해 빨갰다(내가 선택 실행에 이 파일을 넣지 않았다). 여섯 상태로 고쳤다.
  - 낡은 문장: `api/documents/index.ts`의 "지운 문서를 뺀 다섯"을 여섯으로, `DashboardNumbers.tsx` 머리의 링크 설명에 새 카드를 더했고, `StateBadge.tsx` 머리에 점선 원은 `DashedCircleIcon`이 그린다고 적었고, `format/documents.ts` `emptyChunksMessage`의 독스트링에 지식베이스 없음 갈래가 완전성 때문에 있다고 적었고, 이 일지의 "새 스토리 다섯"을 여섯으로 고쳤다.
  - 시험의 그룹 이름 "고아"와 변수 `orphan`이 `GLOSSARY.md`의 피할 말 "고아 문서"와 겹쳐 "무소속"과 `ungrouped`로 바꿨다.
- 남긴 것:
  - "그룹이 어느 지식베이스에도 들어 있지 않아" 문장이 현재 판이 없는 지식베이스만 든 그룹(시험의 g5)에는 거짓이다. 명세가 "볼 판이 하나도 없으면"으로 가르고, 그 상태는 관리 API로 만들 수 없다(생성이 첫 현재 판을 함께 만든다). 문장을 바꾸지 않는다.
  - 사진 정답(`visual/snapshots/`)은 슬롯 안에서 `visual:admin:update`로 갱신한다(티켓 "사진 비교에 화면 6과 상태 표지를 더한다").
  - Repeated Switches(상태 하나를 더하자 열 곳 넘게 고쳤다), `DashedCircleIcon`과 `StateBadge`의 `Drawn`이 svg 속성을 되풀이하는 것, `LinkedCount`의 `danger`와 `icon` 두 길, `.scratch/admin/spec.md`의 옛 "다섯": 판단·Nit이라 남긴다(admin 명세는 group-kb 명세가 덮는다).

**명세 축.** 서브에이전트가 파이썬 시험은 돌리지 않았고 웹은 prettier 검사만 돌렸다.
- 고친 것:
  - 문서 목록의 안내 줄(`NoKnowledgeBaseNote`)이 지금 쪽에 "지식베이스 없음" 문서가 있어야만 떴다. 그룹으로 거르고 상태까지 거르거나 쪽이 넘어가면, 그룹이 지식베이스에 들지 않았는데도 안내가 사라졌다(그림 `doc-list`는 그룹으로 거르면 보인다). 그룹 응답의 `knowledge_bases`가 비었는지(`format/groups.ts`의 `isUnused`, 파일 올리기 창의 경고가 쓰는 판정)로 바꿨고, 목록이 비어도 안내가 남게 표 위가 아니라 목록 앞으로 옮겼다. 시험을 이 기준으로 다시 썼다(안 든 그룹, 상태까지 걸러 빈 목록, 든 그룹, 그룹으로 거르지 않음).
  - 대시보드 카드의 점선 원 아이콘이 링크의 강조색을 따랐다. 그림(`dash.dc.html`)은 아이콘만 흐린 글자색 `span`으로 감쌌다. 같게 맞췄다.
  - `web/apps/admin/testing/dashboard.ts`가 `prettier --check`에서 빨강이었다. 서식을 맞췄다. 티켓 마지막 칸 "`pnpm -C web verify`가 초록"은 슬롯에서 돌려 확인한다.
  - 표 시험의 틈 셋을 줄로 더했다. 지운 원천과 판 없는 그룹이 겹치는 줄, 지식베이스 둘에 들고 한쪽에만 판이 없는 그룹의 두 줄(성공과 행 없음), 폐기된 판뿐인 지식베이스만 든 그룹 줄. 아직 돌리지 않았다(전체 시험에서 처음 돈다).
- 남긴 것:
  - 사진 정답 갱신이 아직 없다는 지적(a1)은 슬롯 안에서 `visual:admin:update`로 한다(위 표준 축과 같다).
  - `emptyChunksMessage`의 지식베이스 없음 갈래가 죽은 코드라는 지적: `switch`가 모든 상태를 가르는 형태라 갈래를 빼면 타입 검사가 깨진다. 독스트링에 까닭을 적었다.
  - 화면이 지식베이스 없음 문서를 다시 읽지 않는다는 지적(`isUnfinished`가 대기와 수집 중만 센다): 다른 운영자가 그룹을 넣어도 새로고침 전까지 "지식베이스 없음"으로 남는다. 기존 문서 화면이 완료 상태를 다시 읽지 않는 것과 같은 규칙이라 이 티켓에서 바꾸지 않는다.
  - 그룹을 지식베이스에서 빼고 맞추기 작업이 끝나기 전까지의 문서 상태(조각이 남아 있어도 소속이 없으면 곧바로 "지식베이스 없음"), 작업이 돌기 전에 소속을 되돌리는 경우: 상태를 조각이 아니라 소속으로 정하는 것은 명세 "문서 상태"의 결정이고 쓰기 차례는 티켓 09(그룹 넣기·빼기)가 맡는다.

PR 직전 리뷰에 밀 주장(이번에 새로 쓴 사실 문장, 따옴표 없이 옮긴다): 그룹으로 거른 목록은 그 그룹이 어느 지식베이스에도 들지 않았으면 상태와 쪽에 상관없이 안내를 보인다(`DocumentsPage.tsx`). 상태 일곱은 서로 겹치지 않고 문서를 빠짐없이 나눈다(`overall_status.py`, 표 시험의 지운 원천·판 없는 그룹 줄 포함). 다시 수집은 실패와 건너뜀에만 열려 지식베이스 없음에서는 `document_not_retryable`로 거절된다(`reingest_document.py`와 시험).

## PR 직전 리뷰(CodeRabbit CLI 0.7.5)

범위: 커밋하지 않은 변경 36개 파일. `Seat: not assigned`로도 `review_completed`까지 돌았다. 서브에이전트에는 시험 실행을 금지했고, 린트 두 가지만 돌렸다(둘 다 통과). 밀 주장 넷(일곱 상태의 나눔, 다시 수집 거절, 안내 줄 조건, 대시보드 `total`)은 모두 성립했고 Critical·Major는 없었다.
- 고친 것:
  - `DocumentPage.test.tsx`의 새 시험이 헤딩을 기다린 뒤 파싱 결과를 동기 `getByText`로 찾았다. 파싱 결과는 별도 요청이라 늦게 올 수 있어 `await findByText`로 바꿨다.
  - `NoKnowledgeBaseNote.tsx` 머리 주석이 "지식베이스 없음인 문서가 있으면"이라 쓰고 실제 조건은 거른 그룹이 지식베이스에 들지 않았는가였다. 주석을 조건대로 고쳤다. 그림의 문구("이 문서들이 검색되지 않습니다")는 그대로 둔다(문서가 없는 그룹에서도 뜨는 것은 의도한 동작이다).
- 남긴 것:
  - 성능(Minor, 조치 없음): `indexed` 조건에 볼 판 존재 검사가 하나 더 들고 `no_knowledge_base`가 하나 더 붙어 대시보드의 여섯 번 세는 쿼리마다 상관 `EXISTS`가 3~4개다. `knowledge_base_groups`의 PK가 `(knowledge_base_id, group_id)`라 `group_id` 조회는 앞 열을 못 쓰지만 표가 지식베이스 수 규모로 작다. 실측하지 않았다.
  - 지식베이스마다 건설 중인 판이 하나라는 전제는 DB 제약이 아니라 `start_reindex` 검사가 지킨다. 깨지면 SQL(모두 봄)과 파이썬(처음 만난 판만 봄)이 갈린다. 이번 변경이 만든 틈이 아니라 남긴다(모듈 머리 글에 이미 적혀 있다).
  - 오탐: `emptyChunksMessage`의 도달하지 않는 갈래(완전성을 위한 것), 대시보드 카드 링크가 상태 거르기 없이 `/documents`로 가는 것(수집 대기·실패 카드와 같다).

## 확인한 것

한 슬롯 안에서 한 번씩 돌렸다(중재 세션 `커밋 실패 중재 처리`의 신호를 받고).
- `pnpm -C web verify`: 초록. 71개 파일, 시험 1985건 통과(약 6분).
- `pnpm -C web visual:admin:update`: 684건 통과(20.7분). 바뀐 사진은 의도한 것뿐이다. `StateBadge`(전체 상태, 문서 상태)와 `DashboardView` 스토리들(숫자 카드가 일곱 칸이 됨)이 갱신됐고, 새 스토리 여섯(`NoKnowledgeBaseNote`, `NoKnowledgeBasePanel` 둘, `DocumentHeader`, `DocumentTable`, `DashboardView`)의 사진이 새로 생겼다.
- `uv run python tools/run_checks.py`: 초록. pytest 통과(1368초), pyright 둘, lint-imports, check-type-escapes, check-instructions 등 통과. 이 판에서 표 시험의 새 줄 넷(폐기된 판뿐인 그룹, 판 있는 쪽만 성공, 판 있는 쪽 행 없음, 지운 원천의 지식베이스 없음)이 처음 돌았고 모두 통과했다.
- 첫 커밋 시도의 pre-commit: 전체 시험 8612건 가운데 하나(`tests/contract/test_first_round_trip.py`의 `test_조사가_달라도_한국어_질의가_형태소로_키워드_검색된다`)가 `httpcore2.ReadTimeout`으로 빨개 막혔다(1390초). 같은 코드로 앞서 돈 `tools/run_checks.py`는 통과했고 그 시험만 따로 돌리면 11초에 통과했다. 부하에서만 나는 읽기 제한 사례이고 대기열 `server-test-readtimeout-under-load`에 12회차로 더했다. 중재 세션의 지침대로 같은 변경을 다시 커밋한다(훅은 건너뛰지 않는다).
- 둘째 커밋 시도의 pre-commit: 전체 시험 8612건 가운데 다른 하나(`tests/adapters/test_diag_activity_reader.py`의 `test_잠긴_표의_읽기를_한도로_끊기를_되풀이해도_쥔_연결이_늘지_않는다[로그인_기록]`)가 `settled == before_connections`에서 `assert 1 == 2`로 빨개 막혔다(1378초). 서버 접속 수를 세는 값이 병렬 작업자와 겹쳐 흔들린 경합으로 보이고, 이 변경은 그 시험이 읽는 코드를 건드리지 않았다. 그 파일만 따로 돌리면 7건이 6초에 통과했다. 부하에서만 빨간 시험의 새 사례라 일지에만 적고 대기열 항목은 만들지 않는다(종류를 닫아 둔 결정). 같은 변경을 다시 커밋한다.
- 커밋의 pre-commit 최종 결과는 커밋 뒤 PR 본문에 적는다.

## 회고

후보 열 가지를 냈다. 승인 여섯(기존 항목 다섯에 회차를 더했고 새 항목 하나), 기각 넷, 넘김 없음. 만료 하나를 닫았다.

**승인**(반영은 하지 않고 대기열에 둔다. 추가 기준 횟수(다섯 번째)를 지났거나 이르는 항목이라 chore가 반영한다):
1. `stale-editor-pyright-diagnostics` 5회차. 사건: 가상환경이 늦게 만들어져 편집기가 `import` 해석 실패 진단을 붙였고, 읽고 `uv run pyright`로 0 errors를 확인한 뒤에야 낡은 진단으로 판정했다. 5회차에 이르러 chore 배치 조건이다.
2. `documents-page-count-test-races-list-fetch` 8회차. 사건: `DocumentPage.test.tsx`의 새 시험이 헤딩만 기다린 뒤 별도 요청으로 오는 파싱 결과를 동기 `getByText`로 찾았다. PR 직전 CodeRabbit CLI가 CI 전에 잡았다. 그 항목이 같은 꼴이 더 있는지 고칠 때 함께 훑는다고 적은 꼴이다.
3. `journal-counts-stale-after-late-edits` 8회차. 사건: 일지의 "새 스토리 다섯"이 여섯째를 더한 뒤 그대로여서 셀프 리뷰가 짚었다.
4. `surface-tests-after-implementation` 13회차. 사건: 명세 축이 낸 표 시험의 틈 셋을 구현 뒤에 표의 줄로 메웠고 처음부터 초록이었다(이미 맞게 동작하는 틈이라 빨강을 볼 수 없다. 9회차와 같은 꼴).
5. `decision-word-residue-after-fix` 17회차. 사건: 상태를 일곱으로 늘리며 "다섯"·"열두 가지"를 적은 주석 넷과 옛 개수를 기대한 시험 하나를 같은 변경에서 고치지 않아 표준 축이 잡았다. 결함 고침이 아니라 값을 더한 변경이지만 서술 문장을 옛 말로 grep해 같은 변경에서 고친다는 같은 처방이 막는 사건이다.
6. 새 항목 `review-subagent-runs-heavy-tests` 1회차. 사건: 표준 축 서브에이전트가 브리프에 금지가 없어 vitest를 직접 돌렸다(다른 세션이 무거운 실행 칸을 쥔 때와 겹칠 뻔했다). 층: `code-review` 스킬 4단계 브리프에 한 줄. 되돌림은 PR 하나. 손상 아님.

**기각**:
- 용어집 피할 말("고아 문서")이 시험의 그룹 이름과 겹침: 표준 축이 문서화된 기준(`GLOSSARY.md`)으로 잡도록 둔 자리라 리뷰가 제 몫을 했다(회차에서 뺀다). 검사로 옮기면 "고아" 같은 일반어에서 거짓 양성이 많아 하드 게이트가 못 된다.
- 파이썬 스크립트가 쓴 파일의 CRLF: 이미 있는 훅이 그 자리에서 알렸고 검사(`check_line_separators`)로 바로 고쳤다.
- 티켓의 마지막 칸("`pnpm -C web verify`가 초록")을 실행 칸을 기다리는 동안 미리 표시해 명세 축이 짚음: 같은 세션이 커밋 전에 실행하고 정정했고 비용이 없다. 실행 여부를 아는 검사는 만들 수 없다.
- 선택 실행한 vitest가 `api/documents/index.test.tsx`를 빠뜨림: 표준 축이 먼저 잡았고 웹 검증이 어차피 막는 층이다.

**만료**: `renamed-term-reintroduced-by-parallel-pr`(승인 줄의 가장 늦은 날짜 2026-12-05, 기본과 `origin/dev` 기준 두 출력 모두 만료 후보). 상태를 `만료 2026-12-21`로 고쳤다.

## 다음

- 티켓 12는 `done`이다. 이 기능의 마지막 열린 티켓이 아니다(07, 08, 10, 11, 13, 14가 남거나 다른 세션에서 돈다). 기능 계획의 `끝` 줄과 기능 단락은 마지막 티켓을 닫는 커밋이 쓴다.
- 다음 티켓은 14(설치 안내와 인수 장면)이고 07, 10, 11, 13을 기다린다.
- 형제 세션(07·08·13)이 같은 `openapi.json`과 생성된 `openapi.ts`를 건드린다. 나중에 병합하는 쪽이 `origin/dev`를 합친 뒤 계약 파일을 다시 만든다(`pnpm -C web` 쪽 생성 명령과 서버의 `openapi.json` 생성).
- 남긴 것: 문서 화면이 "지식베이스 없음"을 다시 읽지 않는 것, 그룹 빼기와 맞추기 작업 사이의 상태(티켓 09 몫), 대시보드 쿼리의 `EXISTS` 개수(실측 없음).
