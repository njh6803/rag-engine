# admin 13: 대시보드 · 2026-12-02

`next-session`이 낸 지시문으로 연 세션의 기록이다(Sonnet 5.5 / high). 시작 프롬프트는 `/implement .scratch/admin/issues/13-dashboard.md`이고, 브랜치는 `feature/13-dashboard`, 작업은 같은 이름의 워크트리다. 범위는 PR을 열고 병합하는 데까지다.

## 한 것

- 검색 시간 표(서버): 포트 `SearchTimingStore`(`domain/ports.py`), PostgreSQL 구현 `PostgresSearchTimingStore`(`record`, `summarize`, `delete_before`), 값 `SearchTiming`과 `SearchLatency`(`domain/entities.py`). 쓰기는 검색 유스케이스(`app/search.py`의 `search_documents`) 끝에서 응답과 따로 한다. MCP 검색 도구와 검색 시험이 같은 유스케이스를 부르므로 두 길이 같은 표에 적힌다. 쓰기는 `asyncio.timeout`(1초) 안에서 하고, 실패하거나 넘기면 그 줄을 버리고 `search_timing_dropped` 경고 한 줄만 남긴다. 질의 내용은 넘기지 않는다.
- 검색을 하지 않은 갈래: 현재 색인 판이 없는 지식베이스의 빈 검색은 적지 않는다(`SearchResults.outcome`이 `NO_CURRENT_VERSION`). 리랭커를 쓰지 않으면 리랭커 칸이 비고(`outcome`이 `RERANKED`가 아닐 때), 맞는 조각이 없어도 검색을 했으므로 적는다.
- 시험이 쓰지 못하는 저장을 끼울 수 있게 `create_app`/`assemble_app`과 `run_server` 고정물이 `search_timing_store`를 받는다. 서버가 내려갈 때 엔진을 닫기 전에 `settle_timing_writes()`가 남은 쓰기를 기다린다.
- 보관: 설정 `RAG_SEARCH_TIMING_RETENTION_DAYS`(기본 30, 0 이하는 거부), 하루 한 번 도는 정리 작업의 여섯째 단계 `_delete_old_search_timings`가 `now - 기간`보다 앞선 줄을 지운다. `.env.example`에 예시 줄을 더했다.
- `GET /api/v1/admin/dashboard`(`get_dashboard`, 권한 표 `operate`·`admin`): `documents`는 임시 삭제하지 않은 문서를 `overall_status`로 센 여섯 칸, `chunks`는 지식베이스마다의 현재 판의 조각 합, `search_latency`는 최근 24시간의 건수와 `percentile_cont(0.5/0.95)`다. 검색이 0건이면 둘은 null이다.
- 지식베이스 응답에 `chunk_count`, 색인 판 응답에 `number`를 더했다(만든 시각 차례, 1부터).
- `openapi.json`과 화면의 API 코드(`generated/openapi.ts`, `contract.test-d.ts`)를 다시 만들었다.
- 화면: 대시보드(`/`). 숫자 카드(문서, 조각, 수집 대기, 실패, 최근 검색 지연), 원천 표, 색인 칸, 첫 설치의 시작 안내, 읽는 중과 읽지 못함. 집계, 원천 목록, 지식베이스 목록을 따로 읽어 모두 30초마다 다시 읽는다. 머리에 30초마다 새로 읽는다는 안내와 읽은 시각(HH:MM), "새로 고침" 단추가 선다. 탐색의 대시보드 줄은 이미 있었다.

## 알게 된 것

- 견본(Storybook)은 브라우저에서 돌아서 `msw`를 가져오는 파일을 못 쓴다. 처음에 서버 틀과 가짜 서버를 한 파일(`testing/dashboard.ts`)에 두었다가 견본이 `debug` 모듈의 `default` 내보내기 오류로 못 열렸다. 값 틀(`dashboard.ts`)과 가짜 서버(`dashboardServer.ts`)로 가르니 풀렸다(원천 쪽 `sources.ts`와 `sourceServer.ts`가 이미 그렇다).
- 견본 검사는 임의값 클래스(`flex-[2_1_520px]`, `grid-cols-[repeat(auto-fit,…)]`)를 막는다. 닫힌 눈금의 `grid-cols-6`과 `wide:col-span-2`로 바꿨다.
- axe의 `label-content-name-mismatch`: 링크에 보이는 글이 "2"인데 `aria-label`이 "실패한 문서 2건 보기"면 낱말이 달라 걸린다. "실패한 문서 2 건 보기"로 숫자를 낱말로 떼었다.
- 서버의 "수집 중"은 색인 작업이 돌고 있거나 볼 판의 색인이 끝나지 않은 문서이고, "대기"는 받았고 작업이 돌지 않는 문서다. 화면의 "수집 대기"는 둘의 합이다.

