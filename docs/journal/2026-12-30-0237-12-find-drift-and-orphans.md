# qdrant-search 12: 작업자가 어긋난 사본을 스스로 찾아 고치고 쓰지 않는 컬렉션을 지운다 · 2026-12-30

`next-session` 지시문으로 연 클라우드 세션이다. `origin/dev`(`bcdefd41`) 위에 `feature/12-find-drift-and-orphans`를 땄다. 커밋 전에 그사이 나아간 `origin/dev`(`48162e23`)를 빨리 감기로 들였다.

## 구현

- 견주기는 새 유스케이스 `app/check_copies.py`다. 주인 없는 컬렉션을 먼저 지우고, 다 채운 사본마다 조각 표와 사본을 조각 UUID 차례로 나란히 읽어 어긋난 문서에 표시를 남긴다. 부르는 곳은 작업자의 반영 반복(뜰 때 한 번, 닿지 못하면 다음 차례)과 정리 작업(아홉째 단계)이다.
- 물러난 버전 정리(`app/retire_cleanup.py`)는 컬렉션, 색인과 조각, 사본 상태 줄의 차례로 지운다. 지울 버전을 고를 때 상태 줄이 남은 버전도 고른다. 재색인 시작은 컬렉션 지우기에 모두 합쳐 5초(`COLLECTION_DELETE_SECONDS`)까지만 쓴다.
- 포트에 메서드 다섯을 더했다. `VectorIndex.list_copy_ids`, `list_chunk_values`, `leave_drift_marks`와 `IndexMaintenance.get_version_copy`, `delete_version_copy`다. 다섯 모두 조각 표를 고치지 않아 표시 시험의 "조각을 고치지 않는" 목록에 더했다.
- 검색 사본 어댑터를 서버(`server/app.py`)와 작업자(`worker/assembly.py`)가 재색인 시작과 작업 처리에 넘긴다.
- 업그레이드 안내는 없다. 마이그레이션, 설정, 계약(검색 도구, 수집 API)이 바뀌지 않았다.
- 지금 시험은 정리 함수와 `CleanupDeps`를 부르는 자리에 사본 포트 인자만 더했고 단언은 바꾸지 않았다.

## 시험

- 새 시험 파일은 `tests/app/test_copy_check.py`(견주기와 주인 없는 컬렉션)와 `tests/app/test_copy_retired_cleanup.py`(물러난 버전 정리)이고, `tests/app/test_worker_copy_loop.py`에 뜰 때의 견주기 시험 둘을 더했다.
- 구현 전에는 새 모듈이 없어 import에서 빨갰다. 단언 하나하나가 조건을 재는지는 변이 표(`.scratch/qdrant-search/probes/drift_mutations.toml`)로 봤고 14개 모두 기대대로 빨갰다.

- 첫 커밋 시도는 `.scratch/core/probes/reindex_mutations.toml`의 원문 하나가 사라져 막혔다(전체 pytest를 포함한 다른 검사는 통과했다). 재색인 시작이 부르는 정리의 새 모양으로 원문을 고치고 그 변이를 다시 돌려 빨강을 봤다.

## 견주는 시간

조각 100,000개의 사본을 `check_copies`로 견주는 데 어긋난 것이 없을 때 2.3~2.8초였다. 문서의 1%(적어도 1건)를 어긋나게 해 표시를 남길 때는 2.3~2.4초였다(쟀다. `.scratch/qdrant-search/probes/compare/compare_time_out.txt`. 네 코어, 메모리 15GB의 클라우드 컨테이너, 한 번씩). 문서의 모양(조각 1개, 20개, 2,000개)에 따라 달라지지 않았다.

## 셀프 리뷰

범위: base `bcdefd41`, 커밋 0개, 고친 파일 28개와 새 파일 6개(작업 폴더). 두 축을 나란히 돌렸다.

### 표준 축 (받은 그대로)

**표준 축 결과: Critical·Major 없음.** pytest는 돌리지 않았고 파일도 바꾸지 않았다.

**(a) 표준 위반·틀린 주장**

