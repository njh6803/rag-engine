# rag-engine 단독 설치 안내

이 문서는 서버 한 대에 rag-engine을 올리는 운영자를 위한 안내입니다. 묶음을 푼 폴더 안에서 아래 순서대로 따라 하면 환경 변수 파일과 인증서와 모델 폴더를 채워 띄우고, 떴는지 확인하고, 첫 인증 토큰을 내고, 문서를 넣고, MCP 클라이언트로 검색할 수 있습니다.

rag-engine은 여러 곳의 문서를 모아 색인하고 검색까지 맡는 서버입니다. 답을 만들지는 않습니다. MCP를 쓰는 클라이언트가 이 서버에 접속해 문서를 검색합니다.

## 1. 시작하기 전에

### 보증하는 환경

- 리눅스 x86-64 서버의 Docker Engine 28.3.3 이상과 Docker Compose 2.20.2 이상입니다. Compose는 상태 확인의 짧은 확인 간격(`start_interval`)을 받는 2.20.2부터입니다. GPU는 필요 없습니다. 임베딩 서버와 리랭커는 CPU 이미지로 뜹니다.
- 측정은 Engine 29.9.2와 Compose 5.6.1에서만 했습니다. 최소 버전(Engine 28.3.3, Compose 2.20.2)에서는 재지 않았습니다. 이 안내에서 "개발 PC"는 그 측정과 명령 시험을 한 Windows PC(Docker Desktop)를 말합니다. 리눅스 서버에서는 달라질 수 있는 값(폴더 크기, 파일 소유)을 재지 않았습니다.
- 범위 밖입니다: Podman, ARM 서버, GPU 이미지로 바꾸는 설치.
- rootless 모드의 Docker와 사용자 네임스페이스 재매핑(`userns-remap`)에서는 컨테이너의 uid·gid가 호스트의 같은 번호와 대응하지 않습니다. 3-2와 3-3이 정한 소유(101, 10001)가 컨테이너 안에서 읽히지 않아 컨테이너가 시작에서 끝날 수 있습니다(재지 않았습니다). 이 두 모드는 보증하는 환경이 아닙니다.

### 서버의 메모리

메모리는 기준 32GB, 최소 16GB입니다. 임베딩 서버와 리랭커를 모두 띄우고 PostgreSQL까지 함께 도는 설치의 값입니다. 검색 저장소(Qdrant)는 조각 102,193개를 담았을 때 채운 직후 852~918MiB, 검색을 한 뒤 654~732MiB를 썼습니다(두 번 채워 손으로 본 값입니다). 개발 PC에서 임베딩 서버는 뜬 직후 약 6.6GiB를 썼고 검색 부하 중에는 최대 7497MiB까지 올랐습니다(`--max-batch-tokens 4096`으로 띄운 값입니다. compose가 같은 값으로 띄웁니다). 리랭커는 9절에 따로 적었습니다.

### 서버 이름과 포트

- 클라이언트가 접속할 서버 이름(DNS 이름)이 필요합니다. 이 안내는 `rag.example.com`으로 적습니다. 이름은 3-1의 `RAG_ALLOWED_HOSTS`와 3-2의 인증서에 들어갑니다.
- 서버 방화벽에서 열 포트는 둘입니다. API 포트(MCP 클라이언트와 수집 API, 관리 API. 기본 443)와 관리 포트(관리자 페이지, 기본 8443)입니다. 80은 열지 않으며 HTTP를 HTTPS로 넘기는 응답도 없습니다. 서버에서 두 포트가 비어 있어야 합니다. 다른 프로그램이 쥐고 있으면 프록시가 뜨지 못합니다. 443을 다른 프로그램이 쓰는 기계에서는 API 포트의 번호를 바꿉니다(3-1).
- 관리 포트는 사람이 브라우저로 로그인하는 문입니다. 그 포트에 닿을 수 있는 주소를 운영자가 쓰는 기계로 좁히기를 권합니다. 서버 기계 안에서만 쓰면 열리는 범위를 서버 기계 안으로 닫습니다(15절). 원격에서 좁힐 때 `ufw` 같은 호스트 방화벽에 기대면 안 됩니다. Docker가 연 포트는 그 규칙을 지나쳐 갈 수 있다고 Docker 문서가 설명하고(이 저장소에서 재지 않았습니다), 이 저장소의 안내는 그 경우를 따로 다루지 않습니다. Docker 트래픽에 걸리는 필터(`iptables`의 `DOCKER-USER` 체인)나 서버 앞의 네트워크 장비로 닿는 주소를 좁힙니다. MCP 클라이언트와 프로그램은 API 포트만 씁니다.
- 서버, 작업자, 관리자 페이지 컨테이너, PostgreSQL, Qdrant(검색 저장소), 임베딩 서버는 밖으로 포트를 열지 않습니다.

## 2. 묶음 풀기

릴리스에서 받은 `rag-engine-<번호>.tar.gz`를 서버에서 풉니다. 풀면 같은 이름의 폴더가 하나 나옵니다. 이 안내의 명령은 모두 그 폴더 안에서 칩니다.

```bash
tar xzf rag-engine-<번호>.tar.gz
cd rag-engine-<번호>
```

폴더에는 아래가 있습니다.

- `compose.yaml`: 고치지 않습니다(8절).
- `.env.example`: 환경 변수 파일의 틀입니다. 이미지 이름공간과 번호는 채워져 있습니다.
- `proxy/`: 프록시 설정입니다(`nginx.conf`, `site.conf`). 처음에는 고치지 않습니다.
- `tls/`: 인증서와 키를 두는 폴더입니다. 안의 `README.txt`가 파일 이름과 권한을 적습니다.
- `models/`: 모델 폴더를 두는 자리입니다. 안의 `README.txt`가 내려받기와 옮기는 법을 적습니다.
- `sources/`: 서버 폴더의 문서를 가져오는 원천 폴더입니다. 안의 `README.txt`가 쓰는 법을 적습니다(6절).
- `README.md`: 이 문서입니다.

## 3. 채우기

### 3-1. 환경 변수 파일

```bash
cp .env.example .env
chmod 600 .env
```

`.env`에는 비밀 값이 들어갑니다. 운영자만 읽을 수 있게 두십시오(위의 `chmod 600 .env`). 아래 칸을 채웁니다.

- `RAG_ALLOWED_HOSTS`: 서버 이름입니다. 클라이언트가 접속하는 이름을 쉼표로 적습니다(예: `rag.example.com`). 서버는 이 목록에 없는 이름으로 온 요청을 421로 거절합니다.
- `POSTGRES_PASSWORD`: 데이터베이스 비밀번호입니다. 데이터베이스 주소에 들어가므로 깨지지 않는 16진수로 만듭니다.

```bash
openssl rand -hex 24
```

- `QDRANT_API_KEY`: 검색 저장소(Qdrant)의 비밀 키입니다. 서버, 작업자, Qdrant 컨테이너가 같은 값을 씁니다. 공백이나 한글처럼 HTTP 머리에 실을 수 없는 글자를 넣으면 서버가 뜨지 않으므로 16진수로 만듭니다.

```bash
openssl rand -hex 32
```

세 칸이 비어 있으면 컨테이너를 하나도 띄우지 않고 무엇이 없는지 적은 문구로 멈춥니다. `RAG_ENGINE_NAMESPACE`와 `RAG_ENGINE_VERSION`은 묶음을 만든 릴리스의 값이 이미 적혀 있으므로 고치지 않습니다. 번호는 업그레이드할 때만 바꿉니다(14절).

Qdrant는 운영자가 직접 만질 일이 없는 컨테이너입니다. 비밀 키를 바꾸려면 `.env`의 `QDRANT_API_KEY`를 새 값으로 고치고 `docker compose up -d`를 칩니다. Qdrant, 서버, 작업자가 새 키로 다시 만들어집니다.

compose는 서버와 작업자에게 안쪽 네트워크의 `http` 주소를 줍니다. 이 주소로 오가는 키와 검색 벡터는 암호화되지 않습니다. 안쪽 네트워크는 이 compose의 컨테이너만 쓰고 밖에 열지 않습니다.

서버 설정(`RAG_`로 시작하는 환경 변수)을 바꾸려면 compose를 고치지 않고 `.env`에 줄을 더합니다. 서버, 작업자, 마이그레이션 컨테이너가 `.env`를 통째로 받습니다. 다만 `RAG_BACKUP_DIR`, `RAG_DATABASE_URL`, `RAG_DATA_DIR`, `RAG_DEFAULT_EMBEDDING_URL`, `RAG_QDRANT_API_KEY`, `RAG_QDRANT_URL`, `RAG_SOURCES_DIR`은 compose가 정하므로 `.env`에 적어도 compose의 값이 이깁니다. 서버 폴더를 바꾸려면 `RAG_SOURCES_DIR`이 아니라 `RAG_ENGINE_SOURCES_DIR`을 적습니다(6절).

청킹 값(`RAG_DEFAULT_CHUNKING_STRATEGY`, `RAG_DEFAULT_CHUNK_TOKENS`, `RAG_DEFAULT_CHUNK_OVERLAP_TOKENS`)과 최소 점수 값(`RAG_DEFAULT_MIN_SCORE`)은 처음 설치할 때만 쓰입니다. 기본 지식베이스를 처음 만들 때 그 값을 적으며, 그 뒤에는 `.env`를 고치고 다시 띄워도 바뀌지 않습니다. 그 뒤에는 관리자 페이지의 지식베이스 화면에서 지식베이스마다 고칩니다(6절의 "그룹과 지식베이스"). 임베딩 서버와 리랭커 서버의 값은 다릅니다. `.env`와 compose가 정하는 값이 늘 이기고, 마이그레이션이 돌 때마다 지식베이스에 다시 적습니다(리랭커 값은 "리랭커 사용"이 켜진 지식베이스에만 적습니다).

올리는 파일의 크기 상한(`RAG_MAX_UPLOAD_MB`, 기본 100)을 올리는 설치는 `.env`의 `RAG_ENGINE_SERVER_TMP_SIZE`도 함께 올립니다. 서버는 1MiB를 넘는 파일을 받는 동안 임시 파일을 `/tmp`에 두는데, 그 자리의 크기가 기본 1GiB로 막혀 있기 때문입니다. 이 자리는 메모리에 잡히므로 올린 만큼 서버 메모리를 더 씁니다. 관리자 페이지 컨테이너도 같은 값을 읽습니다(15절의 "큰 파일을 올릴 때의 메모리"). `.env.example`에 주석 처리한 예시 줄이 있습니다. compose 파일을 고쳐서 올리지 마십시오. 업그레이드 때 새 `compose.yaml`로 바꾸면 그 고침이 사라집니다.

```bash
RAG_ENGINE_SERVER_TMP_SIZE=2g
RAG_MAX_UPLOAD_MB=200
```

관리자 페이지의 로그인이 이어지는 시간은 `.env`의 분 단위 정수 셋으로 바꿉니다. 적지 않으면 괄호 안의 값입니다. `.env.example`에 주석 처리한 예시 줄이 있습니다.

- `RAG_LOGIN_TOKEN_MINUTES`(1~15, 기본 5): 요청마다 싣는 짧은 로그인 증표의 수명입니다. 로그인을 끊어도 이미 받은 증표는 이만큼은 통할 수 있습니다.
- `RAG_LOGIN_IDLE_MINUTES`(5~1440, 기본 30): 쉬는 시간입니다. 로그인 상태를 마지막으로 이은 뒤 이만큼 지나면 다시 로그인해야 합니다.
- `RAG_LOGIN_TOTAL_MINUTES`(쉬는 시간~43200, 기본 480): 총 시간입니다. 로그인한 뒤 이만큼 지나면 쉬지 않았어도 다시 로그인해야 합니다.

증표의 수명은 쉬는 시간보다 짧아야 하고 총 시간은 쉬는 시간 이상이어야 합니다. 범위나 순서를 어기면 서버가 뜨지 않고 `설정 오류: …`로 까닭을 적습니다.

MCP 클라이언트와 프로그램이 부르는 API 포트는 `.env`의 `RAG_ENGINE_API_PORT`(기본 443)와 `RAG_ENGINE_API_BIND`(기본 `0.0.0.0`)로 바꿉니다. 번호 자리에는 1에서 65535까지의 수 하나를, 주소 자리에는 서버 기계의 IPv4 주소 하나를 적습니다. `localhost` 같은 이름은 적지 않습니다. 값을 비워 두면 적지 않은 것과 같습니다. 그래서 여는 주소를 비우면 닫히는 것이 아니라 모든 주소에서 열립니다. `0.0.0.0`과 `127.0.0.1`이 아닌 주소 하나를 적으면 그 주소로 부른 것만 받고, 서버 기계 안에서 `https://localhost`로 불러도 거부합니다. 바꾸는 법과 닫는 법은 15절에 있습니다.

관리자 페이지를 여는 포트는 `.env`의 `RAG_ENGINE_ADMIN_PORT`(기본 8443)와 `RAG_ENGINE_ADMIN_BIND`(기본 `0.0.0.0`)로 바꿉니다. 15절이 적습니다. 검색 지연의 기록을 지우는 기간은 `RAG_SEARCH_TIMING_RETENTION_DAYS`(기본 30)입니다. 검색에 걸린 시간만 남고 질문의 내용은 남지 않습니다. 검색 품질 평가의 평가 세트 하나에 담을 수 있는 질의의 수는 `RAG_EVALUATION_MAX_QUERIES`(기본 1000), 평가 결과의 보관 기간(일)은 `RAG_EVALUATION_RETENTION_DAYS`(기본 90)입니다.

### 3-2. 인증서와 키

프록시는 `tls/fullchain.pem`(인증서에 중간 인증서를 이어 붙인 것)과 `tls/privkey.pem`(키)을 읽습니다. 사내 인증 기관이나 공인 기관이 발급한 인증서도 같은 이름으로 두면 됩니다.

내 인증서가 없으면 시험 삼아 스스로 서명한 인증서를 만들어 먼저 띄워 볼 수 있습니다. 서버 이름은 3-1의 `RAG_ALLOWED_HOSTS`와 같은 이름으로 적습니다.

```bash
openssl req -x509 -newkey rsa:2048 -nodes -days 30 \
  -keyout tls/privkey.pem -out tls/fullchain.pem \
  -subj "/CN=rag.example.com" \
  -addext "subjectAltName=DNS:rag.example.com,DNS:localhost,IP:127.0.0.1"
```

스스로 서명한 인증서는 MCP 클라이언트가 믿지 않아 접속에 실패하거나 경고가 뜹니다. 클라이언트가 그 인증서를 믿게 하는 방법은 클라이언트마다 달라 이 안내가 적지 않습니다. 공개하기 전에는 실제 인증서로 바꾸십시오.

어느 쪽이든 키 파일의 소유와 권한을 아래처럼 맞춥니다. 프록시는 uid 101로 돌기 때문에 `root`만 읽는 키(`root:root`, 0600)는 읽지 못해 프록시가 시작하지 못합니다. 키의 주인은 root로 두고 그룹 101에 읽기만 엽니다(0640).

```bash
sudo chown root:101 tls/privkey.pem
sudo chmod 640 tls/privkey.pem
```

인증서는 시간이 지나면 만료됩니다. 갱신은 운영자가 합니다. 새 파일을 같은 이름으로 `tls/`에 둔 뒤, 새 키 파일에도 위의 `chown`과 `chmod`를 다시 치고 10절의 두 명령으로 프록시가 새 파일을 읽게 하십시오.

### 3-3. 모델 폴더

임베딩 서버는 첫 시작에 모델을 내려받아 `models/embedding/`에 둡니다. 묶음에는 이 폴더가 없으므로 띄우기 전에 만들어 uid 10001에게 줍니다.

```bash
mkdir -p models/embedding
sudo chown -R 10001:10001 models
```

임베딩 서버는 uid 10001로 돕니다. 폴더를 미리 만들지 않으면 Docker가 root의 폴더로 만들고, 그러면 임베딩 서버가 모델을 쓰지 못해 `Permission denied`로 끝납니다. 폴더가 있어도 root의 것이면 같은 일이 납니다.

모델의 리비전(모델 저장소의 커밋 해시)은 고정하지 않습니다. 첫 시작이 그때의 최신을 받으므로 같은 모델 이름이라도 파일이 다를 수 있습니다. 시험한 리비전은 `BAAI/bge-m3`의 `5617a9f61b028005a4858fdac845db406aefb181`입니다. 내가 받은 리비전은 띄운 뒤에 읽습니다.

```bash
cat models/embedding/models--BAAI--bge-m3/refs/main
```

## 4. 띄우기와 확인

```bash
docker compose up -d --wait --wait-timeout 1800
```

처음에는 이미지를 받고, 임베딩 서버가 모델(약 2.2GiB)을 내려받으므로 몇 분이 걸립니다. 개발 PC에서 내려받기는 409초였고 느린 네트워크에서는 더 걸립니다. 모델이 이미 든 두 번째 시작부터는 건강해지는 대로 명령이 돌아옵니다.

첫 시작이 1800초를 넘기면 명령이 오류로 끝나고, 작업자는 임베딩 서버를 기다리며 뜨지 않은 채 남습니다. 임베딩 서버가 모델을 다 받아 건강해진 뒤(`docker compose logs embedding`으로 봅니다) 같은 명령을 다시 치십시오.

띄운 뒤에 상태를 봅니다.

```bash
docker compose ps
```

`postgres`, `qdrant`, `embedding`, `server`, `admin`, `proxy`가 `healthy`이고 `worker`가 `Up`이면 떴습니다. `admin`은 관리자 페이지 컨테이너이고, 건강 확인은 그 컨테이너가 내는 로그인 화면이 200인지만 봅니다. 서버에 닿는지는 보지 않습니다. 프록시는 `admin`의 건강을 기다리지 않고 뜹니다. 그래서 `admin`이 아직 뜨지 못했어도 API 포트는 열리고, 관리 포트만 502나 504로 답합니다. 작업자는 상태 확인이 없어서 `healthy`가 아니라 `Up`으로만 보입니다. 마이그레이션(`migrate`)은 한 번 돌고 끝나는 컨테이너라 이 목록에 나오지 않습니다. 끝난 컨테이너까지 보려면 `docker compose ps -a`를 치십시오. `migrate`가 `Exited (0)`이면 정상입니다. 프록시는 서버가 건강해진 뒤에 뜨고 TLS로 답해야 건강해지므로, 명령이 돌아온 직후 프록시가 바로 답합니다.

