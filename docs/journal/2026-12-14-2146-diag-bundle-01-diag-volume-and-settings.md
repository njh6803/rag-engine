# diag-bundle 01: 진단 묶음 볼륨과 새 설정 둘(RAG_DIAG_DIR, RAG_ADMIN_PAGE_URL)을 단독 compose와 서버 이미지에 더한다 · 2026-12-14

`diag-bundle` 티켓 묶음의 첫 티켓(`.scratch/diag-bundle/issues/01-diag-volume-and-settings.md`)을 `/implement`로 구현한 세션의 기록이다(Sonnet 5.5 / high). 브랜치는 `feature/01-diag-volume-and-settings`이고 작업은 같은 이름의 워크트리에서 했다. 일이 일어난 차례대로 절을 덧붙인다.

## 준비

- 주 체크아웃에서 시작해 지시문대로 세션 제목을 브랜치 이름으로 바꾸고 `tidy-checkouts`를 먼저 돌았다. 루트 dev를 `c8019d5`에서 `08591a0`(PR 192의 병합)으로 당겼고, 병합된 워크트리 `diag-bundle-spec`과 브랜치 `docs/diag-bundle-spec`을 지웠다(쉬는 세션의 프로세스를 `end-holders`로 끝낸 뒤였다). 사람에게 넘길 것은 두 가지로, 워크트리 `14-reindex-version-switch`(병합된 PR의 머리와 브랜치 끝이 다르다)와 등록 없는 폴더 `02-release-info-route`(`.git`이 있다. 나란히 도는 티켓 02 세션이 방금 만든 워크트리로 보인다)다. 답을 기다리지 않고 이 티켓을 이었다. `.tidy-trash`에는 다른 체크아웃의 python.exe(pid 80700)가 쥔 `.venv`가 둘 남았다. 그 프로세스가 끝난 뒤의 정리가 다시 비운다.
- 지시문이 넘긴 일 둘을 했다. (1) 대기열 `coderabbit-limit-leaves-reflect-commit-unreviewed`의 승인 줄에 PR 192의 회차를 더했다(처음에는 6회차로 적었고 dev를 합치는 사이 9회차가 되었다. 아래 "봇 2회차" 뒤의 합치기를 본다). (2) PR 192의 봇 2회차를 `2026-12-14-1839-diag-bundle-tickets.md`의 새 절 "봇 2회차(fd766bd)"에 적었다. 두 사실은 `gh api`로 시각과 요약 댓글이 본 범위와 스레드의 해결 상태를 다시 읽어 맞췄다. 한도에 걸렸다는 답의 글은 다시 읽지 못했다.

## 한 일

- 단독 compose(`deploy/standalone/compose.yaml`)에 볼륨 `diag`를 더하고 서버 서비스의 `/diag`에만 붙였다. 서버 서비스는 `RAG_DIAG_DIR: /diag`와 `RAG_ADMIN_PAGE_URL: http://admin:3000`도 받는다. 두 값은 compose가 정하는 값이라 운영자가 `.env`에 적는 값은 늘지 않는다.
- 서버 이미지(`deploy/images/Dockerfile`)가 `/diag`를 사용자 번호 10001의 것으로 만든다. 파일 저장소와 백업 폴더를 만드는 줄에 함께 넣었다.
- 설정(`src/rag_engine/adapters/settings.py`)에 `diag_dir`(경로)과 `admin_page_url`(글자)을 선택 설정으로 더했다. 빈 값 처리기도 둘을 덮는다. 처리기에 넣지 않으면 `RAG_DIAG_DIR=`(빈 값)이 `Path('.')`, 곧 현재 폴더가 된다.
- 정합 시험(`tests/tools/test_deploy_guide.py`)에 "진단 묶음 볼륨" 줄과 변이 열둘(구현 때 열, 셀프 리뷰 반영 때 둘)을 더했다. compose의 마운트와 설정값, 볼륨 선언과 주석, 관리자 페이지 주소와 포트, 이미지의 폴더 만들기와 소유자, 그리고 `diag`가 `data`, `backups`와 다른 볼륨인지를 본다.
- 업그레이드 원고 `docs/release-notes/upgrade/diag-bundle-volume.md`를 실었다. 새 `compose.yaml`로 바꿔야 한다는 것만 적고, 아직 dev에 없는 `diag` 명령과 시스템 화면은 적지 않았다.

