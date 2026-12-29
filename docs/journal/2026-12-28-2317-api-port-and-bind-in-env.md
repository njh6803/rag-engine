# api-port-and-reader-token 01: 프로그램이 부르는 포트의 번호와 여는 주소를 `.env`에서 바꾼다 · 2026-12-28

티켓을 나눈 세션의 지시문으로 연 구현 세션의 기록이다. 시작 프롬프트는 `/implement .scratch/api-port-and-reader-token/issues/01-api-port-and-bind-in-env.md`이고 브랜치는 `feature/01-api-port-and-bind-in-env`, 작업은 로컬(Windows, Docker Desktop)의 워크트리 `.claude/worktrees/01-api-port-and-bind-in-env`에서 한다. 요청 범위는 PR과 병합까지이고 병합은 하기 전에 사용자에게 묻는다. 시각은 따로 적지 않으면 한국 시각이다.

## 준비

- **체크아웃 정리.** 지시문대로 워크트리에 들어가기 전에 `tidy-checkouts`를 돌렸다. 주 체크아웃(dev)을 `919fd80d`에서 `dd110d9f`로 당겼고, 병합된 워크트리 `hwp-binary-spec`과 브랜치 `docs/hwp-binary-spec`, `worktree-hwp-binary-tickets`를 지웠다. `.claude/worktrees/.tidy-trash/hwp-binary-spec~~.venv`는 다른 `python.exe` 프로세스가 `.pyd`를 쥐고 있어 남았다.
- **브랜치.** `origin/dev`에서 땄고 `9ecddeb5`까지 당겨 그 위에서 일한다.
- **헌법.** `docs/constitution/tech.md` "컨테이너" 칸의 고칠 글을 사용자에게 보이고 승인받은 뒤 고쳤다. 버전은 4.0.4다. 4.0.3은 qdrant-search 티켓 07의 브랜치가 먼저 매겼다.

## 구현

- **빨강.** `tests/tools/test_deploy_guide.py`에 단언을 더하고 배포 파일을 고치기 전에 돌려 2개 실패, 12개 통과를 봤다(`compose.yaml`의 옛 포트 줄 때문).
- **설정만 풀어 본 것** (`docker compose config`, Compose 5.6.1, 컨테이너를 띄우지 않았다). 두 설정을 적지 않으면 푼 결과와 서비스별 해시가 고치기 전과 글자까지 같았다. `RAG_ENGINE_API_PORT=9443`과 `RAG_ENGINE_API_BIND=127.0.0.1`을 적으면 `proxy`, `server`, `worker`, `migrate`의 해시만 바뀌었다. 두 값을 비우면 `0.0.0.0:443`이었다. `abc`, `70000`, 여는 주소의 `localhost`는 종료 코드 1이었다.

## 셀프 리뷰 (`/code-review`, 기점 `9ecddeb5`, 고친 파일 11개와 새 파일 1개, 커밋 전)

두 축 모두 Critical과 Major가 없었다. 설치 안내의 SSH 포트 전달 글과 14절 "되돌리기" 글은 Docker로 쳐 본 뒤에 적으므로 이 리뷰 때는 없었다.

### 명세 축 (본 세션의 모델)

빠진 요구와 범위를 넘은 것은 없다고 했다. 글의 반례 넷을 냈다.

1. Minor. `tests/tools/test_deploy_guide.py` 독스트링의 "밖에 여는 포트가 프록시의 API 포트 하나다"는 거짓이다(관리 포트까지 둘).
2. Minor. 안내 15절의 "컨테이너 안에서 도는 프로그램은 닿지 못합니다"는 같은 문단의 `network_mode: host`가 반례다.
3. Minor. 안내 15절의 "서버 기계 안에서는 `https://localhost:<번호>`로 부릅니다"는 여는 주소가 특정 주소이면 틀리다.
4. Nit. 안내 "합칠 줄"의 "옮기지 않으면 443에서 열립니다"는 포트 줄을 이미 고쳐 쓰던 설치에서는 틀리다.

### 표준 축 (sonnet, high)

확정: 위 1, 2, 3과 같은 지적에 더해, 안내의 "리눅스에서 재 보니"에서 프로브 U2가 잰 것은 서버 기계에서 브리지 주소로 부른 것뿐이고 컨테이너에서 부른 것과 host 네트워크는 명세가 "손으로 봤다"고 적었다(Minor, 근거의 종류).

판단 항목:
- Minor. 같은 시험 파일에 API 포트를 "443"으로 부르는 글이 남았다("443 리스너" 오류 글 등).
- Nit. 쿠키 문장은 로그인 쿠키가 `Secure`라 `https`로 여는 제품에만 맞다.
- Nit. 위 4와 같은 지적.
- Nit(Duplicated Code). `API_포트_어긋남`의 compose 검사가 `PUBLISHED_PORTS`와 겹친다.

