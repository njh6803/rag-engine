# 21: 관리자 페이지 이미지와 릴리스

**What to build:** 릴리스가 검색 서버와 작업자에 더해 관리자 페이지 이미지 `njh6803/rag-engine-admin`을 짓고, 점검하고, 올린다(스토리 64). 이 티켓이 dev에 들어간 뒤의 릴리스는 이미지 셋을 낸다. 단독 compose에 그 이미지를 띄우는 일은 22가 한다.

**Blocked by:** 10

**Status:** ready-for-agent

- [ ] `deploy/images/admin.Dockerfile`을 둔다. 바탕 이미지는 Node이고 digest로 고정한다. root가 아닌 사용자로 돌고, 번호를 빌드 인자 `APP_VERSION`으로 넣고, OCI 라벨 셋을 단다(release-image 명세의 규칙). 앱을 지어 `next start`로 띄우고 3000에서 듣는다. 서버 주소는 `http://server:8000`이고, 01이 확인한 대로 빌드할 때나 뜰 때 넘긴다. `RAG_MAX_UPLOAD_MB`는 뜰 때 읽는다(명세 "이미지와 단독 compose"). pdf.js를 받는 짓기 단계는 이 티켓을 기다리는 18이 이 파일에 더한다.
- [ ] 지은 이미지를 읽기 전용 파일 시스템에 `/tmp`만 쓸 수 있게 띄워 로그인 화면이 200인지 손으로 보고 Comments에 적는다(단독 compose가 그렇게 띄운다. 22가 compose에 적는다).
- [ ] `deploy/images/docker-bake.hcl`에 대상 `admin`을 더하고, 기본 묶음(`group "default"`)의 `targets`에도 `admin`을 넣는다. CI의 `image` 잡(`.github/workflows/ci.yml`)과 릴리스 워크플로의 bake 단계는 대상을 주지 않아 기본 묶음만 짓는다. 그래서 묶음에 넣어야 PR마다 그 이미지가 지어지고, 빠지면 PR에서도 릴리스에서도 지어지지 않는다. `image` 잡의 다음 단계(서버 이미지의 `/health`와 `rag-engine --version`)는 파이썬 이미지 둘만 보므로 그대로 두되, 그 단계가 관리자 페이지 이미지를 부르지 않는지 본다.
- [ ] 같은 커밋에서 `tools/release_ci.py`의 `IMAGES`에 `admin`을 더하고 `tests/tools/test_release_ci.py`와 `tests/tools/test_release_workflow.py`의 단언을 셋으로 고친다. 릴리스 워크플로(`.github/workflows/release.yml`)는 이미지 셋을 짓고, 셋에 소프트웨어 목록과 취약점 점검을 내고, 셋을 올리며, 번호 태그 확인도 셋에 한다(명세 "릴리스와 제품 변경의 범위", "티켓을 나눌 때 함께 둘 것"의 셋째). 나누면 그 사이의 dev가 검사에서 실패하거나 이미지 하나가 릴리스에서 빠진다.
- [ ] `docs/constitution/operations.md`의 릴리스 절(이미지 셋의 digest, 번호 태그 확인, "이 저장소에서 agent-os와 다른 것")과 `docs/constitution/tech.md`의 컨테이너·레지스트리·점검 도구 칸을 셋으로 고치고 `docs/constitution/README.md`의 규칙대로 헌법 버전을 올린다. `.scratch/plan-head.md`의 `deploy/images/` 줄과 용어집(`GLOSSARY.md`)의 "릴리스" 풀이(지금은 "검색 서버와 작업자의 이미지 … 를 함께 밖으로 내는 단위"다)도 관리자 페이지 이미지를 넣어 고친다. 이 티켓이 병합되는 순간부터 릴리스가 이미지 셋을 내기 때문이다(용어집의 "단독 compose" 풀이는 22가 고친다). 넷 모두 고칠 글을 사용자에게 보이고 승인을 받은 뒤에 고친다. 커밋 전에 `tools/sibling_overlap.py`로 형제 브랜치와 버전이 겹치는지 본다.
- [ ] `.claude/skills/next-session/merge.md`의 출시 PR 전제 확인에 Docker Hub 저장소 `rag-engine-admin`을 더한다. 이 티켓을 닫기 전에 사용자에게 그 저장소를 만들었는지 확인받는다(명세 "릴리스와 제품 변경의 범위"). 없으면 첫 릴리스가 올리는 단계에서 실패한다.
- [ ] "이미지 둘", "두 이미지", 서버와 작업자 "둘을 짓는다"로 저장소를 다시 찾아, 이 티켓이 바꾼 사실을 적은 글에 남은 것이 없는지 본다(`CLAUDE.md` 작업 규약 4, 명세 Further Notes "낡게 될 문장을 찾은 자리"). 고치는 것은 릴리스나 bake가 짓는 이미지의 수를 말하는 문장이다. 줄이 갈리거나 말이 달라 세 말로 찾지 못하는 꼴이 있으므로 `deploy/images`와 `bake`로도 찾는다(`README.md`의 이미지 짓기 절과 폴더 지도의 `deploy/images/` 줄 "둘을 한 번에 짓는 bake 설정", `ci.yml`의 `image` 잡 주석, `release.yml`, `docker-bake.hcl`, `tools/release_ci.py`의 독스트링, `deploy/images/Dockerfile`의 "docker-bake.hcl 이 두 이미지를 한 번에 짓는다"가 그 예다). 같은 말이라도 뜻이 다른 문장은 참으로 남는다. 파이썬 `Dockerfile` 하나가 짓는 서버와 작업자 둘을 말하는 문장(그 파일의 "두 이미지는 내용물이 같고", "두 이미지가 함께 쓰는 바탕"), 시험용으로 지은 이미지와 올린 이미지 둘을 견주는 `operations.md`의 "두 이미지의 설정 해시"가 그렇다. 단독 compose와 그 안내, `ci.yml`의 `standalone` 잡 주석의 문장은 22가 고친다.
- [ ] 검사 넷과 웹 검사가 초록이고, `docker buildx bake -f deploy/images/docker-bake.hcl --load`가 셋을 짓는다.
