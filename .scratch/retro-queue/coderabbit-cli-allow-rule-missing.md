# coderabbit-cli-allow-rule-missing: 워크트리 세션의 PR 직전 리뷰에서 CodeRabbit CLI 실행을 권한 분류기가 막아, 허용 규칙이 없으면 CLI가 돌지 못한다

**상태:** 열림 (2026-12-02 다시 열었다. 허용 규칙(.scratch/harness/issues/coderabbit-cli-allow-rule.md, 2026-12-01, `.claude/settings.json`의 `permissions.allow`에 `Bash(coderabbit review --agent --include-untracked)`와 `Bash(coderabbit review findings)`)이 든 브랜치에서 `coderabbit-review` 에이전트가 같은 명령을 부르는데도 분류기가 다시 막았다. 아래 2회차)
**어디로:** 사람 몫: 사용자가 `Bash(coderabbit review:*)` 허용 규칙을 더할지 정한다(`.claude/settings.json`의 allow를 넓히는 일이라 retro가 스스로 정하지 못한다). 더하지 않기로 하면 `.claude/agents/coderabbit-review.md`가 막혔을 때 곧바로 `bug-perf-review`와 `/security-review`로 가도록 고친다
**승인:** 사용자 승인 2026-12-01(병합 뒤 마지막 보고에서 물었고 사용자가 "네, 더해 주세요"라고 답했다), 2회차(허용 규칙을 더한 뒤에도 같은 거부가 났다), 일지 2026-12-01-1226-admin-operator-account-schema.md, 2026-12-01-2344-admin-sync-cancel-and-progress.md

admin 03 구현 세션이 PR 직전에 `coderabbit review --agent --include-untracked --base origin/dev`를 돌리자 권한 분류기가 `Sensitive Information Leakage`(코드를 외부 서비스로 보내는 일)로 막았다. 우회하지 않았고 대체 둘(`bug-perf-review`, `/security-review`)로 갔다. 이 저장소의 `.claude/settings.json`에는 `coderabbit`을 다루는 허용 규칙이 없다. 이전 PR들(admin 명세 등)에서는 CLI가 돌았으므로, 그때는 다른 설정 범위에 규칙이 있었을 수 있다. 어느 범위인지는 재지 않았다. 좌석은 `Seat: not assigned`(Free)다.

2회차(admin 07 구현 세션, 2026-12-02): 허용 규칙을 더한 커밋(#133)이 든 브랜치의 워크트리에서 `coderabbit-review` 에이전트가 `coderabbit review --agent --include-untracked`를 불렀는데 분류기가 `Sensitive Information Leakage`로 막았다. 명령은 허용 규칙과 글자까지 같다. 허용 규칙이 이 분류기의 거부를 풀지 못한다는 뜻이다. 우회하지 않았고 `bug-perf-review`와 `/security-review`로 갔다. 분류기를 푸는 길은 이 저장소 설정에 없어 사용자 몫이다(권한을 넓히는 일이라 retro가 스스로 정하지 못한다). 풀지 않기로 하면 `.claude/agents/coderabbit-review.md`가 막혔을 때 곧바로 대체 둘로 가게 고쳐 에이전트 한 번이 헛도는 것을 줄인다.
