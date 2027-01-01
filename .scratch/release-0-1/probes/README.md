# release-0-1 프로브

release-0-1(첫 정식 릴리스 0.1.0을 내는 기능)의 명세를 쓰면서 근거로 삼으려고 돌린 스크립트와 그 출력이다. 프로브는 여섯이고 모두 명세 세션이 2026-12-31에 짓고 돌렸다. 표의 끝 세 줄은 티켓이 더했다(앞의 둘은 티켓 04, 마지막은 티켓 03).

**돌린 기계.** 이 문단은 표의 끝 세 줄을 뺀 것의 이야기다(끝 세 줄의 기계와 커밋은 그 줄과 그 일지가 적는다). 개발 PC 하나다. 처리 장치는 AMD Ryzen 7 3700X(코어 8개, 스레드 16개), 메모리 32GB, Windows 10이고, Docker Desktop의 Docker Engine은 29.9.2다(리눅스 쪽에 준 메모리는 약 15.6GiB). 표에서 "컨테이너"라고 적은 것도 이 PC의 Docker Desktop이 띄운 리눅스 컨테이너다. 실제 리눅스 서버에서 돌린 것은 하나도 없다. 제품의 코드는 저장소 커밋 `65c91d5f`의 것을 불렀다. `unknown-form-fields`만 커밋 `bdc287cc`에서 넓혀 다시 돌렸다. `image-id-by-store`는 제품의 코드와 이미지를 쓰지 않는다.

