# 01: 묶음 볼륨과 새 설정 둘

**What to build:** 운영자가 이 티켓이 든 배포 파일 묶음으로 단독 compose(이 서버만 설치할 때 쓰는 Docker Compose 구성)를 올리면, 진단 묶음(설치의 상태를 비밀 없이 모은 JSON 파일)을 둘 새 Docker 볼륨 `diag`가 생기고 서버 컨테이너의 `/diag`에 붙는다. 서버 이미지는 그 폴더를 서버 프로세스의 사용자(번호 10001)의 것으로 만들어 두어, 새 볼륨에 서버가 쓸 수 있다. 서버 컨테이너는 새 설정 둘을 받는다. 묶음 폴더의 경로 `RAG_DIAG_DIR`(`/diag`)과, 서버에서 관리자 페이지 컨테이너에 닿는 주소 `RAG_ADMIN_PAGE_URL`(`http://admin:3000`)이다. 둘 다 값이 없어도 서버가 뜨는 선택 설정이라, 이 티켓만으로는 화면이나 명령에서 달라지는 것이 없다. 볼륨이 하나 늘었으므로 업그레이드하는 운영자가 `compose.yaml`을 새것으로 바꿔야 한다는 것을 업그레이드 원고에 적는다(스토리 46, 47, 48의 바탕).

**Blocked by:** 없음(바로 시작할 수 있다)

**Status:** done

- [x] 설정 둘을 더한다(명세 "설정"). `RAG_DIAG_DIR`은 묶음 폴더의 경로이고 `RAG_ADMIN_PAGE_URL`은 관리자 페이지 컨테이너 점검이 닿아 볼 주소다. 둘 다 기본값이 없는 선택 설정이고, 없어도 서버와 작업자와 준비 명령(`rag-engine migrate`)이 뜬다. 서버는 뜰 때 묶음 폴더를 보지 않는다(명세 "묶음 폴더가 없거나 쓸 수 없을 때"). 폴더를 보는 일은 04가 짓는다. 설정 시험은 선례 `tests/adapters/test_settings.py`를 따라 값이 없을 때 기동이 거부되지 않는 것을 본다.
- [x] 단독 compose에 볼륨 `diag`를 더하고 서버 서비스의 `/diag`에만 붙인다. 작업자, 준비 명령, 관리자 페이지, 프록시에는 붙이지 않는다(명세 "이미지와 단독 compose"). 볼륨 절에 "진단 묶음을 두는 볼륨. 지워도 설치는 돌지만 만든 묶음을 모두 잃는다."는 주석을 단다.
- [x] 단독 compose가 두 값(`RAG_DIAG_DIR: /diag`, `RAG_ADMIN_PAGE_URL: http://admin:3000`)을 서버 서비스에만 준다. 두 값은 compose가 정하고 `.env`의 값을 덮어쓴다. 지금 compose가 정하는 다섯 값과 같은 방식이다(명세 "설정"). `docker compose run … server rag-engine diag create`는 서버 서비스의 정의로 뜨므로 같은 값을 받는다. 운영자가 `.env`에 적는 값은 늘지 않는다.
- [x] 서버 이미지가 `/diag` 폴더를 사용자 번호 10001의 것으로 만들어 둔다. 파일 저장소와 백업 폴더를 만드는 자리에서 함께 만든다. 만들어 두지 않으면 새 볼륨이 root의 것(`0:0 755`)으로 붙어 서버가 쓰지 못한다(명세 "이미지와 단독 compose". `/backups`로 잰 backup-upgrade 프로브 `standalone-bundle`의 값으로 미룬 것이라 `/diag` 자체는 이 티켓이 처음 본다). 관리자 페이지 이미지와 프록시 설정은 바꾸지 않는다.
- [x] 정합 시험(명세 "정합 시험") 가운데 compose와 이미지에 관한 줄을 더한다. compose의 서버 서비스에 묶음 볼륨이 `/diag`로 붙고 `RAG_DIAG_DIR`이 같은 경로인지, 이미지를 짓는 파일이 그 폴더를 만드는지, 묶음 볼륨이 백업 볼륨(`backups`)과 데이터 볼륨(`data`)과 다른 볼륨인지 본다(스토리 47, 48). 복원 뒤의 묶음 목록을 따로 시험하지는 않는다. 볼륨이 다르다는 것이 그 전제다(명세 "정합 시험"). 선례는 `tests/tools/test_deploy_guide.py`와 `tests/tools/test_standalone_env.py`다. 설치 안내와 화면의 명령을 맞대는 줄은 15가 더한다.
- [x] 업그레이드 원고 `docs/release-notes/upgrade/<이름>.md`를 싣는다(명세 "릴리스와 규약 문서"). 원고는 `compose.yaml`을 새 배포 파일 묶음의 것으로 바꿔야 한다는 것(볼륨 `diag`가 늘었다)만 적는다. 바꾸지 않은 설치에서 `diag` 명령과 시스템 화면이 무엇을 보이는지는 그것을 짓는 04와 13이 원고에 더한다. 처음부터 적으면 원고가 dev에 아직 없는 명령과 화면을 가리킨다. 백업 볼륨을 더한 원고가 선례다(`docs/release-notes/upgrade/backup-volume-and-schedule-table.md`). 쓰는 법은 `docs/constitution/operations.md`의 "릴리스 노트 원고"다.
- [x] 이 티켓의 PR 제목에는 느낌표를 붙인다. 마이그레이션은 없지만 `compose.yaml`이 바뀐다(명세 "릴리스와 규약 문서", `docs/constitution/operations.md`).
- [x] 단독 compose 시험은 dev로 가는 PR에서 돌지 않아 볼륨이나 이미지의 폴더를 빠뜨려도 초록이다. 그래서 이 티켓이 단독 compose 시험을 손으로 돌리고, 지은 서버 이미지에서 새 볼륨을 `/diag`에 붙여 사용자 번호 10001로 파일이 만들어지는지 본다. 친 명령과 결과를 이 티켓의 `## Comments`에 적는다.
- [x] 검사 넷(테스트, 린트·서식, 타입 검사, 경계)이 초록이다. 원칙 II는 `tools/check_type_escapes.py`가 판정한다.