Minor
1. `worker/copy_loop.py` "종료 신호가 오면 보내던 요청을 마치고 나가고": `check_copies.py`의 `_remove_orphans`는 `stopping`을 안 본다. 가짜 객체로 `stopping=True`를 주어 불러도 5개를 다 지웠다(손으로 봤다).
2. 같은 독스트링 "같은 차례의 반영이 고친다": 반영은 한 번에 1,000문서만 읽고, 쉬는 보고면 건너뛰고, 잠긴 문서도 넘긴다.
3. 같은 독스트링 "예외는 … 다음 차례에 다시 한다": `_check_at_startup`은 일시 실패가 아닌 예외면 그만둔다. 로그 나열에는 `copy_orphans_removed`가 빠졌다.
4. `issue-tracker.md` "프로브와 근거": probes README 표에 `compare/compare_time.py` 줄이 없다. 출력 파일도 아직 없다.
5. CODING_STANDARDS CQS: `_check_at_startup`이 견주고 로그를 남기며 bool도 낸다.
6. 리뷰 관점 4: `test_…_5초다`는 상수를 복제한다.
7. 누락 테스트:
   - `test_멈추라는_신호가_…`는 `_compare` 전에 `break`해 `_differences`의 중단 갈래를 안 탄다.
   - 정리 작업의 견주기 로그와 `log_undeleted`를 보는 시험을 찾지 못했다.

Nit
- `processing.py:184` "색인과 조각": 이제 컬렉션과 사본 줄도 지운다.
- `retire_cleanup.py` "조각을 다 지운 뒤에": 겹쳐 돌면 `SKIP LOCKED`가 0을 내 조각이 남은 채 줄을 지울 수 있다(코드를 읽었다. 컬렉션은 이미 지워 해는 없다). "검색용 사본"은 "검색 사본"으로.
- `check_copies.py` "표시를 남긴 문서의 수": 견주는 사이 물러난 버전은 표시 없이 수만 센다. "해가 없다"에는 잠깐 '수집 중'으로 보인다는 말이 없다(명세는 밝힌다).
- `compare_time.py` "문서의 1%": `per2000`은 50건 중 1건(2%)이다.
- 새 시험 두 파일의 "…의 장면": 장면 표는 "Testing Decisions"에 있다.

**(b) 냄새(판단 항목)**
- Mysterious Name: `check_copies`가 컬렉션도 지운다. `compared`는 `CopyReport`(목록 견주기)와 뜻이 다르다.
- Feature Envy: `_compare`의 네 칸 조건은 `CopyTarget`의 속성감이다.
- Data Clumps: `CleanupCounts`의 새 세 칸은 `CopyCheck` 그대로다.
- Duplicated Code: `processing.py`의 `on_undeleted` 람다 둘, `server/app.py`와 `worker/assembly.py`의 `QdrantSearchCopy` 생성.
- Primitive Obsession: `collection_seconds: float | None`이 두 동작을 고른다.

**맞았던 주장(코드를 읽었다)**
- 지우기 실패의 두 갈래
- "컬렉션은 줄을 커밋한 뒤에"
- "Qdrant를 기다리지 않고 뜬다"
- "멱등·겹쳐 안전"(위 Nit 말고 반례 없음)

새 일지는 제목뿐이다.

### 명세 축 (받은 그대로)

Critical과 Major는 찾지 못했다. 시험은 하나도 돌리지 않았고, 아래는 코드를 읽어 판단한 것이다.

(a) 빠졌거나 일부만 된 것: 없다(알려 준 뒤의 일은 뺐다).

(b) 범위 넘침
- **Nit.** `copy_orphans_removed` 이벤트와 정리 로그의 `orphan_collections_removed` 칸은 요구에 없다. 해는 없다.

(c) 구현했지만 틀린 것
1. **Minor. 이미 표시가 있는 문서도 '어긋남'으로 센다** (`app/check_copies.py:147-152`).
   - 명세 263행은 "**표시 없이** 어긋난 것은 … 견줘 찾는다"이고, 266행은 "날마다 몇 건씩 어긋나면 표시를 빠뜨린 코드가 있다는 뜻"이다.
   - '값이 잘못됨'으로 거절된 문서는 사본에서 지워지고 조각 표에는 남는다. 그래서 날마다 `documents`에 잡힌다.
   - 뜰 때의 견주기는 첫 반영보다 먼저 돈다. 그래서 밀린 표시가 있는 문서도 모두 센다.
   - 로그가 헛경보를 낸다. 검색 결과나 버전 전환에는 영향이 없다.
