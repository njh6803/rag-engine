# other-service-logs 프로브

diag-bundle(진단 묶음) 명세를 쓰기 전(2026-12-13)에 물음 하나를 재려고 돌린 프로브다. ADR 0032의 Consequences가 명세에 넘긴 물음이다(`docs/adr/0032-diagnostic-bundles-are-one-json-file-in-a-docker-volume-made-on-the-spot-by-the-server-or-a-command.md` 98행. "이 서버가 쓰지 않는 로그(PostgreSQL, 임베딩 서버, 프록시)에 질문 내용이나 원본 문서의 내용이 실리는지").

실제 단독 설치 스택을 띄우고, 실행마다 무작위로 지은 구별되는 낱말(표지)을 질문, 문서 본문, 문서 키, 파일 이름, 메타데이터, 원천 이름, 계정 이름, 요청 경로, 질의 문자열, 요청 본문에 넣어 보낸 뒤 오류를 일으킨다. 그리고 서비스 `postgres`, `embedding`, `proxy`의 로그(`docker compose logs`)에서 그 표지가 든 줄을 센다. 서버, 작업자, 관리자 페이지의 로그도 같은 방법으로 세어 대조로 둔다.

측정은 개발 PC의 Windows Docker Desktop에서 했고 리눅스 서버에서 한 것이 아니다. 스택은 `tools/release.py bundle`이 만든 배포 파일 묶음을 풀어 띄웠다. 묶음의 `compose.yaml`, `proxy/nginx.conf`, `proxy/site.conf`는 저장소의 `deploy/standalone/` 것과 같다(출력 41~43행). 그 위에 같은 폴더의 `compose.probe.yaml`을 얹어 둘만 바꿨다. 프록시의 호스트 포트를 닫았고, 임베딩 서버의 `/data`에 모델이 이미 든 Docker 볼륨을 읽기 전용으로 붙였다. 세 서비스의 이미지, 명령, 설정 파일, 로그 설정은 그대로다(출력 76~84행). 이미지 여섯은 모두 로컬에 있던 것이고 받지 않았다(`up --pull never`. 출력 85행). 서버, 작업자, 관리자 페이지의 이미지는 커밋 `0073902`에서 지은 것이고(출력 50~52행의 라벨), 그 커밋과 지금 커밋 `1a990a7` 사이에 `src`, `web`, `deploy`에서 바뀐 것은 `deploy/standalone/README.md` 5줄뿐이다(출력 15행, 53~56행). 리랭커는 띄우지 않았다(`compose.yaml` 110행에서 프로필 `reranker`에 든 서비스라는 것을 읽었다).

| 프로브 | 무엇을 재는지 | 어디가 근거로 드는지 | 다시 돌 때 필요한 것 | 잰 버전 |
|---|---|---|---|---|
| `run.py`(네트워크 안에서 요청을 보내는 도우미 `in_network.py`, 덮어쓰기 `compose.probe.yaml`, 출력 `run_out.txt`) | 단독 스택에서 장면 0~7(정상, 긴 질문, 검색 도중 DB 오류, 색인 도중 DB 오류, 겹치는 값, 색인 도중 임베딩 서버 오류, 프록시, DB 접속 실패)을 일으키고, 장면마다 서비스 여섯의 로그 줄 수와 표지 갈래 16개·한글 낱말·비밀 값 넷이 든 줄 수. 표지가 나온 줄의 글(300자까지). PostgreSQL의 로그 설정 11개. 끝에 서비스마다 로그 줄의 모양 | 명세 `.scratch/diag-bundle/spec.md`가 들 것이다. 이 프로브를 돌린 때 명세는 아직 없었다. 물음을 넘긴 곳은 ADR 0032 Consequences의 "묶음과 명령" 항목이다 | Docker Engine과 Docker Compose, 이 저장소의 `uv` 환경(python-docx로 문서를 짓는다), 로컬 이미지 여섯(`compose.yaml`이 digest로 적은 nginx·pgvector·TEI와 `rag-engine-test/rag-engine-{server,worker,admin}:0.1.0-rc.1`), `models--BAAI--bge-m3`가 든 Docker 볼륨(`rag-engine-test_tei`, `rag-latency-probe_tei-data`, `rag-engine-eval_eval-tei-data` 가운데 하나). 바깥 네트워크는 쓰지 않고 호스트 포트도 열지 않는다. 11분쯤 걸린다 | Docker 클라이언트와 엔진 29.9.2(출력 6행), Docker Compose v5.6.1(출력 9행), 커널 6.18.58.1-microsoft-standard-WSL2와 저장 드라이버 overlay2(출력 12행), 저장소 커밋 `1a990a73…88c0`(출력 15행), `pgvector/pgvector:0.8.7-pg18-trixie@sha256:5895949d…bcd2`(출력 47행)와 PostgreSQL 18.6(출력 124행), `ghcr.io/huggingface/text-embeddings-inference:cpu-1.9.4@sha256:2538ea1c…c78d`(출력 48행), `nginx@sha256:583b7f2f…c311`(출력 49행)와 nginx 1.30.6(출력 990행), 서버·작업자·관리자 페이지 이미지의 id와 리비전(출력 50~52행) |

표의 "11분쯤"은 출력의 시작 시각(3행의 22:19 +0900)과 마지막 로그 창의 끝 시각(881행의 13:29:33Z, 곧 22:29 +0900)을 손으로 견준 것이다. 임베딩 서버가 쓰는 메모리는 이 프로브가 재지 않았다(`deploy/standalone/README.md` 18행은 뜬 직후 약 6.6GiB, 부하 중 최대 7497MiB라고 적는다. 읽은 것이다).

## 다시 도는 법

```
uv run python .scratch/diag-bundle/probes/other-service-logs/run.py
```

저장소 루트에서 친다. `--out <파일>`은 출력 파일을 바꾸고(주지 않으면 같은 폴더의 `run_out.txt`를 덮어쓴다), `--work <폴더>`는 묶음을 풀 작업 폴더의 자리를 정하고(주지 않으면 시스템 임시 폴더 아래), `--only 4,6`은 그 번호의 장면만 돌고, `--keep`은 끝난 뒤 컨테이너와 볼륨과 작업 폴더를 남긴다.

만드는 Docker 프로젝트의 이름은 `rag-diag-logs-<무작위 8자>`이고 요청용 컨테이너 하나도 그 이름으로 시작한다. 끝나면 그 컨테이너를 지우고 그 프로젝트만 `down -v --remove-orphans`로 내리며 작업 폴더를 지운다. 모델이 든 볼륨은 읽기 전용으로만 붙이고, 바깥 볼륨으로 선언해 `down -v`가 지우지 않는다. 데이터베이스 비밀번호, 토큰, 계정 비밀번호, 로그인 쿠키 값은 실행마다 새로 지은 버릴 값이고 출력에서 `***`로 가리거나 찍지 않는다. 무엇을 어떤 차례로 찍는지는 `run.py`의 독스트링에 있다.

