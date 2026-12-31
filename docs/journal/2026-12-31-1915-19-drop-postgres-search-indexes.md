# PostgreSQL의 검색 색인과 옛 검색 코드를 지운다 (qdrant-search 19)

이 세션은 next-session 지시문을 사람이 손으로 열어 붙여 넣어 시작했고(open-session이 보낸 꼴이 아니다), 앞 세션의 open-session이 왜 열지 못했거나 쓰이지 않았는지는 모른다(대기열 72).

## 셀프 리뷰 (base `0c3517a4`, 파일 62개, 커밋 0개, 미추적 0개)

### 표준 축 (sonnet·high)

문서 위반 Major 4건, Minor 이하 4건, 냄새 2건이다.

- Major 1. 업그레이드 원고 6행의 "색인 작업, 문서 삭제가 그 시작을 기다리지 않습니다"는 거짓이다. 둘 다 재색인 시작의 행 잠금을 여전히 기다린다.
- Major 2. `app/reindex.py`의 "조각을 쓰는 작업 단위를 기다리지 않는다"도 거짓이다. 커밋 전에 멈춘 문서 삭제를 시작이 지식베이스 행 잠금에서 기다렸다. 새 시험은 `LOCK TABLE`만 흉내 내서 이름이 과하다.
- Major 3. 재색인 시작과 서로를 기다린다는 옛 논증이 `vector_index.py`, `ports.py`, `cleanup.py`, `group_move.py`에 남았다.
- Major 4. `test_lock_order_overlaps.py`의 원천 정리 주석 "새로 기다리지 않는지 본다"는 그 잠금을 없앤 변이가 초록이라 보지 않는다.
- Minor. `core/spec.md` 144행 "조각만 지운다"(사본 컬렉션과 상태 줄도 지운다), `group-kb/spec.md` "조각부터"(컬렉션이 먼저다). `group-kb/spec.md` 232·448·525행과 `core/spec.md` 248행에 "바뀜" 표시가 없다. 원고의 "두 색인"은 HNSW가 버전마다라 둘보다 많을 수 있다. 낡은 말 `test_조각도_색인도_없이…`, `_sql_literal`의 "UUID의 글뿐".
- 냄새. `SearchQuery.dimensions`는 읽는 곳이 없다(possible Speculative Generality). `_enqueue_index_jobs`의 `int | None`(possible Mysterious Name).

#### 표준 축 반영

고친 것은 다음과 같다. 새로 쓴 사실 문장은 PR 직전 리뷰에 밀 주장으로 넘긴다.

- Major 1. 업그레이드 원고: "재색인 시작이 조각 표를 잠그지 않습니다. 전에는 재색인 시작이 벡터 색인을 만드는 동안 설치 전체에서 조각을 쓰는 작업(문서의 색인 작업, 문서 삭제 등)이 기다렸습니다. 재색인하는 지식베이스의 문서를 바꾸는 작업은 지금도 재색인 시작이 끝날 때까지 기다릴 수 있습니다."
- Major 2. `app/reindex.py`: "조각 표는 잠그지 않으므로 조각을 쓰는 작업 단위 가운데 같은 행(지식베이스, 색인 버전, 문서, 작업)을 잡는 것과만 서로를 기다린다." 새 시험의 이름을 `test_재색인_시작은_조각_표의_잠금을_기다리지_않는다`로 좁혔다.
- Major 3. `vector_index.py`, `ports.py`, `cleanup.py`, `group_move.py`에서 재색인 시작을 까닭으로 든 문장을 고쳤다. 남긴 까닭은 ID 순으로 한 번에 잡는 차례다.
- Major 4. `test_lock_order_overlaps.py`의 원천 정리 주석: "재색인 시작이 조각 표를 잠그지 않게 된 뒤(qdrant-search 19)로는, 정리가 \"인사\"의 버전 행을 뒤늦게 새로 기다리게 고쳐도 이 장면은 통과한다."
- Minor. `core`·`group-kb` 명세의 "바뀜" 표시를 고치고 넷을 더했다. 원고의 "두 색인"을 고쳤다. `test_조각_없이_사본의_줄만_남은_버전의_컬렉션도_지운다`로 이름을 바꿨고 `_sql_literal`의 설명을 고쳤다.
- 냄새. 옛 SQL만 읽던 `SearchQuery.dimensions`를 지웠다.

남긴 것은 `_enqueue_index_jobs`의 `int | None` 하나다. 판단 항목이고 독스트링이 `None`의 뜻을 적는다.

### 명세 축

