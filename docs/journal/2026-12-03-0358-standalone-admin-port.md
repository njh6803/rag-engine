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

## PR 직전 리뷰(CodeRabbit CLI 0.7.5)

범위: base `origin/dev`, 커밋 하나(`677bca3`), 파일 21개. `coderabbit review --agent --base origin/dev --committed`가 종료 0, `review_completed`로 끝났다(`Seat: not assigned`, `Plan: Free`). 지적 2건과 밀어 본 문장 넷의 보고다.

- [Minor, 유효] 업그레이드 노트와 README 1절·15절이 "방화벽에서 닿을 주소를 좁히라"고만 적는데, Docker가 연 포트는 `ufw` 같은 호스트 방화벽의 규칙을 지나칠 수 있다(Docker 문서가 설명하는 동작이고 이 저장소에서 재지 않았다. 저장소에서 `ufw`·`DOCKER-USER`·`iptables`는 한 건도 나오지 않았다). → 고쳤다. 서버 기계 안으로 닫는 길(`RAG_ENGINE_ADMIN_BIND=127.0.0.1`)을 먼저 권하고, 원격에서 좁힐 때는 `DOCKER-USER` 규칙이나 앞단 장비를 쓰라고 적었다(README 1절, 15절, 업그레이드 노트).
- [Critical 표시, 오탐] `site.conf`의 1MiB 초과 413에서 질의 문자열이 오류 로그에 남는다는 지적. http 문맥의 `error_log /dev/null`을 관리 포트 `server`도 물려받는다. 보고자가 `?key=MARKER_QS_1`을 붙여 2MiB를 보내 413을 받고 컨테이너 로그 전체에서 `MARKER`를 센 결과 0줄이었다(chunked 쪽 로그는 못 봤고 같은 상속이 적용된다). 고치지 않았다.
- [보류 → 고쳤다] README 5절의 `http://` 문장은 코드와 시험으로는 사실이나(`LoginPage.tsx`가 `insecure={!window.isSecureContext}`를 넘기고 `LoginForm.tsx`가 단추를 막는다), 묶음의 프록시는 TLS 전용이라 `http://`로 열면 로그인 화면이 아니라 nginx 오류가 뜰 것으로 읽는다(직접 열어 보지 않았다). → 조건을 붙여 고쳤다(TLS를 앞단에서 끝내는 자기 프록시 뒤에서만 그 알림이 보인다).
- [보류 → 고쳤다] 15절 메모리 문장: 막지 못하는 쪽(작업 프로세스 하나당 연결 1024개 × 1MiB, 약 1GiB)이 막는 쪽(4 × 101MiB = 404MiB)보다 크다. → "곱셈 값이며 재지 않았다"와 함께 적고, 로그인 없이 올리기를 되풀이하면 메모리가 계속 쌓이는지도 재지 않았다고 적었다.
- [보류 → 고쳤다] 14절 되돌리기: `admin`이 든 두 번호 사이를 되돌리면 옛 파일에도 `admin`이 있어 `--remove-orphans`가 걷지 않으므로 `stop server worker admin`이 맞다. → 그 한 줄을 더했다.
- 보고자가 직접 쳐서 확인한 것(문장 (1)): 관리 포트에서 올리는 경로 밖으로 2MiB를 `Content-Length`로도 `Transfer-Encoding: chunked`로도 보내면 413, 올리는 경로에 6초 붙잡는 요청 여섯을 동시에 보내면 넷은 200과 둘은 503, 올리는 경로에 2MiB는 통과, `/api/v1/ingest`는 404, `%2F`·`//`로는 피해 가지 못했고 대문자 `/API/v1/ingest/x`, `/api/v1/ingest/../ingest`, `/api/v1/ingestx`는 1MiB 한도에 걸렸다. `nginx -t`는 `up_admin`이나 `limit_conn_zone` 둘 중 하나만 없어도 실패했다("어느 하나라도 없으면"으로 문장을 고쳤다). 이로써 티켓 Comments의 "재지 못한 것" ① chunked 본문의 413은 보고자가 확인했다.

고쳐 새로 쓴 사실 문장(밀 주장): ① README 1절 "원격에서 좁힐 때 `ufw` 같은 호스트 방화벽에 기대면 안 됩니다. Docker가 연 포트는 그 규칙을 지나쳐 갈 수 있다고 Docker 문서가 설명하고(이 저장소에서 재지 않았습니다)". ② README 15절 "작업 프로세스 하나가 받는 연결 1024개(`proxy/nginx.conf`)에 1MiB를 곱하면 약 1GiB까지 쥘 수 있는 셈이고(곱셈 값이며 재지 않았습니다)". ③ README 14절 "`admin`이 든 두 번호 사이를 되돌릴 때는 옛 파일에도 `admin`이 있어 걷히지 않으므로 ... `docker compose stop server worker admin`으로 `admin`도 멈춥니다."

## 반영하며 다시 잰 것

- 실제 관리자 페이지 이미지(`docker build -f deploy/images/admin.Dockerfile ... -t t22-admin:local .`)를 지어 `프록시(site.conf 그대로) → 그 이미지 → 가짜 server(요청 한도 푼 Node)` 구성으로 20초마다 한 바이트씩 17번 보냈다. 그 이미지 안에서 새 `http.createServer()`의 `requestTimeout`은 0이었고(`NODE_OPTIONS`가 preload를 불러온다), 올리기는 340.291초 뒤 200이었고 가짜 서버에 17바이트가 닿았다. 프록시 접근 로그에 `POST /api/v1/ingest/documents 200 340.291`. 스크립트는 `e2e.sh`와 `slow.js`(스크래치패드).
- `limit_conn_zone` 줄을 빼면 `nginx -t`가 `zero size shared memory zone "admin_upload"`로, `upstream up_admin` 블록을 빼면 `host not found in upstream "up_admin"`으로 실패하고, 그대로면 통과한다(README 15절 끝 소절의 주장).

