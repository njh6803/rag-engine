# standalone-bundle 프로브

backup-upgrade 명세를 쓰기 전(2026-12-07)에 사실 여섯 묶음을 재려고 돌린 프로브다. 배포 파일 묶음(`tools/release.py bundle`이 만드는 것)으로 띄운 단독 스택에서 아래를 실제로 돌려 본다.

1. 백업 파일을 둘 새 볼륨이 `/backups`에 처음 붙었을 때의 소유와 모드, 쓰기.
2. 백업 파일을 호스트로 꺼내는 길(`docker compose cp`).
3. 백업 파일을 호스트에서 넣는 길 넷.
4. 마이그레이션(`migrate`)이 실패하는 상태에서 도는 명령.
5. 제품의 실제 표로 뜨고(`pg_dump -Fc`) 되돌리기. 깨진 덤프와 다른 접속이 있을 때도 본다.
6. 서비스를 멈추고 볼륨을 통째로 복사해 되돌리기.

측정은 개발 PC의 Windows Docker Desktop에서 했고 리눅스 서버에서 한 것이 아니다. 서버 이미지는 저장소의 커밋 `344a0d7`에서 지은 실제 이미지(`deploy/images/docker-bake.hcl`의 `server` 대상)이고, 그 위에 `pg_dump`·`pg_restore`·`psql`을 옮기고 `/backups` 폴더를 만든 파생 이미지를 지어 썼다(같은 폴더의 `Dockerfile`). 제품의 이미지에는 아직 이 도구와 폴더가 없다. 띄운 서비스는 `postgres`, `migrate`, `server` 셋뿐이고, 프록시·임베딩 서버·관리자 페이지·작업자는 띄우지 않았다. 릴리스된 이미지를 레지스트리에서 받지 않았다.

| 프로브 | 무엇을 재는지 | 어디가 근거로 드는지 | 다시 돌 때 필요한 것 | 잰 버전 |
|---|---|---|---|---|
| `run.py`(컨테이너 안 도우미 `in_container.py`, 파생 이미지 `Dockerfile`, 볼륨을 얹는 `compose.backups.yaml`, 출력 `run_out.txt`) | 단독 스택에서 새 볼륨 `backups`의 소유·모드·쓰기(폴더를 만든 이미지와 만들지 않은 대조), `docker compose cp`로 꺼내고 넣기와 표준 입력으로 넣기, `migrate`가 실패할 때 `docker compose run --no-deps`로 도는 명령, 마이그레이션이 만든 표 21개에 행을 넣고 뜨고 되돌리는 왕복(같은 서버, 빈 새 서버), 깨진 덤프와 가드, 다른 세션이 잠금을 쥐고 있을 때의 대기와 `lock_timeout`, `postgres`와 `data` 볼륨을 tar로 떠서 되돌리기, `v0.1.0-rc.3`의 `compose.yaml`과 볼륨 이름 견주기 | 명세 `.scratch/backup-upgrade/spec.md`의 "따르는 것과 범위"(새 볼륨의 권한을 다시 묻지 않는다), "백업을 만드는 차례"(비밀번호를 환경 변수로 넘기는 꼴), "관리 명령"(`docker compose run --rm --no-deps`로 치는 꼴), "복원"(확인 6과 8, 앞의 다섯 문장, 가드, 잠금 기한), "이미지와 단독 compose"(옮기는 파일과 `/backups` 폴더), "설치 안내"(꺼내기, 넣기, 볼륨을 통째로 뜨기), "오류 코드와 로그"(도구가 낸 글에 행의 값이 든다). 이 프로브를 돌린 때 명세는 아직 없었다 | Docker Engine과 Docker Compose, 이 저장소의 `uv` 환경, 태그 `v0.1.0-rc.3`. 바깥 네트워크는 바탕 이미지와 Dockerfile 문법 이미지를 받을 때, 서버 이미지를 처음 지을 때 쓴다. 호스트 포트는 열지 않는다. 층이 캐시에 있으면 8분쯤 걸린다 | Docker 클라이언트와 엔진 29.9.2(출력 6행), Docker Compose v5.6.1(출력 9행), 커널 6.18.58.1-microsoft-standard-WSL2와 저장 드라이버 overlay2(출력 12행), 저장소 커밋 `344a0d7f…6895`(출력 18행), 데이터베이스 이미지 `pgvector/pgvector:0.8.7-pg18-trixie@sha256:5895949d…bcd2`(`Dockerfile` 9행. `compose.yaml`이 고정한 것과 같다는 것은 출력 83행), PostgreSQL 18.6(출력 680행), pgvector 0.8.7(출력 563행), psycopg 3.3.8(출력 406행) |

