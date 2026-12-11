# backup-upgrade 01: 백업 볼륨, 백업 도구가 든 이미지, 예약 표, RAG_BACKUP_DIR를 들인다 · 2026-12-08

`backup-upgrade` 티켓 묶음의 첫 티켓(`.scratch/backup-upgrade/issues/01-backup-volume-image-and-schedule-table.md`)을 `/implement`로 구현한 세션의 기록이다(Sonnet 5.5 / high). 브랜치는 `feature/01-backup-volume-image-and-schedule-table`이고 작업은 같은 이름의 워크트리에서 했다. 일이 일어난 차례대로 절을 덧붙인다.

## 준비

- 주 체크아웃에서 시작해 지시문대로 `tidy-checkouts`를 먼저 돌린 뒤 워크트리 `01-backup-volume-image-and-schedule-table`에 들어가 세션 제목을 브랜치 이름으로 바꿨다. 정리가 사람에게 넘긴 것은 둘이다. 워크트리 `14-reindex-version-switch`와 등록 없는 폴더 `03-database-dump-and-restore-tools`이고, 답을 기다리지 않고 이 티켓을 이었다.
- 지시문이 넘긴 이월 셋. (1) 재시도 대기열 항목 `documents-page-count-test-races-list-fetch`의 승인 줄에 4회차(PR 162, 머리 `2e7d7c8`, 실행 48000628437의 첫 시도)를 더했다. (2) PR 162의 CodeRabbit 한도 푸시(`6b28c3c`)는 `coderabbit-limit-leaves-reflect-commit-unreviewed`의 회차로 다시 세지 않았다. (3) PR 162의 넷째 CodeRabbit 회차가 미룬 Minor 셋(티켓 05 둘, 티켓 12 하나)은 넘겨받은 일이 없고 이유는 PR 162의 답글에 있다.

## 한 것

- **마이그레이션 0007.** 백업 예약 표 `backup_schedules`(칸은 티켓이 정한 여덟)를 만들고, 작업 표의 종류 제약에 `backup`을, 종류와 가리키는 것의 짝 제약에 "`backup`은 원천도 문서도 가리키지 않는다"를 더했다. 내리기는 제약을 되돌린 뒤 표를 지우며, `backup` 작업이 남아 있으면 제약을 되돌리다 `IntegrityError`로 멈춘다(시험이 이 멈춤을 고정한다). 작업 표의 유일 색인은 그대로라 `backup` 작업도 `cleanup`처럼 대기 중이나 도는 것이 하나뿐이다.
- **도메인과 계약.** `JobKind.BACKUP`을 더했다. `NON_INDEX_JOB_KINDS`에는 넣지 않았다. 작업자가 그 종류를 꺼내는 자리는 티켓 09가 짓고, 그 사실을 티켓 09의 `## Comments`에 남겼다. `openapi.json`과 화면의 API 코드(`web/packages/api-client/src/generated/openapi.ts`)는 열거 값 `backup` 하나만 늘었다.
- **설정 `RAG_BACKUP_DIR`.** 기본값 없는 필수 설정이다. 서버(`serve`)와 작업자(`worker`)는 뜨자마자 `require_writable_backup_dir`(`adapters/backup_folder_check.py`)로 폴더가 있는지, 폴더인지, 쓸 수 있는지 본다. 쓸 수 있는지는 폴더 안에 임시 파일을 실제로 만들어 본다(`os.access`는 Windows와 컨테이너 마운트에서 믿을 수 없다). 메시지는 경로 값을 싣지 않는다. `migrate`는 이 확인을 하지 않는다.
- **필수 설정을 주는 자리.** 저장소 전체에서 `RAG_DATA_DIR`를 다시 찾아 모두 맞췄다. CI의 `image` 잡 둘, e2e 스택(`web/apps/admin/e2e/stack.ts`), 시험의 설정 도우미와 명령 환경(`tests/conftest.py`), 작업자 명령 시험, 설정 시험, 배포 안내 시험과 안내(`deploy/standalone/README.md`), 저장소 루트 `README.md`, 단독 compose다. 티켓의 목록에 없던 자리가 하나 더 나왔다. 평가 도구의 설정 객체(`adapters/eval_environment.py`)가 `Settings`를 직접 지어 `pyright`가 빠진 칸을 짚었다. 평가 도구는 백업을 만들지 않으므로 데이터 폴더와 같은 값을 주고 주석에 까닭을 적었다.
- **이미지.** `deploy/images/Dockerfile`에 `POSTGRES_IMAGE`(digest로 고정한 pgvector 이미지)를 인자로 두고, 서버와 작업자가 함께 쓰는 `runtime` 단계가 세 도구와 라이브러리 열 개를 그 이미지에서 파일로 옮긴다. `/backups`를 사용자 번호 10001의 것으로 만들어 둔다. 라이브러리 경로가 x86_64의 것이라 이 이미지는 x86_64 기계에서만 지어진다는 것을 주석에 적었다(`docker-bake.hcl`이 플랫폼을 고정하지는 않는다).
- **단독 compose.** 볼륨 `backups`를 더하고 서버와 작업자의 `/backups`에 쓰기로 붙였다. `x-rag-environment`에 `RAG_BACKUP_DIR: /backups`를 두었으므로 마이그레이션 컨테이너도 값은 받지만 폴더를 붙이지 않는다(그 확인을 하지 않는다).
- **digest 시험.** `tests/tools/test_postgres_image_digest.py`가 compose의 `postgres` 이미지와 Dockerfile의 `POSTGRES_IMAGE`가 digest까지 같은지 본다. 이 저장소가 지금 통과하는 시험, digest를 바꾸면 잡는 변이 시험, 태그만 적으면 잡는 시험, 줄을 못 찾으면 잡는 시험의 넷이다.
- **CI.** `image` 잡이 서버와 작업자 이미지에서 `pg_dump`, `pg_restore`, `psql`의 `--version`을 돌려 `(PostgreSQL) 18.`로 시작하는지 본다.
- **업그레이드 원고.** `docs/release-notes/upgrade/backup-volume-and-schedule-table.md`. 명세 "설치 안내"의 "백업 명령이 없던 릴리스에서 올릴 때" 항목을 따라 서비스를 모두 멈추기, 볼륨마다 `set -C; umask 077`을 건 뜨기, 비어 있는 새 절대 경로 폴더, 오류 글 `tar:`와 `File exists`의 갈래, 되돌릴 때 `tar tzf`로 먼저 읽어 보기를 적었다. 새 필수 설정과 `compose.yaml` 교체도 적었다.

