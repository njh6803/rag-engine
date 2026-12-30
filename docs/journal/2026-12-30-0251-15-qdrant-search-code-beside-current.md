# qdrant-search 15: Qdrant로 찾는 검색 코드를 지금 검색 옆에 짓는다 · 2026-12-30

`next-session` 지시문으로 연 클라우드 세션이다. `origin/dev`(`bcdefd41`) 위에 `feature/15-qdrant-search-code-beside-current`를 땄다.

## 구현

- 조각 표에서 받은 조각을 확인하고 글을 읽는 `VectorIndex.list_confirmed_chunks`, 질의의 낱말을 키워드 칸과 같은 함수로 쪼개는 `split_query_words`, 사본의 줄과 표시에 적힌 까닭을 읽는 `list_copy_failure_reasons`를 더했다. 받은 조각을 확인하는 조건은 `vector_index.py`의 `_confirm_sql` 한 곳에 있고, Qdrant에 보내는 그룹 목록은 `app/find_candidates.py`의 `find_candidates` 한 곳에서 짓는다. doc-permission의 그룹 공개 범위는 이 두 곳에 더한다. 문서마다 좁힌 대상은 그 밖에 사본의 칸과 Qdrant 어댑터의 조건도 늘려야 한다(doc-permission 기능 계획).
- Qdrant에 묻고, 확인하고, 다시 묻고, RRF로 합치는 코드는 `app/find_candidates.py`다. 검색과 평가는 `find_candidates`를, 현재 버전을 다시 읽는 검색은 `find_in_current_version`을 부른다. 제품의 검색은 아직 부르지 않는다(티켓 18).
- 막힌 까닭을 고르는 것은 `domain/search_copy.py`의 `choose_copy_block`이고, 1초 묻기와 적힌 까닭 읽기는 `app/copy_block.py`의 `find_copy_block`이다. 대시보드(티켓 20)가 같이 부른다. 진단 묶음(티켓 23)은 5초를 기다리고 데이터베이스를 못 읽어도 물어야 해서, 그 티켓이 이 함수를 고쳐 쓴다(23의 메모).
- 답의 모양은 평가가 지금 받는 `SearchDiagnosis` 그대로다. 점수가 같으면 UUID 차례다. Qdrant가 후보 수의 경계에서 동점 조각 가운데 어느 것을 넣을지는 정해지지 않는다.

## 시험과 변이

- 시험은 구현과 함께 썼고, 구현 전의 빨강은 불러올 모듈이 없어 난 것뿐이다. 주요 조건을 잡는지는 `probes/find_candidates_mutations.toml`(23개. 리뷰 전 17개, 셀프 리뷰에서 5개, PR 직전 리뷰에서 1개를 더했다)로 봤다. 첫 실행에서 "앞 차례에 확인한 조각을 답에 더한다"가 초록이었다. 후보 수가 2라서 앞에서 확인했다가 지운 조각이 순위에서 잘려 있었다. 후보 수를 조각 수와 같게 고쳐 빨간 것을 봤다.
- 구현 뒤 첫 실행에서 시험 넷의 가정이 틀렸다. `fill_chunks`가 글을 그대로 키워드 칸에 넣어 낱말 검색이 조각을 못 찾았고, 처음 보는 지운 조각이 빠진 차례에는 같은 수로 한 번 더 묻는 것이 맞았고, Qdrant는 후보 수의 경계에서 동점 조각을 아무것이나 넣었고, 조각 표의 기본 키 색인 이름은 `pk_chunks`다.
- 새 SQL이 `JOIN sources ...` 줄을 그대로 써서 `source-sync`의 변이 표 한 줄의 원문이 두 번 나타났다. 뒤 줄까지 적어 한 번만 나타나게 고치고, 다시 돌려 빨간 것을 봤다.

## 셀프 리뷰

범위: base `bcdefd41`, 커밋 0개, 고친 파일 8개와 새 파일 7개(작업 폴더). 두 축을 나란히 돌렸다.

### 표준 축(sonnet·high)

Critical과 Major가 없었다. 지적마다의 판정은 아래 표다.

