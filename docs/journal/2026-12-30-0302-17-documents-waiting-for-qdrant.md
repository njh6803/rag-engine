# qdrant-search 17: Qdrant를 기다리는 문서를 '수집 중'으로 보이고, 넣기 명령이 찾을 수 있을 때까지 기다린다 · 2026-12-30

`next-session` 지시문으로 연 클라우드 세션이다. `origin/dev`(`bcdefd41`) 위에 `feature/17-show-documents-waiting-for-qdrant`를 땄다.

## 구현

- 반영 대기 표시 가운데 '수집 중'으로 치는 것은 조각이 바뀌어 남은 표시와, 그 문서만 거절당한 까닭(`invalid`, `rejected`)이 적힌 표시다. 판단은 `domain/search_copy.py`의 `DocumentCopyMark.keeps_document_ingesting`과, 목록을 거르는 SQL(`adapters/postgres/overall_status.py`)이 같은 조건으로 한다. 실패가 표시보다 먼저다.
- 문서 하나를 읽는 쪽은 새 포트 메서드 `VectorIndex.list_document_marks`로 표시를 읽는다. 응답의 `indexes[].copy_waiting`과 `notice`의 `waiting_*`는 여기서 나온다.
- `ingest --wait`는 작업이 끝난 뒤에도 현재 버전에 표시가 남아 있으면 더 기다린다. 값이 잘못됐다고 거절당한 문서는 `qdrant_rejected`로 알리고 1로 끝난다. 평가 도구의 `index`는 `wait_for_copy=False`로 작업만 기다린다.
- 화면은 문서 목록의 한 줄 셋, 문서 화면의 알림(까닭마다 제목과 글), 지식베이스 칸의 "반영하는 중입니다"를 더했다.
- 지금 검색은 아직 PostgreSQL이 한다. 그래서 검색을 Qdrant로 바꾸기 전까지는 '수집 중'인 문서도 검색에 나올 수 있다. 화면의 글("검색에 나오지 않습니다")은 바꾼 뒤의 상태를 말한다. 티켓이 이 일을 검색 전환보다 앞에 둔 순서를 따른 것이다.

## 셀프 리뷰

범위: base `bcdefd41`, 커밋 0개, 고친 파일 34개와 미추적 파일(작업 폴더). 두 축을 나란히 돌렸다.

### 표준 축

Critical·Major 없음.

1. Minor. `wait_for_documents(wait_for_copy: bool = True)`가 불리언 플래그 인자다(CODING_STANDARDS).
2. Minor. 바뀐 값의 잔존: 대시보드 응답의 `ingesting` 설명, `.scratch/admin/spec.md:421`, 설치 안내 241줄, `overall_status.py`와 `document_outcome.py` 머리, README:413(판단).
3. "평가 `index`는 끝에 사본을 새로 채우므로"가 지금은 거짓이다(티켓 16 전).
4. 업그레이드 원고 "이미 '성공'인 문서는 그대로입니다"는 채우다 Qdrant가 그 문서를 거절하면 거짓이다.
5. 같은 원고의 "관리 API와 수집 API": 수집 API는 그 칸들을 내지 않는다.
6. 이 일지의 티켓 인용이 원문과 다르다.
7. `ingest_command.py`의 "진단 묶음의 결과 코드와 같은 이름이다": 그 코드는 아직 없다(티켓 23).
8. `_has_ingesting_mark`의 "빨라"에 잰 근거가 없다.
9. Nit. `_WAITING_BY_REASON` 위 주석에 `MISSING`이 빠졌다.
10. 판단. "검색에 쓰는 Qdrant"는 검색을 바꾸기 전에는 참이 아니다.

냄새(판단): 기다림 제목 셋이 `DocumentNoticeLine.tsx`와 `waitingAlert`에 두 번 있다. "반영하는 중입니다" 갈래가 두 곳에 겹친다. 시험의 `_wait`가 돌려주는 `copy_rejected`를 `failed`로 받는다. 새 변이 표가 probes README에 없다.

### 명세 축

1. Major. 고쳐서 다시 넣은 문서가 곧바로 `qdrant_rejected`와 종료 1이 될 수 있다. 표시를 다시 남길 때 `failure_code`를 지우지 않아 `--wait`가 옛 까닭을 본다.
2. Major. 실패하거나 건너뛴 문서의 지식베이스 줄이 "반영하는 중입니다"가 된다(조각을 지운 표시가 `queued`로 나간다).
3. Minor. 표시를 색인 상태보다 먼저 읽어 '성공'이 잠깐 비칠 수 있다.
4. Minor. 채우기만 남긴 표시의 거절 까닭을 `unreachable`이 덮으면 사본이 덜 찬 채 '성공'이 된다.
5. Minor. 컬렉션 만들기가 '그 밖의 거절'이면 까닭 없는 '수집 중'이 계속된다(티켓 11의 코드).
6. Minor. 색인이 `pending`인데 옛 까닭이 있으면 "조각은 다 만들었지만"이 뜬다(명세 ①을 따른 것).
7. Major. "끝에 사본을 새로 채우므로"가 거짓이다(표준 3과 같다).
8. Minor. `old_settings` 설명의 "상태와 상관없다"가 거짓이 됐다.
9. Minor. 일지 인용이 원문과 다르다(표준 6과 같다).
10. Nit. `search_copy.py`의 "채우기가 남긴 표시"와 `overall_status.py` 머리의 지키는 표가 정확하지 않다.

