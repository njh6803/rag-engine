# triage-handoff-skips-finding-case: PR 직전 리뷰의 지적을 명세에 넘기며 지적이 든 경우를 같은 ADR의 닫힌 문장에 대 보지 않아 PR 봇이 그 경우를 반례로 다시 냈다

**상태:** 열림
**어디로:** `.claude/skills/code-review/SKILL.md` 6단계 2와 4에 한 줄(지적을 닫거나 다른 자리에 넘기기 전에 지적이 든 경우를 그 문서가 적은 대로 한 번 밟고, 그 경우가 같은 문서의 닫힌 문장을 거짓으로 만드는지 본다), `.claude/agents/coderabbit-review.md`와 `.claude/agents/bug-perf-review.md`의 트리아지 기준에도 같은 줄(만료한 항목 triage-dismissed-crossing의 처방을 잇는다. 검사로는 두지 않는다. 지적이 든 경우와 문서의 문장을 견주려면 글의 뜻을 읽어야 해서 기계로 가를 규칙이 없다)
**승인:** 자체 승인 2026-12-13, `triage-dismissed-crossing`의 2회차(찾기에 걸린 만료한 두 항목 `triage-dismissed-crossing`과 `triage-write-path-without-repro`가 모두 1회차다. 더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-12-2340-group-kb-design.md, 2026-12-23-1610-db-source-design.md(3회차), ADR 불필요

group-kb 설계 세션이다. PR 직전 리뷰(CodeRabbit CLI)가 ADR 0030의 이름 규칙에서 UUID 모양의 이름을 짚었다. 이 세션은 새 서버가 이름을 입력으로 받지 않으니 값을 무엇으로 읽을지가 갈리는 일은 없다고 보고, 그런 이름을 받을지만 명세에 넘겼다. 같은 ADR의 다른 절은 출시 후보를 설치한 곳이 이름을 그대로 보내면 오류를 받는다고 닫아 적고 있었는데, 지적이 든 경우(이름이 UUID 모양인 설치)를 그 문장에 대 보지 않았다. PR 봇 CodeRabbit의 첫 회차가 그 경우를 Minor로 다시 냈다. 그런 이름은 형식 검사를 지나고, 그 UUID의 그룹이 없으면 오류가 아니라 빈 결과가 나온다. 병합 전에 문장을 좁혔다.

닫거나 넘긴 지적을 PR 봇이 다시 낸 꼴은 만료한 두 항목과 같다. triage-dismissed-crossing은 두 일의 차례를, triage-write-path-without-repro는 파일을 옮겨 쓰는 경로의 재현을 다뤘고, 이번은 문서의 닫힌 문장이다. 같은 어긋남을 셀프 리뷰의 브리프 쪽에서 잡게 하는 열린 항목이 self-review-misses-clash-inside-one-doc이다. 반영할 때 두 항목을 함께 본다. 보류하며 재현하지 않은 같은 꼴을 로그에 비밀이 남는 경로에서 다시 낸 항목은 `triage-hold-without-repro`이다. 둘을 함께 본다.
