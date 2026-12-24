# principle-v-operator-text-exception: 헌법 원칙 V에 운영자가 설정 글에 직접 적은 비밀 값의 예외를 더한다

**What to build:** change-log 기능의 설계(ADR 0045)는 감사 기록에 원천의 SQL 문과 변환 설정을 글자 그대로 적는다. 운영자가 그 글에 비밀번호나 토큰을 직접 적으면 그 값도 감사 기록에 남는데, 헌법 원칙 V는 연결 정보(비밀번호, 토큰)를 감사 기록에 남기지 않는다고 예외 없이 적었다. PR 255의 리뷰 봇 claude-review가 넷째 회차에서 이 어긋남을 Major로 짚었고, 사용자가 결정은 그대로 두고 원칙 V의 문장에 예외를 적는 쪽을 골랐다(ADR 0045 "헌법 원칙 V에 예외를 더한다", 일지 `docs/journal/2026-12-24-1100-change-log-design.md`의 호출 11과 호출 12). 원칙 파일은 설계 PR이 티켓 없이 고칠 수 있는 파일이 아니라서(`tools/check_ticket.py`가 `docs/<slug>` 브랜치에 면제하는 모양 밖이다) 이 티켓이 그 수정을 든다. 설계 PR과 같은 PR에 싣는다. 결정과 헌법이 어긋난 채 병합되지 않게 하려는 것이다.

**더하는 문장.** 원칙 V의 "…원본 문서의 내용을 로그, 진단 묶음, 감사 기록에 남기지 않는다." 뒤, "검색은 지연 시간만 남긴다(ADR 0004)." 앞에 아래 두 문장을 더한다. 사용자가 선택 화면에서 이 문장을 승인했다(아래 `## Comments`).

> 다만 운영자가 SQL 문이나 변환 설정처럼 자유롭게 적는 설정 글에 직접 적어 넣은 비밀번호나 토큰은 서버가 가려내지 못해 감사 기록에 적은 그대로 남는다. 그런 글을 적는 화면은 비밀번호나 토큰을 적지 말라고 알린다(ADR 0045).

**고치는 곳.**
- `docs/constitution/principles.md` 원칙 V: 위 두 문장을 더한다.
- `docs/constitution/README.md`: Version 줄을 4.0.0으로 올린다. 원칙을 바꾸는 개정이라 첫 자리가 오른다(`docs/constitution/principles.md` 거버넌스의 "원칙 변경은 major"). 같은 PR의 티켓 `audit-record-name`이 낱말만 고치며 3.0.2로 올려 두었던 값이다.

**이번에 바꾸지 않는 것.**
- 원칙 V를 줄여 옮긴 리뷰 지시문 셋(`.coderabbit.yaml`, `.claude/agents/coderabbit-review.md`, `.claude/agents/spec-reviewer.md`). 예외를 적으면 리뷰의 기준이 좁아진다. 리뷰가 같은 자리를 다시 짚으면 원칙 V의 문장과 ADR 0045를 근거로 답한다.
- `.scratch/admin/spec.md` 457행. 원칙 V를 옮겨 적었지만 서버가 비밀로 받는 값(비밀번호, 쿠키의 값, 비밀번호 링크의 토큰, 서명 키)을 말하는 줄이라 이 예외와 닿지 않는다.
- 화면의 안내. SQL 문을 적는 화면은 db-source와 change-log 가운데, 변환 설정을 적는 화면은 transform-step과 change-log 가운데 나중에 지어지는 쪽의 티켓이 넣는다(세 기능의 기능 계획에 적었다). 문구는 change-log의 명세가 정한다.

**대기열:** 없음

**Status:** done

- [x] 원칙 V에 위 두 문장이 글자 그대로 있고, 헌법 버전이 4.0.0이며 `docs/constitution/README.md`의 Version 줄과 Last Amended가 맞는다
- [x] ADR 0045의 "헌법 원칙 V에 예외를 더한다"가 고치는 까닭, 예외의 범위, 버전을 적고, 기능 계획 셋(`.scratch/change-log/plan.md`, `.scratch/db-source/plan.md`, `.scratch/transform-step/plan.md`)이 화면의 안내를 적는다
- [x] `uv run python tools/sibling_overlap.py`가 번호 겹침 없이 끝난다(2026-12-24에 형제가 쓴 가장 높은 헌법 버전은 PR 256의 3.0.3이었다)
- [x] `uv run python tools/check_instructions.py`, `uv run python tools/plan_table.py --check`, ADR 포인터 검사(`tools/check_adr_pointers.py`)가 초록이다

## Comments

- 2026-12-24, 헌법 개정 승인. 사용자가 선택 화면에서 "헌법 원칙 V의 문장에 예외를 적는다"를 골랐고(일지의 호출 11), 이어서 더할 문장을 "SQL 문과 변환 설정을 함께 든 문장 (Recommended)"으로 승인했다(일지의 호출 12). 질문과 고른 선택지의 설명 원문은 일지에 있다.
- 2026-12-24, 같은 PR에 싣는 까닭. 원칙 파일은 `docs/change-log-design` 브랜치가 티켓 없이 고칠 수 있는 파일이 아니다. 헌법 색인(`docs/constitution/README.md`)은 면제 모양에 들지만 원칙 파일과 함께 바뀌어야 버전이 맞는다.