표지는 갈래마다 머리(`QMARK`, `DMARK` 등)에 무작위 영문 8자를 붙인 밑말이고, 장면마다 그 뒤에 장면의 낱말(`ZERO`, `ONE` 등)을 붙여 쓴다. 로그에서는 밑말을 대소문자를 가리지 않고 찾는다. 갈래의 뜻과 이 실행의 밑말은 출력 19~35행에 있다.

## 판정할 실행

`run_out.txt`는 2026-12-13 22:19(출력 3행)에 시작한 실행의 출력이고, 아래의 값은 모두 이 실행의 것이다. 이 실행은 끝까지 돌았고(출력 1010행) 컨테이너, 볼륨, 네트워크, 작업 폴더를 남기지 않았다(출력 999~1007행).

- 그 앞에 시험 실행이 셋 있었다. 장면 0만 돈 것, 전체를 돌다 장면 6(나)에서 멈춘 것(21:49 시작), 장면 4·6·7만 돈 것(22:14 시작)이다. 그 출력들은 세션 스크래치패드에만 있었고 커밋하지 않았다. 둘째가 멈춘 까닭은 프로브의 버그였다. 서버를 멈춘 동안 로그인 쿠키를 새로 받으려다 실패했다.
- 시험 실행 뒤에 스크립트를 고쳤다. 서버를 멈추기 직전에 쿠키를 새로 받게 했고, 문서 상태를 묻는 간격을 30초 뒤부터 5초로 늘렸고, 장면 3(나)에서 문서의 끝 상태를 기다리는 한도를 600초에서 900초로 늘렸고, 서버와 작업자의 대조 줄을 300자에서 자르지 않고 고른 칸만 간추려 찍게 했고, 장면 4에 (바)를 더했고, 모양 절에 임베딩 서버의 설정 줄 전체와 PostgreSQL의 머리 없는 줄을 더했다. "측정"과 "측정 아님"을 가르는 조건은 바꾸지 않았다. 장면 3(나)의 판정 글에 ERROR 줄과 FATAL 줄의 수를 덧붙이기만 했다.
- 이 실행의 출력에서 CR 문자(U+000D) 21개를 커밋 전에 손으로 지웠다(2026-12-14). 765행, 797행, 839행에 일곱 개씩 있었다. 세 줄은 프록시(nginx)가 낸 오류 페이지(404, 504, 413)의 본문을 찍은 줄이다. 그 본문은 줄을 CRLF로 나누는데 스크립트가 LF만 공백으로 바꿔 찍어서 CR이 줄 안에 남았고, 저장소의 줄 구분 문자 검사(`tools/check_line_separators.py`)가 추적 파일의 홀로 선 CR을 막는다. 지운 것은 CR뿐이고 줄 수(1088)와 다른 글자는 그대로다. 스크립트의 `say_reply`는 CR도 지우고 찍게 고쳤다. 고친 스크립트로 다시 돌리지는 않았다.
- 이 실행의 장면 3(나)는 판정 줄이 근거로 든 값이 조회 실패였다. 판정 줄(출력 416행)은 "다시 띄운 직후의 문서 상태"를 `(상태 500 )`으로 적는다. 서버가 데이터베이스에 다시 붙기 전이라 상태 조회가 500으로 끝난 것이다. 이 실행의 스크립트는 직후의 상태가 끝 상태(`indexed`, `failed`, `skipped`)가 아니면 "측정"으로 셌고, 조회 실패를 알리는 글도 끝 상태가 아니라서 그렇게 세어졌다(PR 직전 리뷰가 찾았다, 2026-12-14). 색인 중에 죽였다는 것은 다른 두 줄이 보인다. 죽이기 전에 문서는 `ingesting`이었고(출력 404행), 다시 띄운 뒤 문서의 상태는 `ingesting`을 거쳐 17초 뒤 `indexed`가 됐다(출력 415행). 같은 판정을 쓰는 장면 3(가)와 장면 5는 직후의 상태가 `ingesting`으로 읽혔다(출력 387행, 725행). 스크립트는 조회가 실패하면 30초까지 다시 묻고(`status_after`), 끝까지 실패한 값은 "측정"으로 세지 않게 고쳤다(`still_ingesting`). 고친 스크립트로 다시 돌리지는 않았다.
- 스크립트의 `logs`는 `docker compose logs`의 종료 코드를 보지 않는다. 로그 조회가 실패해도 멈추지 않고 그때 받은 출력의 줄을 그대로 세므로, 출력이 비면 그 장면이 0줄로 찍힌다(PR 봇 CodeRabbit이 찾았다, 2026-12-14). 이 실행에서 바깥 서비스 셋의 로그는 잃은 줄이 없다. 스무 장면이 서비스마다 찍은 `줄=` 값(첫 장면은 출력 149~151행, 끝 장면은 882~884행)을 이 세션이 더했더니, 끝에 로그 전체를 한 번에 읽은 줄 수와 같았다. PostgreSQL은 179줄(출력 904행), 임베딩 서버는 77줄(947행), 프록시는 210줄(971행)이다. 서버, 작업자, 관리자 페이지의 로그는 전체를 따로 읽지 않아 이렇게 대 보지 못했다. 스크립트는 고치지 않았다. 다시 돌릴 때는 `logs`가 종료 코드가 0이 아니면 멈추게 고친다.
- 시험 실행과 판정할 실행이 달랐던 것이 넷 있다. 아래 넷에서 시험 실행의 값은 그 출력을 읽고 본 것이고 커밋한 출력에는 없다.
  - 장면 1(가)의 MCP 검색이 둘째 시험 실행에서는 25.7초 뒤 `search_unavailable`로 끝났고 PostgreSQL 로그에 `ERROR:  canceling statement due to user request`가 남았다. 판정할 실행에서는 20.85초에 결과를 냈고 PostgreSQL 로그가 0줄이다(출력 212행, 220행).
  - 장면 3(나)의 문서가 둘째 시험 실행에서는 600초 안에 끝 상태가 되지 않았다(`ingesting`). 판정할 실행에서는 17초 뒤 `indexed`가 됐다(출력 415행).
  - 장면 4(나)에서 문서 키가 든 DETAIL 줄이 둘째 시험 실행에서는 1줄, 셋째에서는 11줄이었다. 판정할 실행에서는 8줄이다(출력 582행).
  - 장면 6(나)에서 서버를 멈춘 동안 443 자리로 보낸 요청이 셋째 시험 실행에서는 38.7초 뒤 502였다. 판정할 실행에서는 60.0초 뒤 504다(출력 797행).

