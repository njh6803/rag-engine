# admin 22: 단독 compose의 관리자 페이지 컨테이너와 관리 포트 · 2026-12-03

`next-session`이 낸 지시문으로 연 세션의 기록이다(Sonnet 5.5). 시작 프롬프트는 `/implement .scratch/admin/issues/22-standalone-admin-port.md`이고, 브랜치는 `feature/22-standalone-admin-port`, 작업은 같은 이름의 워크트리다. 범위는 PR과 병합까지다. 17, 18과 나란히 도는 세 세션 가운데 둘째다.

## 한 것

- 관리자 페이지 이미지(`deploy/images/admin.Dockerfile`)가 `NODE_OPTIONS=--require=/app/web/apps/admin/runtime/preload.cjs`로 글 하나를 먼저 불러온다. 그 글(`web/apps/admin/runtime/`)이 Node `http.createServer`가 만드는 서버의 `requestTimeout`을 0으로 풀고, Next가 `console.error`로 내는 `Failed to proxy <주소>` 줄에서 `?` 뒤를 지운다. 단위 시험 13개(`hooks.test.ts`).
- 프록시(`deploy/standalone/proxy/site.conf`)에 관리 포트의 리스너(컨테이너 안 9443)를 더했다. 뒷단은 `admin:3000`(`upstream up_admin`, 5초마다 다시 풀기), 인증서·TLS·HSTS·`X-Forwarded-*`는 443과 같고 `Cookie`는 지우지 않으며 `Host`는 포트째 넘긴다. `proxy_request_buffering off`, `proxy_max_temp_file_size 0`, 본문은 1MiB(넘으면 413), 파일 올리는 경로(`/api/v1/ingest/`) 하나만 무제한이고 그 리스너 전체에서 동시에 넷(`limit_conn`, 넘으면 503), 빗금 없는 같은 경로는 정확 일치 404, 본문의 두 읽기 사이 30초(`client_body_timeout`).
- `compose.yaml`에 `admin` 서비스(읽기 전용, `/tmp`만 쓰기, 건강 확인은 `/login`이 200인지)와 프록시의 관리 포트 줄(`RAG_ENGINE_ADMIN_BIND`, `RAG_ENGINE_ADMIN_PORT`). `.env.example`에 예시 줄과 메모리 설명.
- 설치 안내(`deploy/standalone/README.md`) 1, 3-1, 4, 5, 8, 9, 11, 12, 14절을 고치고 15절("관리자 페이지와 관리 포트")을 새로 썼다.
- 시험: `tests/tools/test_deploy_guide.py`에 대조 둘(`관리자_페이지_어긋남`, `관리_포트_리스너_어긋남`)과 변이, `대응표_어긋남`에 관리자 페이지 이미지, `tests/standalone/`에 HTTP 시험(443 로그인 404, 쿠키가 관리 포트에서만 통함, 관리 포트의 `/mcp`·`/health` 404, 1MiB 초과 413, 다섯째 올리기 503)과 로그 시험 둘, 서명 키 교체 시험.
- 용어집 "단독 compose" 풀이, `docs/constitution/tech.md`(컨테이너 여섯, 포트 둘), 헌법 버전 2.0.5(문구 수정이라 patch), 업그레이드 노트 `docs/release-notes/upgrade/admin-port.md`. 용어집과 `tech.md`는 사용자가 글을 보고 "이 글로 고친다", "함께 고친다"를 골랐다.

## 알게 된 것

- 프록시가 `server { listen 9443 }`를 하나 더 갖게 되자 `ssl_protocols`가 두 줄이 되어, 한 줄만 기대하던 TLS 시험이 빨개졌다. 두 포트에서 모두 TLS 1.2/1.3만 받는지 맞대도록 고쳤다.
- compose에 `admin`이 생기자 `tests/tools/test_release_ci.py`의 기대 서비스 표도 빨개졌다(`admin: rag-engine-admin`을 더했다).
- 느린 올리기 시험에서 처음 408이 난 것은 가짜 서버의 Node 기본 `requestTimeout`(300초) 때문이었다. 가짜 서버도 풀고 다시 돌렸다. 실제 관리자 페이지 이미지를 끼운 시험은 셀프 리뷰 뒤에 따로 했다(아래).
- 포트 한 줄을 더한 compose로 `docker compose up -d`를 다시 치면 프록시만 `Recreated`가 찍혔다(손으로 본 값).

