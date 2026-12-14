# unreachable-services 프로브

diag-bundle(진단 묶음) 명세를 쓰기 전(2026-12-13)에 돌린 프로브다. 진단 묶음은 서버 컨테이너가 같은 Docker 네트워크의 다른 서비스(임베딩 서버, 리랭커, 관리자 페이지, 데이터베이스)에 닿는지 점검해 그 결과를 싣는다(ADR 0032). 이 프로브는 그 서비스들이 닿지 않는 여러 경우에 서버 이미지의 파이썬(`httpx`, `psycopg`)이 실제로 어떤 오류를 몇 초 만에 보는지 잰다.

1. 모델 폴더가 비어 다시 뜨기를 되풀이하는 임베딩 서버.
2. 멈춘 서비스(`docker compose stop`).
3. 한 번도 만들지 않은 서비스(프로필을 켜지 않은 `reranker`).
4. 관리자 페이지. 떠 있을 때, 듣지 않는 포트, 얼렸을 때(`pause`), 멈췄을 때, 지웠을 때.
5. 데이터베이스. 떠 있을 때, 얼렸을 때, 멈췄을 때. 오류의 글에 비밀번호가 실리는지도 본다.
6. 한 번 띄워 치는 컨테이너(`docker compose run --rm --no-deps`)에서 보낸 요청.
7. 덧붙임. 요청하는 컨테이너가 바깥으로 나가는 길이 있는 네트워크에도 붙어 있을 때.
8. 덧붙임(출력의 머리글은 7-1). 같은 요청을 `httpx.AsyncClient`로 보냈을 때.

측정은 개발 PC의 Windows Docker Desktop에서 했고 리눅스 서버에서 한 것이 아니다. 요청을 보낸 컨테이너는 서버 이미지 `rag-engine-test/rag-engine-server:0.1.0-rc.1`을 `sleep`으로 띄운 것이고, 제품의 서버 프로세스를 띄운 것이 아니다. 진단 묶음의 코드는 아직 없다. 회차 1~6은 바깥으로 나가는 길이 없는 내부 네트워크(`internal: true`)에서 쟀다. 임베딩 서버가 모델을 내려받지 못하게 하려는 것이다. 단독 설치의 네트워크는 내부 네트워크가 아니어서(`deploy/standalone/compose.yaml` 223~225행) 이름 풀기가 실패하는 모양과 걸리는 시간이 다르고, 그 차이를 회차 7이 덧붙여 쟀다.

| 프로브 | 무엇을 재는지 | 어디가 근거로 드는지 | 다시 돌 때 필요한 것 | 잰 버전 |
|---|---|---|---|---|
| `run.py`(띄우는 구성 `compose.yaml`, 출력 `run_out.txt`) | 서버 이미지의 컨테이너에서 `socket.getaddrinfo`, `httpx.get(<주소>, timeout=5)`, `httpx.AsyncClient(timeout=5)`, `psycopg.connect(<주소>, connect_timeout=5)`가 닿지 않는 서비스에 내는 예외의 종류, 글, 원인 사슬, 걸린 시간. 요청마다 직전과 직후에 `docker inspect`로 읽은 대상 컨테이너의 상태를 같은 줄에 찍는다. 다시 뜨기를 되풀이하는 임베딩 서버는 뜨고 끝난 때와 `RestartCount`도 찍는다 | 명세 `.scratch/diag-bundle/spec.md`가 점검(임베딩 서버, 리랭커, 관리자 페이지 컨테이너, 데이터베이스)마다의 한도 시간과 오류를 사유로 옮기는 규칙을 정할 때 든다. ADR 0032가 "명세가 잰다"로 넘긴 어림(모델 폴더가 빈 임베딩 서버에 닿을 때 나는 오류)을 잰 것이다. 이 프로브를 돌린 때 명세는 아직 없었다 | Docker Engine과 Docker Compose, 이 저장소의 `uv` 환경, `compose.yaml`이 적은 이미지 넷(로컬에 있어야 하고 받지 않는다). 호스트 포트는 열지 않는다. 회차 7과 7-1에서만 이름 `embedding`, `reranker`를 묻는 DNS 질의가 바깥으로 나간다. 12분쯤 걸린다(출력 865행의 736초) | Docker 클라이언트와 엔진 29.9.2(출력 6행), Docker Compose v5.6.1(출력 9행), 커널 6.18.58.1-microsoft-standard-WSL2와 저장 드라이버 overlay2(출력 12행), 저장소 커밋 `1a990a73…88c0`(출력 15행), 임베딩 서버 이미지 `ghcr.io/huggingface/text-embeddings-inference:cpu-1.9.4@sha256:2538ea1c…c78d`(출력 19행), 데이터베이스 이미지 `pgvector/pgvector:0.8.7-pg18-trixie@sha256:5895949d…bcd2`(출력 20행), 관리자 페이지 이미지와 서버 이미지 `0.1.0-rc.1`(둘 다 라벨 `org.opencontainers.image.revision`이 `00739029…0144`. 출력 21~22행), 서버 이미지 안의 파이썬 3.12.16, glibc 2.41, httpx 0.28.1, httpcore 1.0.9, psycopg 3.3.8(binary, libpq 180006. 출력 55행) |

