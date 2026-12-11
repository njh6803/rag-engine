# pg-client-in-image 프로브

backup-upgrade 설계 인터뷰(2026-12-05)가 ADR에 적기 전에 사실 하나를 재려고 돌린 프로브다. 서버·작업자 이미지(`deploy/images/Dockerfile`의 `runtime` 단계)에 PostgreSQL 18의 `pg_dump`와 `pg_restore`를 넣는 방법 둘 가운데 어느 것이 되는지를 본다.

- 방법 가: 데이터베이스 이미지에서 실행 파일과 필요한 라이브러리를 `COPY --from=`으로 옮겨 온다.
- 방법 나: 바탕 이미지의 Debian 저장소에서 `apt-get install postgresql-client`로 깐다. PGDG 저장소를 더하는 길은 재지 않았다.

측정은 개발 PC의 Windows Docker Desktop에서 했고 리눅스 서버에서 한 것이 아니다. 실제 서버·작업자 이미지가 아니라 그 `runtime` 단계에서 가상 환경만 뺀 작은 이미지로 쟀다.

| 프로브 | 무엇을 재는지 | 어디가 근거로 드는지 | 다시 돌 때 필요한 것 | 잰 버전 |
|---|---|---|---|---|
| `run.py`(이미지는 같은 폴더의 `Dockerfile`, 출력은 `run_out.txt`) | 두 방법으로 지은 이미지에서 `pg_dump`와 `pg_restore`의 판, 빠진 라이브러리, 옮길 파일의 목록, 이미지가 느는 크기. 방법 가의 이미지를 운영과 같은 조건으로 돌려 뜨고 되돌리는 왕복(같은 서버, 빈 새 서버). 방법 나의 후보 버전과 18 서버를 뜰 때의 메시지 | ADR 0028 "만드는 쪽과 도구"의 "도구는 데이터베이스 이미지에서 옮겨 온다", Considered Options의 "백업 도구를 바탕 이미지의 패키지 저장소에서 깐다", Consequences의 "명세가 재거나 정하는 것". 프로브마다 한 줄인 표는 위 폴더의 `README.md`에도 있다 | Docker Engine. 바깥 네트워크는 두 바탕 이미지와 Dockerfile 문법 이미지를 받을 때, 그리고 Debian 저장소에서 패키지를 받을 때 쓴다. 호스트 포트는 열지 않는다. 층이 캐시에 있으면 두 분 안에 끝난다 | Docker 클라이언트와 엔진 29.9.2(출력 5행), 저장 드라이버 overlay2(출력 8행). 바탕 이미지 `python:3.12-slim@sha256:5e2bdb1b…fa5b`, 데이터베이스 이미지 `pgvector/pgvector:0.8.7-pg18-trixie@sha256:5895949d…bcd2`(출력 11행과 14행이 digest 전체를 찍는다). PostgreSQL 18.6, pgvector 0.8.7, Debian 13.7 |

Docker Desktop의 판은 4.97.0(244584)이고 containerd는 v2.4.2, runc는 1.5.2다. 이 셋은 출력에 없고 `docker version`을 손으로 쳐서 봤다.

## 다시 도는 법

```
uv run python .scratch/backup-upgrade/probes/pg-client-in-image/run.py
```

만드는 컨테이너, 볼륨, 네트워크, 이미지의 이름은 모두 `bu-probe-`로 시작하고, 끝나면 스크립트가 모두 지운다(`--keep`을 주면 남긴다). 데이터베이스 비밀번호는 실행마다 새로 지어 환경 변수로만 넘기고 출력에 찍지 않는다. 무엇을 어떤 차례로 찍는지는 `run.py`의 독스트링에 있다.

## 판정할 실행

`run_out.txt`는 2026-12-05 01:46(출력 3행)에 돈 셋째 실행의 출력이고, 아래의 값은 모두 이 실행의 것이다. 앞의 두 실행은 출력을 남기지 않았다.

