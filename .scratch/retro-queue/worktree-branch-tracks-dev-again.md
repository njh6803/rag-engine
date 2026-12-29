# worktree-branch-tracks-dev-again: `origin/dev` 위로 옮긴 워크트리 브랜치가 `dev`를 추적 대상으로 걸어 세션이 따로 풀었다(대기열 worktree-branch-tracks-base의 4회차)

**상태:** 열림
**어디로:** `.claude/skills/next-session/merge.md`와 `.claude/skills/open-session/SKILL.md`(기준 브랜치의 원격 추적 ref에서 브랜치를 따거나 옮기는 명령에 `--no-track`을 붙인다. 같은 꼴을 적은 다른 자리가 있으면 함께 고친다)
**승인:** 자체 승인 2026-12-29, 4회차(고침이라 추가 기준 횟수를 보지 않고 반영한다), 일지 2026-12-28-2326-create-reader-token-command.md, ADR 불필요

워크트리에서 `git checkout -m -B <브랜치> origin/dev`로 옮긴 브랜치가 `dev`를 추적해 `git branch --unset-upstream`으로 풀었다. 앞의 세 회차의 서술은 만료한 항목 `.scratch/retro-queue/worktree-branch-tracks-base.md`가 든다.