출력에 없고 손으로 본 것이 둘 있다. 첫째, 관리자 페이지 이미지와 서버 이미지를 지은 커밋 `00739029`와 지금 커밋 `1a990a7` 사이에 `src`, `web`, `deploy`가 다른 것은 `deploy/standalone/README.md`의 다섯 줄뿐이다. `git -c core.longpaths=true diff --stat 00739029a8e8e47b80b6ef75aa297f14426e0144 HEAD -- src web deploy`를 쳐서 봤다(`1 file changed, 5 insertions(+)`). 둘째, 제품의 서버가 임베딩 서버를 부를 때 쓰는 것은 `httpx.AsyncClient`다(`src/rag_engine/server/app.py` 222~223행을 읽었다). 그래서 회차 7-1을 덧붙였다.

## 다시 도는 법

```
uv run python .scratch/diag-bundle/probes/unreachable-services/run.py
```

저장소 루트에서 친다. 출력은 같은 폴더의 `run_out.txt`를 덮어쓴다(다른 파일에 쓰려면 `--out <파일>`). 회차 1의 요청 수는 `--count`(기본 270), 간격은 `--interval`(기본 1초)로 바꾼다. 만드는 Docker 프로젝트의 이름은 `rag-diag-probe-<무작위 8자>`이고, 끝나면 스크립트가 그 프로젝트만 `down -v --remove-orphans`로 내린다. 데이터베이스 비밀번호는 실행마다 새로 지은 버릴 값이고 출력에서 `***`로 가린다. 회차 5가 쓰는 틀린 비밀번호도 실행마다 새로 지은 다른 값이고 `***(틀린 값)`으로 가린다. 무엇을 어떤 차례로 찍는지와 요청 줄의 칸은 `run.py`의 독스트링에 있다.

`compose.yaml`의 `embedding`, `admin`, `postgres`는 `deploy/standalone/compose.yaml`의 줄을 옮긴 것이다. 그 파일이 바뀌면 이 파일도 맞춰 고친 뒤 돌린다. 다른 점 넷은 `compose.yaml`의 머리 주석에 있다.

## 판정할 실행

`run_out.txt`는 2026-12-13 21:56(출력 3행)에 돈 셋째 실행의 출력이고, 아래의 값은 모두 이 실행의 것이다. 이 실행은 끝까지 돌았고(출력 864행) 이름에 `rag-diag-probe`가 든 컨테이너, 볼륨, 네트워크를 하나도 남기지 않았다(출력 859~861행). 상태가 정해진 요청 묶음 29개는 모두 요청 앞뒤의 상태가 기대한 대로여서 "측정"이고, "측정 아님"으로 찍힌 요청은 없다.

- 첫 실행(같은 날 21:27, `--count 12`)은 스크립트를 시험하려고 돌린 것이다. 출력을 이 폴더가 아닌 임시 폴더에 썼고 저장소에는 없다.
- 둘째 실행(21:34)은 회차 0~7을 끝까지 돌았다. 그 출력은 셋째 실행이 덮어써서 이 폴더에 남지 않았다. 둘째 실행이 찍은 예외의 종류와 글은 회차 0~7에서 셋째 실행과 같았고, 얼린 컨테이너의 5초, `client-ext`의 3.3초쯤, `client-deaddns`의 8.0초쯤도 같았다. 달랐던 것은 다시 뜨기를 되풀이하는 묶음에서 요청이 떠 있는 때에 걸린 수다(회차 1에서 둘째 실행은 270건 가운데 8건, 셋째 실행은 11건. 회차 7의 `client-ext`에서 둘째 실행은 12건 가운데 4건, 셋째 실행은 0건). 이것은 둘째 실행의 출력을 읽고 본 것이고 저장소에는 견줄 파일이 없다.
- 둘째 실행 뒤에 스크립트에 넷을 더했다. 회차 7-1(`httpx.AsyncClient`), 회차 5의 듣지 않는 포트와 틀린 비밀번호, 뜨고 끝난 때의 목록에서 읽지 못한 뜸을 알리는 글과 끝의 `RestartCount` 줄, 틀린 비밀번호를 가리는 글이다. 이미 재던 항목에서 측정과 측정 아님을 가르는 기준, 떠 있음과 내려가 있음을 가르는 기준은 바꾸지 않았다.
- 셋째 실행 뒤에 `compose.yaml`의 주석 세 줄(그 서비스를 어느 회차가 쓰는지)을 고쳤다. 서비스의 정의는 고치지 않았고 `run.py`는 셋째 실행이 돈 그대로다.

## 결론

