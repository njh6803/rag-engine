# api-port-and-reader-token 04: 배포 파일로 실제로 띄워 포트와 토큰을 확인하고 기능을 닫는다 · 2026-12-29

티켓은 `.scratch/api-port-and-reader-token/issues/04-real-install-scene-and-feature-note.md`, 브랜치는 `feature/04-real-install-scene-and-feature-note`(`origin/dev`의 `2afe315e`에서 땄다). 앞 세션의 open-session 이 연 클라우드 세션이다. 요청 범위는 PR과 병합까지이고, 헌법과 용어집의 글은 고치기 전에 사용자에게 보이고 승인받는다. agent-os 저장소는 읽기만 한다. 시각은 한국 시각이다.

## 한 일

- 셸에 남은 `RAG_ENGINE_API_PORT`와 `RAG_ENGINE_API_BIND`를 시험이 벗기는지 보는 작은 시험(`tests/tools/test_standalone_env.py`)을 먼저 더해 1 failed, 12 passed를 봤다. 고친 뒤 통과했다. compose가 셸의 값을 `.env`보다 먼저 쓰는 것은 임시 폴더의 compose 파일로 `docker compose config`를 손으로 돌려 봤다.
- 단독 compose 시험에 장면 하나를 더했다. `.env`에 9443과 127.0.0.1을 더해 다시 띄우고, 443이 거부되는지, 9443의 `/health`, docker가 프록시에 연 주소와 번호, 안내의 `create-reader-token` 명령으로 받은 토큰의 검색, 되돌린 뒤의 0.0.0.0:443을 본다. 설치 안내 시험은 그 명령이 안내와 시험에서 같은 글자인지 본다.
- docker가 여는 주소를 적는 칸(티켓이 먼저 보라고 한 것): 떠 있는 스택의 프록시에 손으로 물었다. `docker compose ps --format json`은 `Publishers`의 `URL` 칸(번호는 `PublishedPort`)에, `docker inspect`는 `.NetworkSettings.Ports`의 `HostIp`와 `HostPort`에 적는다. 장면은 뒤의 것을 읽는다.
- `README.md`, `pyproject.toml`의 주석, 시험 파일의 맨 위 설명에 9443을 더했다. `pyproject.toml`의 주석에는 전부터 빠져 있던 8443도 함께 적었다.
- 기능 단락 `docs/release-notes/features/api-port-and-reader-token.md`를 썼다.

## 배포 파일로 띄운 시험

클라우드 컨테이너(4코어)에서 `uv run pytest tests/standalone`을 돌렸다. 이미지는 `2afe315e`에서 지었고, 컨테이너 안에서 TLS와 apt가 프록시를 거치도록 베이스 이미지에 프록시의 CA를 더한 로컬 사본을 썼다. 모델 폴더는 컨테이너 밖에서 내려받아 `RAG_STANDALONE_MODELS`로 넘겼다.

- 첫 실행: 48 passed, 1 failed. 새 장면은 통과했고 35.2초였다. 실패한 것은 브라우저 시험이고 `net::ERR_CONNECTION_RESET at https://rag.example.test:8443`이었다. 셸의 `HTTPS_PROXY`를 브라우저가 타는 것으로 보고 `NO_PROXY`에 그 이름을 더하니 다음 실행에서 통과했다. 저장소는 고치지 않았다.
- 둘째 실행: 48 passed, 1 failed, 335초. 새 장면 34.0초, 브라우저 시험 통과. 실패한 것은 첫 실행에서 통과한 복원 시험(`test_새_서버에_복원하는_차례를_안내_그대로_밟으면_같은_질의에_같은_조각이_나온다`)이다. 셋째 순위에서 글은 같고 조각 식별자만 달랐다. 글이 같은 문서가 여럿이라 점수가 같은 조각의 차례가 바뀐 것으로 읽었다(재지 않았다). 이 브랜치의 변경이 닿지 않는 자리라 시험을 고치지 않았다.
- 셋째 실행: `origin/dev`의 `c372c89b`(eval-screen 10)를 합친 `b3acd334`에서 이미지를 다시 짓고 돌려 49 passed, 337초였다. 새 장면은 34.8초였다.
- 새 장면이 고장을 잡는지: `deploy/standalone/compose.yaml`의 API 포트 줄을 잠시 고쳐 장면만 돌렸다(손으로 봤다, 스크립트는 커밋하지 않았다). 여는 주소를 `0.0.0.0`으로 고정하면 주소 단언이 실패했고, 번호를 443으로 고정하면 9443의 준비를 기다리는 단언이 실패했다. 고친 줄은 되돌렸다.

