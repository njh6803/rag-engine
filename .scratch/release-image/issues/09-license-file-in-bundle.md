# 09: 라이선스 파일을 agent-os와 같은 글로 바꾸고 배포 파일 묶음의 맨 위에도 넣는다

**What to build:** 저장소와 배포 파일 묶음(`rag-engine-<번호>.tar.gz`)을 받은 사람이, 허락 없이는 쓸 수 없다는 글을 같은 이름의 파일(`LICENSE`)에서 읽는다. 지금은 저장소 맨 위에만 있고(harness 티켓 `license-file-and-agent-os-wait`, PR 333) 묶음에는 없어, 묶음만 받아 인터넷이 막힌 서버로 옮긴 사람은 조건을 알 수 없다. 저장소의 글도 agent-os의 것과 다르다.

글은 agent-os 저장소의 `.scratch/pilot-release/spec.md` "라이선스 파일"에 있는 것을 그대로 쓴다(그 저장소의 커밋 `5de29f3`에서 읽었다). "Agent OS"가 나오는 두 자리(둘째 문단과 마지막 문단)만 `rag-engine`으로 바꾼다. 사용자가 2026-12-30에 지시문으로 넘겼다.

묶음에 드는 길도 그 명세를 따른다. 같은 파일의 사본을 `deploy/standalone/LICENSE`에 둔다. 묶음을 짓는 도구(`tools/release.py`)는 그 폴더의 파일을 모두 담으므로 고치지 않는다. 사본이 제품 변경의 경로(`deploy/`)에 있으므로, 이 변경은 출시 PR로 main에 오르면 다른 제품 변경이 없어도 새 출시 후보를 낸다.

agent-os의 제품 0.1은 기능 `qdrant-search`가 끝난 뒤에 나오는 출시 후보를 담는다(agent-os ADR 0073). 그 출시 후보에 이 파일이 들어 있어야 하므로, 이 티켓은 `qdrant-search`의 출시 PR보다 먼저 dev에 들어간다.

**하지 않는 것.** 컨테이너 이미지에 `LICENSE`나 오픈소스의 라이선스 글을 넣는 일, `.claude/skills/`에 옮겨 온 스킬 옆에 원본의 라이선스 글을 두는 일이다. 지시문에 없다.

**Blocked by:** 없음

**Status:** done

- [x] 묶음의 맨 위에 `LICENSE`가 있고 저장소 맨 위의 `LICENSE`와 한 바이트도 다르지 않은지 보는 시험을 `tests/tools/test_deploy_guide.py`에 먼저 더해 실패하는 것을 본다
- [x] 저장소 맨 위의 `LICENSE`가 agent-os 명세의 글과 제품 이름 두 자리만 다르다
- [x] `deploy/standalone/LICENSE`가 있고 위의 시험이 통과한다
- [x] 설치 안내(`deploy/standalone/README.md`)의 "묶음 풀기"가 드는 파일 목록에 `LICENSE`가 있다
- [x] 루트 `README.md`에 `LICENSE`를 가리키는 한 줄이 있다

## Comments

- 2026-12-30 **루트 `README.md`의 한 줄은 이미 있었다.** PR 333이 넣은 7행이 새 글과도 맞아 그대로 뒀다. 고친 것은 폴더 설명의 `deploy/standalone/` 줄뿐이다.
- 2026-12-30 **공공 문서의 예가 빠진 것을 알고 뒀다.** harness 티켓 `license-file-and-agent-os-wait`는 "남의 것"의 예에 검색 평가에 쓰는 공공 문서를 일부러 더했다. 새 글의 예에는 그것이 없다. 지시문이 글을 그대로 쓰라고 해서 고치지 않았고 사용자에게 알린다.
- 2026-12-30 **글과 저장소가 어긋나는 자리.** 새 글은 남의 것의 라이선스 글이 "그것과 함께 들어 있습니다"라고 적는다. `.claude/skills/`에 옮겨 온 스킬(`mattpocock/skills`) 옆에는 그 글이 없고, `evals/public-docs/documents/`의 문서는 `documents.json`에 이용 조건의 이름과 근거만 있다. 이미지 안은 보지 않았다. 이 티켓은 고치지 않고 사용자에게 알린다.