"떠 있던 컨테이너는 그대로입니다"는 `config`까지만 본 것이라 `up`으로 확인해야 한다고 했고, 14절 "되돌리기" 글이 diff에 없다고 알렸다.

### 고친 것과 남긴 것

- 고쳤다: 1(독스트링을 "포트 둘"로), 2(`network_mode: host` 단서를 문단 앞과 끝에), 3(여는 주소 조건), 4(옛 줄에 적힌 값으로 열린다), 근거의 종류("재 보니"를 "쳐 보니"로), 쿠키 문장(`https`로 열 때).
- 남겼다: 시험 파일의 "443" 이름과 글. 명세 "고칠 문서"가 이 파일에서는 맨 위 설명만 고치고 "443 리스너"라고 부르는 이름과 오류 문장은 그대로 둔다고 정했다.
- 남겼다: `API_포트_어긋남`의 compose 검사. 같은 파일의 관리자 페이지 검사가 compose, `.env.example`, 안내를 같은 모양으로 대 본다.
- 남은 확인: `abc`를 적고 `up -d`를 쳐서 떠 있던 컨테이너가 그대로인지, SSH 포트 전달, 옛 릴리스로 되돌리기.
- 다시 돌린 명령: `ruff check .`, `ruff format --check .`, `pyright`가 통과했다. `tests/tools/test_deploy_guide.py`는 23:55에 받은 차례에 14개가 모두 통과했다(2분 19초). 검사 전체는 커밋의 pre-commit이 돈다.

## Docker에서 띄워 본 것 (2026-12-29 01:49~01:52, 중재 세션이 준 차례)

compose 프로젝트 `rag-engine-apiport01`로 `postgres`, `migrate`, `server`, `proxy`만 띄웠다(`admin`, `worker`, `embedding`은 띄우지 않았다). 이미지는 이 PC에 있던 `0.1.0-rc.6`이고, 배포 파일은 고친 `compose.yaml`과 `proxy/`, 인증서는 `rag.example.com`과 `localhost`, `127.0.0.1`을 담은 자체 서명, `.env` 대신 시험 값만 든 `settings.txt`를 `--env-file`과 `env_file` 덮어쓰기로 줬다. 끝에 `down -v`로 내렸고 이 세션이 만든 것은 남지 않았다.

| 친 것 | 본 것 |
|---|---|
| 두 설정 없이 `up -d --wait proxy` | 프록시가 `0.0.0.0:443`과 `0.0.0.0:8443`을 열었고 `/health`가 200 |
| `RAG_ENGINE_API_PORT=9443`, `RAG_ENGINE_API_BIND=127.0.0.1`을 더하고 `up -d` | `127.0.0.1:9443`으로 바뀌고 443은 거부됐다. `migrate`, `server`, `proxy`만 다시 만들어지고 `postgres`는 그대로였다 |
| 그 상태에서 서버 이름과 인증서를 고치지 않고 `/health` | 200 |
| 그 상태에서 API 포트에 `POST /api/v1/auth/login` | 404 |
| 번호를 `abc`로 바꾸고 `up -d` | 종료 코드 1, `invalid hostPort: abc`. 컨테이너의 번호와 시작 시각이 앞과 같았다 |
| 두 줄을 지우고 `up -d` | `0.0.0.0:443`으로 돌아오고 `/health` 200, 9443은 거부 |
| 루프백의 임시 sshd를 거쳐 `ssh -L 19443:127.0.0.1:9443` | `https://localhost:19443/health`와 서버 이름을 `127.0.0.1`로 보낸 `/health`가 200, 토큰 없는 `POST /mcp`는 401. 임시 sshd와 ssh는 끝에 껐다 |
| `v0.1.0-rc.6`의 `compose.yaml`에 두 설정을 더해 `up -d` | 설정을 무시하고 `0.0.0.0:443`에서 열렸다 |
| 그 파일의 포트 줄을 `"127.0.0.1:9443:8443"`으로 고치고 `up -d` | `proxy`만 다시 만들어져 `127.0.0.1:9443`에서 열리고 `/health` 200 |

- 본 것이 명세의 글과 다른 데가 없어 명세는 고치지 않았다. 본 대로 안내 15절에 SSH 포트 전달 항목을, 14절에 옛 `compose.yaml`의 포트 줄을 먼저 고치는 글(되돌리는 길 셋)을 적었다.
- Windows의 Docker Desktop은 `0.0.0.0`으로 연 포트를 `wslrelay.exe`가 `127.0.0.1`에서도 듣는다. 이 PC에서 `netstat`으로 본 것이고 리눅스 서버의 모양이 아니라서 판정은 `docker inspect`의 `HostIp`로 했다.
- 토큰 없이는 `/mcp`가 Host 이름을 어떻게 판정하는지 볼 수 없었다(틀린 `Host`도 401이었다). 안내의 "`localhost`는 늘 받는다"는 `server/app.py`의 `_ALWAYS_ALLOWED_HOSTS`를 읽은 것이다.
- qdrant-search 티켓 07은 이 확인 때까지 병합되지 않아 그 줄은 할 일이 없었다.