- **모델 폴더가 비었고 바깥으로 나가는 길이 없는 임베딩 서버는 0.6초쯤 떴다가 종료 코드 1로 끝나기를 되풀이한다.** 다시 뜨기까지의 틈은 1초쯤에서 시작해 60초쯤까지 늘어난다. 요청은 프로세스가 떠 있는 동안에만 연결 거부를 받고, 내려가 있는 동안에는 이름 풀기 실패를 받는다. 270건 가운데 259건이 이름 풀기 실패였다. ADR 0032의 어림("이름 풀기 실패나 연결 거부")과 맞는다.
- **멈춘 서비스, 지운 서비스, 한 번도 만들지 않은 서비스는 요청하는 쪽에 똑같이 보인다.** 모두 이름 풀기 실패다. 오류만으로는 셋을 서로 가르지 못하고, 다시 뜨기를 되풀이하는 서비스가 내려가 있는 때와도 가르지 못한다.
- **이름 풀기 실패의 번호와 걸리는 시간은 요청하는 컨테이너의 네트워크에 따라 다르다.** 내부 네트워크에서는 `[Errno -3] Temporary failure in name resolution`이 0.04초 안에 난다. 바깥으로 나가는 길이 있는 네트워크에서는 이 PC에서 `[Errno -2] Name or service not known`이 3.3초쯤 뒤에 났고, 바깥 DNS가 답하지 않게 하면 `[Errno -3]`이 8.0초쯤 뒤에 났다.
- **한도 시간 5초는 이름 풀기에 걸리는 시간을 막지 못했다.** 바깥 DNS가 답하지 않을 때 `httpx.get(timeout=5)`는 8.0초 뒤에 `httpx.ConnectError`를 냈다. `httpx.AsyncClient(timeout=5)`로 보낸 요청은 `asyncio.run`이 8.0초 뒤에 돌아왔고 예외는 `httpx.ConnectTimeout`이었다. 비동기 요청의 8.0초는 `asyncio.run` 전체에 걸린 시간이라, 예외가 5초에 났는지 8초에 났는지는 이 값으로 가르지 못한다(아래 "쟀다"의 뜻과 "알아 둘 것").
- **같은 상황에서 `httpx.get`과 `httpx.AsyncClient`는 예외의 글이 다르다.** 연결 거부는 앞의 것이 `[Errno 111] Connection refused`, 뒤의 것이 `All connection attempts failed`다. 답이 없는 서버는 앞의 것이 `timed out`, 뒤의 것은 글이 비어 있다. 이름 풀기 실패의 글은 둘이 같다. 예외의 종류(`httpx.ConnectError`, `httpx.ReadTimeout`)는 바깥 DNS가 답하지 않는 경우만 빼고 같다.
- **예외의 `__cause__`만 따라가서는 바닥의 오류에 닿지 않는다.** `__cause__` 사슬은 `httpcore`의 예외에서 끝난다. `socket.gaierror`, `ConnectionRefusedError`, `TimeoutError`는 `__context__`를 따라가야 나온다.
- **얼린(`pause`) 컨테이너는 이름이 풀리고 한도 시간 5초를 다 쓴 뒤에 실패한다.** 관리자 페이지는 `httpx.ReadTimeout`, 데이터베이스는 `psycopg.errors.ConnectionTimeout`이다.
- **떠 있는 컨테이너의 듣지 않는 포트는 곧바로 연결 거부다.**
- **psycopg가 낸 오류에는 비밀번호가 실리지 않았다.** 본 것은 네 가지 실패(듣지 않는 포트, 틀린 비밀번호, 시간 초과, 이름 풀기 실패)의 글, `repr`, traceback이다. 대신 듣지 않는 포트와 틀린 비밀번호의 글에는 데이터베이스 컨테이너의 주소와 포트가, 틀린 비밀번호의 글에는 사용자 이름이 실린다.
- **`docker compose run --rm --no-deps`로 띄운 컨테이너는 같은 네트워크에 붙어 서비스 이름을 풀고, 같은 오류를 본다.**
- **떠 있는 관리자 페이지의 `/login`은 200이고 `location` 머리가 없다.**

## 결과

아래의 "쟀다"와 값은 모두 `run.py`가 낸 `run_out.txt`에 글자로 있는 것이고, 괄호 안이 그 줄이다. 요청 줄에서 "이름 풀기" 뒤의 괄호는 `socket.getaddrinfo` 한 번에 걸린 시간이고, "요청" 뒤의 괄호는 `httpx.get`(또는 `psycopg.connect`) 한 번에 걸린 시간이다. 비동기 요청은 다르다. 그 값은 `asyncio.run(fetch(url))` 전체에 걸린 시간이고(`run.py`의 `request`), `httpx.AsyncClient`의 `get`이 끝나거나 예외를 낸 때는 따로 찍지 않는다. 그래서 `asyncio.run`이 이벤트 루프를 닫는 데 쓴 시간이 함께 든다. 건수를 세는 줄의 "요청에 걸린 시간"은 뒤의 것이다. 요청은 `httpx`가 스스로 이름을 풀므로 요청 줄 하나에서 이름 풀기가 두 번 일어난다.

### 0. 환경과 준비