## 결론

- **질문과 문서 본문은 세 로그 어디에도 실리지 않았다.** 질문 표지(`QMARK`), 문서 본문 표지(`DMARK`), 파일 이름 표지(`FMARK`), 메타데이터 표지(`MMARK`), 질문과 본문에 넣은 한글 낱말 `연차휴가`와 그 유니코드 이스케이프 꼴이 든 줄은, 일부러 질문 표지를 요청 경로에 넣은 장면 4(바)의 프록시 1줄을 빼면 모든 장면에서 0줄이다(출력 1029~1088행의 간추림에서 0이 아닌 것은 여덟 줄뿐이다. 그 여덟은 아래 항목들이다).
- **PostgreSQL 로그에는 겹친 값이 DETAIL 줄에 그대로 실린다.** 같은 문서 키, 원천 이름, 계정 이름, 백업 예약 이름을 다시 넣으면 `DETAIL:  Key (...)=(값) already exists.` 줄에 그 값이 실린다. 문서 키의 줄에는 원천의 식별자(uuid)도 함께 실린다(출력 589~612행).
- **PostgreSQL 로그에는 접속하며 준 역할 이름과 데이터베이스 이름이 실린다.** 없는 역할과 없는 데이터베이스로 접속하면 FATAL 줄과 DETAIL 줄에 그 이름이 실린다. 틀린 비밀번호는 실리지 않았다(출력 882행, 889~897행).
- **PostgreSQL의 STATEMENT 줄에는 SQL의 글만 실리고 넣은 값은 실리지 않았다.** 값 자리는 `$1` 같은 자리 표시다. 작은따옴표로 싼 글은 `'simple'`과 식별자(uuid)뿐이다(출력 937~938행). 이것은 이미지의 기본 설정(`log_min_error_statement=error`, `log_parameter_max_length_on_error=0`, `log_statement=none`. 출력 113~123행)에서의 결과다.
- **임베딩 서버 로그에는 요청의 글이 실리지 않았다.** 요청마다 걸린 시간만 든 `Success` 줄이 남는다. 실린 값은 임베딩 서버에 바로 보낸 요청의 `model` 칸 하나뿐이다(출력 273행). 서버와 작업자는 그 칸에 설정의 모델 이름을 넣는다(`src/rag_engine/adapters/tei.py` 160행을 읽었다).
- **프록시 접근 로그에는 요청 경로가 실리고 질의 문자열과 본문은 실리지 않았다.** 경로에 이름이 드는 API에서는 그 이름이 실린다. 원천 이름(출력 181행), 백업 예약 이름(출력 614행), 계정 이름(출력 782행), 문서 식별자(출력 191행)다. 접속한 쪽의 주소도 줄마다 실린다. 질의 문자열 표지(`GMARK`)와 본문 표지(`YMARK`)는 모든 장면에서 0줄이다.
- **토큰, 데이터베이스 비밀번호, 계정 비밀번호, 로그인 쿠키 값은 여섯 서비스의 로그 어디에도 없다.** 장면마다 센 120줄(창 20개 × 서비스 6개) 모두에서 0이다.

## 결과

아래의 "쟀다"와 괄호 안의 행 번호는 모두 `run.py`가 낸 `run_out.txt`에 그 값이 글자로 있는 것이다. 세는 값은 "그 글자가 든 줄의 수"다.

### 0. 스택과 설정

모델이 든 볼륨은 `rag-latency-probe_tei-data`를 골랐다. `rag-engine-test_tei`는 `ls`가 아무것도 내지 않았다(출력 66~72행). 임베딩 서버는 그 볼륨을 읽기 전용으로 붙인 채로 떴다(출력 81행, 87행). 읽기 전용으로 뜨지 않을 때 새 사본 볼륨으로 다시 띄우는 길(`run.py` 1149행)은 돌지 않았다(출력에 그 문장이 없다). 스택은 34.5초에 떴다(출력 85~87행). 세 컨테이너의 로그 드라이버는 `local`이다(출력 89행, 92행, 95행. `compose.yaml`은 로그 설정을 주지 않는다. 출력 78행, 81행, 84행의 `logging=None`).

PostgreSQL의 로그 설정은 아래와 같다(출력 113~124행). `compose.yaml`은 `postgres`에 명령을 주지 않으므로(출력 77행의 `command=None`) 이미지의 기본값이다.

| 설정 | 값 |
|---|---|
| `log_statement` | `none` |
| `log_min_error_statement` | `error` |
| `log_min_duration_statement` | `-1` |
| `log_parameter_max_length` | `-1` |
| `log_parameter_max_length_on_error` | `0` |
| `log_connections` | (빈 값) |
| `log_error_verbosity` | `default` |
| `log_line_prefix` | `%m [%p] ` |
| `log_min_messages` | `warning` |
| `log_destination` | `stderr` |
| `logging_collector` | `off` |

요청은 프로젝트 네트워크에 붙인 버릴 컨테이너(서버 이미지)에서 `https://proxy:8443`(443 자리)과 `https://proxy:9443`(관리 포트 자리)으로 보냈다. 그 컨테이너의 주소는 `172.18.0.8`이다(출력 127~130행).

### 장면마다

"일어났는가"는 장면이 재려던 상황을 실제로 일으켰는지다. 세 로그의 칸은 그 장면 동안의 줄 수와 표지가 든 줄이다. 적지 않은 갈래는 모두 0이다.

