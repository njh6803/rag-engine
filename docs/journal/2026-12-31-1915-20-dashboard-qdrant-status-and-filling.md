# 대시보드가 Qdrant의 멈춤·거절과 검색 준비의 진행을 보인다 (qdrant-search 20)

시각은 한국 시각이다.

## 한 일

- 이 세션은 사람이 지시문을 손으로 붙여 넣어 연 클라우드 세션이다. 앞 세션의 `open-session`이 이 세션을 열지 못했거나 쓰이지 않았다. 까닭은 모른다.
- 대시보드 응답에 `search_copy`(Qdrant의 상태와 준비 중인 지식베이스 목록)를, 지식베이스 하나의 응답에 `search_copy`(모습과 조각 수 둘)를 더했다. 진행은 읽을 때 센다(`app/copy_progress.py`). 상태를 고르는 일은 티켓 15의 `find_copy_block`을 부른다. 서버는 Qdrant에 묻는 일과 다른 값을 읽는 일을 `asyncio.gather`로 나란히 돌린다.
- 대시보드의 위험 줄 넷과 "검색을 준비하는 중입니다", 지식베이스 화면의 색인 절 알림을 지었다. 새 스토리 일곱 가운데 여섯이 대시보드의 것이고 하나가 지식베이스의 것이다. 지식베이스에는 판단용 스토리 하나(`PreparingBeforeReindexNotice`)를 더했다.
- 처음에 대시보드의 지식베이스 목록을 `grid-cols-[...]` 임의 값 클래스로 그렸다가 토큰 검사(`judgeClasses`)에 막혀 CSS 표 배치로 바꿨다. 지식베이스 알림의 진행 막대는 320px 사진에서 짧게 눌려 보여서, 폭이 모자라면 조각 수가 다음 줄로 가게 고쳤다.

## 시험

- 새 시험 `tests/app/test_search_copy_progress.py`(9개)와 `tests/server/test_admin_search_copy.py`를 더했다. 서버 시험은 구현 전에 빨강(11개 실패)을 봤다. 앱 시험과 스토리는 구현 뒤에 쓴 것이 있어 변이 표 `probes/dashboard_mutations.toml`(7개)로 빨강을 봤다.
- 채우는 진행을 세는 시간을 `probes/dashboard/fill_progress_time.py`로 쟀다. `count_fill_chunks`는 가운데값 11~16ms다. 채우는 동안 `read_dashboard` 전체가 2,538~4,382ms로 길어진다(다 채웠을 때 316ms). 늘어난 시간은 대시보드가 전부터 하던 `indexed` 문서 세기에서 난다. 표시가 있으면 PostgreSQL이 문서마다 표시 표를 통째로 읽는 계획을 고르는 것을 `EXPLAIN (ANALYZE)`로 손으로 봤다. 이 티켓의 코드가 아니라 고치지 않았고 `.scratch/qdrant-search/plan.md`에 넘겼다.

## 셀프 리뷰

범위: base `0c3517a4`, 커밋 0개, 미추적 파일 포함. 표준 축은 sonnet·high, 명세 축은 본 세션의 모델이다.

### 표준 축(Critical 0, Major 2, Minor 5, Nit 1, smell 3)

- Major: `_current_copy`의 `copies[current.id]`는 현재 버전을 읽은 뒤 전환되면 `KeyError`가 난다(지식베이스 상세 조회가 500).
- Major: 서버 시험이 "틀린 키에 Qdrant가 보내는 글"이라며 `"api-key"`를 단언하는데 실제 글과 달라 새어도 잡지 못한다.
- Minor: `probes/README.md`에 `dashboard_mutations.toml` 줄이 없다. 일지의 "대기열 72"가 파일로 풀리지 않는다. 명세의 "대시보드 응답 전체"는 `read_dashboard`만 잰 값이다. 일지의 근거 표시가 모자라고 넘긴 곳이 없다. `dashboard.test.ts`의 "명세의 글자 그대로다"는 닿지 못함과 자리 없음에는 거짓이다.
- Nit: `dashboard.ts`에서 거절하는 동안에는 채우지 못한다고 까닭을 댄 주석이 넓다.
- smell: 막대와 조각 수를 그리는 두 곳의 중복, `**dict(...)`로 타입 정보를 잃는 자리, `preparing`이라는 이름에 다 채운 것도 담기는 점.

