# 클라우드 세션이 시작될 때 커밋 훅, Node, `origin/HEAD`, Docker 데몬을 스스로 맞춘다 (harness cloud-session-setup-hook)

시각은 따로 적지 않으면 한국 시각이다. 이 세션도 클라우드 세션이다.

## 한 일

- 계기. 사용자가 새 티켓을 클라우드 세션으로 옮겨 가려고 하고, 그 첫 단계로 세션마다 손으로 하던 준비 넷을 자동화하게 했다. 대기열 `cloud-session-manual-setup`은 25회차였다.
- `tools/hook_session_cloud_setup.py`를 SessionStart(`startup|resume|clear|fork`)에 등록했다. 본보기는 agent-os의 `tools/hook_session_web_deps.py`다.
- `.claude/rules/tools.md`의 훅 목록을 등록과 대 보고, `tools/`에 없는 훅의 줄을 걷었다.
- 대기열 `cloud-session-manual-setup`과 `tools-md-lists-uncopied-session-hook`을 닫았다.

## 갈린 곳

- **본보기의 단계 셋을 옮기지 않았다.** web 의존성 설치, 브라우저 판 맞추기, Docker Hub의 우회 저장소다. 까닭과 본 값은 티켓에 있다. 셋 다 이 컨테이너에서 없이도 됐다.
- **`origin/HEAD`는 두 번 시도한다.** 이 세션의 클론은 시작한 브랜치 하나만 받았다(`.git/logs`의 `fetch --no-progress --depth 50 origin refs/heads/dev`). 다른 브랜치에서 시작한 모양을 흉내 낸 클론에서는 `origin/dev`가 없어 `git remote set-head origin --auto`가 `Not a valid ref: refs/remotes/origin/dev`로 실패했고, `git fetch origin`(4.6초) 뒤에 됐다. 그래서 실패하면 받은 뒤 한 번 더 한다.
- **Node는 부 번호까지 본다.** 본보기는 주 번호만 본다. 이 저장소의 `engines`는 `>=24.2 <25`라 24.1이면 틀리다. 이미지의 Node도 맞는지 묻고 나서 적는다.
- **출력을 임시 파일로 받던 첫 구현을 걷었다.** 시간 제한에 끊은 명령의 손자가 파이프를 쥐면 돌아오지 않는다고 적고 그렇게 지었는데, 파이프로 바꾼 변이가 초록이었다. 리눅스의 `subprocess.run`은 끊은 뒤 파이프를 다시 기다리지 않는다. 이 훅은 리눅스 컨테이너에서만 돈다.

## 실제로 돌려 본 것

이 컨테이너에서 손으로 봤다(2026-12-28). `.claude/settings.json`에서 등록 명령을 꺼내 `sh -c`에 그대로 넣고, 환경에 `CLAUDE_PROJECT_DIR`, `CLAUDE_CODE_REMOTE=true`, `CLAUDE_ENV_FILE`을 주었다.