- 이미지 넷의 id와 라벨을 찍었다(출력 19~22행). 데이터베이스 이미지에는 라벨 `org.opencontainers.image.revision`이 없다(`revision=-`. 출력 20행).
- 새 볼륨 `models`의 뿌리를 사용자 번호 10001의 것으로 바꿨다. `root=10001:10001 755`이고 든 것이 0개다(출력 26~27행). 임베딩 서버를 띄우기 직전에도(출력 62~63행), 회차 1이 끝난 뒤에도(출력 416~417행) 같다. 임베딩 서버는 볼륨에 아무것도 쓰지 않았다.
- 네트워크는 `Internal=true EnableIPv6=false`다(출력 38행). `client`에서 바깥 주소 `192.0.2.1:80`으로 TCP 연결을 걸면 `OSError: [Errno 101] Network is unreachable`이다(출력 56행). 바깥으로 나가는 길이 없다.
- `client`의 `/etc/resolv.conf`는 `nameserver 127.0.0.11`, `options ndots:0`이다(출력 45~46행).

### 1. 다시 뜨기를 되풀이하는 임베딩 서버

조건: 임베딩 서버 컨테이너가 없는 상태에서(출력 59행) `docker compose up -d --no-deps embedding`으로 처음 띄웠다(출력 67~72행). 구성은 단독 설치의 `embedding`과 같고 모델 폴더만 빈 새 볼륨이다. 요청은 `client`에서 `http://embedding:80/health`로 1초쯤 간격으로 270번 보냈다(출력 74~343행. 첫 요청은 회차를 시작하고 2.26초 뒤, 마지막 요청은 273.91초 뒤다).

**컨테이너.** 274초 동안 13번 떴다(출력 366~378행, 379행). `RestartCount`는 첫 요청 직전에 0, 마지막 요청 직후에 13이다(출력 380행). 한 번 떠서 돈 시간은 0.57~0.93초이고, 종료 코드를 읽은 12번은 모두 1이다. 첫 번째는 종료 코드를 읽지 못했다(출력 366행의 `?`). 끝난 뒤 다음에 뜰 때까지의 틈은 차례로 0.95, 0.99, 0.97, 1.10, 1.90, 3.62, 6.70, 13.08, 25.90, 51.52, 60.31, 60.30초다(출력 366~377행). 열한 번째부터 60초쯤에서 더 늘지 않는다.

**끝난 까닭.** 컨테이너의 로그는 `Error: Could not download model artifacts`이고 원인의 끝이 `dns error`, `failed to lookup address information: Temporary failure in name resolution`이다(출력 397~404행). 모델을 내려받으려다 이름 풀기에 실패해 끝난 것이다.

**요청의 결과.**

| 요청이 도는 동안의 프로세스 | 건수 | 이름 풀기 | `httpx.get`의 결과 | 걸린 시간 | 출력 |
|---|---|---|---|---|---|
| 떠 있음 | 11 | 성공 | `httpx.ConnectError: [Errno 111] Connection refused` | 0.007~0.011초 | 350행 |
| 내려가 있음 | 259 | 실패. `socket.gaierror`, 번호 -3 | `httpx.ConnectError: [Errno -3] Temporary failure in name resolution` | 0.007~0.016초 | 349행 |

요청 도중에 상태가 바뀐 것(걸침)과 가르지 못한 것은 0건이다(출력 344행). 직전에 읽은 `Status`로 세어도 같다. 직전이 `restarting`인 259건은 모두 이름 풀기 실패이고, 직전이 `running`인 11건은 모두 연결 거부다(출력 346~347행). 떠 있음 11건은 뜬 뒤 0.54~0.75초에 보낸 요청이고(출력 350행), 내려가 있음 259건은 끝난 뒤 0.72~59.82초에 보낸 요청이다(출력 349행).

틈이 60초쯤에 이른 뒤로는 한 주기 60.9초쯤(돈 시간 0.59초와 틈 60.31초. 출력 376행) 가운데 떠 있는 때가 0.6초쯤이다. 100분의 1쯤이다(출력의 값으로 셈한 것이다).

### 2. 멈춘 서비스

조건: 회차 1 바로 뒤에 `docker compose stop embedding`을 쳤다(출력 424~427행). 컨테이너는 `Status=exited RestartCount=13 ExitCode=1`이다(출력 429~431행).

3건 모두 이름 풀기 실패(`socket.gaierror`, 번호 -3)이고 `httpx.ConnectError: [Errno -3] Temporary failure in name resolution`이다. 걸린 시간은 0.007초다(출력 432~433행).

### 3. 한 번도 만들지 않은 서비스

조건: `reranker`는 프로필 뒤에 있어 컨테이너가 0개다(출력 439행).

3건 모두 회차 2와 같은 오류이고 0.007~0.014초 걸렸다(출력 441~445행).

### 4. 관리자 페이지

조건: `embedding`은 멈춰 있고 `admin`, `postgres`는 떠 있다(출력 448행). 요청은 `client`에서 보냈다.

