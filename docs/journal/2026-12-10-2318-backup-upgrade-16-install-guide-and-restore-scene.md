# backup-upgrade 16: 설치 안내와 새 서버 복원 장면 · 2026-12-10

`backup-upgrade` 티켓 묶음의 마지막 티켓(`.scratch/backup-upgrade/issues/16-install-guide-and-restore-scene.md`)을 `/implement`로 구현한 세션의 기록이다(Sonnet 5.5). 브랜치는 `feature/16-install-guide-and-restore-scene`이고 기준은 `origin/dev`다.

## 한 것

- **설치 안내(`deploy/standalone/README.md`).**
  - 새 16절 "백업과 복원": 담는 것과 담지 않는 것(설치 폴더의 `.env`, `tls/`, `models/`), 예약으로 저절로 백업하기, 명령으로 만들기(출력 한 줄, 종료 코드 0·1·2, `dump_failed`의 까닭을 보려면 `backup create`를 터미널에서 돌리기), 꺼내기, 넣기, 같은 서버에 복원하는 차례, 새 서버에 복원하는 다섯 차례, 복원한 뒤 확인할 것, 백업 파일을 다루는 법을 적었다.
  - 5절에 "백업 예약 만들기", 11절에 `backups` 볼륨과 `docker compose down -v`가 백업 볼륨도 지운다는 경고, 14절에 다섯 단계 업그레이드와 되돌리기("업그레이드 전의 백업으로 되돌리기"), 백업 명령이 없던 릴리스에서 올릴 때의 볼륨 통째 뜨기와 되돌리기를 적었다. 옛 문장 "백업과 복원의 절차는 따로 정해 둘 일이라 이 안내에는 아직 없습니다."는 지웠다.
- **단독 compose 시험의 새 장면.** `test_새_서버에_복원하는_차례를_안내_그대로_밟으면_같은_질의에_같은_조각이_나온다`. 문서를 넣고 질의를 적어 둔 뒤 `backup create`(와 일부러 실패시킨 백업), `backup list`, 꺼내기, `down -v`, 데이터베이스를 띄우기 전의 복원(종료 코드 1), 데이터베이스만 띄우기, 넣기, `--yes` 복원, 모두 띄우기, 같은 질의의 같은 조각, 백업 전에 만든 운영자 계정으로 로그인, 꺼진 예약과 멈춘 원천을 밟는다. 안내의 명령은 이 파일 위쪽의 최상위 `Final` 상수 열두 개이고 장면이 그 상수로 친다.
- **설치 안내 정합 시험(`tests/tools/test_deploy_guide.py`).** 안내의 백업 명령 아홉이 단독 compose 시험의 상수와 같은 글자인지, 안내의 모든 `rag-engine backup …`·`docker compose cp …`가 허용된 꼴인지, 관리자 페이지 복원 칸의 다섯 명령(`format/backups.ts`)이 같은 글자인지, compose의 `backups` 볼륨과 `RAG_BACKUP_DIR`가 맞는지 본다. 변이 사례 열네 건(셀프 리뷰 때 열세 건, PR 직전 리뷰 뒤 한 건 추가)을 "백업 명령" 항목 아래에 더했다.
- **기능을 닫는 것.** 기능 계획에 `**끝:** 2026-12-11`, 기능 단락 `docs/release-notes/features/backup-upgrade.md`, `uv run python tools/plan_table.py`로 다시 만든 `.scratch/plan.md`.

## 정한 것

- **백업을 일부러 실패시키는 길.** 명세에 없어 이 티켓이 정했다. `-e RAG_PG_TOOLS_PREFIX='["false"]'`로 덤프 도구를 띄우는 명령의 앞머리에 `false`를 붙인다(티켓 Comments).
- **데이터베이스 이미지는 digest 없이 읽게 했다.** 안내가 `docker compose config --images`에서 이름에 `pgvector`가 든 줄을 읽게 해서 digest가 적힌 자리를 늘리지 않았고, 저장소 상태 시험에 자리를 더하지 않았다.
- **안내의 문장은 잰 것과 재지 않은 것을 가른다.** 볼륨 통째 뜨기와 되돌리기는 개발 PC에서 `tar`를 바로 돌려 쟀을 뿐 안내의 명령을 이어 붙여 치지 않았다. 같은 서버 복원, 14절의 되돌리기, 3단계 백업이 실패했을 때 옛 묶음 그대로 다시 띄우는 길도 어떤 시험이 밟지 않는다(티켓 Comments).
- **같은 서버 복원 명령은 화면과 글자까지 같다.** `format/backups.ts`의 `restoreCommands`와 그 시험은 고치지 않았다.