| 장면 | 일으킨 일 | 일어났는가 | postgres | embedding | proxy | 출력 |
|---|---|---|---|---|---|---|
| 0 | 문서(DOCX)를 넣고 색인된 뒤 MCP 검색과 관리자 페이지의 검색 시험 경로로 찾는다 | 측정. 문서가 `indexed`가 됐고 검색의 첫 결과에 문서 표지가 들었다(172행) | 0줄 | 3줄, 표지 0 | 10줄. 경로의 원천 이름 1줄 | 174~176행, 181행 |
| 1(가) | 토큰 한도를 넘는 질문(43500자, 25500토큰) | **측정 아님**. 임베딩 서버가 거절하지 않고 4096토큰으로 잘라 200을 냈다(209~210행, 218행) | 0줄 | 4줄, 표지 0 | 6줄, 표지 0 | 220~222행 |
| 1(나) | 임베딩 서버의 본문 한도를 넘는 질문(2200050바이트) | 측정. 검색이 `search_unavailable`로 끝났고, 같은 크기의 글을 임베딩 서버에 바로 보내면 413이다(237행, 239행, 241행) | 0줄 | 1줄, 표지 0 | 3줄, 표지 0 | 243~245행 |
| 1(다) | 임베딩 서버에 바로 보낸 깨진 요청 다섯 | 응답이 422, 400, 200, 422, 400이다(256~264행) | 0줄 | 4줄. `model` 칸의 표지 1줄 | 0줄 | 266~268행, 273행 |
| 2(가) | `pause postgres`를 건 채 검색 | **측정 아님**. `unpause` 뒤 검색이 실패하지 않고 27.99초에 결과를 냈다(295행, 297행) | 0줄 | 1줄, 표지 0 | 7줄, 표지 0 | 301~303행 |
| 2(나) | 검색이 임베딩을 기다리는 동안 `pause postgres` | 측정. 검색이 30.73초 뒤 `search_unavailable`로 끝났다(326~327행) | 0줄 | 2줄, 표지 0 | 4줄, 표지 0 | 332~334행 |
| 2(다) | 표 `chunks`를 잠근 채 검색 | 측정. 검색 문장이 잠금을 기다리는 것을 봤고 검색이 `search_unavailable`로 끝났다(352~353행, 355행) | 2줄(ERROR와 STATEMENT), 표지 0 | 1줄, 표지 0 | 4줄, 표지 0 | 359~361행, 366~367행 |
| 3(가) | 색인 도중 `pause postgres` 20초 | 측정. 오류 없이 `indexed`가 됐다(387행) | 0줄 | 2줄, 표지 0 | 7줄, 표지 0 | 389~391행 |
| 3(나) | 색인 도중 `kill -s SIGKILL postgres` 뒤 다시 띄움 | 측정. 판정 줄이 근거로 든 값은 조회 실패였고, 색인 중이었다는 것은 404행과 415행이 보인다(위 "판정할 실행"). FATAL 15줄이 남았고 문서는 `indexed`가 됐다(416행) | 34줄, 표지 0 | 2줄, 표지 0 | 15줄, 표지 0 | 420~422행, 427~458행 |
| 3(다) | 조각을 넣는 문장(`INSERT INTO chunks`)을 잠금에 걸어 두고 `pg_cancel_backend` | 측정. 문서가 `failed`가 됐다(483행, 486행, 491행) | 4줄(ERROR, CONTEXT, STATEMENT), 표지 0 | 1줄, 표지 0 | 2줄, 표지 0 | 493~495행, 500~502행 |
| 3(라) | 같은 문장에 `pg_terminate_backend` | 측정. 작업이 다시 시도되어 `indexed`가 됐다(516행, 519행, 523~524행) | 4줄(FATAL, CONTEXT, STATEMENT), 표지 0 | 2줄, 표지 0 | 25줄, 표지 0 | 526~528행, 533~535행 |
| 4 | 같은 문서 키, 원천 이름, 계정 이름, 백업 예약 이름을 차례로, 그리고 한꺼번에 | 측정. ERROR 24줄(580행) | 72줄. DETAIL 24줄에 값이 실렸다(문서 키 8, 원천 이름 8, 계정 이름 7, 백업 예약 이름 1) | 2줄, 표지 0 | 39줄. 경로의 백업 예약 이름 1줄 | 582~584행, 589~614행 |
| 4(바) | tsquery 연산자 글자와 따옴표가 든 질문, NUL이 든 메타데이터, 문서 식별자 자리의 표지 | 측정. 두 검색이 오류 없이 결과를 냈고 뒤의 둘은 422다(684행, 689행, 694행, 696~697행) | 0줄 | 2줄, 표지 0 | 8줄. 경로에 넣은 질문 표지 1줄 | 699~701행, 706행 |
| 5 | 색인 도중 `kill embedding` 뒤 다시 띄움 | 측정. 죽인 직후 문서가 `ingesting`이었고 다시 띄운 뒤 `indexed`가 됐다(725행, 731행) | 0줄 | 26줄(INFO 22, WARN 4), 표지 0 | 20줄, 표지 0 | 734~736행, 741~754행 |
| 6(가) | 질의 문자열과 경로에 표지 | 응답이 200, 404, 200, 404, 404다(763~771행) | 0줄 | 0줄 | 6줄. 경로 표지 2줄, 경로의 계정 이름 1줄. 질의 문자열 표지 0 | 773~775행, 780~789행 |
| 6(나) | 서버를 멈춘 채 요청 | 측정. 443 자리는 60.0초 뒤 504, 관리 포트 자리는 3.3초 뒤 500이다(797행, 799행, 813행) | 0줄 | 0줄 | 15줄, 표지 0 | 815~817행, 822~836행 |
| 6(다) | 관리 포트 자리에 2MiB 본문 | 측정. 413이다(839~840행) | 1줄, 표지 0 | 0줄 | 1줄, 표지 0 | 842~844행, 849행 |
| 6(라) | 깨진 요청 줄 둘과 TLS 없이 보낸 요청 하나 | 셋 다 400이다(852행, 854행, 856행) | 0줄 | 0줄 | 3줄. 경로 표지 1줄 | 858~860행, 865~869행 |
| 7 | 틀린 비밀번호, 없는 역할, 없는 데이터베이스로 접속 | 측정. FATAL 3줄(880행) | 6줄. 역할 이름 2줄, 데이터베이스 이름 1줄. 틀린 비밀번호 0 | 0줄 | 1줄, 표지 0 | 882~884행, 889~897행 |

서버, 작업자, 관리자 페이지의 로그(대조)에서도 표지와 비밀 값이 든 줄은 모든 장면에서 0이다(장면마다의 `server:`, `worker:`, `admin:` 줄. 예: 출력 177~179행, 585~587행).

### PostgreSQL 로그에 실린 줄

**정상일 때는 아무 줄도 남지 않는다.** 장면 0(넣기, 색인, 검색) 동안 0줄이다(출력 174행, 182행). 스택을 띄우고 토큰과 계정과 원천을 만드는 동안의 56줄에도 표지가 없다(출력 149행).

**검색 문장이 취소되면 ERROR와 STATEMENT가 남고 질문은 없다(장면 2(다)).**

```
ERROR:  canceling statement due to user request
STATEMENT:  WITH vec AS (SELECT c.id, row_number() OVER (ORDER BY c.embedding::vector(1024) <=> CAST($1 AS vector)) AS rank FROM chunks c WHERE c.index_version_id = '01a26f8f-46fd-7b58-87ab-8dd9215c9f37' AND c.group_id IN (SELECT group_id FROM knowledge_base_groups
```