## 최신 dev 받기

Docker 확인 뒤에 `origin/dev`가 커밋 4개만큼 앞서 있어 당겼다(eval-screen 07·22, hwp-binary 티켓, qdrant-search 01). 겹친 파일은 설치 안내 하나였고, 그 파일만 `git stash`에 이름을 붙여 따로 두었다가 되얹었다. 충돌은 없었고 앞뒤의 고친 줄이 같았다. 당긴 뒤 `ruff check .`, `ruff format --check .`, `pyright`가 통과했다. `tools/sibling_overlap.py`는 번호 겹침이 없다고 했다(헌법 4.0.4는 이 브랜치, 4.0.5는 02의 워크트리).

안내에 SSH 항목과 14절의 글을 더한 것은 셀프 리뷰 뒤라 그 리뷰가 보지 않았다. PR 직전 리뷰에 아래 주장을 밀어 보게 한다.

- "`RAG_ENGINE_API_PORT`와 `RAG_ENGINE_API_BIND`가 없던 릴리스의 `compose.yaml`은 `.env`의 두 값을 읽지 않고, 오류도 없이 모든 주소의 443에서 엽니다." (`v0.1.0-rc.1`~`rc.6` 태그의 포트 줄이 모두 `"0.0.0.0:443:8443"`인 것은 `git show`로 봤고, 띄워 본 것은 `rc.6`이다.)
- "443을 다른 프로그램이 쓰는 기계에서는 프록시가 뜨지 않습니다." (명세의 프로브 출력 U3이 잰 것이고 이 세션은 다시 재지 않았다.)
- "`grep ':8443"' compose.yaml.old`"가 API 포트 줄만 보인다. (고친 파일과 `rc.6` 파일에서 각각 한 줄이었다.)
- "닫은 뒤에 다른 기계에서 잠깐 써야 하면 SSH 포트 전달(`ssh -L 9443:127.0.0.1:<번호> <서버>`)을 열고 그 기계에서 `https://localhost:9443`으로 부릅니다." (한 기계에서 루프백 sshd를 거쳐 쳤다. 다른 기계에서 치지는 않았다.)

## 커밋

- 첫 커밋 시도(2026-12-29 02:23:14~02:29:01)는 `test-db`가 `127.0.0.1:55432`를 열지 못해 실패했다. Windows 예약 범위 `55424~55523`이 그 포트를 덮고 있었다(`netsh`로 봤다). DB가 필요한 시험이 준비 단계에서 실패했고 그 밖의 검사는 통과했다. 다음 시도는 `compose.test.yml`에 `45433`을 여는 덧붙임 파일을 더해 compose 프로젝트 `rag-engine-apiport01test`로 띄우고 `RAG_TEST_DATABASE_URL`로 넘긴다.
- 다음 시도(03:05:03~03:30:34)에서 전체 검사가 모두 통과해 `e8e03bf1`을 만들었다. pytest가 1515초였다. 테스트 DB는 내렸다.

## PR 직전 리뷰 (CodeRabbit CLI 0.7.5, 기점 `4214f754`)

`coderabbit review --agent --include-untracked --base-commit 4214f754`가 끝까지 돌았다(`Seat: not assigned`, `Plan: Free`). 바뀐 파일 13개를 봤고 지적은 1건이다. CLI가 돌았으므로 `/security-review`와 `bug-perf-review`는 돌리지 않았다. 그래서 위에 적은 "밀어 볼 주장"을 겨냥해 본 리뷰는 없다.

- Minor(유효). 안내 15절의 `curl --resolve <이름>:<번호>:127.0.0.1` 예시는 여는 주소를 특정 주소 하나로 적은 설치에서 연결이 거부된다. 고쳤다: 예시 뒤에 "여는 주소를 다른 주소 하나로 적었으면 `127.0.0.1` 자리에 그 주소를 적습니다" 한 문장을 더했다. 명세의 같은 명령은 이 티켓이 안내로 옮긴 글감이라 고치지 않았다.
- 둘째 커밋 시도(03:43:08~03:54)는 바뀐 파일이 `deploy/standalone/README.md`와 일지뿐이었지만 전체 pytest가 돌아 중간에 멈췄다. `tools/run_checks.py`의 `is_doc_path`는 `deploy/` 아래의 `.md`를 문서로 치지 않는다. 중재 세션에 문서만 바뀐 커밋이라고 잘못 알리고 받은 차례였다. 멈춘 뒤 남은 프로세스와 `index.lock`은 없었고 테스트 DB는 내렸다.