- 되돌린 상태: `.git/hooks`에 훅 없음, `node --version`이 v22.24.0, `docker info` 실패, `origin/HEAD` 없음. `.venv`는 있었다.
- 훅 한 번(2.0초) 뒤: `pre-commit`과 `commit-msg`가 깔렸고, `CLAUDE_ENV_FILE`에 `export PATH=/opt/node24/bin:"$PATH"` 한 줄이 생겼고, 그 파일을 먼저 읽은 셸의 `node --version`이 v24.24.0이고, `docker info`가 성공했고, `origin/HEAD`가 `refs/remotes/origin/dev`를 가리켰다. 출력은 없었다.
- 다시 부르면 0.60~0.70초(세 번)다. 로컬 세션으로 부르면(`CLAUDE_CODE_REMOTE` 없음) 0.13초다.
- `.venv`와 uv 캐시가 비고 다른 브랜치 하나만 받은 새 클론에서는 14.3초였다. 데몬은 이미 떠 있었다.
- 실제 Claude Code(2.1.358)로도 두 번 봤다. 이 세션과 섞이지 않게 환경을 비우고 빈 홈 폴더로 띄웠다. `claude --init-only`의 디버그 로그에 `SessionStart:startup [command hook] finished with status 0 (902ms)`가 있고, 그 세션의 환경 파일에 Node 줄이 적혔다. `claude -p --model haiku`는 원격 주소를 깨뜨린 스크래치 클론에서 띄웠다. 뒤의 Bash에서 `node --version`이 v24.24.0이었고, 모델이 실패 둘(없는 원격, 환경을 비우며 인증서 설정이 빠져 PyPI를 받지 못한 커밋 훅)의 까닭과 손 명령을 그대로 옮겨 적었다.
- e2e(`pnpm -C web e2e`)를 이미지의 브라우저(Chrome 159)로 돌리니 20건 가운데 하나(`original.e2e.ts:138`)가 실패했다. 받은 파일의 이름이 `내려받기.pdf`가 아니라 `download`였다. 그 시험 하나를 조건만 바꿔 한 번씩 돌렸다. Playwright의 원래 판이면 여전히 실패, `LANG=C.UTF-8`이면 통과, `LC_ALL=C.UTF-8`이면 통과였다. 컨테이너에는 `LANG`도 `LC_ALL`도 없다. 그래서 판 맞추기는 넣지 않았고, 로캘은 이 티켓이 맡은 넷이 아니라 회고에 넘긴다.
- 훅이 띄운 데몬과, 훅이 알리는 손 명령(`setsid dockerd …`)으로 띄운 데몬은 모두 다음 Bash 호출까지 남았다.

## 셀프 리뷰

`/code-review`를 base `b15160a`, 추적 파일 10개와 미추적 5개, 커밋 0개로 돌렸다.

표준 축(Critical 0, Major 1, Minor 5, Nit 8):

1. (Major) 시험의 기대값이 `folder`를 그대로 넣어 윈도에서는 역슬래시가 되고, 훅은 `as_posix()`를 적어 개발 기계에서 시험이 실패한다.
2. (Minor) 독스트링의 "이미 맞은 준비는 확인만 하고 지나간다"가 거짓이다. `pre-commit install`은 매번 훅 파일을 다시 쓰고, `origin/HEAD`는 이미 맞아도 원격에 물어 원격이 답하지 않으면 거짓 알림이 뜬다.
3. (Minor) 주석 "끝났어도 다른 데몬이 답하면 성공"은 그 순간 답할 때만 맞다. 다른 데몬이 1초 뒤에 답하면 실패로 끝난다.
4. (Minor) `tools.md`의 "시간은 따로 적지 않으면 agent-os에서 잰 기록"에 반례가 있다(2026-12-11의 `hook_line_separators` 시간은 이 저장소에서 쟀다).
5. (Minor) 이미지에 맞는 Node가 없어 실패해도 손으로 칠 명령은 그 폴더를 가리켜, 따라 해도 풀리지 않는다.
6. (Minor) 실패 알림이 실제 세션의 모델에게 닿는지 본 기록이 없다.
7. (Nit) 시험 파일 독스트링의 "진짜 node를 띄우지 않는다"가 한 시험에서 틀리다. 8. 프로브 README의 "잰 판"에 도구 버전이 없다. 9. 티켓의 "이 저장소의 기록에 `429`가 없다"는 Docker Hub의 것으로 좁혀야 한다. 10. "첫 응답은 기다린다"의 근거 발췌는 터미널과 `/clear`만 말한다. 11. "따로 적을 시간이 없어"가 다르게 읽힌다. 12. `.pre-commit-config.yaml` 주석에 예외가 빠졌다. 13. 실패를 예외가 아니라 문자열로 돌려준다. 14. `Step`과 `Failure`가 같은 두 칸을 함께 나른다.

