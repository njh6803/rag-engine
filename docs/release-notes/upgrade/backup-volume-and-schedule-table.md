이 릴리스부터 서버와 작업자가 백업을 만들 자리로 새 Docker 볼륨 `backups`를 쓰고, 서버와 작업자 이미지에 데이터베이스를 파일로 떠내는 도구(`pg_dump`, `pg_restore`, `psql`)가 들어 있습니다. `0.1.0-rc.3`까지의 릴리스에는 백업을 만드는 명령이 없습니다. 그래서 그 릴리스에서 올릴 때는 업그레이드 전에 데이터베이스 볼륨(`postgres`)과 원본 파일 볼륨(`data`)을 통째로 떠 두고 올립니다.

올릴 때 바뀌는 것은 셋입니다.

- 새 필수 설정 `RAG_BACKUP_DIR`이 생겼습니다. 백업 폴더의 경로이고 기본값이 없습니다. 이 릴리스의 배포 파일 묶음에 든 `compose.yaml`은 서버, 작업자, 마이그레이션 컨테이너에 `RAG_BACKUP_DIR: /backups`를 주고, 서버와 작업자에는 볼륨 `backups`를 그 자리에 붙입니다. 그러므로 `compose.yaml`을 새 묶음의 것으로 바꿔야 합니다. 옛 `compose.yaml`을 그대로 두면 마이그레이션 컨테이너가 `설정 오류: RAG_BACKUP_DIR` 메시지를 찍고 종료 코드 1로 끝나고, `docker compose up`이 마이그레이션 실패로 멈춰 서버와 작업자는 시작되지 않습니다. 묶음의 `compose.yaml`을 쓰지 않고 `docker run`이나 직접 쓴 compose로 띄우는 설치라면 `RAG_BACKUP_DIR`을 적고, 그 폴더가 있고 서버와 작업자의 사용자(번호 10001)가 쓸 수 있게 해 둡니다. 폴더가 없거나 쓸 수 없으면 서버와 작업자는 까닭을 찍고 뜨지 않습니다. 컨테이너 밖에서 `rag-engine migrate`나 `rag-engine ingest` 같은 관리 명령을 직접 치는 설치도 `RAG_BACKUP_DIR`이 있어야 설정을 읽습니다.
- `rag-engine migrate`가 데이터베이스 마이그레이션 번호를 0007로 올립니다. 백업 예약을 담을 표 `backup_schedules`를 새로 만들고, 작업의 종류에 `backup`을 더합니다. 이미 있는 원천, 문서, 작업은 그대로 남고 색인은 다시 만들지 않습니다. 이전 릴리스로 되돌리면 `backup_schedules` 표가 지워지고, `backup` 작업이 남아 있으면 되돌리다 멈춥니다. 그래서 되돌릴 일이 있으면 아래의 뜬 파일에서 복원합니다.
- 서버와 작업자 이미지가 커졌습니다. 도구와 그것이 쓰는 라이브러리를 데이터베이스 이미지에서 옮겨 담았기 때문입니다.

**올리기 전에 볼륨을 떠 두는 방법**

떠 둔 파일에는 데이터베이스와 파일 저장소(`data` 볼륨)의 원본이 통째로 들어 있습니다. 설치 폴더의 `sources/`처럼 서버 폴더를 원천으로 연결한 곳의 파일은 들어 있지 않으니, 그 폴더는 따로 둡니다. 아래 명령은 새로 만드는 파일을 주인만 읽게 만듭니다. 떠 둔 파일을 다른 사람이 읽을 수 있는 곳에 두지 않습니다.

1. 서비스를 모두 멈춥니다. 데이터베이스까지 멈추는 명령입니다. 프로젝트 이름을 바꿔 쓰는 설치는 이 문서의 모든 `docker compose` 명령에 같은 이름을 씁니다(`-p <이름>`이면 매번 붙이고, 환경 변수 `COMPOSE_PROJECT_NAME`이면 같은 터미널에 그 값을 둡니다). 이름이 다르면 `rag-engine`이라는 다른 묶음을 가리켜 실제 데이터베이스가 돌고 있는 채로 볼륨을 뜨게 됩니다.

   ```
   docker compose stop
   ```

