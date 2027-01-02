# ticket-status-set-after-coding: 티켓을 `in-progress`로 바꾸는 것이 첫 편집이어야 하는데, 시험과 파서를 먼저 고친 뒤에 바꿨다

**상태:** 열림
**어디로:** `tools/`의 PreToolUse 훅(브랜치 이름이 가리키는 티켓이 `ready-for-agent`인 채 `src/`나 `tests/`를 고치면 알린다. 규칙의 원천은 `.claude/skills/implement/SKILL.md`)
**승인:** 자체 승인 2026-12-28, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-27-2208-core-22-docx-ruby-alternate-content.md, ADR 불필요, 2026-12-30, 일지 2026-12-30-1249-eval-19-drop-and-failure-attention-api.md(2회차: eval-screen 19에서 구현과 시험을 마친 뒤에야 티켓 상태를 `in-progress`로 바꿨다)