| 지적 | 판정 |
|---|---|
| Minor: `explain_confirmed_chunks(*, generic: bool)`이 불리언 플래그 인자다 |고친다. 계획을 읽는 메서드를 둘로 나눈다 |
| Minor: 조각 없는 지식베이스의 닿지 못함 시험이 `CopyUnavailable`만 보고 까닭을 단언하지 않는다 |고친다. 까닭(`CopyBlock.UNREACHABLE`)을 단언한다 |
| Minor: `_confirm_sql`의 "조건은 이 문장 한 곳에만"과 일지의 "접근 그룹 조건은 이 두 곳"이 넘친다 |고친다. 문장의 범위를 Qdrant에서 받은 조각의 확인으로 좁히고, 일지의 접근 그룹 문장을 doc-permission 기능 계획에 맞춘다 |
| Minor: `CopyBlock` 독스트링의 "검색의 오류가 이 넷으로"가 명세의 `cause`와 다르다 |고친다. 검색의 오류는 닿지 못함과 거절로 묶어 알린다고 적는다 |
| Minor: `copy_block.py`와 일지의 "진단 묶음이 같이 쓴다"는 티켓 23의 5초 대기, DB를 못 읽어도 묻기와 맞지 않는다 |고친다. 독스트링과 일지를 사실에 맞추고, 5초 대기와 데이터베이스를 읽지 못한 때는 티켓 23의 메모에 넘긴다(23은 18에 막혀 있고 18은 15 뒤다) |
| Minor: 든 그룹이 없으면 없는 버전이나 지난 시한에도 `is_current=True`이고 `TimeoutError`가 없다 |고친다. 든 그룹이 없어도 `is_current`는 조각 표에 물어 낸다. 지난 시한에 빈 결과를 내는 것은 기다릴 일이 없어 둔다 |
| Nit: `OFFSET 0` 설명의 "기본 키로 하나를 찾는다"는 작은 표에서는 아니다 |고친다. 조각 20,000개에서의 계획이라고 적는다 |
| Nit: 시험 파일 머리의 "흉내 내지 않고, 끼어들 때만"과 `copy.fail`이 어긋난다 |고친다 |
| Nit: `SearchDiagnosis` 독스트링이 새 생산자에 맞지 않는다 |고친다 |
| Nit(판단): `CopyBlock`의 Block이 문서 블록과 겹친다, `_MORE`가 모호하다 |`_MORE`는 이름을 바꾼다. `CopyBlock`은 둔다(명세와 티켓의 "막힌 까닭"이고 독스트링이 뜻을 말한다) |
| Nit(판단): RRF 상수와 주석이 두 벌, `ConfirmedChunk`가 `SearchHit`을 되풀이한다 |둔다. 상수와 옛 SQL은 티켓 19가 옛 메서드를 지우며 하나가 되고, `ConfirmedChunk`는 점수가 없고 순번이 있어 `SearchHit`과 다르다 |
| Nit(판단): `_usable_copy`는 `CopyTarget` 메서드감, 시험의 출력 인자 |둔다. 형식 버전을 견주는 다른 자리(`fill_copies.py`)는 판정이 다르고, 출력 인자는 시험의 한 곳뿐이다 |

### 명세 축(본 세션의 모델)

Critical과 Major 표시는 없었고 범위 넘침도 없었다. 재현은 scratchpad의 복사본에서 했다.

| 지적 | 판정 |
|---|---|
| 모든 버전의 까닭을 읽을 때 물러난 버전의 `search_copies.rejection_code`가 다시 나온다(재현) | 고친다. 만드는 중과 현재 버전의 까닭만 읽고, 시험을 먼저 써서 빨간 것을 본다 |
| 조각이 없는 길에서 `list_copy_targets` 뒤에 전환과 정리가 끝나면 빈 성공을 낸다(재현) | 고친다. 든 그룹이 없는 길과 함께 `is_current`를 조각 표에 물어 낸다 |
| 갱신일 기간이 Qdrant로 가는지 보는 시험이 없고(빼도 통과), 점수 값은 `None`이 아닌지만 본다 | 고친다. 보낸 조건과 벡터 점수 값을 단언하고 변이를 더한다 |
| 점수가 같은 조각의 UUID 차례는 받은 것 안에서만 지켜지고, 후보 수 경계에서는 Qdrant가 고른다 | 둔다. 티켓 18의 메모에 평가를 다시 잴 때의 확인거리로 넘긴다(18은 15에 막혀 있다) |

