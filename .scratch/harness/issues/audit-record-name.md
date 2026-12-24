# audit-record-name: 헌법 원칙 V와 리뷰 지시문 둘의 '변경 기록'을 '감사 기록'으로 바꾼다

**What to build:** change-log 기능의 설계 인터뷰(2026-12-24)에서 사용자가 이 기능이 남기는 기록의 이름을 '관리 변경 기록'에서 '감사 기록'으로 바꿨다(ADR 0045 "이름", 일지 `docs/journal/2026-12-24-1100-change-log-design.md`). 그 이름을 쓰는 살아 있는 문서 가운데 셋은 설계 PR이 티켓 없이 고칠 수 있는 파일이 아니라서(`tools/check_ticket.py`가 `docs/<slug>` 브랜치에 면제하는 모양 밖이다) 이 티켓이 그 셋을 든다. 설계 PR과 같은 PR에 싣는다. 이름이 반쯤 바뀐 채 남으면 리뷰 지시문이 없는 이름으로 원칙 V를 검사하게 되기 때문이다.

**새 이름.** 사용자가 선택 화면에서 "'감사 기록'으로 바꾼다"를 골랐다. 고른 선택지의 설명과 고칠 곳의 목록을 확인받은 원문은 위 일지의 "물은 것과 답"과 "합의 요약"에 있다.

| 옛 이름 | 새 이름 |
|---|---|
| 변경 기록, 관리 변경 기록 | 감사 기록 |

**고치는 곳.**
- `docs/constitution/principles.md` 원칙 V: "…원본 문서의 내용을 로그, 진단 묶음, 변경 기록에 남기지 않는다."의 '변경 기록'을 '감사 기록'으로 바꾼다. 규칙은 그대로이고 가리키는 것의 이름만 바뀌는 문구 수정이라 헌법 버전을 3.0.1에서 3.0.2로 올린다(`docs/constitution/README.md`의 Version 줄과 Last Amended. 까닭은 ADR 0045 "헌법 원칙 V의 낱말을 고친다"에 있다).
- `.claude/agents/coderabbit-review.md`: 원칙 V를 옮겨 적은 줄의 "로그·진단 묶음·변경 기록"을 "로그·진단 묶음·감사 기록"으로 바꾼다.
- `.claude/agents/spec-reviewer.md`: 같은 줄의 같은 말을 바꾼다.

**이번에 바꾸지 않는 것.**
- ADR 본문. 옛 이름을 쓴 ADR 0004, 0014, 0025, 0033, 0035, 0036, 0038, 0039, 0042의 문장은 그대로 두고 설계 PR이 `(바뀜: ADR 0045)`만 단다(`.claude/rules/adr.md`).
- `.scratch/kickoff-input.md`의 세 줄(171행의 '변경 기록', 198행과 239행의 '관리 변경 기록'). 킥오프 때 사용자가 넘긴 입력의 기록이다.
- `.scratch/backup-upgrade/design/screens-prompt.md`의 "Railway의 변경 기록". 다른 제품의 릴리스 소식을 가리키는 다른 뜻의 말이다.
- 일지, 대기열 항목, 닫은 티켓. 그때의 기록이다.
- 기능의 폴더 이름 `change-log`와 그 이름을 기능의 표지로 쓰는 곳(`.scratch/transform-step/plan.md`, `.scratch/core/spec.md`, `.scratch/doc-freshness/plan.md`). 사용자가 "폴더 이름은 그대로 둔다"를 골랐다.
- 용어집 `_Avoid_` 줄의 옛 이름. 옛 이름을 적는 자리다.

**대기열:** 없음

**Status:** done

- [x] 원칙 V의 문장이 '감사 기록'을 쓰고, 헌법 버전이 3.0.2이며 `docs/constitution/README.md`의 Version 줄과 Last Amended가 맞는다
- [x] 리뷰 지시문 둘이 원칙 V를 옮긴 줄에서 '감사 기록'을 쓴다
- [x] 저장소 루트에서 `git grep --untracked -n -F '변경 기록' -- . ':!docs/journal' ':!.scratch/retro-queue'`를 쳤고, 남은 자리가 모두 위 "이번에 바꾸지 않는 것"이거나 옛 이름을 설명하는 자리(ADR 0045, 이 티켓, 기능 계획의 이름을 바꿨다는 문장)다. 명령의 결과는 일지에 있다
- [x] `uv run ruff check .`, `uv run ruff format --check .`, `uv run python tools/check_instructions.py`, `uv run python tools/plan_table.py --check`, ADR 포인터 검사(`tools/check_adr_pointers.py`)가 초록이다
- [x] 셀프 리뷰(`/code-review`)의 Critical·Major를 고쳤고 결과가 일지에 있다

## Comments

- 2026-12-24, 헌법 문구 승인. 사용자가 합의 요약 뒤의 선택 화면에서 고칠 곳의 목록(헌법 원칙 V의 낱말과 버전 3.0.2 포함)에 "목록대로 고친다 (Recommended)"를 골랐다.
- 2026-12-24, 같은 PR에 싣는 까닭. 설계 PR의 브랜치는 `docs/change-log-design`이고 그 브랜치가 티켓 없이 고칠 수 있는 파일은 일지, ADR, 용어집, PRD, 기능 계획, 명세, 티켓 같은 모양뿐이다. 헌법 원칙 파일과 `.claude/agents/`는 그 밖이라 이 티켓이 있어야 커밋 검사를 지난다.
