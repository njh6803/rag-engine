# coderabbit-file-limit-request-wasted: 변경 파일이 100개를 넘는 PR에도 병합 절차가 `@coderabbitai review`를 남기게 해서 건너뜀 답만 받는다

**상태:** 만료 2026-12-16
**어디로:** `.claude/skills/next-session/merge.md`(2의 대기 단계에 문장 하나를 더한다. PR의 변경 파일 수를 `gh pr view <번호> --json files`로 세어 100개를 넘으면 `@coderabbitai review`를 남기지 않고, CodeRabbit 리뷰는 PR 직전 CLI 리뷰의 판정으로 갈음하며 PR 코멘트에 그렇게 한 줄 남기라고 적는다)
**승인:** 자체 승인 2026-12-01, 2회차(더하는 것이라 다섯 번째에 반영한다. 1회차는 PR 127이다), 일지 2026-11-30-1826-admin-web-skeleton.md, ADR 불필요

PR 130(admin 01, 변경 파일 135개)에서 `merge.md`가 시키는 대로 `@coderabbitai review`를 남기자 CodeRabbit이 "Review skipped: 135 files exceed the limit of 100."으로 답했다. PR의 첫 CodeRabbit 코멘트도 저장소 별이 열 개가 안 되어 자동 리뷰를 받지 않는다고 적었다. 그 코멘트 하나는 헛일이었고, 건너뛴 요청이 시간당 한 번인 리뷰 한도를 쓰는지는 재지 않았다. 1회차는 PR 127(114개)이고 그때 `wait_ci`가 그 답 뒤에 다시 요청하라고 안내한 일은 `wait-ci-coderabbit-file-limit`이 도구 쪽 고침으로 맡는다. 그 항목이 스킬에 문장을 더하는 일은 싣지 않는다고 적었으므로 이 항목이 그 문장을 싣는다. 도구의 안내가 고쳐져 파일 수를 미리 알려 주면 이 문장은 들지 않는다.