- 첫 실행(같은 날 01:40)은 스크립트의 잘못으로 왕복의 중간에서 멈췄다. 처음 상태를 담아야 할 변수에 다른 값을 넣었다. 이미지 셋은 이 실행이 지었다.
- 둘째 실행(01:44)은 끝까지 돌았으나 씨앗 행을 잘못 지어 견줄 수 없는 항목이 하나 있었다. 스무 행 가운데 일곱 쌍의 벡터가 서로 같아서, 가까운 이웃 질의에서 거리가 같은 행의 차례가 색인을 새로 지을 때마다 달라졌다. 씨앗을 행마다 다른 벡터로 고쳤고, 질의 결과에 거리를 함께 찍게 했다. 판정 기준(복원한 뒤의 상태가 처음 상태와 항목마다 같은가)은 바꾸지 않았다.
- 셋째 실행은 첫 실행이 지은 층을 빌드 캐시에서 다시 썼다(짓는 데 6초씩 걸렸다. 출력 62행, 65행, 68행). 그래서 방법 나의 후보 버전은 첫 실행이 Debian 저장소를 읽은 2026-12-05 01:40의 것이다.

## 결론

- **방법 가는 된다.** 옮긴 파일 12개로 `pg_dump`와 `pg_restore`가 18.6으로 돌았고, 운영과 같은 조건에서 뜨고 되돌리는 왕복이 경고와 오류 없이 끝났다. 이미지는 3.08MiB 는다.
- **방법 나는 안 된다.** 바탕 이미지의 Debian 저장소가 주는 클라이언트는 17.12이고 18은 없다. 17.12의 `pg_dump`는 18.6 서버를 뜨기를 거절했다. 이미지는 56.54MiB 는다.

## 결과

아래의 "쟀다"는 모두 `run.py`가 낸 `run_out.txt`에 그 값이 글자로 있는 것이고, 괄호 안이 그 줄이다.

### 1. 두 이미지의 Debian 버전

두 이미지 모두 Debian 13(trixie)이고 `/etc/debian_version`이 13.7이라고 쟀다(바탕 이미지는 출력 20~30행, 데이터베이스 이미지는 40~50행). 두 이미지가 함께 쓰는 패키지 여섯의 판도 같다고 쟀다. `libc6`은 둘 다 2.41-12+deb13u4이고 `libssl3t64`는 둘 다 3.5.7-1~deb13u3이다(출력 31~36행과 51~56행).

### 2. 방법 가로 지은 이미지

운영과 같은 조건(`--user 10001:10001 --read-only --tmpfs /tmp`)에서 `pg_dump --version`과 `pg_restore --version`이 둘 다 `18.6 (Debian 18.6-1.pgdg13+2)`를 찍었고(출력 159~160행), `ldd`가 찾지 못한 라이브러리는 0개라고 쟀다(출력 206행).

옮겨야 하는 파일은 12개다. 실행 파일 둘과, 두 실행 파일의 `ldd`가 든 라이브러리 19개 가운데 견줄 바탕에 없는 10개다(출력 124~143행). 나머지 9개는 바탕에 있고 sha256이 데이터베이스 이미지의 것과 같다고 쟀다(같은 줄들의 "같은 파일"). 다시 센 목록이 `Dockerfile`이 옮기는 목록과 같다는 것도 찍었다(출력 145행).

