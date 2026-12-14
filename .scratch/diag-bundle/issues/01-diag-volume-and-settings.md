# 01: 묶음 볼륨과 새 설정 둘

**What to build:** 운영자가 이 티켓이 든 배포 파일 묶음으로 단독 compose(이 서버만 설치할 때 쓰는 Docker Compose 구성)를 올리면, 진단 묶음(설치의 상태를 비밀 없이 모은 JSON 파일)을 둘 새 Docker 볼륨 `diag`가 생기고 서버 컨테이너의 `/diag`에 붙는다. 서버 이미지는 그 폴더를 서버 프로세스의 사용자(번호 10001)의 것으로 만들어 두어, 새 볼륨에 서버가 쓸 수 있다. 서버 컨테이너는 새 설정 둘을 받는다. 묶음 폴더의 경로 `RAG_DIAG_DIR`(`/diag`)과, 서버에서 관리자 페이지 컨테이너에 닿는 주소 `RAG_ADMIN_PAGE_URL`(`http://admin:3000`)이다. 둘 다 값이 없어도 서버가 뜨는 선택 설정이라, 이 티켓만으로는 화면이나 명령에서 달라지는 것이 없다. 볼륨이 하나 늘었으므로 업그레이드하는 운영자가 `compose.yaml`을 새것으로 바꿔야 한다는 것을 업그레이드 원고에 적는다(스토리 46, 47, 48의 바탕).

**Blocked by:** 없음(바로 시작할 수 있다)

**Status:** ready-for-agent

- [ ] 설정 둘을 더한다(명세 "설정"). `RAG_DIAG_DIR`은 묶음 폴더의 경로이고 `RAG_ADMIN_PAGE_URL`은 관리자 페이지 컨테이너 점검이 닿아 볼 주소다. 둘 다 기본값이 없는 선택 설정이고, 없어도 서버와 작업자와 준비 명령(`rag-engine migrate`)이 뜬다. 서버는 뜰 때 묶음 폴더를 보지 않는다(명세 "묶음 폴더가 없거나 쓸 수 없을 때"). 폴더를 보는 일은 04가 짓는다. 설정 시험은 선례 `tests/adapters/test_settings.py`를 따라 값이 없을 때 기동이 거부되지 않는 것을 본다.
- [ ] 단독 compose에 볼륨 `diag`를 더하고 서버 서비스의 `/diag`에만 붙인다. 작업자, 준비 명령, 관리자 페이지, 프록시에는 붙이지 않는다(명세 "이미지와 단독 compose"). 볼륨 절에 "진단 묶음을 두는 볼륨. 지워도 설치는 돌지만 만든 묶음을 모두 잃는다."는 주석을 단다.
- [ ] 단독 compose가 두 값(`RAG_DIAG_DIR: /diag`, `RAG_ADMIN_PAGE_URL: http://admin:3000`)을 서버 서비스에만 준다. 두 값은 compose가 정하고 `.env`의 값을 덮어쓴다. 지금 compose가 정하는 다섯 값과 같은 방식이다(명세 "설정"). `docker compose run … server rag-engine diag create`는 서버 서비스의 정의로 뜨므로 같은 값을 받는다. 운영자가 `.env`에 적는 값은 늘지 않는다.
- [ ] 서버 이미지가 `/diag` 폴더를 사용자 번호 10001의 것으로 만들어 둔다. 파일 저장소와 백업 폴더를 만드는 자리에서 함께 만든다. 만들어 두지 않으면 새 볼륨이 root의 것(`0:0 755`)으로 붙어 서버가 쓰지 못한다(명세 "이미지와 단독 compose". `/backups`로 잰 backup-upgrade 프로브 `standalone-bundle`의 값으로 미룬 것이라 `/diag` 자체는 이 티켓이 처음 본다). 관리자 페이지 이미지와 프록시 설정은 바꾸지 않는다.
- [ ] 정합 시험(명세 "정합 시험") 가운데 compose와 이미지에 관한 줄을 더한다. compose의 서버 서비스에 묶음 볼륨이 `/diag`로 붙고 `RAG_DIAG_DIR`이 같은 경로인지, 이미지를 짓는 파일이 그 폴더를 만드는지, 묶음 볼륨이 백업 볼륨(`backups`)과 데이터 볼륨(`data`)과 다른 볼륨인지 본다(스토리 47, 48). 복원 뒤의 묶음 목록을 따로 시험하지는 않는다. 볼륨이 다르다는 것이 그 전제다(명세 "정합 시험"). 선례는 `tests/tools/test_deploy_guide.py`와 `tests/tools/test_standalone_env.py`다. 설치 안내와 화면의 명령을 맞대는 줄은 15가 더한다.
- [ ] 업그레이드 원고 `docs/release-notes/upgrade/<이름>.md`를 싣는다(명세 "릴리스와 규약 문서"). 원고는 `compose.yaml`을 새 배포 파일 묶음의 것으로 바꿔야 한다는 것(볼륨 `diag`가 늘었다)만 적는다. 바꾸지 않은 설치에서 `diag` 명령과 시스템 화면이 무엇을 보이는지는 그것을 짓는 04와 13이 원고에 더한다. 처음부터 적으면 원고가 dev에 아직 없는 명령과 화면을 가리킨다. 백업 볼륨을 더한 원고가 선례다(`docs/release-notes/upgrade/backup-volume-and-schedule-table.md`). 쓰는 법은 `docs/constitution/operations.md`의 "릴리스 노트 원고"다.
- [ ] 이 티켓의 PR 제목에는 느낌표를 붙인다. 마이그레이션은 없지만 `compose.yaml`이 바뀐다(명세 "릴리스와 규약 문서", `docs/constitution/operations.md`).
- [ ] 단독 compose 시험은 dev로 가는 PR에서 돌지 않아 볼륨이나 이미지의 폴더를 빠뜨려도 초록이다. 그래서 이 티켓이 단독 compose 시험을 손으로 돌리고, 지은 서버 이미지에서 새 볼륨을 `/diag`에 붙여 사용자 번호 10001로 파일이 만들어지는지 본다. 친 명령과 결과를 이 티켓의 `## Comments`에 적는다.
- [ ] 검사 넷(테스트, 린트·서식, 타입 검사, 경계)이 초록이다. 원칙 II는 `tools/check_type_escapes.py`가 판정한다.
