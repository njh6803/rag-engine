# group-kb 10: 지식베이스를 삭제하고, 남긴 색인 버전을 작업자가 비운다 · 2026-12-22

`group-kb` 기능의 열째 티켓(`.scratch/group-kb/issues/10-delete-knowledge-base.md`)을 구현한 세션의 기록이다(Sonnet 5.6, 다른 세션이 연 세션). 브랜치는 `feature/10-delete-knowledge-base`이고 기준은 `origin/dev`(d64de408)다. 이번 세션의 범위는 구현, 리뷰, 커밋까지다(PR과 푸시는 하지 않는다). 웹 화면은 서브에이전트가 짰다.

## 한 일

- 마이그레이션 0010: `index_versions.knowledge_base_id`의 `NOT NULL`을 푼다. 빈 값이면 주인 없는 버전이다.
- 유스케이스 `app/delete_knowledge_base.py`: 한 작업 단위에서 지식베이스 행을 고치는 잠금으로 잡고(없으면 404, 기본이면 409 `knowledge_base_protected`), 색인 버전의 색인 상태를 지우고, 소속을 지우고, 색인 버전을 주인 없는 물러난 버전으로 돌리고, 지식베이스 행을 지우고, 지식베이스를 비운 맞추기 작업을 넣는다.
- 비우기: 물러난 버전 정리가 주인 없는 버전은 남은 것이 없어도 행이 있는 동안 늘 찾고, 벡터 색인, 조각, 삭제 보관함의 조각을 묶음으로 지운 뒤 행을 고치는 잠금으로 잡아 남은 것을 다시 보고 행을 지운다. 하루 한 번 정리 작업은 주인 없는 버전이 있으면 비울 맞추기 작업도 넣는다.
- 문서 삭제(`archive_chunks`)는 보관함으로 복사하기 전에 따로 한 문장으로 그 조각이 가리키는 버전 행을 `FOR KEY SHARE`로 잡는다. 이 잠금을 넣기 전에 겹침 시험이 `archived_chunks`의 외래 키 오류(23503)로 실패하는 것을 먼저 봤다.
- 삭제와 겹치는 자리: 재색인 시작은 잠근 뒤 지식베이스가 없으면 `knowledge_base_not_found`, 버전 전환 검사는 지식베이스가 빈 버전이면 바로 끝낸다.
- API: `DELETE /api/v1/admin/knowledge-bases/{knowledge_base_id}`(204, `delete_knowledge_base`), 지식베이스 하나의 응답에 `reader_token_count`(토큰 저장소를 서버 라우터에서 따로 읽는다). 권한 표, `openapi.json`, 화면의 API 코드, 오퍼레이션 수(71에서 72)를 맞췄다.
- 업그레이드 원고 `docs/release-notes/upgrade/delete-knowledge-base.md`. 업그레이드 시험의 기대값은 색인이 그대로라 바꾸지 않았다(시험 9개 통과).
- 변이 표 `.scratch/group-kb/probes/delete_knowledge_base_mutations.toml`(10건, 모두 빨강). 옛 변이 표 79개는 원문 확인이 모두 맞다.
- 회고 대기열 `open-session-send-window-not-found`: 앞 세션이 `open_session.ps1`로 새 세션을 열지 못한 일.

## 환경에서 겪은 것

- 시험용 PostgreSQL의 기본 포트 55432가 Windows의 예약 포트 범위(55424~55523)에 들어 컨테이너를 띄울 수 없었다(`netsh interface ipv4 show excludedportrange protocol=tcp`로 봤다). 시스템 설정은 바꾸지 않고 별도 compose 프로젝트(`rag-engine-test-alt`)를 45432 포트로 띄워 `RAG_TEST_DATABASE_URL`로 시험했다. Docker Desktop은 꺼져 있어 켰다.

## 셀프 리뷰 (커밋 전, 2026-12-22)