## 셀프 리뷰 (커밋 전)

범위: base `2afe315e`, 커밋 0개, 고친 파일 6개(티켓, README.md, pyproject.toml, 시험 셋), 미추적 2개(기능 단락, 이 일지). 리뷰를 부를 때 배포 파일로 띄우는 시험이 백그라운드에서 돌고 있어, 두 축에는 docker와 그 시험을 돌리지 말라고 적었다.

### 명세 축 (Critical 0, Major 0, Minor 2, Nit 1)

빠진 요구와 범위 넘침은 없다고 했다. 서버·작업자·프록시 로그에 토큰이 없는지 보는 단언은 명세의 장면에 없지만 해가 없다고 했다. 확인한 것으로는 덧붙이는 두 설정이 원본 `.env`에 주석으로만 있어 겹치지 않는 것, 포트 기대값이 `compose.yaml`과 맞는 것, 도중에 실패해도 `finally`가 되돌리는 것을 들었다.

1. Minor. 기능 단락의 "같은 이름의 토큰을 바꾸려면 `--replace`"는 넓다(명세는 읽기 토큰만 바꾸고 범위·만료를 정한 것이 있으면 거절한다). 고쳤다. "같은 이름의 읽기 토큰은 `--replace`로 바꾸는데, 지식베이스 범위나 만료를 정한 토큰이 있으면 거절합니다."
2. Minor. 기능 단락이 "설치 스크립트가 그대로 받아 적을 수 있다"고 하면서 `</dev/null` 없는 명령을 보인다. 고쳤다. "표준 출력은 토큰 한 줄뿐이고, 스크립트에서는 명령 끝에 `</dev/null`을 붙입니다."
3. Nit. `clean_environment`가 `RAG_ENGINE_ADMIN_PORT`·`_BIND`는 벗기지 않는데 새 단언은 관리 포트 0.0.0.0:8443을 요구한다. 남겼다. 명세는 두 API 설정만 요구하고, 그 앞의 포트 시험도 이미 8443을 전제한다. 셸에 값이 있으면 시험이 실패로 드러난다.

### 표준 축 (Critical 0, Major 0, Minor 4, Nit 2)

문제없던 것으로는 README와 `pyproject.toml`의 포트 셋, "검색만 하는 토큰"이 설치 안내의 소제목과 같은 것, 원고의 설정 이름과 기본값과 명령, 새로 "쟀다"를 내세운 문장이 없는 것을 들었다.

1. Minor. 기능 단락의 `--replace` 문장이 넓다(명세 축 1과 같다). 리뷰어는 고치기 전의 글을 읽었다. 이번에 "토큰이 있으면"을 "그 가운데 지식베이스 범위나 만료를 정한 것이 있으면"으로 한 번 더 좁혔다.
2. Minor. 모듈 설명의 "다시 만들거나 멈추는 둘"은 셋이다(이 브랜치 전부터). 고쳤다. "다시 만들거나 멈추는 시험은".
3. Minor. `clean_environment`의 첫 문장이 셸의 모든 값을 벗기는 것처럼 읽힌다. 고쳤다. "아래 값을"로 좁혔다. 관리 포트의 설정 둘을 더 벗기는 것은 명세 축 3과 같이 남겼다.
4. Minor. `assert leaked == []`는 로그가 비어도 통과한다. 고쳤다. 서버, 작업자, 프록시의 로그가 비지 않았는지 먼저 본다.
5. Nit. `issue_reader_token`과 `proxy_bindings`가 있는 도우미의 모양을 되풀이한다. 고쳤다. 앞의 것은 `backup_run`을 부르고, `server_fact`는 서비스를 받는 `container_fact`로 바꿔 뒤의 것이 부른다.
6. Nit. `.env`에 줄을 더하고 되돌리는 틀이 색인 버전 장면과 같고, 기대값의 `"8443/tcp"`가 호스트 번호 상수와 엇갈려 보인다. 앞의 것은 두 자리라 남겼고, 뒤의 것은 주석 한 줄을 더해 고쳤다.

