# admin 21: 관리자 페이지 이미지와 릴리스 · 2026-12-02

`next-session`이 낸 지시문으로 연 세션의 기록이다(Sonnet 5.5 / high). 시작 프롬프트는 `/implement .scratch/admin/issues/21-admin-image-and-release.md`이고, 브랜치는 `feature/21-admin-image-and-release`, 작업은 같은 이름의 워크트리다. 이 티켓이 dev에 들어간 순간부터 릴리스가 이미지 셋을 낸다.

## 한 것

- 이미지: `deploy/images/admin.Dockerfile`과 `admin.Dockerfile.dockerignore`를 새로 뒀다. 바탕은 `node:24-slim`을 digest로 고정했고 단계는 `pnpm`(corepack으로 pnpm을 켠 바탕), `build`(전체 의존성으로 `next build`, 서버 주소 `http://server:8000`을 지을 때 넘김), `prod-dependencies`(`--prod`로 뜰 때 쓰는 의존성만), `runtime`(tini, uid 10001의 `rag` 사용자, `APP_VERSION` 확인과 OCI 라벨 셋, `next start`로 3000)이다.
- 짓기 설정: `docker-bake.hcl`에 대상 `admin`을 더하고 기본 묶음 `default`의 `targets`에도 넣었다. CI의 `image` 잡과 릴리스 워크플로가 대상을 주지 않아 기본 묶음만 짓기 때문이다.
- 릴리스: `tools/release_ci.py`의 `IMAGES`가 셋이 됐다. `release.yml`은 점검, 올린 이미지 대조, 번호 태그 붙이기의 반복문 셋과 노트 짓기의 `--grype`, 첫째 잡의 출력, 둘째 잡의 `DIGEST_ADMIN`과 `verify-files`의 `--digest`를 셋으로 고쳤다. 제한 시간의 셈은 짓기 12분, 점검 12분을 더해 84분으로 하고 제한 90분은 그대로다(재지 않은 어림이다).
- 시험: `test_release_ci.py`(이미지 셋, 저장소 이름 셋, 두 Dockerfile의 바깥 이미지 digest 고정), `test_release_workflow.py`(반복문이 정확히 셋, 제한 시간 셈 84분).
- 문서(승인 뒤): `operations.md`, `tech.md`, 헌법 버전 2.0.4, `.scratch/plan-head.md`, `GLOSSARY.md`의 "릴리스". `merge.md`의 출시 PR 전제 확인에 Docker Hub 저장소 `rag-engine-admin`. `README.md`의 이미지 짓기 절과 폴더 지도. `ci.yml`의 `image` 잡 주석. `deploy/images/Dockerfile`의 머리 주석.

## 알게 된 것

- BuildKit은 Dockerfile 이름 옆의 `<이름>.dockerignore`를 그 Dockerfile에만 쓴다. 파이썬 쪽 `Dockerfile.dockerignore`가 `web/`을 막고 있어 관리자 페이지에는 `admin.Dockerfile.dockerignore`를 따로 뒀다.
- 관리자 페이지 이미지는 750MB로 파이썬 이미지(526MB)보다 크다. `next start`를 쓰는 선택(명세)의 값이고, `output: standalone`은 큰 파일 올리기 한도를 다시 잰 뒤의 일이다.
- Git Bash에서 `docker run --tmpfs /tmp`는 `/tmp`를 윈도 경로로 바꿔 실패한다. `MSYS_NO_PATHCONV=1`을 붙인다.
- 읽기 전용 파일 시스템에서 `.next/cache`를 쓰려다 죽는 일은 없었다. 이 앱은 정적으로 미리 그려진 화면과 중계뿐이다. 화면에 서버 쪽 캐시를 쓰는 기능이 생기면 22의 단독 compose 시험이 다시 본다.

## 판단

- 파이썬 이미지와 Dockerfile을 나누지 않고 `_common` 대상을 상속해 `dockerfile`만 바꿨다. 빌드 인자 셋(`APP_VERSION`, `REVISION`, `SOURCE`)을 두 Dockerfile이 같은 이름으로 받는다.
- 이미지에 `rag-engine --version` 같은 번호 확인 명령이 없어 번호는 라벨로만 보인다. CI의 `--version` 반복은 파이썬 이미지 둘에 그대로 둔다.
- 서버 주소는 지을 때 굳는 값이라 빌드 인자 `RAG_SERVER_URL`(기본 `http://server:8000`)로 열어 뒀다. 뜰 때의 환경 변수로는 열지 않았다(운영자가 바꿔도 소용없다는 점을 머리 주석에 적었다).

## 검사

