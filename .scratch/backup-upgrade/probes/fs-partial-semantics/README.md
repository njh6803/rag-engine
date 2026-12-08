# fs-partial-semantics 프로브

backup-upgrade 명세 검토(2026-12-07, 티켓 단계)가 끊긴 백업을 닫는 쪽이 `.partial`을 지운다는 명세의 차례와 "실패 기록을 이미 있으면 실패하는 꼴로 놓는다"는 제안을 판정하려고 임시 스크립트로 돌렸고, 티켓 단계 세션이 저장소로 옮겨 다시 돌렸다. 아래 셋을 본다.

- 만드는 쪽이 `.partial`을 연 채 쓰는 동안 닫는 쪽이 그 파일을 지우면 무엇이 되는가. 그 뒤 만드는 쪽의 이름 바꾸기는 되는가.
- 닫힌 파일에서 이름 바꾸기와 지우기의 차례가 바뀌면 뒤의 것이 무엇으로 실패하는가.
- 임시 파일에 쓴 기록을 `os.link`나 `open(..., "xb")`로 최종 이름에 놓을 때, 이름이 이미 있으면 실패하고 먼저 놓인 기록이 그대로인가.

같은 스크립트를 Windows 호스트와 리눅스 컨테이너에서 돌려 견준다. 리눅스 쪽은 Docker Desktop(WSL2 커널)의 컨테이너 안에서 파이썬 임시 폴더의 기본값(`tempfile.TemporaryDirectory()`. 출력에 경로를 찍지 않았고 `/tmp`로 본다)에 파일을 두고 돌았고, 리눅스 서버의 이름 붙은 볼륨에서 돈 것이 아니다.

| 프로브 | 무엇을 재는지 | 어디가 근거로 드는지 | 다시 돌 때 필요한 것 | 잰 버전 |
|---|---|---|---|---|
| `run.py`(출력은 `run_out_windows.txt`, `run_out_linux.txt`) | 위 셋 | 명세 `.scratch/backup-upgrade/spec.md`의 "한 번에 하나와 끊긴 백업"(닫는 쪽이 지우는 차례, 실패 기록을 놓는 꼴) | Windows는 파이썬 3.12. 리눅스는 Docker Engine과 파이썬이 든 이미지 하나(판정 실행은 `rag-engine-test/rag-engine-server:0.1.0-rc.1`) | Windows 10 10.0.19045, CPython 3.12.10(`run_out_windows.txt` 1행). 리눅스는 CPython 3.12.16(`run_out_linux.txt` 1행), 이미지 `sha256:4e2afdf7…4cb0`, 커널 6.18.58.1-microsoft-standard-WSL2, `/tmp`는 overlayfs(이미지 ID, 커널, 파일 시스템 종류는 출력에 찍지 않았고 `docker`의 조회 명령과 `stat -f`로 손으로 봤다) |

## 다시 도는 법

```
cd .scratch/backup-upgrade/probes/fs-partial-semantics
uv run --no-project python run.py > run_out_windows.txt
docker run --rm -i --entrypoint python rag-engine-test/rag-engine-server:0.1.0-rc.1 - < run.py > run_out_linux.txt
```

## 판정할 실행

두 출력 파일은 2026-12-08에 저장소의 `run.py`로 돈 실행의 것이다(파일이 마지막으로 고쳐진 때가 Windows 01:43:38Z, 리눅스 01:43:41Z인 것을 `ls -l --time-style=full-iso`로 손으로 봤다). 명세 검토가 임시 스크립트로 2026-12-07에 돈 실행도 같은 줄을 냈지만(서식과 독스트링만 다르다) 근거는 이 실행으로 든다. 스크립트와 출력에 남은 "명세 182행" 같은 줄 번호는 커밋 `a5c67ab`의 명세다.

## 결과

- 열린 `.partial`을 지우면 Windows는 `PermissionError`(winerror 32)로 거부하고 그 뒤 만드는 쪽의 이름 바꾸기가 되어 `s.backup`이 남는다(`run_out_windows.txt` 2~4행). 리눅스는 지우기가 되고 그 뒤 이름 바꾸기가 `FileNotFoundError`로 실패해 아무 파일도 남지 않는다(`run_out_linux.txt` 2~4행). 그래서 닫는 쪽이 지우는 길은 OS마다 결과가 다르고, 명세는 닫는 쪽이 지우기에 실패하면 이번 닫기를 멈추는 것과, 작업을 잃은 만드는 쪽이 `.partial`만 지우고 기록 없이 끝내는 것을 함께 둔다("한 번에 하나와 끊긴 백업").
- 닫힌 파일에서는 두 OS 모두 뒤에 온 쪽이 `FileNotFoundError`로 실패한다(두 출력 5~8행).
- `os.link`와 `open(..., "xb")`는 두 OS 모두 이미 있는 이름에서 `FileExistsError`로 실패하고 먼저 놓인 기록이 그대로 남는다(두 출력 9~12행). 놓지 못한 임시 파일은 지워지지 않고 남는다(13행). 실패 기록을 놓는 쪽이 임시 파일을 스스로 치워야 한다는 뜻이다.

## 재지 않은 것

- 리눅스 서버의 이름 붙은 Docker 볼륨(ext4 등)에서의 동작. 지우기와 이름 바꾸기의 뜻은 POSIX가 같게 정하지만 이 실행은 overlayfs의 `/tmp`에서 돌았다.
- 두 프로세스가 실제로 겹쳐 도는 경쟁. 이 스크립트는 한 프로세스 안에서 차례를 바꿔 흉내 낸다.