- Major. 합친 순위의 점수가 같을 때 UUID 차례인지를 보는 단언이 지운 시험과 함께 없어졌다. 동점 차례를 뒤집어도 앱 시험 604개가 통과했다(명세 "합친 순위의 점수가 같을 때도 지금처럼 UUID 차례다").
- Minor. `group-kb` 명세 8행과 447행에 "바뀜" 표시가 없다. 이름을 바꾼 시험들은 PR 본문에 적어야 한다.
- 판정 필요. 출시 후보에 이미 실린 업그레이드 원고 둘(`reconcile-knowledge-base-job.md`, `delete-knowledge-base.md`)이 벡터 색인을 말해, 0.1.0 정식 노트에서 새 원고와 어긋나 보일 수 있다.
- 교차. 되살아나거나 전환이 막히는 자리는 찾지 못했다. 남는 틈은 원천 정리·그룹 이동에서 조각 버전의 선잠금을 빼도 겹침 시험이 초록이라, 두 작업이 버전 행 둘을 엇갈려 기다리는 교착을 지키는 시험이 없다는 것이다(교착은 코드를 읽은 추정).

#### 명세 축 반영

- Major. `test_한쪽에만_든…` 시험에 낱말 쪽 조각을 먼저 넣고, 합친 점수가 같은 두 후보의 차례가 UUID 차례인지 보는 단언을 더했다(이름 끝에 `…고_동점은_UUID_차례다`). 동점 차례에서 조각 ID를 빼는 변이를 `find_candidates_mutations.toml`에 더했고, 이 변이와 벡터 점수 변이가 둘 다 빨강이었다.
- Minor. `group-kb` 명세 8행과 447행에 표시를 달았다. `search-eval` 명세의 보조 이음매 줄에도 지운 메서드를 가리키는 표시를 달았다.
- 업그레이드 원고. 출시 후보에 실린 원고 둘은 고치지 않고, 새 원고에 "앞 릴리스의 안내에 벡터 색인을 만들거나 지운다고 적힌 것은 이 릴리스부터 해당하지 않습니다."를 더했다.
- 남긴 것. 조각의 버전 행을 미리 잡는 차례를 지키는 겹침 시험이 넷만큼 비었다. 이 티켓의 체크박스에 없는 새 겹침 장면이 필요하므로 짓지 않았고, `.scratch/qdrant-search/plan.md`에 맡은 티켓이 없다고 적었다.

## PR 직전 리뷰

CodeRabbit CLI가 이 클라우드 환경에 없어 `/security-review`와 `bug-perf-review`로 갈음했다. 리뷰한 머리는 `40e0e20e`(`origin/dev`의 `9a779ce0`을 합친 뒤)다.

### 보안 (`/security-review`)

확신이 높은 취약점은 없다. 남은 확인 문장(`_confirm_sql`)이 옛 SQL 검색이 걸던 지식베이스의 그룹 범위, 색인 버전, 지운 원천 제외, 사용자 필터를 그대로 걸고, 평가의 진단은 `find_candidates`를 지난다. 마이그레이션 0018은 SQL에 사용자 입력을 넣지 않는다.

### 버그·성능 (`bug-perf-review`)

Critical·Major는 없고 Minor 1건이다.

- Minor. 업그레이드 원고의 "앞 릴리스의 안내에 …"는 0.1.0 정식 노트에서 맞지 않는다. 정식 노트는 옛 원고를 같은 노트에 함께 싣기 때문이다. 고쳤다: "다른 항목이나 앞 릴리스의 안내에 벡터 색인을 만들거나 지운다고 적힌 것은 이 릴리스부터 해당하지 않습니다."
- 리뷰가 따라간 것. 셀프 리뷰를 반영하며 쓴 나머지 문장은 코드와 맞았다. 원천 정리 장면은 선잠금을 뺀 변이에 조각 표의 `SHARE` 잠금을 흉내 내 되살리면 `40P01`로 실패했다(리뷰가 본 것이고 출력은 커밋하지 않았다).

### 다시 돌린 명령과 결과

셀프 리뷰를 반영한 뒤의 검사는 커밋의 pre-commit으로 갈음했다. 모두 통과했고 전체 pytest는 2293초가 걸렸다. `dev`를 합친 뒤에는 `ruff check`, `pyright`, `lint-imports`, 변이 표 `--check`, 상태 시험 138개가 통과했다.

