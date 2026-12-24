# root-grep-walks-sibling-worktrees: 저장소 루트에서 `grep -rn`을 치자 `.claude/worktrees/` 아래의 형제 워크트리까지 훑어 2분 제한을 넘겼다

**상태:** 열림
**어디로:** `CLAUDE.md` 환경 함정의 한 줄(저장소 전체를 찾을 때는 `git grep --untracked`나 Grep 도구를 쓴다). 검사로 옮긴다면 Bash 훅이 저장소 루트를 대상으로 한 재귀 `grep`을 알리는 것이다
**승인:** 자체 승인 2026-12-24, 1회차(더하는 것이라 다섯 번째에 반영한다. 시간만 잃어 손상이 아니다), 일지 2026-12-24-2035-skip-repeated-full-tests.md

그때 `.claude/worktrees/` 아래에 워크트리가 25개 있었다. 백그라운드로 넘어간 명령을 멈추고 `git grep`으로 바꾸니 바로 끝났다.