Docker Desktop의 판은 4.97.0(244584)이고 containerd는 v2.4.2, runc는 1.5.2다. 이 셋은 출력에 없고 `docker version`을 손으로 쳐서 봤다. 태그 `v0.1.0-rc.3`이 커밋 `22a7058`을 가리킨다는 것도 `git tag`를 손으로 쳐서 봤다. 표의 "8분쯤"은 출력의 시작 시각(3행의 15:56)과 출력 파일이 마지막으로 고쳐진 시각(16:03)을 손으로 견준 것이다.

## 다시 도는 법

```
uv run python .scratch/backup-upgrade/probes/standalone-bundle/run.py
```

저장소 루트에서 친다. 묶음을 푸는 작업 폴더를 정하려면 `--work <폴더>`를 준다(주지 않으면 시스템 임시 폴더 아래에 만든다). 만드는 Docker 프로젝트의 이름은 모두 `rag-bk-probe-<무작위 8자>`로 시작하고 이미지의 이름은 `rag-bk-probe/rag-engine-server:*`다. 끝나면 스크립트가 그 프로젝트들만 `down -v --remove-orphans`로 내리고 이미지와 작업 폴더를 지운다(`--keep`은 컨테이너와 볼륨과 작업 폴더를 남기고 `--keep-images`는 이미지를 남긴다. 모두 남기려면 둘을 함께 준다). 데이터베이스 비밀번호, 계정 비밀번호, 토큰은 실행마다 새로 지은 버릴 값이고 출력에서 `***`로 가리거나 찍지 않는다. 무엇을 어떤 차례로 찍는지는 `run.py`의 독스트링에 있다.

데이터베이스 이미지의 digest를 올린 뒤 다시 돌릴 때는 같은 폴더 `Dockerfile`의 `ARG POSTGRES_IMAGE`를 먼저 고친다. `run.py`가 그 줄이 `compose.yaml`의 줄과 같은지 찍는다(출력 83행).

## 판정할 실행

`run_out.txt`는 2026-12-07 15:56(출력 3행)에 돈 둘째 실행의 출력이고, 아래의 값은 모두 이 실행의 것이다. 이 실행은 끝까지 돌았고(출력 1767행) 컨테이너, 볼륨, 네트워크, 이미지를 하나도 남기지 않았다(출력 1760~1764행).

- 첫 실행(같은 날 15:41)도 끝까지 돌았다. 그 출력은 둘째 실행이 덮어써서 남지 않았다. 첫 실행이 찍은 종료 코드와 "같은가" 판정은 둘째 실행과 같았고, 무작위로 지은 값에서 오는 것(프로젝트 이름, sha256과 md5, 덤프와 tar 파일의 크기)과 걸린 시간만 달랐다. 이것은 첫 실행의 출력을 읽고 본 것이고 지금은 견줄 파일이 없다.
- 첫 실행 뒤에 스크립트를 네 군데 고쳤다. 잠금 대기 시간(`lock_timeout`)으로 실패한 복원 뒤의 상태를 찍게 했고, `pg_restore`를 고른 자리에서 죽이는 실패 주입 하나를 더했고(결과 5의 "가드"), 복원 SQL을 64KiB 덩이가 아니라 줄 단위로 넘기게 했고, 간추림에서 오류 글을 자르던 폭을 40자에서 80자로 넓혔다. 이미 재던 항목의 판정 기준은 바꾸지 않았다.
- 둘째 실행에서 서버 이미지를 짓는 데 7.6초가 걸렸다(출력 23행). 첫 실행이 지은 층을 빌드 캐시에서 다시 쓴 것으로 본다(어림. 캐시를 썼다는 글자는 출력에 없다). 이미지에 드는 경로에 커밋과 다른 파일은 없었다(출력 20행).

## 결론