## 셀프 리뷰

범위는 base `3584c2d`(HEAD와 같다, 새 커밋 0개)에 작업 폴더의 수정 5개와 미추적 1개(`docs/release-notes/features/backup-upgrade.md`)였고, 티켓 16과 `.scratch/backup-upgrade/spec.md`가 명세였다. 표준 축과 명세 축을 나란히 돌렸다.

### 명세 축

티켓 체크리스트 스물다섯 항목 가운데 어긋난 것은 아래 둘이고 나머지는 대 본 결과 맞았다.

- **고친 것.**
  - [Major] 폐쇄망 설치의 데이터베이스 이미지 이름. 14절의 "백업 명령이 없던 릴리스에서 올릴 때"가 `docker compose config --images`에서 "`pgvector/pgvector`로 시작하는 줄"을 읽으라고 하면서 폐쇄망 설치도 바뀐 이름이 나온다고 적었다. 12절의 override는 `rag-engine-offline/pgvector:<digest 앞 12자>`라 폐쇄망에는 그렇게 시작하는 줄이 없다. "이름에 `pgvector`가 든 줄"로 고치고 폐쇄망의 이름 꼴을 적었다.
  - [Major] 되돌리기의 막다른 길. 첫째 길의 셋째 갈래(어느 단계인지 가르지 못하거나 마이그레이션이 끝난 뒤의 실패)가 "업그레이드 전의 백업으로 되돌리기"로만 보냈고, 그 절은 3단계가 만든 백업을 쓴다. 백업 명령이 없던 릴리스에서 올린 설치에는 그 백업이 없다. 두 자리(셋째 갈래와 "업그레이드 전의 백업으로 되돌리기" 머리)에 "백업 명령이 없던 릴리스에서 올릴 때"의 "되돌릴 때의 차례"로 가는 연결을 더했다.
  - [Minor] 16절이 복원이 손대는 것 넷 가운데 넷째(대기 중이거나 돌던 다른 `backup` 작업을 `restore_cancelled`로 닫는 것)를 빠뜨렸다. `src/rag_engine/adapters/postgres/restore_touch.py`를 읽어 맞는 것을 확인하고 한 문장을 더했다.
  - [Minor] 기능 단락이 "업그레이드할 때 할 일은 싣지 않는다"(`docs/constitution/operations.md` 릴리스 노트 원고)는 규칙을 어기고 "백업 명령이 없던 릴리스에서 올릴 때의 방법"을 담았다. 그 구절을 뺐다. 표준 축도 같은 단락의 `docker compose logs migrate`를 짚어(아래), 명령을 빼고 제품의 동작으로 다시 썼다.
- **남긴 것과 이유.** 14절 5단계의 `--wait-timeout 1800`이 티켓 17항과 명세의 `docker compose up -d --wait`와 다르다는 메모(Minor)는 기존 안내의 값을 그대로 둔 것이라 고치지 않았다.
- **리뷰어가 인정한 것.** 안내의 파일 이름 꼴과 꼬리, 종료 코드, 복원 거절 조건, 데이터베이스 접속을 먼저 확인하는 순서(시험의 "데이터베이스 띄우기 전 종료 코드 1"이 성립하는 까닭), 서명 키 서술(`server/auth.py`가 서명과 만료만 본다)이 코드와 맞았다. 옛 문장 "백업과 복원의 절차는 따로 정해 둘 일이라 이 안내에는 아직 없습니다."는 살아 있는 문서에 남지 않았다.

### 표준 축

Critical·Major로 단정할 위반은 없었고 아래는 모두 판단 항목이었다. 리뷰어는 README 16절·14절의 명령, 종료 코드, 파일 이름 꼴, 모드 600, "확인할 것" 다섯, `rag-engine_backups`·`/backups`·`RAG_BACKUP_DIR`가 코드와 compose에 맞는다고 확인했고, 새 변이 사례 열세 개가 각각 대상 필드에 바꿀 글이 있고 그 검사에 걸린다고 확인했다.