## Comments

### 손으로 친 검증 (2026-12-14~15, 구현 세션)

단독 compose 시험은 dev로 가는 PR에서 돌지 않으므로 손으로 돌렸다. 시험 PostgreSQL은 검사 러너가 띄우고, 단독 compose 시험은 `RAG_STANDALONE_MODELS`에 bge-m3 하나만 든 폴더를 가리켜 돌렸다.

**1. 설정과 정합 시험.** `uv run pytest tests/adapters/test_settings.py tests/tools/test_deploy_guide.py -q` 에서 100개가 통과했다(셀프 리뷰 반영 뒤에도 같다. 변이는 시험 하나가 돌며 세므로 개수가 늘지 않는다). 새 시험은 구현 전에 빨강을 먼저 봤고(필드와 compose 줄이 없어서 빨갰다), 정합 시험의 변이 12개는 한 칸씩 어긋내어 모두 빨강이 나왔다. 설정 시험의 "비워 주면 없는 것" 줄은 필드가 없어 속성 오류로 빨갰을 뿐이라, 지키는 코드에 변이를 넣어 따로 빨강을 봤다(`.scratch/diag-bundle/probes/diag_volume_mutations.toml`). `PYTHONUTF8=1 uv run python tools/mutate.py .scratch/diag-bundle/probes/diag_volume_mutations.toml` 결과는 기준선 초록(86 passed)에 변이 3개가 모두 기대한 빨강이었다.