## 셀프 리뷰(`/code-review`)

범위: base `origin/dev`와 같은 `9022585`, 수정 파일 14개, 커밋 0개, 미추적 6개(일지, 업그레이드 노트, `web/apps/admin/runtime/` 4개). 표준 축(Sonnet / high)과 명세 축을 병렬로 돌렸다.

### 명세 축의 지적(수용 기준 14개를 모두 충족했다고 봤다)

1. [Major] 업그레이드 노트가 "이 판은 데이터베이스 마이그레이션을 더하지 않고"라고 쓰는데 같은 폴더의 `operator-account-schema.md`는 0006을 더한다. → 고쳤다. 그 문장을 지우고 "이 변경은 색인을 다시 만들지 않습니다"로 범위를 이 변경에 한정했다.
2. [Major] README 5절의 "그 밖의 주소(`http://`나 IP 주소)에서는 로그인 단추가 막힌다"는 조건이 틀렸다. 화면은 `window.isSecureContext`를 본다(`https://<IP>`는 막히지 않을 것으로 보인다. 브라우저로는 재지 않았다). → 고쳤다. "`http://`로 연 주소(서버 이름이든 IP 주소든)"로.
3. [Minor] 업그레이드 노트가 "합칠 줄은 15절에 있다"고 하는데 15절에 없었다. → 고쳤다. 15절 끝에 "고쳐 쓰는 설치가 합칠 줄" 소절(`admin` 서비스, `ports` 줄, `up_admin`, `limit_conn_zone`, 9443 `server` 블록)을 더하고 노트가 그 소절을 가리키게 했다.
4. [Minor] "두 읽기 사이 30초를 넘으면 프록시가 끊는다"를 보는 시험도 프로브도 없고, 340초 올리기·`Recreated`·49→149MiB가 근거 표시 없이 사실문으로 적혔다. → 고쳤다. 30초 선은 "재지 않았고 nginx 설명서에 기댔다"로, 340초 올리기는 한 번 쟀다는 표시와 구성(아래)과 함께, 메모리 값은 "한 번씩 쟀다"로 고쳤다. 340초 올리기가 처음에는 가짜 서버만 끼운 시험이었던 것을 이 지적을 고치다 알아채, 실제 관리자 페이지 이미지를 끼워 다시 쟀다.
5. [Minor] 14절 되돌리기의 "이 순서로 되돌려 보았습니다"는 `admin`이 생기기 전에 잰 것이다. → 고쳤다. "`admin`이 없던 설치를 되돌려 봤고 `admin`이 든 설치는 재지 않았다"로.
6. [Nit] `Host $http_host`가 443의 `$host`와 달라 명세에 없다 → 까닭은 주석에 이미 있어 두고, 리스너 머리 주석의 "다른 점" 목록에 줄을 더했다.
7. [Nit] `ci.yml`의 "이미지 셋을 짓는 데 10분"이 두 이미지 때의 수치 → 재지 않은 어림이라는 표시를 달았다.
8. [Nit] 서명 키 교체 시험(12초)은 티켓에 없다 → 사용자가 5절의 서명 키 명령을 "개발 PC에서 쳐 보고 적는다"고 한 항목(수용 기준 7)을 지키려 더한 것이라 둔다.
9. [관찰] `proxy.split("depends_on:")` 검사는 `depends_on`이 없으면 블록 전체를 훑는다 → 지금 통과하고 `admin`에 `depends_on`을 두지 않는 것이 설계라 둔다.

### 표준 축의 지적