범위: base `d64de4087befcba17229713e4111e2d5a57bea70`, 커밋 0개, 작업 트리의 변경과 미추적 13개. 표준 축(Sonnet·high)은 Critical·Major 없음. 명세 축은 Major 1건.

고친 것:
- [명세 Major] 업그레이드 시험의 기대값이 없었다. `test_색인_버전의_지식베이스_칸은_비울_수_있게_되고_주인_없는_버전은_아직_없다`를 더했다.
- [명세 Minor] 조각 보기(`admin_document_views`)가 버전 목록을 두 번 읽어, 그 사이에 삭제가 커밋되면 500(`ValueError`)이 났다. 겹침 시험을 먼저 쓰고, 목록을 한 번만 읽게 고친다(빨강을 본 뒤).
- [표준 Minor] `delete_ownerless_version`의 `bool` 반환(부르는 쪽이 버림)을 없앴다(CQS).
- [표준 Minor] 겹침 시험의 "판 행"을 "버전 행"으로, `NotNullViolation` 단언에 `match="knowledge_base_id"`를 더했다.
- [두 축] 주장 정정: `cleanup` 모듈 독스트링, `clean_retired_versions` 독스트링, `JobKind` 독스트링(비운 맞추기 작업), `delete_document`·`delete_source`의 잠금 차례(색인 버전 행), 업그레이드 원고의 "디스크 자리", "몇 분 뒤"(재지 않은 말).

남긴 것과 까닭:
- [두 축] `GLOSSARY.md`: "주인 없는 버전" 추가와 "물러난 버전", "정리 작업", "물러난 버전 정리", "맞추기 작업" 풀이 고침은 사용자 승인이 필요해 초안을 내고 묻는다.
- [표준 냄새] `KnowledgeBaseMenu`와 `GroupMenu`의 중복: 둘뿐이고 "수정" 항목이 링크와 단추로 달라, 셋째가 생길 때 뽑는다.
- [표준 냄새] 두 시험 파일의 작은 도우미 중복, 색인 상태 삭제 문장이 두 포트에 있는 것: 두 곳의 한두 줄이고 하나는 다른 연결에서 도는 작업 단위라 그대로 둔다.
- [표준 Nit] `vector_index` 독스트링의 잠금 차례: 명세 "일이 겹칠 때"의 차례를 옮긴 것이고 교착은 찾지 못했다.

다시 돌린 명령: `ruff check`, `ruff format --check`, `pyright`, `lint-imports` 통과. `pnpm -C web verify` 통과(시험 파일 72개, 2062개). 나머지는 커밋 앞에서 돌린다.

이 PC를 여러 세션이 함께 써서 무거운 실행은 중재 세션이 순번을 정해 준다(2026-12-22).
- 조각 조회의 겹침 시험은 고치기 전에 `ValueError: ... is not in list`로 실패했고, 고친 뒤 선택 시험 40개(겹침, 삭제 유스케이스, 조각 화면 서버, 업그레이드, 마이그레이션 한 건)가 통과했다. `bool` 반환을 없애며 어긋난 변이 6번의 원문을 맞추고 표를 다시 돌려 10건 모두 빨강을 봤다.

