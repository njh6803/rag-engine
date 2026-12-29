# worktree-add-relative-path-nests: 워크트리 세션에서 `git worktree add`에 상대 경로를 주어, 새 워크트리가 지금 워크트리 안에 생겼다

**상태:** 열림
**어디로:** `tools/hook_worktree_add_nested.py`(새 막는 훅. 워크트리 세션의 `git worktree add`가 받은 경로가 지금 워크트리 안으로 풀리면 막고, 주 체크아웃의 `.claude/worktrees/` 아래 절대 경로를 안내한다)
**승인:** 자체 승인 2026-12-23, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-23-1535-design-screens-docs-only-commit.md, ADR 불필요