| 관리자 페이지의 상태 | 주소 | 이름 풀기 | `httpx.get`의 결과 | 걸린 시간 | 출력 |
|---|---|---|---|---|---|
| 떠 있음 | `http://admin:3000/login` | 성공 | `status=200 location=(none)` | 0.010초 | 450~452행 |
| 떠 있음 | `http://admin:3001/`(듣지 않는 포트) | 성공 | `httpx.ConnectError: [Errno 111] Connection refused` | 0.007초 | 454~458행 |
| `pause` 뒤(`Status=paused`) | `/login` | 성공 | `httpx.ReadTimeout: timed out` | 5.011~5.016초 | 466~470행 |
| `unpause` 뒤 | `/login` | 성공 | `status=200 location=(none)` | 0.010초 | 475~477행 |
| `stop` 뒤(`Status=exited ExitCode=143`) | `/login` | 실패. 번호 -3 | `httpx.ConnectError: [Errno -3] Temporary failure in name resolution` | 0.007~0.011초 | 486~490행 |
| `rm -sf` 뒤(컨테이너 0개. 출력 503행) | `/login` | 실패. 번호 -3 | 위와 같다 | 0.007초 | 505~509행 |

원인 사슬은 셋이다. 연결 거부는 `__cause__` 사슬이 `httpcore.ConnectError`에서 끝나고 `__context__`까지 따라가면 `ConnectionRefusedError(errno=111)`에 닿는다(출력 458행). 시간 초과는 `httpcore.ReadTimeout`에서 끝나고 `__context__`까지 따라가면 `TimeoutError`에 닿는다(출력 470행). 이름 풀기 실패는 `httpcore.ConnectError`에서 끝나고 `__context__`까지 따라가면 `socket.gaierror(errno=-3)`에 닿는다(출력 490행).

### 5. 데이터베이스

조건: `admin`은 지워졌고 `embedding`은 멈춰 있다(출력 512행). `client`에서 `psycopg.connect("postgresql://rag:<비밀번호>@postgres:5432/rag", connect_timeout=5)`를 불렀다.

| 데이터베이스의 상태 | 결과 | 걸린 시간 | 출력 |
|---|---|---|---|
| 떠 있음 | 성공. `server_version=180006 select_1=(1,)` | 0.008~0.019초 | 514~518행 |
| 떠 있음, 듣지 않는 포트 5433 | `psycopg.OperationalError: connection failed: connection to server at "172.20.0.3", port 5433 failed: Connection refused Is the server running on that host and accepting TCP/IP connections?` | 0.001~0.010초 | 520~524행 |
| 떠 있음, 틀린 비밀번호 | `psycopg.OperationalError: connection failed: connection to server at "172.20.0.3", port 5432 failed: FATAL: password authentication failed for user "rag"` | 0.006초 | 526~530행 |
| `pause` 뒤(`Status=paused`) | `psycopg.errors.ConnectionTimeout: connection timeout expired` | 5.001~5.002초 | 538~542행 |
| `unpause` 뒤 | 성공 | 0.007초 | 547~549행 |
| `stop` 뒤(`Status=exited ExitCode=0`) | `psycopg.OperationalError: failed to resolve host 'postgres': [Errno -3] Temporary failure in name resolution` | 0.001~0.021초 | 558~562행 |

실패한 12건 모두 `__cause__` 사슬이 없고, 예외의 글, `repr`, traceback에 넘긴 비밀번호(48자)가 실리지 않았다(출력 524행, 530행, 542행, 562행). 틀린 비밀번호의 경우에 본 것은 넘긴 틀린 값이다. 표의 글은 이어진 공백과 줄바꿈을 빈칸 하나로 바꿔 찍은 것이다(`run.py`의 `flat`).

### 6. 한 번 띄워 치는 컨테이너

조건: `embedding`과 `postgres`는 멈춰 있고 `admin`은 지워져 있다(출력 567행). `admin`을 다시 띄운 뒤(출력 568~569행) `docker compose run --rm --no-deps -T client python …`으로 컨테이너를 띄워 그 안에서 요청했다. 그 컨테이너는 `rag-diag-probe-c8a2af84-client-run-93021322461a`이고 네트워크 `rag-diag-probe-c8a2af84_default`에 붙어 있다(출력 573행). 호스트 이름이 `00af1945bbb4`로(출력 571행) 회차 1~5의 `client`(`57c9a10aa61e`. 출력 54행)와 다른 컨테이너다.

- 떠 있는 `admin`: 이름이 풀렸고 `status=200 location=(none)`이다(출력 576~578행).
- 다시 뜨기를 되풀이하는 `embedding`: `docker compose up -d --no-deps embedding`으로 멈춘 컨테이너를 다시 띄우고(출력 579~582행) 15번 요청했다(출력 584~598행). 떠 있음 4건은 모두 `[Errno 111] Connection refused`이고(출력 606행), 내려가 있음 11건 가운데 10건은 `[Errno -3] Temporary failure in name resolution`이다(출력 605행). 나머지 1건은 컨테이너가 끝난 뒤 0.02초에 보낸 요청이고 이름이 풀린 채 연결 거부를 받았다(출력 604행).
- 다시 띄우자 `RestartCount`가 처음부터 다시 세어졌고(첫 요청 직전 1, 마지막 요청 직후 7. 출력 616행) 틈도 1초쯤부터 다시 늘었다(1.03, 0.96, 0.97, 1.10, 1.88, 3.55초. 출력 608~613행).

### 7. 덧붙임. 바깥으로 나가는 길이 있는 네트워크에도 붙은 컨테이너