2. **Minor. 컬렉션을 지우지 못한 까닭이 되풀이된다** (`worker/copy_events.py:31`).
   - 496행은 "까닭은 바뀔 때 한 번만 남기고 5초마다 되풀이하지 않는다"이다.
   - `log_undeleted`는 거르지 않는다. Qdrant가 멈춘 채 물러난 버전이 있으면 작업 하나를 마칠 때마다 `copy_failed`가 한 줄씩 쌓인다.

(d) 교차와 중단 뒤에 남는 상태
- **Nit. 반영 반복의 컬렉션 만들기 × 버전 물러남과 정리** (`app/fill_copies.py:105`).
  - 반영 반복이 대상을 읽은 뒤 버전이 물러나고 정리가 끝나면, 늦은 `create_collection`이 빈 컬렉션을 다시 만든다.
  - 줄은 되살아나지 않는다. 남은 컬렉션은 다음에 뜰 때나 정리 작업이 지운다.

아래 교차에서는 되살아나거나 전환이 영영 막히는 자리를 찾지 못했다.
- 정리가 중간에 끊김: 컬렉션, 조각, 줄 어느 뒤에서 끊겨도 다음 정리가 이어 간다.
- 정리끼리 겹침: 조각을 남긴 채 줄이 먼저 지워질 수 있다. 컬렉션은 이미 지워졌고 남은 조각은 다시 골라진다.
- 반영의 넣기 × 컬렉션 삭제: 404 뒤 `start_fill`이 물러난 버전을 거른다.
- 주인 없는 컬렉션 삭제 × 채우기 시작: 목록을 먼저, 줄을 나중에 읽어 안전하다.
- 견주기의 표시 × 물러남: 물러난 버전에는 표시가 남지 않는다.
- 견주기의 표시 × 전환: 반영할 때까지만 늦어진다. '값이 잘못됨' 까닭은 지워지지 않는다.
- 재색인 시작의 5초 상한: 지켜진다. 끊긴 삭제는 다음에 다시 한다.
- 명세대로인 막힘: 컬렉션 하나가 계속 거절되면 작업자 쪽 정리는 뒤 버전에 닿지 못한다(313행).

두 가지 선택에 대해: 뜰 때의 견주기를 반영 반복 안에 둔 것(그동안 첫 반영이 늦어진다)과 서버가 로그를 남기지 않는 것은 명세를 어기지 않는다.

주장 검증에서 어긋난 것
- **Nit** `check_copies.py:38`: "`documents`는 표시를 남긴 문서의 수다". 견주는 사이에 버전이 물러나면 표시는 남지 않는데 수는 그대로 로그에 실린다. 조각이 지워지는 중이면 수가 크게 나올 수 있다.
- **Nit** `probes/compare/compare_time.py:5`: "문서의 1%". `per2000`은 문서가 50건이라 `max(1, …)`로 1건, 곧 2%다. 프로브를 돌리기 전에 글을 맞추는 것이 좋다.
- **Nit** `worker/copy_loop.py:11`: "같은 차례의 반영이 고친다". 반영은 한 차례에 1,000문서까지만 읽으므로, 더 많으면 다음 차례로 넘어간다.

받는 본 세션에게: 일지를 쓰는 세션이면 이 보고를 받은 이 턴에 일지로 옮긴다. 고친 것과 남긴 것은 지적마다 판정한 턴에 옮긴다(code-review 6단계 끝).

### 판정과 반영

고친 것

