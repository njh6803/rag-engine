# glossary-last-area-version-names: 색인 판 계열과 남은 홀로 쓰인 판을 버전으로 바꾸고 용어집을 마무리한다

**What to build:** 사용자가 2026-11-18에 용어집의 이름을 agent-os에서 고른 이름과 맞추라는 지시문을 냈고(원문 `.scratch/glossary-names-input.md` 5-2 차례 5), 그 일은 영역별 PR로 한다. 앞 영역은 헌법 버전(PR 74), 계약에 붙이는 번호(PR 78), 리뷰 봇 지시문(PR 79), 릴리스 번호(PR 87), 하네스에 홀로 쓰인 판(PR 90), 리뷰 워크플로 주석 두 줄(PR 91)로 병합되었다. 이 티켓은 마지막 영역이다. 색인 자체를 세는 말(색인 판 계열)과 `src/`, `tests/`, `web/`, 검색 평가 도구, `README.md`, `GLOSSARY.md`, `operations.md`, PR 서식, 업그레이드 노트 원고에 남은 홀로 쓰인 판을 바꾸고 용어집의 버전 항목을 마무리한다.

**왜 다시 하나.** 2026-11-21에 옛 기준(`2c6f2c09`)에서 같은 일을 127개 파일로 스테이지했으나 커밋도 PR도 하지 못했다(브랜치 `chore/glossary-last-area-pan-names`, 티켓 `glossary-last-area-pan-names`). 그 사이 `dev`가 바뀌어(스테이지된 파일 중 62개를 `dev`도 바꿨고, 헌법 버전이 3.0.0이 되었으며, 웹 관리자 화면과 `openapi.json`, 업그레이드 노트 원고 열, `ui-design` 스킬이 새로 들어왔다) 그대로 가져오지 않고, 같은 규칙을 현재 `dev`에 다시 적용했다. 옛 스테이지본의 줄 단위 치환은 `dev`의 같은 줄에 먼저 입히는 기준표로 썼다.

**새 이름.** 사용자가 색인 판 계열은 "버전으로 바꾼다"를 골랐고(일지 `2026-11-19-0025-glossary-ask-remaining-names.md`), 건설 중인 판의 새 이름은 "만드는 중인 버전"으로 골랐다(2026-11-21).

| 옛 이름 | 새 이름 |
|---|---|
| 색인 판 | 색인 버전 |
| 현재 판 | 현재 버전 |
| 건설 중인 판 | 만드는 중인 버전 |
| 물러난 판 | 물러난 버전 |
| 살아 있는 판 | 살아 있는 버전 |
| 판 전환 | 버전 전환 |
| 스키마 판 | 스키마 버전 |
| 토크나이저 판 | 토크나이저 버전 |