- **새 볼륨은 이미지에 `/backups` 폴더를 사용자 번호 10001의 것으로 만들어 두어야 쓸 수 있다.** 만들어 두면 볼륨이 `10001:10001 755`로 붙고 쓰기가 된다. 만들지 않으면 `0:0 755`로 붙고 쓰기가 `Permission denied`로 막힌다. 볼륨을 처음 만드는 것이 `up`이든 `run --rm --no-deps`든 같다.
- **꺼내기는 `docker compose cp`로 된다.** 서버가 도는 동안과 멈춘 동안 모두 sha256이 같다.
- **넣기는 표준 입력으로 받아 쓰는 `docker compose run --rm --no-deps -T --entrypoint sh server -c 'set -C; cat > /backups/<이름>'`이 가장 조건이 적다.** 서버 컨테이너가 없어도 되고, 볼륨을 스스로 만들고, 파일이 10001의 것이 되고, 같은 이름이 있으면 실패하며 원래 파일을 그대로 둔다. `docker compose cp`는 서버 컨테이너가 있어야 하고, `-a` 없이 넣은 파일은 `0:0`의 것이 된다(`-a`를 주면 `10001:10001`의 것이 된다). 소유가 다른 사용자이고 모드가 600인 파일을 `-a` 없이 넣으면 10001이 읽지 못한다. 이 경우는 소유 1000, 모드 600으로 적은 tar 흐름을 `docker cp -`로 넣어 흉내 낸 것이다(결과 3).
- **`migrate`가 실패하는 상태에서도 `docker compose run --rm --no-deps -T server …`은 돈다.** `--no-deps`를 빼면 `migrate`를 거치다 실패한다. `--no-deps`는 멈춘 `postgres`를 띄우지 않는다. `run` 컨테이너의 환경 변수와 붙은 볼륨은 `server` 컨테이너와 같다.
- **제품의 표 21개로 뜨고 되돌리는 왕복이 된다.** 같은 서버와 빈 새 서버 모두에서 되돌린 뒤의 상태가 처음과 여덟 항목 모두 같고, 그 뒤 스택이 정상으로 뜨고 옛 토큰이 통한다.
- **끝이 잘린 덤프는 가드 없이 넣으면 반쯤 복원된 상태가 커밋된다.** `psql`은 종료 코드 0으로 끝나는데 색인 42개가 모두 없고 표 하나가 비어 있다. 가드를 붙이면 세 가지 실패 모두에서 `psql`이 종료 코드 3으로 끝나고 데이터베이스가 그대로다. `pg_restore --list`는 잘린 덤프를 잡지 못하고 `pg_restore -f /dev/null`은 잡는다.
- **다른 세션이 표를 읽는 트랜잭션을 연 채이면 복원의 `DROP SCHEMA`가 잠금을 기다린다.** `lock_timeout`을 주면 그 시간 뒤에 `canceling statement due to lock timeout`으로 끝나고 데이터베이스가 그대로다.
- **볼륨 통째 복사가 된다.** 서비스를 모두 멈추고 `postgres`와 `data` 볼륨을 tar로 떠서 비운 뒤 풀어 넣으면 소유, 모드, 파일 내용이 같고 스택이 다시 뜬다. `v0.1.0-rc.3`의 `compose.yaml`은 지금 커밋의 것과 글자까지 같다.

## 결과

아래의 "쟀다"는 모두 `run.py`가 낸 `run_out.txt`에 그 값이 글자로 있는 것이고, 괄호 안이 그 줄이다.

### 0. 이미지

데이터베이스 이미지에서 세 실행 파일의 `ldd`가 든 라이브러리 21개 가운데 서버 이미지에 없는 것은 10개이고, 그 목록이 `Dockerfile`이 옮기는 목록과 같다고 쟀다(출력 46~49행). 나머지 11개(21 − 10)는 서버 이미지에 있고 같은 파일이다(출력 25~45행). 옮긴 파일은 실행 파일 셋과 라이브러리 열을 더한 13개이고 모두 원본과 같으며 바이트 합은 4217768(4.02MiB)이다(출력 56~69행). `docker image inspect`의 `Size`로 견준 차이도 4217768바이트다(출력 71~74행. 서버 이미지 525866460바이트, 파생 이미지 530084228바이트).

서버 컨테이너 안(사용자 번호 10001, 루트에 쓰려 하면 `Read-only file system`. 출력 523~524행)에서 세 도구가 모두 `18.6 (Debian 18.6-1.pgdg13+2)`를 찍었고 `ldd`가 찾지 못한 라이브러리는 0개다(출력 527~529행). 옮길 라이브러리 10개의 이름(출력 47행)은 `pg-client-in-image` 프로브의 README가 적은 10개와 같다. 그 프로브의 12개에서 늘어난 것은 실행 파일 `psql` 하나(986656바이트. 출력 58행)다.

### 1. 새 볼륨의 권한

`compose.backups.yaml`이 이름 있는 볼륨 `backups`를 서버의 `/backups`에 붙인다. 서버 컨테이너는 사용자 번호 10001이고 루트 파일 시스템이 읽기 전용이다.

| 이미지 | 볼륨을 처음 만든 것 | `/backups`의 소유·모드 | 쓰기 | 출력 |
|---|---|---|---|---|
| `/backups`를 10001의 것으로 만든 이미지 | `up -d --wait server` | `10001:10001 755 directory` | `write=ok` | 107~108행 |
| 같은 이미지 | `run --rm --no-deps -T server …` | `10001:10001 755 directory` | `write=ok` | 117~118행 |
| `/backups`를 만들지 않은 대조 이미지 | `up -d --wait server` | `0:0 755 directory` | `write=fail touch: cannot touch '/backups/probe-write': Permission denied` | 154~155행 |
| 대조 이미지 | `run --rm --no-deps -T server …` | `0:0 755 directory` | 위와 같다 | 163~164행 |

`run`으로 처음 만든 볼륨에 쓴 파일은 같은 프로젝트에서 `run`을 한 번 더 쳤을 때 남아 있었다(출력 144행). `run --no-deps`는 서버 컨테이너가 없는 새 프로젝트에서 볼륨 셋과 네트워크를 스스로 만들었다(출력 122~137행).

