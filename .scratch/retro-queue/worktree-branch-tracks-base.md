# worktree-branch-tracks-base: 기준 브랜치의 원격 추적 ref에서 `git switch -c`로 딴 브랜치가 그 기준 브랜치를 추적 대상으로 걸어, 세션이 따로 풀어야 했다

**상태:** 만료 2026-12-29
**어디로:** `.claude/skills/next-session/merge.md`와 `.claude/skills/open-session/SKILL.md`(merge.md 5의 브랜치 따기 명령 `git switch -c <다음 브랜치> origin/<다음 브랜치의 기준 브랜치>`와 open-session에 있는 같은 꼴의 명령에 `--no-track`을 붙인다. open-session의 자리는 2026-12-13에 봤다. 같은 꼴로 브랜치를 따라고 적은 다른 자리가 있으면 함께 고친다)
**승인:** 자체 승인 2026-11-30, 3회차(고침이라 추가 기준 횟수를 보지 않고 반영한다), 일지 2026-11-30-1325-admin-tickets.md, 2026-12-13-1159-diag-bundle-screens.md(2회차: `EnterWorktree`로 들어간 뒤 `git switch --no-overwrite-ignore -c docs/diag-bundle-screens origin/dev`로 딴 브랜치가 `origin/dev`를 추적해 `git branch --unset-upstream`으로 풀었다), 2026-12-14-1839-diag-bundle-tickets.md(3회차: `EnterWorktree`로 들어간 뒤 `git switch -c docs/diag-bundle-tickets origin/dev`로 딴 브랜치가 `origin/dev`를 추적해 `git branch --unset-upstream`으로 풀었다. 이 PR은 면제 PR이라 `.claude/` 아래를 고치지 않고 같은 대상 파일의 다른 항목과 함께 chore에 둔다), ADR 불필요

admin 티켓 세션은 워크트리에 들어가 `origin/dev`에서 `docs/admin-tickets`를 `git switch -c`로 땄고, git이 `origin/dev`를 그 브랜치의 추적 대상으로 걸었다. 이 PC의 git(2.32.0)은 `branch.autoSetupMerge`와 `push.default`를 설정하지 않아 기본값(원격 추적 브랜치에서 딴 브랜치는 그것을 추적한다, `simple`)으로 돈다. 그대로 두면 `git status`가 dev와 견준 앞섬을 말하고, 추적 대상을 읽는 명령이 dev를 이 브랜치의 원격으로 본다. 세션은 `git branch --unset-upstream`으로 풀고 첫 푸시를 `git push -u origin docs/admin-tickets`로 했다.