API 포트의 번호를 바꿨으면 이 안내에 나오는 주소에서 서버 이름 뒤에 `:<번호>`를 붙이십시오(예: `https://rag.example.com:9443/health`). 여는 주소를 `127.0.0.1`로 닫았으면 서버 기계에서 `https://localhost:<번호>`로 부르십시오(15절). 관리자 페이지의 주소(`:8443`이 붙은 주소)는 이 설정과 상관없이 그대로입니다.

서버 이름으로 접속되는지 봅니다. 응답은 200이어야 합니다. 스스로 서명한 인증서를 시험 삼아 쓸 때만 `-k`를 붙여 인증서 검사를 끕니다.

```bash
curl -sS -o /dev/null -w '%{http_code}\n' https://rag.example.com/health
```

## 5. 첫 인증 토큰

이 서버는 인증 없는 요청을 거절합니다. 첫 관리용 토큰은 서버 컨테이너에서 냅니다.

```bash
docker compose exec server rag-engine bootstrap-token
```

출력에 토큰이 한 번 나옵니다. 따로 보관하십시오. 이 토큰으로 수집 API와 관리 API를 부릅니다. 사람이 관리자 페이지로 들어가는 길은 토큰이 아니라 계정입니다(아래).

### 관리자 페이지의 첫 계정

관리자 페이지는 계정으로 로그인합니다. 첫 계정은 서버 컨테이너에서 만듭니다. 명령이 비밀번호를 두 번 묻습니다(입력이 화면에 보이지 않습니다). 계정 이름 자리에는 운영자가 쓸 이름을 적습니다.

```bash
docker compose exec server rag-engine create-system-admin <계정 이름>
```

이 계정은 시스템 관리자입니다. 이 명령은 시스템 관리자가 없을 때 그 이름으로 계정을 만듭니다. 비밀번호는 8자 이상 128자 이하이고 영문 대문자, 숫자, 특수문자가 각각 하나 이상 들어야 합니다. 맞지 않으면 종료 1로 끝나며 계정이 생기지 않습니다. 이 계정으로 로그인한 뒤 다른 운영자의 계정은 화면에서 만듭니다.

비밀번호를 잊었을 때도 같은 명령을 같은 이름으로 다시 칩니다. 비밀번호를 새로 정하고, 틀린 횟수와 잠금을 지우고, 그 계정의 로그인을 모두 끊습니다. 다른 이름으로 치면 아무것도 바꾸지 않고 종료 1로 끝납니다. 시스템 관리자가 아닌 운영자의 비밀번호는 시스템 관리자가 화면에서 새 링크를 만들어 줍니다.

브라우저로는 `https://rag.example.com:8443`(서버 이름과 관리 포트)을 엽니다. 번호를 바꿨으면 바꾼 번호입니다. 3-2에서 자체 서명 인증서를 썼다면 브라우저가 "연결이 비공개로 설정되어 있지 않습니다" 같은 경고를 보입니다. 인증서를 믿게 하지 않았다면 경고를 넘겨 들어갑니다. 로그인은 `https` 주소나 서버 기계 자신(`localhost`)에서만 됩니다. 묶음의 프록시는 TLS만 받으므로 `http://`로 열면 로그인 화면 대신 nginx의 오류 응답이 뜰 것으로 읽습니다(직접 열어 보지 않았습니다). TLS를 앞단에서 끝내는 자기 프록시 뒤에서 `http://`로 열면(서버 이름이든 IP 주소든) 로그인 화면이 알림을 보이고 로그인 단추를 누르지 못하게 합니다(화면 코드와 그 시험으로 확인했습니다).

로그인 증표를 서명하는 키는 처음 마이그레이션이 만들어 데이터베이스에 둡니다. 키가 샜다고 의심되면 바꿉니다. 이미 받은 짧은 증표는 도는 서버가 키를 다시 읽은 뒤부터 통하지 않지만, 브라우저는 갱신용 번호로 새 증표를 받아 로그인이 이어집니다. 모든 로그인을 끊는 명령이 아닙니다.

```bash
docker compose exec server rag-engine rotate-signing-key
```

도는 서버는 키를 다시 읽으면 길어야 10초 안에 새 키를 씁니다. 다시 읽지 못하는 동안은 옛 키를 쓰고 서버 로그에 경고를 남깁니다.

### 백업 예약 만들기

처음 띄운 설치에는 백업 예약이 없습니다. 예약이 하나도 켜져 있지 않으면 관리자 페이지의 대시보드가 경고를 보입니다. 위 계정으로 로그인해 왼쪽 메뉴의 "백업"을 열고(시스템 관리자만 열 수 있습니다) "예약 생성"을 눌러 예약을 하나 만드십시오. 예약의 이름, 일정, 보관 개수를 정합니다. 자세한 것은 16절에 있습니다.

## 6. 문서 넣기

### 그룹과 지식베이스

문서는 그룹 하나에 속하고, 지식베이스는 검색할 때 살펴볼 그룹을 모은 것입니다. 처음 설치하면 기본 그룹과 기본 지식베이스(둘 다 이름이 `default`)가 있고, 그룹을 적지 않고 넣은 문서는 기본 그룹에 들어갑니다. 문서를 나누어 검색하려면 관리자 페이지에서 "그룹" 메뉴의 "그룹 생성"으로 그룹을 만들고, "지식베이스" 메뉴의 "지식베이스 생성"으로 지식베이스를 만든 뒤, 지식베이스 화면의 "그룹 넣기"로 그룹을 넣습니다. 문서가 있는 그룹을 넣으면 그 문서들은 "수집 중"으로 보이다가, 색인이 끝난 문서부터 "성공"이 됩니다. 파일을 올릴 때는 올리기 창에서 그룹을 고릅니다.

MCP 검색, 수집 API, `ingest` 명령의 `--group`은 이름이 아니라 UUID를 받습니다. UUID는 그룹 화면과 지식베이스 화면의 제목 아래 "UUID 복사"로 복사합니다.

지식베이스의 이름, 설명, 리랭커 사용, 최소 점수 기본값은 지식베이스 화면의 "설정"에서 저장하면 바로 적용됩니다. 청킹(전략, 조각 크기, 겹침)을 고친 지식베이스는 재색인을 시작해야 새 값이 색인에 반영됩니다.

지식베이스를 삭제하거나 지식베이스에서 그룹을 빼면 그 조각은 검색에서 바로 빠집니다. 데이터베이스의 저장 공간이 비는 데는 몇 분이 걸릴 수 있습니다(조각이 많을수록 오래 걸립니다). 작업자가 뒤에서 조금씩 지우기 때문이며, 지운 뒤에도 PostgreSQL은 비운 자리를 다음 데이터에 다시 쓰므로 볼륨의 크기가 바로 줄지는 않을 수 있습니다.

### `ingest` 명령으로 한 번 넣기

서버의 폴더를 읽어 색인합니다. `<폴더>`는 서버 위의 문서 폴더의 절대 경로입니다.

```bash
docker compose run --rm -v <폴더>:/import:ro worker rag-engine ingest /import --wait
```

폴더는 읽기 전용으로 붙고, `--wait`는 색인이 끝날 때까지 기다립니다. 이 명령은 폴더를 한 번 넣고 끝납니다. 서버 폴더를 계속 따라가게 하려면 아래 "서버 폴더의 문서 가져오기"를 씁니다.

### 서버 폴더의 문서 가져오기

이 안내는 서버 기계에서 `/sources`에 붙는 폴더 하나를 "원천 폴더"라 하고, 그 아래에 원천마다 만드는 폴더를 "하위 폴더"라 부릅니다. 하위 폴더를 원천(문서를 가져오는 곳)으로 만들면, 서버가 그 폴더를 읽어 색인하고 일정에 따라 다시 읽어 바뀐 것을 따라갑니다. 폴더에서 지운 파일의 문서는 다음 동기화 뒤 검색에서 빠집니다. 읽는 파일은 PDF, DOCX, HWPX입니다. 심볼릭 링크는 따라가지 않고 목록에 넣지 않습니다.

#### 원천 폴더 만들기

서버 기계의 폴더 하나(원천 폴더)가 서버와 작업자 컨테이너의 `/sources`에 읽기 전용으로 붙습니다. 기본은 설치 폴더의 `sources/`입니다. 다른 폴더를 쓰려면 `.env`에 줄을 더하고 `docker compose up -d`로 서버와 작업자를 다시 만듭니다.

```bash
RAG_ENGINE_SOURCES_DIR=/srv/rag-sources
```

서버는 이 폴더를 읽기만 합니다. 쓰거나 지우지 않으므로 컨테이너가 이 폴더의 파일을 바꾸는 일은 없습니다. 원천마다 이 폴더 아래에 하위 폴더를 하나씩 만들고 그 안에 문서를 둡니다. 하위 폴더 안에 폴더를 더 두어도 됩니다. 다른 원천의 폴더와 겹치는 폴더로는 원천을 만들 수 없고, 409 `source_folder_overlap`으로 거절됩니다. 원천 폴더 바로 아래에 놓인 파일(`sources/README.txt` 같은 것)은 어느 원천에도 들지 않습니다.

아래 명령은 기본 폴더(설치 폴더의 `sources/`)를 쓴다고 보고 적었습니다. `RAG_ENGINE_SOURCES_DIR`로 다른 폴더를 골랐다면 명령 속 `sources`를 그 폴더로 바꿔 읽으십시오. 이 아래의 `chmod`와 `sudo mkdir`도 같습니다.

```bash
mkdir -p sources/regulations
cp <문서 파일들> sources/regulations/
```

서버와 작업자는 이미지가 정한 사용자(uid 10001)로 돕니다. 폴더는 그 사용자가 들어갈 수 있고(`755`) 파일은 읽을 수 있어야(`644`) 합니다. 읽지 못하면 연결 확인과 동기화가 `source_unreadable`로 끝납니다. 폴더를 만든 사용자가 아닌 다른 사용자의 파일이라면 모두 읽히게 엽니다.

```bash
chmod -R a+rX sources
```

이 명령은 서버 기계의 다른 계정도 그 문서를 읽을 수 있게 엽니다. 다른 계정이 있고 문서를 보여서는 안 되는 기계라면, uid 10001에게만 읽기 권한을 주도록 그룹이나 ACL로 정하십시오.

`sources/`가 없는 설치 폴더에서 이 기능이 없던 묶음으로 올라오면, Docker가 `sources/`를 root의 폴더로 만들어 둡니다. 그 아래에 하위 폴더를 만들 때 관리자 권한이 필요합니다.

```bash
sudo mkdir -p sources/regulations
```

이 폴더는 root 소유이므로 문서를 복사할 때도 `sudo cp <문서 파일들> sources/regulations/`처럼 `sudo`가 필요합니다. 컨테이너는 읽기만 하므로 이 폴더에 더 줄 권한은 없습니다.

공유 폴더(NFS, SMB)는 서버 기계에서 원천 폴더 아래의 하위 폴더 자리(예: `sources/regulations`)에 붙입니다. 서버를 띄우기 전에 붙이십시오. 서버 기계에서 공유 폴더를 읽기 전용(`ro` 옵션)으로 붙이면, 컨테이너 설정과 상관없이 그 폴더에는 쓰지 못합니다. 서버를 띄운 뒤에 붙였거나 떼었다 다시 붙였으면 컨테이너에는 새로 붙인 폴더가 보이지 않고 떼기 전의 내용이 그대로 보입니다(Docker Desktop의 리눅스 위에서 메모리 파일 시스템으로 공유 폴더를 흉내 내어 쟀고, 배포판 리눅스 서버와 실제 NFS·SMB 공유 폴더에서는 재지 않았습니다). 이때는 서버와 작업자를 다시 띄웁니다.

```bash
docker compose restart server worker
```

공유 폴더를 붙이는 자리에는 문서 파일을 두지 마십시오. 공유 폴더가 붙지 않은 동안 그 자리의 문서 파일이 목록의 전부가 되어, 나머지 문서가 목록에 없다는 이유로 다음 동기화에서 검색에서 빠집니다.

SMB 공유 폴더는 `hard` 옵션 없이 기본값(soft)으로 붙이십시오. 연결이 끊긴 `hard` 공유 폴더가 서버 기계의 커널을 오래 붙잡아 Docker 명령 일부가 멈춘 일이 한 번 있었습니다(원인이 `hard`인지 가르지 못했고 다시 일으켜 보지 않았습니다). 기본값에서는 막힌 읽기가 대부분 몇 분 안에 오류로 돌아왔습니다. 그 대신 치르는 값이 둘 있습니다. 기본값에서도 서버가 멈추기 전에 이미 열어 둔 파일의 읽기는 서버가 얼어 있는 동안 돌아오지 않았습니다. 목록을 받은 뒤에 연결이 끊기면, 바뀐 파일마다 읽기가 오류로 돌아올 때까지(재 보니 10초에서 4분 남짓) 기다린 뒤 그 파일을 실패로 세고 다음 파일로 가므로, 바뀐 파일이 많으면 그 동기화가 오래 돕니다. NFS는 기본값 그대로 붙입니다.

#### 원천을 만들고 동기화하기

원천의 이름은 영문 소문자나 숫자로 시작하고, 영문 소문자와 숫자, `-`, `_`만 쓰며, 63자까지입니다. `folder`는 원천 폴더 기준의 하위 폴더 이름입니다. 폴더가 없으면 422로 거절됩니다. `schedule`은 일정이고 다섯 칸의 cron 표현식입니다(`0 2 * * *`는 매일 02:00). 일정의 시각은 `.env`의 `RAG_SCHEDULE_TIMEZONE`(기본 `Asia/Seoul`)의 시간대로 읽습니다. 일정을 적지 않으면 "지금 동기화"로만 돕니다. `<토큰>`은 5절에서 받은 토큰이고, 스스로 서명한 인증서를 시험 삼아 쓸 때만 `-k`를 붙입니다.

```bash
curl -sS https://rag.example.com/api/v1/admin/sources \
  -H "Authorization: Bearer <토큰>" \
  -H "Content-Type: application/json" \
  -d '{"name":"regulations","kind":"pull","connector":"server_path","config":{"folder":"regulations"},"schedule":"0 2 * * *"}'
```

폴더를 읽을 수 있는지 먼저 확인하고, 지금 동기화합니다. 확인이 `{"ok":true,...}`이면 읽을 수 있습니다. 동기화는 202로 답하고 동기화 기록의 식별자(`sync_record_id`)를 줍니다.

```bash
curl -sS -X POST https://rag.example.com/api/v1/admin/sources/regulations/check \
  -H "Authorization: Bearer <토큰>"
curl -sS -X POST https://rag.example.com/api/v1/admin/sources/regulations/sync \
  -H "Authorization: Bearer <토큰>"
```

동기화 기록은 최근 것부터 보입니다. `status`가 `succeeded`이면 동기화가 끝난 것이고, `failed`이면 `failure_code`가 까닭입니다. `listed`는 폴더에서 받은 파일 수이고 `added`, `updated`, `deleted`는 문서를 더하고 고치고 지운 개수, `unchanged`는 수정 시각과 크기가 지난번과 같아서 읽지 않고 넘어간 파일 수입니다. 내용만 바뀌고 두 값이 같은 파일도 여기에 들어가므로, 그런 변경까지 따라가려면 `reread`로 모두 다시 읽게 합니다. 동기화가 끝나도 문서의 색인은 작업자가 뒤에서 이어 하므로, 검색에 나오기까지는 잠시 더 걸립니다. 색인 상태는 `/api/v1/admin/documents?source=regulations`로 봅니다.

```bash
curl -sS https://rag.example.com/api/v1/admin/sources/regulations/sync-records \
  -H "Authorization: Bearer <토큰>"
```

일정을 바꾸거나 없애려면 `PATCH`로 `schedule`을 고칩니다(`null`이면 일정이 없어집니다). 제외 패턴(`exclude_patterns`)으로 받지 않을 파일을 정합니다. 패턴이 `*_초안.docx`이면 어느 폴더에 있든 그 이름의 파일을 뺍니다. 숨김 파일과 숨김 폴더 안의 파일(경로의 어느 이름이든 `.`으로 시작하는 것)과 오피스 임시 파일(`~$`로 시작하는 파일 이름)은 늘 뺍니다.

```bash
curl -sS -X PATCH https://rag.example.com/api/v1/admin/sources/regulations \
  -H "Authorization: Bearer <토큰>" \
  -H "Content-Type: application/json" \
  -d '{"schedule":"0 3 * * *","exclude_patterns":["*_초안.docx"]}'
```

#### 동기화가 문서를 지우지 않는 경우

그 원천에 문서가 이미 있는데 폴더가 비었거나, 폴더는 읽혔는데 문서가 될 파일이 하나도 없으면 동기화는 아무것도 지우지 않고 실패로 끝납니다. 공유 폴더가 붙지 않은 채 동기화가 돌아 폴더가 비어 보일 때도 같습니다. 폴더에 파일이 하나도 없으면 `failure_code`가 `source_unreadable`이고, 파일은 있는데 모두 받지 않는 형식이거나 제외 패턴이나 크기 상한에 걸렸으면 `nothing_accepted`입니다. 폴더가 사라졌거나 읽을 수 없으면 문서가 있든 없든 `source_unreadable`입니다. 이미 색인된 문서는 그대로 검색됩니다. 문서가 아직 없는 원천은 지울 문서가 없으므로 폴더가 비어 있어도 성공으로 끝납니다. 일부 파일만 사라진 경우는 다릅니다. 목록에 남은 파일대로 반영해서, 사라진 파일의 문서는 다음 동기화 뒤 검색에서 빠집니다.

폴더를 정말로 비운 것이라면 "빈 목록도 반영"을 켜고 동기화합니다. 폴더를 읽었고 문서가 될 파일이 없을 때만 통하고, 폴더가 없거나 읽지 못하면 켜도 실패합니다. 켜고 돌리면 그 원천의 문서가 모두 검색에서 빠지므로, 켜기 전에 정말 비운 것인지 확인하십시오.

```bash
curl -sS -X POST https://rag.example.com/api/v1/admin/sources/regulations/sync \
  -H "Authorization: Bearer <토큰>" \
  -H "Content-Type: application/json" \
  -d '{"apply_empty":true}'
```

폴더가 사라진 원천의 문서를 검색에서 빼려면 같은 자리에 빈 폴더를 만들어 두고 위 명령으로 동기화하거나, 원천을 지웁니다(아래 "원천을 지우고 복구하기"). 변경 확인값(수정 시각과 크기)이 같은데 내용만 바뀐 파일과 실패로 남은 문서를 다시 처리하려면 `{"reread":true}`로 동기화해 모두 다시 읽습니다.