덧붙여 잰 것이 하나 있다. 대조 이미지로 먼저 만들어 `0:0`이던 볼륨(쓰기가 막혀 비어 있다)에, 이미지만 `/backups`를 만든 것으로 바꿔 다시 띄우자 `10001:10001 755`가 되고 쓰기가 됐다(출력 193~198행). 파일이 든 볼륨에서도 그렇게 바뀌는지는 재지 않았다.

### 2. 꺼내기

서버 컨테이너가 `/backups`에 만든 1MiB 파일(소유 `10001:10001`, 모드 600. 출력 214행)을 `docker compose cp server:/backups/sample.bin <호스트 폴더>`로 꺼냈다.

- 서버가 도는 동안: 종료 코드 0이고(출력 217~220행) 호스트 파일의 sha256이 컨테이너 안 값과 같다(출력 221~222행).
- 서버가 멈춘 동안(`server|exited|exit=143`. 출력 229행): 종료 코드 0이고(출력 231~234행) sha256이 같다(출력 235~236행).

### 3. 넣기

**(가) `docker compose cp <파일> server:/backups/`(서버는 돌고 있다).** 종료 코드 0이고 넣은 파일은 `owner=0:0|mode=755`이며 10001이 읽는다(`read=ok`. 출력 243~250행). 호스트(Windows)가 보인 그 파일의 모드는 `0o666`이었다(출력 241행). 덧붙여 `cp -a`로 넣으면 `owner=10001:10001|mode=755`가 됐다(출력 251~258행).

**(나) 소유 1000, 모드 600인 머리를 가진 tar 흐름을 `docker cp - <컨테이너>:/backups/`로.** 리눅스 호스트에서 다른 사용자의 파일을 넣는 경우를 흉내 낸 것이다. 종료 코드 0이고 파일이 `owner=1000:1000|mode=600`으로 남아 10001이 읽지 못했다(`read=fail PermissionError: Permission denied`. 출력 260~264행). 덧붙여 `docker cp -a -`로 넣으면 `owner=10001:10001|mode=600`이 되어 읽혔고(출력 266~270행), 읽지 못한 파일은 `docker compose exec -T -u 0 server chown 10001:10001 <파일>` 뒤에 읽혔다(출력 273~276행).

**(다) 서버 컨테이너가 없는 새 프로젝트(`postgres`만 띄운 상태)에서 `docker compose cp`.** 되지 않는다. `no container found for service "server"`를 내고 종료 코드 1이다(출력 284~286행). 그때 볼륨은 `postgres` 하나뿐이었다(출력 288행). 덧붙여 `docker compose up --no-start --no-deps server`로 서버 컨테이너를 만들기만 하면(`server|created`. 출력 291~295행) 볼륨 셋이 생기고(출력 298~300행) `docker compose cp`가 종료 코드 0으로 됐다. 넣은 파일은 `owner=0:0|mode=755`이고 10001이 읽는다(출력 302~307행).

**(라) `docker compose run --rm --no-deps -T --entrypoint sh server -c 'set -C; cat > /backups/<이름>'`의 표준 입력으로.** 아무것도 띄우지 않은 새 프로젝트에서 쳤다. 볼륨이 없던 상태에서(출력 314~315행) 종료 코드 0으로 끝나며 볼륨 셋을 만들었고(출력 316~340행), 넣은 2000000바이트 파일은 `owner=10001:10001|mode=644`이고 sha256이 넣은 바이트와 같다(출력 343행, 347행). 같은 이름으로 한 번 더 넣자 `sh: 1: cannot create /backups/in-stdin.bin: File exists`를 내고 종료 코드 2로 끝났고(출력 349~355행), 원래 파일이 그대로였다(출력 357행, 361행).

### 4. `migrate`가 실패하는 상태

`alembic_version`을 `0006`에서 마이그레이션 폴더에 없는 `9999_probe`로 바꿨다(출력 366~371행). 스택을 띄우려 하자 `service "migrate" didn't complete successfully: exit 1`을 내고 종료 코드 1로 끝났고(출력 373~382행), `migrate`의 로그 끝은 `alembic.util.exc.CommandError: Can't locate revision identified by '9999_probe'`다(출력 391행).