| 변이 | 빨간 시험 |
|---|---|
| 묶음 폴더의 빈 값 검사에서 `diag_dir`을 뺀다 | `test_진단_묶음_설정은_비워_주어도_없는_것으로_읽고_시작한다[묶음 폴더]`(출력에 `Path('.')`) |
| 같은 검사에서 `admin_page_url`을 뺀다 | 같은 시험의 `[관리자 페이지 주소]`(`assert '' is None`) |
| `diag_dir`에 기본값 `Path("/diag")`를 준다 | `test_필수_넷만_주면_나머지는_명세의_기본값이다` |

**2. 이미지의 `/diag`(손으로 봤다).** 지은 이미지 `rag-engine-test/rag-engine-server:0.1.0-rc.1`과 `rag-engine-test/rag-engine-worker:0.1.0-rc.1`에서 아래 명령을 쳤다(Git Bash는 `/data` 같은 인자를 윈도 경로로 바꾸므로 `sh -c` 안에 넣었다). 두 이미지의 출력이 같다. 작업자 서비스에는 볼륨을 붙이지 않지만 두 이미지가 같은 `runtime` 단계를 쓴다.

```
docker run --rm --entrypoint sh <이미지> -c 'stat -c "%n %u:%g %a" /data /backups /diag'
/data 10001:10001 755
/backups 10001:10001 755
/diag 10001:10001 755
```

새 이름 있는 볼륨을 `/diag`에 붙여 사용자 번호 10001로 파일을 만들어 보았다. 만들어졌고 소유자도 10001이다.

```
docker volume create diag-probe-01
docker run --rm --user 10001:10001 -v diag-probe-01:/diag --entrypoint sh <서버 이미지> -c 'touch /diag/probe; echo "touch exit=$?"; stat -c "%n %u:%g" /diag/probe'
touch exit=0
/diag/probe 10001:10001
```

대조로, 이미지에 없는 경로(`/diag2`)에 새 볼륨을 붙이면 `0:0 755`라서 쓰기가 막혔다. 이미지가 폴더를 만들어 두어야 하는 까닭을 그대로 보인다. 시험에 쓴 볼륨은 지웠다.

```
docker run --rm --user 10001:10001 -v diag-ctrl-01:/diag2 --entrypoint sh <서버 이미지> -c 'stat -c "%n %u:%g %a" /diag2; touch /diag2/probe; echo "touch exit=$?"'
/diag2 0:0 755
touch: cannot touch '/diag2/probe': Permission denied
touch exit=1
```

**3. 합쳐진 compose 설정.** `docker compose config --format json`으로 서비스마다 본 결과, `diag:/diag` 마운트와 두 설정(`RAG_DIAG_DIR=/diag`, `RAG_ADMIN_PAGE_URL=http://admin:3000`)은 서버 서비스에만 있다. 작업자는 `data`와 `backups`만 붙고, 준비 명령과 관리자 페이지, 프록시, 임베딩에는 `diag`가 없다. 최상위 볼륨은 `backups`, `data`, `diag`, `postgres`다.

**4. 단독 compose 시험(`uv run pytest tests/tools/test_deploy_guide.py tests/standalone -q -n0`).** 이 브랜치에서는 한 번에 모두 초록으로 돈 적이 없다. 이 브랜치의 전체 실행 세 번, 가려 돌린 한 번, 혼자 돌린 한 번과 기준선의 가려 돌린 두 번을 그대로 적는다. 가려 돌린 것은 세 시험(503, 죽인 뒤 복구, 옛 주소)만 고른 것이다.