| 옮길 파일(데이터베이스 이미지의 경로) | 진짜 파일 | 바이트 | 패키지와 판 |
|---|---|---|---|
| `/usr/lib/postgresql/18/bin/pg_dump` | 그 자신 | 496464 | postgresql-client-18 18.6-1.pgdg13+2 |
| `/usr/lib/postgresql/18/bin/pg_restore` | 그 자신 | 253968 | postgresql-client-18 18.6-1.pgdg13+2 |
| `/usr/lib/x86_64-linux-gnu/libpq.so.5` | `libpq.so.5.18` | 395680 | libpq5 18.6-1.pgdg13+2 |
| `/usr/lib/x86_64-linux-gnu/libgssapi_krb5.so.2` | `libgssapi_krb5.so.2.2` | 346904 | libgssapi-krb5-2 1.21.3-5+deb13u1 |
| `/usr/lib/x86_64-linux-gnu/libkrb5.so.3` | `libkrb5.so.3.3` | 883984 | libkrb5-3 1.21.3-5+deb13u1 |
| `/usr/lib/x86_64-linux-gnu/libk5crypto.so.3` | `libk5crypto.so.3.1` | 187144 | libk5crypto3 1.21.3-5+deb13u1 |
| `/usr/lib/x86_64-linux-gnu/libkrb5support.so.0` | `libkrb5support.so.0.1` | 52208 | libkrb5support0 1.21.3-5+deb13u1 |
| `/usr/lib/x86_64-linux-gnu/libcom_err.so.2` | `libcom_err.so.2.1` | 18344 | libcom-err2 1.47.2-3+b12 |
| `/usr/lib/x86_64-linux-gnu/libkeyutils.so.1` | `libkeyutils.so.1.10` | 22448 | libkeyutils1 1.6.3-6 |
| `/usr/lib/x86_64-linux-gnu/libldap.so.2` | `libldap.so.2.0.200` | 400912 | libldap2 2.6.10+dfsg-1 |
| `/usr/lib/x86_64-linux-gnu/liblber.so.2` | `liblber.so.2.0.200` | 63824 | libldap2 2.6.10+dfsg-1 |
| `/usr/lib/x86_64-linux-gnu/libsasl2.so.2` | `libsasl2.so.2.0.25` | 109232 | libsasl2-2 2.1.28+dfsg1-9 |

표의 값은 출력 121~122행(실행 파일)과 125~138행(라이브러리)에 있다. 알아 둘 것이 셋 있다.

- 실행 파일은 `/usr/bin/pg_dump`가 아니라 `/usr/lib/postgresql/18/bin/`의 것을 옮긴다. `/usr/bin/`의 것은 펄 스크립트 `/usr/share/postgresql-common/pg_wrapper`로 가는 링크라고 쟀다(출력 119~120행).
- 라이브러리는 로더가 찾는 이름(soname, 표의 첫 칸)으로 적어 옮긴다. 그 이름은 데이터베이스 이미지에서 진짜 파일로 가는 링크인데, `COPY`가 링크를 따라가 진짜 파일의 내용을 그 이름으로 두었다. 옮긴 12개가 모두 보통 파일이고 sha256이 원본과 같다고 쟀다(출력 208~219행).
- `ldconfig`는 돌리지 않았다. 옮긴 파일을 `/usr/lib/x86_64-linux-gnu/`에 두기만 해도 로더가 찾았다(출력 163~182행의 `ldd`).

이미지는 3231112바이트(3.08MiB) 는다고 쟀다. 옮긴 파일 12개의 바이트 합이 3231112이고(출력 220행), `docker image inspect`의 `Size`로 견준 차이도 3231112바이트다(출력 222~225행. 견줄 바탕 121444147바이트, 방법 가 124675259바이트).

### 3. 방법 가의 왕복

조건이 실제로 걸렸는지부터 쟀다. 컨테이너 안의 사용자 번호가 10001:10001이었고, 루트에 파일을 만들려 하자 `Read-only file system`으로 막혔다(출력 150~155행). 쓰는 자리는 `/data`에 붙인 볼륨 하나다.

처음 상태는 데이터베이스 이미지로 띄운 서버(슈퍼유저 `rag`, 데이터베이스 `rag`)에 만들었다(출력 240~268행). `CREATE EXTENSION vector`, `vector(8)` 칸을 가진 표 `items`와 그 칸의 HNSW 색인, 행 20줄이다. 제품의 색인 모양을 흉내 낸 표 `chunks_like`도 하나 더 두었다. 차원을 적지 않은 `vector` 칸에 `(embedding::vector(8))` 식 색인을 부분 색인으로 건 것이고, `src/rag_engine/adapters/postgres/vector_index.py`의 `create_version_index`를 읽고 그 모양을 따랐다(커밋 `1d6da73`. 프로브를 돌린 때 이 브랜치의 `HEAD`가 가리키던 `origin/dev`의 커밋이다).