#### 느린 공유 폴더에서 동기화가 `source_unreadable`로 끝날 때

큰 파일을 읽는 데 걸리는 시간이 읽기를 기다리는 한도(`RAG_SOURCE_READ_TIMEOUT_SECONDS`, 기본 600초)를 넘으면 동기화가 `source_unreadable`로 끝납니다. 기본값에서는 크기 상한(100MB)에 가까운 파일을 초당 170KB쯤보다 느리게 읽는 공유 폴더가 그렇습니다(상한을 한도로 나눈 값이고 재지 않았습니다). 한도를 넘기면 작업자 로그에 `connector_call_timed_out` 한 줄이 남습니다. 어느 파일에서 걸렸는지는 동기화 기록에도 로그에도 남지 않으므로, 가장 큰 파일을 의심하십시오. 한도를 늘리는 길을 먼저 쓰십시오. `.env`에 줄을 더하고 `docker compose up -d`로 서버와 작업자를 다시 만듭니다.

```bash
RAG_SOURCE_READ_TIMEOUT_SECONDS=1800
```

크기 상한(`RAG_MAX_UPLOAD_MB`)을 낮추는 길도 있지만, 올리는 파일의 상한과 같은 값이라 그쪽도 함께 낮아집니다. 새 상한을 넘는 다른 파일의 문서도 다음 동기화에서 검색에서 빠집니다. 걸린 파일을 짐작할 수 있으면(보통 가장 큰 파일) 제외 패턴으로 뺄 수도 있습니다. 제외 패턴으로 뺀 파일의 문서가 이미 있으면 그 문서도 다음 동기화에서 검색에서 빠집니다. 크기 상한을 낮추거나 제외 패턴을 더한 뒤 문서가 될 파일이 하나도 남지 않으면 그 동기화는 `nothing_accepted`로 실패하고 아무것도 지우지 않습니다.

#### 끊긴 공유 폴더 때문에 원천이 계속 `source_unreadable`일 때

아래 차례로 합니다.

1. 공유 폴더를 되살립니다(파일 서버나 네트워크를 고칩니다). 막혀 있던 읽기가 이것으로 돌아오고, 다음 동기화가 다시 읽습니다.
2. 되살릴 수 없거나, 되살린 뒤에도 그 원천이 계속 `source_unreadable`이면 서버와 작업자를 함께 다시 띄웁니다. 어느 컨테이너가 먼저 그 폴더를 보다 막혔는지 알 수 없어서 둘을 함께 띄웁니다.

   ```bash
   docker compose restart server worker
   ```

3. 그 명령이 컨테이너를 멈추지 못했다는 오류로 실패하면, 공유 폴더를 되살린 뒤 다시 칩니다. 되살릴 수 없으면 서버 기계(또는 Docker)를 다시 띄웁니다.

함께 알아 둘 것이 셋 있습니다.

- 공유 폴더를 떼었다 다시 붙였거나 서버 기계를 다시 띄웠으면, 공유 폴더를 붙인 뒤에 서버와 작업자를 다시 띄워야 새로 붙인 폴더가 컨테이너에 보입니다.
- 위 2에서 다시 띄운 작업자가 그 원천의 동기화에서 막힌 읽기를 기다리던 중이었으면, 작업자는 Docker의 유예 시간(기본 10초) 뒤에 강제로 끝납니다. 그 동기화는 작업의 기한(`RAG_JOB_LEASE_SECONDS`, 기본 600초)이 지날 때까지 도는 중으로 남고, 그동안 "지금 동기화"는 409 `sync_in_progress`로 시작하지 않습니다. 기한이 지나면 작업자가 처음부터 다시 돕니다. 이 기한 계산은 읽은 자료로 따진 어림이고 재지 않았습니다.
- 공유 폴더가 끊긴 채 다시 띄우면 새 읽기가 다시 막히고 서버와 작업자가 같은 폴더를 함께 기다립니다. 그러면 다음에 다시 띄울 때 위 3의 실패가 또 날 수 있으므로, 끊긴 채 다시 띄우지 말고 공유 폴더를 먼저 되살리십시오.

SMB와 NFS 공유 폴더를 붙여 잰 결과는 이렇습니다. 공유 폴더를 다시 잇자 막혀 있던 읽기는 4.2초 안에 돌아왔습니다(`hard`로 붙인 SMB에서 서버를 끊은 두 경우는 다시 잇는 명령이 돌아오지 않아 재지 못했습니다). 읽기를 맡은 별도 스레드만 막힌 컨테이너(서버와 작업자가 쓰는 모양)는 끊고 10초에 멈췄을 때 열한 번 모두 `docker stop`이 1.2초 안에 끝났고 `docker restart`로 다시 떴습니다(멈출 때 읽기가 이미 돌아와 있던 경우도 센 수입니다). 다만 SMB에서 다른 컨테이너가 같은 공유 폴더를 먼저 보다 막혀 있으면, 나중에 그 폴더를 본 컨테이너의 `docker stop`이 24초 뒤 위의 오류로 실패한 일이 있었습니다. 서버가 응답만 멈춘 지 200초쯤 뒤에는 막힌 프로세스가 강제 종료로도 8초 안에 끝나지 않았고, 그때 멈춘 컨테이너도 같은 오류로 실패했습니다. 서버와 작업자를 함께 다시 띄우면 이것이 풀리는지는 재지 않았습니다.

#### 원천을 지우고 복구하기

원천을 지우면 그 원천의 문서가 바로 검색에서 빠지고, 작업자가 문서를 삭제 보관함으로 옮깁니다. 202로 답하고 작업의 식별자를 줍니다. `default`와 `upload`는 지울 수 없습니다.

```bash
curl -sS -X DELETE https://rag.example.com/api/v1/admin/sources/regulations \
  -H "Authorization: Bearer <토큰>"
```

보관 기간(`RAG_DELETED_RETENTION_DAYS`, 기본 30일) 안에는 복구할 수 있습니다. 복구하면 원천과 함께 지워진 문서가 임베딩을 다시 만들지 않고 검색에 돌아옵니다. 기간이 지나면 하루에 한 번 도는 정리 작업이 완전히 지웁니다. 지운 원천의 이름은 그때까지 다시 쓸 수 없습니다.

```bash
curl -sS -X POST https://rag.example.com/api/v1/admin/sources/regulations/restore \
  -H "Authorization: Bearer <토큰>"
```

끝나지 않는 동기화를 멈추려면 그 원천을 지웁니다. `sync-records`에서 그 동기화의 기록이 `failed`와 `source_deleted`로 닫힌 것을 본 뒤에 복구합니다. 기록이 닫히기 전에 복구해 그 동기화가 이어서 돌면 다시 지우고 기록이 닫히기를 기다립니다. 동기화 기록은 끝난 지 `RAG_SYNC_RECORD_RETENTION_DAYS`(기본 90일)가 지나면 정리 작업이 지웁니다. 원천마다 가장 최근 기록 하나는 남습니다.

관리자 페이지의 대시보드에 보이는 "최근 24시간 검색 지연"은 검색마다 걸린 시간만 적어 둔 표에서 읽습니다. 질문의 내용은 적지 않습니다. 그 줄은 `RAG_SEARCH_TIMING_RETENTION_DAYS`(기본 30일)가 지나면 작업자가 하루에 한 번 도는 때에 함께 지웁니다.

#### `ingest` 명령으로 넣어 둔 폴더를 원천으로 옮기기

`ingest <경로>`는 문서를 `default` 원천에 넣습니다. 같은 폴더를 원천으로 만들면 같은 파일이 두 원천의 문서가 되어 검색 결과에 두 번 나옵니다. 서버는 이것을 막거나 합치지 않으므로 아래 차례로 옮깁니다.

1. 그 폴더를 원천 폴더 아래로 옮기고(또는 같은 폴더를 `sources/` 아래에 붙이고) 원천을 만들어 동기화합니다.
2. 동기화 기록이 `succeeded`인 것을 `sync-records`로 보고, 문서 목록을 `source=<새 원천>`으로 걸러 옮긴 문서마다 `indexes`의 `status`가 `indexed`인지 봅니다. 색인이 끝나기 전에 `default`의 문서를 지우면 그동안 그 문서가 검색에서 빠집니다.
3. `default`에 넣었던 문서를 수집 API의 삭제 요청으로 하나씩 지웁니다. 지울 문서는 문서 목록을 `source=default`로 걸러 찾고, 문서의 `key`를 삭제 요청에 적습니다. `ingest`가 붙인 키는 넣은 폴더 기준의 상대 경로이므로, 원천에서도 같은 키가 됩니다.

```bash
curl -sS "https://rag.example.com/api/v1/admin/documents?source=default" \
  -H "Authorization: Bearer <토큰>"
curl -sS -G -X DELETE "https://rag.example.com/api/v1/ingest/documents" \
  --data-urlencode "key=<문서의 키>" \
  -H "Authorization: Bearer <토큰>"
```

## 7. MCP 클라이언트로 접속하기

MCP 클라이언트의 접속 주소는 `https://<RAG_ALLOWED_HOSTS의 이름>/mcp`이고, 요청 머리에 `Authorization: Bearer <토큰>`을 싣습니다. API 포트의 번호를 바꿨으면 접속 주소는 `https://<RAG_ALLOWED_HOSTS의 이름>:<번호>/mcp`입니다. 클라이언트마다 설정하는 방법이 다르므로 이 안내는 그 설정을 적지 않습니다.

서버가 여는 MCP 도구는 읽기만 합니다: `list_knowledge_bases`, `search`, `get_document`.

클라이언트를 설정하기 전에, 토큰이 통하는지 도구 목록을 불러 확인할 수 있습니다. 5절에서 받은 토큰을 `<토큰>` 자리에 넣습니다. 스스로 서명한 인증서를 시험 삼아 쓸 때만 `-k`를 붙입니다.

