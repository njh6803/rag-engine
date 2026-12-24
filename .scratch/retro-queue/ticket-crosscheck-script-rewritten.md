# ticket-crosscheck-script-rewritten: 티켓을 쓴 세션마다 티켓과 명세를 맞대는 임시 스크립트를 새로 짠다

**상태:** 열림
**어디로:** `tools/check_ticket_set.py`(새 도구. 기능 폴더 하나를 받아 막는 티켓의 번호와 제목, 막는 관계의 닫힘, 티켓이 인용한 경로와 절 이름, 명세의 스토리와 오퍼레이션이 티켓에 하나씩 들었는지를 본다. `.claude/skills/to-tickets/SKILL.md`가 티켓을 다 쓴 뒤 치게 한다)
**승인:** 자체 승인 2026-12-24, 2회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-23-2035-doc-freshness-tickets.md(1회차. 그 회고는 반복된 기록이 없다며 기각했다), 2026-12-24-1707-eval-screen-tickets.md, ADR 불필요

두 세션이 스크래치에 같은 일을 하는 스크립트를 따로 썼다. 이 도구가 보지 못하는 것이 있다. 번호 없이 풀어 쓴 화면과 부품의 의존은 대기열 parallel-tickets-share-unowned-piece가 다룬다.
