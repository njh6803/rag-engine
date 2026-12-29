# triage-hold-without-repro: 리뷰 지적을 지금 부르는 곳이 없다는 이유로 재현 없이 보류했다가 PR 봇이 같은 자리를 Critical로 다시 냈다

**상태:** 만료 2026-12-30
**어디로:** `.claude/agents/coderabbit-review.md`와 `.claude/agents/bug-perf-review.md`의 트리아지 기준에 한 줄(지적을 지금 부르는 곳이 없다거나 뒤 티켓이 받는다는 이유로 보류하려면, 그 몫을 정한 표준이나 계약을 들거나 지적이 든 경우를 한 번 재현한다. 둘 다 못 하면 고친다). `.claude/skills/code-review/SKILL.md` 6단계 2에 같은 뜻의 문장이 이미 있어서(근거를 들 수 없으면 고친다) 새 문장이 아니라 그 문장을 두 에이전트의 트리아지 기준에도 옮기는 일이다. 검사로는 두지 않는다. 보류의 이유가 근거인지는 글의 뜻을 읽어야 가려서 기계로 가를 규칙이 없다
**승인:** 자체 승인 2026-12-15, `triage-write-path-without-repro`의 3회차(찾기에 걸린 항목은 만료한 `triage-write-path-without-repro`와 `triage-dismissed-crossing`이 1회차, 열린 `triage-handoff-skips-finding-case`가 2회차이고 가장 큰 2에 하나를 더했다. 처방이 달라 열린 항목에 더하지 않고 새로 썼다. 더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-14-2146-diag-bundle-reach-port.md, ADR 불필요

diag-bundle 03(닿아 보는 포트)의 PR 직전 리뷰(CodeRabbit CLI)가 점검이 요청한 주소의 질의 값이 httpx의 INFO 로그에 실린다고 짚었다. 이 세션은 지금 이 부품을 부르는 점검이 없고 질의에 비밀을 두는 설치가 없으니 점검을 짓는 뒤 티켓이 받는다며 Minor로 낮춰 남겼다. 시험으로 재 보지도, 그 몫을 정한 표준이나 계약을 대지도 않았다. PR 봇 CodeRabbit의 첫 회차가 같은 자리를 Critical로 다시 냈고, 그제야 재 보니 제품의 로그 수준이 INFO라 기본 설정에서 로그 줄이 남았다. 시험을 빨강으로 만든 뒤 어댑터에 막을 달아 고쳤다.

닫거나 넘긴 지적을 PR 봇이 다시 낸 꼴은 `triage-dismissed-crossing`(두 일의 차례), `triage-write-path-without-repro`(파일을 옮겨 쓰는 경로의 재현), `triage-handoff-skips-finding-case`(문서의 닫힌 문장)와 같고, 이번은 로그에 비밀이 남는 경로다. 열린 `triage-handoff-skips-finding-case`와는 서로 가리킨다. 반영할 때 둘을 함께 본다.
