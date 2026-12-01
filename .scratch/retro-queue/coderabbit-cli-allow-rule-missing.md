# coderabbit-cli-allow-rule-missing: 워크트리 세션의 PR 직전 리뷰에서 CodeRabbit CLI 실행을 권한 분류기가 막아, 허용 규칙이 없으면 CLI가 돌지 못한다

**상태:** 열림
**어디로:** 사람 몫: 사용자가 `Bash(coderabbit review:*)` 허용 규칙을 더할지 정한다(`.claude/settings.json`의 allow를 넓히는 일이라 retro가 스스로 정하지 못한다). 더하지 않기로 하면 `.claude/agents/coderabbit-review.md`가 막혔을 때 곧바로 `bug-perf-review`와 `/security-review`로 가도록 고친다
**승인:** 자체 승인 2026-12-01, 1회차(사람 몫이라 넘김으로 한 번 묻고 회차를 더하지 않는다. 마지막 보고에서 묻는다), 일지 2026-12-01-1226-admin-operator-account-schema.md

admin 03 구현 세션이 PR 직전에 `coderabbit review --agent --include-untracked --base origin/dev`를 돌리자 권한 분류기가 `Sensitive Information Leakage`(코드를 외부 서비스로 보내는 일)로 막았다. 우회하지 않았고 대체 둘(`bug-perf-review`, `/security-review`)로 갔다. 이 저장소의 `.claude/settings.json`에는 `coderabbit`을 다루는 허용 규칙이 없다. 이전 PR들(admin 명세 등)에서는 CLI가 돌았으므로, 그때는 다른 설정 범위에 규칙이 있었을 수 있다. 어느 범위인지는 재지 않았다. 좌석은 `Seat: not assigned`(Free)다.
