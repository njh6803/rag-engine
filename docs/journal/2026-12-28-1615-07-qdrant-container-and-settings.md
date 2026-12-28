# 티켓 qdrant-search 07: Qdrant 컨테이너와 설정 (2026-12-28)

- 이 세션은 `open-session`이 연 것이 아니라 사람이 지시문을 손으로 붙여 넣은 것이다(첫 줄이 `다음 작업:`이었다). 앞 세션의 `open-session`이 왜 열지 못했거나 쓰이지 않았는지는 모른다(대기열 72).
- 워크트리 `07-qdrant-container-and-settings`는 이 세션 프로세스가 뜨기(16:14) 전인 16:08에 이미 만들어져 있었고, 커밋도 변경도 없어 그대로 이어 썼다. 누가 만들었는지는 모른다.

## 시험 수정의 허락

- 티켓이 허락한 시험 수정은 새 설정 둘의 준비 줄과 `tests/tools/test_deploy_guide.py`였다. 비밀 키를 진단 묶음에 "싣지 않음"으로 분류하면 `tests/app/test_diag_bundle_completeness.py`의 "싣지 않은 설정" 단언과 `tests/adapters/test_diag_settings.py`의 분류 목록, 칸 수(48에서 50), "싣지 않은 설정" 단언도 바뀐다. 사용자에게 두 파일의 기대값에 새 설정을 더해도 되는지 물었고 "더해도 됩니다"를 받았다(2026-12-28).

## 빨강 확인

- 구현 전에 새로 쓰거나 고친 시험 파일 아홉을 한 번 돌렸다(17:26, 20 실패, 136 통과, 102 오류, 수집 오류 1). 설정, 진단 분류, 완전성, 배포 안내, 이미지 digest 시험이 실패했고, 검사 러너 시험은 없는 이름의 import에서, `tests/test_test_qdrant.py`는 없는 픽스처에서 멈췄다.
- 오류 102 가운데 평가 도구 시험은 DB가 없어서다. `compose.test.yml`의 PostgreSQL이 55432를 Windows 예약 범위(55424-55523)에 막혀 뜨지 않았다. 그래서 평가 도구의 새 경우(`RAG_EVAL_QDRANT_URL`, `RAG_EVAL_QDRANT_API_KEY`가 없을 때)의 빨강은 이 실행에서 보지 못했다.
- 그 빨강은 커밋 전 확인에서 봤다. `REQUIRED_ENV`에서 새 두 이름을 뺀 채 평가 도구의 해당 시험을 돌리니 6건이 `KeyError`로 실패했고, 되돌렸다.

## 구현에서 정한 것

- 비밀 키는 보이는 ASCII 글자(공백 제외)만 받는다. 까닭을 적는 오류는 따로 만든 오류 유형 하나만 `load_settings`가 문장까지 옮기고, 그 문장은 입력 값을 담지 않는 고정 글이다.
- 검사 러너가 시험용 Qdrant의 준비를 보는 것은 `/readyz`의 200 응답이다. Docker의 포트 전달은 안쪽 서버가 없어도 연결을 받기 때문이다. 평문 소켓이라 `https` 주소는 받지 않는다.
- 시험용 포트는 56333, 평가용은 56334다. 개발 PC의 Windows 예약 범위를 피했다. 시험 DB의 55432는 예약 범위(55424-55523)에 걸려 이 세션은 45436에 따로 띄웠다.

## 커밋 전 확인

- ruff, pyright, import-linter가 초록이다.
- 고친 시험 파일과 `tests/tools` 전체의 pytest 4291개가 통과했고(10분 28초), `pnpm -C web verify`가 통과했다(단위 시험 2071개).
- 단독 compose 시험은 아직 돌리지 않았다.

## 셀프 리뷰: 표준 축 (base aa28ea14, 파일 30 + 미추적 5, 커밋 0)

- Major 1: 설치 안내와 compose 주석이 아직 없는 동작(서버와 작업자가 컬렉션을 만들고 Qdrant를 부른다)을 현재형으로 적었다.
- Major 2: `.pre-commit-config.yaml` 주석의 "DB가 닿으면 Docker가 없어도 된다"가 옛 전제다. `compose_up`이 서비스를 가리지 않아 Qdrant만 띄우려 해도 PostgreSQL을 55432에 함께 띄운다.
- Minor 3~7: 평가 환경 변수의 수를 옛 값으로 적은 자리(`tools/search_eval.py`, `tests/support/eval_world.py`, `tests/tools/conftest.py`), 시험의 불리언 매개변수, `_prepare`의 명령·조회 섞임, "못 보는 것"을 고정하지 않은 시험, CLI 시험이 까닭을 단언하지 않음.
- Nit: 오류에 싣는 것을 적은 독스트링, `compose.eval.yml`의 포트 설명, 업그레이드 원고의 "손댈 것은 셋", "검색용 사본". 냄새: `DatabaseNotReady` 이름, 데이터베이스 준비 함수와의 겹침.