- (가) `docker compose run --rm --no-deps -T server rag-engine --version`은 종료 코드 0으로 돌았다(출력 394~403행).
- (나) 같은 꼴로 데이터베이스에 닿는 파이썬도 돌았다. `psycopg=3.3.8 impl=binary libpq=180006`, `select_1=(1,)`를 찍었고(출력 405~410행), `alembic_version`을 읽어 `9999_probe`를 냈다(출력 411~415행).
- (다) `--no-deps` 없이 `docker compose run --rm -T server rag-engine --version`을 치면 `migrate`를 다시 돌리다 같은 오류로 종료 코드 1이다(출력 417~426행).
- (라) `run` 컨테이너와 `server` 컨테이너의 환경 변수 이름 14개가 같고 값이 다른 것이 0개다(출력 430~432행). 붙은 것 셋(`/sources` 읽기 전용, 볼륨 `backups`를 `/backups`에, 볼륨 `data`를 `/data`에)과 읽기 전용 루트, 사용자 `10001:10001`, tmpfs `/tmp`, 네트워크도 같다(출력 433~445행). 비밀번호는 찍지 않았다(출력 447행).
- (마) `postgres`를 멈춘 뒤 `run --rm --no-deps -T server rag-engine --version`은 종료 코드 0이고(출력 457~466행) `postgres`를 띄우지 않았다(`postgres|exited`. 출력 469행, 472행). 그 상태에서 데이터베이스에 닿으려 하면 `psycopg.OperationalError: failed to resolve host 'postgres': [Errno -2] Name or service not known`으로 종료 코드 1이다(출력 473~488행). `--no-deps` 없이 치면 `postgres`를 띄운 뒤 `migrate`에서 종료 코드 1이다(출력 490~503행).

끝나고 `alembic_version`을 `0006`으로 되돌려 스택이 다시 떴다(출력 509~517행).

### 5. 제품의 실제 표로 뜨고 되돌리기

**행 넣기.** `rag-engine migrate`가 만든 표는 `alembic_version`까지 21개다(출력 565~585행). 관리 명령 둘(`create-system-admin`, `bootstrap-token`. 출력 539~546행)과 SQL(출력 557~559행)로 행을 넣었고, 행을 넣지 못한 표는 없다(`표 21개 가운데 행이 없는 표 0개: 없음`. 출력 664행). 표마다의 행 수는 출력 634~654행에 있다. 이 상태가 견줄 바탕 S0이고 여덟 항목이다. 확장, 표, 시퀀스, 색인 42개의 정의와 상태, `public` 스키마의 주인·권한·설명, 표마다의 행 수와 내용의 md5, `\dn+ public`의 출력, `pg_dump --schema-only`의 글이다(출력 561~663행).

**뜨기.** 서버가 도는 동안 서버 컨테이너에서 `pg_dump -Fc -h postgres -p 5432 -U rag -d rag -f /backups/rag-probe.dump`를 쳤다(출력 667행). 종료 코드 0이고 표준 오류가 0줄이며(출력 669~670행) 파일은 120712바이트, 소유 `10001:10001`, 모드 644다(출력 672행). 목차는 115개이고 확장 `vector`가 들어 있다(출력 677~684행).

**복원이 하는 일.** `in_container.py`의 `restore`가 한다. `pg_restore -f - <덤프>`가 낸 SQL 앞에 다섯 문장을 붙여 `psql -X -q --single-transaction -v ON_ERROR_STOP=1`의 표준 입력에 넣는다(출력 821~827행).

```
DROP SCHEMA public CASCADE;
CREATE SCHEMA public;
ALTER SCHEMA public OWNER TO pg_database_owner;
GRANT USAGE ON SCHEMA public TO PUBLIC;
COMMENT ON SCHEMA public IS 'standard public schema';
```

`DROP SCHEMA public CASCADE`는 확장 `vector`도 지운다고 쟀다(`after_drop vector_extensions=0`. 출력 788~790행). 덤프의 SQL에 `CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public;`이 있어 다시 만들어진다(출력 831행). 접속 역할 `rag`는 슈퍼유저이고 `vector`는 슈퍼유저만 만들 수 있는 확장이다(`role=rag rolsuper=true`, `extension=vector version=0.8.7 trusted=false superuser=true`. 출력 791~793행).

**복원 A(같은 서버).** 덤프 뒤에 표 하나를 더하고 행을 바꾸고 계정 하나를 지워 S0과 다섯 항목이 다르게 만든 뒤(출력 688~699행, 764행) 서버를 멈추고 되돌렸다. `pg_restore_exit=0`, `psql_exit=0`이고(출력 833~835행) 걸린 시간은 0.21초이며(출력 860행) 되돌린 뒤의 여덟 항목이 모두 S0과 같다(출력 865~873행). `pg-client-in-image` 프로브에서 달랐던 `public` 스키마의 주인·권한·설명도 같다(출력 869행, 871행). 그 뒤 스택이 다시 떴고(출력 1520~1525행) 서버가 뜬 뒤에도 여덟 항목이 S0과 같으며(출력 1528~1536행) 덤프 전에 받은 토큰으로 관리 API가 `status 200`을 냈다(출력 1537~1539행).