반영에서 결함을 재현하는 시험 셋(물러난 버전의 까닭, 현재가 아닌 버전의 두 길)은 고치기 전에 빨간 것을 봤다. 갱신일 조건과 벡터 점수의 시험은 처음부터 초록이라 변이로 빨간 것을 봤다.

## PR 직전 리뷰

CodeRabbit CLI가 이 클라우드 환경에 없어 내장 `/security-review`와 `bug-perf-review`를 돌렸다. 커밋하고 `origin/dev`(`48162e23`)를 합친 뒤다.

### 보안(`/security-review`)

High와 Medium이 없었다. SQL 매개변수, 볼 수 있는 범위의 조건, 로그에 남는 값을 코드로 읽었다. 참고로 새 검색 함수가 토큰의 범위를 스스로 보지 않는 것을 적어, 티켓 18의 메모에 넘겼다(18은 15에 막혀 있다).

### 버그·성능(`bug-perf-review`)

Critical과 Major가 없었고 Minor가 셋이었다.

| 지적 | 판정 |
|---|---|
| `find_candidates`의 `deadline` 설명이 실제보다 넓다. 시한은 Qdrant에 묻기 직전과 묻는 동안에만 본다 | 고쳤다. 설명을 좁히고 티켓 18의 메모에 전체 제한을 거는 일을 적었다 |
| 물러난 버전의 사본 줄이 컬렉션을 지울 때까지 남는다는 주석이 지금 코드와 어긋난다(지우는 코드는 티켓 12가 짓는다) | 고쳤다. 남아 있을 수 있다고만 적었다 |
| 시간 초과와 닿지 못함을 가르는 갈래에 시험이 없고, Windows의 시계 눈금에서는 어긋날 수 있다(Windows는 재현하지 못해 보류로 냈다) | 시험과 변이를 더했다. Windows의 어긋남은 두었다. 제품은 리눅스 컨테이너에서 돌고, 티켓 18이 전체 제한을 걸면 시간 초과가 된다 |

## 회고

후보 9개다. 승인 4, 기각 5, 넘김 0이다. 승인한 넷은 모두 이미 있는 대기열 항목의 회차이고, 이 세션에서 새로 반영한 것과 새 항목은 없다.

| 후보와 사건 | 판정과 근거 | 간 자리 |
|---|---|---|
| 티켓 PR을 병합하려고 `merge.md`를 Read로 열었는데 153줄 가운데 107줄까지만 받았다 | 승인: 열린 항목이 이미 처방한 사건 | `merge-md-exceeds-read-cap` 24회차 |
| 시험을 구현과 함께 써 구현 전의 빨강을 보지 않았다(원칙 I) | 승인: 열린 항목이 이미 처방한 사건 | `surface-tests-after-implementation` 21회차(20회차는 열린 PR 335가 먼저 적었다) |
| 셀프 리뷰를 반영하며 쓴 `vector_index.py`의 주석이, 아직 없는 "컬렉션을 지우는 코드"를 있는 것처럼 적었고 PR 직전 리뷰가 잡았다 | 승인: 이미 있는 지침(`code-review` 6단계 1)을 어겨 리뷰가 잡은 사건 | `review-fix-sentence-wrong-after-rule` 53회차 |
| PR 직전 리뷰에서 변이를 하나 더하고도 일지의 "22개"를 고치지 않은 채 PR을 열었다. 회고를 하다 알아채 23개로 고쳤다 | 승인: 열린 항목이 이미 처방한 사건 | `journal-counts-stale-after-late-edits` 20회차 |
| 명세 축이 결함 둘(물러난 버전의 까닭, 버전 전환을 놓치는 두 길)을 잡았다 | 기각: 리뷰가 제 몫을 했고 시험으로 고정했다 | 일지에만 |
| 새 SQL 때문에 `source-sync` 변이 표의 원문 한 줄이 두 번 나타났다 | 기각: 이미 있는 검사(`tools/mutate.py --check`, 커밋의 `--staged`)가 알린다 | 일지에만 |
| 변이의 표지를 호출 한 토막이나 단언 풀이 줄로 골라 도구가 거절했다 | 기각: 이미 있는 검사가 그 자리에서 알렸다 | 일지에만 |
| 구현 뒤 첫 실행에서 시험 넷의 가정이 틀렸다 | 기각: 시험이 그 자리에서 알렸다 | 일지에만 |
| 커밋이 백그라운드에서 도는 동안 "커밋하지 않은 변경이 있다"는 종료 훅이 떴다 | 기각: 이 저장소의 훅이 아니라 클라우드 환경의 훅이고, 잃은 것이 없다 | 일지에만 |