## 셀프 리뷰: 명세 축 (Critical 0, Major 0, Minor 4, Nit 2)

- Minor 1: 설치 안내의 서버 메모리 절에 Qdrant가 없다(명세 "고칠 문서").
- Minor 2: 옛 전제가 남은 자리(`tools/search_eval.py`, `.pre-commit-config.yaml`, `next-session` 스킬의 Docker 갈래).
- Minor 3: 아직 없는 동작을 현재형으로 적었다(표준 축 Major 1과 같다).
- Minor 4: 러너가 Qdrant만 필요해도 compose 전체를 띄운다(표준 축 Major 2의 뒷부분과 같다).
- Nit 5~6: 단독 compose 시험 이름이 "root가"로 시작하지만 기본 사용자로 돈다. compose 주석의 "이미지에 curl 이 없어"는 근거가 없다.

## 셀프 리뷰 반영

- 고침: 아직 없는 동작을 적은 문장, `.pre-commit-config.yaml`과 `next-session`의 옛 전제, 서버 메모리 절(ADR 0046의 손으로 본 값), 러너가 Qdrant만 띄우는 길(`compose_up_qdrant`, 새 시험), 평가 환경 변수의 수, 시험의 불리언 매개변수, "못 보는 것" 시험 둘, CLI 시험의 까닭 단언, 단독 compose 시험 이름, curl 주석, 그 밖의 Nit.
- 남김: `_prepare`가 출력하고 성공을 돌려주는 것(러너의 `run`과 같은 모양), `DatabaseNotReady`라는 이름과 데이터베이스 준비 함수와의 겹침(이름을 바꾸면 허락받지 않은 기존 시험을 고쳐야 한다), 업그레이드 원고에 "아직 검색에 쓰지 않는다"를 더하는 것(뒤 티켓이 같은 릴리스에 실리면 거짓이 된다).
- 새 러너 시험(`qdrant` 서비스만 띄운다)은 구현 전 실패를 돌려 보지 않았다.
- 커밋 전에 가벼운 정적 검사를 따로 돌렸더니 `tools/mutate.py --staged`가 `.scratch/diag-bundle/probes/diag_admin_page_mutations.toml`의 원문 둘이 깨졌다고 냈다(`diag_settings.py`의 목록을 여러 줄로 바꿨다). 표의 원문을 새 모양으로 고쳤고, 그 변이를 돌려 보지는 않았다.
- 사용자 승인("그대로 고치세요")을 받아 헌법 `tech.md`의 테스트, 컨테이너, 레지스트리 칸과 버전 4.0.3, `.scratch/plan-head.md`의 검사 러너 문단과 목표 배치를 고치고 `.scratch/plan.md`를 다시 만들었다. `release.yml`의 "바깥 이미지" 주석에도 Qdrant를 더했다.

## PR 직전 리뷰(CodeRabbit CLI)