명세 축(Critical 0, Major 1, Minor 5, Nit 4). 표준 축과 겹친 것은 Node의 손 명령, "확인만 하고 지나간다", 데몬의 주석, `tools.md`의 시간 출처다.

1. (Major) 살아 있는 스킬이 이 변경과 어긋난다. `next-session`이 문서가 아닌 파일을 바꾸는 일의 "어디서"를 "Docker가 켜진 로컬 세션"으로 정하고, 이 세션이 클라우드면 사람에게 넘기고 멈추라고 한다. `.scratch/plan-head.md` 17행도 같은 전제다.
2. (Minor) 브라우저 확인이 스토리 시험뿐이고 e2e는 보지 않았다. "스위치를 켜지 않은 채"가 무슨 스위치인지 풀이가 없다.
3. (Minor) 데몬이 뜨는 중에 훅이 다시 돌면 거짓 실패를 알린다. 둘째 `dockerd`가 끝난 순간 한 번만 묻고 포기한다. 앞 단계가 제한을 다 써 Docker가 1초만 받을 때도 같다(코드로 읽음). 남은 pid 파일의 번호를 다른 프로세스가 쓰고 있으면 손 명령도 되풀이해 실패한다.
4. (Minor) 못 보는 것의 "`uv run`이 띄운 설치는 뒤에서 마저 돌 수 있다"가 실제와 다르다. 빈 캐시에서 `uv run`을 3초에 끊자 남은 프로세스가 없었다.
5. (Nit) 같은 폴더가 `PATH`에 두 번이 아니라 부른 만큼 온다. 6. `tests/tools/test_hook_report.py`의 "SessionStart의 훅이 생기면"이 지난 미래형이다. 7. 티켓의 체크박스는 까닭이 사용자에게도 간다고 하고 본문과 구현은 명령만 준다.

고친 것:

- 표준 1. 기대값도 `as_posix()`로 적는다.
- 표준 2, 명세의 같은 지적. `origin/HEAD`가 있으면 원격에 묻지 않는다. 가리키는 브랜치가 없으면 다시 맞춘다. 새 문장은 "이미 맞은 Node 와 `origin/HEAD` 와 Docker 는 확인만 하고 지나가고, 커밋 훅은 깔려 있어도 다시 깐다"다. 대신 이미 있는 값이 원격의 지금 기본 브랜치와 다른 것은 놓치고, 못 보는 것에 적어 시험으로 고정했다.
- 표준 3, 명세 3. 띄운 `dockerd`가 끝난 뒤에도 10초(`OTHER_DAEMON_SECONDS`) 동안 더 묻는다. 제한까지 묻지 않는 것은 정말 뜨지 못할 때 세션의 시작을 60초 늦추지 않으려는 것이다.
- 표준 4. 출처를 날짜로 가른다. 새 문장은 "날짜가 이 저장소의 킥오프(2026-11-09)보다 앞선 값은 agent-os에서 잰 기록이고, 그 줄의 프로브도 그 저장소에 있다"다.
- 표준 5, 명세의 같은 지적. 까닭에 "맞는 판을 `/opt/node24` 에 먼저 깔아야 이 명령이 듣는다"를 더했다.
- 표준 6. 실제 Claude Code 세션으로 봤다(위 "실제로 돌려 본 것").
- 표준 7~12, 명세 4~7의 문장을 사실에 맞췄다. "첫 응답은 기다린다"는 문서가 말하는 범위(터미널과 `/clear`)와 어림(클라우드)을 갈랐다. 끊은 `uv run`의 설치가 뒤에서 돈다는 예는 뺐다.
- 명세 1. `next-session`의 Docker 갈래를 고쳤다. "어디서"는 Docker가 도는 세션이고, 클라우드 세션이면 이 훅이 데몬을 띄운다고 적었다. `.scratch/plan-head.md` 17행은 "둘 다 없는 클라우드 세션은 … 할 수 없다"는 조건문이라 지금도 맞고, 승인 뒤에 고치는 문서라 두었다.
- 명세 2. e2e를 돌렸다(위 "실제로 돌려 본 것").