| 프로브 | 무엇을 재는지 | 어디가 근거로 드는지 | 다시 돌 때 필요한 것 | 잰 버전 |
|---|---|---|---|---|
| `reindex-start/run.py`(출력 `reindex-start/run_out.txt`, `reindex-start/run_50000_out.txt`) | 문서 10,000건이 든 지식베이스의 재색인 시작(`start_reindex`)에 걸리는 시간. Qdrant가 도는 때, 답이 없는 때(컨테이너를 얼려 둔다), 꺼진 때를 저마다 Windows에서 붙는 길과 컨테이너에서 붙는 길로 세 번씩 잰다. 그 가운데 지식베이스의 행을 잠그고 있는 시간도 따로 적는다. 둘째 출력은 같은 여섯 경우를 문서 50,000건으로 한 번씩 잰 것이다 | 명세 "재색인을 바로 다시 눌러도 끊기지 않게 한다"(보통 때는 고치지 않는 까닭과, 문서가 더 많을 때의 한계) | Docker와 이 PC에 이미 있는 이미지 셋(받지 않는다), 127.0.0.1의 포트 둘(기본 55600부터). 몇 분 걸린다. 둘째 출력은 `--scales 50000 --repeats 1 --port 55620 --out <출력 파일>`로 돌렸다 | PostgreSQL `pgvector/pgvector:0.8.7-pg18-trixie`, Qdrant 1.20.0(출력 1~6행) |
| `reindex-start/leftover.py`(출력 `reindex-start/leftover_out.txt`) | 앞 색인의 조각 100,000개가 아직 남은 채 같은 재색인을 시작하면 걸리는 시간. 컨테이너에서 한 번 잰다 | 명세 같은 절(정리 전체를 5초로 묶는 까닭) | 위와 같다. 기본 포트는 55610부터 | 위와 같다 |
| `unknown-form-fields/run.py`(출력 `unknown-form-fields/run_out.txt`) | 문서 넣기의 폼 칸과 문서 지우기의 주소 뒤 값에서, 서버가 모르는 이름을 지금 어떻게 다루는지와 거절하게 바꾸는 방법마다의 응답. 본문을 받지 않는 문서 지우기에 본문을 실었을 때의 응답도 같은 방법마다 본다. 이름을 읽는 방법이 제품의 모든 동작에서 계약 파일과 같은지와, 제품에서 본문을 받지 않는 동작이 몇인지도 본다 | 명세 "연동 형식: 모르는 이름을 거절한다", ADR 0031 이력 2026-12-31 | 이 저장소의 `uv` 환경. 네트워크와 데이터베이스를 쓰지 않는다. 몇 초 안에 끝난다 | fastapi 0.162.2, pydantic 2.14.3(출력 1행) |
| `early-cut/run.py`와 `early-cut/server.py`(출력 `early-cut/run_out.txt`) | 상한을 넘는 파일을 다 받기 전에 끊으면 보내는 프로그램이 무엇을 받는지, 서버가 얼마를 받고 임시 자리(`/tmp`)를 얼마나 쓰는지. 크기를 보는 방법 셋에, 보내는 길 둘(서버에 바로, 배포 파일의 프록시를 거쳐)과 보내는 프로그램 셋(curl, 길이를 적지 않은 curl, httpx2)을 곱해 300MiB 파일을 보내고, 끝으로 1,200MiB 파일을 보낸다 | 명세 "상한을 넘는 파일을 받다가 끊는다" | Docker, `curl`과 `openssl`, 지어 둔 서버 이미지, compose가 고정한 nginx 이미지(받지 않는다), 포트 둘(기본 55643부터), 임시 폴더의 자리 1.5GB. 1분 안팎 | fastapi 0.162.2, starlette 1.10.0, uvicorn 0.54.0, h11 0.16.0, python-multipart 0.0.33, curl 8.13.0(출력 1~2행) |
| `contract-sweep/sweep.py`(출력 `contract-sweep/sweep_out.txt`, `contract-sweep/sweep_out_52a67d6b.txt`) | 0.1.0에 실려 굳을 연동 형식을 훑을 때 볼 것을 늘 같은 차례로 찍는다. 이름을 모르는 칸을 거절하지 않는 요청, 정해진 값의 목록, 목록 응답의 칸 이름, "지금은"이나 "늘" 같은 말이 든 칸, MCP 도구의 칸이다. 둘째 출력은 티켓 08이 커밋 `52a67d6b`의 코드에서 다시 돌린 것이다. 그때 검색이 Qdrant를 읽게 되어 스크립트에 검색 사본 인자(`search_copy`) 하나를 채웠고, 찍는 내용은 그대로다 | 명세 "연동 형식의 마지막 훑기"와 그 앞의 세 절, 티켓 08의 `## Comments` | 이 저장소의 `uv` 환경. 데이터베이스에 닿지 않는다. 몇 초 안에 끝난다 | 첫 출력은 저장소 커밋 `65c91d5f`, 둘째 출력은 `52a67d6b`의 계약 파일과 도구(둘째는 클라우드 컨테이너에서 돌렸다) |
| `image-id-by-store/run.py`(출력 `image-id-by-store/run_out.txt`) | 이미지를 두는 방식(저장소)이 다른 Docker 사이로 이미지를 옮기면, 설치 안내 "폐쇄망 설치"의 ID 견주기가 맞게 옮긴 이미지를 다르다고 하는지. 새로 깐 29.9.2, 새로 깐 28.3.3, 옛 저장소를 쓰게 한 29.9.2가 서로 담고 싣는 아홉 짝에서 ID, 파일 층의 목록, 실행 설정을 저마다 견준다. 이름은 같고 내용이 다른 이미지로 바꿔 놓고도 견준다. 이름을 다시 붙이지 않고 digest로 담은 이미지를 실은 뒤에 그 이름으로 찾을 수 있는지도 본다 | 명세 "옮긴 이미지를 견주는 명령" | 높은 권한(privileged)의 컨테이너를 띄울 수 있는 Docker와 인터넷. Docker Hub의 공식 이미지 셋을 받는다(`docker:29.9.2-dind` 약 122MB, `docker:28.3.3-dind` 약 148MB, 띄운 엔진 안에서 `alpine` 약 4MB). 5분 안팎 | Docker Engine 29.9.2와 28.3.3(출력 2, 5, 8행), `alpine` 3.25.1(출력 3~4행) |
| `reindex-start/leftover.py`를 고치기 전과 뒤의 코드로 다시 돌린 것(출력 `reindex-start/leftover_cloud_before_out.txt`, `reindex-start/leftover_cloud_after_out.txt`, `reindex-start/leftover_cloud_300k_before_out.txt`, `reindex-start/leftover_cloud_300k_after_out.txt`) | 재색인 시작이 치우는 시간을 5초로 묶기 전(커밋 `6ade61f5`)과 뒤(커밋 `81badca8`)에, 조각 100,000개와 300,000개(`--chunks-per-document 30`)가 남은 채 시작에 걸리는 시간과 끝난 뒤 남은 조각. 저마다 한 번 | 티켓 04의 `## Comments` | 위의 것에 더해 서버 이미지. 클라우드 컨테이너(리눅스, 처리 장치 4개, 메모리 약 15GiB. `nproc`, `free -g`로 손으로 봤다)에서 돌렸다. 서버 이미지는 `deploy/images/Dockerfile`의 `server` 대상에 그 컨테이너의 프록시 인증서와 HTTPS apt 주소를 더해 지었고, 제품의 코드는 체크아웃의 `src`를 얹어 돌렸다 | Docker 29.10.2, PostgreSQL `pgvector/pgvector:0.8.7-pg18-trixie`, Qdrant 1.20.0(각 출력의 "0. 환경") |
| `reindex_time_limit_mutations.toml` | 티켓 04의 시험이 치우는 시간의 한도를 재는지 | 티켓 04의 일지 | 시험 PostgreSQL과 Qdrant(`compose.test.yml`), `tools/mutate.py` | 티켓 04의 코드 |
| `upload_cut_mutations.toml` | 티켓 03의 시험이 끊는 자리의 경계, 거는 범위, 권한 확인, 답의 형식을 재는지 | 티켓 03의 일지 | 시험 PostgreSQL과 Qdrant(`compose.test.yml`), `tools/mutate.py` | 티켓 03의 코드 |

