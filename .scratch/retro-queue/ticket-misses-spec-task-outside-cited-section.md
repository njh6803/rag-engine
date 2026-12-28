# ticket-misses-spec-task-outside-cited-section: 티켓이 명세의 한 절만 가리켜, 다른 절에 흩어진 "설치 안내에 적는다"는 문장 넷이 어느 티켓에도 들지 않았다

**상태:** 열림
**어디로:** `.claude/skills/to-tickets/SKILL.md`(티켓을 다 쓴 뒤의 확인에 한 줄. 명세의 결정 항목마다 할 일을 시키는 문장을 찾아, 그 문장이 든 절의 이름이나 그 일이 티켓 하나에 있는지 대 본다. 기계로 볼 수 있는 몫은 대기열 `ticket-crosscheck-script-rewritten`의 도구가 받을지 함께 본다)
**승인:** 자체 승인 2026-12-28, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-28-2028-api-port-and-reader-token-tickets.md, 2026-12-28-2053-hwp-binary-tickets.md(2회차), ADR 불필요

티켓은 "명세 '설치 안내의 포트 글'대로"라고 가리켰는데, 안내에 적으라는 문장 가운데 넷은 설정의 모양, 적는 값, 겹칠 때, 범위를 다루는 다른 절에 있었다. 셀프 리뷰 명세 축이 냈다. 같은 단계에서 깨지는 시험을 놓치는 일은 `ticket-misses-tests-it-breaks`가, 넘긴 일을 놓치는 일은 `handoff-receiver-unwritten-at-implement`가 다룬다.
