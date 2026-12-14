# coderabbit-limit-leaves-reflect-commit-unreviewed: 같은 PR의 첫 리뷰가 시간당 한도를 써서, 첫 회차를 반영한 커밋이 CodeRabbit 리뷰 없이 병합된다

**상태:** 열림
**어디로:** `.claude/skills/next-session/merge.md`(봇 회차의 대기. 요청하기 전에 이 저장소에서 지난 한 시간 안에 리뷰가 있었는지 보고, 반영 커밋이 한도에 걸리면 한도가 풀리기를 기다릴지 그대로 병합할지를 정하는 문장. 처방은 만료한 `coderabbit-hourly-limit-shared-across-prs`와 같다)
**승인:** 자체 승인 2026-12-07, 5회차(`coderabbit-hourly-limit-shared-across-prs`의 3회차. 더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-07-1040-backup-upgrade-screens.md(PR 159), 2026-12-07-1805-backup-upgrade-spec.md(4회차: PR 160. 둘째 회차의 Major를 반영한 커밋이 한도에 걸렸다. 이번에는 한도가 풀릴 때까지 36분을 기다려 다시 요청했고, 그 리뷰가 Major 하나를 더 냈다), 2026-12-14-1839-diag-bundle-tickets.md(5회차, 2026-12-14: PR 190. 둘째 푸시의 반영 커밋 `b1d4c0a`를 CodeRabbit이 시간당 한도로 보지 않았고 마지막으로 본 커밋은 `ecf6676`이다. 한 시간 뒤 다시 요청했지만 20분 동안 답이 없어 병합했다. claude-review는 지적이 없었다. 병합한 세션이 지시문으로 넘겨 다음 세션이 더했다. 5회차에 이르러 chore 배치 조건이다), 2026-12-14-2017-group-kb-spec.md(6회차: PR 193. 첫 회차를 반영한 푸시의 리뷰 요청이 한도에 걸렸다. 12분쯤 뒤 한도가 풀려 다시 요청했고, 그 리뷰가 Minor 넷을 냈다), ADR 불필요

PR 159에서 CodeRabbit의 첫 리뷰(머리 `ba0720b`)가 끝에 이 리뷰가 그 시간의 포함 한도를 썼다고 적었다. 그 리뷰의 Minor 둘을 반영한 커밋 `7b24673`을 15분쯤 뒤에 푸시하고 `@coderabbitai review`를 남기자, CodeRabbit은 한도로 거절하고 45분 뒤에 풀린다고 답했다. 세션은 기다리지 않고 병합했다. 그 커밋의 변경은 README 한 문단과 일지였고 claude-review는 지적이 없었다. 첫 리뷰가 한도를 쓰므로, 첫 회차를 반영하는 PR은 대개 반영 커밋을 CodeRabbit 리뷰 없이 병합하게 된다. 한도를 세는 단위와 시간은 만료한 항목이 적은 대로 재지 않았다.
