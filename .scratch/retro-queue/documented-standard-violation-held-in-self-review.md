# documented-standard-violation-held-in-self-review: 셀프 리뷰가 낸 문서화된 표준 위반을 틀린 까닭으로 남겨 PR 봇이 다시 냈다

**상태:** 열림
**어디로:** `.claude/skills/code-review/SKILL.md`의 6단계 4(문서화된 표준 위반을 남기려면, 고치는 길을 하나 써 보고 안 되는 까닭을 코드로 확인한 것을 적는 문장)
**승인:** 자체 승인 2026-12-29, 1회차(문서화된 표준 위반을 고치라는 이미 있는 지침을 어긴 사건이라 회차를 센다), 일지 2026-12-29-1253-eval-10-cancel-resume-and-delete-runs.md, ADR 불필요

출력 인자를 "일시 실패의 예외로 끝나는 시도의 값이라 반환으로 낼 수 없고"라며 남겼다. 시도를 시작하기 전에 읽으면 값으로 넘길 수 있었고, PR 312의 claude-review가 같은 표준을 들어 지적해 고쳤다.