출력 366~367행이다(STATEMENT는 300자에서 잘라 찍었다). 이 두 줄에 질문 표지와 한글 낱말은 0이다(출력 359행). 작은따옴표로 싼 식별자는 색인 판의 식별자다(`src/rag_engine/adapters/postgres/vector_index.py` 100행의 검색 SQL을 읽었다).

**PostgreSQL이 멈춰 있어(pause) 검색이 실패하면 PostgreSQL 로그에는 아무 줄도 남지 않는다(장면 2(나)).** 0줄이다(출력 332행, 338행). 그때 서버 로그에는 psycopg의 경고 둘(`query cancellation failed: cancellation timeout expired`, `query not terminated after cancellation: closing connection`)이 남았다(출력 345~346행).

**조각을 넣는 문장이 취소되거나 끊기면 ERROR(또는 FATAL), CONTEXT, STATEMENT가 남고 본문은 없다(장면 3(다), 3(라)).**

```
ERROR:  canceling statement due to user request
CONTEXT:  while locking tuple (0,1) in relation "groups" ⏎ SQL statement "SELECT 1 FROM ONLY "public"."groups" x WHERE "id" OPERATOR(pg_catalog.=) $1 FOR KEY SHARE OF x"
STATEMENT:  INSERT INTO chunks (id, document_id, index_version_id, ordinal, text, token_count, location, embedding, keywords, source_content_hash, group_id, updated_at, effective_date, access_groups) VALUES ($1::UUID, $2::UUID, $3::UUID, $4::INTEGER, $5::VARCHAR, $6:
```

출력 500~502행이다(`⏎`는 로그에서 줄이 바뀐 자리다). 끊은 경우는 첫 줄이 `FATAL:  terminating connection due to administrator command`다(출력 533~535행). 조각의 글은 `$5::VARCHAR` 자리로 넘어가고, 이 줄들에 문서 본문 표지, 키 표지, 파일 이름 표지, 메타데이터 표지, 한글 낱말은 0이다(출력 493행, 526행).

**PostgreSQL을 죽였다 띄우면 FATAL 줄과 복구 줄이 남고 표지는 없다(장면 3(나)).** `FATAL:  terminating connection due to unexpected postmaster exit` 6줄, `FATAL:  the database system is starting up` 5줄, `FATAL:  the database system is not yet accepting connections`와 그 DETAIL 4쌍, 그리고 다시 뜨는 LOG 줄들이다(출력 427~458행). 색인 도중 20초 멈췄다 푼 경우(장면 3(가))는 0줄이다(출력 389행, 395행).

**겹친 값은 DETAIL 줄에 실린다(장면 4).**

```
ERROR:  duplicate key value violates unique constraint "uq_documents_source_id_key"
DETAIL:  Key (source_id, key)=(01a26f8f-9904-7553-9ec1-140d5efdaba1, KMARKLIJZZJJRFOURB/leave.docx) already exists.
STATEMENT:  INSERT INTO documents (id, source_id, key, group_id, title, mime, size_bytes, content_hash, blob_path, metadata, updated_at, effective_date, access_groups, status, error_code, generation, deleted_at, purged_at, created_at, modified_at, change_marker, ski
```

출력 616~618행이다. 값이 실린 DETAIL 줄은 네 가지이고 모두 24줄이다(출력 589~612행).

| 겹친 것 | 제약 이름 | DETAIL 줄의 모양 | 줄 수 | 요청이 받은 상태 | 출력 |
|---|---|---|---|---|---|
| 문서 키(같은 새 키로 12개를 한꺼번에) | `uq_documents_source_id_key` | `Key (source_id, key)=(<원천 식별자>, <문서 키>) already exists.` | 8 | 12개 모두 202(556행) | 589~596행 |
| 원천 이름(이미 있는 이름 1번, 새 이름을 8개 한꺼번에) | `uq_sources_name` | `Key (name)=(<원천 이름>) already exists.` | 8 | 409 하나, 그리고 201 하나와 409 일곱(559행, 561행) | 597~604행 |
| 계정 이름(같은 이름 다시 1번, 첫 계정의 이름 1번, 새 이름을 6개 한꺼번에) | `pk_operator_accounts` | `Key (name)=(<계정 이름>) already exists.` | 7 | 409 둘, 그리고 201 하나와 409 다섯(567행, 569행, 571행) | 605~611행 |
| 백업 예약 이름(같은 이름 다시 1번) | `uq_backup_schedules_name` | `Key (name)=(<예약 이름>) already exists.` | 1 | 409(576행) | 612행 |

제약 이름 넷은 출력 907~910행에 있다. 같은 키의 문서를 차례로 다시 넣는 것은 오류가 아니다(`unchanged`, `updated`. 출력 551행, 553행). 문서 키가 DETAIL 줄에 실리는 것은 같은 새 키가 한꺼번에 들어와 겹쳤을 때이고, 그때도 요청은 12개 모두 202를 받았다. STATEMENT 줄에는 값이 없다. 이 장면의 24줄 가운데 표지가 든 줄은 모두 DETAIL 줄이다(출력 589~612행의 24줄이 모두 `DETAIL:`이다).

**값을 되찍는 오류를 노린 입력은 PostgreSQL 로그에 아무 줄도 남기지 않았다(장면 4(바)).** `& | ! ( ) <-> :*`가 든 질문과 작은따옴표·역빗금이 든 질문의 검색은 오류 없이 결과를 냈고(출력 684행, 689행), 메타데이터의 NUL과 문서 식별자 자리의 글은 서버가 422로 막았다(출력 694행, 696행). PostgreSQL 로그는 0줄이다(출력 699행, 707행).

**접속에 실패하면 역할 이름과 데이터베이스 이름이 실린다(장면 7).**

```
FATAL:  password authentication failed for user "rag"
DETAIL:  Connection matched file "/var/lib/postgresql/18/docker/pg_hba.conf" line 128: "host all all all scram-sha-256"
FATAL:  password authentication failed for user "rmarkbfpdhzohseven"
DETAIL:  Role "rmarkbfpdhzohseven" does not exist. ⏎ Connection matched file "/var/lib/postgresql/18/docker/pg_hba.conf" line 128: "host all all all scram-sha-256"
FATAL:  database "xmarkmzunwpnxseven" does not exist
```

출력 893~897행이다. 접속하며 준 틀린 비밀번호(`WMARK`)와 맞는 데이터베이스 비밀번호는 0줄이다(출력 882행).

### 임베딩 서버 로그에 실린 줄

**요청 하나에 줄 하나가 남고 걸린 시간만 든다.**

```
INFO openai_embed{total_time="282.647791ms" tokenization_time="313.437µs" queue_time="4.529126ms" inference_time="273.85667ms"}: text_embeddings_router::http::server: router/src/http/server.rs:1316: Success
```

