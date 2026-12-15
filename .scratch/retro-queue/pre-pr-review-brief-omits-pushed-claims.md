# pre-pr-review-brief-omits-pushed-claims: 셀프 리뷰를 반영하며 새로 쓴 사실 문장을 PR 직전 `bug-perf-review`의 호출문에 나열하지 않아 그 문장들이 문장별로 재어지지 않았다

**상태:** 만료 2026-12-16
**어디로:** `.claude/agents/bug-perf-review.md`(호출문에 "밀 주장" 절이 없으면 보고 첫 줄에 "밀 주장 없음"을 적고 멈추게 해, 빠뜨림이 보고에서 드러나게 한다). 이어서 `.claude/skills/code-review/SKILL.md` 6단계 1이 이미 시키는 일이라 문장은 더하지 않는다. 같은 길의 CLI 쪽 빈틈은 `pre-pr-review-cli-gaps`
**승인:** 자체 승인 2026-12-01, 1회차(이미 있는 지침을 어긴 사건이라 회차를 센다. 더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-01-1226-admin-operator-account-schema.md

`code-review` 6단계 1은 반영하며 새로 쓴 사실 문장을 PR 직전 `bug-perf-review`의 브리프에 밀 주장으로 나열하라고 한다. admin 03 세션은 반영하며 새로 쓴 문장을 `bug-perf-review`를 부르는 호출문에 적지 않았다. 그래서 그 에이전트가 문장별로 재지 못했다. 앞서 돈 `coderabbit-review` 서브에이전트(CLI는 막혔고 스스로 코드를 읽었다)가 문장 셋을 대 본 것이 겹쳤을 뿐이고, 그 뒤 인코딩 고침과 마이그레이션 주석에서 새로 쓴 문장 둘은 나열되지 않았다(일지 "PR 직전 리뷰"와 "밀 주장"에 적었다). 리뷰가 잡은 것이 아니라 본 세션이 보고를 읽다가 알아챘다.
