# glossary-last-area-version-names: 색인 판 계열과 남은 홀로 쓰인 판을 버전으로 바꾼다 · 2026-12-21

2026-11-21에 옛 기준(`2c6f2c09`)에서 스테이지만 하고 PR 없이 남은 용어집 마지막 영역의 이름 바꾸기를 최신 `origin/dev`(`52b76f21`)에서 다시 한 세션의 기록이다(Sonnet 5.5). 티켓은 `.scratch/harness/issues/glossary-last-area-version-names.md`, 브랜치는 `chore/glossary-last-area-version-names`다. 옛 스테이지본(옛 워크트리 `glossary-release-number-names`)은 읽기만 했고 고치지 않았다.

## 한 것

- 옛 스테이지본의 diff에서 줄 단위 치환표(598쌍)를 뽑아 `dev`의 같은 줄에 먼저 입혔다(487줄, 109개 파일). 다르게 쓰인 줄과 새로 들어온 곳은 색인 판 계열을 정규식으로, 홀로 쓰인 판을 뜻으로 가려 바꿨다. 스크립트는 스크래치패드에만 두었고 저장소에는 넣지 않았다.
- `dev`에 새로 들어와 스테이지본에 없던 곳: 웹 관리자 화면의 주석과 시험 이름(`web/`), `openapi.json`과 그 API 코드(서버에서 다시 내보내고 `pnpm -C web run generate:api-client`로 다시 만들었다), 업그레이드 노트 원고 열 개, `ui-design` 스킬, `docs/agents/issue-tracker.md`, `ci.yml`의 Playwright 주석.
- 뜻을 가려 "버전" 말고 적은 것: 제품 릴리스는 "릴리스"(업그레이드 노트의 "이 판부터" 따위, `deploy/standalone/README.md`의 "지금 판에는"), 데이터베이스의 alembic 번호는 업그레이드 노트에서 "마이그레이션 번호", 코드 주석에서 "스키마 버전"이나 "alembic 버전", 플랫폼별 구현을 뜻한 "읽는 판(리눅스)"은 "구현", 기본 지식베이스의 색인은 "기본 색인 버전".
- 시험 이름 179개(함수 이름)가 바뀌었다. 이름을 맞대는 변이 표 일곱 개(`.scratch/core/probes/reindex_mutations.toml`, `.scratch/search-eval/probes/eval_{index,judge,records,run}_mutations.toml`, `.scratch/source-sync/probes/{cleanup,restore_source}_mutations.toml`)의 `tests = [...]`와 `expect_output`을 같이 맞췄다. 줄 길이 때문에 시험 이름 다섯은 손으로 줄였다.
- `GLOSSARY.md`: 색인 판 계열 항목 다섯, 재색인·재색인(문서)·복구·맞추기 작업·"물러난 버전 정리"·색인 상태·릴리스의 풀이를 바꾸고 "버전 전환" 항목을 새로 세웠다. 버전 항목에 이미지·도구·라이브러리의 번호와 API "버전" 칸 예외를 넣었다. 옛 이름은 `_Avoid_`에 "옛 이름. 2026-12-21에 바꿨다"로 남겼다.
- 헌법 `docs/constitution/operations.md` 38행과 80행의 "색인 판"을 "색인 버전"으로 바꾸고 헌법 버전을 3.0.0에서 3.0.1(patch)로 올렸다. 사용자가 선택 화면에서 "바꾸고 3.0.1로 올린다 (Recommended)"를 골랐다(2026-11-21의 승인은 38행 한 곳이었고 그 사이 80행에도 같은 말이 생겨 다시 물었다). ADR 0016과 0008의 이력에 까닭을 적었다.
- 대기열 `glossary-plain-names-left`에 한 문단을 더했고, `.scratch/plan.md`는 `tools/plan_table.py`로 다시 만들었다.

## 바꾸지 않은 것

티켓의 "이번에 바꾸지 않는 것"과 같다. 파다(掘)의 활용 일곱 줄, agent-os ADR 0056 결정 이름 인용(`release.yml`, `operations.md`), 명세 제목 인용 둘, 마이그레이션 파일 0001~0009의 독스트링과 주석(`tools/check_notes.py`의 (가) 판정), 용어집 `_Avoid_`의 옛 이름, 판례·개정 3판·`겹친 판 모양` 같은 다른 뜻의 낱말, 그리고 `.scratch/<기능>/`의 명세·티켓·계획·`design/`(열린 기능 포함. 셀프 리뷰 표준 축이 열린 group-kb 티켓과 core 명세의 옛 이름을 짚었고, 설계의 기록이라 새 이름으로 읽기로 해 티켓과 대기열 문단에 적었다).

## 훑은 것

