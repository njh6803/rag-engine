# docker-msys-path-conversion: Git Bash에서 도커 명령의 `/tmp` 같은 컨테이너 경로가 윈도 경로로 바뀌어 실행이 실패한다

**상태:** 열림
**어디로:** `CLAUDE.md`(환경 함정에 한 줄: Git Bash에서 도커에 컨테이너 안 경로를 넘길 때 `MSYS_NO_PATHCONV=1`을 앞에 붙인다. 막는 훅은 거짓 양성이 많아 지침이 가장 높은 층이다)
**승인:** 자체 승인 2026-12-02, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-02-1414-admin-image-and-release.md, 2026-12-14-2146-diag-bundle-01-diag-volume-and-settings.md(2회차, 2026-12-14: 서버 이미지에 만든 `/data`, `/backups`, `/diag`의 소유자를 보려고 `docker run … stat /data …`를 Git Bash에서 쳤고 컨테이너 경로가 윈도 경로로 바뀌어 실패했다. 명령 전체를 `sh -c` 안에 넣어 풀었다), 2026-12-23-1429-group-kb-14-install-guide-and-acceptance.md(3회차, 2026-12-23: 시험 DB를 `docker run … --tmpfs /var/lib/postgresql`로 띄우다 컨테이너 경로가 윈도 경로로 바뀌어 `mount path must be absolute`로 실패했다. `MSYS_NO_PATHCONV=1`을 붙여 풀었다), 2026-12-23-1453-doc-freshness-spec.md(4회차, 2026-12-23: 커밋에 쓸 시험 DB를 `docker run … --tmpfs /var/lib/postgresql`로 Git Bash에서 띄우다 같은 문구로 실패했다. PowerShell로 띄웠다), ADR 불필요

`docker run --read-only --tmpfs /tmp ...`가 Git Bash에서 `mount path must be absolute`로 실패했다. Git Bash가 `/tmp`를 `C:/Users/.../Temp` 꼴로 바꿔 넘겼기 때문이다. `MSYS_NO_PATHCONV=1`을 앞에 붙여 해결했다. 손상은 없었고 한 번 막혔을 뿐이다.