남긴 것과 이유:

- 표준 13(실패를 문자열로 돌려준다). 이 훅의 실패는 부르는 쪽이 모두 모아 알리는 값이고 어느 것도 위로 던지지 않는다. `CODING_STANDARDS.md`의 줄은 부르는 쪽이 실패를 놓치지 않게 하려는 것이고, 여기서는 `Step.run`의 타입이 `str | None`이라 놓치면 타입 검사가 잡는다.
- 표준 14(`Step`과 `Failure`의 같은 두 칸). 판단 항목이다. 칸이 둘뿐이고 알림을 만드는 함수가 실행하는 함수를 몰라도 되는 쪽이 낫다.
- 명세 3의 나머지 둘. 앞 단계가 제한을 다 쓰면 Docker 단계는 1초만 묻고 "1초 안에 답하지 않았다"고 알린다. 빈 캐시에서도 14.3초였으니 240초를 다 쓰는 일은 드물다. 남은 pid 파일 때문에 뜨지 못하면 그 까닭이 로그 끝으로 모델에게 간다. 두 경우 모두 실제로 난 기록이 없다.

## PR 직전 리뷰

CodeRabbit CLI가 이 컨테이너에 없어 대체 둘을 돌렸다.

`bug-perf-review`(기준 `f289adca`, 17파일, 도구 23번): Minor 1, Critical·Major 0.

- (Minor) `set-head`가 실패한 뒤 `fetch`도 실패하면 첫 까닭이 버려진다. `set-head`가 60초를 다 쓰면 `fetch`는 1초만 받아, 알림은 "1초 안에 끝나지 않았다"만 말한다. 고쳤다. 두 까닭을 함께 준다.
- 밀 주장 일곱 가운데 여섯은 코드나 문서와 맞았고, 3("먼저 뜨던 데몬이 있으면 우리 것은 바로 끝난다")은 둘째 데몬을 띄우지 않아 확인하지 않았다고 했다. 본 세션이 데몬이 답하는 중에 `dockerd`를 하나 더 띄웠더니 0.05초 만에 종료 코드 1로 끝났고(`process with PID 30933 is still running`), 먼저 뜬 데몬은 그 뒤에도 답했다. 문장은 맞다.
- 최악으로 느려도 합이 약 250초라 등록의 300초를 넘는 길을 찾지 못했다고 했다.

`/security-review`(기준 `f289adca`, 커밋 하나와 위 Minor의 고침): High와 Medium 0건.

- 명령은 모두 인자 목록으로 부르고, 환경 파일에 적는 줄에는 `engines.node`의 주 번호만 정수로 바꿔 들어간다. 악의 있는 값 여섯을 넣어도 `/opt/node24/bin`이거나 맞는 것이 없었다고 했다.
- 데몬은 유닉스 소켓만 연다. 로컬 세션에서는 프로세스나 파일을 만들기 전에 끝난다.
- 지적으로 세지 않은 것 하나. 원격 주소에 토큰을 사용자 이름 자리에 넣어 두면(`https://토큰@…`) git의 오류 글이 그 토큰을 가리지 않아, 실패 알림에 실린다. 이 저장소의 원격 주소에는 그런 값이 없고, 있다면 모델이 `.git/config`에서 이미 읽을 수 있다. 두었다.

## 시험

- 구현 전: 시험 파일이 `No module named 'tools.hook_session_cloud_setup'`으로 실패했다. 구현한 뒤 등록하기 전에는 등록을 보는 둘만 실패했다.
- 변이 표 `.scratch/harness/probes/session_cloud_setup_mutations.toml`은 셀프 리뷰 전 13개, 반영하며 셋을 더해 16개다.
- 셀프 리뷰를 반영한 시험 다섯은 훅을 고치기 전에 빨강이었다(`origin/HEAD` 하나, 데몬 둘, Node의 까닭 둘).
- 버그·성능 리뷰의 Minor를 고치기 전에 그 시험이 빨강이었다(1 failed, 48 passed). 고친 뒤 49 통과다.