## 판단

- 정리 단계는 따로 작업을 만들지 않고 기존 정리 작업(하루 한 번)의 여섯째 단계로 실었다. 같은 주기이고 같은 가짜 시계 시험 틀을 쓰며, 작업 종류와 예약을 더하면 설정과 대기열 항목이 늘어서다.
- 현재 색인 판이 없는 빈 검색은 표에 적지 않는다. 검색을 한 것이 아니라 비어 있다고 답한 것이라 지연 통계를 흐린다.
- 대시보드의 원천 표와 색인 칸은 새 집계 칸 없이 기존 원천 목록과 지식베이스 목록으로 그린다(티켓 6).
- 빈 안내의 두 번째 단추는 "원천 만들기" 대신 "원천 보기"(`/sources`)다. 원천을 만드는 화면은 20이 짓는다. 20이 병합되면 이 링크를 만드는 화면으로 바꾼다.
- 좁은 폭(320px)의 원천 표는 보드(`dash-m`)의 카드 목록 대신 가로로 밀리는 표다. 원천 목록 화면(19)과 같은 결정이다.
- 대시보드의 읽기 간격은 늘 30초다. 원천에 도는 동기화가 있어도 5초로 줄이지 않는다(머리의 "30초마다"와 같아야 한다).

## 검사

손으로 친 것은 모두 초록이다.

- `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`(0 errors), `uv run lint-imports`(2 kept).
- `pnpm -C web verify`(940개), `pnpm -C web run test:storybook`(192개), 사진 비교(`visual:admin`)의 정답 40장 새로 찍음. 기존 사진은 바뀌지 않았다.
- `uv run python tools/run_checks.py`는 6495개가 통과하고 둘이 실패했다. 하나는 `tests/server/test_admin_knowledge_bases.py`의 날것 줄 구분 문자(CRLF)였고, 하나는 설치 안내(README)에 `RAG_SEARCH_TIMING_RETENTION_DAYS`가 없는 것이었다. 둘 다 고친 뒤 해당 시험 파일만 다시 돌려 통과했다.
- 변이 표 `.scratch/admin/probes/dashboard_mutations.toml`의 열네 변이가(이 뒤 열여덟까지 늘었고 아래 갱신 줄과 "PR 봇 리뷰" 절에 적는다) 모두 기대대로 빨강이고, 빨개진 시험은 각 변이가 겨냥한 시험이다.
- 셀프 리뷰 반영 뒤: `ruff check`, `ruff format --check`, `pyright`(0 errors), `lint-imports`(2 kept)와 관련 시험 75개가 초록이다. 24시간 창 시험(`test_최근_24시간_안의_검색만_센다`)과 변이 15번을 더해 변이 열다섯을 모두 다시 돌렸고 전부 기대대로 빨강이다(표지도 맞았다). 변이 표지를 시험 원문에 그대로 있는 문구로 처음 달았다가 도구가 거절해, 받은 값이 문구에 들어가는 `f"24시간 창에 든 검색이 {count}건이다"`로 고쳤다.

## 셀프 리뷰

범위: 기준 SHA `7c4955f`(`origin/dev`의 merge-base), 수정한 파일 27개, 커밋 0개, 미추적 파일 20개(정답 사진 40장은 뺀다). 표준 축(Sonnet·high)과 명세 축을 나란히 돌렸다.