1. [Major] "관리자 페이지 시험이 admin 22가 더한다" 같은 미래형 문장이 `ci.yml:206`, `release.yml:3`, `test_release_ci.py:628`에 남았다. → 고쳤다. 현재형으로("단독 compose 시험이 띄운다, admin 22").
2. [Major] 업그레이드 노트의 "이 판은" 문구와 병합 줄의 위치(명세 축 1·3과 같다). → 고쳤다.
3. [Major] "넷×한도(404MiB)"가 닫힌 주장이다. 올리는 경로 밖은 연결마다 1MiB를 받고 연결의 수는 묶이지 않는다. → 고쳤다. `site.conf`와 README 15절에 "이 묶음이 메모리 총량을 막아 주지는 않는다. 상한은 `worker_connections`"를 적고 404MiB는 올리는 경로의 곱이라고 한정했다.
4. [Minor] 근거 표시가 없는 사실문(340초 올리기, `Recreated`, 메모리 값) → 명세 축 4와 같다.
5. [Minor] 관리 포트의 404 시험이 `/mcp` 하나뿐이라 `/health`가 빠졌다. → 고쳤다. `parametrize("path", ["/mcp", "/health"])`로.
6. [Nit] `quietProxyFailures`는 이름이 하는 일(질의 문자열을 지운다)을 말하지 않는다. → `stripQueryFromProxyFailures`로 바꿨다(네 파일).
7. [Nit] 변이 목록이 "# 관리 포트:" 주석에 기대는지 → 확인했다. `site.conf` 149행에 그대로 있고 시험이 통과한다.

## 반영하며 다시 잰 것

- 실제 관리자 페이지 이미지(`docker build -f deploy/images/admin.Dockerfile ... -t t22-admin:local .`)를 지어 `프록시(site.conf 그대로) → 그 이미지 → 가짜 server(요청 한도 푼 Node)` 구성으로 20초마다 한 바이트씩 17번 보냈다. 그 이미지 안에서 새 `http.createServer()`의 `requestTimeout`은 0이었고(`NODE_OPTIONS`가 preload를 불러온다), 올리기는 340.291초 뒤 200이었고 가짜 서버에 17바이트가 닿았다. 프록시 접근 로그에 `POST /api/v1/ingest/documents 200 340.291`. 스크립트는 `e2e.sh`와 `slow.js`(스크래치패드).
- `limit_conn_zone` 줄을 빼면 `nginx -t`가 `zero size shared memory zone "admin_upload"`로, `upstream up_admin` 블록을 빼면 `host not found in upstream "up_admin"`으로 실패하고, 그대로면 통과한다(README 15절 끝 소절의 주장).

- 반영 뒤 단독 compose 시험 전체: `RAG_STANDALONE_MODELS=<bge-m3만 든 폴더> uv run pytest tests/standalone -q`가 35개 통과, 698.22초. 그 전 34개는 604.67초였다.
- `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run lint-imports`는 모두 종료 0(파이프 없이 돌렸다). 안내 대조·릴리스 시험 100개 통과.

- `pnpm -C web verify` 종료 0(단위 시험 1199개 통과). `uv run python tools/run_checks.py` 종료 0(pytest 1141.2초 포함 모든 검사 통과).

## 반영 뒤

- 고쳐 새로 쓴 사실 문장(PR 직전 리뷰가 겨냥할 주장): ① README 15절: "묶은 뒤에 이 경로로 로그인 없이 들게 할 수 있는 양은 넷에 중계의 한도를 곱한 만큼입니다(기본값에서 404MiB, 곱셈으로 낸 값이고 재지 않았습니다). 그 밖의 경로는 연결마다 1MiB까지 받고 연결의 수는 묶지 않으므로(상한은 nginx의 `worker_connections`입니다) 이 곱에 들지 않고, 이 묶음이 컨테이너의 메모리 총량을 막아 주지는 않습니다." ② README 15절 끝 소절: "앞의 두 가지(`up_admin`, `limit_conn_zone`)가 없으면 그 `server` 블록이 설정 검사(`nginx -t`)에서 실패합니다." ③ README 14절: "`docker compose stop server worker`는 `admin`을 멈추지 않지만 이어지는 `--remove-orphans`가 옛 파일에 없는 `admin`을 걷어 낼 것으로 읽습니다."(재지 않은 읽기다.) ④ README 5절: "`http://`로 연 주소(서버 이름이든 IP 주소든)에서는 로그인 화면이 알림을 보이고 로그인 단추를 누르지 못하게 합니다."