**복원 B(빈 새 서버).** 같은 묶음 폴더와 같은 `.env`에 다른 프로젝트 이름을 주어 `postgres`만 새 볼륨으로 띄우고(출력 1393~1394행), 호스트로 꺼낸 덤프를 결과 3 (라)의 길로 넣었다(출력 1395~1413행). `migrate`를 돌리지 않은 빈 데이터베이스였다(표와 색인이 없고 확장은 `plpgsql`뿐이다. 출력 1418~1429행). 되돌리자 `pg_restore_exit=0`, `psql_exit=0`이고(출력 1452~1454행) 여덟 항목이 모두 S0과 같다(출력 1460~1468행). 이어서 `docker compose up -d --wait --wait-timeout 300 server`가 종료 코드 0으로 끝났다(출력 1470~1490행). `migrate`는 종료 코드 0으로 끝났고 서버는 `healthy`다(출력 1492~1494행). `migrate`와 서버가 뜬 뒤에도 여덟 항목이 S0과 같다(출력 1499~1507행). 옛 서버에서 받은 토큰으로 새 서버의 관리 API가 `status 200`을 냈고(출력 1509~1511행), `rag-engine bootstrap-token`은 "살아 있는 admin 토큰이 이미 있어 발급하지 않았다"를 내고 종료 코드 1로 끝났다(출력 1513~1516행).

**깨진 덤프.** 덤프의 끝 40바이트를 뗀 사본을 만들었다(출력 876행).

- `pg_restore --list`는 종료 코드 0이고 목차 111개를 그대로 읽었다(출력 881~883행). 잘린 것을 잡지 못한다.
- `pg_restore -f /dev/null`은 `pg_restore: error: could not read from input file: end of file`을 내고 종료 코드 1이다(출력 895~896행).

**가드.** 가드는 `pg_restore`가 0이 아닌 코드로 끝났을 때 SQL 흐름 끝에 아래 세 줄을 붙이는 장치다(`in_container.py`의 `GUARD_SQL`. 첫 줄은 빈 줄이다). 흐름이 `COPY`의 데이터 한가운데서 끊겼으면 `\.`이 `COPY`를 닫고 뒤의 문장이 일부러 실패한다. `COPY` 밖에서 끊겼으면 `\.` 자체가 `psql`의 오류다.

```

\.
DO $$ BEGIN RAISE EXCEPTION 'probe guard: pg_restore exited nonzero'; END $$;
```

| 실패 주입 | `pg_restore` | 가드 | `psql` | `psql`이 낸 오류 | 뒤의 상태 | 출력 |
|---|---|---|---|---|---|---|
| 뗀 덤프, 가드 있음 | 1 | 붙음 | 3 | `ERROR:  invalid input syntax for type uuid: ""` / `CONTEXT:  COPY tokens, line 1, column id: ""` | S0과 다른 항목 0개 | 920~923행, 947~948행, 963행 |
| 덤프가 아닌 글 파일, 가드 있음 | 1 | 붙음 | 3 | `invalid command \.` | 0개 | 976~979행, 1003행, 1018행 |
| 온전한 덤프를 푸는 `pg_restore`를 `alembic_version`의 `COPY` 머리 바로 뒤에서 죽임(SIGKILL), 가드 있음 | -9 | 붙음 | 3 | `ERROR:  probe guard: pg_restore exited nonzero` | 0개 | 1034~1037행, 1061~1062행, 1077행 |
| 뗀 덤프, 가드 없음 | 1 | 없음 | **0** | 없음 | **4개가 다르다** | 1092~1095행, 1225행 |

가드가 붙은 세 경우는 모두 트랜잭션이 되돌려져 데이터베이스가 그대로다. 멈춘 까닭은 끊긴 자리에 따라 다르다. 첫째는 가드의 빈 줄이 `tokens` 표의 데이터 한 줄로 읽혀 `COPY`가 실패한 것으로 본다(출력 948행의 `COPY tokens, line 1, column id: ""`를 그렇게 풀이했다. 가드 없이 같은 덤프를 넣으면 `tokens`가 0행이 된다는 출력 1180~1181행과도 맞는다). 둘째는 `COPY` 밖이라 `\.`이 오류였고, 셋째에서 가드의 `RAISE` 문까지 닿았다. 셋째는 고른 자리에서 끊기게 하려고 프로브가 `pg_restore`를 죽인 것이지 `pg_restore`가 스스로 실패한 것이 아니다.

가드 없이 뗀 덤프를 넣으면 `psql`이 종료 코드 0으로 끝나고 반쯤 복원된 상태가 커밋된다. 색인 42개가 모두 없고(출력 1133~1136행의 `@@ -1,42 +0,0 @@`), `tokens` 표가 2행에서 0행이 됐고(출력 1180~1181행), 시퀀스 값이 놓이지 않았다(출력 1131~1132행). `pg_restore`의 종료 코드를 나중에 보는 것으로는 이미 커밋된 것을 되돌리지 못한다. 온전한 덤프로 다시 복원하자 S0으로 돌아왔다(출력 1240~1242행, 1279행).

**다른 접속.** `pg_stat_activity`에서 자기 세션을 뺀 같은 데이터베이스의 접속을 셌다.