## PR 봇 회차 ([njh6803/rag-engine#306](https://github.com/njh6803/rag-engine/pull/306), 머리 `e8e03bf1`)

- CI 검사 12개가 모두 통과했다(`python` 21분 29초, `visual` 19분 21초).
- CodeRabbit 첫 회차: Minor 1건. 특정 주소에 바인드한 설치에서 안내 15절의 `curl --resolve … 127.0.0.1`이 실패한다. PR 직전 리뷰의 지적과 같고, 고친 문장을 다음 커밋에 싣는다.
- claude-review 첫 회차: Critical·Major 없음. 같은 지적의 Minor 1건이고 제목 접두(`feat:`, 느낌표 없음)가 맞다고 했다.

## dev 병합 (qdrant-search 07, `6116fc28`)

PR이 열린 동안 dev에 커밋 셋이 들어왔고 [njh6803/rag-engine#301](https://github.com/njh6803/rag-engine/pull/301)이 같은 단독 설치 파일을 고쳐 다섯 파일이 충돌했다(`README.md`, `deploy/standalone/`의 `compose.yaml`과 `README.md`, `docs/constitution/`의 `README.md`와 `tech.md`). dev의 글(Qdrant 추가)을 바탕으로 두고 이 티켓의 바뀐 말만 다시 얹었다. `tech.md`에는 승인받은 문장 밖의 새 표현을 넣지 않았다. 헌법 README의 "4.0.3은 형제 브랜치가 비워 두었다"는 문장은 그 브랜치가 병합되어 지웠고 버전은 4.0.4다.

티켓의 "qdrant-search 07이 먼저 병합됐으면" 줄이 이제 해당한다. 병합한 `compose.yaml`로 `docker compose config --hash "*"`를 `RAG_ENGINE_API_PORT=9443`을 더하기 전과 뒤에 쳐 봤다. `migrate`, `server`, `worker`, `proxy`의 해시만 바뀌고 `qdrant`, `postgres`, `embedding`, `admin`은 그대로였다. 안내 15절의 "그대로 돕니다" 목록에 `qdrant`를 더했다. 중재 세션의 차례에 compose 프로젝트 `rag-engine-apiport01q`로 `up -d --wait proxy`를 치고 번호를 9443, 여는 주소를 `127.0.0.1`로 바꿔 다시 쳤더니 `qdrant`와 `postgres`의 컨테이너 id는 그대로였고 `server`와 `proxy`는 바뀌었다(이미지는 이 PC의 `rag-engine-test` `0.1.0-rc.1`). 끝에 `down -v`로 내렸다.

## 회고

후보 4개를 냈고 승인 3, 기각 1, 넘김 0이다. 승인한 것은 모두 더하는 것이거나 열린 항목의 회차라 이 PR에서는 반영하지 않고 대기열에 적었다.

1. **승인(회차).** 시험 DB 포트 55432가 Windows 예약 범위에 들어 첫 커밋 시도가 6분쯤 뒤에 실패했다. `test-db-port-excluded-by-windows` 17회차(16회차는 그사이 병합된 qdrant-search 07이 적었다).
2. **승인(새 항목).** 리뷰가 지적한 문장만 고치고 같은 전제에 걸리는 `curl --resolve` 예시를 두어 커밋 하나와 전체 검사가 더 들었다. `review-fix-misses-sibling-sentence` 1회차(사건: PR 직전 리뷰와 봇의 지적, 층: 지침, 되돌림: PR 하나). 이번에는 안내의 `localhost`·`127.0.0.1` 줄을 모두 훑었고 같은 전제에 걸리는 문장이 더 없었다.
3. **승인(새 항목).** 커밋이 전체 pytest를 도는지 확인하지 않고 중재 세션에 문서 커밋이라고 알렸다. `staged-scope-unknown-before-commit` 1회차(층: 도구의 인자).
4. **기각.** 셀프 리뷰 Minor 넷(반례가 있는 문장, 근거의 종류)은 리뷰의 기준을 리뷰가 잡은 것이라 세지 않는다.

만료: `design-screen-script-syntax-check`, `worktree-branch-tracks-base`(승인 줄의 가장 늦은 날짜가 2026-12-14). 그사이 dev에서도 같은 둘을 같은 날짜로 만료해 병합 뒤에는 차이가 없다.

## 다음

- [njh6803/rag-engine#306](https://github.com/njh6803/rag-engine/pull/306): 둘째 커밋을 올리고 CI와 봇을 확인한 뒤, 병합은 사용자에게 묻고 한다. 병합 뒤 dev의 푸시 실행을 본다.
- 같은 기능의 남은 티켓: 02는 다른 세션이 하고 있다. 03은 02가, 04는 01·02·03이 병합돼야 열린다. 안내 14절과 16절은 01과 03이 함께 고치므로 03이 맞춘다.