## 검증(손으로 친 것)

- 마이그레이션 시험, 설정 시험, 폴더 확인 시험, 서버·작업자 명령 시험이 초록이었다(빨강을 본 뒤 고친 것은 아래 "막힌 것"). 시험 개수는 선택한 파일에 따라 달라 적지 않는다.
- 단독 compose 시험은 이 티켓의 요구대로 손으로 돌렸고 명령과 결과를 티켓의 `## Comments`에 적었다. 한 번에 1 failed, 49 passed였고, 실패한 시험(서버를 죽인 뒤 15초 안에 다시 200)은 홀로 다시 돌리니 통과했다. 첫 실행에서는 같은 PC에서 웹 검증이 함께 돌았다. 그 실패가 부하 때문이라고 단정하지 않고, dev에서 같은 부하로 견주어 보지 않았다.
- `pnpm -C web verify`는 시험 1411개가 모두 통과하고 종료 코드 0이었다.
- 린트, 서식, 경계(`lint-imports`), 타입 우회(`tools/check_type_escapes.py`), `pyright`가 모두 초록이다.

## 막힌 것

- `test_백업_작업이_남아_있으면_0007을_내리다…`가 처음에 psycopg의 `CheckViolation`이 아니라 SQLAlchemy의 `IntegrityError`로 실패했다. 시험이 SQLAlchemy 연결로 내리기 때문이므로 시험의 기대를 `sqlalchemy.exc.IntegrityError`로 고쳤다.
- digest 변이 시험이 처음에 문제를 둘 냈다. 바꿀 digest 앞에 `sha256:`를 한 번 더 붙여 형식 검사도 함께 깨졌기 때문이다. 16진수 자리만 0으로 바꿔 어긋남 하나만 나오게 고쳤다.
- 도구 훅이 `git grep ... ':!.env'`와 `.env`를 적은 글로 읽는 Grep 인자를 막았다. 저장소 전체 검색은 Grep 도구에 경로 인자 없이 맡겼다(그 도구는 무시된 파일을 읽지 않는다).