**표준 축**: 하드 위반 2(Major 1, Minor 1), 판단 항목 여럿. 가장 나쁜 것은 상세 응답의 번호표 어긋남(Major).
**명세 축**: 빠짐 3, 범위 넘침 3, 잘못 4. 가장 나쁜 것은 24시간 창을 서버 HTTP 경로로 보는 시험이 없는 것.

고친 것:
- **Major, 상세 응답이 판 목록을 두 번 읽어 번호표와 어긋날 수 있다**(`app/admin_knowledge_bases.py`). 읽기 한 번으로 번호표와 판 목록을 함께 만든다(`_report`가 판 목록을 인자로 받는다). 두 읽기 사이에 재색인이 판을 만들면 `numbers[version.id]`가 `KeyError`를 내 500이 되던 자리다.
- **Minor, 갈래를 고르는 데이터클래스의 불리언 칸 둘**(`CODING_STANDARDS.md` "불리언 플래그"). `SearchResults.searched`와 `SearchTimings.reranked`를 열거 `SearchOutcome`(`NO_CURRENT_VERSION`, `SEARCHED`, `RERANKED`) 하나로 합쳤다. 변이 1·2의 `old` 줄도 함께 고쳤다.
- **Minor, `SearchDeps` 독스트링의 지어낸 사용처와 미래형**: "없으면(평가 도구 등) 적지 않는다"를 "없으면 적지 않는다"로, "검색 시험이 같은 유스케이스를 부르므로 두 길이"를 "적는 자리가 이 유스케이스라 이것을 부르는 길은 모두"로 고쳤다. 평가 도구(`eval_run`)는 `SearchDeps`를 쓰지 않는다.
- **Minor, 모듈 전역 `_pending_writes`에 다른 이벤트 루프의 작업이 섞이면 `settle_timing_writes`의 `gather`가 `ValueError`**: 부른 루프의 쓰기만 기다리게 했다.
- **명세 축 (a)1, 24시간 창을 서버 경로로 보는 시험이 없다**: `tests/server/test_admin_dashboard.py`에 `test_최근_24시간_안의_검색만_센다`(25시간, 23시간, 1시간 전 줄을 넣고 건수 2)를 더하고 변이 15번(창을 두 배로)을 표에 더했다.
- **명세 축 (c)1, 설치 안내가 검색 시간 줄 지우기를 "정리 작업이 지웁니다"라고 썼다**: 티켓이 그 지우기를 "정리 작업"이라는 이름에 넣지 말라고 했다. `deploy/standalone/README.md`를 "작업자가 하루에 한 번 도는 때에 함께 지웁니다"로 고쳤다.
- **명세 축 (c)3, 티켓 Comments가 서버 쪽 변이 여덟을 모두 실제 테스트 PostgreSQL 위의 시험이 잡는다고 쓴 것이 틀렸다**: 셋은 가짜 저장을 쓰는 시험이 잡는다. Comments를 고쳤고 변이 수는 열다섯이 됐다.

남긴 것과 이유:
- **지식베이스 `chunk_count`와 대시보드의 `chunks`가 지운 원천의 조각을 센다**(표준 축 5, Minor). 원천 삭제 작업이 조각을 옮기기 전까지만 어긋나고, 티켓의 "현재 판에 든 조각의 합"과 맞다. 검색과 같은 기준으로 맞추려면 `chunks`에서 원천까지 이어 거르는 쿼리가 따로 든다. 쓰는 사람이 조각 수와 검색 결과의 차이를 말하면 다시 본다.
- **`DashboardSources.tsx`가 `SourceTable.tsx`의 칸과 `LINK_BUTTON`이 `Button`의 클래스를 베꼈다**(표준 축 Duplicated Code). 원천 표는 티켓 19가 짓고 화면 틀은 사진 비교 정답에 걸려 있어, 공통 부품으로 빼는 일은 따로 한 화면 정리 티켓이 맞다. 이 티켓에서 `SourceTable`을 고치면 19의 정답 사진까지 다시 찍게 된다.
- **`_utc_now`가 `app/search.py`와 `server/app.py`에 따로 있다**, `login_clock` 이름, `_write_timing`이 `deps`와 `deps.timing_store`를 함께 받는 것, `CleanupCounts.search_timings_deleted`만 기본값 0, 렌더 중의 `new Date()`, 변이 표지의 Windows 경로: 판단 항목이고 동작이 어긋나지 않는다.
- **보드와 다른 곳**(명세 축 (a)2, (b)): 좁은 폭의 원천 표, 둘째 단추 "원천 보기", 숫자 카드 아래의 "최근 24시간, 검색 N건" 줄, 색인 칸의 `reindex_needed` 안내. 모두 티켓 Comments에 적었거나 이 일지의 판단에 있다. 사용자의 승인 기록은 없고 PR 본문에서 알린다.
- **조립(`assemble_app`)이 넘기는 기본 쓰기 한도(1초)를 보는 시험이 없다**(명세 축 (a)3, Minor). 시험이 한도를 인자로 덮어 짧게 둔 것과 같은 길이고, 기본값 1초는 상수 하나다.

