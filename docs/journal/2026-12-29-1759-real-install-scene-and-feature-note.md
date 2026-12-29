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
