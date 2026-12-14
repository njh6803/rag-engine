# bundle-extract 프로브

diag-bundle(진단 묶음) 명세를 쓰며(2026-12-13) 돌린 프로브다. ADR 0032의 Consequences가 명세에 넘긴 물음 둘을 실제 서버 이미지로 잰다. 하나는 "`docker compose cp`로 꺼낼 컨테이너가 떠 있지 않을 때 꺼내는 길"이고, 다른 하나는 "묶음 폴더가 없거나 쓸 수 없을 때"에 무엇이 나는지다.

측정은 개발 PC의 Windows Docker Desktop에서 했고 리눅스 서버에서 한 것이 아니다. 띄운 것은 단독 스택이 아니라 같은 폴더 `compose.yaml`의 서비스 둘(서버 이미지를 읽기 전용 루트와 `/tmp` tmpfs로 띄운 것)이고, 제품의 서버 프로세스나 진단 묶음의 코드가 아니다. 묶음 볼륨이 붙을 자리는 이 이미지에 아직 없는 `/diag` 대신, 이미지가 사용자 번호 10001의 것으로 만들어 둔 `/backups`로 쟀다. 표본 파일은 무작위 300,000바이트이고 JSON이 아니다.

| 프로브 | 무엇을 재는지 | 어디가 근거로 드는지 | 다시 돌 때 필요한 것 | 잰 버전 |
|---|---|---|---|---|
| `run.py`(띄우는 구성 `compose.yaml`, 출력 `run_out.txt`) | 아무것도 띄우지 않은 새 프로젝트에서 `docker compose run --rm --no-deps -T server`로 볼륨에 파일을 쓴 뒤, 서버 컨테이너가 없을 때의 `docker compose cp`, 컨테이너를 만들기만 한 뒤의 `docker compose cp`, `docker compose run … cat`의 표준 출력으로 꺼낸 파일의 바이트 수와 sha256. 볼륨을 붙이지 않은 컨테이너에서 이미지에 있는 폴더와 없는 폴더에 새 파일을 만들 때의 오류 | 명세 `.scratch/diag-bundle/spec.md`의 "꺼내는 길"과 "묶음 폴더가 없거나 쓸 수 없을 때" | Docker Engine과 Docker Compose, 이 저장소의 `uv` 환경, 로컬에 있는 서버 이미지 `rag-engine-test/rag-engine-server:0.1.0-rc.1`(받지 않는다). 호스트 포트를 열지 않고 바깥 네트워크를 쓰지 않는다. 명령은 `uv run python .scratch/diag-bundle/probes/bundle-extract/run.py` | Docker 클라이언트와 엔진 29.9.2(출력 3행), Docker Compose 5.6.1(출력 6행), 서버 이미지 id `sha256:2f798da7…3771`, 이미지가 정한 사용자 `10001:10001`, 라벨 `org.opencontainers.image.revision`이 `00739029…0144`(출력 9행) |

## 결과

아래의 "쟀다"와 값은 모두 `run_out.txt`에 글자로 있는 것이고, 괄호 안이 그 줄이다. 실행은 한 번이다.

- **새 프로젝트에서 `run`으로 쓴 파일.** 컨테이너 안의 사용자 번호는 10001이고 쓴 파일은 `owner=10001:10001 mode=600`이다(출력 28행). 크기와 sha256은 `size=300000 sha256=f96c7a19…e26f`다(출력 29행). `run`이 볼륨과 네트워크를 스스로 만들었다(출력 30~37행).
- **서버 컨테이너가 없을 때의 `docker compose cp`.** `no container found for service "server"`를 내고 종료 코드 1로 끝났다(출력 52~53행). 꺼낸 파일이 없다(출력 54행).
- **컨테이너를 만들기만 한 뒤의 `docker compose cp`.** `docker compose up --no-start --no-deps server` 뒤 서비스의 상태는 `server|created`이고(출력 62행), 그 상태에서 꺼낸 파일의 크기와 sha256이 쓴 것과 같다(출력 68행). 꺼낸 뒤에도 컨테이너는 `created` 그대로다(출력 70행).
- **`run … cat`의 표준 출력.** 서버 컨테이너를 지운 뒤(출력 74~82행) `docker compose run --rm --no-deps -T server cat <파일>`의 표준 출력은 300,000바이트이고(출력 84행) sha256이 쓴 것과 같다(출력 88행). `-T`를 뺀 같은 명령도 같다(출력 91행, 95행). 이 실행은 터미널이 아닌 프로세스가 띄운 것이라, 사람이 터미널에서 `-T` 없이 친 경우를 잰 것이 아니다.
- **볼륨을 붙이지 않은 컨테이너, 이미지에 있는 폴더.** `/backups`는 `isdir=True access_w=False`이고(출력 114행) `owner=10001:10001 mode=755`인데(출력 115행) 새 파일을 만들면 `OSError EROFS Read-only file system`이다(출력 116행). 폴더의 주인이 맞아도 루트가 읽기 전용이라 쓰지 못한다.
- **볼륨을 붙이지 않은 컨테이너, 없는 폴더.** `/diag`는 `isdir=False`이고(출력 136행) 새 파일을 만들면 `FileNotFoundError ENOENT No such file or directory`다(출력 137행).
- **볼륨이 붙은 폴더(대조).** `access_w=True`이고 `write=ok`다(출력 157~159행).
- **치우기.** `down -v --remove-orphans`가 종료 코드 0으로 끝났다(출력 165~170행).

## 알아 둘 것

- 새 볼륨의 소유와 쓰기, 서버가 도는 동안과 멈춘 동안의 `docker compose cp`는 backup-upgrade 프로브 `.scratch/backup-upgrade/probes/standalone-bundle/`이 이미 쟀고 여기서는 다시 재지 않았다.
- 이미지의 커밋 `00739029`와 이 프로브를 돌린 커밋 `1a990a7` 사이에 `src`, `web`, `deploy`가 다른 것은 `deploy/standalone/README.md`의 다섯 줄뿐이다. `git -c core.longpaths=true diff --stat 00739029a8e8e47b80b6ef75aa297f14426e0144 HEAD -- src web deploy`를 쳐서 손으로 봤다.
- 회차 5의 대조는 볼륨에 `probe.json.partial`을 남긴다. 치우기가 볼륨째 지운다.

## 재지 않은 것

- 리눅스 서버, 루트 없는 Docker에서는 재지 않았다.
- 꺼낸 파일을 받는 쪽이 Windows PowerShell의 `>`일 때 바이트가 그대로인지는 재지 않았다. 이 프로브는 파이썬이 표준 출력을 바이트로 받았다. PowerShell 5의 `>`는 받은 글을 다른 인코딩으로 다시 쓰는 것으로 알려져 있다(어림. 이 세션에서 재지 않았다).
- 이미지에 `/diag` 폴더를 만든 뒤의 새 볼륨은 재지 않았다. `/backups`의 값으로 미루어 본다(backup-upgrade 프로브가 잰 새 볼륨 `10001:10001 755`와 같은 길이다).
- 수 MB를 넘는 파일, 꺼내는 도중에 파일이 지워지는 경우는 재지 않았다.