## 셀프 리뷰

범위: base `5b8526e`(origin/dev와 같은 커밋), 변경 파일 24개, 미추적 7개, 커밋 0개. 표준 축은 `sonnet`·`high`, 명세 축은 본 세션의 모델로 돌렸다. 명세는 티켓 01, 기능 명세 `.scratch/backup-upgrade/spec.md`, ADR 0028이다. 이 변경은 작업 종류 하나와 표 하나를 더할 뿐 상태 전이를 정하지 않아 명세 축의 (d)는 붙이지 않았다.

### 표준 축 보고(요지)

하드 위반은 없었다. 지적은 Major 하나, Minor 아홉, Nit 다섯이다.

1. 업그레이드 원고 첫 문단 "이 판에는 백업을 만드는 명령이 아직 없습니다"는 시간에 기대는 말이라 출시 때 거짓이 된다.
2. `adapters/settings.py` 62행 주석 "필수 셋에도 들지 않아"가 필수 넷이 된 뒤에도 남았다.
3. 마이그레이션 내리기 시험이 `IntegrityError`만 보고 어느 제약이 걸렸는지 보지 않는다.
4. 원고의 "서버와 작업자가 설정이 없다는 메시지를 찍고 끝난다"는 틀렸다. 옛 `compose.yaml`이면 마이그레이션 컨테이너가 먼저 `설정 오류: RAG_BACKUP_DIR: missing`, 종료 코드 1로 끝나고 서버와 작업자는 만들어지지도 않는다(리뷰어가 `main(["migrate"])`를 쳐 확인했다). 컨테이너 밖에서 치는 관리 명령도 이 값이 필요하다는 말이 없었다.
5. 원고의 "묶음 폴더 이름이 `rag-engine`일 때"는 틀렸다. compose가 `name: rag-engine`을 고정한다.
6. `deploy/standalone/README.md` 480행 "위 두 볼륨"이 볼륨 셋이 된 뒤 낡았다.
7. 폴더 확인이 상위 폴더를 탐색할 수 없을 때 `PermissionError`를 그대로 올려 경로가 든 트레이스백이 난다. 값이 빈 문자열이면 `Path('.')`로 읽혀 통과한다(`RAG_DATA_DIR`도 같다).
8. Dockerfile의 "linux/amd64 하나로 짓는다"는 `docker-bake.hcl`이 플랫폼을 고정하지 않아 강제되지 않는다.
9. 티켓 코멘트가 `--entrypoint <도구>`로 친 것을 "CI 단계와 같은 꼴"이라 적었다. CI는 `tini --`를 거치는 다른 꼴이다.
10. 일지의 "시험 115개, 118개"는 `--collect-only`로 재현되지 않는다.

Nit: `_create_probe_file`은 시험이 끼워 넣으려고 뺀 자리(Speculative Generality), `adapters/backup_folder.py`라는 이름이 티켓 05의 "백업 폴더를 다루는 어댑터"와 겹친다(Mysterious Name), `test_migrations_backup.py`의 도우미가 `test_migrations_admin.py`와 같다(Duplicated Code, 선례를 따랐다), 독스트링의 "돌려주고"는 반환이 없다, 옛 시험 이름 `test_필수_셋만_주면…`이 프로브 주석에 남았다.

### 명세 축 보고(요지)

체크 13개를 모두 충족으로 판정했다. 마이그레이션 시험, digest·폴더 확인 시험, 릴리스·안내 시험이 초록이고 `RAG_DATA_DIR` 전수 grep에서 빠진 자리는 없었다. 지적은 다섯이다.

1. 원고의 설정 없음 서술이 틀렸다(표준 4와 같다).
2. `settings.py` 62행 옛 말(표준 2와 같다).
3. `deploy/standalone/README.md` 11절 "위 두 볼륨"(표준 6과 같다).
4. Dockerfile 머리 주석이 바탕 이미지를 둘만 말하고 셋째(`POSTGRES_IMAGE`)를 말하지 않는다.
5. `ci.yml` `image` 잡의 머리 주석이 `/health`와 `rag-engine --version`만 적고 새 도구 단계를 말하지 않는다.