- 손으로 친 것: `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `uv run lint-imports`, `pnpm -C web verify`(713개)가 초록이다. `docker buildx bake -f deploy/images/docker-bake.hcl --load`가 셋을 지었다.
- 훅과 CI만 도는 게이트: `uv run python tools/run_checks.py`가 종료 코드 0이다(pytest 1017.8초). 문서를 고치기 전에 돈 것이라 커밋 훅이 한 번 더 돈다.
- `uv run pytest tests/tools`는 3208개가 지나고 `test_search_eval_compare_records.py`의 시험 다섯이 설정 단계에서 `RAG_TEST_DATABASE_URL 가 없다`로 오류였다. 테스트 PostgreSQL을 띄우는 것은 검사 러너의 몫이라 이 변경과 무관하다(그 파일만 홀로 돌려 같은 오류 문구를 봤다). 전체는 검사 러너로 다시 돈다.
- 문서와 리뷰 반영 뒤의 재실행: `uv run ruff check .`과 `uv run ruff format --check .`가 초록이다. 검사 러너와 커밋 훅의 결과는 커밋 뒤 PR 본문에 적는다.
- 이 PC는 윈도라서 CI 리눅스 러너의 `image` 잡이 관리자 페이지 이미지를 짓는 것은 PR에서 처음 본다. 릴리스 워크플로가 셋을 올리는 것은 첫 출시에서 처음 본다.

## 회고

후보 일곱 가운데 승인 둘, 기각 다섯, 넘김 0이다. 만료할 항목은 없었다(`tools/queue_open_rows.py`). 둘 다 이 세션에서 반영하지 않고 대기열에 뒀다.

승인:

- 개수 말을 바꾸는 변경의 훑기가 티켓이 적은 검색어만 따라가 옛 말을 놓친 사건. 이미지 둘을 셋으로 늘렸는데 티켓의 검색어는 "저장소 둘"이라서 `tests/tools/test_release_ci.py` 머리 독스트링의 "저장소 이름 둘"이 걸리지 않았고, 셀프 리뷰 표준 축이 잡았다. 작업 규약 4(옛 말과 같은 뜻의 다른 말까지 찾는다)를 어겨 리뷰가 잡은 사건이라 회차로 센다. 열린 항목 `rename-sweep-misses-forms`에 7회차로 더했다(이름이 아니라 개수 말이 바뀐 사례). 이미 회차 5 이상이라 chore 배치 조건이다.
- Git Bash가 도커 명령의 컨테이너 경로(`--tmpfs /tmp`)를 윈도 경로로 바꿔 `mount path must be absolute`로 실패한 사건. 새 항목 `docker-msys-path-conversion`, 1회차다. 더하는 것이라 다섯 번째에 `CLAUDE.md` 환경 함정에 한 줄을 더한다.

기각:

- 앱 분류기가 임시 `web/.env`를 만드는 명령을 막은 일: 이미 있는 가드가 그 자리에서 막았다. 우회하지 않고 재현을 건너뛰었다.
- 워크트리 가드가 `.github/workflows` 경로와 git이 든 복합 명령을 거부한 일: 이미 있는 가드가 알렸고 Edit와 단순 명령으로 갈음했다.
- 셀프 리뷰가 `.dockerignore`의 `.env` 누출과 `grep -E`의 여러 줄 우회, 빠진 시험 셋을 잡은 일: 리뷰가 제 몫을 했고, 이 PR 안에서 시험으로 올려 고쳤다(`…web의_env_파일을_짓기_문맥에서_뺀다` 외 둘).
- `tests/tools` 전체 실행의 오류(`test_search_eval_compare_records`의 시험 다섯): 이 변경이 닿지 않는 자리다. 테스트 PostgreSQL이 없어(`RAG_TEST_DATABASE_URL`) 설정 단계에서 난 것이고, 검사 러너는 그 DB를 띄워 지나갔다. 환경 부재를 알리는 기존 문구가 그 자리에서 알렸다.
- PR 직전 리뷰가 낸 `docker-bake.hcl`의 `#` 빠짐(Critical): 이 PR 안에서 고쳤고 그 줄 자체를 막는 시험을 더했다(변이 짝 포함). 줄을 다시 감다 생긴 한 번의 실수라 사건 하나일 뿐이고, 같은 실수의 회차를 세는 열린 항목이 없어 대기열에는 올리지 않는다. 시험을 더한 것이 곧 검사로의 반영이다.

## 다음

- 22(단독 compose에 관리 포트와 관리자 페이지)가 `deploy/standalone/`의 `compose.yaml`, `README.md`, 프록시 설정, `ci.yml`의 `standalone` 잡 주석, 용어집의 "단독 compose" 풀이, `tests/tools/test_deploy_guide.py`의 compose 이미지 단언(compose의 우리 이미지 줄이 서버 이미지 둘과 작업자 이미지 하나라는 것. 서버 이미지를 쓰는 서비스가 마이그레이션과 서버 둘이다)을 고친다.
- 18(원본 탭과 pdf.js 뷰어)이 pdf.js를 받는 짓기 단계를 `admin.Dockerfile`에 더한다.