조건: `client-ext`와 `client-deaddns`는 내부 네트워크에 더해 바깥으로 나가는 길이 있는 네트워크 `outside`에도 붙는다(`Internal=false`. 출력 631행). `client-deaddns`는 바깥 DNS를 답하지 않는 주소 `192.0.2.53`으로 받았다(출력 718행). `embedding`은 내부 네트워크에만 붙은 채 멈춰 있고(`RestartCount=7`. 출력 656행) `admin`은 떠 있다(출력 634행).

| 요청하는 컨테이너 | 대상 | 이름 풀기 | `httpx.get`의 결과 | `httpx.get`에 걸린 시간 | 출력 |
|---|---|---|---|---|---|
| `client-ext` | 떠 있는 `admin` | 성공 | `status=200 location=(none)` | 0.016초 | 652~654행 |
| `client-ext` | 멈춘 `embedding` | 실패. `socket.gaierror`, 번호 -2 | `httpx.ConnectError: [Errno -2] Name or service not known` | 3.288~3.307초 | 656~660행 |
| `client-ext` | 만들지 않은 `reranker` | 실패. 번호 -2 | 위와 같다 | 3.299~3.312초 | 662~666행 |
| `client-deaddns` | 떠 있는 `admin` | 성공 | `status=200 location=(none)` | 0.014초 | 725~727행 |
| `client-deaddns` | 멈춘 `embedding` | 실패. 번호 -3 | `httpx.ConnectError: [Errno -3] Temporary failure in name resolution` | 8.009~8.019초 | 729~733행 |
| `client-deaddns` | 만들지 않은 `reranker` | 실패. 번호 -3 | 위와 같다 | 8.015~8.031초 | 735~739행 |

앞에 따로 부른 `socket.getaddrinfo`도 `client-ext`에서 3.279~3.306초(출력 662~664행), `client-deaddns`에서 8.003~8.005초 걸렸다(출력 735~737행). 떠 있는 서비스의 이름은 두 컨테이너 모두 곧바로 풀렸다.

`client-ext`에서는 `embedding`을 다시 띄워 다시 뜨기를 되풀이하게 하고 12번 더 요청했다(출력 672~683행). 12건 모두 이름 풀기 실패(번호 -2)이고 `httpx.get`에 3.284~3.334초 걸렸다(출력 686행, 688~689행). 요청 줄 하나가 7초쯤 걸려 컨테이너가 떠 있는 0.6초쯤에 걸린 요청이 없다. 5건은 요청 도중에 컨테이너의 상태가 바뀌었는데도(걸침) 결과가 같았다(출력 688행). 이 묶음의 "컨테이너가 뜨고 끝난 때" 목록(출력 691~696행)은 읽은 뜸이 6개인데 `RestartCount`는 1에서 10으로 늘었다(출력 697~698행). 읽지 못한 뜸이 있으므로 그 목록의 "다음에 뜰 때까지"는 틈으로 읽지 않는다.

### 7-1. 덧붙임. 같은 요청을 `httpx.AsyncClient(timeout=5)`로

조건: 회차 7 바로 뒤다. `embedding`은 멈춰 있고(`RestartCount=10`. 출력 758행) `admin`은 떠 있다(출력 744행). 요청은 `asyncio.run` 안에서 `httpx.AsyncClient(timeout=5)`의 `get`으로 보냈다. 줄에는 "비동기 요청"으로 찍힌다. 아래 표의 걸린 시간은 `asyncio.run`이 돌아올 때까지를 잰 값이다.

| 요청하는 컨테이너 | 대상 | 결과 | `__context__`까지 따라간 사슬 | 걸린 시간 | 출력 |
|---|---|---|---|---|---|
| `client` | 떠 있는 `admin`의 `/login` | `status=200 location=(none)` | 해당 없음 | 0.075초 | 748~750행 |
| `client` | 떠 있는 `admin`의 듣지 않는 포트 3001 | `httpx.ConnectError: All connection attempts failed` | `httpcore.ConnectError <- OSError <- ConnectionRefusedError(errno=111)` | 0.016~0.021초 | 752~756행 |
| `client` | 멈춘 `embedding` | `httpx.ConnectError: [Errno -3] Temporary failure in name resolution` | `httpcore.ConnectError <- socket.gaierror(errno=-3)` | 0.015~0.036초 | 758~762행 |
| `client` | 만들지 않은 `reranker` | 위와 같다 | 위와 같다 | 0.012~0.022초 | 764~768행 |
| `client` | `pause`한 `admin` | `httpx.ReadTimeout`. 글이 비어 있다(출력의 `(empty)`) | `httpcore.ReadTimeout <- TimeoutError <- asyncio.exceptions.CancelledError` | 5.012~5.020초 | 773~777행 |
| `client` | `unpause`한 뒤의 `admin` | `status=200 location=(none)` | 해당 없음 | 0.012초 | 782~784행 |
| `client-ext` | 멈춘 `embedding` | `httpx.ConnectError: [Errno -2] Name or service not known` | `httpcore.ConnectError <- socket.gaierror(errno=-2)` | 3.297~3.340초 | 838~842행 |
| `client-deaddns` | 멈춘 `embedding` | `httpx.ConnectTimeout`. 글이 비어 있다 | `httpcore.ConnectTimeout <- TimeoutError <- asyncio.exceptions.CancelledError` | 8.010~8.031초 | 848~852행 |