- 반영 뒤 단독 compose 시험 전체: `RAG_STANDALONE_MODELS=<bge-m3만 든 폴더> uv run pytest tests/standalone -q`가 35개 통과, 698.22초. 그 전 34개는 604.67초였다.
- `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run lint-imports`는 모두 종료 0(파이프 없이 돌렸다). 안내 대조·릴리스 시험 100개 통과.

- `pnpm -C web verify` 종료 0(단위 시험 1199개 통과). `uv run python tools/run_checks.py` 종료 0(pytest 1141.2초 포함 모든 검사 통과).

## 반영 뒤

- 고쳐 새로 쓴 사실 문장(PR 직전 리뷰가 겨냥할 주장): ① README 15절: "묶은 뒤에 이 경로로 로그인 없이 들게 할 수 있는 양은 넷에 중계의 한도를 곱한 만큼입니다(기본값에서 404MiB, 곱셈으로 낸 값이고 재지 않았습니다). 그 밖의 경로는 연결마다 1MiB까지 받고 연결의 수는 묶지 않으므로(상한은 nginx의 `worker_connections`입니다) 이 곱에 들지 않고, 이 묶음이 컨테이너의 메모리 총량을 막아 주지는 않습니다." ② README 15절 끝 소절: "앞의 두 가지(`up_admin`, `limit_conn_zone`)가 없으면 그 `server` 블록이 설정 검사(`nginx -t`)에서 실패합니다." ③ README 14절: "`docker compose stop server worker`는 `admin`을 멈추지 않지만 이어지는 `--remove-orphans`가 옛 파일에 없는 `admin`을 걷어 낼 것으로 읽습니다."(재지 않은 읽기다.) ④ README 5절: "`http://`로 연 주소(서버 이름이든 IP 주소든)에서는 로그인 화면이 알림을 보이고 로그인 단추를 누르지 못하게 합니다."

## 커밋 뒤 보안 리뷰(백그라운드)

커밋 뒤 자동 보안 리뷰가 `web/apps/admin/runtime/hooks.cjs`의 `server.requestTimeout = 0`을 [MEDIUM] 서비스 거부(요청의 전체 기한 제거)로 짚고, 유한한 값, nginx의 전체 본문 기한이나 최소 속도 한도, 요청 본문을 받기 전의 인증 확인(`auth_request`)을 제안했다. → 고치지 않았다. ① 한도를 푸는 것은 사용자가 티켓 15에서 고른 결정이다("관리자 페이지 이미지에서 Node 한도를 푼다"). 느린 회선의 100MiB 올리기가 5분을 넘겨도 끝까지 가야 한다는 요구라, 유한한 값으로 두면 그 요구가 깨진다. ② 그 결정이 만드는 위험은 문서에 적고 프록시에서 줄였다(본문의 두 읽기 사이 30초, 올리는 경로 동시 넷, 올리는 경로 밖 1MiB). 못 막는 것(30초마다 한 바이트씩 자리를 쥐는 연결)도 안내 15절과 `site.conf` 주석에 있다. ③ 본문 전에 인증을 확인하는 구조는 중계(Next의 `rewrites`) 설계의 문제이고 이 티켓의 범위 밖이다.

## PR 봇 회차(PR #151)

- 푸시: `677bca3`과 `e33aa0c`(둘째가 PR의 머리). 열기 전에 `origin/dev`가 이 브랜치의 조상임을 확인했다.
- `tools/wait_ci.py 151` 결과: 필수 검사 `verify`를 비롯해 `claude-review`, `e2e`, `eval-fast`, `eval-full`, `image`, `python`, `standalone`, `ticket`, `visual`, `web`이 모두 성공이다. CodeRabbit은 "Review rate limited"(무료 한도, 다음 리뷰까지 37분)라 리뷰가 없었다. 그 몫은 PR 직전 CLI 리뷰가 했다.
- `claude-review`는 코멘트로 "지적 없음"을 남겼다(읽었다. 유지보수성과 경계 두 축, 제목의 느낌표와 업그레이드 원고의 짝이 맞는다고 봤다).

## 다음

- 같은 기능(`admin`)의 나란히 도는 17, 18이 `deploy/images/admin.Dockerfile`, `.github/workflows/ci.yml`, `README.md`를 건드릴 수 있고(`tools/sibling_overlap.py`가 18을 짚었다), `glossary-release-number-names` 워크트리가 `GLOSSARY.md`, `README.md`, `docs/constitution/README.md`를 고친다. 이 PR이 먼저 병합되면 뒤에 병합하는 쪽이 글자 충돌을 푼다. 헌법 버전은 2.0.5다(형제가 쓴 가장 높은 값은 2.0.4였다).
- 재지 못한 것은 티켓 Comments의 "재지 못한 것"에 있다. 호스트의 8443을 다른 프로그램이 쓰는 설치의 업그레이드 실패 모양, `https://<IP>:8443`의 로그인 단추, `admin`이 든 설치의 되돌리기, 340초 올리기를 실제 uvicorn 서버로 재는 것이다.
- CI의 `standalone` 잡은 이 PR에서 성공으로 끝났다. 시험 스텝이 실제로 돌았는지는 읽지 않았다(티켓은 dev로 가는 PR에서 돌지 않는다고 적었고, 그 잡은 스텝을 건너뛴 채 성공으로 끝날 수 있다). 그래서 단독 compose 시험의 근거는 개발 PC에서 돌린 35개 통과다.