## PR 직전 리뷰

`coderabbit` 명령이 이 컨테이너에 없어 `bug-perf-review` 서브에이전트(버그·성능)와 내장 `/security-review`(보안)로 갈음한다. 범위는 `origin/dev...HEAD`(기준 `c372c89b`, 머리 `b3acd334`)다.

### 보안 축 (내장 `/security-review`)

지적 0건. 서브에이전트 하나가 봤고 High, Medium 지적이 없어 오탐을 거르는 단계는 돌리지 않았다. 워크플로, `pyproject.toml`, README의 변경은 주석과 문서 한 줄이고 `src/`와 `deploy/`는 바뀌지 않았다고 했다. 새 장면의 읽기 토큰이 시험 출력에 남는 길을 따라가, `Stack.token`이 `repr`에서 빠지고 실패 글에 토큰이 든 표준 출력이 실리지 않으며 로그 단언이 서비스 이름만 적는 것을 확인했다고 했다. 코드를 읽기만 했고 시험과 docker는 돌리지 않았다고 했다.

### 버그·성능 축 (`bug-perf-review`, Critical 0, Major 0, Minor 2)

맞다고 보고된 것: 표준 출력이 토큰 한 줄인 것과 `</dev/null`, 모듈 설명의 `finally`, 포트 열쇠 주석, 서버 컨테이너가 새로 생긴다는 주석(코드와 설치 안내를 읽은 것이고 docker로 확인하지 않았다고 했다), `clean_environment`의 독스트링, 제한 시간의 덧셈. 복원 시험이 흔들린 것은 이 브랜치가 만든 길을 찾지 못했다고 했다(새 장면은 복원 시험 뒤에 돈다). `test_deploy_guide.py`와 `test_standalone_env.py`는 27 passed였고 `tests/standalone`은 돌리지 않았다고 했다. 작업자 로그가 비는 것과 표준 입력에서 멈추는 것은 오탐으로 버렸다고 했다.

1. Minor. 기능 단락의 거절 조건에 "지금 통하는"이 빠져 코드보다 넓다(만료된 토큰과 회수된 토큰은 보지 않는다). 고쳤다. "그 가운데 지금 통하면서 지식베이스 범위나 만료를 정한 것이 있으면 거절합니다."
2. Minor(보류로 냄). `ci.yml` 주석의 "qdrant-search 07이 더한 시험 넷은 합쳐 1초 안팎"의 근거가 저장소에 없다. 여기에 적어 남긴다. 첫 실행의 `--durations=0` 출력에서 `test_새로_설치하면_컨테이너_일곱이_뜬다` 0.09초, `test_비밀_키_칸을_비우면_…` 0.07초, `test_Qdrant는_읽기_전용_루트로_…` 0.24초, `test_안쪽_네트워크에서_키_없이_…` 0.48초로 합이 0.88초였다. 주석은 그대로 둔다.

## 다른 제품(agent-os)에 전할 것

사용자에게 보고한다. agent-os 저장소는 고치지 않았다.

- `.env` 설정: `RAG_ENGINE_API_PORT`(기본 443), `RAG_ENGINE_API_BIND`(기본 `0.0.0.0`).
- 명령: `create-reader-token <이름> [--replace]`. 표준 출력은 토큰 한 줄, 안내와 오류는 표준 오류. 종료 코드는 성공 0, 실패나 거절 1, 인자를 틀리면 2.
- 둘이 처음 들어간 릴리스: 아직 없다. 태그는 `v0.1.0-rc.6`(2026-12-23 공개)까지이고 `origin/main`의 `e010e075`에는 둘 다 없다. 이 기능이 main에 간 뒤 처음 나오는 출시 후보를 쓰면 되고 0.1.0을 기다리지 않아도 된다.
- `127.0.0.1`로 닫으면 리눅스 서버에서는 같은 기계의 컨테이너도(서버 기계의 네트워크를 그대로 쓰게 띄운 것이 아니면) 이 포트에 닿지 못한다.
- 스크립트에서 명령을 칠 때는 `-T`를 붙이고 표준 입력을 `</dev/null`로 막는다.
- 두 제품이 같은 서버 이름을 쓰면 rag-engine의 로그인 쿠키가 그 제품으로도 간다.