```bash
curl -sS https://rag.example.com/mcp \
  -H "Authorization: Bearer <토큰>" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

세 도구의 이름과 설명이 담긴 응답이 오면 됩니다. `Authorization` 줄을 빼고 보내면 401로 거절됩니다.

## 8. 서비스와 이미지의 대응표

`compose.yaml`의 서비스 이름과 이미지의 이름은 다릅니다. 이미지를 직접 받거나 옮길 때는 아래 표로 찾으십시오. `<이름공간>`은 `.env`의 `RAG_ENGINE_NAMESPACE`이고, 태그는 `.env`의 `RAG_ENGINE_VERSION`입니다.

| 서비스 이름 | 하는 일 | 이미지 |
|---|---|---|
| `proxy` | TLS를 끝내고 요청을 서버로 넘깁니다 | `nginx` |
| `postgres` | 데이터베이스 | `pgvector/pgvector` |
| `qdrant` | 검색 저장소 | `qdrant/qdrant` |
| `embedding` | 임베딩 서버 | `ghcr.io/huggingface/text-embeddings-inference` |
| `reranker` | 리랭커(켜는 설치만, 9절) | `ghcr.io/huggingface/text-embeddings-inference` |
| `migrate` | 서버 앞에서 한 번 도는 마이그레이션 | `<이름공간>/rag-engine-server` |
| `server` | 검색 서버 | `<이름공간>/rag-engine-server` |
| `worker` | 문서를 색인하는 작업자 | `<이름공간>/rag-engine-worker` |
| `admin` | 관리자 페이지(관리 포트가 이 컨테이너로 이어집니다, 15절) | `<이름공간>/rag-engine-admin` |

바깥 이미지 넷(`nginx`, `pgvector/pgvector`, `qdrant/qdrant`, 임베딩 서버)은 `compose.yaml`이 digest(`@sha256:`)로 고정했습니다.

### 고치지 말 것

`compose.yaml`은 고치지 않습니다. 고치면 업그레이드가 새 묶음의 `compose.yaml`로 바꿀 때 그 고침이 사라집니다. 바꿔야 하는 값은 `.env`가 받습니다. 특히 아래 셋은 바꾸지 않습니다.

- `ports`: 밖에 열리는 것은 프록시의 API 포트와 관리 포트 둘뿐입니다. 서버나 관리자 페이지 컨테이너나 PostgreSQL이나 Qdrant를 호스트에 발행하면 인증 앞의 면이 넓어집니다. 두 포트의 번호와 여는 주소는 `compose.yaml`이 아니라 `.env`로 바꿉니다(`RAG_ENGINE_API_PORT`, `RAG_ENGINE_API_BIND`, `RAG_ENGINE_ADMIN_PORT`, `RAG_ENGINE_ADMIN_BIND`, 15절).
- `user:`: 서비스마다 정한 사용자로 돕니다(프록시 101, 임베딩 서버와 리랭커 10001, Qdrant와 우리 이미지는 이미지가 정한 사용자. Qdrant는 1000). 우리 이미지에는 `user:`를 더하지 않습니다.
- 안쪽 네트워크의 IPv6: 켜지 않습니다. 프록시가 뒷단의 이름을 풀 때 IPv4 주소만 받게 하려는 것입니다.

## 9. 리랭커 켜기

리랭커는 검색 결과를 다시 정렬하는 모델 서버입니다. 기본 설치는 켜지 않습니다. 켜면 검색 정확도가 올라가지만 검색이 느려집니다. 켜는 설치는 아래 넷을 합니다. 리랭커 없이 시작한 설치는 그 뒤에 화면에서 지식베이스마다 "리랭커 사용"을 켜는 걸음을 하나 더 합니다(이 절의 끝부분).

모델 폴더를 만들어 uid 10001에게 줍니다.

```bash
mkdir -p models/reranker
sudo chown -R 10001:10001 models
```

`.env`에 리랭커의 주소를 적습니다.

```bash
RAG_DEFAULT_RERANKER_URL=http://reranker:80
```

프로필로 띄웁니다. 리랭커도 첫 시작에 모델(`BAAI/bge-reranker-v2-m3`)을 내려받으므로 같은 기다림 시간을 씁니다.

```bash
docker compose --profile reranker up -d --wait --wait-timeout 1800
```

마이그레이션이 다시 돌아야 합니다. 지식베이스의 리랭커 주소는 데이터베이스의 레코드에 들어 있어서 마이그레이션이 돌아야 바뀝니다. `.env`가 바뀌면 위 명령이 마이그레이션과 서버와 작업자를 새로 만들면서 마이그레이션을 함께 돌립니다. 그래도 아래 명령으로 한 번 더 돌려 두십시오. 개발 PC에서 두 번 돌려도 오류 없이 끝났습니다.

```bash
docker compose run --rm migrate
```

마이그레이션은 "리랭커 사용"이 켜진 지식베이스에만 리랭커 주소를 적습니다. 이 칸은 기본 지식베이스를 처음 만들 때 `.env`에 리랭커 주소가 있었거나, 올라오기 전에 리랭커를 쓰던 지식베이스면 켜져 있습니다. 리랭커 없이 시작해 켠 적이 없는 설치에서는 꺼져 있습니다. 꺼져 있는 지식베이스는 위 걸음 뒤에 관리자 페이지에서 켭니다. "지식베이스" 메뉴에서 지식베이스를 열고 "설정"의 "리랭커 사용"을 켜고 저장합니다. 지식베이스마다 따로 하며, 저장한 때부터 그 지식베이스의 검색이 리랭커를 씁니다. 새로 생성하는 지식베이스는 리랭커가 있는 설치라면 "리랭커 사용"이 켜진 채로 시작합니다.

이후에도 리랭커를 띄우려면 `docker compose`를 칠 때마다 `--profile reranker`를 붙입니다. 업그레이드(14절)와 폐쇄망 설치(12절)의 명령에도 마찬가지입니다. 빼고 쳐도 이미 떠 있는 리랭커는 지워지지 않고 그대로 남습니다(`--remove-orphans`를 붙여도 같았습니다). 다만 그 명령은 리랭커를 다시 만들지 않으므로, 새 묶음이 리랭커 설정을 바꿨어도 반영되지 않습니다.

메모리: 리랭커는 임베딩 서버와 같은 `--max-batch-tokens 4096`으로 뜹니다. 개발 PC(Docker가 쓸 수 있는 메모리 15.6GiB)에서 질의 하나를 처리한 뒤 `docker stats`로 본 값은 리랭커 5.8GiB, 임베딩 서버 5.2GiB로 둘이 합쳐 11GiB 안팎입니다(손으로 본 값입니다). 다시 쟀을 때는 임베딩 서버 6.2GiB, 리랭커 4.9GiB로 나뉘었고 합은 같았습니다. 둘의 비율은 재 볼 때마다 달랐으므로 합으로 잡으십시오.

검색 시간: 리랭커는 CPU에서 느립니다. 개발 PC에서 후보 5개를 리랭크하는 데 15.3~17.0초(두 번 잰 값), 후보 50개에 130초(한 번 잰 값)가 걸렸고, 동시에 네 건을 보내면 후보 5개도 p95가 281초였습니다. 기본 검색 시간 제한은 20초(`RAG_SEARCH_TIMEOUT_SECONDS`)이고 후보 수는 50(`RAG_SEARCH_CANDIDATES`)입니다. 리랭커를 켠 설치는 서버의 사양에 맞춰 이 두 값을 `.env`에서 정하십시오. 후보를 줄여도 품질이 크게 떨어지지는 않았습니다. 저장소의 평가(질문 155개짜리 목록 둘)에서 후보 20·50·100개의 순위 지표(MRR)는 0.004 안으로 같았고, 사람이 쓴 질문 목록의 재현율은 후보 20개가 0.955, 50개가 0.974였습니다. 검색 시간 제한을 60초보다 크게 올리면 프록시가 뒷단의 답을 기다리는 시간(`proxy_read_timeout`, 기본 60초)도 함께 올려야 합니다(10절). 그때 무엇이 먼저 끊기는지는 재지 않았습니다.

관리자 페이지의 검색 시험은 한계가 하나 더 있습니다. 관리자 페이지 컨테이너가 서버로 넘기는 요청은 30초 동안 아무것도 오가지 않으면 끊깁니다(Next의 `experimental.proxyTimeout`, 기본 30초이고 바꾸지 않았습니다). `RAG_SEARCH_TIMEOUT_SECONDS`를 30 이상으로 올린 설치에서는 느린 검색 시험을 이 중계가 먼저 끊어 오류로 보입니다. API 포트로 부르는 MCP 검색은 이 한도를 지나지 않습니다.

## 10. 프록시 설정을 고칠 때

프록시 설정은 `proxy/` 폴더째 컨테이너에 읽기 전용으로 얹혀 있어서, 호스트에서 파일을 고치면(편집기의 저장이나 `sed -i`도 같습니다) 컨테이너에 보입니다. 고친 뒤에는 먼저 문법을 보고, 이상이 없을 때만 다시 읽힙니다. 주 설정의 경로를 `-c`로 꼭 줍니다. `-c`가 없으면 두 명령은 이미지의 기본 설정을 읽다 실패합니다.

```bash
docker compose exec proxy nginx -t -c /etc/rag-engine/proxy/nginx.conf
docker compose exec proxy nginx -s reload -c /etc/rag-engine/proxy/nginx.conf
```

설정이 깨져 있으면 첫 명령이 종료 1로 끝나고, 둘째 명령을 쳐도 옛 설정이 계속 답합니다. 인증서나 키 파일을 바꾼 뒤에도 같은 두 명령을 칩니다.

검색의 시간 제한을 60초보다 크게 올렸다면 `proxy/site.conf`의 `server` 블록에 `proxy_read_timeout 120s;` 같은 줄을 더하고(검색 시간 제한보다 크게), 위 두 명령을 칩니다.

### 서버를 다시 시작하는 동안

서버를 다시 시작하는 동안에는 약 10초 동안 요청이 오류(502)로 끝납니다. 프록시와 서버를 함께 다시 시작하면 9.3초, 멈춘 서버를 다시 켜면 6.2초였습니다. 프록시를 다시 시작할 필요는 없습니다.

서버에 닿지 못한 요청은 프록시 로그에 502나 504 상태 코드로만 남고 까닭은 없습니다(연결 거부 같은 것은 적지 않습니다). 까닭은 서버의 로그와 컨테이너 상태에서 찾으십시오.

```bash
docker compose logs server
docker compose ps
```

### 자기 프록시를 쓰는 설치

묶음의 프록시 대신 자기 프록시(다른 nginx나 로드 밸런서)를 앞에 두는 설치는, 묶음의 `proxy/site.conf`가 API 포트 쪽에서 하는 일 가운데 아래 셋을 자기 설정에 옮겨야 합니다. 앞의 둘(`Cookie` 머리와 경로)은 꼭 옮깁니다. 서버는 요청이 어느 포트로 왔는지 알지 못하므로 이 둘은 프록시의 설정이 지킵니다. 옮기지 않으면 API 포트로도 쿠키를 쓰는 로그인이 통하게 됩니다. 셋째(`X-Forwarded-For`)는 로그인 기록의 접속 주소를 믿으려는 설치가 옮깁니다.

- API 포트 쪽에서 서버로 넘기는 모든 요청의 `Cookie` 머리를 지웁니다. 묶음의 설정은 `server` 블록에 `proxy_set_header Cookie "";` 한 줄을 둡니다. nginx는 `location` 안에 `proxy_set_header`를 하나라도 적으면 `server`에 적은 줄을 그 `location`에 물려주지 않으니, 그런 `location`에는 같은 줄을 따로 적습니다. 다른 프록시는 같은 일을 하는 자기 설정으로 바꿉니다.
- 로그인 경로(`/api/v1/auth/`)와 계정 경로(`/api/v1/accounts/`)를 API 포트에 열지 않습니다. 묶음의 API 포트는 `/mcp`, 수집 API(`/api/v1/ingest/`), 관리 API(`/api/v1/admin/`), `/health`만 서버로 넘기고 나머지는 404로 답합니다. 자기 프록시도 허용한 경로만 넘기고, 위 두 경로를 품는 넓은 경로(`/api/` 통째 같은 것)를 열지 않습니다.
- 서버로 넘기는 `X-Forwarded-For` 머리는 받은 값에 덧붙이지 않고 프록시가 본 상대의 주소 하나로 덮어씁니다. 묶음의 설정은 `proxy_set_header X-Forwarded-For $remote_addr;`입니다. 서버는 이 머리에 값이 하나이고 IP 주소로 읽힐 때만 로그인 기록의 접속 주소로 남깁니다.

로그인 기록의 접속 주소는 묶음의 프록시를 지난 요청에서만 믿을 수 있습니다. 프록시 없이 서버를 직접 부르는 길(개발, 서버 기계 안의 점검)에서는 보내는 쪽이 지어 실은 `X-Forwarded-For`가 그대로 기록에 남을 수 있습니다. Docker Desktop을 쓰거나 앞에 다른 프록시나 주소 변환 장치를 둔 설치에서는 이 칸에 그 장치의 주소가 적힙니다. 리눅스 설치본에서 프록시가 접속한 기계의 주소를 그대로 보는지는 재지 않았습니다.

## 11. 볼륨과 지우면 안 되는 것

- `rag-engine_postgres`: 데이터베이스입니다.
- `rag-engine_data`: 서버, 작업자, 관리 명령이 함께 쓰는 파일 저장소입니다. 문서의 원본이 들어 있습니다.
- `rag-engine_qdrant`: 검색 저장소(Qdrant)의 볼륨입니다. 검색 사본을 두는 자리입니다. 원본은 데이터베이스이고 이 볼륨은 백업에 담지 않습니다.
- `rag-engine_backups`: 백업 파일이 쌓이는 볼륨입니다. 서버와 작업자 컨테이너의 `/backups`에 붙습니다(16절). 이 볼륨은 서버 기계 안에 있으므로, 기계가 사라지면 백업도 함께 사라집니다. 백업은 꺼내서 다른 기계에도 두십시오.
- `rag-engine_diag`: 진단 묶음이 쌓이는 볼륨입니다. 서버 컨테이너의 `/diag`에만 붙습니다(17절). 지워도 설치는 돌지만 만든 묶음을 모두 잃습니다. 백업에는 들지 않으므로(16절은 데이터베이스와 파일 저장소만 담습니다) 백업을 복원해도 묶음은 그대로이고, 이 볼륨을 지워도 백업은 그대로입니다.
- `models/` 폴더: 지우면 다음 시작이 모델을 다시 내려받습니다. 폐쇄망이면 받을 수 없으므로 지우지 마십시오.
- `sources/` 폴더(또는 `.env`의 `RAG_ENGINE_SOURCES_DIR`이 가리키는 폴더): 서버 폴더의 문서를 가져오는 원천의 문서 파일이 든 곳입니다. 이 서버는 읽기만 하고 쓰거나 지우지 않습니다. 지우면 문서 파일이 사라지므로 다시 두어야 합니다(6절).

관리자 페이지 컨테이너(`admin`)에는 볼륨이 없습니다. 백업할 것이 없고 지워도 다시 띄우면 됩니다.

`docker compose down`은 컨테이너만 지우고 볼륨은 남깁니다. `docker compose down -v`는 위 볼륨을 모두 지웁니다. 데이터베이스와 원본뿐 아니라 백업 볼륨과 진단 묶음 볼륨도 함께 지우므로, 서버에 남겨 둔 백업과 묶음까지 잃습니다. 치지 마십시오. 볼륨 이름이 폴더 이름과 상관없이 `rag-engine_`으로 시작하는 것은 `compose.yaml`이 프로젝트 이름을 `rag-engine`으로 정했기 때문입니다.

## 12. 폐쇄망 설치

바깥으로 나가는 길이 없는 서버에는 인터넷이 되는 기계에서 이미지와 모델을 받아 옮깁니다. 아래에서 인터넷이 되는 기계를 "받는 기계", 폐쇄망 서버를 "싣는 기계"라고 부릅니다. 옮길 것은 이미지 파일 하나, 모델 폴더, 그리고 묶음(`rag-engine-<번호>.tar.gz`)과 채운 `.env`와 `tls/`의 두 파일입니다.

### 왜 이름을 다시 붙이는가

`docker load`로 이미지를 실으면 digest(`@sha256:`)로 고정한 바깥 이미지 넷은 이름 없이 올라옵니다. 개발 PC에서 `nginx`로 보았습니다. 실은 뒤 `docker image inspect`의 `RepoDigests`와 `RepoTags`가 모두 비어 있었습니다. 이름이 없으면 `compose.yaml`의 이름으로 찾지 못해 compose가 이미지를 받으러 나가고, 폐쇄망에서는 거기서 멈춥니다. 그래서 받는 기계에서 바깥 이미지 넷에 로컬 이름을 붙여 담고, 싣는 기계에서는 `compose.override.yaml`이 그 이름을 쓰게 합니다. `compose.yaml`은 고치지 않습니다.

로컬 이름의 태그는 `compose.yaml`이 고정한 digest의 앞 12자입니다. 새 묶음이 바깥 이미지의 digest를 바꾸면 태그도 달라지므로, 옛 `compose.override.yaml`이 옛 이미지를 가리키는 일을 이름에서 알아볼 수 있습니다.

### 받는 기계에서: 받고 담기

묶음을 풀고 3-1대로 `.env`를 채웁니다. 이 `.env`를 싣는 기계에도 가져갑니다. 모델을 받으려면 아래 "모델 폴더"에서 4절의 띄우기를 성공시켜야 하는데, 프록시가 인증서와 키 없이는 건강해지지 못해 `up --wait`가 실패합니다. 그래서 3-2(인증서)와 3-3(모델 폴더)도 이 기계에서 먼저 합니다. 인증서와 키 두 파일은 싣는 기계에 그대로 가져갑니다. 이미지를 받고, 바깥 이미지 넷에 로컬 이름을 붙이고, 이미지 일곱(바깥 넷과 우리 셋)을 파일 하나에 담습니다.

```bash
docker compose --profile reranker pull
docker tag nginx@sha256:583b7f2fce1cdb8da5ad5c39ebd3c33b98b87d493190e548bdee1fa8c619c311 rag-engine-offline/nginx:583b7f2fce1c
docker tag pgvector/pgvector:0.8.7-pg18-trixie@sha256:5895949dfcdf308eb0cd31c950c93c14895c77f33fbedfecf1fa511ab1d4bcd2 rag-engine-offline/pgvector:5895949dfcdf
docker tag ghcr.io/huggingface/text-embeddings-inference:cpu-1.9.4@sha256:2538ea1c9640d3763b15af668039d24172d063b42337b0c27796fc2be180c78d rag-engine-offline/tei:2538ea1c9640
docker tag qdrant/qdrant:v1.20.0-unprivileged@sha256:8c215051dc7bc15221b5f89c100a84a4b04d0dd8497fb73e6fa86fc948d1a41d rag-engine-offline/qdrant:8c215051dc7b
```

우리 이미지 셋(`<이름공간>/rag-engine-server`, `<이름공간>/rag-engine-worker`, `<이름공간>/rag-engine-admin`)의 이름은 `.env`의 값으로 정해집니다. 아래 명령이 `compose.yaml`에서 그 이름을 읽어 목록에 더합니다. `-f compose.yaml`은 같은 폴더에 `compose.override.yaml`이 있어도 읽지 않게 하는 것입니다.

```bash
IMAGES="rag-engine-offline/nginx:583b7f2fce1c rag-engine-offline/pgvector:5895949dfcdf rag-engine-offline/tei:2538ea1c9640 rag-engine-offline/qdrant:8c215051dc7b $(docker compose -f compose.yaml config --images | grep -v @sha256: | sort -u)"
docker save -o rag-engine-images.tar $IMAGES
sha256sum rag-engine-images.tar > rag-engine-images.tar.sha256
for image in $IMAGES; do echo "$(docker image inspect --format '{{.Id}}' "$image") $image"; done > rag-engine-images.ids
```

`sha256sum`은 파일이 옮기는 동안 상하지 않았는지 보는 값입니다. 마지막 줄은 이미지의 ID(`docker image inspect`가 보이는 `sha256:...`)와 이름을 한 줄씩 적은 목록입니다. 싣는 기계에서 같은 ID가 나오는지 견줍니다. 개발 PC에서 이미지 다섯(관리자 페이지 이미지를 더하기 전)을 담는 데 48초, 파일은 약 1.6GiB였습니다. 관리자 페이지와 Qdrant 이미지를 더한 일곱은 재지 않았습니다.

### 모델 폴더

받는 기계에서 4절의 띄우는 명령을 한 번 성공으로 끝내 모델을 받아 둔 뒤(임베딩 서버가 건강해진 뒤), 모델 폴더를 소유까지 담아 묶습니다. 리랭커를 켜는 설치는 `models/reranker`도 받아 둡니다. 내려받다 끊긴 폴더를 옮기면 폐쇄망의 임베딩 서버가 빠진 파일을 받으러 나가다 이름을 풀지 못해 멈출 수 있고, 그러면 네트워크 문제처럼 보입니다(재지 않은 어림입니다).

```bash
sudo tar cf rag-engine-models.tar --numeric-owner models
```

`--numeric-owner`는 소유를 이름이 아니라 번호(10001)로 담고 푸는 옵션입니다. 싣는 기계에 이름만 같은 다른 번호의 사용자가 있어도 소유가 바뀌지 않습니다. 개발 PC에서는 이 옵션을 `sudo` 없이 만들기와 풀기 모두 쳐서 도는 것만 보았습니다.

`tar`에 압축(`z`)을 더하면 파일은 줄지만 오래 걸립니다. 개발 PC에서 두 모델의 폴더(각각 4.3GiB, 합 8.6GiB)를 묶는 데 압축 없이는 57초에 파일 8.5GiB, `z`를 더하면 29분 26초에 5.0GiB였습니다. 받는 기계와 싣는 기계에 이 크기만큼의 디스크 자리가 있어야 합니다. 리눅스에서는 폴더 크기를 재지 않았습니다. 옮길 길이 좁을 때만 `z`를 더하십시오.

### 싣는 기계에서

묶음을 풉니다(2절). 옮겨 온 `.env`와 `tls/`의 두 파일, 이미지 파일 셋(`rag-engine-images.tar`, `.sha256`, `.ids`), `rag-engine-models.tar`를 그 폴더 안에 둡니다. 키 파일의 소유와 권한은 3-2대로 맞춥니다.

모델 폴더는 root로 풀어야 소유(10001:10001)가 그대로 살아납니다.

```bash
sudo tar xf rag-engine-models.tar --numeric-owner
```

이미지를 싣고 ID를 견줍니다.

```bash
sha256sum -c rag-engine-images.tar.sha256
docker load -i rag-engine-images.tar
for image in $(cut -d' ' -f2 rag-engine-images.ids); do echo "$(docker image inspect --format '{{.Id}}' "$image") $image"; done | diff - rag-engine-images.ids && echo 같다
```

마지막 줄이 `같다`를 찍어야 합니다. 다르면 받는 기계와 다른 이미지를 실은 것이므로 띄우지 마십시오.

`compose.override.yaml`을 묶음 폴더에 만들어 로컬 이름을 쓰게 합니다. compose는 이 파일을 `compose.yaml` 위에 자동으로 얹습니다.

```yaml
services:
  proxy:
    image: rag-engine-offline/nginx:583b7f2fce1c
  postgres:
    image: rag-engine-offline/pgvector:5895949dfcdf
  qdrant:
    image: rag-engine-offline/qdrant:8c215051dc7b
  embedding:
    image: rag-engine-offline/tei:2538ea1c9640
  reranker:
    image: rag-engine-offline/tei:2538ea1c9640