- 화면: 첫 `test:storybook`에서 새 삭제 확인 창의 임의값 클래스(`grid-cols-[…]`)가 디자인 토큰 검사에 걸려(견본 4개, 폭 2) 줄마다 `flex justify-between`으로 바꿨다. 다시 돌려 lint, format, typecheck, `KnowledgeBasePage` 시험 63개, `test:storybook` 746개, `visual:admin:update`, `visual:admin` 742개가 통과했다. 사진은 새로 32장, 바뀐 58장이다. 320px에서 줄 메뉴의 오른쪽이 잘리는 것은 그룹 목록의 기존 사진도 같아 그대로 뒀다.
- 옛 변이 표와 이 티켓의 표는 화면 변경 뒤에도 원문 확인(`mutate.py --check`)이 모두 맞다.
- 첫 커밋 시도(2026-12-22, pre-commit 전체)는 pytest 4개가 실패했다(8754개 통과). 새 오류 코드 `knowledge_base_protected`와 새 응답 칸 `reader_token_count`를 모르는 기대 목록 셋(`test_errors` 둘, 지식베이스 생성 응답의 칸), 리뷰 반영으로 고친 `JobKind` 설명이 `openapi.json`에 실리는데 다시 내보내지 않은 것 하나다. 기대 목록을 명세대로 늘리고 계약 파일과 화면의 API 코드를 다시 만들었다. 실패한 시험 파일 셋을 다시 돌려 통과한 뒤 다시 커밋한다.
- 다시 한 커밋은 pre-commit 전체를 통과했다(`a5739fc9`, pytest 1044초).
- 사용자가 2026-12-22에 용어집 초안을 승인해 `GLOSSARY.md`에 "주인 없는 버전"을 더하고 "물러난 버전", "정리 작업", "맞추기 작업", "물러난 버전 정리"의 풀이를 고쳤다. 티켓을 `done`으로 바꿨다.

## PR 직전 리뷰 (2026-12-22)

사용자가 2026-12-22에 PR 생성과 병합을 요청해 이 단계부터 이어 갔다. `coderabbit review --agent --include-untracked --base origin/dev`(CLI 0.7.5)가 `review_completed`로 끝났다(`Seat: not assigned`, `Plan: Free`). 변경 파일이 모두 실려 `--dir`로 좁히지 않았다. 지적 2건, 유효 0건.

- [CLI major, 오탐] `adapters/postgres/catalog.py`의 삭제 문장들이 원자적인지: 한 작업 단위의 연결 하나(`PostgresUnitOfWork.begin()`)에서 모두 돈다.
- [CLI major, 오탐] `KnowledgeBaseDelete.tsx`의 효과(46~73줄)가 `onUnfinished` 참조가 바뀌면 거듭 조회한다는 것: 두 호출부가 넘기는 `refresh`는 `useCallback`으로 고정돼 있고 SWR의 bound mutate는 참조가 바뀌지 않는다.

## 회고

후보 5건: 승인 2, 기각 3, 넘김 0.

- 승인: 시험용 DB의 기본 포트 55432가 Windows 예약 범위에 들어 컨테이너를 띄우지 못했다(사건 있음, 층은 compose 파일의 설정, PR 하나로 되돌린다). 더하는 것이라 대기열 `test-db-port-excluded-by-windows`(1회차)에 둔다.
- 승인: `next-session`의 결정표와 지시문 규칙에 옛 모델 이름이 남았다(틀린 사실인 고침). 다른 세션 `default-model-update`가 맡는다고 중재 세션에서 들었고 이 저장소에서는 그 커밋이 아직 보이지 않아, 대기열 `next-session-old-model-names`(1회차)에 둔다.
- 기각: 첫 커밋 시도에서 기대 목록 셋과 `openapi.json`을 갱신하지 않았다. 이미 있는 pytest가 커밋 자리에서 막았다.
- 기각: 삭제 확인 창의 임의값 클래스. 이미 있는 디자인 토큰 검사가 막았다.
- 기각: 업그레이드 시험의 기대값 누락과 조각 보기의 500. 리뷰가 잡도록 둔 기준이고 셀프 리뷰가 잡았다.

`open_session.ps1`의 실패는 위 "한 일"의 대기열 항목으로 이미 올렸다. 만료: `review-report-carries-account-name`, `screen-action-words`, `spec-component-differs-from-design`(`origin/dev` 기준으로도 만료 대상이었다).

## 다음

1. 티켓 10의 PR이 dev에 병합되면 `.scratch/group-kb/issues/11-move-source-group.md`(가져오는 원천의 그룹을 바꾸면 문서가 새 그룹으로 옮겨진다)를 구현한다. 14는 11을 기다린다.
2. 범위 밖에서 본 것: 폭 320px에서 지식베이스 목록과 그룹 목록의 줄 메뉴 오른쪽이 잘린다.