| 회차 | 빨간 시험 | 비고 |
|---|---|---|
| 1 | 복원 순위의 동점 순서(같은 글의 조각 둘이 인덱스 2에서 뒤바뀜), 서버 죽인 뒤 복구(26.3초), 옛 주소 시험(None) | |
| 2 | TLS 핸드셰이크 시간 초과(MCP 검색, 503), 서버 죽인 뒤 복구, 브라우저 장면 | |
| 3 | 503 시험(TLS 시간 초과), 서버 죽인 뒤 복구(24.7초) | |
| 기준선 1 | 없음 | 세 시험을 `origin/dev`(`08591a0`, 이 변경 없음)에서 가려 돌렸더니 통과했다(22분 27초) |
| 이 브랜치 | 서버 죽인 뒤 복구(None) | 같은 세 시험을 가려 돌렸다(15분 1초) |
| 이 브랜치, 죽인 뒤 복구만 | 없음 | 혼자 돌려 통과했다(568초) |
| 기준선 2 | 서버 죽인 뒤 복구(19.0초, 상한 15초) | 같은 세 시험을 `origin/dev`에서 다시 가려 돌렸다(16분 30초). 503과 옛 주소 시험은 통과했다 |

복구가 느려졌다는 증거는 보지 못했다(어림). 새 스택에서 서버를 죽인 뒤 `/health`가 200이 되기까지의 초를 일회용 스크립트로 스택마다 여덟 번씩 돌려 보았다(손으로 돌렸고 저장소에 싣지 않았다). 이 브랜치는 9.9, 9.4, 9.3, 6.2, 6.2, 5.8, 5.6, 6.6초로 5.6~9.9초였고, 기준선은 10.9, 7.9, 7.7, 7.7, 9.1, 8.0, 9.8, 9.3초로 7.7~10.9초였다. 다만 위 표에서 빨갰던 회차의 24.7초와 26.3초는 이 값과 다른 스택에서 나온 것이라 서로 견줄 수 없다. 읽는 법을 바로잡는다. 죽인 뒤 복구 시험은 이 브랜치에서 다른 시험과 함께 돈 네 번(전체 세 번, 가려 한 번)에서 모두 빨갰고 혼자 돌린 한 번만 통과했다. 이 변경이 없는 `origin/dev`에서도 가려 돌린 두 번 가운데 한 번 빨갰다(19.0초). 그래서 이 시험이 다른 시험과 함께 돌 때 15초 상한을 넘기는 일은 이 변경 없이도 난다. 둘을 가르는 횟수가 적으므로 이 변경이 빈도를 바꾸지 않았다고는 말하지 못한다. 앞 단락의 5.6~9.9초와 7.7~10.9초는 새 스택에서 단독으로 돌린 값이라, 함께 돌 때의 24.7초, 26.3초, 19.0초와는 조건이 다르다. 다른 세션이 PC를 함께 쓰는 때와 겹쳤지만 그것이 원인이라는 것은 증명하지 못했다. 나머지 시험(503, 옛 주소, 복원 순위의 동점 순서, 브라우저 장면, TLS 시간 초과)은 실행마다 달랐고 각각 이 브랜치에서 적어도 한 번은 통과했다. 이 티켓의 변경은 볼륨 하나, 환경 값 둘, 이미지의 폴더 하나뿐이라 복구 시간에 닿을 길이 보이지 않는다. 같은 시험이 단독 compose 잡에서 다시 흔들리면 그때 진단한다.

**5. 릴리스 노트 시험.** `uv run pytest tests/tools/test_check_notes.py tests/tools/test_release.py -q -n0`에서 276개가 통과했다(401초). 업그레이드 원고는 `#` 제목이 없고 비어 있지 않다.

**6. 재지 않은 것.** 업그레이드 원고가 `compose.yaml`을 바꾸지 않고 이미지 번호만 올려도 서버와 작업자가 전과 같이 뜬다고 쓴 것은 옛 `compose.yaml`로 새 이미지를 띄워 본 것이 아니다. 근거는 두 가지 읽기다. 설정 시험(`tests/adapters/test_settings.py`)이 `RAG_DIAG_DIR`과 `RAG_ADMIN_PAGE_URL` 없이 `Settings`를 만들어 기본값 None을 확인하고, 두 값을 쓰는 코드는 아직 어디에도 없다(`src/`를 `diag_dir`, `admin_page_url`로 찾으면 `settings.py`뿐이다).