- **고친 것.**
  - [판단] 잰 것이 과하게 적혔다. README 14절 끝의 "이 길은 … 소유와 모드와 파일 내용이 같았고 스택이 다시 떴습니다(개발 PC)"는 프로브 `standalone-bundle`(`run.py`의 1526·1538행)이 근거인데, 그 프로브는 `--entrypoint tar`로 `tar czf`와 `tar xzf`를 바로 돌렸다. 안내가 적은 `set -C; umask 077; tar czf - … > 파일` 꼴과 `tar tzf` 읽어 보기는 `volume-tar-mode`와 `volume-tar-truncated`가 조각으로만 쟀다. 문장을 잰 꼴(`tar czf`, `find /to -mindepth 1 -delete`, `tar xzf`를 바로 돌린 것)과 재지 않은 꼴(안내의 명령을 이어 붙여 친 실행)로 갈라 다시 썼다. 프로브의 명령 줄을 열어 위 둘을 직접 확인했다.
  - [판단] `백업_명령_어긋남`의 오류 글이 "시험이 치는 … 명령"이라고 적었다. 단독 compose 시험은 `BACKUP_CREATE_COMMAND`, 터미널 꼴의 `BACKUP_RESTORE_COMMAND`, `SERVICES_STOP_COMMAND`를 실행하지 않고 `ROTATE_SIGNING_KEY_COMMAND`는 출력 글에만 대 본다. 오류 글을 "시험의 … 명령"으로, 독스트링을 "상수를 맞대는 것이지 모두 실행한다는 뜻이 아니다"로 고치고 시험이 실제로 밟는 다섯 명령을 독스트링에 적었다. 안 밟는 길(같은 서버 복원의 stop, restore, up, 14절의 되돌리기, 백업이 실패하면 옛 묶음 그대로 다시 띄우는 길)은 티켓 Comments에 가려 적는다.
  - [판단] 기능 단락에 업그레이드 뒤 `docker compose logs migrate`를 보라는 할 일이 있었다(명세 축도 같은 지적). 명령을 빼고 "`migrate`가 … 한 줄로 알린다"는 제품의 동작으로 다시 썼다.
  - [Minor] 16절의 복원 설명이 되돌릴 백업의 줄을 "이름, 만든 릴리스, 만든 때, 원본 수"로 적었다. `restore_command.py`는 모양 번호도 찍는다. "모양 번호"를 더했다.
  - [Minor] README에 같은 제목 "백업 예약 만들기"가 5절과 16절에 둘 있었다. 16절의 제목을 "예약으로 저절로 백업하기"로 바꾸고 5절과 같은 화면이라고 적었다.
  - [Nit] `백업_명령_어긋남`의 `[3].split(":", 1)[1].split("/<")[0]`가 깨지기 쉬웠다. 이름 있는 도우미 `서버_안의_백업_폴더`로 뺐다.
- **남긴 것과 이유.**
  - 새 명령 `docker run … tar`, `docker compose config --images`와 `rag-engine_backups`가 낱말 존재만 본다는 점(Nit)은 남겼다. 볼륨 이름의 프로젝트 접두는 `compose.yaml`이 아니라 compose 프로젝트 이름이 정하고, 기존 `rag-engine_postgres`·`rag-engine_data`도 같은 방식이라 이 티켓에서 따로 맞대는 검사를 더하지 않았다.
  - TS 소스(`backups.ts`)에 정규식을 거는 취약함은 칸이 하나라도 없으면 `screen.get(key)`가 `None`이 되어 큰 소리로 빨개지는 쪽이라 그대로 두었다.
  - 티켓의 `in-progress`와 Comments 없음(시험 주석이 가리키는 "티켓 16의 Comments"도 아직 없다)은 닫는 커밋이 `done`과 Comments를 함께 갖춘다. 표준 축 브리프에 이 순서를 알리지 않아 지적으로 나왔다.

## PR 직전 리뷰

CodeRabbit CLI는 소스를 밖으로 보내는 일이라 쓰지 않고 `bug-perf-review` 에이전트가 같은 축을 봤다(범위: 기준 `3584c2d`, 파일 11개, 커밋 1개 `5fd4629`). 셀프 리뷰 반영으로 새로 쓴 문장 일곱을 밀 주장으로 넘겼고 모두 코드와 맞았다. 내장 `/security-review`는 신뢰도 8 이상의 지적이 없었다(바뀐 것이 문서와 시험 코드뿐이다).