## 봇 회차 (PR #319)

- 첫 푸시(`6b450318`)의 검사는 `standalone`을 포함해 모두 초록이었다. 클라우드에서 한 번 빨갰던 복원 시험도 이 실행에서는 통과했다.
- claude-review는 지적이 없었다.
- CodeRabbit은 리뷰하지 않았다. 10:03Z의 요청과 한도가 풀린다던 시각 뒤 10:35Z쯤의 요청이 모두 무료 한도에 걸렸고(둘째 답은 58분 뒤에 풀린다고 했다) 더 기다리지 않았다. 셀프 리뷰 두 축, 버그·성능 리뷰, 보안 리뷰는 위에 있다.
- 병합을 기다리는 동안 dev에 #314, #316, #317, #315가 차례로 들어와 그때마다 합쳤다. #315와는 대기열 항목 `coderabbit-limit-leaves-reflect-commit-unreviewed`의 승인 줄이 충돌해, 먼저 들어간 39회차를 두고 이쪽을 40회차로 옮겼다.
- `0ff518d2`의 `e2e`는 시험 전에 pnpm을 내려받다가 `ECONNRESET`으로 실패했다. 실패한 잡만 다시 돌려 통과했다.
- `0f5baaee`의 `python`은 `test_dev의_유무를_조회하다_시간을_넘기면_재지_않는다` 하나로 실패했다(9,984 passed, 1 failed). 대기열 `git-timeout-test-race`가 적어 둔 경합이다. 실패한 잡만 다시 돌렸고, 그 결과가 나오기 전에 #315와의 충돌이 생겨 새 머리로 넘어갔다.

## 회고

후보 9개: 승인 5, 기각 4, 넘김 0.

1. 승인. 복원 시험이 조각의 차례로 빨갰다(둘째 실행). 고침이고 지금은 반영하지 않는다. 실패한 시험을 이 티켓에서 고치지 않기로 한 원칙 I 때문이다. 대기열 `restore-scene-tie-order` 1회차.
2. 승인. 셸의 `HTTPS_PROXY` 때문에 브라우저 시험이 끊겼다(첫 실행). 고침이고 이 티켓의 범위 밖이라 대기열 `standalone-browser-shell-proxy` 1회차.
3. 승인. 클라우드에서 이미지를 짓는 준비가 저장소에 없어 빌드를 여러 번 다시 했다. 더하는 것이라 대기열 `cloud-standalone-images-need-proxy-ca` 1회차.
4. 기각. 기능 단락이 코드보다 넓었던 것(두 번)과 `</dev/null`이 빠진 것은 주장을 대 보라는 리뷰 브리프가 잡았다(리뷰의 몫).
5. 기각. `python3` 직접 호출, 하위 폴더로의 `cd`, 40줄 넘는 heredoc, 뒤처진 푸시는 있는 훅이 그 자리에서 막았다.
6. 기각. 긴 시험이 도는 동안 커밋하라는 Stop 훅이 거듭 왔다. 이 저장소의 훅이 아니라 환경의 것이다.
7. 기각. 커밋의 pre-commit pytest가 1662초였다. 한 번 본 값이고 왜 느렸는지 재지 않았다.

8. 승인. CodeRabbit의 첫 리뷰가 시간당 한도에 걸려 리뷰 없이 병합한다. 열린 대기열 `coderabbit-limit-leaves-reflect-commit-unreviewed`가 같은 처방을 들고 있어 40회차를 더했다.
9. 승인. git의 시간 제한을 0.0001초로 줄인 시험이 CI에서 빨갰다. 열린 대기열 `git-timeout-test-race`에 5회차를 더했다. 5회차 이상이라 이 기능을 닫은 뒤의 결정표에서 chore 대상이 된다.

만료할 항목은 없었다(`tools/queue_open_rows.py`).

## 다음

- PR의 CI를 보고 병합한다. 합친 코드의 전체 테스트는 커밋의 pre-commit과 CI가 본다.
- dev에서 main으로 가는 PR은 `standalone` 잡이 돌아 복원 시험이 흔들리면 빨갈 수 있다(대기열 `restore-scene-tie-order`).
- 이 기능은 닫혔다. 남은 프론티어는 `eval-screen`, `qdrant-search`다. 다음 작업은 병합 뒤 `next-session`의 결정표로 정한다.