**뜨기.** `pg_dump -Fc -h bu-probe-pg -U rag -d rag -f /data/rag.dump`가 종료 코드 0으로 끝났고 표준 오류에 아무것도 내지 않았다(출력 321~322행). 파일은 5986바이트이고 주인이 10001:10001이다(출력 325행). 덤프의 머리는 서버와 `pg_dump`가 모두 18.6이라고 적고, 목차에 확장 `vector`, 표 둘, 표의 데이터 둘, 기본 키 둘, 색인 둘이 있다(출력 335~350행).

**같은 서버에서 지우기.** `DROP SCHEMA public CASCADE; CREATE SCHEMA public;`은 확장 `vector`도 함께 지웠다. 서버가 낸 알림은 아래와 같다(출력 357~360행). 지운 뒤 `pg_extension`에는 `plpgsql`만 남았다(출력 363~364행).

```
NOTICE:  drop cascades to 3 other objects
DETAIL:  drop cascades to extension vector
drop cascades to table items
drop cascades to table chunks_like
```

**같은 서버에 되돌리기.** `pg_restore -h bu-probe-pg -U rag -d rag /data/rag.dump`가 종료 코드 0으로 끝났고 경고와 오류를 하나도 내지 않았다(출력 408~409행. 명령 줄과 종료 코드 사이에 `err|` 줄이 없다). 되돌린 뒤의 상태를 처음 상태와 열네 항목으로 견주었고 열셋이 같았다(출력 411~457행). 확장 `vector` 0.8.7이 `public` 스키마에 돌아왔고, 두 표의 행 수(20)와 내용의 md5, 칸의 타입, 색인 넷의 정의와 상태, 가까운 이웃 질의의 계획(HNSW 색인을 쓴다)과 결과(행의 번호와 거리)가 같다.

다른 하나는 `public` 스키마 자체다(출력 458~459행). 처음에는 주인이 `pg_database_owner`이고 권한이 `{pg_database_owner=UC/pg_database_owner,=U/pg_database_owner}`이며 설명이 `standard public schema`였는데(출력 319행), 지우고 다시 만든 뒤에는 주인이 `rag`이고 권한과 설명이 없다. `pg_restore`는 이것을 되돌리지 않았다. 덤프의 목차에 스키마 항목이 없다(출력 341~350행). 이 제품은 `rag` 사용자 하나로 접속하므로(`deploy/standalone/compose.yaml`의 `RAG_DATABASE_URL`을 읽었다. 같은 커밋) 검색과 수집에는 닿지 않을 것으로 보지만, 이것은 어림이고 제품의 서버를 그 상태에서 돌려 보지는 않았다.

**빈 새 서버에 복원하기.** 새 볼륨으로 띄운 서버에 같은 덤프 파일을 `pg_restore`로 넣었다. 종료 코드 0이고 경고와 오류가 없다(출력 511~512행). 복원한 뒤의 열네 항목이 모두 처음과 같다(출력 514~562행, 간추림 657행). 확장은 복원 전에 없었고(출력 467~468행) `pg_restore`가 만들었다.

### 4. 방법 나

`apt-cache policy`가 보인 후보는 아래와 같다(출력 567~579행). `postgresql-client-18`도 함께 물었으나 아무것도 찍히지 않았고, 이름 검색에 나온 것은 `postgresql-client-17`, `postgresql-client`, `postgresql-client-common` 셋이다(출력 581~583행).

```
postgresql-client:
  Installed: (none)
  Candidate: 17+278+deb13u1
  Version table:
     17+278+deb13u1 500
        500 http://deb.debian.org/debian trixie/main amd64 Packages
postgresql-client-17:
  Installed: (none)
  Candidate: 17.12-0+deb13u1
  Version table:
     17.12-0+deb13u1 500
        500 http://deb.debian.org/debian trixie/main amd64 Packages
        500 http://deb.debian.org/debian-security trixie-security/main amd64 Packages
```

깔린 `pg_dump`와 `pg_restore`는 17.12다(출력 588~589행). 그 `pg_dump`로 18.6 서버를 뜨려 하자 종료 코드 1로 끝나며 아래를 냈다(출력 613~615행).