이 폴더의 `backup_compare_mutations.toml`은 프로브가 아니라 티켓 07의 변이 표다. 백업 시험이 빠진 표를 정말 잡는지 `uv run python tools/mutate.py <표>`로 본다(테스트 PostgreSQL과 Qdrant가 필요하다).

## 값을 읽거나 다시 돌릴 때 알아 둘 것

- 명세가 근거로 드는 값은 모두 커밋한 출력에 있다. 짓는 동안 돌린 다른 실행은 남기지 않았다.
- `reindex-start`의 두 프로브에는 벡터 색인을 만드는 시간이 들어 있지 않다. 그 일은 qdrant-search의 티켓 19가 0.1.0 전에 없애기 때문이다. `leftover.py`는 작업자를 띄우지 않으므로, 작업자가 나란히 지우고 있는 실제 설치에서는 더 짧을 수 있다.
- 티켓 04의 값은 조각 100,000개에서 고치기 전 6.138초, 뒤 5.259초이고 두 번 모두 남은 조각이 없다. 한도에 닿지 않았으므로 그 차이는 한도의 효과가 아니다. 300,000개에서는 14.448초와 7.424초이고 뒤에는 조각 103,000개가 남았다. 명세의 35.666초는 개발 PC에서 벡터 색인을 지우기 전(PR 363 전)의 코드로 잰 것이라 이 값들과 바로 견주지 않는다.
- `early-cut`은 관리 포트(관리자 페이지의 중계를 거치는 길)를 재지 않았다. 서버 자리의 앱은 제품이 아니라 파일 받는 꼴만 같은 대역이다.
- `contract-sweep`은 두 커밋에서 돌려 출력을 견주는 도구다. 칸의 뜻이 맞는지는 사람이 읽는다.
- `image-id-by-store`의 셋째 엔진은 28에서 29로 실제로 올린 것이 아니라, 29를 새로 깔고 옛 저장소를 쓰라고 설정한 것이다(`--feature containerd-snapshotter=false`). 옮긴 이미지는 `alpine` 하나이고 이 제품의 이미지는 옮겨 보지 않았다.
- 앞의 두 프로브와 `early-cut`은 이름이 정해진 머리로 시작하는 컨테이너와 네트워크를, `image-id-by-store`는 그런 컨테이너와 볼륨을 만들고, 끝나면 그것만 지운다. 출력의 끝 줄이 남은 것이 없음을 적는다. `image-id-by-store`는 그때 받은 엔진 이미지 둘도 지운다.