(a) "쓸 수 없을 때"는 `_create_probe_file`을 꾸며 낸 단위 시험 하나뿐이고 서버·작업자 명령 시험은 없는 폴더와 설정 누락만 본다. (b) 범위 넘침은 없었다. `eval_environment.py`의 `backup_dir=data_dir`은 필수 칸 때문에 불가피하고 일지에 적혀 있다.

### 판정

고친 것:
- 원고의 시간에 기대는 문장을 "`0.1.0-rc.3`까지의 판에는 백업을 만드는 명령이 없습니다"로 바꿨다.
- 원고에 마이그레이션 컨테이너가 먼저 실패하고 서버와 작업자는 그 뒤에 뜨지 못한다는 것, 컨테이너 밖의 관리 명령도 `RAG_BACKUP_DIR`이 있어야 한다는 것을 적었다. 이 사실은 리뷰어 둘이 각자 `main(["migrate"])`를 쳐 확인했고, compose의 `service_completed_successfully`는 명세 축 리뷰어가 읽었다.
- 원고의 볼륨 이름을 compose가 고정한 `rag-engine_postgres`, `rag-engine_data`로 바꿨다(`compose.yaml` 15행 `name: rag-engine`을 읽었다).
- `settings.py` 62행을 "필수 넷"으로 고쳤다.
- 내리기 시험이 `match="ck_jobs_kind"`로 걸린 제약을 보게 했다. 내리기는 종류 제약을 먼저 다시 걸므로 그 제약이 걸린다.
- 폴더 확인이 `exists()`·`is_dir()`의 `OSError`를 `ConfigurationError("RAG_BACKUP_DIR이 가리키는 폴더를 열어 볼 수 없다")`로 바꾼다. 먼저 `Path.exists`가 `PermissionError`를 내게 하는 시험을 더해 빨강을 본 뒤 고쳤다. 독스트링의 "돌려주고"를 바로잡고, 빈 문자열 값은 지나간다는 것을 "못 보는 것"에 적었다.
- 모듈 이름을 `adapters/backup_folder.py`에서 `adapters/backup_folder_check.py`로 바꿨다(티켓 05의 백업 폴더 어댑터와 겹치지 않게). 시험 파일, `main.py`, `settings.py` 독스트링, README의 트리, 이 일지의 참조도 함께 바꿨다.
- Dockerfile 머리 주석에 셋째 바탕 이미지를, `ci.yml` 머리 주석에 도구 단계를 적었다. Dockerfile의 "linux/amd64 하나로 짓는다"를 "x86_64 기계에서만 지어진다(다른 구조에서는 COPY가 실패한다)"로 바꿨다.
- 티켓 코멘트의 "CI 단계와 같은 꼴"을 고쳐 꼴이 다르다고 적었다. 일지의 시험 개수를 지웠다.

남긴 것과 까닭:
- `deploy/standalone/README.md` 480행 "위 두 볼륨"과 11절 볼륨 목록. 티켓 01이 "설치 안내의 볼륨 절은 16이 쓴다"고 넘겼고, 티켓 16의 16번 항목이 11절에 `backups` 볼륨을 더하고 `down -v` 경고를 적는 일을 맡는다(받는 쪽에 이미 있다). 16이 닫히기 전까지 이 한 문장은 낡은 채로 남는다.
- 값이 빈 문자열이면 폴더 확인이 현재 폴더로 읽어 지나가는 것. `RAG_DATA_DIR`도 같은 읽기라 이 티켓에서 설정 전체의 읽기를 바꾸지 않고 모듈의 "못 보는 것"에 적었다.
- 서버·작업자 명령 수준의 "쓸 수 없을 때" 시험. 폴더 쓰기를 막는 방법이 운영체제마다 다르고 Windows는 읽기 전용 표지가 파일 만들기를 막지 않아, 파일을 만드는 자리를 꾸며 낸 단위 시험(`test_쓸_수_없는_폴더는_거부한다`) 하나로 고정했다. 명령 수준은 폴더 없음과 설정 누락을 본다.
- Nit 가운데 `_create_probe_file` 분리(시험의 이음매로 필요하다), 마이그레이션 시험 도우미 중복(`test_migrations_admin.py`를 따른 선례), 프로브 주석의 옛 시험 이름(기록).
- `.scratch/core/spec.md`와 닫은 `core` 티켓의 "필수 셋". 끝난 기능의 기록이고, 설정이 넷이 된 것은 `backup-upgrade` 명세 365행이 적는다.