```

띄웁니다. `--pull never`는 이미지가 없을 때 받으러 나가지 않고 바로 오류로 끝나게 합니다.

```bash
docker compose up -d --wait --wait-timeout 1800 --pull never
```

리랭커를 켜는 설치는 `docker compose --profile reranker up -d --wait --wait-timeout 1800 --pull never`로 띄웁니다.

### 개발 PC에서 어디까지 쳐 보았나

개발 PC 한 대에서 위 순서를 쳤습니다. 받는 기계의 일(관리자 페이지 이미지를 더하기 전의 이미지 다섯을 담는 데 48초, 모델을 묶는 데 57초)을 한 뒤, 시험 설치를 볼륨째 내리고 이미지의 이름을 지웠습니다. 그리고 새 폴더에 묶음을 풀어 모델 풀기(45초), 체크섬 확인, 이미지 싣기, ID 견주기(`같다`가 찍혔습니다), `compose.override.yaml`, `--pull never`로 띄우기(74초)를 차례로 치고, 첫 토큰을 내어 문서를 넣고 MCP로 검색했습니다.

이 PC는 인터넷이 열려 있어서 `--pull never`로 받기를 막았을 뿐 바깥으로 나가는 길이 정말 없는 것은 아닙니다. 이 PC의 Docker는 이미지를 기본 저장소(`overlay2`)에 둡니다. 실은 이미지의 이름이 사라지는 현상(위 "왜 이름을 다시 붙이는가")은 이 저장소에서 본 것이고, Docker가 이미지 저장소로 containerd를 쓰는 설정에서도 같은지는 재지 않았습니다. 이름을 다시 붙이는 방식은 이름이 사라지든 남든 같은 로컬 이름으로 싣기 때문에 어느 쪽에서도 같은 명령이 듭니다. 리눅스의 파일 소유(`sudo tar`와 키 권한)와 Engine 28.3.3도 재지 않았습니다.

## 13. Docker Hub에서 받는 횟수 제한

이미지는 Docker Hub와 ghcr.io에서 받습니다. Docker Hub는 받는 횟수를 제한합니다. Docker 문서(<https://docs.docker.com/docker-hub/usage/pulls/>)의 표에서 읽은 값은, 로그인하지 않으면 6시간에 IPv4 주소나 IPv6 /64마다 100회이고, 무료 개인 계정은 6시간에 200회입니다. 이 수치는 Docker가 바꿀 수 있으므로 Docker의 현재 문서를 보십시오. 제한에 걸리면 잠시 뒤에 다시 받거나, `docker login`으로 로그인한 뒤 받으십시오. 여러 서버에 받다가 막히면 12절처럼 한 기계에서 받아 옮기십시오.

## 14. 업그레이드

업그레이드는 다섯 단계입니다.

1. 새 묶음을 현재 설치 폴더 옆에 풀어 미리 견주어 봅니다.
2. 서버와 작업자와 관리자 페이지를 멈춥니다.
3. 백업 명령을 돌립니다.
4. 파일과 번호를 새것으로 바꿉니다.
5. 띄웁니다.

먼저 새 릴리스 노트의 "업그레이드할 때 할 일"을 읽으십시오. 백업이나 설정 변경이 필요한지 거기에 적혀 있습니다. 마이그레이션(데이터베이스의 모양을 바꾸는 단계)이 든 릴리스의 노트는 3단계의 백업 명령을 돌리라고 적습니다. 백업 명령이 없던 릴리스(`0.1.0-rc.3`까지)에서 올리는 설치는 "백업 명령이 없던 릴리스에서 올릴 때"를 따르십시오.

리랭커를 켠 설치는 아래 `docker compose` 명령마다 `--profile reranker`를 붙입니다(9절).

### 1. 새 묶음을 풀어 견주기

현재 설치 폴더 옆에 새 묶음을 풉니다. 아래에서 `<새 번호>`는 새 묶음의 번호입니다. 모든 명령은 현재 설치 폴더 안에서 칩니다. 이 단계에서는 아무것도 멈추거나 바꾸지 않습니다.

```bash
tar xzf <받은 위치>/rag-engine-<새 번호>.tar.gz -C ..
diff compose.yaml ../rag-engine-<새 번호>/compose.yaml
diff .env.example ../rag-engine-<새 번호>/.env.example
```

`compose.yaml`에서 달라진 곳(서비스나 볼륨이 늘었는지)과 `.env.example`에서 늘어난 칸을 먼저 읽어 둡니다. 4단계에서 `.env`에 더할 줄을 여기서 미리 정합니다.

### 2. 멈추기

옛 서버와 작업자와 관리자 페이지를 먼저 멈춥니다. 새 마이그레이션이 도는 동안, 그리고 그 뒤 서버를 다시 만들 때까지 옛 코드가 새 데이터베이스 모양에 닿는 틈을 없애려는 것입니다. 관리자 페이지와 서버의 번호가 다른 채로 요청이 오가는 시간도 없앱니다(두 번호가 다른 설치는 지원하지 않습니다). 이 명령은 데이터베이스를 멈추지 않습니다. 다음 단계의 백업 명령은 데이터베이스가 떠 있을 때 칩니다.

```bash
docker compose stop server worker admin
```

### 3. 백업하기

옛 릴리스의 백업 명령으로 업그레이드 전의 백업을 만듭니다. 파일과 번호를 바꾸기 전에 치므로 옛 서버의 명령이 돕니다.

```bash
docker compose run --rm --no-deps server rag-engine backup create
```

성공하면 만든 백업의 이름이 한 줄 나오고 종료 코드가 0입니다. 이 이름을 적어 두십시오. 되돌릴 때 씁니다. 백업을 서버 밖에도 꺼내 두려면 16절의 "꺼내기"를 따릅니다.

백업 명령이 실패하면(종료 코드 1) 파일을 바꾸지 말고 옛 묶음 그대로 다시 띄웁니다. 실패한 까닭은 명령이 터미널에 찍습니다. 까닭을 고치기 전에는 업그레이드를 이어 가지 마십시오.

```bash
docker compose up -d --wait
```

### 4. 파일과 번호 바꾸기

먼저 옛 `compose.yaml`과 `proxy/`를 다른 이름으로 복사해 둡니다. 되돌릴 때 씁니다. `rm -rf proxy.old`는 지난 업그레이드가 남긴 복사본을 치우는 것입니다. 남은 채로 `cp -r proxy proxy.old`를 치면 옛 복사본을 덮어쓰지 않고 그 안의 `proxy.old/proxy/`로 들어가, 되돌릴 때 직전 버전이 아니라 그 전 버전의 설정이 돌아옵니다.

```bash
cp compose.yaml compose.yaml.old
rm -rf proxy.old
cp -r proxy proxy.old
```

폐쇄망 설치(12절)라면 `compose.override.yaml`도 복사해 둡니다. 새 업그레이드는 이 파일의 이름(태그)을 고치고, 되돌릴 때는 옛 `compose.yaml`이 옛 바깥 이미지 이름을 써야 하기 때문입니다.

```bash
cp compose.override.yaml compose.override.yaml.old
```

번호나 여는 주소를 바꾸려고 `compose.yaml`의 포트 줄을 고쳐 쓰던 설치는, 아래 명령을 치기 전에 쓰던 번호와 여는 주소를 둘 다 `.env`에 적으십시오(15절의 "compose.yaml이나 site.conf를 고쳐 쓰는 설치가 합칠 줄").

새 `compose.yaml`로 바꾸고, `proxy/` 폴더는 두고 그 안을 비운 뒤 새 묶음의 `proxy/` 안 파일을 같은 폴더로 복사합니다.

```bash
cp ../rag-engine-<새 번호>/compose.yaml compose.yaml
find proxy -mindepth 1 -delete
cp -r ../rag-engine-<새 번호>/proxy/. proxy/
```

`proxy/` 안을 비우지 않고 덮어쓰기만 하면 새 릴리스가 지웠거나 이름을 바꾼 옛 파일이 남습니다(개발 PC에서 옛 묶음에만 있던 파일을 두고 쳐 보았고, 비운 뒤에는 그 파일이 사라졌습니다). 폴더째 지우고 새로 만들거나 다른 이름으로 바꿔 놓지 마십시오. 도는 프록시는 처음 얹은 폴더를 계속 읽기 때문에 새 폴더의 파일을 보지 못합니다.

`.env`, `tls/`, `models/`, `sources/`, 12절이나 18절에서 만든 `compose.override.yaml`은 그대로 둡니다. 설치 폴더의 `README.md`와 `.env.example`은 옛 묶음의 것으로 남습니다. 새 안내는 `../rag-engine-<새 번호>/README.md`에서 읽으십시오. `proxy/`의 파일을 고쳐 쓰고 있었다면 옛 것과 새 것을 견주어 고친 값을 새 파일에 다시 넣습니다.

```bash
diff -r proxy.old proxy
```

`.env`의 번호를 새 번호로 바꿉니다. 1단계에서 견주어 본 `.env.example`에 칸이 늘었으면 필요한 줄을 `.env`에 더합니다.

```bash
sed -i 's/^RAG_ENGINE_VERSION=.*/RAG_ENGINE_VERSION=<새 번호>/' .env
```

폐쇄망 서버라면 새 이미지가 먼저 있어야 합니다. 받는 기계에서 새 묶음으로 12절의 "받고 담기"를 하고, 싣는 기계에서 이미지를 실은 뒤, `compose.override.yaml`의 이름(태그)을 새 `compose.yaml`이 고정한 digest의 앞 12자에 맞춥니다(`grep @sha256 compose.yaml`로 봅니다). 바깥 이미지가 그대로이면 이름도 그대로입니다. 띄우는 명령에는 `--pull never`를 더합니다.

### 5. 띄우기

2단계에서 멈춘 서비스까지 모두 띄웁니다.

```bash
docker compose up -d --wait --wait-timeout 1800
```

띄운 뒤에 `migrate`가 지식베이스마다 끝에 찍은 한 줄을 봅니다. 업그레이드는 스스로 재색인을 시작하지 않습니다. 그 줄이 `색인을 그대로 씁니다:`로 시작하면 할 일이 없습니다. 새 릴리스가 옛 릴리스의 색인을 그대로 쓰지 못하면 `재색인 필요:`로 시작해 까닭을 알리고, 관리자 페이지의 대시보드에도 같은 알림과 '재색인 시작' 단추가 뜹니다.

```bash
docker compose logs migrate
```

관리자 페이지가 없던 번호에서 올리는 업그레이드는 새 `compose.yaml`이 `admin` 서비스와 관리 포트를 더합니다. 방화벽에서 관리 포트(기본 8443)를 열 주소를 정해 두십시오(1절). 프록시 컨테이너는 새 포트가 더해져 다시 만들어집니다(개발 PC에서 포트 한 줄을 더한 compose 파일로 `up -d`를 다시 쳤더니 프록시에 `Recreated`가 찍혔습니다).

`up`은 `.env`와 `compose.yaml`이 바뀐 서비스를 다시 만들지만, 프록시는 다시 만들지 않습니다. 개발 PC에서 `proxy/`의 파일만 바뀌었을 때 프록시 컨테이너는 그대로였고(컨테이너 번호도, 시작 시각도 같았습니다), 옛 설정으로 계속 답했습니다. 그래서 문법을 보고 다시 읽게 합니다. 이 두 명령은 10절과 같습니다.

```bash
docker compose exec proxy nginx -t -c /etc/rag-engine/proxy/nginx.conf
docker compose exec proxy nginx -s reload -c /etc/rag-engine/proxy/nginx.conf
```

`docker compose ps`로 상태를 보고(4절), `curl`로 서버 이름의 `/health`가 200인지 봅니다. 개발 PC에서 다시 읽은 뒤 프록시는 새 설정으로 답했습니다(`site.conf`에 둔 표시 머리글이 옛 값에서 새 값으로 바뀌었습니다).

### 되돌리기

`migrate`가 실패했으면 먼저 `docker compose logs migrate`로 어느 단계에서 실패했는지 봅니다. `migrate`는 스키마를 올린 뒤에 기본 레코드를 만드는 단계를 따로 합니다(마이그레이션 코드를 읽어 확인했습니다. 일부러 실패시켜 보지는 않았습니다).

- **스키마를 올리는 단계가 실패했으면** 이 길로 되돌릴 수 있습니다. 이 단계는 모든 리비전이 한 트랜잭션 안에서 돌기 때문에 실패하면 스키마가 그대로 남습니다.
- **스키마가 올라간 뒤 기본 레코드 단계가 `.env`의 설정을 거절했으면** 되돌리지 마십시오. 임베딩 차원이 상한을 넘는 경우, 그리고 기본 지식베이스를 처음 만들 때 모르는 청킹 전략을 적었거나 리랭커 없이 최소 점수만 적은 경우가 이 단계에서 걸립니다. 되돌리면 옛 코드가 새 스키마와 함께 뜹니다. `.env`를 고치고 `docker compose run --rm migrate`를 다시 치십시오. 9절에서 이 명령을 두 번 돌려도 오류 없이 끝났습니다.
- **어느 단계인지 로그로 가르지 못하거나 마이그레이션이 끝난 뒤에 실패했으면** 이 길로 되돌리지 못할 수 있으니, 업그레이드 전의 백업에서 복원해야 합니다. 업그레이드 3단계에서 백업을 만들었으면 아래 "업그레이드 전의 백업으로 되돌리기"를, 백업 명령이 없던 릴리스에서 올렸으면 그 아래 "백업 명령이 없던 릴리스에서 올릴 때"의 "되돌릴 때의 차례"를 따릅니다.

첫째 길(스키마를 올리는 단계가 실패해 데이터베이스가 그대로인 경우)은 아래와 같습니다.

폐쇄망 설치라면 아래 명령을 치기 전에 `cp compose.override.yaml.old compose.override.yaml`로 옛 `compose.override.yaml`을 먼저 돌립니다. 옛 `compose.yaml`이 새 바깥 이미지 이름을 쓰는 override와 함께 뜨는 것을 막기 위해서입니다. 옛 이미지가 아직 Docker에 남아 있어야 하므로, 업그레이드 전에 지난 이미지를 지우지 마십시오. 이 설치 전용 복원은 개발 PC에서 치지 못했습니다.

API 포트의 번호나 여는 주소를 `.env`로 바꿔 쓰던 설치는 옛 `compose.yaml`로 돌리기 전에 옛 파일의 포트 줄을 먼저 고칩니다. `RAG_ENGINE_API_PORT`와 `RAG_ENGINE_API_BIND`가 없던 릴리스의 `compose.yaml`은 `.env`의 두 값을 읽지 않고, 오류도 없이 모든 주소의 443에서 엽니다. 그러면 서버 기계 안으로 닫아 둔 포트가 밖에 열리고, 443을 다른 프로그램이 쓰는 기계에서는 프록시가 뜨지 않습니다. 아래 명령으로 옛 파일의 포트 줄을 봅니다.

```bash
grep ':8443"' compose.yaml.old
```

그 줄에 `RAG_ENGINE_API_PORT`라는 글자가 있거나, 적힌 주소와 번호가 지금 쓰는 것과 같으면 고칠 것이 없습니다. 아니면 `compose.yaml.old`를 열어 그 줄의 따옴표 안(릴리스에 실린 그대로면 `0.0.0.0:443:8443`)을 `<여는 주소>:<번호>:8443`으로 고칩니다. 예를 들어 서버 기계 안으로 닫고 9443을 쓰던 설치는 `"127.0.0.1:9443:8443"`입니다. 맨 뒤의 `8443`은 컨테이너 안의 번호라 그대로 둡니다. 개발 PC에서 `0.1.0-rc.6`의 `compose.yaml`은 두 값을 적은 `.env`와 함께 띄워도 모든 주소의 443에서 열렸고, 이 줄을 고친 뒤에는 적은 주소와 번호에서 열렸습니다.

옛 `compose.yaml`과 옛 `proxy/`의 파일을 같은 길로 돌리고, 번호를 옛 번호로 되돌린 뒤 다시 띄웁니다.

```bash
cp compose.yaml.old compose.yaml
find proxy -mindepth 1 -delete
cp -r proxy.old/. proxy/
sed -i 's/^RAG_ENGINE_VERSION=.*/RAG_ENGINE_VERSION=<옛 번호>/' .env
docker compose stop server worker
docker compose up -d --wait --wait-timeout 1800 --remove-orphans
docker compose exec proxy nginx -s reload -c /etc/rag-engine/proxy/nginx.conf
```

`--remove-orphans`는 새 `compose.yaml`에만 있던 서비스를 걷어 냅니다. 새 compose 파일은 옛 이미지가 모르는 설정이나 서비스를 담을 수 있어서, 번호만 되돌리면 옛 이미지가 새 배치로 뜹니다. 관리자 페이지가 없던 때의 설치를 개발 PC에서 이 순서로 되돌려 서버와 작업자가 옛 번호로 뜨고 프록시가 옛 설정으로 답하는 것을 보았습니다. `admin`이 든 설치를 이 순서로 되돌리는 것은 재지 않았습니다. `docker compose stop server worker`는 `admin`을 멈추지 않지만 이어지는 `--remove-orphans`가 옛 파일에 없는 `admin`을 걷어 낼 것으로 읽습니다. `admin`이 든 두 번호 사이를 되돌릴 때는 옛 파일에도 `admin`이 있어 걷히지 않으므로, 새 이미지의 `admin`이 옛 서버와 오가지 않도록 2단계처럼 `docker compose stop server worker admin`으로 `admin`도 멈춥니다.

### 업그레이드 전의 백업으로 되돌리기

마이그레이션이 끝난 뒤에 문제가 났거나 위 첫째 길로 되돌릴 수 없으면, 업그레이드 3단계에서 만든 백업으로 되돌립니다. 백업 명령이 없던 릴리스에서 올려 3단계가 없었다면 이 길이 아니라 아래 "백업 명령이 없던 릴리스에서 올릴 때"의 "되돌릴 때의 차례"를 따릅니다. 차례는 넷입니다. 서비스를 멈춥니다, 파일과 번호를 옛 릴리스의 것으로 내립니다, 옛 릴리스의 복원 명령으로 복원합니다, 띄웁니다. 복원은 옛 서버의 명령으로 해야 합니다. 파일과 번호를 먼저 내리는 까닭입니다. 이 명령은 데이터베이스가 새 모양이어도 돕니다. 옛 릴리스가 만든 백업은 새 모양의 데이터베이스 위에도 되돌려지므로, 그 뒤 `migrate`는 필요하지 않습니다. 폐쇄망 설치라면 위 첫째 길처럼 `cp compose.override.yaml.old compose.override.yaml`을 먼저 칩니다. API 포트의 번호나 여는 주소를 `.env`로 바꿔 쓰던 설치도 위 첫째 길처럼 `compose.yaml.old`의 포트 줄을 먼저 고칩니다. 고치지 않으면 모든 주소의 443에서 열립니다.

```bash
docker compose stop server worker admin
cp compose.yaml.old compose.yaml
find proxy -mindepth 1 -delete
cp -r proxy.old/. proxy/
sed -i 's/^RAG_ENGINE_VERSION=.*/RAG_ENGINE_VERSION=<옛 번호>/' .env
docker compose run --rm --no-deps server rag-engine backup restore <파일 이름>
docker compose up -d --wait --wait-timeout 1800 --remove-orphans
docker compose exec proxy nginx -s reload -c /etc/rag-engine/proxy/nginx.conf
```

마지막 줄은 `proxy`를 멈추지 않았기 때문에 필요합니다. 옛 `proxy/`의 파일을 복사해 돌려도 이미 도는 `proxy`는 새 설정으로 계속 답하므로, 띄운 뒤에 설정을 다시 읽힙니다(위 첫째 길과 같습니다).

`<파일 이름>`은 3단계가 찍은 이름입니다. 복원 명령이 덮어쓸 것을 보이고 `y`를 묻습니다. 끝나고 찍는 "확인할 것"은 16절의 "복원한 뒤 확인할 것"과 같습니다.

### 백업 명령이 없던 릴리스에서 올릴 때

`0.1.0-rc.3`까지의 릴리스에는 `backup` 명령이 없습니다. 이 릴리스에서 올릴 때는 3단계가 없으니 `postgres`와 `data` 두 볼륨을 통째로 떠 둡니다. 데이터베이스가 도는 채로 볼륨을 뜨거나 비우는 길은 안내하지 않습니다. 서비스를 데이터베이스까지 모두 멈춥니다(2단계의 `stop server worker admin` 대신 아래 명령을 칩니다).

```bash
docker compose stop
```

두 명령에 쓰는 `<데이터베이스 이미지>`는 이 설치의 `postgres` 서비스가 쓰는 이미지입니다. 아래 명령이 찍는 줄 가운데 이름에 `pgvector`가 든 줄을 읽습니다. 폐쇄망 설치(12절)는 `compose.override.yaml`이 바꾼 이름(`rag-engine-offline/pgvector:<태그>`)이 나오고, 그 이름을 그대로 씁니다.

```bash
docker compose config --images
```

`<호스트 폴더>`는 떠 둔 파일을 둘 서버 기계의 폴더이고, 업그레이드마다 비어 있는 새 폴더로 정합니다. 아래 세 명령(뜨기, 읽어 보기, 풀어 넣기)에서는 모두 절대 경로(리눅스에서는 `/`로 시작하는 경로)로 적습니다. 경로가 아닌 이름을 적으면 Docker가 그 이름의 볼륨을 새로 만들어 붙이므로, 뜨기 명령이 종료 코드 0으로 끝나도 떠 둔 파일이 호스트 폴더에 남지 않습니다.

```bash
docker run --rm -v rag-engine_postgres:/from:ro -v <호스트 폴더>:/to --entrypoint sh <데이터베이스 이미지> -c 'set -C; umask 077; tar czf - -C /from . > /to/postgres.tar.gz'
docker run --rm -v rag-engine_data:/from:ro -v <호스트 폴더>:/to --entrypoint sh <데이터베이스 이미지> -c 'set -C; umask 077; tar czf - -C /from . > /to/data.tar.gz'
```

떠 둔 파일에는 데이터베이스와 원본 파일이 통째로 듭니다. 그래서 새로 만드는 파일을 주인만 읽게 합니다(`umask 077`). `set -C`는 이미 있는 파일에 덮어쓰기를 거절하게 합니다. 앞서 떠 둔 파일을 지우지 않으려는 것입니다. 뜨기가 실패하면 아래처럼 오류 글을 보고 갈립니다.

- 오류 글에 `tar:`로 시작하는 줄이 있으면 이번 명령이 만든 파일이 남은 것입니다. 그 `<볼륨>.tar.gz`를 지우고 같은 명령을 다시 칩니다.
- 오류 글이 `File exists`이면 그 파일은 앞서 떠 둔 것일 수 있습니다. 지우지 말고 비어 있는 다른 폴더로 바꿔 다시 칩니다.

떠 둔 두 파일이 끝까지 읽히는지 업그레이드 전에 봐 둘 수도 있습니다. 읽어 보는 명령은 되돌릴 때와 같습니다(아래).

그다음 4단계(파일과 번호 바꾸기)와 5단계(띄우기)를 합니다.

되돌릴 때의 차례는 다섯입니다. 서비스를 모두 멈춥니다, 파일과 번호를 옛 릴리스의 것으로 내립니다, 떠 둔 파일마다 끝까지 읽어 봅니다, 두 볼륨 모두 읽기가 종료 코드 0일 때만 볼륨마다 속을 비우고 풀어 넣습니다, 띄웁니다. 폐쇄망 설치라면 첫 줄 앞에 `cp compose.override.yaml.old compose.override.yaml`을 먼저 칩니다. API 포트의 번호나 여는 주소를 `.env`로 바꿔 쓰던 설치는 아래 블록을 치기 전에 "되돌리기"에 적은 대로 `compose.yaml.old`의 포트 줄을 먼저 고칩니다. 고치지 않으면 모든 주소의 443에서 열립니다. 아래 블록의 둘째에서 다섯째 줄이 파일과 번호를 내리는 단계이고, 위 첫째 길의 명령과 같습니다.

```bash
docker compose stop
cp compose.yaml.old compose.yaml
find proxy -mindepth 1 -delete
cp -r proxy.old/. proxy/
sed -i 's/^RAG_ENGINE_VERSION=.*/RAG_ENGINE_VERSION=<옛 번호>/' .env
docker run --rm -v <호스트 폴더>:/from:ro --entrypoint sh <데이터베이스 이미지> -c 'tar tzf /from/postgres.tar.gz > /dev/null'
docker run --rm -v <호스트 폴더>:/from:ro --entrypoint sh <데이터베이스 이미지> -c 'tar tzf /from/data.tar.gz > /dev/null'
```

두 명령이 모두 종료 코드 0일 때만 이어 갑니다. 끝이 잘린 파일을 비운 볼륨에 풀어 넣으면 볼륨이 올린 뒤의 데이터도 떠 둔 데이터도 아닌 채가 되기 때문입니다. 비우고 풀어 넣을 때는 붙이는 자리가 뜰 때와 거꾸로입니다. 볼륨을 쓸 수 있게 `/to`에 붙이고, 떠 둔 파일이 있는 호스트 폴더를 읽기 전용으로 `/from`에 붙입니다.

```bash
docker run --rm -v rag-engine_postgres:/to --entrypoint sh <데이터베이스 이미지> -c 'find /to -mindepth 1 -delete'
docker run --rm -v rag-engine_postgres:/to -v <호스트 폴더>:/from:ro --entrypoint tar <데이터베이스 이미지> xzf /from/postgres.tar.gz -C /to
docker run --rm -v rag-engine_data:/to --entrypoint sh <데이터베이스 이미지> -c 'find /to -mindepth 1 -delete'
docker run --rm -v rag-engine_data:/to -v <호스트 폴더>:/from:ro --entrypoint tar <데이터베이스 이미지> xzf /from/data.tar.gz -C /to
docker compose up -d --wait --wait-timeout 1800 --remove-orphans
```

이 블록은 한 줄씩 종료 코드를 보며 칩니다. 비우기나 풀어 넣기가 실패하면(디스크 공간이 모자라거나 권한 문제가 나는 경우) 다음 줄로 가지 않고 마지막 줄의 띄우기도 치지 않습니다. 앞서 `tar tzf`로 읽어 본 것은 파일이 온전하다는 것만 말하고 풀어 넣기가 끝까지 되는지는 말하지 않기 때문입니다. 까닭을 고친 뒤 그 볼륨의 비우기와 풀어 넣기 두 줄을 처음부터 다시 칩니다. 비우기가 그때까지 풀린 파일을 모두 지웁니다.

서비스를 모두 멈춘 채로 두 볼륨을 `tar czf`로 뜨고 `find /to -mindepth 1 -delete`로 비우고 `tar xzf`로 풀어 넣었을 때 소유와 모드와 파일 내용이 같았고 스택이 다시 떴습니다(개발 PC). 그 실행은 `docker run --entrypoint tar`로 `tar`를 바로 돌렸습니다. 위의 `set -C; umask 077; tar czf - … > 파일` 꼴과 `tar tzf` 읽어 보기는 명령마다 따로 쟀고, 이 안내의 명령을 처음부터 끝까지 이어 붙여 친 실행은 없습니다. 리눅스 호스트의 폴더에 둔 떠 둔 파일의 주인과 `0.1.0-rc.3`의 이미지로 만든 볼륨에서 실제로 올리는 것도 재지 않았습니다.

## 15. 관리자 페이지와 관리 포트

관리자 페이지는 사람이 브라우저로 로그인해 문서를 올리고 지우고, 원천을 동기화하고, 검색 결과를 확인하는 화면입니다. 프록시가 관리 포트(기본 8443)를 듣고, 그 포트로 온 요청을 모두 관리자 페이지 컨테이너(`admin`)로 넘깁니다. 이 컨테이너가 화면이 부르는 API(`/api/` 아래)를 서버로 중계합니다. API 포트와 인증서가 같습니다. 첫 계정을 만드는 법과 여는 주소는 5절에 있습니다.

### 열 포트와 닫는 법

- 방화벽에서 열 포트는 API 포트(기본 443)와 관리 포트 둘입니다. 관리 포트에는 운영자가 쓰는 기계의 주소만 닿게 좁히기를 권합니다. 로그인이 있어도 그 포트에 닿는 누구나 로그인 화면과 아래의 본문 받기를 부를 수 있기 때문입니다. 좁히는 길은 1절에 적은 대로 서버 기계 안으로 닫거나(아래), Docker 트래픽에 걸리는 필터와 앞단 장비를 쓰는 것이고, `ufw` 같은 호스트 방화벽만으로는 좁혀지지 않을 수 있습니다.
- 번호를 바꾸려면 `.env`에 `RAG_ENGINE_ADMIN_PORT=<번호>`를 적고 `docker compose up -d`를 칩니다. API 포트와 겹치지 않는 번호를 씁니다. 컨테이너 안의 번호(9443)는 바뀌지 않습니다.
- 서버 기계 안에서만 열리게 닫으려면 `.env`에 `RAG_ENGINE_ADMIN_BIND=127.0.0.1`을 적고 `docker compose up -d`를 칩니다. 다른 기계에서는 관리 포트가 닿지 않습니다. 그 기계에서 화면을 쓸 때는 SSH 포트 전달(`ssh -L 8443:127.0.0.1:8443 <서버>`)을 열고 브라우저로 `https://localhost:8443`을 엽니다. 3-2의 인증서 명령은 `localhost`를 대체 이름에 넣으므로 이름은 맞고, 스스로 서명했으면 경고만 보입니다.
- 관리 포트에서는 `/mcp`와 `/health`가 열리지 않습니다(404). MCP 클라이언트와 프로그램은 API 포트만 씁니다. 관리 포트로 온 인증 토큰 요청은 막지 않습니다. `/api/` 아래의 경로면 서버가 API 포트에서와 같이 판정합니다. 다만 보장하는 길은 API 포트입니다.
- 관리 포트에서 받은 로그인 쿠키는 API 포트에서 쓰이지 않습니다. API 포트의 프록시 설정이 서버로 넘기는 모든 요청에서 `Cookie` 머리를 지우고, 로그인 경로와 계정 경로를 열지 않기 때문입니다. 자기 프록시를 쓰는 설치가 옮길 것은 10절에 있습니다.