- **밀 주장 일곱의 판정(모두 맞음).** 복원이 손대는 것 넷이 `restore_touch.py`와 같다, `docker compose config --images`에서 이름에 `pgvector`가 든 줄은 `postgres` 하나뿐이다, 잰 것과 재지 않은 것을 가른 문장의 근거 프로브가 실제로 그 꼴을 돌렸다, 복원이 찍는 항목이 안내와 같다, 안내가 연결한 두 제목이 있다, 기능 단락은 299자이고 단락의 동작이 코드에 있다, 정합 검사는 허용된 꼴 밖의 명령을 실제로 잡는다.
- **고친 것.**
  - [Minor] 14절 "되돌릴 때의 차례"가 둘째 단계(파일과 번호를 옛 릴리스의 것으로 내리기)의 명령을 코드 블록에 싣지 않고 "위 첫째 길의 명령"이라고만 가리켰다. 블록을 그대로 따라 치는 사람은 그 단계를 건너뛴 채 새 릴리스의 `compose.yaml`과 번호로 옛 데이터를 띄울 수 있었다. 블록에 `cp`, `find`, `cp -r`, `sed` 네 줄을 직접 적고 폐쇄망의 `cp compose.override.yaml.old …`를 문장에 더했다.
  - [선택] 변이 사례 중 허용된 꼴 밖의 `rag-engine backup` 분기를 단독으로 겨냥한 것이 없었다(`backup make`는 필수 명령 누락으로도 빨개진다). `backup delete` 한 줄을 더하는 사례를 보탰다.
- **남긴 것과 이유.**
  - [Minor] 리눅스 호스트의 `<호스트 폴더>`에 뜬 파일이 root 소유 모드 600이라 root가 아닌 운영자가 옮기지 못할 수 있다는 지적. 명세 "Out of Scope"가 리눅스 호스트 폴더에 둔 떠 둔 파일의 주인은 release-0-1이 확인한다고 정했고, 안내는 14절 끝에서 이미 재지 않았다고 적는다. 안내가 `sudo`나 `chown`을 단정하지 않는다.
  - [Minor, 닫음] "볼륨을 떠 비우고 풀어 넣으면 스택이 다시 떴다(개발 PC)"의 근거를 못 찾았다는 보류. 프로브 `standalone-bundle`의 결과(README 47행)가 그 근거다(리뷰어의 grep이 `run.py` 안을 훑지 못했다).
  - [Major 후보, 닫음] 옛 백업을 새 모양의 데이터베이스에 복원한 뒤 새 모양의 표가 남아 다음 `migrate`가 실패하지 않느냐는 확인 요청. `pg_tools.py`의 `_RESET_PUBLIC_SQL`이 복원 SQL 앞에 `DROP SCHEMA public CASCADE; CREATE SCHEMA public;`을 같은 트랜잭션 안에서 붙여 새 표는 남지 않는다.
  - 관찰: `화면의_복원_명령`의 정규식이 `backups.ts` 전체를 훑어 관계없는 키도 사전에 담는다. 지금은 다섯 키와 겹치는 키가 없어 실패 장면이 없으므로 고치지 않았다.

## 검증

- **설치 안내 정합 시험.** `uv run pytest tests/tools/test_deploy_guide.py -q` 14건 통과(변이 사례 열네 건 포함).
- **단독 compose 시험.** `uv run pytest tests/standalone -q -p no:cacheprovider`를 전체로 일곱 번 돌렸다. 일곱 번째에서 새 장면을 포함해 37건이 모두 통과했다(`37 passed in 620.54s`).
  - 이 PC는 같은 시각에 다른 세션이 다른 프로젝트(`agent-os`)의 e2e 스택을 돌려 443과 8443을 쥐었고 CPU가 79~96%로 오래 찼다. 앞의 여섯 번은 매번 다른 기존 시험이 흔들렸다: 포트 점유로 스택이 서지 못함(1회, 4회에서는 장면의 `down -v`와 다시 띄우기 사이의 틈에 다른 세션이 443을 잡음), 호스트에서 컨테이너로 가는 연결이 끊김(2회, 5회), 첫 health가 30초 안에 200을 못 받음(3회), 서버 프로세스 죽이기 뒤 복구가 18.9초로 15초 초과(5회), 서버를 멈췄다 켠 뒤 60초 안에 200을 못 받음(2회, 6회).
  - 일곱 번째는 CPU 55% 미만이고 두 포트가 비어 있는 상태를 10초 간격으로 네 번 연속 본 뒤에 돌렸다.
  - **진단.** 6회의 실패는 프록시 로그의 `server could not be resolved (Host not found)`와 502가 말하듯, 서버를 멈춘 동안 프록시가 서버 이름을 못 찾은 결과를 한동안 기억한 것이다. 그 시험은 장면 없이 단독으로 세 번 모두 통과했고, 장면과 뒤의 시험 다섯 개만 세 번 돌린 결과는 두 번 6건 통과, 한 번은 스택을 세우는 준비 단계 오류(`no configuration file provided`)였다. 장면을 뺀 대조군은 돌리지 않았다. 그래서 흔들림이 이 티켓의 코드에서 나온 것이 아니라고 단정하지 못한다. 장면이 통과한 횟수와 어긋난 시험의 이름은 티켓 Comments에 적었다.