- 표준 1(`stopping`을 안 본다): 주인 없는 컬렉션을 지우는 반복도 `stopping()`을 본다. 시험 `test_멈추라는_신호가_오면_주인_없는_컬렉션을_지우지_않는다`를 더했다.
- 표준 2, 3과 명세 Nit(`copy_loop.py` 독스트링): "저장소에 닿지 못하거나 데이터베이스가 일시 실패면 다음 차례에 다시 해, 처음 닿은 때에 견준다. 그 밖의 예외면 견주기를 그만두고 하루 한 번 도는 정리 작업에 맡긴다. 견주기가 남긴 표시는 반영이 이어서 고친다." 로그 나열에 "지운 주인 없는 컬렉션의 수"를 더했다.
- 표준 5(CQS): `_check_at_startup`을 `_compare_at_startup`(보고를 내고, 다시 해야 하면 `None`)과 `_log_check`(남기기)로 갈랐다.
- 표준 7(누락 시험): 견주는 중에 멈추는 시험과 정리 작업의 `copy_compared` 로그, 작업 뒤 정리의 `copy_failed` 로그를 보는 시험을 더했다.
- 명세 (c)1(이미 표시가 있는 문서도 센다): 표시는 명세 "반영 대기 표시"대로 다시 남기고(번호를 새로 매긴다), 로그의 `documents`는 표시가 없던 문서만 센다. `leave_drift_marks`가 "부르기 전에 표시가 없던 문서의 수를 낸다". 시험 `test_이미_표시가_있는_문서는_표시한_문서의_수에_세지_않는다`를 더했다.
- Nit: `processing.py` 독스트링 "검색 컬렉션, 색인, 조각", `retire_cleanup.py` "조각 지우기를 마친 뒤에"와 "검색 사본", `check_copies.py`의 "해가 없다"를 "'수집 중'으로 보일 뿐"으로, `compare_time.py` "문서의 1%(적어도 1건)", 새 시험 파일의 장면 출처를 "Testing Decisions"로 고쳤다.
- 냄새 Data Clumps: `CleanupCounts`의 새 세 칸을 `copy_check: CopyCheck` 하나로 바꿨다.
- 표준 4(프로브 표 줄과 출력): 측정 절에서 함께 더한다.

남긴 것과 까닭

- 표준 6(5초 상수를 단언하는 시험): 티켓이 정한 5초를 지키는 시험이 이것뿐이다. 시간 시험은 상수를 0.5초로 바꿔 잰다.
- 명세 (c)2(지우지 못한 까닭이 작업마다 남는다): 명세의 "까닭은 바뀔 때 한 번만 남기고 5초마다 되풀이하지 않는다"는 반영하지 못한 까닭과 5초마다 도는 반영 반복의 문장이다. 작업 뒤 정리의 실패(`retired_cleanup_failed`)는 지금도 작업마다 한 줄이라 같은 모양으로 둔다.
- 명세 Nit(`copy_orphans_removed`와 `orphan_collections_removed`): 요구에 없지만 컬렉션이 왜 사라졌는지 알 수 있는 유일한 기록이라 둔다.
- 명세 Nit(늦은 `create_collection`이 빈 컬렉션을 되살린다): 다음에 뜰 때나 정리 작업이 지운다.
- 나머지 냄새: `check_copies` 이름은 명세의 "견주기"를 따른다. `_compare`의 네 칸 조건은 여기서만 쓴다. `on_undeleted` 람다 둘과 `QdrantSearchCopy` 생성 둘은 부르는 쪽이 달라 둔다. `collection_seconds`의 두 동작은 독스트링이 설명한다.

PR 직전 리뷰에 밀 주장: 위 `copy_loop.py` 세 문장, `CopyCompared`의 "`documents`는 어긋났는데 표시가 없던 문서의 수다", 포트의 "부르기 전에 표시가 없던 문서의 수를 낸다", `retire_cleanup.py`의 "사본의 상태 줄은 조각 지우기를 마친 뒤에 지운다".

## PR 직전 리뷰

### 버그·성능 (`bug-perf-review`, 받은 그대로)

기준 `48162e23`, 범위 38개 파일.

- [Minor] `src/rag_engine/worker/processing.py:18`: 모듈 독스트링은 `copy_compared`가 싣는 수를 "표시를 남긴 문서 수"라고 적지만, 실제 값은 부르기 전에 표시가 없던 문서의 수입니다. (유효)
  - 시나리오: '값이 잘못됨' 표시가 이미 있는 문서 하나만 어긋나면, 견주기는 그 표시를 번호를 새로 매겨 다시 남기는데 로그는 `documents=0`입니다. 반대로 견주는 사이에 버전이 물러나면 표시는 하나도 남지 않는데 수는 1 이상으로 실릴 수 있습니다.
  - 제안: "견준 조각 수, 어긋났는데 표시가 없던 문서 수"로 바꿉니다.