## 셀프 리뷰

범위는 기준 `f8bbe48`(`origin/dev`의 끝)과 같은 `HEAD` 위의 미커밋 작업(수정 16개)과 미추적 파일 셋(`admin.Dockerfile`, `admin.Dockerfile.dockerignore`, 이 일지)이다. 커밋은 0개다. 표준 축은 sonnet·high, 명세 축은 본 세션 모델로 돌렸다.

고친 것:

- 명세 축 (c)1, `admin.Dockerfile.dockerignore`의 허용 목록 `!web/`가 `web/` 아래의 `.env` 파일을 다시 열어, 개발 PC에서 지으면 `web/.env`나 `web/apps/admin/.env.local`이 짓기 문맥과 이미지에 실린다(재현했다는 보고다. `.env.local`은 gitignore에도 없다). `**/.env`와 `**/.env.*`를 빼는 줄을 더하고 머리 주석을 고쳤으며, 그 줄이 있는지 보는 시험(`test_이_저장소의_관리자_페이지_이미지는_web의_env_파일을_짓기_문맥에서_뺀다`)을 더했다.
- 명세 축 (a)1, root가 아닌 사용자와 OCI 라벨 셋과 `APP_VERSION` 인자를 지키는 자동 검사가 없었다(CI의 `image` 잡은 이 이미지를 띄우지 않는다). 그 셋을 글로 보는 시험(`…일반_사용자와_라벨_셋과_번호_인자를_가진다`)을 더했다.
- 명세 축 (a)2, 첫째 잡의 출력 `admin`과 둘째 잡의 `DIGEST_ADMIN`을 단언하지 않았다. 이미지마다 둘을 보게 `test_release_workflow.py`의 단언을 넓혔다.
- 명세 축 (c)2, `release.yml` 머리의 "이미지 셋을 지어 시험하고"는 단독 compose 시험이 관리자 페이지 이미지를 띄우지 않는 지금은 넓었다. "짓고, 단독 compose 시험을 돌고(그 시험이 관리자 페이지 이미지를 띄우는 것은 admin 22가 더한다)"로 좁혔다.
- 명세 축 (c)3, 표준 축 (a)3, `admin.Dockerfile`의 "쓰는 자리는 없다"와 "단독 compose가 그렇게 띄운다"가 넓거나 앞섰다. "쓰는 자리를 따로 만들지 않는다. 읽기 전용에서 로그인 화면이 200인 것을 손으로 봤다. 단독 compose에 적는 일은 admin 22가 한다"로 고쳤다.
- 명세 축 (c)4, CI `image` 잡의 제한 15분은 관리자 페이지 이미지가 늘어 다시 셈하지 않았다. 20분으로 올리고 재지 않은 어림이라고 주석에 적었다.
- 표준 축 (a)1, `tests/tools/test_release_ci.py` 머리 독스트링의 "저장소 이름 둘"을 셋으로 고치고 "관리자 페이지 이미지를 더해 지금은 셋"을 덧붙였다(티켓이 적은 검색어 "저장소 둘"에 걸리지 않던 꼴이다).
- 표준 축 (a)2, `admin.Dockerfile` 머리 주석의 `RAG_MAX_UPLOAD_MB`가 "같은 이미지를 환경 변수만 달리해 띄워 쟀다"고 적었다. 잰 것은 프로브의 최소 앱 이미지이고 변수 이름도 `RAG_PROBE_BODY_LIMIT`였다. 이 이미지에는 읽는 코드가 아직 없고 admin 15가 더한다고 적었다.
- 표준 축 (a)4, `APP_VERSION` 검사의 `grep -E`는 줄 단위라 `1.2.3\nfoo`를 통과시킨다(파이썬 Dockerfile에서 복사한 결함이다). 관리자 페이지 쪽만 `grep -Ez`로 고치고, 줄바꿈이 낀 번호는 막히고 `1.2.3-rc.1`은 통과하는 것을 셸에서 손으로 봤다.
- 표준 축 (a)5, 점검의 +2분과 시험 상수의 84분 주석에도 재지 않은 어림이라고 적었다.
- 표준 축 (a)6, `docker-bake.hcl`의 "둘 다 대상을 주지 않아"는 셋째 호출자(`tests/standalone`의 직접 짓기)를 빼먹었다. 고쳤다. 이 호출자가 관리자 페이지 이미지까지 짓느라 `ci.yml` `standalone` 잡의 "이미지 둘을 처음부터 짓는 데 10분" 셈이 낡았다. 그 잡의 주석은 22의 몫이다.
- 표준 축 (a)7, `merge.md` 괄호의 "404였다"가 지금의 상태로 읽힐 수 있어 "404였고 사용자가 만든 뒤 세 곳 모두 200이었다"로 고쳤다. 이 일지의 다음 절 "서버 둘과 작업자 하나"는 서버 이미지를 쓰는 서비스가 마이그레이션과 서버 둘이라는 뜻을 풀어 적었다.
- 표준 축 Mysterious Name, 단계 이름 `pnpm`이 도구 이름과 같아 `pnpm-ready`로 바꿨다.

