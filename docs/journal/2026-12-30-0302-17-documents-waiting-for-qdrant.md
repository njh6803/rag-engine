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

## 이어받은 클라우드 세션: dev 병합과 PR 직전 리뷰 · 2026-12-30

- `origin/dev`의 `f8648f2e`(#335, #333)까지 병합했다(`7195cb35`). 충돌은 없었다. 계약 파일과 화면의 API 코드를 다시 만들어도 차이가 없었고, 형제 겹침 검사에는 번호 겹침이 없었다. 열린 PR #337(티켓 15)이 `vector_index.py`, `entities.py`, `ports.py`, `search_copy.py`, `test_search_copy_marks.py`, probes README를 함께 고쳤다.
- 병합한 상태에서 `tools/run_checks.py`를 돌렸다. test-db, test-qdrant, check-ticket, check-notes, zizmor, lint-imports, check-instructions, check-type-escapes, run-hooks, pyright는 통과했다. pytest는 약 8분을 돌던 중에 세션을 마치느라 멈췄다. 그래서 병합한 상태의 전체 pytest는 확인하지 못했고, ruff와 `pnpm -C web verify`는 병합 뒤에 돌리지 않았다.
- `/security-review`: 높음과 중간 등급의 지적이 없었다.
- `bug-perf-review`: 기준 `f8648f2e`, Critical·Major는 없고 Minor 3건이다. 함수를 부르지 않고 코드를 읽었다고 보고했다. 도구 호출 예산을 넘겨 시험, 스토리와 사진, 생성 파일, 프로브, 일지, `core`·`admin` 명세의 한 줄 수정은 따라가지 않았다.

### 지적과 판정

1. 옛 내용의 거절이 새 내용에 적힌다(`adapters/postgres/vector_index.py`의 `record_mark_failure`). 유효하며 아래 시험으로 재현했다. 고치지 않았다.
   - 반영 반복이 옛 조각을 보내는 동안 문서를 고쳐 넣으면 표시 번호가 새것이 된다. 그 뒤 옛 요청이 '값이 잘못됨'으로 끝나면, 번호를 보지 않고 까닭을 적은 때를 지금으로 적는다. 그러면 `ingest --wait`가 넣어 본 적 없는 새 내용을 `qdrant_rejected`로 끝내고, 다시 넣기도 1분 밀린다. `_LEAVE_MARKS`의 주석과 명세 "반영 대기 표시"의 설명이 이 경우에는 맞지 않는다.
   - 고치려던 방향: 적으려는 까닭이 그 문서만의 것(`_OWN_REASONS`)이면 `failed_at`을 `CASE WHEN number = mark.number THEN now ELSE NULL END`로 적는다. 까닭은 지금처럼 적고, 공통 까닭은 그대로 둔다. `domain/ports.py`의 `record_mark_failure` 독스트링과 명세의 거절 설명에도 한 문장을 더한다.
2. `app/await_documents.py`의 `_poll`이 남은 문서마다 여러 번 질의한다. Qdrant가 멈추면 남은 문서가 줄지 않아 되풀이가 길어진다. 시간은 재지 않았다. 이 PR에서는 고치지 않고 PR 본문의 남긴 위험에 적자는 것이 이 세션의 판단이다.
3. 업그레이드 원고의 "이미 '성공'인 문서는 그대로입니다"에 빠진 경우가 있다. 올리기 전에 바뀌었지만 아직 사본에 들어가지 못한 문서는 올리면 '수집 중'이 된다. `v0.1.0-rc.7`에 마이그레이션 0016이 든 것은 `git ls-tree`로 봤고, 그 판이 표시를 남기는지는 확인하지 않았다. 아직 고치지 않았다. 원고에 더하려던 문장은 "올리기 전에 바뀌었는데 아직 검색 사본에 들어가지 못한 문서도 들어갈 때까지 '수집 중'입니다"이다.

### 지적 1을 재현하는 시험

커밋에서 뺐다. 고치기 전에는 실패해서 커밋 검사를 지나지 못하기 때문이다. 손으로 돌리니 거절된 문서 목록에 그 문서가 들어 있어 실패했다. 아래 diff를 `git apply`로 넣고, `compose.test.yml` 머리 주석의 환경 변수 셋을 준 뒤 `uv run pytest -q tests/app/test_document_waiting.py -k 옛_내용의_거절`로 돌린다.

```diff
diff --git a/tests/app/test_document_waiting.py b/tests/app/test_document_waiting.py
index 2a3a40c2..4ab07353 100644
--- a/tests/app/test_document_waiting.py
+++ b/tests/app/test_document_waiting.py
@@ -7,6 +7,7 @@
 `test_document_notice.py`의 표가 본다.
 """
 
+import asyncio
 from collections.abc import Awaitable, Callable
 from uuid import UUID
 
@@ -17,10 +18,13 @@ from tests.support.search_copy import Operation
 
 from rag_engine.app.admin_queries import get_document_report
 from rag_engine.app.await_documents import WaitStatus, WaitUntil, wait_for_documents
+from rag_engine.app.reflect_marks import reflect_marks
 from rag_engine.domain.entities import CopyWaiting, DocumentNotice, OverallStatus
 from rag_engine.domain.errors import CopyFailureReason
 
 POLL_SECONDS = 1.0
+# 붙잡아 둔 요청을 기다리는 상한. 결함이 있으면 시험이 매달리지 않고 실패한다.
+HOLD_SECONDS = 60.0
 
 
 class _Clock:
@@ -216,6 +220,33 @@ async def test_거절됐던_문서를_고쳐_넣으면_옛_거절로_끝내지_
     assert await _seen(copy_world, document) == (OverallStatus.INDEXED, None, [None])
 
 
+async def test_옛_내용의_거절이_고쳐_넣은_뒤에_적혀도_새_내용을_거절로_끝내지_않는다(
+    copy_world: CopyWorld,
+) -> None:
+    document = await copy_world.index("첫째.docx")
+    # 한 번 반영해 컬렉션을 만든다. 그 뒤에 고쳐 넣어 다시 보낼 표시를 남긴다.
+    await copy_world.drain()
+    assert await copy_world.index("첫째.docx", "숙박비는 상한이 있다.") == document
+    copy_world.faulty.fail_document(document, CopyFailureReason.INVALID)
+    hold = copy_world.faulty.hold(Operation.UPSERT_CHUNKS)
+    async with asyncio.timeout(HOLD_SECONDS):
+        reflecting = asyncio.create_task(reflect_marks(copy_world.deps, stopping=lambda: False))
+        await hold.entered.wait()
+        # 옛 내용을 보내는 요청이 나가 있는 동안 고쳐 넣는다. 그 뒤에 옛 거절이 적힌다.
+        assert await copy_world.index("첫째.docx", "출장비는 실비로 정산한다.") == document
+        hold.release.set()
+        await reflecting
+    copy_world.faulty.recover()
+
+    async def reflect(sleeps: int) -> None:
+        await copy_world.drain()
+
+    status, rejected = await _wait(copy_world, document, clock=_Clock(reflect))
+
+    assert (status, rejected) == (WaitStatus.FINISHED, [])
+    assert await _seen(copy_world, document) == (OverallStatus.INDEXED, None, [None])
+
+
 async def test_만드는_중인_버전의_표시는_기다리지_않는다(copy_world: CopyWorld) -> None:
     document = await copy_world.index("규정.docx")
     await copy_world.drain()
```

## 셋째 클라우드 세션: 지적 1·3의 수정과 그 셀프 리뷰 · 2026-12-30

- 위 diff를 넣어 시험이 실패하는 것을 본 뒤 지적 1을 고쳤다. `record_mark_failure`는 그 문서만의 거절을 적을 때 표시의 번호가 읽은 때와 다르면 적은 때를 비운다.
- 지적 3의 원고 문장을 더했다. `v0.1.0-rc.7`의 `adapters/postgres/vector_index.py`가 표시를 남기고, 그 태그의 `src`에서 `reflect_marks`와 `list_marked_documents`는 grep에 없었다.

### 셀프 리뷰

범위: base `47ed232b`, 커밋 0개, 고친 파일 5개, 미추적 0개. 두 축 모두 코드 수정이 요구대로라고 봤다.

| 지적 | 축 | 판정 |
|---|---|---|
| 원고의 "두 경우"와 "새로 넣거나 고친 문서"가 좁다. rc.7은 재색인, 그룹 옮기기 등에서도 표시를 남긴다(Major) | 명세, 표준(Minor) | 고쳤다. '조각이 바뀐 문서'로 쓰고 예를 들었으며 수로 닫지 않았다 |
| 주석 셋이 "까닭을 적은 뒤"에 바뀐 것만 말한다(`search_copy.py`, `vector_index.py`, `await_documents.py`) | 둘 다(Minor) | 고쳤다 |
| "보낸 뒤에 바뀌었다"는 단정이 넓다. 번호를 조각보다 먼저 읽는다(Nit) | 둘 다 | 고쳤다 |
| '그 밖의 거절' 갈래의 시험이 없다(Minor) | 명세 | 고쳤다. 새 시험을 거절 까닭 둘로 돌리고 변이 둘을 더했다 |
| 새 시험의 `reflect` 함수가 위 시험과 같다(Nit) | 표준 | 고쳤다. `_draining_clock`으로 뽑았다 |
| 채우는 중에 옛 내용의 '값이 잘못됨'이 적히면, 새 내용을 넣어 보기 전에 '다 채움'이 될 수 있다(Minor, 코드를 읽음) | 명세 | 남겼다. 이 수정 전부터 있던 동작이고 다음 반영에서 들어간다. PR 본문의 남긴 위험에 적는다 |

변이 표를 다시 돌리다 3번의 실패 표지가 출력에서 잘려 어긋나는 때가 있어, 어느 항목이 먼저 나와도 찍히는 문구로 바꿨다. 3번은 세 번 맞았고 나머지 16개는 기대대로였다.

### PR과 봇 회차

- `origin/dev`는 `f8648f2e` 그대로라 더 합칠 것이 없었다. 커밋 `8935430e`의 pre-commit에서 전체 pytest(1715.5초)를 포함한 검사가 통과했고, `pnpm -C web verify`도 통과했다(2336개).
- PR #343을 `dev` 대상으로 열었다.
- claude-review(`8935430e`): 지적 없음.
- CodeRabbit(`8935430e`): 무료 리뷰 한도에 걸려 리뷰하지 않았다. 일지 커밋을 푸시한 뒤 다시 요청한다.

## 회고

후보 6개: 승인(회차로 셈) 4, 기각 2, 넘김 0.

| 후보 | 판정과 근거 | 간 자리 |
|---|---|---|
| 리뷰 지적 3을 고치며 새로 쓴 업그레이드 원고 문장이 좁았고 "두 경우"로 닫았다. 셀프 리뷰 두 축이 잡았다 | 승인. 이미 있는 지침(`code-review` 6단계 1)을 어겨 리뷰가 잡았다 | `review-fix-sentence-wrong-after-rule` 53회차 |
| 동작을 고치고 "까닭을 적은 뒤"라고만 말하는 주석과 독스트링 셋을 두었다. 셀프 리뷰 두 축이 잡았다 | 승인. 작업 규약 4를 어겨 리뷰가 잡았다 | `decision-word-residue-after-fix` 33회차 |
| 앞 세션이 쓴 변이 표 3번의 표지가 pytest 풀이 줄의 토막이라, 항목 순서에 따라 잘려 어긋났다 | 승인. 열린 항목이 처방한 사건이다 | `mutate-marker-where-line-fragment` 20회차 |
| 셀프 리뷰 두 보고를 받은 턴에 일지로 옮기지 않고 반영을 마친 뒤에 옮겼다. 잃은 판정은 없다 | 승인. 이미 있는 지침을 어겼다 | `review-report-journal-lag` 36회차 |
| 40줄 넘는 heredoc, 맨 `python3`, 판정 명령 뒤의 파이프를 썼다 | 기각. 이미 있는 훅이 그 자리에서 막거나 알렸다 | 없음 |
| 클라우드(CPU 4개)에서 커밋 검사가 약 29분 걸려 그동안 여러 번 확인했다 | 기각. 실수가 아니고 CI의 `python` 잡도 약 17분이다 | 없음 |

## 다음

PR #343(대상 `dev`)은 열려 있고 병합하지 않았다. 티켓 파일은 `done`이지만 아직 병합되지 않았다.

### 남은 일

1. PR의 CI와 CodeRabbit을 확인하고, Critical·Major 지적이 있으면 고친다.
2. 병합은 사용자에게 먼저 묻는다(이번 지시문의 요청 범위). 승인을 받으면 `next-session` `merge.md`의 "워크트리에서 병합할 때" 1~3대로 squash 병합한다. 병합 직전에 `dev`가 앞섰는지, Docker Hub에 세 자리 번호의 이미지 태그가 생기지 않았는지 다시 본다.
3. 병합 커밋의 `dev` 푸시 실행이 초록인지 본다.
4. `next-session`의 순서 2부터 다음 작업을 정한다. 2026-12-30에 qdrant-search의 12, 13, 15, 16은 열린 PR(#338, #341, #337, #339)이 있었고, 14와 18, 19는 앞 티켓에 막혀 있었다.

### 답을 기다리던 질문

없다.