API 포트(MCP 클라이언트와 프로그램이 부르는 포트)는 아래처럼 바꾸고 닫습니다.

- 번호를 바꾸려면 `.env`에 `RAG_ENGINE_API_PORT=<번호>`를 적고 `docker compose up -d`를 칩니다. 관리 포트와 겹치지 않는 번호를 씁니다. 컨테이너 안의 번호(8443)는 바뀌지 않습니다. 서버 이름 설정(`RAG_ALLOWED_HOSTS`)과 인증서는 고칠 것이 없습니다.
- 서버 기계 안에서만 열리게 닫으려면 `.env`에 `RAG_ENGINE_API_BIND=127.0.0.1`을 적고 `docker compose up -d`를 칩니다. 그러면 서버 기계 자신에서 `127.0.0.1`이나 `localhost`로 부른 것만 닿습니다. 다른 기계의 MCP 클라이언트와, 다른 기계에서 문서를 보내거나 관리 API를 부르거나 `/health`를 살피는 프로그램은 닿지 못합니다. 같은 기계에서 컨테이너 안에 도는 프로그램도, 서버 기계의 네트워크를 그대로 쓰게 띄운 것(`network_mode: host`)이 아니면 닿지 못합니다. 그런 컨테이너의 `127.0.0.1`은 그 컨테이너 자신이라 서버 기계를 다른 주소로 불러야 하기 때문입니다. 리눅스에서 쳐 보니 그 주소(Docker 브리지 주소)로 부른 것은 거부됐고, `network_mode: host`로 띄운 컨테이너에서 부른 것은 닿았습니다. 컨테이너 안의 프로그램이 이 포트를 써야 하는데 서버 기계의 네트워크를 쓰게 띄울 수 없는 설치는 `127.0.0.1`로 닫지 마십시오.
- 닫은 뒤에 다른 기계에서 잠깐 써야 하면 SSH 포트 전달(`ssh -L 9443:127.0.0.1:<번호> <서버>`)을 열고 그 기계에서 `https://localhost:9443`으로 부릅니다. 앞의 `9443`은 그 기계에서 비어 있는 다른 번호로 바꿔도 됩니다. 인증서에 `localhost`가 들어 있지 않으면 아래에 적은 `curl --resolve`처럼 서버 이름을 그대로 쓰면서 `127.0.0.1`로 보냅니다.
- 바꾼 값을 적용하는 동안에는 검색과 문서 올리기가 잠깐 멈춥니다. `docker compose up -d`가 `proxy`, `server`, `worker` 컨테이너를 다시 만들고 `migrate`를 다시 돌리기 때문입니다. `admin`, `postgres`, `qdrant`, `embedding`은 그대로 돕니다.
- 되돌리려면 `.env`의 그 줄을 지우고 같은 명령을 다시 칩니다. 그러면 기본값(443, 모든 주소)으로 돌아갑니다.

적은 번호와 주소로 포트를 열 수 없으면 `docker compose up -d`가 종료 코드 1로 끝나고 `proxy`가 뜨지 않습니다. `proxy` 컨테이너 하나가 두 포트를 함께 열기 때문에 관리 포트까지 닫힙니다. 관리 포트와 같은 번호, 다른 프로그램이 이미 쓰는 번호, 서버 기계에 없는 주소가 그런 값입니다. 값을 고치고 같은 명령을 다시 치면 풀립니다. 번호 자리의 글자(`abc`), 65535를 넘는 번호, 주소 자리의 `localhost` 같은 이름은 `docker compose`가 설정을 읽는 단계에서 종료 코드 1로 거절하므로, 떠 있던 컨테이너는 그대로입니다.

여는 주소가 `0.0.0.0`(기본)이나 `127.0.0.1`이면 서버 기계 안에서는 `https://localhost:<번호>`로 부릅니다(번호가 443이면 `:<번호>`는 빼도 됩니다). 여는 주소를 다른 주소 하나로 적었으면 서버 기계 안에서도 그 주소로 온 것만 받습니다. 서버는 `localhost`와 `127.0.0.1`이라는 이름을 늘 받으므로 `RAG_ALLOWED_HOSTS`에 더 적지 않습니다. 3-2의 명령으로 만든 인증서에는 `localhost`가 들어 있습니다. `localhost`가 들어 있지 않은 인증서를 쓰면 이름이 맞지 않아 클라이언트가 거절합니다. 그때는 아래처럼 서버 이름을 그대로 쓰면서 서버 기계로 보냅니다.

```bash
curl --resolve <이름>:<번호>:127.0.0.1 https://<이름>:<번호>/health
```

여는 주소를 다른 주소 하나로 적었으면 `127.0.0.1` 자리에 그 주소를 적습니다.

한 기계에 다른 제품을 함께 두면 제품마다 서버 이름을 다르게 쓰기를 권합니다. 브라우저는 쿠키를 보낼 때 포트를 가리지 않습니다. 그래서 두 제품이 같은 서버 이름을 쓰면, 관리자 페이지에 로그인한 브라우저로 다른 제품을 `https`로 열 때 rag-engine의 로그인 쿠키가 그 제품의 서버로도 갑니다. 그 제품이 받은 쿠키를 기록에 남기거나 뚫리면 운영자의 로그인을 빼앗길 수 있습니다. 까닭은 하나 더 있습니다. 프록시는 응답마다 `Strict-Transport-Security` 머리(이 서버 이름은 1년 동안 `https`로만 열라고 브라우저에 알리는 줄)를 붙입니다. 브라우저는 이것도 포트를 가리지 않고 지키므로, 같은 서버 이름에서 `http`로 여는 다른 제품은 그 브라우저에서 열리지 않을 수 있습니다(브라우저로 확인하지는 않았습니다).

### 큰 파일을 올릴 때의 메모리

화면으로 파일을 올리면 관리자 페이지 컨테이너가 본문을 메모리에 든 채 서버로 넘깁니다. 올리는 동안 그 컨테이너의 메모리가 파일 크기에 가깝게 늘고, 올린 뒤에도 보내기 전의 값으로 돌아가지 않습니다. 관리자 페이지와 같은 설정의 작은 Next 앱을 개발 PC에서 한 번씩 재 보니 100MiB 파일 하나를 올리는 동안 49MiB에서 149MiB로, 400MiB 파일 하나에서는 164MiB에서 455MiB로 늘었습니다. 같은 컨테이너에서 다음 올리기 전에 읽은 값은 각각 149MiB와 458MiB였습니다. 이 컨테이너가 평소에 쓰는 메모리는 재지 않았습니다. `RAG_MAX_UPLOAD_MB`를 크게 올리는 설치는 그 크기만큼의 메모리를 이 컨테이너에 잡아 두십시오. 서버 `/tmp`의 크기(`RAG_ENGINE_SERVER_TMP_SIZE`)도 함께 올립니다(3-1).

화면으로 올리는 파일의 상한은 `RAG_MAX_UPLOAD_MB`(기본 100)이고, 화면이 보내기 전에 넘는 파일을 거절합니다. 관리자 페이지 컨테이너는 이 값을 뜰 때 읽으므로 `.env`를 고친 뒤 `docker compose up -d`로 서버와 관리자 페이지를 다시 만들면 됩니다.

관리자 페이지가 파일을 서버로 넘기는 길(중계)의 본문 한도(`experimental.proxyClientMaxBodySize`)와 서버로 나가는 연결의 30초 한도(`experimental.proxyTimeout`)는 Next의 실험 기능입니다. Next를 올리는 릴리스에서 이름이나 동작이 바뀔 수 있으므로, 새 릴리스로 올린 뒤에는 큰 파일 하나를 화면으로 올려 보십시오.

### 관리 포트가 받는 본문의 한도와 동시에 받는 올리기

관리자 페이지 컨테이너는 넘어온 본문을 메모리에 들기 때문에, 프록시(`proxy/site.conf`의 관리 포트 `server` 블록)가 본문의 크기를 경로로 갈라 막습니다.

- 파일을 올리는 경로(`/api/v1/ingest/` 아래) 밖의 모든 경로는 본문을 1MiB까지만 받습니다(`client_max_body_size 1m`). 넘으면 프록시가 413으로 답합니다. 화면이 보내는 JSON 본문은 이보다 훨씬 작습니다.
- 파일을 올리는 경로는 본문의 크기를 막지 않습니다(`client_max_body_size 0`). 상한은 관리자 페이지의 중계와 서버가 `RAG_MAX_UPLOAD_MB`로 판정합니다. 대신 그 관리 포트 전체에서 동시에 열려 있는 요청을 넷까지로 묶습니다(`limit_conn admin_upload 4`). 다섯째 요청에는 프록시가 503으로 답합니다. 화면은 파일을 하나씩 차례로 보내므로 운영자 넷이 한꺼번에 올릴 때까지는 걸리지 않습니다. 묶지 않으면 관리 포트에 닿는 누구나 로그인하지 않고도 큰 본문을 여러 개 보내 그 컨테이너의 메모리를 채울 수 있습니다. 묶은 뒤에 이 경로로 로그인 없이 들게 할 수 있는 양은 넷에 중계의 한도를 곱한 만큼입니다(기본값에서 404MiB, 곱셈으로 낸 값이고 재지 않았습니다). 그 밖의 경로는 연결마다 1MiB까지 받고 연결의 수는 묶지 않으므로(상한은 nginx의 `worker_connections`입니다) 이 곱에 들지 않습니다. 작업 프로세스 하나가 받는 연결 1024개(`proxy/nginx.conf`)에 1MiB를 곱하면 약 1GiB까지 쥘 수 있는 셈이고(곱셈 값이며 재지 않았습니다), 이 묶음이 컨테이너의 메모리 총량을 막아 주지는 않습니다. 로그인 없이 올리기를 되풀이하면 메모리가 계속 쌓이는지도 재지 않았습니다.
- 1MiB와 넷은 재지 않고 정한 값입니다. 운영자가 `proxy/site.conf`에서 고치고 10절의 두 명령으로 다시 읽힙니다.

