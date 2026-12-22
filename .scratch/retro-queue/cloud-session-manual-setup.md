# cloud-session-manual-setup: 클라우드 세션의 컨테이너에서 커밋 훅 설치, Node 24 고르기, Docker 데몬 띄우기, origin/HEAD 맞추기를 손으로 찾아 했고, 그 가운데 둘은 한 번 실패한 뒤에야 알았다

**상태:** 열림
**어디로:** `.claude/rules/tools.md`(클라우드 세션 항목에 컨테이너에서 손으로 맞출 것 넷을 적는다. 세션 시작 훅으로 옮길 수 있는 것은 반영하는 chore가 가른다)
**승인:** 자체 승인 2026-12-22, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-22-2301-group-kb-15-group-screen-text-matches-behavior.md, 2026-12-23-0055-rewrap-write-failure-test-as-root.md(2회차), ADR 불필요

group-kb 15 세션이 클라우드 컨테이너에서 손으로 맞춘 것은 넷이다.

- 커밋 훅: 새 클론에 깔려 있지 않아 `uv run pre-commit install`을 쳤다.
- Node: 컨테이너의 기본 Node가 22이고 `web/`은 24.2 이상을 요구한다. `PATH` 앞에 `/opt/node24/bin`을 두고 `pnpm -C web …`을 돌렸다.
- Docker: 데몬이 떠 있지 않아 `dockerd`를 백그라운드 작업으로 띄웠다. 백그라운드 작업의 기본 시간 제한(30분)에 데몬이 꺼져 사진 비교의 정답 사진 갱신이 Docker에 닿지 못하고 한 번 실패했다. 제한을 2시간으로 주어 다시 띄웠다.
- `origin/HEAD`: 클론에 없어 내장 `/security-review`의 첫 명령이 실패했다. 원격의 기본 브랜치를 `gh api`로 본 뒤 `git remote set-head origin dev`로 맞췄다.

컨테이너가 root로 돌아 생긴 시험 실패는 대기열 `readonly-permission-test-fails-as-root`가 따로 다룬다.