다시 돌린 것은 아래 "리뷰 뒤 검증"에 적는다.

## 변이로 빨강 보기

이 티켓의 시험은 구현과 함께 쓰거나 구현 뒤에 써서 빨강을 본 적이 없었다(새 폴더 확인의 "탐색할 수 없을 때" 시험만 고치기 전에 빨강을 봤다). 시험이 지키는 코드에 `tools/mutate.py`로 변이 일곱을 넣어 보았고(PR 직전 리뷰 뒤에 여덟째를 더했다) 표는 `.scratch/backup-upgrade/probes/backup_volume_mutations.toml`이다. 모두 기대대로 빨개졌다(`RAG_TEST_DATABASE_URL=… PYTHONUTF8=1 uv run python tools/mutate.py .scratch/backup-upgrade/probes/backup_volume_mutations.toml`, 마지막 줄은 일곱일 때 `변이 7 모두 기대대로`, 여덟일 때 `변이 8 모두 기대대로`).
- 여덟째는 PR 직전 리뷰 뒤에 더했다. `migrate`가 백업 폴더를 확인하게 되면 빨개지는 변이다.

- 서버, 작업자가 백업 폴더 확인을 부르지 않는 변이 둘. 처음에는 변이가 시험을 빨갛게 하는 대신 실제 서버와 작업자를 띄워 90초 제한에 걸려 끊겼다. 확인이 빠졌을 때 시험이 멈추는 것은 시험의 결함이라, 두 "폴더가 없으면" 시험에 뜨는 자리(`uvicorn.run`, `run_in_selector_loop`)에서 바로 실패하는 이음매를 달았다. 그 뒤 두 변이 모두 그 자리에서 빨개졌다.
- 폴더가 아닌 파일도 지나는 변이, 탐색 거절이 설정 오류로 바뀌지 않는 변이, `RAG_BACKUP_DIR`에 기본값이 생기는 변이, `backup` 작업의 가리키는 것 제약이 빠지는 변이, 내릴 때 예약 표를 지우지 않는 변이.
- 표지는 시험 원문에 없고 변이가 낸 실패 출력에만 나오는 문구로 골랐다(도구가 시험 원문에 있는 표지를 거부해, 처음 고른 `RAG_BACKUP_DIR` 같은 문구를 바꿨다).

## 리뷰 뒤 검증

- 리뷰 반영 뒤 `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run lint-imports`, `uv run python tools/check_type_escapes.py`가 모두 초록이다. 바뀐 시험 묶음(마이그레이션 둘, 설정, 폴더 확인, 서버·작업자·수집 명령, digest, 배포 안내)은 232개가 통과했다(`uv run pytest <파일들> -q -n0`, 테스트 데이터베이스는 `RAG_TEST_DATABASE_URL`로 준다).
- 변이 일곱을 돌린 뒤 `main.py`의 확인 두 줄이 되돌아와 있다(`require_writable_backup_dir(settings.backup_dir)`가 두 번 있다).
- 전체 검사는 커밋의 pre-commit이 다시 돈다. 리뷰 전에는 `uv run python tools/run_checks.py`가 모두 통과했다(pytest 1158.9초).

## PR 직전 리뷰