### 명세 축

- C1: 표준 축의 첫 Major와 같다. 전환이나 지식베이스 삭제와 상세 읽기가 겹치면 `KeyError`로 500이 난다.
- C2: 채우기가 시작된 뒤에 올린 문서는 채우기 표시가 없어 채운 조각으로 센다. Qdrant가 멈춘 동안에도 막대가 나아갈 수 있다. 명세의 "막대가 멈춘다"와 "남은 것은 채우기가 남긴 표시가 있는 문서의 조각 수다"가 부딪친다.
- C3(Minor): 채우는 중에 재색인 전환이 끝난 지식베이스는 새 `filled_at` 때문에 "검색됩니다"로 끼어든다(코드로 추론한 것).
- 부분: 대시보드 시험에 표시에 적힌 `bad_key` 경로가 없다. 서버 시험이 제품이 만들 수 없는 상태(컬렉션을 만든 줄의 `rejection_code`)를 적는다.
- 주장: 프로브는 `read_dashboard`만 재므로 "대시보드 (응답) 전체"가 넓다. `probes/README.md`에 변이 표 줄이 없다. `domain/search_copy.py`의 "작업자가 줄을 한꺼번에 적고"는 거짓이다(버전마다 따로 커밋한다).
- 지운 것이 되살아나거나 전환이 영영 막히는 자리는 찾지 못했다고 보고했다. 범위 밖 동작도 없다.

### 반영

고친 것:
- 두 축의 `KeyError`(Major): `_current_copy`가 목록에 없으면 null을 낸다. 시험 `test_읽는_사이_현재_버전이_바뀌면_…`로 `KeyError`를 먼저 봤고, 변이 표에 여덟째를 더했다.
- 새는지 보는 시험이 Qdrant의 실제 글 `Invalid API key`를 본다.
- 적힌 까닭의 시험을 제품이 적는 두 자리(사본의 줄은 컬렉션을 못 만든 때, 문서의 표시)로 바꿨고 표시의 `bad_key`를 더했다.
- `probes/README.md`의 변이 표 줄, 명세와 일지의 잰 조건, 일지의 대기열 번호, `domain/search_copy.py` 독스트링, `dashboard.ts` 주석, `dashboard.test.ts`의 시험 이름, `**dict(...)`를 고쳤다.
- 느린 `indexed` 세기는 `.scratch/qdrant-search/plan.md`에 넘겼다.

남긴 것:
- C2: 명세의 세는 규칙("채우기가 남긴 표시")을 그대로 따랐다. 두 문장이 부딪치는 것을 기능 계획에 적었고 바꿀지는 사용자가 정한다.
- C3: 명세의 고르는 규칙을 글자 그대로 따르면 생기는 드문 겹침이라 두었다.
- smell: 막대와 조각 수를 그리는 두 곳은 그림의 모양이 달라 두었다. `preparing`은 명세의 "검색 준비"를 따른 이름이다.

PR 직전 리뷰에 넘길 새 주장:
- 명세: "`read_dashboard` 전체. HTTP와 JSON 변환, 백업과 평가의 알림, Qdrant에 묻는 시간은 뺐다"
- `domain/search_copy.py`: "작업자는 버전의 줄과 표시를 먼저 적고 문서를 표시 번호 차례로 반영하므로, 줄만 있는 것은 채우는 중이 아니다."
- 기능 계획의 "티켓 20이 넘긴 것" 두 항목