다시 돌린 명령과 결과는 아래 "검사"의 갱신 줄에 적는다.

## PR 직전 리뷰

`coderabbit-review` 서브에이전트가 CLI 축으로 끝까지 돌았다(`Seat: not assigned`, `Plan: Free`, CLI 0.7.5). 범위는 `origin/dev..HEAD`(커밋 `4fec420`)의 75개 파일이다. Critical·Major는 없다.

고친 것:
- **Minor, 후보가 0건이면 리랭커를 부르지 않는데 결과가 `RERANKED`가 되어 표에 `rerank_ms=0.0`이 적힌다**(`app/search.py`). 티켓과 `SearchTiming`의 "리랭커를 쓰지 않으면 칸이 빈다"와 어긋난다. 리랭커가 있어도 후보가 없으면 `SEARCHED`로 둔다. 시험 `test_리랭커가_있어도_후보가_없어_부르지_않았으면_리랭커_칸이_빈다`와 변이 16번을 더했다.
- **Nit, `SearchDeps` 독스트링의 "이것을 부르는 길은 모두 같은 표에 적힌다"가 과장이다**(`timing_store`를 줄 때만 맞다). "`timing_store`를 준 길은 모두"로 고쳤다.
- `SearchOutcome`의 독스트링도 "리랭커가 후보를 실제로 다시 매긴 `RERANKED`일 때만"으로 고쳤다.

남긴 것과 이유:
- **지식베이스마다 `count_version_chunks`를 차례로 부른다**(CLI 지적 2·3, Minor). 지식베이스 수가 적은 것이 전제이고, 조각이 아주 많아졌을 때의 비용은 티켓 Comments에 이미 적었다. 손대려면 id 목록을 받아 `GROUP BY`로 센다.
- **`_pending_writes`가 서로 다른 스레드의 루프에서 함께 고쳐질 수 있다**(Nit). 지금 시험은 `settle_timing_writes`를 같은 루프에서만 부른다. 운영은 루프가 하나다.
- **앞 정리 단계가 계속 실패하면 여섯째 단계가 돌지 않아 검색 시간 줄이 쌓인다**(Nit). 정리 작업이 이미 단계마다 이어서 도는 구조라 이 티켓에서 바꾸지 않는다.
- **"수집 대기"와 "실패" 숫자의 링크가 필터 없는 `/documents`로 간다**(Nit). 문서 화면의 필터는 화면 안의 상태이고 주소로 받지 않는다(15가 지었다). 주소 쿼리를 받게 하는 일은 문서 화면의 일이다.

## PR 봇 리뷰(CodeRabbit, claude-review)

PR #144의 머리 `1212054`에서 모든 검사가 초록이었고, CodeRabbit이 Minor 넷을, claude-review가 Minor 하나와 Nit 하나를 냈다. Critical·Major는 없다. 이 회차는 넷을 고치고 둘은 남긴다.