관리자 페이지 이미지는 Node 서버가 요청 하나를 다 받는 데 거는 한도(기본 300초)를 풀어 두었습니다. 100MiB 파일을 느린 회선으로 올리는 운영자가 5분을 넘겨도 끊기지 않게 하려는 것입니다. 5MiB 파일을 4KiB씩 0.3초마다 보내는 올리기를, 한도를 둔 서버는 309.9초에 408로 끊었고 한도를 푼 서버는 397.6초에 끝까지 받았습니다(개발 PC에서 각각 한 번씩 쟀습니다). 프록시와 이 관리자 페이지 이미지를 거쳐서도 20초마다 한 바이트씩 340초 동안 보낸 올리기가 340초 뒤 200으로 끝까지 갔습니다(개발 PC에서 한 번 쟀습니다. 서버 자리에는 받은 바이트 수만 답하는 작은 Node 서버를 두었으므로, 이 값은 이미지의 한도 해제와 프록시의 설정이 길을 막지 않는다는 것만 보입니다). 대신 서버가 느린 본문을 쥔 연결을 끊어 주지 않으므로 프록시가 막습니다. 본문을 읽는 두 번의 사이가 30초를 넘으면 프록시가 끊도록(`client_body_timeout 30s`) 설정했고, 올리는 연결은 위처럼 넷으로 묶습니다. 30초 선에서 실제로 끊기는지는 재지 않았고 nginx 설명서의 동작에 기댄 것입니다. 30초마다 한 바이트씩 보내며 자리를 쥐는 연결은 막지 못합니다. 그 자리를 쥐는 동안 막히는 것은 화면의 파일 올리기와 밀어 넣는 원천의 문서 지우기이고, 로그인, 문서 보기, 동기화, 검색 시험은 그대로 됩니다. 관리 포트에 닿는 범위를 좁히는 것이 가장 확실한 막이입니다.

### compose.yaml이나 site.conf를 고쳐 쓰는 설치가 합칠 줄

묶음의 파일을 그대로 쓰지 않는 설치(고쳐 쓴 `compose.yaml`이나 `proxy/site.conf`, 자기 프록시)는 아래를 새 묶음의 파일에서 옮깁니다.

- `compose.yaml`: `admin` 서비스 블록 전체와 `proxy`의 `ports`에 더한 한 줄(`"${RAG_ENGINE_ADMIN_BIND:-0.0.0.0}:${RAG_ENGINE_ADMIN_PORT:-8443}:9443"`)입니다. 프록시는 `admin`의 건강을 기다리지 않으므로 `depends_on`은 더하지 않습니다.
- `compose.yaml`: `proxy`의 `ports`에서 API 포트를 여는 줄은 `"${RAG_ENGINE_API_BIND:-0.0.0.0}:${RAG_ENGINE_API_PORT:-443}:8443"`입니다. 고쳐 쓰는 `compose.yaml`에 이 줄을 옮기지 않으면 `.env`에 적은 두 설정이 오류 없이 무시되고, 그 파일의 포트 줄에 적힌 번호와 주소(고치지 않은 옛 줄이면 모든 주소의 443)에서 열립니다. 번호나 여는 주소를 바꾸려고 `compose.yaml`을 고쳐 쓰던 설치는 새 파일을 그대로 쓰고, 쓰던 번호와 여는 주소를 둘 다 `.env`에 적으십시오. 번호만 적으면 서버 기계 안으로 닫아 쓰던 포트가 오류 없이 모든 주소에서 열립니다.
- `proxy/site.conf`: `upstream up_admin` 블록, `limit_conn_zone $server_port zone=admin_upload:64k;` 줄, 파일 끝의 `listen 9443 ssl;`을 가진 `server` 블록 전체입니다. 앞의 두 가지 가운데 어느 하나라도 없으면 그 `server` 블록이 설정 검사(`nginx -t`)에서 실패합니다.
- 자기 프록시를 쓰는 설치는 위 `server` 블록이 하는 일을 자기 프록시에서 합니다. 인증서와 TLS 버전은 API 포트와 같게 하고, 본문을 모으지 않으며(`proxy_request_buffering off`), 파일을 올리는 경로(`/api/v1/ingest/`) 밖의 본문은 1MiB로 막고, 올리는 경로의 동시 요청을 묶고, 관리자 페이지가 보내는 `Cookie` 머리를 지우지 않으며, `Host` 머리를 포트째 넘기는 것입니다. 까닭은 위 절들에 있습니다.

## 16. 백업과 복원

백업 파일 하나는 데이터베이스와 파일 저장소를 한 시점으로 묶은 파일입니다. 이름은 `rag-engine-<시각>-<꼬리>.backup`(예: `rag-engine-20261207T011200Z-daily.backup`)이고, 서버와 작업자 컨테이너의 `/backups`, 곧 볼륨 `rag-engine_backups`에 쌓입니다. 꼬리는 만든 길을 가리킵니다. 예약이 만들면 예약의 이름이고, 화면의 '지금 백업'이면 `now`, 명령으로 만들면 `command`입니다. 백업하는 동안에도 검색과 문서 올리기는 멈추지 않습니다.

리랭커를 켠 설치는 아래 `docker compose` 명령마다 `--profile reranker`를 붙입니다(9절).

### 백업에 담기는 것과 담기지 않는 것

백업에 담기는 것은 둘입니다.

- 데이터베이스 전체: 문서와 조각과 색인, 원천의 설정, 운영자 계정, 인증 토큰, 로그인 기록, 로그인 증표에 서명하는 키입니다.
- 파일 저장소(`rag-engine_data`)의 원본 문서입니다.

백업에 담기지 않는 것은 설치 폴더의 파일들입니다. 서버를 새로 세울 때 필요하므로 백업과 따로 보관하십시오.

- `.env`: 서버 이름과 설정 값이 들어 있습니다. 비밀 값이 들어 있으므로 백업 파일처럼 남이 읽지 못하게 둡니다.
- `tls/`: 인증서와 키입니다.
- `sources/`(또는 `.env`의 `RAG_ENGINE_SOURCES_DIR`이 가리키는 폴더): 서버 폴더의 문서를 가져오는 원천의 문서 파일입니다. 백업에는 그 문서에서 만든 조각이 들지만 파일 자체는 들지 않습니다. 복원한 서버에도 같은 폴더가 붙어 있어야 합니다.
- `models/`: 폐쇄망이면 새 서버에도 모델 폴더가 있어야 합니다(12절). 인터넷이 열려 있으면 첫 시작이 다시 내려받습니다.
- 고쳐 쓴 `compose.yaml`, `proxy/`의 파일, `compose.override.yaml`: 묶음에서 다시 풀 수 있는 파일이지만 고친 값은 묶음에 없습니다.

### 예약으로 저절로 백업하기

관리자 페이지에 시스템 관리자로 로그인해 왼쪽 메뉴의 "백업"을 엽니다(5절의 "백업 예약 만들기"와 같은 화면입니다). "예약 생성"을 누르고 이름, 일정, 보관 개수를 정합니다. 일정은 `.env`의 `RAG_SCHEDULE_TIMEZONE`의 시간대로 읽습니다. 예약마다 그 예약이 만든 백업을 보관 개수만큼 남기고 더 오래된 것을 지웁니다. '지금 백업'과 명령으로 만든 백업은 세지 않아 저절로 지워지지 않습니다. 켜진 예약이 하나도 없거나, 예약이 가장 최근에 만들려던 백업이 실패했거나, 제때 돌지 않았으면 대시보드가 경고를 보입니다. 화면의 '지금 백업'은 예약과 상관없이 백업을 하나 만듭니다.

백업 화면은 만든 백업의 목록과, 백업 볼륨이 든 디스크의 남은 자리를 보입니다. 백업은 서버 기계 안의 볼륨에 쌓이므로, 아래 "꺼내기"로 다른 기계에도 두십시오.

### 명령으로 만들기

예약을 기다리지 않고 지금 백업을 만들 때, 그리고 업그레이드 전에 씁니다. 서버와 작업자가 멈춰 있어도 돌고 떠 있어도 돕니다.

```bash
docker compose run --rm --no-deps server rag-engine backup create
```

성공하면 표준 출력에 만든 백업의 이름 한 줄만 찍고 종료 코드가 0입니다. 진행과 까닭은 표준 오류에 찍습니다. 종료 코드는 셋입니다. 0은 성공, 1은 실패나 거절, 2는 인자가 틀린 것입니다. 실패하면 표준 출력에는 아무것도 찍지 않습니다. 스크립트가 터미널 없이 부를 때는 `-T`를 더합니다(`docker compose run --rm --no-deps -T server rag-engine backup create`).

`rag-engine backup`의 하위 명령(`create`, `list`, `delete`, `restore`)은 모두 데이터베이스가 떠 있을 때 칩니다. `--no-deps`는 데이터베이스를 띄우지 않기 때문입니다. 서비스를 멈추는 `docker compose stop server worker admin`은 데이터베이스를 멈추지 않으므로 그 뒤에도 그대로 칠 수 있습니다. 데이터베이스에 닿지 못하면 `docker compose up -d --wait postgres`로 먼저 띄우라는 글을 찍고 종료 코드 1로 끝납니다.

`backup list`는 줄마다 이름, 바이트 수, 상태(`complete`, `failed`, `running`)를 탭으로 갈라 최근 것부터 찍습니다. `backup delete <이름>`은 다 된 백업이나 실패 기록을 지웁니다.

작업자가 만든 백업(예약이나 '지금 백업')이 `dump_failed`로 실패해 까닭을 더 알아야 하면, `backup create`를 명령으로 돌려 보십시오. 도구가 낸 글이 명령을 친 터미널에 그대로 보입니다. 서버 로그에는 실패 코드와 도구의 이름, 종료 코드만 남습니다.

### 꺼내기

백업을 서버 밖으로 꺼내 현재 폴더에 둡니다. 서버 컨테이너가 있으면 되고, 도는 동안에도 멈춘 동안에도 됩니다.

```bash
docker compose cp server:/backups/<파일 이름> ./
```

백업은 다른 기계에도 두세요. 서버 기계가 사라지거나 `docker compose down -v`를 치면 서버 안의 백업도 함께 사라집니다.

### 넣기

꺼내 둔 백업 파일을 서버의 백업 볼륨에 넣습니다. 새 서버처럼 서버 컨테이너가 아직 없는 기계에서도 됩니다. 호스트 폴더에 있는 `<파일 이름>`이 표준 입력으로 들어가 컨테이너의 사용자가 새로 씁니다.

```bash
docker compose run --rm --no-deps -T --entrypoint sh server -c 'set -C; umask 077; cat > /backups/<파일 이름>' < <파일 이름>
```

`set -C`는 같은 이름의 파일이 이미 있으면 덮어쓰지 않고 실패하게 합니다. `umask 077`은 넣은 파일을 주인만 읽게 합니다. `docker compose cp`로 넣는 길은 안내하지 않습니다. 서버 컨테이너가 없는 새 서버에서는 `no container found for service "server"`로 실패하고, 옵션에 따라 넣은 파일의 주인이 달라지며, 주인이 서버의 사용자가 아니면서 주인만 읽는 파일은 서버가 읽지 못하기 때문입니다.

### 같은 서버에 복원하는 차례

서비스를 멈추고, 복원 명령을 치고, 띄웁니다. 관리자 페이지의 백업 화면의 복원 칸에도 같은 명령이 있습니다.

```bash
docker compose stop server worker admin
docker compose run --rm --no-deps server rag-engine backup restore <파일 이름>
docker compose up -d --wait
```

`<파일 이름>`은 백업 폴더의 다 된 백업 파일 이름입니다. 경로는 받지 않습니다. 복원 명령은 먼저 읽기만 하는 확인을 하고, 덮어쓸 것(데이터베이스의 이름과 문서의 수, 파일 저장소의 원본 수)과 되돌릴 백업(이름, 만든 릴리스, 만든 때, 모양 번호, 원본 수)을 보인 뒤 `y`를 묻습니다. `y`가 아니면 아무것도 바꾸지 않고 종료 코드 1로 끝납니다. 확인에서 하나라도 어긋나면 까닭을 찍고 아무것도 바꾸지 않은 채 종료 코드 1로 끝납니다. 서버나 작업자가 떠 있어 데이터베이스에 다른 접속이 있을 때, 파일이 깨졌거나 끝이 잘렸을 때, 이 서버보다 새 릴리스가 만든 백업일 때, 백업 명령이 없던 릴리스의 데이터일 때가 그 예입니다.

스크립트가 `-T`로 터미널 없이 부를 때는 확인을 물을 수 없으므로 `--yes`를 줍니다. 터미널이 아닌데 `--yes`가 없으면 거절합니다.

```bash
docker compose run --rm --no-deps -T server rag-engine backup restore <파일 이름> --yes
```

데이터베이스는 한 번에 한 트랜잭션으로 바꾸므로 어디서 실패해도 복원 전 그대로입니다. 그 뒤 파일 저장소의 원본을 모두 지우고 백업의 원본을 채웁니다. 원본을 채우다 실패하면 데이터베이스는 이미 복원된 채이고, 명령이 그 사실을 알리며 종료 코드 1로 끝납니다. 같은 명령을 다시 돌리면 처음부터 다시 복원해 맞춥니다. 복원은 `migrate`를 돌리지 않습니다. 옛 릴리스의 백업이면 끝에 치는 `docker compose up -d --wait`가 먼저 돌리는 `migrate`가 데이터베이스를 지금 릴리스의 모양으로 올립니다.

### 새 서버에 복원하는 차례

아무것도 띄우지 않은 새 서버(기계)에 복원하는 차례는 다섯입니다.

1. 설치 폴더를 준비합니다. 새 기계에서 묶음을 풀고(2절) 따로 보관해 둔 `.env`, `tls/`, `sources/`의 문서 파일을 둡니다. 폐쇄망이면 `models/`와 이미지도 준비합니다(12절). 묶음의 번호는 백업을 만든 서버와 같거나 더 새것이어야 합니다. 옮겨 온 `.env`에 여는 주소(`RAG_ENGINE_API_BIND`, `RAG_ENGINE_ADMIN_BIND`)를 적어 두었으면 새 기계의 주소로 고칩니다. 옛 기계의 주소가 새 기계에 없으면 프록시가 뜨지 않아 두 포트가 모두 닫힙니다.
2. 데이터베이스만 띄웁니다.
3. 백업 파일을 넣습니다("넣기").
4. 복원 명령을 칩니다.
5. 모두 띄웁니다.

```bash
docker compose up -d --wait postgres
```

```bash
docker compose run --rm --no-deps -T --entrypoint sh server -c 'set -C; umask 077; cat > /backups/<파일 이름>' < <파일 이름>
docker compose run --rm --no-deps -T server rag-engine backup restore <파일 이름> --yes
docker compose up -d --wait
```

데이터베이스를 먼저 띄우는 까닭은 복원 명령의 `--no-deps`가 데이터베이스를 띄우지 않기 때문입니다. 띄우기 전에 복원 명령을 치면 데이터베이스에 닿지 못했다는 글과 함께 종료 코드 1로 끝납니다. 스택을 먼저 다 띄우지 않는 까닭은 서버와 작업자가 뜨면 복원 명령이 데이터베이스의 다른 접속 때문에 거절하기 때문입니다.

첫 시작은 임베딩 모델을 내려받으므로(4절) 5단계가 몇 분 걸릴 수 있습니다. 직접 입력하는 터미널에서 복원할 때는 4단계의 `-T`와 `--yes`를 빼도 됩니다. 그러면 덮어쓸 것을 보인 뒤 `y`를 묻습니다.

### 복원한 뒤 확인할 것

복원 명령은 끝에 "확인할 것" 다섯을 찍습니다. 복원이 데이터에 손댄 것이 있어서입니다. 복원은 일정이 있는 가져오는 원천을 일시 중지로 돌리고, 백업한 순간에 대기 중이거나 돌던 동기화를 취소하고, 백업 예약을 모두 꺼 둡니다. 그 순간에 대기 중이거나 돌던 다른 백업 작업은 실패(`restore_cancelled`)로 닫습니다. 그 순간에 대기 중이거나 돌던 평가도 같은 사유로 실패로 닫으니, 필요하면 다시 시작합니다. 복원이 멈춘 원천이나 꺼 둔 예약과 전부터 멈추거나 꺼져 있던 것은 나누어 찍습니다. 운영자가 일부러 멈춰 둔 것을 다시 켜지 않게 하려는 것입니다.

1. 일시 중지한 원천: 원천 폴더(`sources/`)가 붙었는지 본 뒤 원천마다 '지금 동기화'를 한 번 돌리고 '다시 시작'을 누릅니다. 백업은 원천에서 지운 문서도 들고 있으므로 동기화가 그 지움을 다시 반영합니다. '지금 동기화'가 `source_unreadable`이나 `nothing_accepted`로 실패하면 원천 폴더가 붙었는지 다시 봅니다. 백업한 뒤에 폴더를 일부러 비운 원천이면 '빈 목록도 반영'(`apply_empty`)을 켜고 다시 돌립니다. 서버는 폴더가 붙지 않은 것과 폴더를 정말 비운 것을 가르지 못하고 둘 다 같은 실패로 남깁니다. 거꾸로 폴더가 붙지 않은 자리에 문서 형식의 파일이 하나라도 놓여 있으면 동기화가 실패하지 않고 그 목록대로 돕니다. 목록에 없는 문서는 임시 삭제되지만, 보관 기간(`RAG_DELETED_RETENTION_DAYS`) 안에 폴더를 바로 붙이고 다시 동기화하면 돌아옵니다.
2. 꺼 둔 백업 예약: 백업 화면에서 예약과 보관 개수를 본 뒤 켭니다.
3. 밀어 넣는 원천(수집 API나 화면의 올리기로 문서를 받은 원천)에서 백업한 뒤에 지운 문서는 되살아납니다. 동기화가 다시 지우지 못하므로 지울 문서는 다시 지웁니다.
4. 백업한 뒤에 막은 계정과 회수한 인증 토큰이 되살아납니다. 비밀번호도 백업한 때의 것으로 돌아갑니다. 다시 막거나 회수하고 바꿉니다.
5. 백업이 새었다고 보면 서명 키를 바꿉니다.