`client`에서 `embedding`을 다시 띄워 다시 뜨기를 되풀이하게 하고 20번 요청했다(출력 790~809행). 떠 있음 3건과 걸침 1건은 `httpx.ConnectError: All connection attempts failed`이고(출력 815행, 817행) 내려가 있음 16건은 `httpx.ConnectError: [Errno -3] Temporary failure in name resolution`이다(출력 816행).

`httpx.get`과 달라진 것은 셋이다. 연결 거부의 글이 `All connection attempts failed`가 되고 사슬에 `OSError`가 하나 더 낀다. 시간 초과의 글이 비고 사슬 끝에 `asyncio.exceptions.CancelledError`가 붙는다. 바깥 DNS가 답하지 않을 때의 예외가 `httpx.ConnectError`에서 `httpx.ConnectTimeout`으로 바뀐다. 이름 풀기 실패의 종류와 글, `__cause__` 사슬이 `httpcore`의 예외에서 끝나는 것은 그대로다.

### 8. 치우기

`docker compose -p rag-diag-probe-c8a2af84 -f compose.yaml down -v --remove-orphans --timeout 5`가 종료 코드 0으로 끝났고(출력 857~858행), 이름에 `rag-diag-probe`가 든 컨테이너, 볼륨, 네트워크가 0개다(출력 859~861행).

## 과제와 다르게 한 것

- 요청마다 `docker compose exec`를 새로 치지 않았다. `docker compose exec -T client python -c …` 한 번으로 띄운 파이썬이 표준 입력으로 명령을 한 줄씩 받아 그때마다 요청 하나를 보낸다. `exec`를 새로 띄우는 시간 때문에 1초 간격을 지키기 어렵고, 직전에 읽은 상태와 요청 사이가 벌어지기 때문이다. `httpx.get`은 부를 때마다 연결을 새로 맺는다.
- 회차 1의 요청을 90번이 아니라 270번 보냈다. 다시 뜨기까지의 틈이 60초쯤에서 멈추는 것을 보려는 것이다.
- 요청 직전의 상태에 더해 직후의 상태도 읽었고, 다시 뜨기를 되풀이하는 묶음은 직후에 읽은 뜬 때와 끝난 때를 요청 시각과 견주어 요청이 도는 동안 프로세스가 떠 있었는지를 갈랐다. `__cause__` 사슬에 더해 `__context__`까지 따라간 사슬도 찍었다.
- 회차 6에서 `embedding`은 한 번이 아니라 다시 띄운 뒤 15번 요청했다. 멈춘 `embedding`에 한 번만 보내는 요청은 하지 않았다. 멈춘 서비스가 `run` 컨테이너에서 어떻게 보이는지는 따로 재지 않았다.
- 데이터베이스는 상태마다 3번, `unpause` 뒤에 1번 붙어 봤다. 관리자 페이지도 `unpause` 뒤에 1번 요청했다.
- 과제에 없던 것을 덧붙여 쟀다. 회차 5의 듣지 않는 포트와 틀린 비밀번호, 회차 7 전체, 회차 7-1 전체다.
- `compose.yaml`에 과제에 없던 서비스가 넷 있다. 볼륨의 소유를 바꾸고 모양을 찍는 `prepare`, 프로필 뒤에 두어 만들지 않는 `reranker`, 회차 7과 7-1이 쓰는 `client-ext`와 `client-deaddns`다. 네트워크 `outside`도 그 둘이 쓴다. 이미지를 쓰는 서비스마다 `pull_policy: never`를 붙였다.

## 알아 둘 것