밀어 본 네 문장(`copy_loop.py` 모듈 독스트링, `CopyCompared`의 `documents`, `leave_drift_marks`의 반환값, `retire_cleanup.py`의 상태 줄 삭제 차례)은 코드를 읽어 맞다고 판정했다. 함수를 부르지는 않았다.

오탐으로 판정한 것 6건: 완전히 지운 문서에 표시를 넣다 외래 키 위반(표시 표는 문서 행을 가리키지 않는다), 물러난 버전의 표시를 반영하다 지운 컬렉션에 넣기, 뜰 때의 견주기가 반영을 오래 막음, 컬렉션 하나를 못 지우면 정리가 멈춤(명세대로), 서버가 Qdrant 설정을 새로 요구함(이미 필수), 옛 프로브 `bulk-removal/run.py`의 `start_reindex` 인자(전부터 맞지 않던 것).

따라가지 않은 것: 새 시험 두 파일, `compare_time.py` 본문, `drift_mutations.toml`의 원문 대조, 인자만 더한 기존 시험.

### 판정

- 고친 것: `processing.py` 모듈 독스트링을 "견준 조각 수, 어긋났는데 표시가 없던 문서 수"로 바꿨다.

### 보안 (`/security-review`, 받은 그대로)

2026-12-30에 이어받은 세션이 `origin/dev`(`f8648f2e`)를 합친 뒤 돌렸다(`2367854c`). CodeRabbit CLI는 클라우드에 없어 `bug-perf-review`와 이 명령이 PR 직전 리뷰를 대신한다. 아래는 하위 작업의 보고다. 지적이 없어 거짓 양성을 거르는 하위 작업은 띄우지 않았다.

> ## 보안 리뷰 결과: 보고할 취약점 없음 (High/Medium 0건)
>
> 대상: `origin/HEAD...HEAD`. 코드를 읽어 확인했고, 테스트나 프로브는 실행하지 않았으며 파일도 고치지 않았습니다. 테스트 파일은 따로 검토하지 않았습니다.
>
> ### 확인한 것
>
> - **접근 그룹이 틀리거나 낡은 채로 남아 문서가 새는가**
>   - 지금 검색(`app/search.py`)은 후보를 PostgreSQL에서만 뽑고 Qdrant 사본은 읽지 않습니다. 사본 값이 낡아도 현재는 누구에게 더 보이는 문서가 생기지 않습니다.
>   - 새 견주기(`app/check_copies.py`)는 조각 ID, 문서, 그룹, 갱신일을 비교합니다. 사본에 직접 쓰지 않고 표시만 남기며, 고치는 쪽은 조각 표의 지금 값을 넣습니다.
> - **지운 문서가 사본에 되살아나는가**
>   - 사본에만 남은 조각은 그 문서에 표시가 남고, 반영할 때 조각 표에 없으면 사본에서 지워집니다.
>   - 표시 표는 문서에 외래 키가 없어(migration 0016), 문서가 완전히 지워진 뒤에도 표시를 남길 수 있습니다.
> - **다른 설치의 Qdrant 컬렉션을 지우거나 쓰는가**
>   - 삭제 대상은 제 앞머리에 32자리 사본 ID가 붙은 컬렉션 중 `search_copies`에 없는 것뿐입니다.
>   - 컬렉션 목록을 먼저 읽고 DB 줄을 나중에 읽는 순서라 막 만든 컬렉션은 지워지지 않습니다.
> - **물러난 버전 정리**
>   - 대상은 물러난 버전과 주인 없는 버전으로만 한정되고, 살아 있는 버전의 컬렉션은 건드리지 않습니다.
>   - 물러난 버전은 채우기를 새로 시작하지 않습니다(`fill_copies.start_fill`).
> - **주입**
>   - 새 SQL은 모두 SQLAlchemy 바인딩을 씁니다.
>   - Qdrant 경로는 해시 앞머리와 UUID hex로만 만들어 사용자 입력이 섞이지 않습니다.
> - **로그**
>   - 새 이벤트(`copy_failed`, `copy_compared`, `copy_orphans_removed`)는 UUID, 개수, 까닭 코드만 싣습니다.
>   - 예외는 메시지 없이 남깁니다.
> - **권한**
>   - 재색인 API의 인증 방식은 바뀌지 않았고, MCP에 새 쓰기 도구는 없습니다.
>   - 서버에 새로 만든 Qdrant 클라이언트는 기존 어댑터를 그대로 씁니다(프록시와 리디렉션을 따르지 않음).
>
> ### 취약점으로 보지 않은 것 (참고)
>
> 컬렉션 앞머리는 데이터베이스 **이름**의 해시로만 정해집니다(`adapters/qdrant.py:123`). 단독 compose의 이름은 늘 `rag`라서, 설치 둘이 Qdrant 하나를 함께 쓰면 이번에 더한 고아 삭제가 서로의 사본을 지웁니다.
>
> 명세(`.scratch/qdrant-search/spec.md` 137행, 766행)가 이 구성을 지원하지 않는다고 적어 두었습니다. 공격자가 노릴 수 있는 경로도 아니고 사본은 다시 채울 수 있어 보고 항목에서 뺐습니다.
>
> 나중에 검색이 사본을 읽게 되면, 사본의 그룹 값이 낡은 동안 접근 그룹을 PostgreSQL에서 다시 거르는지는 그 변경에서 따로 봐야 합니다.