다시 돌린 것: `ruff check`, `ruff format`, `pyright`(0 errors), 관련 pytest 109개 통과, `vitest run apps/admin/format` 676개, `prettier --check`. 전체 pytest와 `lint-imports`는 커밋의 pre-commit이 돈다.

## 첫 커밋 시도

pre-commit이 막았다. pytest는 10,836개 통과에 2개 실패였다. 지식베이스 응답의 키 목록을 세는 시험에 새 칸 `search_copy`가 없었고(명세가 더한 칸이다), 포트 메서드를 갈래에 올리는 시험에 `count_fill_chunks`가 없었다. 두 목록에 이름을 더했다. 변이 표 검사는 이 티켓이 옮긴 코드 두 곳의 원문이 다른 표에서 사라진 것을 잡았다(`evaluation_attention_mutations.toml`, `find_candidates_mutations.toml`). 원문을 새 자리로 옮기고 그 변이 둘을 돌려 빨강을 봤다. 인용 검사의 경고 1건은 일지의 따옴표를 뗐다.

## 커밋과 dev 합치기

둘째 커밋 시도에서 pre-commit이 통과했고(`525a81df`), 그 뒤 변이 8개를 모두 돌려 빨강을 봤다. 일하는 동안 dev에 eval-screen 17과 21(#358, #359)이 병합되어 `origin/dev`를 충돌 없이 합쳤다. 합친 상태에서 `tools/run_checks.py`가 모두 통과했고(pytest 2,362.6s), `pnpm -C web verify`가 통과했다(시험 2,642개). `sibling_overlap.py`는 0으로 끝났다. 열린 PR 가운데 #360, #362부터 #365까지가 이 브랜치와 같은 파일을 고치므로 나중에 병합하는 쪽이 충돌을 푼다.

화면 사진은 이 저장소의 폭(320, 1280)으로 찍은 것을 그림과 견줬다. 그림의 10b는 폭 375다.

## PR 직전 리뷰

PR(#366)을 연 뒤에 돌렸다. CodeRabbit CLI는 이 환경에 없어 내장 `/security-review`와 `bug-perf-review`를 돌렸다.

### 보안(`/security-review`)

지적 없음. 바뀐 두 경로가 운영자 로그인이나 admin 토큰을 요구하고, 새 칸에 Qdrant의 주소·컬렉션 이름·키·보낸 글이 없고, 새 조회가 바인드 인자를 쓰고, 화면에 `dangerouslySetInnerHTML`이 없는 것을 서브에이전트가 코드를 읽어 확인했다.

### 버그·성능(`bug-perf-review`)

Critical 0, Major 0, Minor 2. 둘 다 `domain/search_copy.py`의 `measure_copy`다.

- 컬렉션을 아직 만들지 못한 사본도, 채우기를 시작한 뒤에 올린 문서의 조각을 채운 것으로 세어 "채우는 중"과 가득 찬 막대가 될 수 있다. `measure_copy`를 불러 `collection_created_at=None`과 `FillChunks(30, 0)`에서 `filling 30/30`을 확인했다고 보고했다.
- 독스트링에서 채운 조각이 없으면 기다리는 중이라고 적은 문장: 문서 하나뿐인 지식베이스는 다 넣을 때까지 0으로 세므로 "기다리는 중"에서 바로 다 채움이 된다.
- 밀 주장 셋에서는 반례를 찾지 못했다. 기능 계획의 첫 항목에 적은 조회 계획은 다시 `EXPLAIN`하지 않아 확인하지 못했다고 보고했다.

반영:
- 둘 다 고쳤다. 컬렉션이 없는 사본은 "기다리는 중"에 채운 조각 0이다. 시험 `test_컬렉션을_만들지_못한_…`로 `filling 4/9`의 빨강을 먼저 봤고 변이 표에 아홉째를 더했다. 명세의 세는 규칙에 그 한 문장을 보탰다. 독스트링은 문서 단위로 센다고 좁혔다.
- 새 주장(밀 것): `measure_copy` 독스트링의 "채운 수는 문서 단위로 늘고, 0이면 차례를 기다리는 것으로 본다", 명세의 "컬렉션을 아직 만들지 못한 사본과 형식 버전이 다른 사본은 채운 조각이 없다".
- 다시 돌린 것: 관련 pytest 67개 통과, 변이 9개 모두 빨강, `ruff check`, `ruff format`, `pyright`, `lint-imports` 통과. 전체 시험은 커밋의 pre-commit이 돈다.

## 봇 회차

첫 회차(머리 `8fe4a738`): claude-review 지적 없음. CodeRabbit은 별이 적은 저장소라 자동 리뷰를 건너뛰어 `@coderabbitai review`로 따로 부른다. CI에서 `python` 잡이 1개 실패했다(10,841개 통과). `tests/app/test_job_lease.py::test_처리하는_동안_작업_담당_기록의_기한을_그_삼분의_일마다_늘린다`로, 0.5초 대기 안에 기한 연장이 돌아야 통과하는 시험이다. 이 PR은 그 시험과 작업자 코드를 고치지 않았고, dev의 최근 실행 다섯은 초록이며, 로컬 전체 검사에서도 통과했다. 대기열의 만료 항목 `load-sensitive-time-tests`, `load-time-assertion-margins`와 같은 종류라 회고에 넘긴다. 리뷰 반영 커밋의 푸시로 CI가 새로 돌므로 따로 다시 돌리지 않는다.

## dev 합치기(티켓 19, 23)

푸시하기 전에 dev에 qdrant-search 19(#363)와 23(#364)이 병합되어 합쳤다. 충돌 넷(`find_candidates.py`, `admin_knowledge_bases.py`, `copy_block.py`, `find_candidates_mutations.toml`)을 풀었다.

- 23이 `copy_usable`을 들였고 이 브랜치는 `CopyTarget.usable_copy_id`를 들여 같은 판정이 두 벌이었다. `usable_copy_id`가 `copy_usable`을 부르게 하고 `find_candidates`의 `_usable_copy`를 지웠다. 변이 표의 원문을 `copy_usable`로 옮기고 그 변이를 돌려 빨강을 봤다.
- 23의 `CopyVersionReport.filled_chunk_count`(진단 묶음)는 컬렉션이 없어도 채운 수를 셌다. 명세에 보탠 문장에 맞춰 0을 내게 했고, 시험에 단언을 더해 `4 == 0`의 빨강을 먼저 봤다.
- 23의 `KnowledgeBaseCopy`와 이름이 겹친 대시보드의 클래스를 `PreparingKnowledgeBase`로, 지식베이스 상세의 칸을 `copy_progress`로 바꿨다. API의 칸 이름은 `search_copy` 그대로다.

합친 뒤에 변이 9개가 모두 빨강이고, `ruff`, `pyright`, `lint-imports`, `pnpm -C web verify`(시험 2,643개)가 통과했다. 전체 pytest는 병합 커밋의 pre-commit이 돈다.

## dev 합치기(eval-screen 20)

CI를 기다리는 동안 eval-screen 20(#360)이 dev에 병합되어 다시 충돌했다. 충돌한 곳은 `DashboardAttention.tsx`, `DashboardView.tsx`, `DashboardView.stories.tsx` 셋이고 두 쪽의 줄을 모두 살렸다. Qdrant 위험 줄은 맨 위에, 평가 줄은 맨 뒤에 선다. 합친 뒤 `pnpm -C web verify`(시험 2,725개)와 `pnpm -C web visual:admin`(946개)이 통과했고 `openapi.json`은 다시 만들어도 바뀌지 않았다.

## 봇 회차(머리 `357ec4bd`)

claude-review는 지적이 없었다. CodeRabbit의 첫 리뷰는 Minor 3건이고 셋 다 보류했다. 이유는 지적마다 PR 답글에 남기고, 뒤로 넘기는 일은 기능 계획의 "티켓 20이 넘긴 것"에 적었다.

- 채우기를 시작한 뒤 올린 문서가 채운 수를 늘린다. 지적이 맞고, 명세의 두 문장이 부딪치는 문제라 사용자가 정한다.
- "확인 필요" 목록이 라이브 영역이 아니다. 이 PR 전의 줄도 같아서 목록 전체의 일로 넘겼다.
- 작업자의 키만 틀릴 때 경고의 글이 넓다. 코드를 읽어 맞는 것을 확인했다. 명세의 [사용자 선택] 문구라 사용자 확인 없이 바꾸지 않는다.

## 회고

후보 다섯 가운데 승인 둘, 기각 셋이고 넘긴 것은 없다. 승인한 것은 모두 이미 열린 항목의 회차라 이 세션에서 반영하지 않았다. 만료할 항목은 없었다.

| 후보 | 판정과 근거 | 간 자리(회차) |
|---|---|---|
| 나란히 돈 티켓 20과 23이 "쓸 수 있는 사본" 판정과 채운 조각 수를 각자 지었고 클래스 이름도 겹쳤다. dev를 합칠 때 드러났다 | 승인(열린 항목이 처방한 사건이라 회차를 센다) | `parallel-tickets-share-unowned-piece`(11) |
| 이 PR이 고치지 않은 기한 연장 시험이 CI의 `python` 잡에서 빨갰다 | 승인(여러 곳에서 나는 같은 결함이라 회차를 센다) | `timing-assert-tests-red-on-dev`(7) |
| 컬렉션이 없는 사본의 채운 조각 수를 셀프 리뷰가 놓쳤다 | 기각(PR 직전 `bug-perf-review`가 잡았고 새 기준이 아니다) | 없음 |
| 명세의 문장 둘이 새 문서에서 부딪치고, 고른 경고 문구가 작업자 키만 틀린 때에 넓다 | 기각(리뷰가 잡았고, 고칠지는 사용자의 명세 결정이다) | 없음 |
| 충돌 없는 dev 병합에 전체 검사를 다시 돌려 한 시간쯤 더 썼다 | 기각(`next-session`의 `merge.md`가 이미 계획 시험만 돌리라고 적는다. 내가 병합을 커밋하지 않고 멈춰 pre-commit이 돌았다) | 없음 |

## 다음

- PR 366의 병합은 사용자에게 먼저 묻는다.
- 사용자가 정할 것 둘이 `.scratch/qdrant-search/plan.md`의 "티켓 20이 넘긴 것"에 있다. 채우는 동안 새 문서가 진행 막대를 늘리는 것과, 작업자의 키만 틀릴 때의 경고 문구다.
- 같은 절에 아직 티켓이 없는 일이 둘 있다. 채우는 동안 `indexed` 문서 세기가 느린 것과, "확인 필요" 목록의 변화를 화면 읽기 프로그램에 알리지 않는 것이다.
- `qdrant-search`에 남는 티켓은 22(PR 365가 열려 있다)와 24다. 24는 22를 기다린다.
- `release-0-1`의 티켓 열두 장이 dev에 들어와 `ready-for-agent`다(#361).
- 원격 브랜치 남음: `feature/14-switch-waits-for-copy`, `feature/18-switch-search-to-qdrant`(git 프록시가 삭제 푸시를 HTTP 403으로 거부했다).
- 중재 세션이 2026-12-31에 전한 말: 첫 정식 릴리스 0.1.0의 `release-0-1` 명세는 사용자의 PC 세션이 브랜치 `docs/release-0-1-spec`에서 쓰고 있고 아직 병합되지 않았다. 다음 작업을 고를 때 그 명세를 열지 말고, 이어지는 티켓 나누기도 그 명세가 병합되기 전에는 시작하지 않는다. 이 말은 다음 지시문이나 인계에도 그대로 옮긴다.
- 위 말의 조건인 명세 병합은 그 뒤에 끝났다(#357). 다음 지시문에는 위 말과 이 사실을 함께 옮긴다.