출력 186행이다. 뜬 뒤의 53줄 가운데 처음 뜰 때 없던 모양은 넷뿐이고 그 가운데 이 모양이 26줄이다(출력 964~968행).

**긴 질문은 거절되지 않고 잘린다(장면 1(가)).** 25500토큰짜리 질문을 임베딩 서버에 바로 보내자 16.1초 뒤 200을 냈고 응답의 `usage`가 4096토큰이다(출력 206행, 209~210행). 뜰 때의 WARN 줄이 이 동작을 적는다(`Input sequences will be truncated to `4096` tokens`. 출력 957행). 그래서 "임베딩 서버가 거절하는 긴 질문"은 토큰 수로는 일으키지 못했다. 이 장면의 로그는 Success 줄 4줄뿐이다(출력 221행, 230~233행).

**본문 한도(2000000바이트)를 넘는 요청은 413으로 거절되고 로그 줄을 남기지 않는다(장면 1(나)).** 응답은 `Failed to buffer the request body: length limit exceeded`다(출력 239행). 그 장면 동안 임베딩 서버 로그는 1줄이고 그 줄은 0.1초짜리 Success 줄이다(출력 244행, 253행). 그 한 줄은 프로브가 장면 끝에 보내는 표지 없는 짧은 확인 요청(출력 240행)의 것으로 본다(어림. 줄에 어느 요청인지가 없다). 2.2MB 질문의 검색이 0.84초에 `search_unavailable`로 끝난 것(출력 237행)이 임베딩 서버의 413 때문인지는 출력이 가르지 않는다(어림).

**깨진 요청 다섯 가운데 로그에 값이 실린 것은 `model` 칸 하나다(장면 1(다)).**

```
WARN openai_embed: text_embeddings_router::http::server: router/src/http/server.rs:1159: The provided `model=NMARKCJTKLKSDONE` has not been found, the `model` parameter should be provided either empty or with `model=BAAI/bge-m3` instead.
ERROR openai_embed: text_embeddings_router::http::server: router/src/http/server.rs:1231: batch size 33 > maximum allowed batch size 32
ERROR openai_embed:embed_pooled{truncate=true truncation_direction=Right prompt_name=None normalize=true dimensions=None}: text_embeddings_core::infer: core/src/infer.rs:355: Input validation error: `inputs` cannot be empty
```

출력 277~279행이다. 칸의 꼴이 틀린 요청(422)은 응답 본문에 보낸 글을 되찍었다(출력 256행). 그 요청과 끊긴 JSON(400. 출력 258행)은 로그에 줄을 남기지 않았다(그 장면의 로그는 위 셋과 Success 줄 하나, 모두 4줄이다. 출력 267행, 275행). 요청의 글에 넣은 표지(`EMARK`)와 한글 낱말은 0줄이다(출력 267행).

**임베딩 서버를 죽였다 띄운 동안 ERROR 줄과 표지가 든 줄은 없다(장면 5).** 26줄이고 수준은 INFO 22, WARN 4다(출력 735행, 741행). WARN 넷은 처음 뜰 때도 나온 줄이다(출력 743~746행, 957행). INFO 22줄 가운데 출력에 찍힌 것은 앞의 여섯이고 모두 다시 뜰 때의 줄이다(출력 748~753행). 나머지 16줄의 글은 출력에 없다. 작업자 쪽에는 `job_finished result=queued error_code=embedding_unavailable`이 남았다(출력 756행).

**뜰 때 설정을 한 줄로 찍는다.** 출력 969행에 전체(772자)가 있다. 모델 이름은 임베딩 서버가 스스로 일부를 가려 `model_id: "BAA*/**e-m3"`로 찍었고, `hostname: "8d60cdfa7f84"`(컨테이너 식별자의 앞 12자. 출력 91행의 식별자와 앞이 같다), `hf_api_token: None`, `hf_token: None`, `api_key: None`, `huggingface_hub_cache: Some("/data")`, `payload_limit: 2000000`이 든다.

### 프록시 로그에 실린 줄

**접근 로그는 시각, 접속 주소, 메서드, 경로, 상태, 걸린 시간이다.** 질의 문자열은 없다(`deploy/standalone/proxy/site.conf` 34행의 `log_format`을 읽었다).

```
2026-12-13T13:20:17+00:00 172.18.0.8 POST /api/v1/ingest/documents 202 0.066
2026-12-13T13:20:18+00:00 172.18.0.8 GET /api/v1/admin/documents/01a26f8f-b0c5-764e-ab61-1ebfa36f43aa 200 0.012
2026-12-13T13:20:22+00:00 172.18.0.8 POST /mcp 200 0.003
2026-12-13T13:20:23+00:00 172.18.0.8 POST /api/v1/admin/search 200 0.098
2026-12-13T13:20:23+00:00 172.18.0.8 GET /api/v1/admin/sources/smarkrdjhwdkxprep 200 0.009
2026-12-13T13:20:24+00:00 172.18.0.8 GET /api/v1/admin/documents 200 0.010
```

출력 190~199행에서 고른 줄이다. 마지막 줄은 `?source=<원천 이름>&key=<문서 키>`를 붙여 보낸 요청이고(출력 170행) 로그에는 경로만 남았다. 문서 키 표지는 프록시 로그에서 0줄이다(출력 176행).

**경로에 든 이름은 실린다.**

| 실린 것 | 줄 | 출력 |
|---|---|---|
| 원천 이름 | `GET /api/v1/admin/sources/smarkrdjhwdkxprep 200` | 181행 |
| 문서 식별자(uuid) | `GET /api/v1/admin/documents/01a26f8f-b0c5-764e-ab61-1ebfa36f43aa 200` | 191행 |
| 백업 예약 이름 | `DELETE /api/v1/admin/backup-schedules/bmarkocsmjjpdfour 204` | 614행 |
| 계정 이름(없는 계정) | `POST /api/v1/accounts/amarkvmcuppwksix/unlock 404` | 782행 |
| 허용 목록 밖의 경로 | `GET /nope/UMARKTTHGSCIBSIX/x 404` | 780~781행 |
| 문서 식별자 자리에 넣은 글 | `GET /api/v1/admin/documents/QMARKTRGHBAUNFOURF 422` | 706행 |
| TLS 없이 보낸 요청의 경로 | `GET /plain/UMARKTTHGSCIBSIX 400` | 865행 |