### 반영

- 명세 1: 실패하는 시험을 먼저 썼다. 표시를 다시 남길 때, 적힌 까닭이 그 문서만의 거절이면 적은 때(`failed_at`)를 비운다. `ingest --wait`는 적은 때가 빈 '값이 잘못됨'을 거절로 치지 않는다. 처음에는 까닭의 종류를 가리지 않고 비웠는데, 공통 까닭의 표시를 다루는 티켓 11의 시험(`test_다시_남기면_번호만_새로_매기고_조각이_바뀐_표시로_적는다`)이 깨져 좁혔다.
- 명세 2: "반영하는 중입니다"는 색인이 성공이고 조각이 있는 줄에만 낸다(`isReflecting`).
- 명세 3: 표시를 색인 상태를 읽은 뒤에 읽는다.
- 표준 1: `wait_for_copy` 불리언을 `WaitUntil`(`INDEXED`, `REFLECTED`)로 바꿨다.
- 표준 2~10, 명세 7~10: 글과 주석을 고쳤다.
- 냄새: 기다림 제목을 `WAITING_TITLES` 하나로 모으고, 시험의 이름을 `rejected`로 바꾸고, probes README에 줄을 더했다.
- 남긴 것
  - 명세 4: 채우기만 남긴 표시의 거절 까닭을 '닿지 않음'이 덮는 것은 명세 239줄대로이고 코드는 티켓 11이다. 부분 upsert 뒤에 Qdrant가 닿지 않는 때에만 난다.
  - 명세 5: 컬렉션 만들기의 '그 밖의 거절'은 표시에 적히지 않아 문서에 줄이 없고, `--timeout` 없는 `--wait`는 끝나지 않는다. 코드는 티켓 11이고 대시보드의 줄은 티켓 20이다.
  - 명세 6: 명세의 ①을 따른 동작이다.

## 검증

- 전체 pytest를 처음 돌렸을 때 9건이 실패했고, 시험 도우미가 사본을 반영하지 않아 끝나지 않는 시험들 때문에 26분 뒤 손으로 끊었다. 끝나지 않은 것은 `tests/app/test_await_documents.py`의 시험이다. 가짜 작업자가 사본에 반영하지 않는데 기다림에 한도가 없었다.
- '수집 중' 때문에 실패하는 기존 시험에는 티켓 11의 도우미로 반영 준비 줄만 더했다. 단언은 바꾸지 않았다. 대상은 `tests/app/test_await_documents.py`(성공하는 작업자를 쓰는 시험 4개), `tests/app/test_reingest_document.py` 2개, `tests/app/test_final_failure.py` 4개, `tests/test_ingest_command.py`(픽스처의 작업자)다.
- `tests/server/test_admin_api.py`의 `test_수집_직후의_작업_조회는_대기_작업과_받음_상태의_문서를_낸다`는 '수집 중'이 아니라 새 칸 `copy_waiting` 때문에 실패했다. 기대하는 응답에 `"copy_waiting": None`을 더했다.
- 문서 10,000건 목록: 처음 잰 값은 '성공만'의 가운데값이 426~502ms에서 565~651ms가 됐다. 표시 읽기나 거르기 조건을 끄고 재 보니 원인은 문서마다 보내는 표시 읽기 질의였다. 한 쪽의 표시를 한 번에 읽게 고친 뒤에는 '성공만'이 469ms에서 485~583ms이고 거르지 않은 조회는 전후가 같은 범위다. 출력은 `.scratch/qdrant-search/probes/document-list/results.txt`다.
- 티켓 17의 변경으로 원문을 잃은 다른 티켓의 변이 6개(core의 `admin_queries`, qdrant-search의 `copy_marks`, `document_notice`)는 뜻을 그대로 두고 원문만 옮겨 다시 돌렸다. 모두 기대대로 빨강이다.
- 변이 표 `document_waiting_mutations.toml` 15개가 모두 기대대로다.
- 고친 뒤 `tests/app`, `tests/server`, `tests/adapters/test_search_copy_marks.py`, `tests/test_ingest_command.py`를 다시 돌려 3066개가 통과했다. ruff, pyright, lint-imports도 깨끗하다. 전체 pytest는 커밋의 pre-commit이 돈다.
- `pnpm -C web verify`가 통과했고(2336개), 문서 화면과 목록의 사진 56장이 정답과 같다. 로컬에서 `documents.e2e.ts`와 `group-kb.e2e.ts`의 4개가 통과했다.
- 티켓 16(평가 도구가 Qdrant를 채움)보다 먼저 병합되므로, 16은 `eval_index.py`의 `until=WaitUntil.INDEXED`와 그 주석을 맞춰야 한다.