리뷰를 반영한 뒤 다시 돌린 명령과 결과:

- 커밋 훅과 `origin/HEAD`를 지우고 데몬을 멈춘 뒤 등록된 모양 그대로 훅을 불렀다. 1.6초 만에 넷이 모두 맞았다.
- 그 상태의 첫 커밋(`f6c19d61`)에서 pre-commit의 `tools/run_checks.py`가 모두 초록이었다. pytest가 1631.6초였다. 건너뛴 것은 헌법을 고치지 않아 볼 파일이 없는 헌법 버전 검사 하나다.
- `origin/dev`(`c8441aaf`)를 합친 뒤 `uv run python tools/mutate.py .scratch/harness/probes/session_cloud_setup_mutations.toml`: 변이 16개 모두 기대대로 빨강.

## 회고

후보 다섯, 승인 셋(새 항목 하나, 회차 둘), 기각 둘, 넘김 없음. 만료할 항목은 없다.

- 승인(고침, 대기열 cloud-container-no-locale 1회차). 클라우드 컨테이너에 로캘이 없어 e2e의 원본 내려받기 시험이 실패한다. 사건은 위 "실제로 돌려 본 것"의 e2e다. 훅이 env 파일에 `LANG` 한 줄을 더 적으면 풀릴 것으로 보지만, 이 티켓에 맡겨진 넷에 들지 않아 대기열에 둔다.
- 승인(회차, 대기열 measured-claim-conditions-after-guideline 47회차). 프로브 README의 새 줄이 잰 판에 도구 버전을 빠뜨렸고, 일지가 "첫 응답은 기다린다"의 근거로 든 발췌가 클라우드 세션을 말하지 않았다. 셀프 리뷰가 잡았다.
- 승인(회차, 대기열 check-quotes-verbatim-paste 34회차). 커밋의 인용 대조가 경고 다섯을 냈다. 모두 리뷰가 짚은 고치기 전 문장을 일지가 따옴표로 옮긴 것이라, 하나씩 본 뒤 그대로 두었다.
- 기각. 변이 16번의 표지가 나올 수 없는 글이었다. `tools/mutate.py`가 어긋났다고 알려 그 자리에서 고쳤다. 이미 있는 검사가 잡았다.
- 기각. 셀프 리뷰의 표준 축이 잡은 독스트링과 주석의 틀린 문장들이다. 리뷰가 제 몫을 했다.

## 다음

- **새 티켓을 클라우드 세션에서 열 수 있다.** 코드를 바꾸는 커밋에 필요한 Docker 데몬을 훅이 띄운다. 일지 `2026-12-28-2028-api-port-and-reader-token-tickets.md`의 "다음"은 api-port-and-reader-token의 01, 03, 04를 Docker가 켜진 기계에서 열라고 했는데, 데몬이 없다는 까닭은 없어졌다. 다만 배포 파일(`deploy/standalone/`)을 띄우거나 비교용 사진을 찍는 일은 이 세션에서 해 보지 않았다.
- **core 23과 eval-screen 22는 다른 클라우드 세션이 맡고 있다.** 새로 열 것을 고를 때 뺀다.
- **웹 티켓을 클라우드에서 하면** e2e를 `LANG=C.UTF-8 pnpm -C web e2e`로 돌린다(대기열 cloud-container-no-locale).
- **훅이 실리지 않는 세션이 있다.** 저장소를 여럿 연 클라우드 세션과 프로젝트의 클라우드 스레드다. 그런 세션은 넷을 손으로 맞춘다.
- **주 체크아웃 미갱신.** 루트는 미확인이다. 클라우드 세션이라 보지 못한다. 다음 로컬 세션이 `tidy-checkouts`를 돈다.