## 검증

- 설정과 정합 시험 100개 초록. 설정 시험의 "비워 주면 없는 것" 줄은 구현 전 빨강이 속성 오류일 뿐이라, 변이 표 `.scratch/diag-bundle/probes/diag_volume_mutations.toml`로 지키는 코드에서 빨강을 따로 봤다. 기준선 초록(86 passed) 뒤 변이 셋이 모두 기대한 빨강이었다.
- 이미지와 볼륨을 손으로 확인했다. 서버·작업자 이미지의 `/diag`는 `10001:10001 755`이고, 새 볼륨을 붙인 `/diag`에서 사용자 10001이 파일을 만들었다. 이미지에 없는 경로에 붙인 대조 볼륨은 `0:0 755`라 쓰기가 막혔다.
- 단독 compose 시험은 이 브랜치에서 한 번도 한꺼번에 초록이 되지 못했다(전체 세 번, 세 시험만 가려 한 번). 죽인 뒤 복구 시험 하나만 혼자 돌린 한 번은 통과했다. 서버를 죽인 뒤 복구 시험은 다른 시험과 함께 돈 네 번 모두 15초 상한을 넘겨 빨갰고(24.7초, 26.3초 등), 혼자 돌린 한 번만 통과했다. 같은 세 시험을 이 변경이 없는 `origin/dev`에서 가려 돌린 두 번 가운데 첫 번째는 통과했고 두 번째는 같은 시험이 19.0초로 빨갰다. 그래서 이 시험이 다른 시험과 함께 돌 때 상한을 넘기는 일은 이 변경 없이도 난다. 다만 횟수가 적어 이 변경이 빈도를 바꾸지 않았다고는 말하지 못한다. 그 밖의 실패(TLS 핸드셰이크 시간 초과, 복원 순위의 동점 순서, 옛 주소, 브라우저 장면)는 실행마다 달랐고 각각 한 번은 통과했다. 새 스택에서 단독으로 복구 초를 돌려 본 값은 이 브랜치가 5.6~9.9초, 기준선이 7.7~10.9초였고 함께 돌 때의 값과 조건이 달라 견줄 수 없다. 원인을 밝힌 것은 아니고 티켓 `## Comments`에 그대로 적었다.

## 셀프 리뷰 (`/code-review`, base `08591a0`, 파일 9개와 미추적 3개, 커밋 0개)

표준 축(sonnet/high)과 명세 축을 나란히 돌렸다. Critical은 없었다.

고친 것:

- Major, 표준 축: `deploy/images/Dockerfile` 주석이 손으로 본 `/diag` 확인을 "쟀다"고 적었다. `docs/agents/issue-tracker.md`의 프로브와 근거 절은 "쟀다"를 커밋한 프로브가 다시 내는 값에만 쓰게 한다. 티켓 01이 손으로 봤고 그 명령과 결과는 티켓의 Comments에 있다는 문장으로 고쳤다. 같은 지적대로 티켓 Comments에 빠져 있던 친 명령(`stat`, `touch`, 대조 볼륨)을 명령과 출력째로 다시 쳐서 실었다.
- Minor, 표준 축과 명세 축: 티켓 Comments와 이 일지가 복구 초를 "쟀다"고 쓰고 "이 변경이 복구를 늦추지는 않았다"고 단정했다. "어림"과 "일회용 스크립트로 돌려 보았다"로 낮췄고, 빨갰던 회차의 24.7초와 26.3초는 그 값과 다른 스택에서 나와 견줄 수 없다고 적었다.
- Minor, 명세 축: compose 25행 주석의 "이 다섯에 둘을 더"가 닫힌 서술인데 서버 서비스는 `RAG_ALLOWED_HOSTS`도 따로 정한다. 서버 서비스가 이 다섯 밖의 값(`RAG_ALLOWED_HOSTS`, 그리고 서버만 받는 둘)도 자기 environment에서 정한다는 문장으로 고쳤다.
- Minor, 표준 축: compose 주석이 아직 dev에 없는 `diag create` 명령 이름을 가리켰다. "`docker compose run … server …` 명령도 같은 값을 받는다"로 고쳤다.
- Minor, 표준 축: 업그레이드 원고의 "바뀌는 곳은 셋" 가운데 셋째(서버 이미지)는 `compose.yaml`이 아니다. 앞의 둘은 `compose.yaml`에, 셋째는 서버 이미지에 있다고 풀었다.
- Minor, 표준 축: 볼륨이 서로 다르다는 검사와 관리자 페이지 포트 검사에 단독 변이가 없었다. 변이 둘(`data:/data`를 `diag:/data`로, 관리자 페이지 점검 줄의 3000을 3001로)을 더해 열둘이 되었다.
- Minor, 명세 축: 프로브 폴더 `README.md`의 표에 `diag_volume_mutations.toml` 줄이 없었다. 줄을 더했다. 명세가 근거로 드는 측정이 아니라 티켓의 시험이 지키는 것을 확인한 표라고 적었다.
- Nit, 명세 축: 정합 검사의 독스트링이 관리자 페이지 주소와 포트 검사를 말하지 않았다. 문장을 더했다.
- 명세 축: 업그레이드 원고가 옛 `compose.yaml`로 이미지 번호만 올려도 뜬다고 쓴 것은 손으로 돌려 본 것이 아니었다. 티켓 Comments의 6번 항목에 설정 시험과 `src/`에서 두 설정을 읽는 곳이 `settings.py`뿐이라는 코드 읽기가 근거라고 적었다.

남긴 것과 이유:

- 시험 이름 `test_진단_묶음_설정은_비워_주어도_없는_것으로_읽고_시작한다`가 `Settings()`를 만들기만 한다는 지적(Minor): 같은 파일의 선례가 "기동이 거부되지 않는다"를 `Settings()` 생성으로 본다. 그대로 둔다.
- smell 셋(관리자 페이지 검사가 볼륨 검사 함수에 들어 있는 이름, 정규식 셋의 같은 모양, `"http://admin:3000"`의 인라인): 한 줄짜리 정규식 셋을 뽑으면 줄이는 것보다 읽는 길이 늘고, 값은 한 함수 안의 지역 변수라 그대로 둔다. 이름은 독스트링으로 풀었다.
- 최상위 `diag:` 선언이 다른 볼륨 이름을 가리키는 경우를 못 거른다는 지적(Nit): 검사가 `diag: {}`와 정확히 같은 줄만 받으므로 `name:`을 단 선언은 이미 걸린다.
- 공백 한 칸(`RAG_DIAG_DIR=" "`)이 `Path(' ')`가 되는 것(참고): 주석은 빈 값만 말한다. 그대로 둔다.

명세 축이 짚은 (c)의 2번과 3번(죽인 뒤 복구 시험이 이 브랜치의 같이 돈 실행 모두에서 빨갰다는 것, 네 번 돌렸다는 말과 표가 맞지 않는다는 것)은 맞았다. 기준선을 한 번 더 돌렸더니 이 변경이 없는 `origin/dev`에서도 같은 시험이 19.0초로 빨갰다. 티켓 Comments의 4번 절과 위 검증 절을 그 결과대로 고쳤다. 명세 축의 지적이 없었다면 "회차마다 다른 시험에서 났다"는 문장이 남을 뻔했다.

## PR 직전 리뷰 (`coderabbit-review`, CodeRabbit CLI 0.7.5)

