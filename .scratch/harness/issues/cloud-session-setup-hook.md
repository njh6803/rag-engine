# cloud-session-setup-hook: 클라우드 세션이 시작될 때 커밋 훅, Node, `origin/HEAD`, Docker 데몬을 스스로 맞춘다

**What to build:** claude.ai의 클라우드 세션은 새 컨테이너에서 시작한다. 거기에는 커밋 전 검사를 부르는 git 훅이 없고, 기본 Node가 `web/`이 요구하는 것보다 낮고, 시험 데이터베이스를 띄울 Docker 데몬이 꺼져 있고, `origin/HEAD`가 없다. 지금은 세션마다 넷을 손으로 맞춘다. 대기열 `cloud-session-manual-setup`이 24회차까지 셌고, 그 가운데 첫 커밋이 검사 없이 만들어진 일, 데몬이 시간 제한에 꺼진 일, 내장 `/security-review`의 첫 명령이 실패한 일이 있다. 이 티켓은 세션이 시작될 때 넷을 스스로 맞추는 SessionStart 훅을 만든다. 본보기는 agent-os의 `tools/hook_session_web_deps.py`(agent-os PR 797)이고, 이 저장소에 필요한 단계만 옮긴다.

**하는 일은 넷이고 이 차례로 돈다.** 단계마다 프로젝트 루트에 그 준비가 필요한 파일이 있을 때만 한다.

1. 커밋 훅: `.pre-commit-config.yaml`이 있으면 `uv run --directory <루트> pre-commit install`.
2. Node: `web/package.json`의 `engines.node`가 요구하는 판이 아니면 이미지의 `/opt/node<주 번호>/bin`을 `CLAUDE_ENV_FILE`에 적어 뒤의 Bash 명령의 `PATH` 앞에 둔다.
3. `origin/HEAD`: git 저장소면 `git remote set-head origin --auto`. 원격의 기본 브랜치를 아직 받지 않아 실패하면 `git fetch origin` 뒤에 한 번 더 한다.
4. Docker: `compose.test.yml`이 있고 `docker info`가 답하지 않으면 `dockerd`를 훅과 따로 도는 세션으로 띄우고 답할 때까지 기다린다. 시험 데이터베이스 컨테이너는 검사 러너가 띄운다.

**본보기에서 옮기지 않은 것과 그 까닭.** 모두 2026-12-28에 클라우드 컨테이너에서 손으로 봤다.

- web 의존성 설치: 옮기지 않는다. `web/node_modules`가 없는 사본에서 `pnpm run typecheck`를 치자 pnpm 11이 의존성을 스스로 깔고(1.5초) 검사가 돌았다.
- 브라우저 판 맞추기: 옮기지 않는다. 이미지의 `chromium_headless_shell-1243` 자리에 든 것은 Chrome 159이고 Playwright 1.63.0이 기대하는 것은 153이다. 본보기는 환경 변수 `CHROMIUM_HEADLESS_SHELL=playwright`를 적어 이미지에 함께 든 원래 판을 고른다. 그 변수 없이 `pnpm -C web test:storybook`은 130파일 754건 모두 통과했고, `pnpm -C web e2e`는 20건 가운데 19건이 통과했다. 실패한 하나(원본 내려받기의 한글 파일 이름이 `download`로 온다)는 원래 판으로 바꿔도 실패했고, `LANG=C.UTF-8`을 주면 통과했다. 판이 아니라 컨테이너에 로캘이 없는 탓이다. 사진 비교는 Playwright 이미지의 컨테이너 안에서만 돌아 이 브라우저를 쓰지 않는다.
- Docker Hub의 우회 저장소: 옮기지 않는다. `docker compose -f compose.test.yml up -d --wait`가 우회 저장소 없이 이미지를 받아 8.9초에 끝났고, 이 저장소의 기록에서 Docker Hub가 `429`로 거절한 것을 찾지 못했다.

**실패하면.** 어느 단계가 실패해도 세션은 시작되고 나머지 단계도 돈다. 모델에게는 단계마다 까닭과 손으로 칠 명령을, 사용자에게는 손으로 칠 명령을 알린다. 모두 성공하면 아무것도 내지 않는다.

**함께 고치는 것.** `.claude/rules/tools.md`의 훅 목록에는 agent-os에서 옮기며 남은, 이 저장소에 없는 훅의 줄이 있다. SessionStart 항목이 없는 훅을 있다고 적어 클라우드 세션의 첫 커밋이 검사 없이 만들어졌다. 목록 전체를 `.claude/settings.json`의 등록과 대 보고 없는 훅의 줄을 걷는다. `next-session` 스킬의 Docker 갈래는 문서가 아닌 파일을 바꾸는 일을 로컬 세션에서만 열라고 해서, 클라우드 세션도 된다고 고친다.

**범위 밖.** `tools/wait_ci.py`와 `tools/tidy_checkouts.py`가 클라우드에서 GraphQL 403으로 실패하는 문제(대기열 `wait-ci-gh-pr-view-in-cloud`, `tidy-checkouts-gh-graphql-in-cloud`), claude.ai의 환경 설정, 컨테이너의 로캘(위 e2e 하나).

**대기열:** cloud-session-manual-setup, tools-md-lists-uncopied-session-hook

**Status:** in-progress

- [ ] `CLAUDE_CODE_REMOTE`가 `true`이고 `source`가 startup, resume, clear, fork일 때만 돈다. 로컬 세션에서는 훅을 실제로 불러도 아무것도 하지 않고 아무것도 내지 않는다. 빨강에서 시작했다
- [ ] 네 단계의 성공과 실패를 시험이 덮고, 어느 단계가 실패해도 종료 코드가 0이고 나머지 단계가 돈다
- [ ] 실패한 단계마다 까닭과 손으로 칠 명령이 모델에게, 손으로 칠 명령이 사용자에게 간다
- [ ] 이 저장소의 실제 파일로 세운 계획이 네 단계다(파일 이름이나 `engines` 모양이 바뀌어 단계가 조용히 빠지는 것을 막는다)
- [ ] 등록의 매처가 훅이 받는 `source`와 같고, 등록의 시간 제한이 훅 안의 것보다 길다
- [ ] `tools/hook_payloads.toml`에 발동 하나와 침묵 하나가 있고 `uv run python tools/run_hooks.py`가 초록이다
- [ ] 변이 표가 기대대로 빨강이다
- [ ] 준비를 되돌린 클라우드 컨테이너에서 등록된 모양 그대로 훅을 부르면 커밋 훅이 깔리고, 뒤의 명령에서 `node --version`이 24이고, `docker info`가 성공하고, `origin/HEAD`가 `dev`를 가리킨다
- [ ] 그 상태에서 `uv run python tools/run_checks.py`가 초록이다
- [ ] `.claude/rules/tools.md`의 훅 목록에 `tools/`에 없는 훅의 줄이 없다
- [ ] 대기열 두 항목이 닫힘이다
- [ ] 일지가 있고 셀프 리뷰 결과를 담는다