PR은 [njh6803/rag-engine#363](https://github.com/njh6803/rag-engine/pull/363)이다. 머리 `f45b789`에서 CI의 검사가 모두 통과했고 claude-review는 "지적 없음"이었다. CodeRabbit은 시간당 한도(Review rate limited)로 리뷰하지 않았다.

## PR 봇 회차

CodeRabbit 첫 회차(머리 `00eb602`)는 Minor 2건이다.

- 고쳤다. 동점 차례의 변이가 늘 빨강은 아니었다. 정렬 키에서 조각 ID만 빼면 동점의 차례가 UUID 집합의 순회 차례라, 위 명세 축 반영에 적은 빨강은 우연히 볼 수 있는 것이었다. 변이가 모은 차례(벡터 쪽부터)를 남기게 바꿨다.
- 보류했다. `.scratch/qdrant-search/probes/edit/edit_time.py`처럼 지운 메서드를 부르는 옛 측정 프로브가 남았다. 지운 PostgreSQL 색인을 둔 채 잰 기록이라, 고치면 잰 조건이 바뀐다. 커밋한 출력은 그대로 있다. 프로브가 깨지는 것을 알리는 검사가 없는 일은 대기열 `probe-caller-breaks-on-signature-change`에 있다.

`dev`에 PR 359가 병합되어 충돌한 대기열 항목 하나를 풀고 합쳤다.

## 회고

후보 일곱: 승인(회차 세기) 넷, 기각 셋, 넘김 없음. 만료할 항목은 없었다.

- 승인. 결정을 바꾸고 옛 까닭을 남겼다(교착 주석 네 파일, 명세의 "바뀜" 표시). 작업 규약 4를 어겨 리뷰가 잡았다. `decision-word-residue-after-fix`에 39회차를 더했다.
- 승인. 리뷰를 반영하며 쓴 업그레이드 원고의 문장이 틀렸다(PR 직전 `bug-perf-review`의 Minor). 이미 있는 지침을 어겨 리뷰가 잡았다. `review-fix-sentence-wrong-after-rule`에 66회차를 더했다.
- 승인. 시험을 지우면서 단언 하나를 잃었다. 열린 항목이 처방한 사건이다. `edited-test-drops-assertion`에 2회차를 더했다.
- 승인. 메서드를 지우면서 그 메서드를 부르는 옛 프로브가 깨진 것을 CodeRabbit이 냈다. 열린 항목이 처방한 사건이다. `probe-caller-breaks-on-signature-change`에 2회차를 더했다.
- 기각. 구현하며 업그레이드 원고와 `reindex.py` 독스트링에 코드보다 넓은 문장을 썼다. `code-review`의 주장 검증이 잡도록 둔 것을 잡았다.
- 기각. 커밋의 전체 pytest가 2293초였다. 실수가 아니고 처방할 사건이 없다.
- 기각. 백그라운드 커밋이 검사 중일 때 Stop 훅이 커밋하라고 알렸다. 그 글을 `tools/`와 `.claude/settings.json`에서 찾지 못해 이 저장소의 훅으로 보지 않는다.

## 다음

- 다음 작업은 병합 뒤 next-session의 결정표로 정한다.
- PR 356에서 보류한 것이 그대로다. `.scratch/qdrant-search/probes/find_candidates_mutations.toml`의 "Qdrant에 묻는 동안 데이터베이스 연결을 쥔다" 변이는 적용하면 `IndentationError`다(이 세션에서 메모리에 적용해 다시 확인했다). `mutate.py --check`는 이것을 잡지 못한다. `CopyMissing`과 `eval_run.py` 독스트링의 줄 바꿈도 남았다.
- 지운 `VectorIndex` 메서드를 부르는 옛 측정 프로브는 고치지 않았다(PR 363의 CodeRabbit 지적을 보류). 다시 돌릴 일이 생기면 그때 고친다.
- 조각의 버전 행을 미리 잡는 차례를 지키는 겹침 시험이 비어 있다. 맡은 티켓은 없고 `.scratch/qdrant-search/plan.md`에 적었다.
- 원격 브랜치 남음: `feature/14-switch-waits-for-copy`, `feature/18-switch-search-to-qdrant` (git 프록시가 삭제 푸시를 HTTP 403으로 거부했다).
- 중재 세션이 2026-12-31에 전한 말: 첫 정식 릴리스 0.1.0의 `release-0-1` 명세는 사용자의 PC 세션이 브랜치 `docs/release-0-1-spec`에서 쓰고 있고 아직 병합되지 않았다. 다음 작업을 고를 때 그 명세를 열지 말고, 이어지는 티켓 나누기도 그 명세가 병합되기 전에는 시작하지 않는다. 이 말은 다음 지시문이나 인계에도 그대로 옮긴다. (이 세션에서 덧붙임: 그 명세는 그 뒤 `dev`에 병합됐다. PR 357, 커밋 `3cad4e25`.)