판정: 고친 것 없음. 참고의 첫 항목(설치 둘이 Qdrant 하나를 함께 씀)은 명세가 지원하지 않는 구성이라 PR의 "남긴 위험"에 적는다.

## 여기서 멈춘 까닭

2026-12-30(UTC)에 다른 세션(중재 세션)이 사용자의 지시를 전해 왔다. 새 계정으로 이어받을 수 있게 새 작업, 새 PR, 새 리뷰 회차, 병합을 하지 말고 커밋해 푸시한 뒤 끝내라는 것이다. 원래 지시문의 범위였던 "PR과 병합까지"는 여기서 멈춘다.

## 다음

브랜치 `feature/12-find-drift-and-orphans`. 구현, 셀프 리뷰 반영, 버그·성능 리뷰, 100,000조각 측정, 티켓 상태(`done`)까지 원격에 있다. PR은 열지 않았다. 남은 일은 차례대로 이렇다.

1. `/security-review`를 돌린다(CodeRabbit CLI는 클라우드에 없다). 결과를 이 일지의 "PR 직전 리뷰"에 적는다. `bug-perf-review`는 마쳤으므로 다시 돌리지 않는다.
2. 리뷰를 반영해 커밋한 뒤 `uv run python tools/mutate.py .scratch/qdrant-search/probes/drift_mutations.toml`로 변이 14개를 한 번 다시 돌린다. 표지를 적은 뒤에는 14번만 다시 돌렸고, 나머지는 `--check`(원문과 표지의 꼴)만 봤다.
3. PR을 연다(템플릿 `.github/PULL_REQUEST_TEMPLATE.md`, 계약 영향 "없음", 업그레이드할 때 손댈 것 "없음"). 본문에 견주는 시간 2.3~2.8초를 적는다. 이 일지의 시점에 열린 PR #335가 `domain/ports.py`와 `server/app.py`를 함께 고치고 있어 나중에 병합하는 쪽에서 충돌할 수 있다.
4. CI와 리뷰를 확인해 병합하고(`next-session`의 `merge.md`), 회고를 돌린다.

회고 후보 하나: 코드를 고친 뒤 커밋 전에 `uv run python tools/mutate.py --staged`를 손으로 치지 않아, 옛 변이 표의 원문이 깨진 것을 32분짜리 커밋 검사가 끝나서야 알았다(회차는 세지 않았다).

답을 기다리던 질문은 없다.

다음 세션의 시작 프롬프트:

```
저장소 njh6803/rag-engine의 브랜치 feature/12-find-drift-and-orphans를 이어받는다. git fetch origin feature/12-find-drift-and-orphans 뒤 git switch feature/12-find-drift-and-orphans 한다. docs/journal/2026-12-30-0237-12-find-drift-and-orphans.md의 "다음"을 읽고 남은 일(보안 리뷰, PR, 병합)을 한다. 티켓은 .scratch/qdrant-search/issues/12-find-drift-and-orphans.md다. .claude/skills/implement/SKILL.md의 남은 단계를 따른다.
```
