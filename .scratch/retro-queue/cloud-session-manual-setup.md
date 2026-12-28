# cloud-session-manual-setup: 클라우드 세션의 컨테이너에서 커밋 훅 설치, Node 24 고르기, Docker 데몬 띄우기, origin/HEAD 맞추기를 손으로 찾아 했고, 그 가운데 둘은 한 번 실패한 뒤에야 알았다

**상태:** 열림
**어디로:** `.claude/rules/tools.md`(클라우드 세션 항목에 컨테이너에서 손으로 맞출 것 넷을 적는다. 세션 시작 훅으로 옮길 수 있는 것은 반영하는 chore가 가른다)
**승인:** 자체 승인 2026-12-22, 4회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-22-2301-group-kb-15-group-screen-text-matches-behavior.md, 2026-12-23-0034-doc-freshness-design.md(2회차), 2026-12-23-0055-rewrap-write-failure-test-as-root.md(3회차), 2026-12-22-2330-doc-permission-design.md(4회차), 2026-12-24-1100-change-log-design.md(5회차, 2026-12-24. 5회차에 이르러 chore 배치 조건이다), 2026-12-24-1039-qdrant-search-design.md(6회차), 2026-12-24-1156-eval-screen-spec.md(7회차: 5와 6은 열린 PR 255와 256이 이 줄에 더해 둔 회차의 자리로 비웠다. 프로브 스크립트가 든 커밋이 전체 pytest를 돌아 문서 세션인데도 Docker가 필요했다. 백그라운드 작업으로 띄운 `dockerd`가 시간 제한에 꺼져, 제한을 2시간으로 주어 다시 띄우고 시험 PostgreSQL을 다시 올렸다. 커밋 훅과 `origin/HEAD`는 지시문이 선행 조건으로 적어 주어 첫 커밋 전에 맞췄다. 다섯 번째를 넘었으나 이 PR은 명세 PR이라 반영하지 않고 대기열에 둔다), 2026-12-24-1414-db-source-spec.md(8회차: 열린 PR 255와 256이 5회차를, PR 257이 7회차를 먼저 적어 다음 수로 적는다. 플랫폼이 만든 브랜치 이름을 지시문의 이름으로 바꾸고, 커밋 훅을 깔고, `origin/HEAD`를 맞추고, Docker 데몬을 백그라운드 작업으로 띄웠다. 그 데몬이 측정 도중에 한 번 꺼져 제한을 2시간으로 주고 다시 띄웠다), 2026-12-24-1743-db-source-tickets.md(9회차: 브랜치 이름, 커밋 훅, `origin/HEAD`를 지시문이 적어 준 대로 첫 커밋 전에 맞췄고, 하네스 문서가 든 커밋이 전체 pytest를 돌아 Docker 데몬을 백그라운드 작업으로 띄웠다. 제한을 2시간으로 주어 꺼지지 않았다), 2026-12-24-1245-query-server-design.md(10회차: PR 263이 9회차를 먼저 적어 다음 수로 적는다. `origin/HEAD`가 없어 내장 `/security-review`가 처음에 멈췄고 `git remote set-head origin dev` 뒤에 돌았다. 백그라운드로 띄운 도커 데몬은 시간 제한에 두 번 꺼졌고 한 번은 커밋 검사 도중이었다. 전체 pytest가 도는 커밋은 포그라운드 명령의 10분 제한을 넘어 한 번 멈추고 백그라운드로 다시 돌렸다), 2026-12-24-2134-change-log-screens.md(11회차: 열린 PR 265가 10회차를 먼저 적어 다음 수로 적는다. 커밋 훅을 손으로 깔았고, `origin/HEAD`가 없어 내장 `/security-review`가 처음에 멈췄다), 2026-12-24-1233-qdrant-search-screens.md(12회차: 열린 PR 265가 10회차를, PR 274가 11회차를 먼저 적어 다음 수로 적는다. 커밋 훅은 지시문대로 첫 커밋 전에 깔았고 `origin/HEAD`는 `/security-review`를 부르기 전에 손으로 맞췄다), 2026-12-27-2053-query-server-screens.md(13회차: 커밋 훅을 깔고 `origin/HEAD`를 맞추고 `dockerd`를 띄우는 셋을 첫 커밋 전에 손으로 했다. 실패는 없었다), 2026-12-27-0944-qdrant-search-spec.md(14회차), 2026-12-28-1211-eval-05-evidence-check.md(16회차: 열린 PR 282가 15회차를 먼저 적어 다음 수로 적는다. `origin/HEAD`가 없어 내장 `/security-review`가 처음에 멈췄고 `git remote set-head origin dev` 뒤에 돌았다. Docker 데몬은 백그라운드 작업으로 띄웠다), ADR 불필요

group-kb 15 세션이 클라우드 컨테이너에서 손으로 맞춘 것은 넷이다.

- 커밋 훅: 새 클론에 깔려 있지 않아 `uv run pre-commit install`을 쳤다.
- Node: 컨테이너의 기본 Node가 22이고 `web/`은 24.2 이상을 요구한다. `PATH` 앞에 `/opt/node24/bin`을 두고 `pnpm -C web …`을 돌렸다.
- Docker: 데몬이 떠 있지 않아 `dockerd`를 백그라운드 작업으로 띄웠다. 백그라운드 작업의 기본 시간 제한(30분)에 데몬이 꺼져 사진 비교의 정답 사진 갱신이 Docker에 닿지 못하고 한 번 실패했다. 제한을 2시간으로 주어 다시 띄웠다.
- `origin/HEAD`: 클론에 없어 내장 `/security-review`의 첫 명령이 실패했다. 원격의 기본 브랜치를 `gh api`로 본 뒤 `git remote set-head origin dev`로 맞췄다.

컨테이너가 root로 돌아 생긴 시험 실패는 대기열 `readonly-permission-test-fails-as-root`가 따로 다룬다.

2회차는 doc-freshness 설계 세션이다. 넷 가운데 둘이 다시 났다. 커밋 훅이 깔려 있지 않아 첫 커밋이 검사 없이 만들어졌고, `git commit`의 출력이 네 줄뿐인 것을 보고 알아 올리기 전에 되돌린 뒤 훅을 깔고 다시 커밋했다. `origin/HEAD`도 없어 `git remote set-head origin dev`로 맞췄다. 문서만 든 PR이라 Node와 Docker는 쓰지 않았다. `.claude/rules/tools.md` 83행은 세션 시작 훅이 클라우드 세션에서 커밋 훅을 깐다고 적지만 이 저장소에는 그 훅이 없다(대기열 `tools-md-lists-uncopied-session-hook`).

5회차는 change-log 설계 세션이다. 커밋 훅 설치와 Docker 데몬 띄우기를 다시 손으로 했고(둘 다 실패 없이 했다), 손으로 맞출 것이 하나 더 났다. 클라우드 세션은 시작할 때 `claude/<이름>` 꼴의 브랜치를 받고 그 밖의 브랜치에는 사용자의 허락 없이 푸시하지 않게 되어 있는데, 커밋 검사 `tools/check_ticket.py`의 판정 7이 그 꼴의 브랜치를 받지 않는다. 그 세션은 브랜치를 `docs/change-log-design`으로 바꿔 커밋했고, 푸시하기 전에 올릴 브랜치를 사용자에게 물어 허락받았다. 답을 기다리는 동안 작업 사본을 받은 브랜치에 올려 두어 원격에 브랜치가 하나 더 남았다.