- 끝까지 돌았고 지적 4건이었다. 유효 1(Minor), 오탐 3.
- 고침: `prepare_test_database`의 기본 띄우기가 `compose.test.yml`의 서비스를 모두 띄워, 56333이 막힌 PC에서는 PostgreSQL만 필요해도 실패할 수 있었다. `postgres`만 띄우게 했다. 새 시험의 빨강과 초록을 보고 고쳤다.
- 오탐: 기존 `.env`에 칸을 더하라는 안내(업그레이드 원고가 적는다), 작업자가 Qdrant 준비를 기다려야 한다는 것(명세가 기다리지 않는다고 정했다), 준비 검사의 전체 마감(읽기마다 2초와 256바이트 제한이 있다).
- 티켓 상태를 `done`으로 바꿨다. 수용 기준의 칸은 단독 compose 시험과 CI 결과를 본 뒤에 체크한다.
- **pre-commit 첫 시도(리뷰 고침).** pytest `2 failed, 9337 passed`(1621초). `tests/server/test_backup_warnings.py`의 대시보드 GET 시험 둘이 `httpx.ReadTimeout`이었고, 파일만 따로 돌리면 통과했다. 서버에 요청을 보내는 `ReadTimeout`이라 열린 대기열 항목 `server-test-readtimeout-under-load`의 회차로 센다.
- **dev 병합 충돌(#299, eval-screen 22).** 설정·진단 묶음의 다섯 파일이 부딪혔고 합집합으로 풀었다. 비밀 설정 `qdrant_api_key`와 `judge_api_key`는 둘 다 싣지 않는 목록에, `qdrant_url`과 `judge_url`은 둘 다 호스트와 포트만 싣는 목록에 둔다. 설정 칸은 53개, 그대로 싣는 칸은 44개다. `.scratch/eval-screen/probes/llm_export_and_judge_settings_mutations.toml`의 원문 한 쌍을 새 코드에 맞췄고 그 변이를 돌려 보지는 않았다.

## 커밋 차례와 PR

- 무거운 실행은 중재 세션의 `[커밋 시작]` 신호를 받고 한 번씩 돌렸다. 01:05에는 "언제 시작할지 알려 달라"는 확인 메시지를 신호로 읽고 시작했다가, 바로 뒤에 온 대기 안내를 보고 1분 만에 멈췄다. `TaskStop` 뒤에 pytest 프로세스 셋이 남아 번호로 끝냈다.
- 리뷰 고침의 커밋 차례가 밀려, 첫 커밋과 `dev` 병합만 담은 초안 PR #301을 먼저 열어 CI를 돌렸다. `claude-review`는 초안을 건너뛴다.
- 커밋 `6a8287ad`의 pre-commit은 pytest 1372초, web 582초로 통과했다. 그 앞의 단독 실행은 215개가 통과했다.
- PR #301의 CI는 전부 통과했고 `claude-review`는 지적이 없었다. CodeRabbit 봇은 두 번 모두 이용 한도(`Review rate limited`)로 리뷰하지 않았다.

## 병합 전: dev 다시 합치기와 단독 compose 시험 (2026-12-29)

- `origin/dev`가 4커밋 앞서 있어(`fd27243`까지: core 22, core 23, eval-screen 27, harness cloud-session-setup-hook) 시험 전에 합쳤다. `.claude/skills/next-session/SKILL.md`의 "Docker 갈래" 문단 하나가 충돌했고, dev의 새 문단(클라우드 세션은 시작 훅이 Docker 데몬을 띄운다)에 Qdrant를 더하는 쪽으로 풀었다.
- 합친 작업 트리에서 `uv run pytest tests/standalone -q`를 돌려 48개가 모두 통과했다(36분 25초, 06:58~07:35). CI `standalone` 잡의 상한 115분 안이라 상한은 그대로 둔다. 시험이 띄운 컨테이너는 모두 내려갔다.

## 회고

후보 여덟. 승인 6, 기각 2, 넘김 0.

- 승인: 시험 DB의 55432가 예약 범위라 따로 띄웠다(사건 있음) → `test-db-port-excluded-by-windows` 16회차.
- 승인: 커밋의 pre-commit에서 서버 시험 둘이 `ReadTimeout` → `server-test-readtimeout-under-load` 15회차.
- 승인: 티켓이 허락한 시험 목록에 진단 분류 시험이 없었다 → `ticket-misses-tests-it-breaks` 2회차.
- 승인: `merge.md`가 Read 한도를 넘어 잘렸다 → `merge-md-exceeds-read-cap` 17회차.
- 승인: CodeRabbit CLI 보고를 받은 턴에 일지로 옮기지 않았다 → `review-report-journal-lag` 30회차.
- 승인: `TaskStop` 뒤에 pytest 프로세스가 남았다 → 새 항목 `taskstop-leaves-pytest-children` 1회차.
- 기각: 변이 표의 원문이 두 번 깨진 것(목록 모양 바꿈, `dev` 병합). pre-commit의 변이 표 검사가 그 자리에서 알렸다.
- 기각: 러너 고침이 Qdrant 쪽 호출만 고치고 PostgreSQL 쪽을 남긴 것. PR 직전 리뷰가 잡아 리뷰가 제 몫을 했고, 검사로 옮길 규칙이 없다.
- 만료: `design-screen-script-syntax-check`, `worktree-branch-tracks-base`.

## 다음

- `qdrant-search` 티켓 `08-search-copy-port-and-adapter`가 이 티켓으로 막힘이 풀렸다. `02`, `03`, `09`는 01이 끝나 이미 풀려 있고 다른 워크트리가 맡고 있다.
- PR #301을 병합한다. 단독 compose 시험의 결과는 PR에 적었고 티켓의 수용 기준 칸을 체크했다.