**질의 문자열과 본문은 실리지 않는다.** 질의 문자열 표지(`GMARK`)는 허용된 경로, 404 경로, 서버가 멈춘 동안의 504, TLS 없이 보낸 요청 모두에서 0줄이다(출력 775행, 817행, 860행). 관리 포트 자리에 보낸 2MiB 본문의 표지(`YMARK`)도 0줄이고 남은 줄은 `POST /api/v1/auth/login 413 0.008` 하나다(출력 844행, 849행). 요청 줄이 깨진 요청 둘은 메서드와 경로 자리가 `- -`로 남았다(출력 867~868행).

**서버가 멈춰 있으면 오류 로그 줄이 남는다.** `[error] 22#22: server could not be resolved (3: Host not found)`가 8줄이다(출력 823~834행, 996행). 요청의 글은 없고 뒷단의 이름(`server`)이 든다. `site.conf` 31행은 요청을 처리하다 난 오류의 로그를 버리고(`error_log /dev/null`) `nginx.conf` 7행은 프로세스의 일을 `notice`부터 남긴다(둘을 읽었다). 이 줄은 뒤쪽 설정이 남긴 것으로 본다(어림).

**접속 주소는 두 가지다.** 접근 로그 172줄 가운데 `172.18.0.8`(요청용 컨테이너)이 152줄, `127.0.0.1`이 20줄이다(출력 971~972행). `127.0.0.1`의 줄은 `GET / 404`다(출력 979행). 컨테이너 안의 건강 확인으로 본다(어림). 상태 코드의 분포는 출력 973행에 있다.

### 로그 줄의 모양

스택을 띄운 때부터 치우기 직전까지의 로그 전체에서 뽑았다.

**postgres(179줄. 출력 904행).** 줄 머리의 종류마다의 줄 수는 머리 없는 줄 46, 이어지는 줄 3, CONTEXT 2, DETAIL 30, ERROR 26, FATAL 19, LOG 26, STATEMENT 27이다.

| 종류 | 항목 | 모양 | 예 | 출력 |
|---|---|---|---|---|
| ERROR | 26 | 5 | `canceling statement due to user request`(2), `duplicate key value violates unique constraint "<제약>"`(제약 넷, 8·8·7·1) | 905~910행 |
| DETAIL | 30 | 5 | `Consistent recovery state has not been yet reached.`(4), `Key (source_id, key)=(...) already exists.`(8), `Key (name)=(...) already exists.`(16), `Connection matched file ...`(1), `Role "..." does not exist. ...`(1) | 911~916행 |
| STATEMENT | 27 | 6(다섯만 찍었다) | 검색의 `WITH vec AS (...)`(1), `INSERT INTO chunks`(2), `INSERT INTO documents`(8), `INSERT INTO sources`(8), `INSERT INTO operator_accounts`(7) | 917~922행 |
| FATAL | 19 | 7(다섯만 찍었다) | `terminating connection due to unexpected postmaster exit`(6), `the database system is starting up`(5), `the database system is not yet accepting connections`(4), `terminating connection due to administrator command`(1), `password authentication failed for user "rag"`(1) | 923~928행 |
| LOG | 26 | 18(다섯만 찍었다) | `listening on Unix socket ...`, `database system was shut down at ...`, `database system is ready to accept connections` | 929~934행 |
| CONTEXT | 2 | 1 | `while locking tuple (0,1) in relation "groups" ...` | 935~936행 |

STATEMENT 27개 가운데 가장 긴 것은 2520자이고, `$n` 자리는 모두 615개, 작은따옴표로 싼 글은 모두 27개다. 그 27개는 `'simple'` 21개와 식별자(uuid) 6개다(출력 937~938행). 머리 없는 줄 46줄 가운데 빈 줄이 아닌 것은 32줄이고, 출력에 찍힌 다섯은 처음 뜰 때 데이터베이스를 만드는 글이다(출력 939~945행). 다시 뜰 때의 머리 없는 줄 하나는 출력 434행에 있다.

**embedding(77줄. 출력 947행).** 처음 뜰 때 24줄이 모두 다른 모양이다(출력 948~963행. 열다섯만 찍었다). 그 뒤 53줄 가운데 처음 뜰 때 없던 모양은 넷이다. Success 줄(26), `model`을 찾지 못했다는 WARN(1), 배치 크기 ERROR(1), 빈 글 ERROR(1)이다(출력 964~968행). 나머지 24줄(53 − 26 − 1 − 1 − 1)은 장면 5에서 다시 뜰 때의 줄로 본다(어림. 모양 절은 처음 뜰 때 있던 모양을 다시 세지 않는다).

**proxy(210줄. 출력 971행).** 접근 로그 172줄과 그 밖 38줄이다. 접근 로그의 다섯 줄은 출력 974~978행에 있다. 그 밖의 줄은 16가지 모양이고, 뜰 때의 `docker-entrypoint.sh` 줄 8가지, nginx의 `[notice]` 줄 7가지(`nginx/1.30.6`, `OS: Linux 6.18.58.1-microsoft-standard-WSL2` 등), 위의 `[error]` 줄 하나다(출력 981~996행).

## 표지 말고 실린 민감해 보이는 것

위 결과에서 모은 것이다. 괄호 안이 그 줄이다.

- **PostgreSQL 로그.** 문서 키와 원천 식별자(DETAIL. 출력 589행), 원천 이름(DETAIL. 출력 597행), 계정 이름(DETAIL. 출력 605행), 백업 예약 이름(DETAIL. 출력 612행), 접속하며 준 역할 이름과 데이터베이스 이름(FATAL과 DETAIL. 출력 889~891행), `pg_hba.conf`의 경로와 맞은 규칙 줄(DETAIL. 출력 894행), 표와 칸의 이름이 든 SQL의 글과 색인 판의 식별자(STATEMENT. 출력 367행), 버전과 듣는 주소·포트·소켓 경로(LOG. 출력 436~439행).
- **임베딩 서버 로그.** 요청의 `model` 칸(WARN. 출력 273행), 컨테이너 호스트 이름과 일부를 가린 모델 이름, 값이 `None`인 토큰 칸 셋의 이름(뜰 때의 설정 줄. 출력 969행), 요청마다의 걸린 시간(출력 186행).
- **프록시 로그.** 접속한 쪽의 주소(이 실행에서는 요청용 컨테이너의 `172.18.0.8`. 출력 190행), 경로에 든 원천 이름·계정 이름·백업 예약 이름·문서 식별자(출력 181행, 782행, 614행, 191행), 허용 목록 밖으로 보낸 경로의 글(출력 780행), nginx 버전과 호스트 커널(출력 990행, 992행).
- **실리지 않은 것.** 질문, 문서 본문, 파일 이름, 메타데이터 값, 질의 문자열, 요청 본문, 토큰, 데이터베이스 비밀번호, 계정 비밀번호, 로그인 쿠키 값, 접속하며 준 틀린 비밀번호.