| 때 | 값 | 출력 |
|---|---|---|
| 서버가 막 뜬 뒤 | `other_connections=1 application_names=[(empty)] states=[idle]` | 536행 |
| 서버가 관리 API 요청 하나를 받은 뒤 | `other_connections=1 application_names=[(empty)] states=[idle]` | 554행 |
| 서버를 멈춘 뒤 | `other_connections=0 application_names=[] states=[]` | 769행 |

서버의 접속은 `application_name`이 비어 있다. 작업자는 띄우지 않아 작업자의 접속은 재지 않았다.

**잠금.** 서버를 멈춘 상태에서, 다른 세션(`application_name`은 `probe-holder`)이 `BEGIN; SELECT count(*) FROM documents; SELECT pg_sleep(60); COMMIT;`으로 표를 읽는 트랜잭션을 60초 동안 열어 두게 했다(출력 1281~1285행).

- `SET lock_timeout = '2s';`를 맨 앞에 붙여 복원하면 2.02초 뒤 `ERROR:  canceling statement due to lock timeout`을 내고 `psql_exit=3`으로 끝났다(출력 1291행, 1306~1308행). 그 뒤의 상태는 S0과 다른 항목이 0개다(출력 1314~1322행).
- `lock_timeout` 없이 복원하면 기다린다. 기다리는 동안 `pg_stat_activity`에 `psql|active|Lock|relation|DROP SCHEMA public CASCADE;`가 보였고(출력 1327행) 받지 못한 잠금은 `relation|AccessExclusiveLock|granted=false|documents`다(출력 1329행). 복원은 45.73초 뒤에 `psql_exit=0`으로 끝났다(출력 1346행, 1370행). 트랜잭션을 열어 둔 세션의 명령은 61.4초 걸렸다(출력 1377행). 그 트랜잭션이 끝난 때에 잠금이 풀렸다는 것은 두 시간을 맞춰 본 어림이고 출력에 글자로 있지 않다. 그 뒤의 상태는 S0과 같다(출력 1379~1387행).

### 6. 볼륨 통째 복사

서버 컨테이너에서 `data` 볼륨에 256KiB 파일을 하나 쓰고(출력 1545~1548행), 서비스를 모두 멈춘 뒤(출력 1657~1662행) 아래 꼴의 명령으로 떴다. `<데이터베이스 이미지>`는 `compose.yaml`이 고정한 `pgvector/pgvector:0.8.7-pg18-trixie@<digest>`이고(출력 1543행), 실제로 돈 명령은 출력 1677행과 1687행이다.

```
docker run --rm -v <프로젝트>_postgres:/from:ro -v <호스트 폴더>:/to --entrypoint tar <데이터베이스 이미지> czf /to/postgres.tar.gz -C /from .
docker run --rm -v <프로젝트>_data:/from:ro -v <호스트 폴더>:/to --entrypoint tar <데이터베이스 이미지> czf /to/data.tar.gz -C /from .
```

둘 다 종료 코드 0이고 호스트에 `postgres.tar.gz` 10895267바이트와 `data.tar.gz` 262447바이트가 생겼다(출력 1678~1679행, 1688~1689행). 되돌릴 때는 볼륨을 지우지 않고 속을 비운 뒤(`find /to -mindepth 1 -delete`. 남은 것 0개. 출력 1691~1692행, 1704~1705행) 아래 꼴로 풀어 넣었다(출력 1694~1695행, 1707~1708행. 둘 다 종료 코드 0).

```
docker run --rm -v <프로젝트>_postgres:/to -v <호스트 폴더>:/from:ro --entrypoint tar <데이터베이스 이미지> xzf /from/postgres.tar.gz -C /to
docker run --rm -v <프로젝트>_data:/to -v <호스트 폴더>:/from:ro --entrypoint tar <데이터베이스 이미지> xzf /from/data.tar.gz -C /to
```

볼륨의 모양을 뜨기 전과 풀어 넣은 뒤에 견주었다. 볼륨 루트의 소유와 모드, 항목 수, 모든 항목의 소유·모드·종류·경로를 모은 sha256, 모든 파일 내용의 sha256이다. `postgres` 볼륨은 `root=999:999 1777`, 항목 1417개이고 넷이 모두 같다(출력 1672~1675행과 1697~1700행, 1702행). `data` 볼륨은 `root=10001:10001 755`, 항목 3개이고 넷이 모두 같다(출력 1682~1685행과 1710~1713행, 1715행).

스택을 다시 띄우자 종료 코드 0이고 서버가 `healthy`다(출력 1717~1722행). 데이터베이스의 여덟 항목이 뜨기 전의 상태 S6과 모두 같고(출력 1725~1733행) `data` 볼륨의 파일도 sha256이 같다(출력 1735행, 1737행).

**`v0.1.0-rc.3`의 `compose.yaml`.** `git diff --quiet v0.1.0-rc.3 HEAD -- deploy/standalone/compose.yaml`이 종료 코드 0이다. 두 파일이 글자까지 같다(출력 1739~1740행). 볼륨 이름과 붙는 자리는 둘 다 아래와 같다(출력 1741~1743행).