고친 것:
- **Minor, 변이 표지가 Windows 경로 구분자를 담았다**(`dashboard_mutations.toml`의 "기준 시각의 줄까지 지운다"). 표지 `tests\adapters\...:99: AssertionError`는 Linux에서 맞지 않는다. 시험 단언에 `f"기준 시각의 줄까지 포함해 {deleted}건을 지웠다"` 메시지를 달고 표지를 `기준 시각의 줄까지 포함해 2건을 지웠다`로 바꿨다.
- **Minor, 대기열 항목의 `redirect-outside-worktree` 문장이 부정확했다**(`read-main-checkout-path-from-worktree.md`). 그 이름은 가드가 아니라 2026-11-30에 만료한 대기열 항목이다. 문장을 고쳐 `tools/hook_bash_cd_outside.py`는 `cd`만 막고 리다이렉트로 쓰는 길은 판정하지 않으며(그 코드에 리다이렉트를 다루는 줄이 없다), 그 길을 다룬 항목은 만료했다고 적었다.
- **Minor, `delete_before`가 DB 일시 오류를 번역하지 않았다**(`adapters/postgres/search_timing_store.py`). 정리 작업은 일시 실패를 받아야 작업을 다시 예약하는데, 드라이버 예외가 그대로 올라갔다. `index_maintenance.py`와 같이 `translate`로 `TransientFailure(DATABASE_UNAVAILABLE)`를 올린다. 시험 `test_연결하지_못해_지우지_못하면_일시_실패로_올린다`와 변이 7번을 더했다. 연결 기한을 주지 않으면 이 PC에서 2분 넘게 걸려 `?connect_timeout=2`를 붙였다(`test_postgres_error_translation.py`의 선례와 같다). 붙인 뒤 3초대에 끝난다.
- **Minor, 경과 시간이 집계의 읽은 시각을 기준으로 셌다**(`DashboardPage.tsx`). 집계만 실패하면 원천은 새로 읽혀도 "0초째"에서 멈춘다. 원천을 읽은 시각(`sources.readAt`)을 쓰게 했다. 시험은 시계를 300초 넘긴 뒤 "새로 고침"으로 원천을 읽게 하고 `17분째`를 기다린다(처음에는 시계만 넘겼다가 응답을 받는 비동기 처리가 가짜 시계 안에서 끝나지 않아 `12분째`로 남았다). 변이 18번을 더했다.

남긴 것과 이유:
- **Minor(claude-review), 모듈 전역 `_pending_writes`**: 부른 루프의 쓰기만 기다리게 해 다른 루프 때문에 `ValueError`가 나는 길은 이미 막았다. 집합을 `SearchDeps`나 별도 객체가 쥐게 하는 일은 검색 조립 전체를 건드리는 더 큰 정리이고, 운영은 루프가 하나라 지금 동작이 어긋나지 않는다. 쓰는 곳이 둘 이상의 루프로 늘어나면 다시 본다.
- **Nit(claude-review), `login_clock` 이름**: 판단 항목이고 동작이 어긋나지 않는다.

검사(이 회차 뒤): `ruff check`, `ruff format --check`, `pyright`(0 errors), `lint-imports`(2 kept)가 초록이고 `pnpm -C web verify`는 941개가 통과한다. 변이 표 전체를 다시 돌려 열여덟이 모두 기대대로 빨강이다(표지도 맞았다).

### 둘째 회차(머리 `bf1a218`)

모든 검사가 초록이었다. CodeRabbit이 Minor 하나를, claude-review가 Minor 셋과 Nit 둘을 냈다. 둘째 회차부터는 Critical·Major만 고치는 규칙이라 Critical·Major가 없는 이 회차는 하나만 고쳤다.

고친 것:
- **Minor(CodeRabbit), 일시 오류 변이의 표지가 연결이 즉시 거절되는 환경에서 맞지 않는다**(`dashboard_mutations.toml` 7번). 표지에 든 `psycopg.errors.ConnectionTimeout`은 이 PC처럼 거절이 기한까지 걸리는 환경의 출력이다. 두 길에 공통인 `sqlalchemy.exc.OperationalError`만 남겼다. 한 줄이라 일지를 푸시하는 커밋에 함께 실었다.

