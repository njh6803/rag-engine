# handoff-receiver-unwritten-at-implement: 티켓 구현이 사용자의 결정을 다른 티켓의 일로 넘기면서 받는 티켓의 수용 기준과 Blocked by에 적지 않아 셀프 리뷰가 잡았다

**상태:** 열림
**어디로:** `.claude/skills/implement/SKILL.md`(구현이 낳은 결과나 사용자의 답이 다른 티켓의 일을 바꾸면, 받는 티켓의 수용 기준에 그 일을 적고 그 티켓의 Blocked by에 지금 티켓을 더하는 단계를 같은 PR에 싣는다. 검사로 옮길 길이 있는지는 chore가 먼저 본다. `tools/check_ticket.py`가 티켓 본문의 "N이 한다" 꼴을 읽을 수 있는지가 첫 물음이다)
**승인:** 자체 승인 2026-12-02, `out-of-scope-receiver-unwritten`의 5회차(만료한 그 항목이 4회차까지 센 "넘길 것을 받는 쪽에 적지 않았다"의 같은 꼴이다. 이미 있는 지침 `code-review` 6단계 4의 "받는 쪽에 적는다"를 어겨 리뷰가 잡은 사건이라 회차를 센다. 더하는 것이고 5회차라 반영 기준에 닿지만 이 PR은 관리자 화면 구현이라 스킬을 고치는 일은 chore로 묶는다), 일지 2026-12-02-1426-admin-document-list-and-upload.md, 2026-12-24-1707-eval-screen-tickets.md(6회차: 티켓을 쓰는 단계에서 났다. 티켓 열하나가 기록 대상에 넣는 일을 change-log에 넘기면서 그 기능의 계획에는 적지 않아 셀프 리뷰 표준 축이 Major로 냈다. 받는 쪽에 적으라는 `.claude/skills/to-tickets/SKILL.md`의 문장이 있는 채로 났다. 반영할 때 구현 스킬만이 아니라 이 단계에도 닿는 길을 본다), 2026-12-28-0735-change-log-tickets.md(7회차), 2026-12-28-2028-api-port-and-reader-token-tickets.md(8회차: 티켓 단계의 셋째다. eval-screen과 qdrant-search에 넘긴 일을 두 계획에 적지 않아 셀프 리뷰 표준 축이, change-log의 티켓 01이 기댈 상수를 그 티켓에 적지 않아 명세 축이 냈다), 2026-12-28-1130-query-server-tickets.md(9회차: 8은 열린 PR 293이 먼저 적었다. 티켓 단계의 넷째다), 2026-12-28-2053-hwp-binary-tickets.md(10회차), ADR 불필요 6회차 2026-12-29, 일지 2026-12-29-1902-eval-11-store-and-erase-result-texts.md

admin 15 구현 세션이다. 느린 올리기 프로브가 300초 한도에서 끊김을 보여 사용자가 "관리자 페이지 이미지에서 Node 한도를 푼다"를 골랐다. 티켓 15의 Comments와 일지는 "이미지(21)의 몫"이라고만 적었고, 티켓 21의 수용 기준에도 Blocked by에도, 명세의 "큰 파일 올리기" 절(그 절이 "측정 뒤 사용자에게 다시 여쭌다"를 미래형으로 두었다)에도 적지 않았다. 21이 15보다 먼저 시작하면 결정이 떨어지는 꼴이었다. 셀프 리뷰 명세 축이 Major로 잡았고 반영에서 21에 수용 기준과 Blocked by를 더하고 명세 절에 결과를 달았다.

앞 회차는 모두 설계와 명세 단계에서 났다. 이번은 구현 단계에서, 코드가 아니라 "다른 티켓이 해야 할 일"이 결과로 나온 때 난 첫 사건이다. 처방이 to-spec의 Out of Scope 단계에 있던 앞 항목은 이 단계에 닿지 않아, 구현 지침 쪽에 새 항목으로 둔다.

같은 일을 명세 단계에서 다루는 항목은 `spec-handoff-receiver-unwritten-after-guideline`이다(2026-12-28).