- **CodeRabbit CLI는 못 돌았다.** `coderabbit-review` 서브에이전트가 `coderabbit review`를 치려 했으나 자동 모드의 분류기가 코드가 외부로 나가는 호출이라며 거절했다. 우회하지 않았다. 대신 `bug-perf-review`(운영 문서 리뷰 파이프라인 2의 대체)와 내장 `/security-review`를 돌렸다. 서브에이전트는 40회 한도에 걸려 보고 없이 멈췄다가 한 번 더 요청해 직접 재 본 것만으로 보고를 냈다.
- **밀어 준 주장.** 새로 쓴 사실 문장을 두 리뷰의 브리프에 나열했다(내리기 멈춤, 옛 compose의 실패 모양, 볼륨 이름, tar 분기, 폴더 확인 네 갈래, x86_64 제한, README의 설정 수, 서버·작업자만 확인).
- **첫 보고(CodeRabbit 자리의 서브에이전트). 지적 다섯, Critical·Major 없음.** 고친 것: (1) 업그레이드 원고 5행의 "서버와 작업자는 마이그레이션이 끝나기를 기다리다 뜨지 못합니다"를 "`docker compose up`이 마이그레이션 실패로 멈춰 서버와 작업자는 시작되지 않습니다"로. 임시 compose로 `migrate`가 종료 코드 1로 끝나게 해 compose가 `service "migrate" didn't complete successfully: exit 1`로 끝나는 것을 봤다. (2) `migrate`가 폴더를 확인하지 않는다는 시험(`test_migrate_명령은_백업_폴더가_없어도_성공한다`)과 그 변이(여덟째)를 더했다. (3) "compose.yaml이 프로젝트 이름을 고정"은 환경 변수 `COMPOSE_PROJECT_NAME`이 이긴다고 약하게 고쳤다. (4) README에 x86_64 제한을 한 줄 더했다. 남긴 것: `.scratch/core/spec.md`의 "필수 셋"(끝난 기능의 기록).
- **둘째 보고(`bug-perf-review`). 지적 하나(Nit).** README의 "x86_64(amd64) 호스트에서만"은 호스트가 아니라 대상 플랫폼 기준이므로 "대상 플랫폼이 `linux/amd64`일 때만"으로 고치고(`--set "*.platform=linux/amd64"`를 안내), Dockerfile 주석도 같게 고쳤다. 같은 digest 둘로 임시 이미지를 지어 사용자 10001로 세 도구가 18.6으로 도는 것과 `ldd`에 not found가 없음을 확인했다고 했다.
- **셋째 보고(`/security-review`).** 보고할 취약점이 없다.
- **둘째 보고가 못 끝낸 것.** `tests/tools/test_check_notes.py`와 `test_release.py`가 예산 안에 끝나지 않아 새 릴리스 노트 원고와 맞는지 못 봤다. 이 세션이 직접 돌려 266개가 통과했다(252.7초).
- **다시 돌린 것.** 리뷰 반영 뒤 `ruff check`, `ruff format --check`, `pyright`가 초록이고 `tests/test_migrate_command.py` 14개가 통과했다. 변이 여덟이 모두 기대대로 빨개졌다. 전체 검사는 커밋의 pre-commit이 돈다.

## 커밋

- 커밋 `ee551e3`(`feat!: 백업 볼륨, 도구 이미지, 예약 표, RAG_BACKUP_DIR를 들인다 (backup-upgrade 티켓 01)`). 제목 길이 훅이 둘을 막은 뒤(76자, 73자) 72자 안으로 줄였다. 첫 시도는 전체 pytest(1236.1초)를 돈 뒤 `mutation tables` 훅이 변이 표의 표지 `run_in_selector_loop(run_worker(settings))`를 호출 한 토막이라며 거부해 막혔다. 표지를 `coroutine 'run_worker' was never awaited`(실패 출력에 나오는 경고 줄)로 바꾸고 변이 여덟을 다시 돌려 모두 기대대로인 것을 본 뒤 둘째 시도에서 통과했다.
- 기준 브랜치 `origin/dev`는 `5b8526e`로 그대로라 합치지 않았다. `tools/sibling_overlap.py`는 번호 겹침 없음을 냈고, 같은 파일을 고치는 형제(PR 163과 워크트리 02, 03)가 있어 나중에 병합하는 쪽에 글자 충돌이 날 수 있다.

## PR

- PR 164(`https://github.com/njh6803/rag-engine/pull/164`, base `dev`, 제목에 `!`). 본문에 단독 compose 시험 실패 한 건(홀로 다시 돌려 통과), 이미지 도구 확인을 손으로 한 것, PR 직전 리뷰에서 CodeRabbit CLI를 돌리지 못한 것, 재시도 대기열 4회차를 이 PR이 싣는 것을 적었다.

## PR 봇 회차