## 다음

### PR #337은 병합 전에 멈췄다

다른 세션이 전한 사용자 지시(새 작업, 리뷰 회차, 병합을 하지 말고 이어받을 수 있게 정리하라)에 따라 여기서 멈췄다. 이 세션은 처음에 "PR과 병합까지"를 맡았고, 병합이 남았다. PR은 https://github.com/njh6803/rag-engine/pull/337 (base dev)이다.

멈춘 때의 상태다. 일지를 적은 이 커밋을 푸시하면 CI와 claude-review가 새 머리에서 다시 돈다.

- 바로 앞 머리 `bf9ba755`에서 `scope`, `ticket`, `title`, `standalone`, `image`, `web`, `e2e`, `eval-fast`, `eval-full`, `claude-review`, CodeRabbit은 성공이었다. `python`과 `visual`은 도는 중이라 결과를 보지 못했다. 로컬 pre-commit의 전체 pytest는 `4a4cae12`에서 통과했고, 그 뒤 커밋은 문서만 바꿨다.
- claude-review의 첫 회차(`4a4cae12`)는 지적이 없었다. CodeRabbit의 첫 요청은 무료 한도에 걸렸고, 둘째 요청으로 받은 것이 첫 회차다.

판정하지 않은 지적이 둘이다. 둘 다 그 봇이 이 PR에서 낸 첫 지적이라, `merge.md`의 회차 세기대로 지적마다 고칠지 정한다.

| 낸 곳 | 지적 |
|---|---|
| CodeRabbit, `tests/app/test_find_candidates.py:732` (Minor) | 검색 작업이 `held.entered`를 알리기 전에 실패하면 시험이 그 이벤트를 끝없이 기다린다. 이벤트와 작업의 끝을 함께 기다리고, 시간 제한을 두고, `finally`에서 작업을 회수하라고 한다 |
| claude-review, `src/rag_engine/adapters/postgres/vector_index.py:1548`, `:1555` (Minor) | 시험만 부르는 `explain_confirmed_chunks`와 `explain_confirmed_chunks_generic`이 제품 어댑터에 있다. 시험 도우미로 옮기라고 하며, 티켓 19에서 옮겨도 된다고 적었다 |

남은 차례다.

1. 두 지적을 판정한다.
2. `git fetch origin` 뒤 `git merge-base --is-ancestor origin/dev HEAD`가 1이면 `origin/dev`를 합치고 `uv run pytest tests/test_plan_status.py`를 돌린 뒤 푸시한다.
3. 검사가 모두 끝난 것을 보고 `merge.md`대로 squash 병합한 뒤, 원격 브랜치를 정리하고 dev의 푸시 CI를 본다.
4. `next-session`의 순서 2(다음 작업 정하기)를 한다. 이 세션은 하지 않았다.

### 병합한 뒤

- 티켓 15가 병합돼도 새로 풀리는 티켓은 없다. 18은 12, 14, 16, 17도 기다린다(`18-switch-search-to-qdrant.md`의 `Blocked by` 줄).
- 티켓 18과 23의 `## 메모`에 이 티켓에서 넘긴 일을 적었다. 18은 `find_in_current_version`을 부르는 법, 동점 조각의 차례, 토큰 범위 확인, 검색 전체에 거는 시간 제한이다.
- 나란히 도는 12, 13, 16, 17 가운데 `src/rag_engine/domain/ports.py`를 고치는 것이 있으면 뒤에 병합하는 쪽에서 충돌할 수 있다(PR 335도 그 파일을 고친다).