남긴 것과 이유:

- 명세 축 (d), 번호 태그 붙이기에서 server와 worker를 붙인 뒤 admin이 실패하면 초안이 남는다. 둘째 잡만 다시 돌리면 사전 확인이 옛 초안을 지우고 새로 만들고, 앞 둘은 `keep`, admin은 `attach`로 이어져 막히지 않는다는 것이 보고의 판정이다. 실행 전체를 다시 돌려 digest가 바뀌면 앞서 붙은 태그가 `reject`로 막히는 길은 `operations.md`에 이미 적힌 설계이고 이미지가 하나 늘어 그 중간 상태가 생길 자리가 넓어진 것뿐이다.
- 명세 축 (d), 이 변경이 병합되기 전에 시작한 실행의 아티팩트에는 `grype-admin.json`이 없어 `operations.md`의 수동 절차 2가 "없는 파일"로 막힌다. 그 실행의 둘째 잡은 자기 SHA의 도구를 써서 영향이 없고, 이 변경이 dev에 들어간 뒤 처음 나는 릴리스가 셋을 모두 가진다.
- 명세 축 (b), 제한 시간 셈과 `RAG_SERVER_URL` 빌드 인자와 `merge.md`의 날짜 서술은 해롭지 않아 둔다. 빌드 인자는 티켓이 "빌드할 때나 뜰 때 넘긴다"로 허용했다.
- 표준 축 Duplicated Code, `COPY …package.json` 네 줄의 되풀이와 파이썬 Dockerfile과 같은 tini·useradd·번호 검사 블록은 바탕 이미지와 단계가 달라(명세 "이미지와 단독 compose"가 파이썬 이미지와 나눠 쓸 단계가 없다고 적었다) 합치지 않는다. 파이썬 쪽 `grep -E` 결함은 이 티켓의 범위 밖이라 고치지 않았다.
- 표준 축 Shotgun Surgery와 Repeated Switches, 이미지 목록이 `IMAGES`, bake의 `default.targets`, `release.yml`의 반복문 셋에 흩어졌다. 시험이 그 여섯 자리를 문자열로 지킨다(이 티켓의 단언). 워크플로 YAML에서 목록을 읽게 바꾸는 것은 이 티켓의 범위가 아니다.

다시 돌린 명령: 아래 "검사"에 적는다.

## PR 직전 리뷰

CodeRabbit CLI 0.7.5(`--base origin/dev`, 좌석 `not assigned`인데 `review_completed`로 끝났다)가 넷을 냈다. 유효 1, 오탐 3이다.

고친 것:

- Critical, `deploy/images/docker-bake.hcl` 12번째 줄의 `#`이 빠져 있었다. 셀프 리뷰 반영으로 머리 주석을 다시 감싸다 생긴 것이고, 그 줄이 HCL 코드로 읽혀 `docker buildx bake`가 파일 전체를 읽지 못한다. 앞서 `bake`로 셋을 지은 것은 이 재감기 전이었고, 재감기 뒤에는 다시 짓지 않았다. 검사 러너와 커밋 훅도 이를 놓쳤다(시험이 `tags`만 정규식으로 읽는다). `#`을 되돌려 `docker buildx bake --print`가 파싱되는 것을 봤다. 같은 일을 막으려 "머리에서 첫 블록 앞의 줄은 비었거나 `#`으로 시작한다"를 보는 시험(`test_이_저장소의_짓기_목록_머리는_주석_줄로만_이루어진다`)과 그 변이 짝을 더했다. 줄 하나를 되돌려 빨강, 원복해 초록을 봤다.

남긴 것과 이유:

- 오탐 셋(`release.yml`의 `repository admin`, `--grype admin=`, `verify-files`가 세 이미지를 받는지): `tools/release_ci.py`의 `IMAGES`와 `tools/release.py`의 이름 처리, `verify-files`가 `IMAGES`를 도는 것으로 이미 덮여 있다.

다시 돌린 명령: `uv run pytest tests/tools/test_release_ci.py tests/tools/test_release_workflow.py` 86개 초록, `uv run ruff check .`, `uv run ruff format --check .` 초록. 전체는 커밋 훅이 돈다.