- **CI 첫 시도(머리 `ee551e3`).** `web` 잡과 필수 검사 `verify`만 빨갛고 나머지는 초록이다(`python`, `image`, `standalone`, `e2e`, `visual`, `eval-fast`, `ticket`, `title`). 빨간 시험은 재시도 대기열의 `documents-page-count-test-races-list-fetch`가 적은 같은 시험(`DocumentsPage.test.tsx` 120행, `Unable to find an element with the text: 1,284`)이다. 이 PR은 `web/`의 화면 코드를 건드리지 않았다. 5회차로 그 항목에 더했다.
- **claude-review 첫 회차.** 지적 없음(`코드 리뷰 … 지적 없음`).
- **CodeRabbit 첫 회차(머리 `ee551e3`).** Major 하나와 Minor 둘이 줄 코멘트로 왔고 모두 고쳤다.
  - Major(업그레이드 원고 16행): 프로젝트 이름을 `-p`로 바꿔 쓴 설치에서 `docker compose stop`이 `rag-engine`이라는 다른 묶음을 가리켜 돌고 있는 데이터베이스를 못 멈춘다. 맞는 지적이다. 원고의 떠 두기 1단계와 되돌리기 1단계에 "같은 이름을 쓴다(`-p`면 매번 붙이고 환경 변수면 같은 터미널에 그 값을 둔다)"를 적었다.
  - Minor(원고 11행): "원본 파일이 통째로 들어 있습니다"가 서버 폴더 원천(`sources/`)의 파일까지 담긴 것처럼 읽힌다. 명세 115행이 `sources/`는 담지 않는다고 적어 맞는 지적이고, "파일 저장소(`data` 볼륨)의 원본"으로 좁히고 `sources/`는 따로 두라고 적었다.
  - Minor(README 27행): 개발 환경에서 `RAG_BACKUP_DIR`이 가리키는 폴더가 없으면 `serve`가 종료 코드 1로 끝난다. 맞는 지적이고, 미리 만들어 둔다는 문장과 `migrate`는 만들지도 보지도 않는다는 것을 적었다.
- **고치며 새로 쓴 문장(다음 리뷰에 밀 주장).** (1) 원고: 프로젝트 이름을 바꿔 쓴 설치는 모든 `docker compose` 명령에 같은 이름을 써야 하고, 다르면 `rag-engine`이라는 다른 묶음을 가리킨다. (2) 원고: 떠 둔 파일에는 `data` 볼륨의 원본이 들어 있고 `sources/`의 파일은 들어 있지 않다. (3) README: `RAG_BACKUP_DIR`이 가리키는 폴더가 없거나 쓸 수 없으면 `serve`와 `worker`가 종료 코드 1로 끝나고 `migrate`는 만들지도 보지도 않는다.

## 회고

`retro`를 돌렸다. 후보는 아홉이고 판정은 승인 다섯(모두 열린 항목에 회차를 더한 것), 기각 넷, 넘김 없음이다. 이 세션에서 반영한 것은 없다. 회차를 더한 다섯은 모두 회차 5 이상이라 `next-session` 결정표의 하네스 chore 배치가 고른다. 만료할 항목은 없었다(`uv run python tools/queue_open_rows.py`, 이 워크트리에서 `origin/dev`는 `5b8526e`다).

승인(회차로 세는 것. 구현 때 실리는 지침을 어겼거나 열린 항목이 이미 처방한 사건):

1. **알려진 불안정 시험이 또 CI를 빨갛게 했다.** 이 PR은 `web/`을 건드리지 않았는데 `web`과 `verify`가 `DocumentsPage.test.tsx` 120행으로 빨갰다. → `documents-page-count-test-races-list-fetch` 5회차(이제 chore 배치 조건이다. 같은 줄의 일지에 1회차부터 4회차가 적혀 있다).
2. **변이 표의 표지 품질을 커밋에서야 알았다.** 변이 표 전체 실행은 호출 한 토막 표지를 받았고 커밋의 `--staged`만 거부했다. → `mutate-check-new-table-marker-quality` 15회차.
3. **그 거부가 전체 pytest(1236.1초) 뒤에 났다.** 같은 사건이 둘째 처방(빠른 훅을 앞에 둔다)이 닿는 자리이기도 하다. → `precommit-mutations-after-tests` 9회차.
4. **구현과 함께 쓴 시험이 빨강을 본 적이 없었다.** 서버와 작업자 명령의 "백업 폴더가 없으면" 시험은 확인이 빠지면 실제 서버를 띄워 90초 제한에서야 끊겼다. 변이를 넣어 보고서야 알았다. → `surface-tests-after-implementation` 10회차.
5. **PR 직전 리뷰 서브에이전트가 40턴 한도에서 보고 없이 멈췄다.** `SendMessage`로 보고를 내라고 이어 부른 뒤에야 받았다. → `coderabbit-review-turn-limit` 3회차.