CLI가 끝까지 돌아 `review_completed`로 끝났고 지적은 0건이었다(`Seat: not assigned`, Plan: Free). 미추적 셋을 포함해 13개 파일을 봤다. 에이전트가 직접 본 것은 Minor 둘과 Nit 셋이다.

고친 것:

- Minor: 이 일지 검증 절의 괄호가 통과한 "혼자 한 번"까지 세어 모호했다. 괄호에서 빼고 따로 적었다.
- Minor: 티켓 Comments가 복구 초 비교를 "여러 번"이라고만 적었다. 스택마다 여덟 번씩이고 값을 모두 적었다(이 브랜치 9.9, 9.4, 9.3, 6.2, 6.2, 5.8, 5.6, 6.6초, 기준선 10.9, 7.9, 7.7, 7.7, 9.1, 8.0, 9.8, 9.3초).

남긴 것과 이유:

- 공백 한 칸 값(`RAG_DIAG_DIR=" "`)이 `' '`로 읽히는 것(Nit): 위 셀프 리뷰에서 남긴 항목과 같다.
- `/diag`가 작업자 이미지에도 생기는 것(Nit): 주석이 밝혔고 무해하다.
- `deploy/standalone/README.md`의 볼륨 목록에 `rag-engine_diag`가 없는 것(Nit): 티켓이 설치 안내를 15번 티켓 몫으로 미뤘다.

밀어 본 주장 넷(빈 값은 None, 변이 열둘이 각각 걸린다, 티켓과 일지의 시험 결과 서술이 어긋나지 않는다, 원고의 볼륨 이름과 명령)은 모두 성립했다.

## 커밋과 PR