UTF-8로 `git ls-files`를 읽고 정규식 `(?<![가-힣])판(?![정단별매례])`(앞이 한글이 아닌 판)와 색인 판 계열 정규식으로 `docs/adr`, `docs/journal`, `.scratch`, `evals`, 마이그레이션 파일, 용어집을 뺀 추적 파일을 찍었다. 바꾼 뒤 남은 것은 위 "바꾸지 않은 것"의 위치뿐이었다(파다 일곱 줄, ADR 0056 인용 `release.yml` 473행과 `operations.md` 31·66·75·82행, 명세 제목 인용 둘, `AdminNav.tsx`의 `겹친 판 모양`, 마크다운 시험 데이터의 `판례`·`개정 3판`). 변이 표는 `tools/mutate.py --check`로 78개를 돌려 원문이 한 번씩 있음을 봤다.

## 검증

- 손으로 친 정적 검사: `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`(0 errors), `uv run lint-imports`, `uv run python tools/check_type_escapes.py`, `uv run python tools/check_instructions.py`, `uv run python tools/plan_table.py --check`, `uv run python tools/sibling_overlap.py`(번호 겹침 없음), `pnpm -C web` 의 `check:api-client`·`lint`·`format`·`typecheck`·`check:tsconfig`가 통과했다.
- 전체 pytest와 `pnpm -C web verify`의 단위 시험은 중재 세션의 슬롯을 받아 돌린다(결과는 아래 "커밋"에 이어 쓴다).

## 셀프 리뷰

`code-review` 스킬로 base `52b76f21`에서 수정 238개 파일, 미추적 1개(티켓), 커밋 0개를 두 축으로 봤다. 표준 축은 sonnet·high, 명세 축은 본 세션의 모델이다. Critical은 없었고 Major가 하나 나왔다.

**고친 것.**
- 표준 축 Major. `tests/support/pipeline.py` 246행이 줄 길이 102(>100)로 `ruff check`가 빨갰다(내가 그 줄을 고친 뒤 ruff를 다시 돌리지 않았다). 독스트링을 다시 감아 고쳤다.
- 표준 축 Minor. 용어집 `_Avoid_`의 날짜 "2026-11-21"은 커밋된 적 없는 스테이지본의 날짜라 이 PR을 내는 날 2026-12-21로 바꿨다(티켓에도 적었다). 용어집 버전 항목은 풀이가 일곱 문장이라 이미지·도구 번호를 첫 문장에 합치고 API "버전" 칸 예외를 릴리스 문장의 괄호로 옮겨 줄였다.
- 표준 축 Minor. 업그레이드 노트의 "데이터베이스 스키마 버전"은 용어집에서 색인 형식의 정수를 가리키는 "스키마 버전"과 겹쳐 "데이터베이스 마이그레이션 번호"로 바꿨다.
- 명세 축 (a). 용어집 항목 이름 "물러난 버전 정리"의 옛 이름이 `_Avoid_`에 없어 더했다.
- 명세 축 (c). `deploy/standalone/README.md` 429행의 "지금 버전에는"은 제품의 릴리스를 뜻해 "릴리스"로 고쳤다. 티켓의 "시험 이름 셋은 손으로 줄였다"는 다섯으로 고쳤다. ADR 0016 새 이력의 "operations.md의 두 곳만 바뀌었다"는 README의 버전 줄도 바뀐 사실을 적도록 고쳤다.
- 명세 축 Nit. `admin_knowledge_base_models.py`의 "새로 만든 만드는 중인 색인 버전의 ID"는 "새로 만든 색인 버전(만드는 중이다)의 ID"로 고치고 `openapi.json`과 API 코드를 다시 만들었다.

**남긴 것과 이유.**
- 열린 기능(group-kb 티켓 09·10·11·14, core 명세, admin·backup-upgrade·diag-bundle 명세)과 디자인 README의 "디자인 시스템 판" 칸 이름. 설계의 기록이라 고치지 않고 새 이름으로 읽는다. 형제 워크트리 `group-kb-09-remove-group`이 같은 티켓 폴더를 고치는 중이라 병합 충돌을 피하는 까닭도 있다. 티켓의 "바꾸지 않는 것"과 대기열 문단에 적었다.
- 표준 축 Nit. `compose.eval.yml`과 `deploy/standalone/compose.yaml`의 "CPU 버전"(원래 "CPU 판")은 `CPU 이미지`가 낫다는 Nit이라 이번에 더 바꾸지 않고 대기열에 적었다. 시험 이름 `…전환_검사를_부른다`가 `…전환을_검사한다`로 바뀐 것은 옛 스테이지본의 선택이며 줄 길이 때문이었다.

**PR 직전 리뷰에 밀 주장(이 반영으로 새로 쓴 문장).**
- 용어집 "버전" 항목: 이미지·도구·라이브러리의 번호도 이 말로 부르고, API 문서와 서버 정보의 "버전" 칸에는 릴리스의 번호가 적힌다.
- 티켓: 시험 이름 다섯을 손으로 줄였다. 열린 기능의 명세·티켓·계획·`design/`은 설계의 기록이라 고치지 않는다.
- ADR 0016 새 이력: 헌법 문서에서 본문이 바뀐 곳은 `operations.md`의 두 곳뿐이다.

**다시 돌린 명령.** `ruff check`, `ruff format --check`, `export_openapi.py`와 `check:api-client`가 반영 뒤 통과했다. 나머지는 슬롯에서 도는 전체 검사와 pre-commit이 갈음한다.