**고치는 곳.** 앞뒤가 한글이 아니고 뒤에 정·단·별·매·례가 오지 않는 판을 뜻을 가려 바꾼다. 기본은 "버전"이고, 제품의 릴리스를 뜻하면 "릴리스", 같은 낱말이 색인 버전과 섞이면 "스키마 버전"이나 "기본 색인 버전"처럼 앞말을 붙인다.
- `src/` 81개 파일의 주석, 독스트링, 사람에게 보이는 문구(API 문서의 칸 설명 포함). 시험과 함께 바꾼 문구가 있다.
- `openapi.json`과 `web/packages/api-client/src/generated/openapi.ts`는 서버에서 다시 내보내고 만들었다(`tools/export_openapi.py`, `pnpm -C web run generate:api-client`).
- `tests/`의 시험 이름과 주석. 시험 이름을 맞대는 변이 표(`.scratch/core/probes/reindex_mutations.toml`, `.scratch/search-eval/probes/eval_{index,judge,records,run}_mutations.toml`, `.scratch/source-sync/probes/{cleanup,restore_source}_mutations.toml`)의 `tests = [...]`와 `expect_output`을 같이 맞췄다. `name` 라벨은 기록이라 두었다.
- `web/`의 주석과 시험 이름. 화면에 보이는 문구는 바뀌지 않았다(이미 "색인 버전"이었다).
- 검색 평가 도구와 설정(`tools/search_eval.py`, `compose.eval.yml`), `tools/extract_asks.py`, `README.md`, `.github/PULL_REQUEST_TEMPLATE.md`, `.github/workflows/ci.yml`의 Playwright 주석, `.claude/skills/code-review/SKILL.md`와 `.claude/skills/ui-design/SKILL.md`, `docs/agents/issue-tracker.md`, `.scratch/plan-head.md`.
- `docs/release-notes/upgrade/` 열 개 원고. "이 판부터"는 "이 릴리스부터", "데이터베이스 판을 0007로"는 "데이터베이스 마이그레이션 번호를 0007로", "이전 판으로 되돌리면"은 "이전 릴리스로 되돌리면"으로 바꿨다(조사는 받침에 맞췄다. "스키마 버전"은 색인 형식의 정수라서 마이그레이션 번호에는 쓰지 않았다).
- `GLOSSARY.md`: 색인 판 계열 항목 다섯과 재색인·재색인(문서)·복구·맞추기 작업·색인 상태·릴리스의 풀이와 항목 이름 "물러난 버전 정리"(옛 이름 "물러난 판 정리")를 새 이름으로 바꾸고, "버전 전환"을 새 항목으로 세웠다. 버전 항목은 이미지·도구·라이브러리의 번호까지 넓히고 API 문서와 서버 정보의 "버전" 칸 예외를 적었다. 옛 이름은 `_Avoid_`에 "옛 이름. 2026-12-21에 바꿨다"로 남겼다(이름이 바뀐 날은 이 PR을 내는 날이다. 스테이지본의 2026-11-21은 커밋된 적이 없어 쓰지 않았다).
- `docs/constitution/operations.md` 38행과 80행(헌법 문구, 아래 `## Comments`의 승인). 규칙은 그대로이고 낱말만 바뀌는 문구 수정이라 헌법 버전은 3.0.0에서 3.0.1(patch)로 오른다. 올리는 까닭은 ADR 0016의 이력에 쌓고 `docs/constitution/README.md`의 `Version`을 맞춘다.
- ADR 0008의 이력에 새 이름을 알린다. 본문의 옛 이름은 새 이름으로 읽는다.
- 한글 두 칸 폭 때문에 길어진 주석과 독스트링은 `tools/rewrap_comments.py`와 `ruff format`으로 다시 감았고, 줄 길이 때문에 시험 이름 다섯은 손으로 줄였다.

**이번에 바꾸지 않는 것.**
- 기록. 일지, ADR 본문, `.scratch/<기능>/`의 명세·티켓·계획·프로브(시험 이름을 맞대는 변이 표 일곱은 위 "고치는 곳"대로 예외로 고쳤다)·`design/`(끝난 기능과 아직 열린 기능 모두. 명세와 티켓은 설계의 기록이라 상태가 `ready-for-agent`여도 고치지 않고 새 이름으로 읽는다. 열린 기능의 티켓은 그 기능을 구현하는 세션이 맞닥뜨릴 때 고친다), 병합된 티켓, 닫힌 항목, `.scratch/glossary-names-input.md`, `.scratch/kickoff-input.md`, `.scratch/core/design/`의 조사 글, 디자인 README 표의 칸 이름 "디자인 시스템 판"(`ui-design` 스킬은 새 표부터 "디자인 시스템 버전"으로 쓴다).
- 파다(掘)의 활용인 판 일곱 줄(`.claude/skills/open-session/SKILL.md`, `tests/tools/test_check_instructions.py` 두 줄, `tests/tools/test_hook_worktree_skill_overrides.py`, `tools/check_instructions.py`, `tools/hook_payloads.toml`, `tools/tidy_checkouts.py`).
- 남의 결정 이름 인용. `release.yml`과 `operations.md` 31·66·75행의 agent-os ADR 0056 결정 이름(`판마다 나오는 것`, `판 내기의 차례와 실패`), `operations.md` 82행의 옛 이름 설명.
- 명세 제목 인용 둘(`tests/conftest.py`, `tests/test_template_database.py`의 명세 절 이름 "테스트 데이터베이스와 이미지 판"). 끝난 기능의 명세 제목이라 기록이다.
- 마이그레이션 파일(`src/rag_engine/adapters/postgres/migrations/versions/` 아래 `.py`)의 독스트링과 주석. `tools/check_notes.py`의 (가) 판정이 마이그레이션 파일을 고치면 제목 접두에 느낌표와 업그레이드 원고를 요구하는데, 이 PR은 문구만 바꾸는 변경이라 느낌표를 붙이지 않는다. 그래서 0001부터 0009까지의 옛 낱말(첫 판, 색인 판, 현재 판 참조, "이 판")은 남기고 새 이름으로 읽는다.
- 용어집 `_Avoid_` 줄의 옛 이름. 옛 이름을 적는 자리다.
- 다른 뜻의 낱말: 판정·판단·판별·판매·판례, 마크다운 시험 데이터의 `개정 3판`, `AdminNav.tsx`의 `겹친 판 모양`, 낱말의 일부와 식별자, 설정 키, API의 칸 이름, 파일 이름.
- 끝난 기능의 산출물 사본(`report.md` 같은 평가 보고서)과 `evals/`의 문서 원문, `.scratch/core/probes/search-latency/compose.yml`의 `CPU 판`(프로브 기록).
- `deploy/standalone/compose.yaml`과 `compose.eval.yml`의 `CPU 버전`(`CPU 판`에서 낱말만 바꿨다). 이미지의 종류를 가리켜 `CPU 이미지`가 낫다는 Nit이라 이 PR이 더 바꾸지 않고 대기열에 둔다.