```bash
docker compose exec server rag-engine rotate-signing-key
```

그 밖에 `docker compose ps`로 상태를 보고(4절), 문서를 찾아 7절처럼 검색이 되는지 봅니다.

오래된 백업을 복원하면 작업자가 뜬 뒤 하루에 한 번 도는 정리 작업이 복원한 날을 기준으로 보관 기간(`RAG_DELETED_RETENTION_DAYS`)이 지난 문서와 원천을 완전히 지웁니다. 백업을 만든 뒤 오래 지났다면 복원 전에 이 점을 헤아리십시오.

### 백업 파일을 다루는 법

백업 파일은 비밀 파일입니다. 아래 네 가지를 지키십시오.

1. 백업 파일에는 로그인 증표를 서명하는 키, 비밀번호와 인증 토큰의 해시, 접속 주소가 든 로그인 기록, 가려지지 않은 문서의 본문이 들어 있습니다. 원천의 설정에 비밀 값을 넣은 커넥터를 쓰는 설치에서는 그 값도 들어 있습니다. 서명 키를 가진 사람은 로그인 증표를 지어낼 수 있습니다.
2. 다른 기계에 둘 때도 남이 읽지 못하게 둡니다. 서버가 만드는 백업 파일은 주인만 읽는 모드(600)로 만들어지고, "넣기" 명령도 같은 모드로 씁니다. 꺼내 옮긴 파일의 모드와 접근 권한은 옮긴 곳에서 지키십시오.
3. 새었다고 보면 위 5번의 `rag-engine rotate-signing-key`를 돌립니다. 서명 키를 바꾸지 않으면 계정을 막거나 비밀번호를 바꿔도 이미 지어낸 로그인 증표는 막히지 않습니다. 새는 비밀은 서명 키만이 아니므로 계정의 비밀번호와 인증 토큰도 바꿉니다.
4. 출처를 아는 백업만 복원합니다. 복원은 데이터베이스와 원본 파일을 백업의 내용으로 덮어씁니다.

## 17. 문제가 생겼을 때

검색이 안 되거나 문서가 색인되지 않거나 화면이 열리지 않을 때, 도움을 청하기 전에 진단 묶음을 만드십시오. 진단 묶음은 설치가 어떤 상태인지 적은 파일 하나(JSON)입니다. 데이터베이스에 닿는지, 마이그레이션을 돌렸는지, 문서가 색인되어 있는지, 임베딩 서버와 리랭커와 관리자 페이지 컨테이너가 답하는지, 원천 폴더를 읽을 수 있는지를 점검한 결과와, 설치를 살필 때 필요한 사실이 들어 있습니다. 이 파일 하나만 읽어도 어디가 막혔는지 가를 수 있도록 만들었습니다.

묶음은 서버 컨테이너의 `/diag`, 곧 볼륨 `rag-engine_diag`에 쌓입니다(11절). 묶음을 만드는 데 데이터베이스가 떠 있을 필요는 없습니다. 데이터베이스가 꺼져 있으면 그 사실이 점검 결과에 적힙니다.

### 화면으로 만들기

관리자 페이지에 시스템 관리자로 로그인해 왼쪽 메뉴의 "시스템"을 엽니다. 머리의 "진단 묶음 생성"을 누르면 서버가 설치를 점검하고 묶음을 하나 만듭니다. 점검하는 중에는 단추가 꺼지고 "점검하는 중입니다."가 보입니다. 끝나면 목록 맨 위에 새 묶음이 나타나고, 위의 상자가 그 묶음의 점검 결과를 보입니다. 목록의 "내려받기"로 파일을 받습니다.

화면은 점검을 20초에서 끊습니다. 그동안 끝내지 못한 점검은 결과에 "확인 못 함"으로 적힙니다. 관리자 페이지의 중계가 30초 안에 답을 받지 못하면 "30초 안에 답을 받지 못했습니다"가 뜨는데, 이때도 서버가 묶음을 만들었을 수 있으니 "새로 고침"을 눌러 목록을 먼저 보십시오.

### 명령으로 만들기

화면을 쓸 수 없을 때(데이터베이스가 꺼졌거나 관리자 페이지가 뜨지 않을 때, 로그인할 수 없을 때) 서버 기계에서 명령으로 만듭니다. 서버가 멈춰 있어도 돕니다. 데이터베이스와 준비 명령을 기다리지 않습니다.

```bash
docker compose run --rm --no-deps server rag-engine diag create
```

표준 출력에는 만든 묶음의 이름 한 줄만 찍힙니다(예: `rag-engine-diag-20261213T012005Z-command.json`). 점검 결과는 표준 오류에 점검마다 한 줄씩 `[문제] 데이터베이스 연결: …`처럼 찍히고, 그 사이에 서버의 로그 줄(JSON)이 섞여 나옵니다. 점검에 문제가 있어도 묶음을 만들었으면 종료 코드는 0입니다. 묶음을 쓰지 못했거나 설정을 읽지 못하면 까닭을 찍고 1이고, 인자가 틀리면 2입니다. 명령은 점검을 5분까지 기다립니다.

묶음의 이름은 목록으로 봅니다. 줄마다 이름과 바이트 수를 탭으로 갈라 최근 것부터 찍습니다.

```bash
docker compose run --rm --no-deps server rag-engine diag list
```

### 꺼내기

묶음을 서버 밖으로 꺼내 현재 폴더에 둡니다. `<파일 이름>` 자리에는 위에서 본 묶음의 이름을 넣습니다. 서버 컨테이너가 있으면 되고, 도는 동안에도 멈춘 동안에도 됩니다.

```bash
docker compose cp server:/diag/<파일 이름> ./
```

한 번도 띄우지 않았거나 `docker compose down`으로 컨테이너를 지운 설치에서는 이 명령이 `no container found for service "server"`를 내고 종료 코드 1로 끝납니다. 이때는 두 단계로 합니다. 먼저 서버 컨테이너를 만들기만 하고(띄우지 않습니다), 같은 꺼내기 명령을 다시 칩니다.

```bash
docker compose up --no-start --no-deps server
docker compose cp server:/diag/<파일 이름> ./
```

묶음 파일은 주인만 읽고 쓰는 모드(600)로 만들어집니다. 계정 이름과 접속 주소가 들어 있기 때문입니다. 꺼낸 파일은 보내기 전에 열어 보셔도 됩니다. 글 편집기로 읽을 수 있는 JSON이고 한글도 그대로 적혀 있습니다.

### 함께 보낼 것

컨테이너의 상태와 로그는 묶음에 담기지 않습니다. 묶음과 함께 아래 두 명령의 출력을 보냅니다. `ps`는 `-a`를 붙여야 멈춘 컨테이너와 끝난 마이그레이션도 보입니다. `logs`는 서비스마다 마지막 200줄을 한꺼번에 보여 줍니다. 데이터베이스가 뜨지 못한 까닭과 임베딩 서버가 다시 뜨는 까닭은 그 서비스의 로그에만 있습니다.

```bash
docker compose ps -a
docker compose logs --tail 200
```

리랭커를 켠 설치는 이 두 명령 앞에 `--profile reranker`를 붙여야 리랭커 컨테이너도 보입니다(9절). 묶음을 만들고 꺼내는 위의 명령에는 붙이지 않아도 됩니다.

로그에는 문서의 파일 경로와 접속 주소가 실릴 수 있습니다. 보내기 전에 훑어보세요.

### 묶음에 담기는 것과 담기지 않는 것

묶음에 담기는 것은 다음과 같습니다.

- 점검 일곱의 결과: 점검마다 상태, 결과 코드, 원인 문장. 점검은 데이터베이스 연결, 마이그레이션, 색인, 임베딩 서버, 리랭커, 원천 폴더, 관리자 페이지 컨테이너입니다.
- 릴리스 번호와 계약 버전(`rag-engine --version`이 찍는 것과 같습니다).
- 지식베이스마다 문서 수, 조각 수, 현재 색인 버전의 번호, 재색인이 필요한지와 그 까닭, 임베딩 모델의 이름.
- 원천마다 이름, 종류, 커넥터, 일정, 멈춤 여부, 제외 패턴의 개수, 최근 동기화 기록 20건.
- 검색이 걸린 시간(건수와 가운데값, 느린 쪽 값. 질문의 내용은 없습니다).
- 최근 30일의 로그인 기록: 시각, 일어난 일, 계정 이름, 접속 주소. 최근 것부터 2,000줄까지입니다.
- 비밀이 아닌 설정의 이름과 값. 임베딩 서버와 리랭커의 주소는 호스트와 포트까지만 적힙니다.
- 작업 대기열의 상태별 수와 오류 코드별 수.

담기지 않는 것은 다음과 같습니다.

- 질문의 내용, 문서의 본문과 파일 이름과 메타데이터.
- 데이터베이스 주소(비밀번호가 듭니다), 비밀번호, 인증 토큰.
- 원천의 설정 값과 제외 패턴의 글.
- 컨테이너의 상태와 로그. 위 "함께 보낼 것"의 두 명령으로 따로 받습니다.

묶음을 다른 사람에게 보내면 계정 이름과 접속 주소가 함께 나갑니다. 설치처 밖으로 내보내기 전에 받는 사람이 믿을 만한지 보십시오. 서버는 묶음을 스스로 어디로도 보내지 않습니다. 옮기는 것은 사람이 내려받거나 꺼내서 하는 일입니다.

### 점검 결과를 읽는 법

점검마다 상태 넷 가운데 하나가 적힙니다.

- 정상: 점검했고 이상이 없습니다.
- 문제: 점검했고 이상이 있습니다. 결과 코드(예: `database_unreachable`)와 원인 문장이 함께 적힙니다. 원인 문장이 먼저 볼 곳을 알려 줍니다.
- 확인 못 함: 점검하지 못했습니다. 앞선 점검이 문제여서 이 점검이 기댈 곳을 쓸 수 없었거나(예: 데이터베이스에 닿지 못해 색인을 볼 수 없었습니다), 시간 안에 끝내지 못했거나, 서버가 점검할 주소를 모르는 경우입니다.
- 쓰지 않음: 이 설치가 쓰지 않는 것입니다(리랭커를 켜지 않은 설치의 리랭커).

위에서 아래로 읽다가 처음 나오는 문제가 보통 원인입니다. 데이터베이스 연결이 문제이면 마이그레이션과 색인과 원천 폴더는 확인 못 함이 됩니다.

화면으로 만든 묶음과 명령으로 만든 묶음은 결과가 다를 수 있습니다. 차이는 셋입니다.

- 화면은 20초, 명령은 5분까지 기다립니다. 느린 서비스는 화면의 묶음에서 확인 못 함이 될 수 있습니다.
- 명령은 새로 띄운 컨테이너에서 돌고 화면은 돌고 있는 서버에서 돕니다. 원천 폴더처럼 컨테이너마다 붙는 것은 둘의 결과가 다를 수 있습니다. 공유 폴더를 붙인 뒤 서버를 다시 띄우지 않았다면 새 컨테이너에서 도는 명령만 폴더를 읽습니다.
- 묶음에 적힌 설정 값은 묶음을 만든 프로세스가 읽은 값입니다. 화면의 묶음은 돌고 있는 서버의 값이고, 명령의 묶음은 그 명령을 띄운 컨테이너의 값입니다. 작업자 컨테이너가 읽은 값은 담기지 않습니다.

임베딩 서버에 닿지 못했다는 원인 문장은 모델 폴더(`models/embedding/`)가 비어 임베딩 서버가 다시 뜨기를 되풀이하는지 먼저 보라고 적습니다. 이것은 첫 후보일 뿐입니다. 서버는 모델 폴더를 볼 수 없으므로 폴더가 비었다고 단정하지 못합니다. `docker compose ps -a`에서 `embedding`이 계속 다시 뜨는지, `docker compose logs --tail 200 embedding`에 권한 오류나 내려받기 오류가 있는지 함께 보십시오(3절).

### 묶음은 최근 10개만 남습니다

새 묶음을 만들 때마다 오래된 것부터 지워 10개를 남깁니다. 화면으로 만든 묶음과 명령으로 만든 묶음을 합쳐 셉니다. 남길 묶음의 수는 설정으로 바꿀 수 없습니다. 보내고 난 묶음은 목록의 "삭제"나 명령으로 지웁니다.

```bash
docker compose run --rm --no-deps server rag-engine diag delete <파일 이름>
```

없는 이름이나 꼴이 틀린 이름은 까닭을 찍고 종료 코드 1로 끝나며 다른 파일을 건드리지 않습니다.

묶음 폴더가 없는 설치(`compose.yaml`을 새 묶음의 것으로 바꾸지 않고 이미지 번호만 올린 설치)에서는 시스템 화면이 "진단 묶음을 둘 폴더가 없습니다."를 보이고 명령도 같은 문장으로 시작하는 글을 찍고 종료 코드 1로 끝납니다. 검색과 문서 올리기와 다른 화면은 그대로 됩니다. 업그레이드 절(14절)대로 `compose.yaml`을 새 묶음의 것으로 바꾸고 다시 띄우십시오. 이미 바꿨다면 서버가 `rag-engine_diag` 볼륨에 쓸 수 있는지 보십시오.

## 18. 임베딩 모델을 바꿀 때

임베딩 모델은 설치 전체에 하나입니다. **문서를 넣기 전에 정하는 것이 가장 낫습니다.**

문서를 색인한 설치에서도 바꿀 수 있습니다. 다만 **바꾼 때부터 지식베이스마다 재색인이 끝날 때까지 그 지식베이스의 검색이 실패하거나 맞지 않는 결과를 낼 수 있습니다.** 그래서 쓰는 사람이 적은 때에 바꾸십시오. 재색인은 문서를 모두 다시 임베딩하므로 문서가 많으면 그만큼 걸립니다. 임베딩 서버를 흉내 낸 시험에서는 바꾼 뒤의 재색인이 첫 시도에 끝나 새 색인으로 바뀌었습니다. 아래 걸음은 실제 모델로 개발 PC에서 끝까지 쳐 보지는 않았습니다.

바꾸기 전에 16절대로 백업해 두십시오. 새 모델이 한 번에 읽는 토큰 수가 지식베이스의 조각 최대 크기(기본 512)보다 작으면 임베딩이 실패하므로, 지식베이스 화면에서 조각 최대 크기를 그 수 이하로 먼저 낮춥니다.

되돌리려면 이렇게 합니다.

- "재색인 시작"을 아직 누르지 않았으면 `.env`의 두 값과 `compose.override.yaml`을 원래대로 되돌리고 다시 띄웁니다. 그사이 넣거나 고친 문서가 실패로 남으면 그 문서의 "다시 수집"을 누릅니다.
- **"재색인 시작"을 누른 뒤에는 그 재색인이 끝날 때까지 값을 되돌리거나 다시 바꾸지 마십시오.** 그렇게 하면 남은 문서를 새 색인에 채우지 못해 실패로 끝납니다. 새 색인에 조각을 만든 문서가 하나도 없으면 재색인이 끝날 때 옛 색인이 그대로 남지만, 하나라도 있으면 새 색인으로 바뀌고 실패한 문서는 검색되지 않습니다. 끝난 뒤에 되돌리면 그것도 모델을 바꾸는 일이라 다시 재색인합니다.
- 모든 지식베이스에서 새 색인에 조각을 만든 문서가 하나도 없어 재색인이 옛 색인을 그대로 두고 끝났으면(새 모델이 뜨지 않아 문서가 모두 실패한 때가 그 예입니다), `.env`의 두 값과 `compose.override.yaml`을 원래대로 되돌리고 다시 띄웁니다. 그사이 넣거나 고친 문서가 실패로 남으면 그 문서의 "다시 수집"을 누릅니다.
- 일부 문서만 실패해 새 색인으로 바뀐 지식베이스가 있는데 되돌리려면, `.env`의 두 값과 `compose.override.yaml`을 원래대로 되돌리고 바꾸기 전에 만든 백업을 16절대로 복원합니다. 백업한 뒤에 넣은 문서는 다시 넣어야 합니다.

임베딩 서버가 받을 모델 이름은 `compose.yaml`의 `embedding` 서비스에 적혀 있습니다. `compose.yaml`은 고치지 않으므로, 설치 폴더의 `compose.override.yaml`에 아래처럼 적어 바꿉니다. compose는 `command`를 덧붙이지 않고 통째로 바꿉니다. 폐쇄망 설치(12절)처럼 이미 이 파일이 있으면 `embedding` 아래에 `command` 줄을 더합니다.

```yaml
services:
  embedding:
    command: ["--model-id", "<새 모델 이름>", "--port", "80", "--max-batch-tokens", "4096"]
```

업그레이드할 때 새 `compose.yaml`의 `embedding` `command`가 바뀌었으면 이 줄도 맞춥니다.

`.env`에 새 모델의 이름과 벡터의 차원(2000 이하)을 적습니다.

```bash
RAG_DEFAULT_EMBEDDING_MODEL=<새 모델 이름>
RAG_DEFAULT_EMBEDDING_DIMENSIONS=<새 모델의 차원>
```

다시 띄웁니다. 임베딩 서버가 새 모델을 `models/embedding/`에 내려받으므로 4절의 첫 시작처럼 기다립니다. 폐쇄망이면 새 모델을 받는 기계에서 받아 먼저 옮기고(12절의 "모델 폴더") `--pull never`를 더합니다. 리랭커를 켠 설치는 `--profile reranker`를 붙입니다.

```bash
docker compose up -d --wait --wait-timeout 1800
```

띄우면 마이그레이션이 모든 지식베이스의 모델과 차원을 새 값으로 적고, 지식베이스마다 `재색인 필요:`로 시작하는 한 줄을 찍습니다.

```bash
docker compose logs migrate
```

관리자 페이지에서 지식베이스마다 "재색인 시작"을 누릅니다. 지식베이스마다 재색인을 따로 시작해야 하고, 저절로 시작하지 않습니다. 지식베이스 화면과 대시보드의 "확인 필요"에 같은 단추가 있습니다. 같은 그룹이 든 지식베이스 가운데 일부만 재색인한 동안에는 새로 넣거나 고친 문서가 "수집 중"으로 보입니다. 남은 지식베이스를 재색인하면 채워집니다. 문서가 없으면 누르면 바로 끝나고, 있으면 지식베이스 화면에서 진행을 봅니다. 바꾼 뒤 누르기 전에 넣은 문서가 있으면, 그 문서를 다시 시도하는 시각까지 재색인이 끝나지 않을 수 있습니다.