기각:

- **PR 직전 리뷰에서 CodeRabbit CLI가 또 돌지 못했다.** 권한 분류기가 거절했고 우회하지 않고 `bug-perf-review`와 `/security-review`로 갔다. 열린 항목 `coderabbit-cli-allow-rule-missing`이 이미 사람 몫으로 같은 사건을 들고 있다. 사람 몫 항목은 회차를 더하지 않는다. 사용자에게 다시 상기시킬 사건이다(최종 보고에 적는다).
- **커밋 제목이 72자를 넘어 훅이 두 번 막았다.** 이미 있는 훅이 그 자리에서 막고 길이를 알렸다.
- **한국어가 아닌 중간 문장을 이미 있는 훅이 한 번 알렸다.**
- **편집 도중 pyright 진단이 낡은 상태로 떴다**(`Path` 임포트를 더하기 전의 진단). 다음 편집 뒤 사라졌고 비용이 없었다.

## 다음

- **다음 단계: backup-upgrade 구현(이어서).** 티켓 01이 닫혀 04(원본 지우기 미루기)와 05(백업 폴더와 끊긴 백업 닫기)가 `Blocked by: 01`만 남아 바로 시작할 수 있다. 02(재색인 알림)와 03(데이터베이스 뜨기·되돌리기 도구 이음매)은 이미 다른 세션이 돈다(워크트리 둘, 03은 PR 163). 무엇을 어느 세션에서 여는지는 `next-session` 결정표가 정한다.
- **구현 세션이 읽을 것.** 티켓 05는 이 티켓이 만든 `adapters/backup_folder_check.py`(기동 확인)와 이름이 겹치지 않게 백업 폴더 어댑터를 따로 짓는다(이 티켓이 이름을 `backup_folder_check`로 정한 까닭). 티켓 09는 `NON_INDEX_JOB_KINDS`에 `backup`을 더해야 한다(티켓 09 `## Comments`에 적었다). 티켓 16은 `deploy/standalone/README.md` 11절의 "위 두 볼륨"과 `down -v` 경고를 고친다.
- **다음 리뷰를 거치지 않은 문장.** 위 "PR 봇 회차"의 "고치며 새로 쓴 문장" 셋(원고의 프로젝트 이름 문장, `sources/`가 담기지 않는다는 문장, README의 백업 폴더 문장)은 PR 봇의 둘째 회차만 거친다. 01과 16(업그레이드 원고와 설치 안내)을 맡는 세션은 그 문장을 다시 본다.
- **대기열.** 이 회고가 회차를 더한 다섯을 포함해 회차 5 이상인 열린 항목이 여럿이다. 결정표의 하네스 chore 배치 줄은 이 기능의 마지막 티켓 뒤에 고른다. `documents-page-count-test-races-list-fetch`가 5회차로 새로 그 조건에 들었다.
- **사람에게 넘긴 것.** `tidy-checkouts`가 워크트리 `14-reindex-version-switch`와 등록 없는 폴더 `03-database-dump-and-restore-tools`를 사람에게 넘겼다(위 "준비"). CodeRabbit CLI는 권한 분류기가 계속 거절한다. 허용 규칙을 더해도 풀리지 않아 `coderabbit-cli-allow-rule-missing`이 사용자의 결정을 기다린다(분류기를 풀지, `coderabbit-review` 정의가 막히면 곧바로 대체 둘로 가게 고칠지).
- **주 체크아웃.** `주 체크아웃 미갱신: 루트는 dev`. 이 PR은 워크트리에서 병합하므로 루트의 dev는 `5b8526e`에 머문다. 다음 세션의 첫 세션이 `tidy-checkouts`로 당긴다.
- **다른 프론티어.** `.scratch/plan.md`가 적는다.