- 앞 단계에서 `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run lint-imports`가 초록이었다. 검사 러너(`uv run python tools/run_checks.py`) 첫 실행은 7470건 통과, 1건 실패였다. 실패는 `.scratch/plan.md`가 티켓 닫기보다 앞서 만들어져 어긋난 `test_이_저장소의_전체_계획은_기능_계획과_티켓에서_만든_표와_같다`였고, 티켓을 닫고 `tools/plan_table.py`로 다시 만들어 고쳤다.
- 두 번째 러너 실행은 다른 검사가 모두 통과하고 pytest가 7470건 통과, 1건 실패였다. 실패는 `tests/server/test_dashboard_backup_closing.py::test_대시보드를_읽으면_끊긴_백업을_닫는다`의 `httpx.ReadTimeout`이다. 이 변경이 건드리지 않은 파일이고, 테스트 PostgreSQL을 띄워 홀로 돌리면 3건이 7.94초에 통과한다. 전체를 병렬로 돌릴 때 서버 시험이 `ReadTimeout`으로 빨개지는 종류는 대기열 `load-readtimeout-flake`가 받아들이고 닫았으므로 새 사례를 일지에만 적는다.

## 회고

후보 넷을 냈다. 기각 넷, 승인 0, 넘김 0. 만료한 항목이 셋이다.

- **기각: 단독 compose 시험이 공용 호스트의 부하와 다른 프로젝트의 e2e 스택이 쥔 포트에 흔들린 것.** 부하에서 빨개지는 시간 시험은 이미 `load-time-assertion-margins`, `load-sensitive-time-tests`가 받아들이고 닫은 종류라 새 사례는 일지에만 적는다(여러 곳에서 나는 같은 결함은 세 번째 사례부터 사례를 고치지 않는다). 다른 세션이 쥔 포트는 새 사례이나 잃은 작업이 없고 처음이라 회차를 세는 항목 조건(사건, 층, 되돌림)에서 층이 서지 않았다. 시험이 이미 포트가 비어 있는지 먼저 보고 빨갛게 알린다.
- **기각: 서버를 멈췄다 켠 뒤 프록시가 502를 한동안 내는 것.** 하네스가 아니라 제품(`deploy/standalone/`의 프록시 설정)의 후보이고 한 번 봤을 뿐 어느 조건에서 나는지 모른다. "다음"에 후속 후보로 적는다.
- **기각: 티켓을 닫기 전에 검사 러너를 돌려 23분 뒤에야 `.scratch/plan.md` 어긋남을 안 것.** 이미 있는 검사(`tests/test_plan_status.py`)가 그 자리에서 알렸다.
- **기각: 자정을 넘겨 `**끝:**` 날짜가 하루 앞섰다가 커밋 직전에 대어 보고 고친 것.** 규칙은 이미 "그 커밋의 로컬 날짜"로 적혀 있고 내가 대 보아 비용 없이 고쳤다.
- **만료.** `cross-repo-quote-check`, `mutate-check-test-ids`, `triage-dismissed-crossing`(승인 줄의 가장 늦은 날짜 2026-11-26)의 상태 줄을 `만료 2026-12-11`로 고쳤다. `origin/dev` 기준으로 다시 돌려도 같은 셋이었다.

## 다음

- **이 기능 `backup-upgrade`의 열여섯 티켓이 모두 닫혔다.** 기능 계획에 `**끝:** 2026-12-11`을 적었고 기능 단락(`docs/release-notes/features/backup-upgrade.md`)을 실었다.
- **후속 후보(제품): 서버를 멈췄다 켠 뒤 프록시의 502.** `docker compose stop server`로 멈추고 8초쯤 뒤 다시 켜면 프록시가 서버 이름을 찾지 못한 결과를 기억해 한동안(이번에 60초 넘게) 502를 낼 수 있다. 단독 compose 시험 전체의 6회에서 한 번 봤고 장면 없이 단독으로는 세 번 모두 통과했다. 프록시 설정의 `resolver`가 이름을 얼마나 기억하는지(`valid=`)를 보고, 필요하면 `deploy/standalone/`을 고칠지 사람이 정한다.
- **후속 후보(검증): 단독 compose 시험을 공용 호스트에서 돌릴 때의 흔들림.** 다른 프로젝트의 e2e 스택이 443과 8443을 쥐는 시각에는 전체가 초록이 되기 어렵다. 이 저장소의 CI에서는 dev로 가는 PR에서 돌지 않으므로(명세 "Testing Decisions") 릴리스 때의 손 실행은 조용한 호스트에서 돌린다.