2. 떠 둔 파일을 둘 호스트 폴더를 새로 만듭니다. 업그레이드마다 비어 있는 새 폴더를 씁니다. 아래의 `<호스트 폴더>`는 절대 경로(리눅스에서는 `/`로 시작하는 경로)로 적습니다. 경로가 아닌 이름을 적으면 Docker가 그 이름의 볼륨을 새로 만들어 붙이므로, 명령은 종료 코드 0으로 끝나는데 떠 둔 파일이 호스트 폴더에 남지 않습니다.

3. 볼륨마다 한 번씩 뜹니다. `<데이터베이스 이미지>`는 `compose.yaml`의 `postgres` 서비스 `image:` 줄에 적힌 이미지입니다. 묶음의 `compose.yaml`은 프로젝트 이름의 기본값을 `rag-engine`으로 정하므로 볼륨 이름은 보통 `rag-engine_postgres`와 `rag-engine_data`입니다. 환경 변수 `COMPOSE_PROJECT_NAME`이나 `-p` 옵션으로 이름을 바꾼 설치라면 `docker volume ls`로 실제 이름을 보고 아래 명령의 이름을 바꿉니다.

   ```
   docker run --rm -v rag-engine_postgres:/from:ro -v <호스트 폴더>:/to --entrypoint sh <데이터베이스 이미지> -c 'set -C; umask 077; tar czf - -C /from . > /to/postgres.tar.gz'
   docker run --rm -v rag-engine_data:/from:ro -v <호스트 폴더>:/to --entrypoint sh <데이터베이스 이미지> -c 'set -C; umask 077; tar czf - -C /from . > /to/data.tar.gz'
   ```

   두 명령 모두 종료 코드 0으로 끝나야 합니다. 실패하면 오류 글을 봅니다. `tar:`로 시작하는 줄이 있으면 방금 쓰다 만 `<볼륨>.tar.gz`가 남은 것이므로 그 파일만 지우고 같은 명령을 다시 칩니다. 오류 글이 `File exists`이면 그 파일은 앞서 떠 둔 것일 수 있으니 지우지 않습니다. 비어 있는 다른 폴더를 만들어 그 폴더로 다시 칩니다.

4. `compose.yaml`과 이미지 번호를 새 묶음의 것으로 바꾸고 띄웁니다.

   ```
   docker compose up -d --wait
   ```

**올린 뒤 되돌려야 할 때**

1. 서비스를 모두 멈춥니다(`docker compose stop`, 프로젝트 이름을 바꿔 썼다면 같은 이름을 붙입니다). 데이터베이스도 멈추는 이 명령을 씁니다.
2. `compose.yaml`과 이미지 번호를 옛 릴리스의 것으로 내립니다.
3. 떠 둔 파일마다 끝까지 읽어 봅니다. 두 명령 모두 종료 코드 0일 때만 다음으로 갑니다. 끝이 잘린 파일을 비운 볼륨에 풀어 넣으면 볼륨이 올리기 전의 데이터도 떠 둔 데이터도 아닌 채로 남습니다.

   ```
   docker run --rm -v <호스트 폴더>:/from:ro --entrypoint sh <데이터베이스 이미지> -c 'tar tzf /from/postgres.tar.gz > /dev/null'
   docker run --rm -v <호스트 폴더>:/from:ro --entrypoint sh <데이터베이스 이미지> -c 'tar tzf /from/data.tar.gz > /dev/null'
   ```

4. 볼륨마다 속을 비우고 떠 둔 것을 풀어 넣습니다. 비울 때와 풀어 넣을 때는 볼륨을 쓸 수 있게 `/to`에 붙이고, 떠 둔 파일이 있는 폴더는 읽기 전용으로 `/from`에 붙입니다.

   ```
   docker run --rm -v rag-engine_postgres:/to --entrypoint sh <데이터베이스 이미지> -c 'find /to -mindepth 1 -delete'
   docker run --rm -v rag-engine_postgres:/to -v <호스트 폴더>:/from:ro --entrypoint tar <데이터베이스 이미지> xzf /from/postgres.tar.gz -C /to
   docker run --rm -v rag-engine_data:/to --entrypoint sh <데이터베이스 이미지> -c 'find /to -mindepth 1 -delete'
   docker run --rm -v rag-engine_data:/to -v <호스트 폴더>:/from:ro --entrypoint tar <데이터베이스 이미지> xzf /from/data.tar.gz -C /to
   ```

5. 띄웁니다(`docker compose up -d --wait`).

데이터베이스가 돌고 있는 채로 볼륨을 비우고 풀어 넣는 방법은 안내하지 않습니다. 반드시 서비스를 모두 멈춘 채로 합니다.
