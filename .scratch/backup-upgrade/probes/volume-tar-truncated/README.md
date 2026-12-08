# volume-tar-truncated 프로브

backup-upgrade 명세(커밋 `a5c67ab`)의 설치 안내는 업그레이드가 실패하면 볼륨을 비운 뒤 떠 둔 tar.gz를 풀어 넣어 되돌린다고 적었다. 명세 검토(2026-12-07, 티켓 단계)가 떠 둔 파일의 끝이 잘렸으면 비운 뒤에야 그것을 알게 되는지 보려고 임시 스크립트로 돌렸고, 티켓 단계 세션이 저장소로 옮겨 다시 돌렸다. 아래를 본다.

- 볼륨을 명세의 꼴(`find /to -mindepth 1 -delete`)로 비운 뒤 끝을 반으로 자른 tar.gz를 풀어 넣으면 무엇이 되는가.
- 풀어 넣기 전에 `tar tzf <파일> > /dev/null`로 읽어만 보면 잘린 파일과 온전한 파일을 가르는가.

`volume-tar-mode`와 같은 데이터베이스 이미지(digest 고정)와 이름 붙은 Docker 볼륨 둘(떠 둔 파일 자리와 되돌릴 볼륨)로 돈다. 리눅스 서버에서 돈 것이 아니다.

| 프로브 | 무엇을 재는지 | 어디가 근거로 드는지 | 다시 돌 때 필요한 것 | 잰 버전 |
|---|---|---|---|---|
| `run.py`(출력은 `run_out.txt`) | 위 둘 | 명세 `.scratch/backup-upgrade/spec.md`의 "설치 안내"(되돌리기 전에 떠 둔 파일마다 `tar tzf`로 읽어 본다) | Docker Engine, 데이터베이스 이미지를 받을 바깥 네트워크(처음 한 번). 볼륨 둘을 만들고 끝에 지운다 | Docker 클라이언트와 엔진의 판은 이 출력에 찍지 않았다(같은 PC에서 앞서 돈 `standalone-bundle`의 출력 6행은 29.9.2다), 이미지 `pgvector/pgvector:0.8.7-pg18-trixie@sha256:5895949d…bcd2`(출력 1행), GNU tar 1.35(`volume-tar-mode/run_out.txt` 4행, 같은 이미지) |

## 다시 도는 법

```
uv run python .scratch/backup-upgrade/probes/volume-tar-truncated/run.py > .scratch/backup-upgrade/probes/volume-tar-truncated/run_out.txt
```

## 판정할 실행

`run_out.txt`는 2026-12-08에 저장소의 `run.py`로 돈 실행의 것이다(출력 파일이 마지막으로 고쳐진 때가 01:44:41Z인 것을 `ls -l --time-style=full-iso`로 손으로 봤다). 아래의 값은 모두 이 실행의 것이다. 스크립트와 출력에 남은 "명세 412행"은 커밋 `a5c67ab`의 명세다.

## 결과

- 비우기는 볼륨을 빈 채로 만든다(출력 14~15행).
- 끝이 잘린 파일을 풀어 넣으면 tar가 종료 코드 2로 멈추고, 그때까지 푼 파일 8개 가운데 4개만 남는다(출력 19~26행). 볼륨은 올린 뒤의 데이터도 떠 둔 데이터도 아닌 채로 남는다.
- 풀어 넣기 전에 읽어만 보면 잘린 파일은 종료 코드 2, 온전한 파일은 0이다(출력 30~31행). 그래서 설치 안내는 비우기 전에 떠 둔 파일마다 `tar tzf`로 읽어 보고 모두 0일 때만 비운다.

## 재지 않은 것

- 바이트가 바뀌었지만 끝은 온전한 파일. gzip의 CRC가 잡을 것으로 보이지만(어림) 이 실행은 끝을 자른 꼴만 봤다.