```
pg_dump: error: aborting because of server version mismatch
pg_dump: detail: server version: 18.6 (Debian 18.6-1.pgdg13+2); pg_dump version: 17.12 (Debian 17.12-0+deb13u1)
```

이미지는 59288738바이트(56.54MiB) 는다고 쟀다(출력 226행). 견줄 바탕에 없던 패키지 18개가 깔렸고 그 가운데 `perl`, `libperl5.40`, `perl-modules-5.40`이 있다(출력 592~610행). 깔린 `/usr/bin/pg_dump`가 펄 스크립트로 가는 링크이기 때문이다(출력 587행).

17.12의 `pg_restore --list`는 방법 가가 18.6으로 뜬 덤프 파일의 목차를 읽었다(종료 코드 0. 출력 617~643행). 목차를 읽는 것만 봤고, 17.12의 `pg_restore`로 18 서버에 복원하는 것은 재지 않았다.

## 방법 가를 고를 때 알아 둘 것

- 옮긴 라이브러리의 판은 데이터베이스 이미지의 digest가 정하고 바탕 이미지의 Debian 저장소를 따라가지 않는다. 그날 Debian 저장소가 방법 나에 준 Kerberos 라이브러리 넷(`libgssapi-krb5-2`, `libkrb5-3`, `libk5crypto3`, `libkrb5support0`)은 1.21.3-5+deb13u2였고(출력 595~599행), 데이터베이스 이미지에서 옮긴 것은 1.21.3-5+deb13u1이다(출력 127~131행). 두 판 사이에 무엇이 바뀌었는지는 확인하지 않았다.
- 이번에 돈 것은 두 이미지의 Debian과 `libc6`이 같은 판이었던 조건에서다(결과 1). 한쪽 digest만 올려 판이 벌어지면 옮긴 파일이 돌지 않을 수 있다는 것은 어림이고 재지 않았다. digest를 올릴 때 이 프로브를 다시 돌리면 `ldd`와 `--version`, 그리고 옮길 목록이 `Dockerfile`과 같은지가 다시 찍힌다. 다시 돌리기 전에 같은 폴더 `Dockerfile`의 `ARG` 둘(`PYTHON_IMAGE`, `POSTGRES_IMAGE`)을 올린 digest로 먼저 고친다. `run.py`는 배포 파일이 아니라 그 `ARG`가 적은 이미지로 짓고 재므로(`dockerfile_arg`), 고치지 않고 돌리면 옛 이미지의 조합을 다시 잰다.
- 경로의 `x86_64-linux-gnu`는 amd64 이미지의 것이다. 다른 아키텍처는 재지 않았다.

## 재지 않은 것

- PGDG 저장소를 바탕 이미지에 더해 `postgresql-client-18`을 까는 길은 재지 않았다.
- 실제 서버·작업자 이미지(가상 환경이 든 것)에 넣어 본 것이 아니다. 시스템 폴더에 `libpq.so.5`를 두는 것이 파이썬 드라이버에 닿는지는 재지 않았다. `pyproject.toml`이 `psycopg[binary]`를 적고 `uv.lock`이 `psycopg-binary` 3.3.8을 고정한 것은 읽었다(같은 커밋).
- 제품의 실제 스키마(마이그레이션이 만드는 표 전부와 작업 대기열의 표)와 실제 크기의 데이터로 뜨고 되돌린 것이 아니다. 표 둘, 행 20줄씩이다. 걸리는 시간과 덤프의 크기는 이 출력으로 말할 수 없다.
- `pg_restore`의 다른 쓰임(`--clean --if-exists`, `--create`, `-j`)과, 표가 남아 있는 스키마에 그대로 복원하는 경우는 재지 않았다.
- 슈퍼유저가 아닌 역할로 복원하는 경우는 재지 않았다. 서버에는 슈퍼유저 `rag`와 환경 변수 `PGPASSWORD`의 비밀번호로 TLS 없이 접속했다. TLS, Kerberos, LDAP으로 접속하는 경우는 재지 않았다.
- 리눅스 서버에서 돌린 것이 아니다(Windows Docker Desktop).
