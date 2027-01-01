# release-0-1 티켓 02: 어긋난 목록 이름을 맞추고 늘 비어 있는 칸을 지운다 · 2027-01-01

티켓 `.scratch/release-0-1/issues/02-align-list-names-and-drop-access-groups.md`를 `feature/02-align-list-names-and-drop-access-groups` 브랜치(워크트리 `.claude/worktrees/02-align-list-names-and-drop-access-groups`, `origin/dev` `f5fabc9c`에서 땄다)에서 지었다. 시작 지시문의 요청 범위는 PR과 병합까지다. 티켓 03과 나란히 돌았다.

## 지은 것

- 관리 API의 목록 넷에서 칸 이름을 바꿨다. `items`는 `diagnostic_bundles`, `total_count`는 `total`, `schedules`는 `backup_schedules`, `folders`는 `source_folders`다. 응답 모델(`server/`)에서만 바꿨고 앱 계층의 이름(`listing.items`, `page.folders`, `listing.total_count`)은 그대로다.
- 검색 결과의 `access_groups`를 MCP `search` 도구와 검색 시험의 답에서 뺐다. 데이터베이스 표의 칸과 `SearchHit`의 칸은 그대로다.
- 계약 시험에 "결과와 출력 스키마에 `access_groups`가 없고 `format_version`이 `1.1.0`"인 것을 보는 시험을 더했다. 코드를 고치기 전에 서버·계약 시험 파일 일곱이 58개 실패, 221개 통과였고 새 계약 시험도 혼자 돌려 실패를 봤다.
- `openapi.json`과 웹의 만든 API 코드를 다시 만들었다. 고치기 전에 웹 타입 검사를 돌리자 옛 이름을 읽는 화면 코드와 시험 자료가 오류로 나왔고, 그 목록을 따라 고쳤다.
- 단독 compose 시험의 백업 예약 읽는 줄을 새 이름으로 고쳤다. `tools/`와 설치 안내에는 옛 이름을 읽는 곳이 없었다.
- 명세 넷(`admin`, `backup-upgrade`, `core`, `diag-bundle`)의 "release-0-1이 지어지면" 표시를 바뀐 것으로 고쳤다. `doc-permission` 명세에는 옛 표현이 남지 않게 한 줄을 더했다(CLAUDE.md 작업 규약 4).
- 업그레이드 원고 `docs/release-notes/upgrade/align-list-names-and-drop-access-groups.md`를 실었다.

## 환경

- 시험용 데이터베이스의 기본 포트 55432가 Windows의 예약 범위에 들어 있어, compose 프로젝트 `rag-engine-02`(PostgreSQL 45442, Qdrant 46342)를 따로 띄웠다.
- 작업 중에 중재 세션 "Agent-OS와 RAG 엔진 세션 중재"가 커밋과 무거운 검사의 차례를 나눠 주기 시작했다. 커밋은 "차례 요청" 뒤 "시작하세요"를 받고 친다.

## 셀프 리뷰(/code-review)

본 범위는 base `f5fabc9c`, 추적 파일 39개, 커밋 0개, 미추적 1개(이 일지)다. 두 축 모두 Critical·Major는 없었다.

### 표준 축

- Minor: `tests/server/test_admin_diag_bundles.py`의 시험 이름 `test_묶음이_없으면_items가_비고_latest는_null이다`가 옛 칸 이름을 말한다. **고쳤다**(`…diagnostic_bundles가_비고…`). `tests/app/test_manage_diag_bundles.py`의 같은 꼴 이름은 `DiagBundleListing.items`를 말하므로 그대로 둔다.
- Minor: `.scratch/core/spec.md`의 같은 항목 끝 문장이 "접근 그룹 칸을 모두 덮는다"고 해서 이제 맞지 않는다. **고쳤다**(표시에 "그래서 다음 문장의 접근 그룹 칸은 지금 결과에 없다"를 더했다).
- Nit: `.scratch/backup-upgrade/spec.md`의 다른 `total_count` 두 곳이 옛 API 이름으로 남았다. **고쳤다**(표시에 "이 절의 다른 `total_count`도 지금의 `total`이다"를 더했다).
- Nit: 업그레이드 원고의 "`source_folders`로다"가 어색하다. **고쳤다**(문장을 풀어 썼다).
- Nit(냄새, 판단 항목): `SearchHit.access_groups`를 읽는 제품 코드가 없어졌다. **남겼다.** 티켓이 문서·조각·보관 표의 같은 이름 칸을 건드리지 않는다고 했고, 이 값은 그 표의 칸을 읽어 나르는 자리다.

### 명세 축

- 빠진 요구와 범위 넘침은 없었다.
- (c) 웹 서식 검사가 빨개질 두 줄. **고쳤다.** `prettier --check`로 확인하니 걸린 파일은 `hooks/queries/backups/index.ts`와 `testing/diagnosticServer.ts`였고(리뷰가 든 `SystemView.tsx`는 걸리지 않았다) `prettier --write`로 맞췄다.
- (c) 시험 이름이 옛 칸 이름을 말한다. 표준 축의 첫 지적과 같고 **고쳤다**.

### 다시 돌린 명령

- `uv run pyright`, `uv run lint-imports`, `uv run ruff check .`, `uv run ruff format --check .`: 모두 종료 0.
- 리뷰 반영 뒤 서버·계약 시험 파일 일곱을 `-n` 없이 다시 돌려 279개가 통과했다(616초).

## 단독 compose의 복원 장면(손으로 실행)

- `pytest tests/standalone -k 복원하는_차례`가 **실패**했다(2083초, 그 가운데 임베딩 컨테이너가 ONNX 모델 약 2.3GB를 내려받는 데 20분쯤 걸렸다). 이 PC의 모델 캐시에는 PyTorch 가중치만 있었다.
- 실패한 곳은 복원한 새 서버에서 같은 질의를 검색하는 1666행이다. 이번에 고친 백업 예약 읽기(`backup_schedules`)는 그 뒤라 **실행되지 않았다**.
- 추정하는 까닭: 백업 덤프가 `search_copies`의 내용을 빼서 복원한 서버에는 검색 사본이 없고, 채우는 동안의 검색은 `search_unavailable`이다(`app/search.py` 독스트링, qdrant-search 명세 "백업, 복원, 업그레이드"). 서버 로그에서 실패한 요청은 임베딩까지 성공했고 Qdrant에는 `GET /collections`만 물었다. 오류 코드는 로그와 시험 출력(잘렸다)에서 직접 보지 못했다. 장면은 검색이 Qdrant로 바뀌기 전에 쓴 것이고 이 시험은 dev로 가는 PR에서 돌지 않는다.
- 이 브랜치의 변경과는 무관하다고 본다. 검색 도구의 계약 시험은 통과한다.