## 과제와 다르게 한 것

- 문서는 DOCX로 지어 넣었다. 제품이 받는 형식이 PDF, DOCX, HWPX다(`src/rag_engine/adapters/parsers/registry.py` 21행을 읽었다).
- 검색 시간 제한은 줄이지 않고 기본값 20초로 두었다(`src/rag_engine/adapters/settings.py` 104행을 읽었다). `.env`에는 이름공간, 판, 허용 호스트 이름, 데이터베이스 비밀번호 넷만 채웠다(출력 44~45행).
- 요청을 보내는 도우미 `in_network.py`를 같은 폴더에 하나 더 두었다. 요청용 컨테이너에 읽기 전용으로 붙여 돌린다(출력 127행).
- 장면을 덧붙였다. 1(가)가 "측정 아님"이어서 1(나)와 1(다)를, 2(가)가 "측정 아님"이어서 2(나)와 2(다)를 더했다. 3은 `pause`와 SIGKILL을 둘 다 돌고, 문장이 실제로 취소되는 경우를 만들려고 3(다)와 3(라)를 더했다. 4(바)와 7은 값을 되찍을 만한 다른 길을 보려고 더했다.

## 알아 둘 것

- 장면 1(가)는 "측정 아님"이다. 임베딩 서버(`--max-batch-tokens 4096`으로 뜬 TEI)는 긴 글을 거절하지 않고 자른다. 임베딩 서버가 요청을 거절하게 만든 길은 본문 크기(413), 글의 개수(33개), 빈 글이었다. 뒤의 둘은 서버와 작업자가 보내지 않는 꼴의 요청을 프로브가 임베딩 서버에 바로 보낸 것이다.
- 장면 2(가)도 "측정 아님"이다. PostgreSQL을 멈춘 채 검색을 보내고 28초 뒤에 풀자(`run.py` 1315행의 기다림이다. 읽었다) 검색이 27.99초에 결과를 냈다(출력 295행). 검색 시간 제한 20초가 왜 걸리지 않았는지는 이 프로브가 가르지 않는다. 검색이 인증 단계에서 기다렸기 때문으로 본다(어림).
- 장면 2(나)에서 PostgreSQL 로그가 0줄인 것은 PostgreSQL 프로세스가 멈춰 있어 취소를 받지 못한 경우다. 장면 2(다)처럼 PostgreSQL이 살아 있고 문장만 기다리는 경우에는 ERROR와 STATEMENT가 남는다.
- 겹친 문서 키의 DETAIL 줄 수는 한꺼번에 들어온 요청이 얼마나 겹쳤는지에 달려 실행마다 달랐다("판정할 실행"의 셋째 항목). 값이 실린다는 것은 세 실행 모두 같았다.
- STATEMENT 줄에 값이 없는 것은 서버가 값을 자리 표시(`$n`)로 넘기고 PostgreSQL이 오류 때 그 값을 찍지 않는 설정(`log_parameter_max_length_on_error=0`)이기 때문으로 본다(어림. 설정 값은 출력 122행에 있고, 그 설정을 바꿔 다시 재지는 않았다).
- 프록시 로그의 접속 주소는 이 실행에서 요청용 컨테이너의 주소다. 실제 설치에서 무엇이 찍히는지(사용자 PC의 주소인지, 앞단 장비의 주소인지)는 재지 않았다.
- 출력 84행에는 작업 폴더의 실제 경로(`C:\\Users\\User\\AppData\\Local\\Temp\\rag-diag-logs-8a921b0d\\...`)가 그대로 찍혔다. `docker compose config`가 낸 경로를 옮긴 자리이고, 다른 자리에서는 `<작업>`, `<묶음>`으로 바꿔 찍는다.
- 장면 6(다) 동안 PostgreSQL 로그에 1줄이 있었는데(출력 842행) 그 장면은 프록시 줄만 찍어 그 줄의 글은 출력에 없다. 표지는 0이다. 5분마다 남는 체크포인트 줄로 본다(어림).

## 재지 않은 것

- 리눅스 서버에서 돌린 것이 아니다(Windows Docker Desktop). 로그 드라이버는 이 PC의 `local`이다. `json-file`이나 `journald`에서 `docker compose logs`가 내는 글이 같은지는 재지 않았다.
- PostgreSQL의 로그 설정을 바꾼 설치는 재지 않았다. `log_statement`, `log_min_duration_statement`, `log_parameter_max_length_on_error`를 바꾸면 문장과 값이 실릴 수 있다(어림). `compose.yaml`은 이 설정을 주지 않는다.
- 임베딩 서버에 API 키나 Hugging Face 토큰을 준 설치에서 뜰 때의 설정 줄이 그 값을 어떻게 찍는지는 재지 않았다. 이 스택에서는 셋 다 `None`이다.
- 리랭커는 띄우지 않았다. 리랭커의 로그는 재지 않았다.
- 폴더를 읽는 원천(동기화)은 돌리지 않았다. 원천은 밀어 넣는 것 하나만 만들었다. 동기화 도중의 오류, 폴더 경로와 파일 이름이 로그에 실리는지는 재지 않았다.
- PDF와 HWPX 문서, 파서가 실패하는 깨진 문서는 넣지 않았다.
- 삭제, 재색인, 백업과 복원, 로그인 실패와 계정 잠금, 토큰 발급과 폐기 도중의 오류는 일으키지 않았다. 겹치는 값으로 본 표는 `documents`, `sources`, `operator_accounts`, `backup_schedules` 넷뿐이다. 고유 제약이 걸린 다른 표(그룹, 지식베이스, 토큰 등)는 재지 않았다.
- 고유 제약 말고 값을 되찍는 PostgreSQL 오류(외래 키 위반, 길이 초과, 형 변환 실패)는 일으키지 못했거나 일으키지 않았다. 장면 4(바)의 입력 넷은 PostgreSQL에 오류를 내지 않았다.
- 디스크가 가득 찬 경우, 메모리가 모자라 서비스가 죽는 경우, 연결 수 한도를 넘는 경우는 재지 않았다.
- 프록시의 TLS 맺기 실패, 연결 수 제한(`limit_conn`)에 걸린 요청, 아주 긴 경로나 머리는 재지 않았다. 프록시의 오류 로그 줄은 뒷단 이름을 풀지 못한 한 가지만 봤다.
- 서버, 작업자, 관리자 페이지의 로그는 표지를 세기만 했다(모두 0). 그 로그의 줄 모양은 이 프로브의 범위가 아니다.
- 장면마다 한 번씩만 일으켰다. 같은 장면을 되풀이해 줄 수의 흩어짐을 재지 않았다.