- 회차 1의 임베딩 서버가 끝난 까닭은 모델을 내려받지 못한 것이다. 바깥으로 나가는 길이 있는 설치에서는 사용자 번호 10001이 가진 빈 모델 폴더로도 첫 시작이 모델을 내려받아 뜬다고 기능 계획(`.scratch/diag-bundle/plan.md`)이 적고 있다. 이 프로브가 잰 것은 바깥으로 나가는 길이 없는 경우다.
- 다시 뜨기까지의 틈이 두 배쯤씩 늘다 60초쯤에서 멈추는 것은 Docker의 재시작 정책이 틈을 0.1초에서 두 배씩 늘리고 1분에서 멈춘다는 설명과 맞는 것으로 본다(어림. 그 문서를 이 세션에서 다시 읽지 않았다. 잰 틈에는 컨테이너를 띄우는 시간이 들어 있다).
- 요청 건수의 비율은 시간의 비율이 아니다. 회차 1의 "떠 있음"은 모두 뜬 뒤 0.54~0.75초에 보낸 요청이다. 컨테이너가 뜨는 동안에는 직전 상태를 읽는 `docker inspect`가 기다렸다가 답하는 것으로 본다(어림).
- 내부 네트워크에서 이름 풀기 실패가 곧바로 나는 것은 Docker의 내장 DNS(`127.0.0.11`)가 모르는 이름을 바깥으로 넘기지 않고 실패를 답하기 때문으로 본다(어림). `client-ext`의 3.3초는 Docker Desktop과 이 PC의 바깥 DNS가 이름 `embedding`을 모른다고 답하기까지의 시간으로 본다(어림). 리눅스 서버에서는 그 서버의 DNS에 따라 다를 것이다. `client-deaddns`의 8.0초가 어떤 기다림의 합인지는 확인하지 않았다.
- 한도 시간 5초가 이름 풀기를 막지 못한 까닭은 `socket.getaddrinfo`가 끝날 때까지 기다리는 호출이기 때문으로 본다(어림). `httpx.AsyncClient`는 5초에 시간 초과를 정했더라도 이름 풀기가 끝난 8초 뒤에야 돌아온 것으로 본다(어림. 예외가 `ConnectTimeout`이고 `asyncio.run`이 돌아오기까지 8.0초였다는 것만 쟀다). 이 프로브의 타이머는 `asyncio.run` 전체를 재므로 예외가 난 때와 이벤트 루프가 닫힌 때를 가르지 못한다(PR 봇 CodeRabbit이 짚었다, 2026-12-14). 스크립트는 고치지 않았다. 출력의 칸이 바뀌면 커밋한 출력과 어긋나기 때문이다. 다시 돌릴 때는 `fetch` 안에서 예외가 난 때를 따로 찍는다.
- 컨테이너가 끝난 직후에는 잠깐 이름이 풀린 채 연결 거부가 난다. 회차 6에서 끝난 뒤 0.02초에 보낸 요청 1건이 그랬다(출력 604행). 내부 네트워크에서 끝난 뒤 0.66초가 지나 보낸 요청은 모두 이름 풀기 실패다(출력 349행, 605행, 816행). 그 사이의 어느 때에 바뀌는지는 재지 않았다.
- `pause`한 컨테이너는 `docker inspect`의 건강 상태가 곧바로 `unhealthy`로 읽혔고(출력 466행), `unpause` 직후에도 `unhealthy`였다(출력 475행).
- 다른 프로브의 출력과 맞는 것이 하나 있다. `.scratch/backup-upgrade/probes/standalone-bundle/run_out.txt` 486행은 단독 설치의 구성(내부 네트워크가 아니다)에서 멈춘 `postgres`에 붙을 때 `failed to resolve host 'postgres': [Errno -2] Name or service not known`을 찍었다. 회차 7의 `client-ext`가 본 번호 -2와 같다.
- 요청을 보낸 때는 컨테이너 안의 시계이고 뜬 때와 끝난 때는 Docker 엔진이 적은 시각이다. 둘이 같은 시계라고 보고 견주었다(Docker Desktop의 한 가상 기계 안이다. 어림).

## 재지 않은 것

- 리눅스 서버에서 돌린 것이 아니다(Windows Docker Desktop). 바깥으로 나가는 길이 있는 네트워크에서 이름 풀기 실패에 걸리는 시간은 이 PC의 값이다.
- 제품의 서버 프로세스나 진단 묶음의 코드가 보낸 요청이 아니다. 제품이 쓰는 설정(`RAG_TEI_TIMEOUT_SECONDS`)이 아니라 한도 시간 5초로 쟀고, `httpx.AsyncClient`는 요청마다 새로 만들었다. 오래 열어 둔 클라이언트가 맺어 둔 연결로 보내는 요청은 재지 않았다.
- 데이터베이스는 동기 `psycopg.connect`만 쟀다. 비동기 접속(`psycopg.AsyncConnection`)과 SQLAlchemy를 거친 접속이 내는 예외는 재지 않았다. 지운 데이터베이스 컨테이너, 바깥으로 나가는 길이 있는 네트워크에서의 데이터베이스도 재지 않았다.
- 비밀번호가 실리는지는 네 가지 실패의 글, `repr`, traceback에서만 봤다. 다른 실패(예: TLS 오류, 없는 데이터베이스 이름)와 로그에 찍히는 다른 글은 보지 않았다.
- 임베딩 서버가 뜬 뒤 0.5초가 되기 전에 보낸 요청은 없다. 그때 이름이 풀리는지는 재지 않았다.
- 임베딩 서버가 다시 뜨기를 되풀이하는 다른 까닭은 재지 않았다. 모델 폴더를 쓸 수 없는 경우, 메모리가 모자란 경우, 모델을 올리는 데 오래 걸려 한동안 떠 있다가 끝나는 경우다. 떠 있는 시간이 길면 연결 거부를 받는 요청의 몫이 달라진다.
- 모델이 든 폴더로 정상으로 뜬 임베딩 서버의 `/health`는 재지 않았다. 모델을 올리는 동안의 응답도 재지 않았다.
- GPU용 임베딩 서버 이미지, 프로필을 켠 `reranker`는 재지 않았다.
- 프록시와 작업자는 띄우지 않았다. 관리자 페이지 컨테이너가 서버에 닿는지도 재지 않았다.
- 루트 없는 Docker, 사용자가 DNS 설정을 바꾼 Docker, IPv6를 켠 네트워크, amd64가 아닌 아키텍처는 재지 않았다.