| 서비스 | 볼륨 | 붙는 자리 |
|---|---|---|
| `postgres` | `postgres` | `/var/lib/postgresql` |
| `server`, `worker` | `data` | `/data` |

그 릴리스의 이미지를 받아 띄우지는 않았다. 견준 것은 `compose.yaml`의 글이다.

## 과제와 다르게 한 것

- 복원 B 뒤에 스택을 띄울 때 `docker compose up -d --wait`가 아니라 `docker compose up -d --wait --wait-timeout 300 server`를 쳤다. `postgres`, `migrate`, `server`만 뜬다. 프록시, 임베딩 서버(모델을 받아야 한다), 관리자 페이지, 작업자가 함께 뜨는지는 보지 않았다.
- 볼륨을 되돌릴 때 볼륨을 지우고 새로 만들지 않고 속만 비웠다.
- 과제에 없던 것을 덧붙여 쟀다. 결과 1의 "이미지를 바꿔 다시 띄운다", 결과 3의 `cp -a`와 `chown`과 `up --no-start --no-deps server`, 결과 4 (마)의 두 변형, 결과 5의 덤프가 아닌 파일과 `pg_restore`를 죽이는 실패 주입, `lock_timeout`으로 끝난 뒤의 상태, 복원 뒤 옛 토큰과 `bootstrap-token`이다.

## 알아 둘 것

- 결과 3에서 `-a`를 주면 넣은 파일의 소유가 컨테이너의 사용자(10001)가 됐다. 옵션의 이름(archive)에서 떠올리는 "원본의 소유를 그대로 옮긴다"와는 반대다. tar 흐름의 머리가 적은 1000을 그대로 남긴 쪽은 `-a`가 없는 쪽이었다. 왜 그런지와 Docker의 다른 판에서도 같은지는 확인하지 않았다.
- 결과 5의 걸린 시간(뜨기 0.14초, 복원 0.2초 안팎)과 덤프의 크기(120712바이트)는 표마다 행이 열두 줄 이하인 데이터의 것이다. 실제 크기의 데이터에서 걸리는 시간은 이 출력으로 말할 수 없다.
- 결과 5의 복원은 모두 서버를 멈춘 상태에서 했다. 서버가 도는 동안 복원하면 어떻게 되는지는 재지 않았다. 서버의 접속이 막 뜬 뒤와 요청 하나를 받은 뒤에 `idle`이었다는 것만 쟀다(출력 536행, 554행).
- 복원 B의 "새 서버"는 같은 PC에서 프로젝트 이름만 바꿔 띄운 것이고 `.env`(데이터베이스 비밀번호)가 같다.

## 재지 않은 것

- 리눅스 서버에서 돌린 것이 아니다(Windows Docker Desktop). 리눅스 호스트의 파일을 `docker compose cp`로 넣을 때 호스트 파일의 소유와 모드가 어떻게 넘어가는지는 재지 않았다. Windows에서는 호스트 파일이 `0o666`으로 보였고 컨테이너에는 `0:0`, 모드 755로 들어갔다. 결과 3 (나)의 tar 흐름은 그 경우를 흉내 낸 것이지 리눅스에서 잰 것이 아니다. 볼륨을 뜬 tar 파일이 리눅스 호스트에서 누구의 것이 되는지도 재지 않았다.
- 작업자, 프록시, 임베딩 서버, 관리자 페이지를 띄우지 않았다. 작업자 이미지(`rag-engine-worker`)에 도구와 `/backups`를 넣어 본 것이 아니고, 작업자가 데이터베이스에 여는 접속의 수와 `application_name`도 재지 않았다.
- 파일이 이미 든 볼륨의 소유가 이미지를 바꿨을 때 바뀌는지는 재지 않았다(결과 1의 덧붙임은 빈 볼륨이다).
- 덤프가 끊기는 자리는 둘만 봤다(끝 40바이트를 뗀 것, `alembic_version`의 `COPY` 머리 뒤). 다른 자리에서 끊긴 덤프는 재지 않았다.
- 슈퍼유저가 아닌 역할로 복원하는 경우는 재지 않았다. 역할 `rag`가 슈퍼유저다.
- 새로 만든 빈 볼륨에 tar를 풀어 넣는 경우(볼륨 루트의 소유가 tar에서 오는지)는 재지 않았다. 이미 있던 볼륨의 속을 비우고 풀었다.
- `v0.1.0-rc.3`의 이미지로 만든 볼륨을 지금 커밋의 이미지가 읽는지(실제 업그레이드)는 재지 않았다.
- 루트 없는 Docker, 사용자 이름공간 다시 매기기(userns-remap), SELinux가 켜진 호스트, amd64가 아닌 아키텍처는 재지 않았다.