**대기열:** glossary-plain-names-left

**Status:** in-progress

- [ ] 위 고치는 곳의 파일에서 홀로 쓰인 판과 색인 판 계열이 뜻을 가려 바뀌었고, 파다의 활용과 남의 결정 이름과 명세 제목 인용은 남았다
- [ ] 헌법 버전이 3.0.1이고 `docs/constitution/README.md`, ADR 0016과 0008의 이력, `tools/sibling_overlap.py`의 출력이 맞는다
- [ ] 추적 파일에서 홀로 쓰인 판을 앞뒤 글자와 함께 다시 훑었고(UTF-8), 남은 자리가 모두 바꾸지 않는 것이다. 훑은 명령과 결과는 일지에 있다
- [ ] 바꾸기 전과 뒤에 시험 이름을 맞대는 곳(변이 표, 프로브, 문서)을 grep했고 옛 이름 잔존이 살아 있는 글에서 0이다
- [ ] `uv run pytest`, `ruff check`, `ruff format --check`, `pyright`, `lint-imports`, `tools/check_instructions.py`, `tools/check_type_escapes.py`, `tools/plan_table.py --check`, `pnpm -C web verify`가 초록이다
- [ ] 셀프 리뷰(`/code-review`)의 Critical·Major를 고쳤고 결과가 일지에 있다

## Comments

- 2026-12-21, 근거. 2026-11-21에 마지막 영역을 스테이지만 하고 PR 없이 남겼고, 2026-12-21의 `/tidy-checkouts` 조사가 `dev`에 옛 이름이 103줄(55파일) 남았다고 확인했다. 사용자가 새 세션에서 이어가기를 골랐다.
- 2026-12-21, 헌법 문구 승인. 2026-11-21에 사용자가 `operations.md` 38행의 "색인 판"을 "색인 버전"으로 바꾸고 헌법 버전을 1.5.7에서 1.5.8로 올리는 데 "바꾼다 (Recommended)"를 골랐다. 그 사이 헌법이 3.0.0이 되고 80행(업그레이드 견본 설명)에도 같은 말이 생겨, 2026-12-21에 선택 화면으로 다시 물었고 사용자가 `바꾸고 3.0.1로 올린다 (Recommended)`를 골랐다. 선택지의 요지: 38행과 80행 두 곳의 낱말만 바꾸는 문구 수정이라 patch로 올리고 까닭은 ADR 0016 이력에 적는다.
- 2026-12-21, 새 이름. 건설 중인 판의 새 이름은 "만드는 중인 버전"이다(2026-11-21에 사용자가 골랐다).
- 2026-12-21, 병합이 부딪힐 수 있는 곳. 나란히 도는 워크트리 `group-kb-09-remove-group`이 `src/rag_engine/adapters/postgres/catalog.py`, `vector_index.py`, `src/rag_engine/domain/ports.py`를 고치고 있다(`tools/sibling_overlap.py`가 알렸다). 나중에 병합하는 쪽이 글자 충돌을 푼다.