남긴 것과 이유:
- **Minor(claude-review), 검색을 부르는 곳이 `_rank`의 리랭커 호출 조건을 `reranked`로 되풀이한다**(`app/search.py`). 한쪽만 바뀌면 어긋날 수 있다는 지적은 맞다. 지금은 두 조건이 한 함수 안 두 줄이고 시험(`test_리랭커가_있어도_후보가_없어_부르지_않았으면_리랭커_칸이_빈다`)과 변이 3번이 어긋남을 잡는다. `_rank`가 부른 여부를 돌려주게 하면 반환 모양이 바뀌어 다른 호출부도 건드린다.
- **Minor, `_pending_writes`와 `login_clock` 이름**: 첫 회차의 판단과 같다(앞 절).
- **Nit, `count_version_chunks`의 설명 "삭제 보관함의 조각은 세지 않는다"가 구현과 어긋난다는 지적: 맞지 않다.** 삭제 보관함은 `archived_chunks` 표이고 `chunks`와 다르다. 구현은 `chunks`만 세므로 설명이 맞다(`tables.py` 232줄, `vector_index.py` 13줄). 지적이 걱정한 것은 지운 원천의 조각이 보관함으로 옮겨지기 전의 길이고, 그 길은 첫 셀프 리뷰의 남긴 것 1번에 적었다.
- **Nit, `CleanupCounts.search_timings_deleted`만 기본값 0**: 판단 항목이고 동작이 어긋나지 않는다(셀프 리뷰의 남긴 것 3번과 같다).

## 회고

후보 4건을 냈다. 승인 1, 기각 3, 넘김 0이다.

- **스크래치 파이썬의 `write_text`가 시험 파일을 CRLF로 바꿨다: 기각.** `tests/server/test_admin_knowledge_bases.py`를 Bash heredoc의 `Path.write_text`로 고쳤고, `tools/run_checks.py` 안의 `test_이_저장소의_추적_파일에_날것_줄_구분_문자가_없다`가 그 자리에서 잡았다(194줄). 이미 있는 검사가 알렸다(4단계 기각). 닫힌 `crlf-from-script-edits`(11회차)가 검사로 간 처방이고, 그 항목이 남긴 "편집 도구에서 나면 훅 후보"의 조건은 이번에 맞지 않는다(스크래치 스크립트였다). 회차는 더하지 않았다.
- **견본이 `msw`를 가져와 못 열렸다: 기각.** Storybook 시험이 `debug` 모듈 오류로 알렸고, 원천 쪽 `sources.ts`와 `sourceServer.ts`의 나눔이 본보기로 이미 있다. 검사가 그 자리에서 알렸다.
- **설치 안내에 `RAG_SEARCH_TIMING_RETENTION_DAYS`가 없었다: 기각.** `test_이_저장소의_설치_안내는_묶음의_다른_파일과_어긋나지_않는다`가 알렸다.
- **티켓을 주 체크아웃의 절대 경로로 읽었다: 승인.** 사건은 위 항목 파일에 적었다. 사건은 하나이고 손상은 없어(Edit 전에 알아차렸다) 층은 훅이지만 더하는 것이라 다섯 번째에 반영한다. 대기열 `read-main-checkout-path-from-worktree`를 새로 썼다(1회차). 같은 일을 다룬 열린 항목은 없었다(찾은 것은 Bash 리다이렉트를 다룬 `redirect-outside-worktree`뿐이고 그 항목은 닫혔다).
- 만료할 항목: 없다(`tools/queue_open_rows.py`의 "만료할 항목"이 없음). 이 브랜치가 아직 `origin/dev`를 합치기 전이라 `--ref origin/<기준 브랜치>`로 다시 도는 확인은 병합 직전에 한다.

## 다음

- 티켓 13이 병합되면 티켓 22(단독 compose의 관리 포트)를 연다.
- 검색을 부르는 곳이 이벤트 루프를 둘 이상 쓰게 되면 `app/search.py`의 모듈 전역 `_pending_writes`를 `SearchDeps`나 별도 객체가 쥐게 옮긴다(PR 봇 리뷰 절의 남긴 것).
- 20(원천 만들기 화면)이 병합되면 대시보드 빈 안내의 둘째 단추를 "원천 보기"에서 만드는 화면으로 가는 링크로 바꾼다.
- 기능의 마지막 열린 티켓을 닫는 세션이 계획의 `끝:` 줄과 `docs/release-notes/features/`의 기능 단락을 더한다. `deploy/standalone/`에 보관 일수 설정이 늘었다는 점도 그 단락에 든다.