- 첫 커밋 시도는 커밋 훅 `check-mutations`가 막았다. 변이 표의 `expect_output` 표지 둘(`Path('.')`, `Path('/diag')`)이 pytest의 단언 풀이 줄에 흔한 호출 한 토막 꼴이라 고른 단언이 빨개졌다는 표지가 못 된다는 것이다(대기열 579의 규칙). 변이를 손으로 넣어 실제 실패 출력을 보고 `('.') is None`, `('/diag') is None`으로 바꿨다. 윈도의 `WindowsPath`와 리눅스의 `PosixPath`가 모두 이 꼴로 끝나 플랫폼에 기대지 않는다. 인용 대조의 경고 넷도 따옴표를 떼어 고쳤다.
- 커밋 `e1dc8c5`를 만들고 `origin/dev`를 합쳤다. 그 사이 티켓 02(#194)와 group-kb 명세(#193)가 dev에 들어와, 두 번 합쳤다. 두 번째 합침은 대기열 항목 `coderabbit-limit-leaves-reflect-commit-unreviewed`의 승인 줄에서 충돌했다. PR 193이 같은 줄에 6회차를 더했기 때문이다. 그때는 PR 192를 6회차, PR 193을 7회차로 이어 붙였다. 그 뒤 PR 195와 PR 197이 같은 줄에 7회차와 8회차를 더해 한 번 더 충돌했고, 그 풀이는 "봇 2회차" 뒤의 "dev를 다시 합침" 절에 있다.
- 합치며 스크립트의 `write_text`가 윈도에서 파일의 줄 끝을 CRLF로 바꾼 것을 훅이 알렸다. 바이트로 LF를 되돌렸고 `check_line_separators.py`가 통과했다.
- PR 196을 열었다(base `dev`, 제목에 느낌표). 지난 한 시간 안에 이 저장소의 CodeRabbit 리뷰가 없어(마지막은 16:44Z, PR 195) 바로 `@coderabbitai review`를 요청했다.

## 봇 1회차 (`fe080bb`)

- claude-review는 지적이 없었다.
- CodeRabbit(첫 회차)은 Minor 하나를 냈다. 업그레이드 원고의 `docker compose up -d --wait`가 설치 때 `-p`나 `COMPOSE_PROJECT_NAME`으로 정한 프로젝트 이름을 따르지 않으면 기존 설치가 아니라 새 프로젝트를 만든다는 지적이다. 맞는 지적이고 한 문장으로 고칠 수 있어 반영했다. 원고에 같은 이름을 붙여 올린다는 문장과, 이름이 다르면 볼륨이 따로 생기고 기존 프록시가 포트를 쥐면 새 프록시가 뜨지 않는다는 문장을 더했다.

## 봇 2회차 (`44c1dba`)

첫 회차의 반영과 회고를 푸시하고 지난 한 시간 안에 이 저장소의 CodeRabbit 리뷰가 없어(마지막은 17:57Z) 바로 `@coderabbitai review`를 요청했다. 한도에 걸리지 않았고 19:22Z에 리뷰가 왔다.

- claude-review는 지적이 없었다.
- CodeRabbit은 Minor 하나를 냈다(`tests/tools/test_deploy_guide.py` 1049행 근처). 관리자 페이지 검사가 건강 확인 주소만 보므로 `deploy/images/admin.Dockerfile`의 수신 포트만 3001로 바꿔도 통과한다는 지적이다. 지적의 설명을 옮긴 것이고 직접 바꿔 보지는 않았다. 둘째 회차부터는 Critical과 Major만 반영하므로(`merge.md`) 반영하지 않고 남긴다.
- CI의 `python` 잡이 시험 둘로 빨갰고(7542개 통과, 2개 실패) 그 탓에 필수 검사 `verify`도 빨갰다. 두 시험 모두 이 변경이 건드린 파일(compose, Dockerfile, `settings.py`, 정합 시험)과 닿지 않는다.
  - `tests/server/test_admin_release.py::test_응답의_값과_차례가_version_명령의_출력과_같다`: `version` 명령의 출력 첫 줄이 `rag-engine 0.0.0`이 아니라 서버의 요청 로그 한 줄(`GET /api/v1/admin/release`, 상태 200)이었다. 시험이 요청을 보낸 뒤 서버의 로그가 늦게 찍혀 `capsys`가 받은 것으로 보인다(어림. 원인을 재 보지는 않았다). 티켓 02(PR 194)가 dev에 더한 시험이다.
  - `tests/tools/test_hook_push_behind_main.py::test_dev의_유무를_조회하다_시간을_넘기면_재지_않는다`: 조회가 시간을 넘긴 뒤 기준이 `None`이어야 하는데 `dev`였다. 시간 단언이라 부하에 약한 종류로 보인다(어림).
- 같은 헤드에서 실패한 잡만 다시 돌렸다(`gh run rerun --failed`). 일지 푸시(`ecd5085`)의 CI에서는 `test_hook_push_behind_main.py`의 시간 단언이 통과했고 `test_admin_release.py`의 시험만 다시 빨갰다(7543개 통과, 1개 실패). dev의 `cf40271` CI도 같은 시험 하나로 빨갰으므로 이 변경이 낸 실패가 아니다. 이 PR을 `verify` 우회 없이 병합하려고 시험만 고치는 PR 198을 별도 세션이 열었다.

## dev를 다시 합침 (PR 198 병합 뒤, `b84c824`)

- PR 198(`fix: 버전 시험의 로그 섞임을 막는다`)이 dev에 병합됐다(병합 커밋 `b84c824`). 원인은 그 세션의 보고로는 시험과 uvicorn 서버가 한 프로세스에 있어, 서버가 응답을 보낸 뒤에 찍는 `http_request` 로그 줄이 `--version` 출력의 첫 줄로 섞이는 것이었다. 그 세션은 제품 코드의 로그 직전에 임시로 0.005초 지연을 넣어 고치기 전 시험이 CI와 같은 `명령의 첫 줄이 다르다`로 빨개지는 것을 보았다고 보고했다(그 세션의 보고이고 이 세션이 다시 재 보지는 않았다).
- `origin/dev`를 합치니 충돌 둘이 났다. 프로브 폴더 `README.md`의 표에서는 03의 `httpx-resolve` 줄과 이 티켓의 `diag_volume_mutations.toml` 줄이 맞부딪쳤다. 두 줄을 모두 남겼다(예상한 충돌이다).
- 대기열 `coderabbit-limit-leaves-reflect-commit-unreviewed`의 승인 줄이 다시 충돌했다. dev에는 그 사이 PR 193(6회차), PR 195(7회차), PR 197(8회차)이 차례로 들어와 있었다. 다른 PR의 일지가 그 회차를 이미 가리키고 있어 번호를 다시 매기지 않고, PR 192의 사건을 9회차로 뒤에 붙였다(사건의 시각은 PR 193보다 앞서지만 이 PR이 dev에 더 늦게 들어온다). 앞서 이 일지와 `2026-12-14-1839-diag-bundle-tickets.md`에 6회차라고 적은 문장은 이 결과에 맞게 고쳤다.
- 같은 줄이 이 PR에서만 두 번째로 충돌했다. 대기열 `queue-round-collision-after-expiry`에 4회차를 더했다.
- 합치기 커밋의 첫 시도는 pre-commit의 pytest가 2531.67초 끝에 시험 여덟 개 실패(7593개 통과)로 막았다. `tests/server/test_admin_dashboard.py` 셋, `tests/contract/test_read_tools.py` 하나, `test_search_complete.py` 셋, `test_search_min_score.py` 하나이고, 출력에서 사유를 읽은 것은 `httpx.ReadTimeout` 몇 건이다. 여덟 모두의 사유를 읽지는 않았다. 이 변경은 대시보드, 검색, 읽기 도구를 건드리지 않았고 그 시험들은 dev에서 온 코드의 것이다. 이 PC에서 다른 세션이 여럿 돌고 있었다. 열린 대기열 `server-test-readtimeout-under-load`에 6회차로 더했다(이 항목은 chore 배치 조건이 이미 찼다). 같은 커밋을 다시 시도한다. 다시 시도한 커밋은 통과해 `609bd5f`가 되었고, 그 헤드의 CI는 `python`과 `verify`를 포함해 모두 초록이었다. 앞 헤드에서 빨갰던 `test_admin_release.py`의 시험이 PR 198 뒤 초록이 되었다.

## 봇 3회차 (`609bd5f`)

dev를 합친 푸시를 CodeRabbit이 건너뛰어(수동 리뷰 필요 표시) `@coderabbitai review`를 다시 남겼고 한도에 걸리지 않았다. claude-review는 지적이 없었다. CodeRabbit은 Minor 둘을 냈다. 셋째 회차라 Critical과 Major만 반영한다는 규칙으로는 둘 다 남기는 지적인데, 첫째는 내 기록이 틀린 것이라 고쳤다.

- 대기열 항목 `queue-round-collision-after-expiry`의 승인 줄이 다른 항목의 7회차, 8회차, 9회차를 적어, `tools/queue_open_rows.py`가 이 항목을 4회차가 아니라 9회차로 센다는 지적이다. 이 도구로 그 항목을 찾아 보니 정말 9회차로 나왔다. 승인 줄에서 다른 항목의 회차 수를 걷어 4회차로 세게 했다. 이 지적이 없었다면 다섯 번째 전에 chore 계기로 잘못 세어졌을 것이다.
- `tests/tools/test_deploy_guide.py`: 작업자에 `type: volume`, `source: diag`, `target: /diag`로 쓴 긴 형식의 마운트를 붙이면 정규식이 세지 못해 서버 전용 조건을 어긴 compose가 통과한다는 지적이다. 지적의 설명을 옮긴 것이고 직접 해 보지는 않았다. 셋째 회차라 반영하지 않고 남긴다. 이 변경이 지키는 것은 짧은 형식(`diag:/diag`)이다.

## 회고

후보 여섯을 냈다. 판정은 승인 셋, 기각 둘, 일지에만 남김 하나이고 넘긴 것은 없다. 만료할 항목은 없었다(`tools/queue_open_rows.py`가 "만료할 항목: (없음)"을 냈다. 비었으니 `--ref origin/dev`로 다시 돌려 교집합을 낼 일도 없다). 항목 찾기는 낱말 열두어 개로 `--search`를 여러 번 쳤고, 같은 일로 보인 항목은 파일을 열어 처방까지 대 봤다.

승인(모두 회차를 세는 것이라 이 세션에서 반영하지 않고 대기열에 둔다):

- **변이 표의 표지가 새 표의 첫 커밋에서야 거부됐다.** 첫 커밋 시도에서 전체 pytest(1254.5초)가 든 `parallel-checks`가 다 돈 뒤에야 `mutation tables`(`check-mutations`)가 새 표의 `expect_output` 표지 둘을 호출 한 토막 꼴이라며 막았다. 열린 `precommit-mutations-after-tests`가 이미 처방한 사건(훅 순서)이라 그 항목의 승인 줄에 15회차를 더했다. 같은 사건을 표지 쪽에서 푸는 `mutate-check-new-table-marker-quality`는 닫혀 있고 이 세션의 사건은 그 처방이 막는 길과 다르다(표지 품질은 `--staged`에서만 보인다). 처방은 그대로 훅 순서이고 chore 배치 조건에 이미 들어 있다.
- **Git Bash가 컨테이너 안 경로를 윈도 경로로 바꿨다.** 서버 이미지의 `/data`, `/backups`, `/diag` 소유자를 보려고 친 `docker run … stat /data …`가 실패했다. 열린 `docker-msys-path-conversion`이 이미 처방한 사건이라 그 항목의 승인 줄에 2회차를 더했다(더하는 것이라 다섯 번째에 반영한다).
- **나란히 병합되는 두 PR이 같은 승인 줄에서 충돌했다.** PR 192(내 쪽)와 PR 193이 `coderabbit-limit-leaves-reflect-commit-unreviewed`의 승인 줄에 6회차를 더했고, 뒤에 합치는 쪽(이 PR)이 한 줄을 손으로 이어 붙였다. 같은 줄이 PR 195와 PR 197의 회차 때문에 두 번째로 충돌했다(아래 "dev를 다시 합침" 절). 같은 사건을 다룬 `queue-round-collision-in-parallel-prs`는 2회차에서 2026-12-10에 만료했다. 만료한 항목에서 이어 새 항목 `queue-round-collision-after-expiry`를 쓰고 승인 줄에 `queue-round-collision-in-parallel-prs의 3회차`로 적었다. 처방은 그 항목과 같다. 이 세션의 일지가 남기지 않은 것은 `tools/sibling_overlap.py`가 PR 193이 병합되기 전에 이 충돌을 미리 알렸는지다(PR을 열기 전에 쳤고 그때는 PR 193이 열려 있지 않았을 수 있다. 쳤을 때의 출력을 남기지 않아 알지 못한다).

기각:

- **손으로 본 것을 "쟀다"고 적은 문장(Dockerfile 주석, 티켓 Comments, 이 일지)과 시험 흔들림을 단정한 문장.** 표준 축과 명세 축이 둘 다 잡았고, `docs/agents/issue-tracker.md`의 프로브와 근거 절과 `code-review`의 주장 검증 7번이 겨냥하는 기준이다. 리뷰가 제 몫을 한 것이라 회차를 세지 않고, 검사로 옮길 수 있는 꼴(커밋한 프로브를 가리키는지 코드로 가르는 것)도 아니라서 기각이다.
- **스크립트의 `write_text`가 윈도에서 줄 끝을 CRLF로 바꿨다.** 합치는 도중 Bash 뒤의 훅(`tools/hook_line_separators.py`)이 그 자리에서 알렸고 바이트로 LF를 되돌렸다. 이미 있는 훅이 막은 것이라 기각이다. 훅이 놓치는 갈래(홀로 선 CR)는 열린 `lone-cr-from-script-found-at-commit`이 다룬다.

일지에만 남김:

- **단독 compose의 "서버를 죽인 뒤 15초 안에 복구" 시험이 다른 시험과 함께 돌 때 상한을 넘겼다**(이 브랜치 네 번, 변경 없는 `origin/dev` 두 번 가운데 한 번 19.0초). 부하에서 시간 단언이 빨개지는 종류라 닫힌 `load-sensitive-time-tests`가 받아들이기로 한 종류다. 그 항목의 규칙대로 새 사례는 대기열에 잇지 않고 위 검증 절과 티켓 `## Comments` 4번 절에만 적는다.

## 다음

- **이 티켓(01)은 PR 196의 병합으로 닫힌다.** 병합한 뒤 `git fetch origin`으로 `origin/dev`를 받아 `.scratch/plan.md`와 `git log origin/dev`로 03(접속 확인 포트, 나란히 도는 다른 세션)의 병합 상태를 본다.
- **다음 티켓은 04**(`.scratch/diag-bundle/issues/04-bundle-folder-and-diag-list-delete.md`, `ready-for-agent`, `Blocked by`는 01뿐). 시작 프롬프트는 `/implement .scratch/diag-bundle/issues/04-bundle-folder-and-diag-list-delete.md`, 새 세션, `Sonnet 5.5 / high`다. 05는 02, 03, 04가 모두 병합된 뒤에 열린다. 04의 `Blocked by`는 01뿐이라 03이 아직 병합 전이어도 04를 열 수 있다.
- **이 티켓이 04에 넘기는 것.** 서버 컨테이너에 `/diag`가 있고 `RAG_DIAG_DIR=/diag`가 설정으로 읽힌다(`Settings.diag_dir`, 비어 있으면 `None`). 04는 설정이 없는 경우를 묶음 폴더를 쓸 수 없다고 보는 넷 가운데 하나로 다룬다(티켓 04의 수용 기준). 서버 이미지가 `/diag`를 사용자 10001의 것으로 만들어 두므로 04는 폴더 권한을 다시 맞추지 않는다.
- **이 티켓이 05에 넘기는 것.** 서버 서비스는 `RAG_ADMIN_PAGE_URL=http://admin:3000`도 받는다(`Settings.admin_page_url`). 관리자 페이지에 닿아 보는 일은 이 값을 쓴다.
- **합치기에서 볼 곳.** 03 세션도 프로브 폴더의 `README.md`(`.scratch/diag-bundle/probes/README.md`)를 고치므로 먼저 병합되는 쪽의 표에 줄이 더해져 뒤에 병합하는 쪽이 그 표에서 충돌할 수 있다. 두 줄을 모두 남긴다.
- **설치 안내(`deploy/standalone/README.md`)의 볼륨 목록에 `diag`는 아직 없다.** 티켓 01이 15번 티켓 몫으로 미뤘다. 04나 05 세션이 먼저 고치지 않는다.
- **단독 compose 시험의 흔들림.** 위 검증 절의 사례는 원인을 밝히지 않았다. 다음 티켓이 단독 compose 시험을 손으로 돌릴 때 같은 시험이 빨개도 이 티켓의 변경 탓으로 단정하지 않고 티켓 01의 Comments 4번 절과 견준다.
- **대기열.** 회고가 둘의 회차를 더하고 하나를 새로 썼다(위 회고 절). `precommit-mutations-after-tests`는 15회차(chore 배치 조건), `docker-msys-path-conversion`은 2회차이고, 새 항목 `queue-round-collision-after-expiry`는 만료한 항목에서 이어 3회차로 썼고, 이 PR이 dev를 다시 합치며 같은 줄에서 또 충돌해 4회차가 되었다. dev를 합친 뒤 `server-test-readtimeout-under-load`에도 6회차를 더했다(위 "dev를 다시 합침" 절). 앞의 것은 하네스를 바꾸는 일이라 이 기능의 PR에 싣지 않고 기능의 마지막 티켓 뒤 chore 배치로 둔다.
