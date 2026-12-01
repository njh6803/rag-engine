# admin 09: 서버 폴더 목록과 그룹 이름 목록 · 2026-12-02

`admin 08`을 병합한 뒤 `next-session`이 낸 지시문으로 연 세션의 기록이다(Sonnet 5.5 / high). 시작 프롬프트는 `/implement .scratch/admin/issues/09-folder-list-and-group-names.md`이고, 브랜치는 `feature/09-folder-list-and-group-names`, 작업은 같은 이름의 워크트리에서 했다. 나란히 도는 티켓은 `04`, `07`이고 병합 직전 `origin/dev`에는 둘 다 아직 없었다.

## 한 것

- `GET /api/v1/admin/source-folders`를 더했다. 질의 `path`(부모 폴더 기준 상대 경로, 빈 글자면 부모 폴더 자신)와 `for_source`를 받아 한 단계 아래의 폴더를 이름순으로 1000개까지 낸다. 파일, 링크, 숨김 폴더(점으로 시작), UTF-8이 아닌 이름은 내지 않는다. 폴더마다 `used_by`, `contains_used`, `selectable`을 함께 낸다.
- `GET /api/v1/admin/groups`를 더했다(`{groups: [{name, description}]}`, 이름순).
- Problem Details 코드 `folder_not_found`(404)와 `source_unreadable`(503)을 더했다. 코드가 스물여덟이 됐다.
- 읽기는 서버 경로 커넥터가 한다. 부모 폴더에서 토막을 하나씩 링크를 따르지 않고 열어 내려가고, 토막이 없거나 폴더가 아니거나 링크면 404다. 호출은 커넥터 호출 장치(ADR 0023)를 지난다. 10초 안에 돌아오지 않으면 503이고, 한도를 넘긴 호출은 기억에 들어 같은 폴더의 다음 요청이 기다리지 않고 503이다. 다른 폴더의 요청은 막히지 않는다.
- `used_by`는 데이터베이스에 저장된 서버 경로 원천의 폴더와 토막 단위로, 한글은 NFC로 맞춰 견준다. 디스크에서 다른 원천의 폴더를 확인하지 않아 다른 원천의 공유 폴더가 끊겨 있어도 목록이 늦어지지 않는다.
- 원천 만들기의 겹침 판정(`pull_sources._reject_overlap`)과 폴더 목록이 같은 술어와 같은 토막 견줌을 쓰도록 `app/source_folders.py`에 모았다(`live_server_path_config`, `folder_of`, `text_overlaps`).
- `openapi.json`과 화면의 API 코드를 다시 만들었다. 오퍼레이션이 26개에서 28개가 됐다.
- 시험: 서버 폴더 어댑터(`tests/adapters/test_server_path_list_folders.py`), 유스케이스(`tests/app/test_source_folders.py`), 실제 테스트 PostgreSQL 위의 HTTP 시험(`tests/server/test_admin_source_folders.py`), 그룹 이름순(`tests/adapters/test_catalog_list_groups.py`). 막힌 폴더 시험의 도우미는 `tests/support/stuck_folders.py`로 뽑아 기존 `test_admin_pull_source_stuck_calls.py`와 나눠 쓴다.

## 정한 것

- 모양이 틀린 `path`는 서버 경로 원천의 폴더 설정과 같은 규칙으로 가린다. 유스케이스가 올리는 `InvalidInput`은 전역 처리기가 위치를 `body`로 내므로, 질의 칸인 이 경로에서는 `RequestValidationError`(위치 `query`)로 바꿔 올려 422의 `loc`이 `["query","path"]`가 되게 했다.
- 막힘 기억의 열쇠는 호출 장치가 이미 쓰는 (커넥터 이름, 설정)이다. 폴더 목록 호출의 설정을 `{"folder": path}`로 줘서 같은 폴더를 설정으로 가진 원천의 폴더 확인과 같은 열쇠가 된다. 호출 종류는 열쇠에 들지 않는다(로그에만 실린다). 그래서 끊긴 폴더의 목록 호출은 그 폴더의 폴더 확인도 막고 반대도 같다. 명세 "폴더 목록"의 "열쇠는 커넥터 이름과 설정"과 맞다.
- 처음 쓸 때는 04가 병합되지 않아 권한 표가 없었다. 04가 먼저 병합되어, 아래 "04 병합 뒤" 절대로 이 브랜치가 표의 두 줄(`operate`, 토큰 허용)을 더했다.

## 손으로 본 것

- `%00`(NUL)을 질의에 싣는 문제(08에서 미룬 것)를 폴더 목록에서 재 봤다. `path`에 NUL이 있으면 모양 규칙이 데이터베이스에 닿기 전에 422로 거절한다. `for_source`의 NUL은 파이썬에서만 견주어 200이다. 둘 다 시험으로 본다. 문서 목록 `q`·`key`·`group`의 NUL 500은 이 티켓의 범위 밖이라 그대로다.
- 구현 중에도 변이를 넣어 시험이 빨개지는 것을 보고 되돌렸지만, 어느 변이였는지는 세션 요약에 남지 않아 여기 적지 않는다. 공유 술어로 모은 뒤에는 `_is_prefix`를 토막이 아닌 글자 앞머리 견줌(`"/".join(longer).startswith("/".join(shorter))`)으로 바꾸는 변이를 다시 넣었다. `tests/app/test_source_folders.py::test_이름만_앞머리가_같은_폴더는_겹치지_않는다`와 `tests/app/test_pull_sources_overlap.py::test_답하지_않는_원천과는_토막_단위로_견주어_이름이_앞머리만_같으면_겹치지_않는다`가 빨개졌고(2 failed, 19 passed) 되돌렸다. 두 판정이 같은 견줌을 쓴다는 것도 이 변이가 두 시험을 함께 깨는 것으로 보인다.

## 다시 돌린 명령

- `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`, `pnpm -C web verify`: 종료 코드 0.
- `uv run python tools/run_checks.py`: 통과(pytest 937.9초). 이 실행은 셀프 리뷰 반영 전이다. 반영 뒤에는 영향받는 시험 일곱 파일(118건)을 다시 돌려 통과했고 전체는 커밋이 부르는 pre-commit이 갈음한다.

## 셀프 리뷰(`/code-review origin/dev`, 기준 `a5cff30`)

표준 축과 명세 축을 나란히 돌렸다. 범위는 base `a5cff30`, 변경 파일 22개, 커밋 0개, 미추적 6개다. Critical과 Major는 없었다.

**고친 것**

- 원천 만들기의 겹침 판정과 폴더 목록이 같은 술어를 두 벌 갖고 있었다(표준 축 냄새, 명세가 두 판정이 같아야 한다고 못 박은 곳). `source_folders.py`에 `live_server_path_config`, `folder_of`, `text_overlaps`로 모아 두 쪽이 쓴다.
- 이 모으기에서 `nfc_segments("")`가 `()`를 내도록 해 둔 것이 옛 `_nfc_segments`와 달랐다(`_text_overlaps("", "x")`가 거짓에서 참으로 바뀜. 빈 폴더는 모양 규칙이 막아 닿지 않는 경로). 옛 동작대로 빈 글자를 빈 토막 하나로 돌려놓고, 부모 폴더 자신(빈 경로)만 폴더 목록에서 따로 다룬다.
- 거짓이 된 주석을 고쳤다. `server/app.py`의 "입력은 모두 요청 본문이다", `registry.py` 머리의 "확인 셋"과 한도 상수 주석, `guard.py` 머리의 호출 종류 나열, `errors.py`의 `source_unreadable`이 Problem Details에도 쓰인다는 한 줄, `admin_api.py`와 `admin_models.py`의 모듈 첫 줄.
- 그룹 이름순을 재는 시험이 없었다(HTTP 시험은 그룹이 `default` 하나뿐). 어댑터 시험 `test_catalog_list_groups.py`를 더했다.
- 시험의 약한 단언과 같은 입력의 두 번 호출을 정리했다. 오류 글에 `가`가 없다는 단언을 고정된 두 문장 가운데 하나라는 단언으로 바꿨다.

**남긴 것**

- 막힘 기억의 열쇠가 적은 글자 그대로라서 같은 폴더를 `X`와 `X/`로 적거나 NFC와 NFD로 적으면 서로 다른 열쇠였다. 아래 PR 직전 리뷰가 같은 지적을 냈고 거기서 고쳤다.
- `path`로 숨김 폴더를 직접 적으면 내려가진다(`.hid/x` 200). 명세는 목록에서 내지 않는다고만 하고, 서버 경로 원천의 폴더 설정이 같은 규칙이다.
- 공백만인 `path`는 Windows에서 404가 아니라 503이다. 서버 경로 원천 쪽과 같은 규칙을 재사용한 결과다.
- 냄새 판단: `_list_blocking`과 `_locate_blocking`의 내려가는 반복, `registry.list_folders`와 `_guarded_folder`의 꼬리, `FolderLister` Protocol(실제 타입은 `ConnectorRegistry`지만 좁은 인터페이스를 시험의 가짜가 채우기 쉽다), `GroupResponse`가 작업·문서 모델 파일에 있는 것은 모두 판단 항목이라 그대로 뒀다.
- `admin_source_api.py`의 "10초"는 응답 설명 글이라 상수를 끌어오지 않았다.

## PR 직전 리뷰(`coderabbit-review`, CLI 축)

CLI는 끝까지 돌았고(`review_completed`, `Seat: not assigned`) 지적은 3건이었다. 유효 1, 보류 1, 오탐 1이고, 에이전트가 코드를 읽고 겨냥한 주장 넷 가운데 둘에서 보충이 나왔다. 아래는 받은 이 턴에 옮겼다.

**고친 것**

- (유효, Minor) 폴더 목록의 막힘 기억 열쇠가 요청 글자 그대로라 `docs`와 `docs/`, NFC와 NFD를 다른 폴더로 봤다. `registry.list_folders`가 열쇠로 쓰는 `folder`를 끝의 `/`를 떼고 NFC로 맞춘 글자로 한다. 시험 `test_끝의_슬래시만_다른_같은_폴더도_기다리지_않고_바로_503이다`를 더했다. NFD 쪽은 이 PC(Windows)의 폴더 이름 찾기가 정규화를 하지 않아 같은 시험으로 만들 수 없어 시험하지 않았다(코드는 NFC로 맞춘다).
- (겨냥한 주장 1의 보충) 같은 폴더의 폴더 확인과 목록이 서로 막는다는 말을 재는 시험이 없었다. 두 방향을 하나씩 더했다. `test_폴더_목록이_끊긴_폴더는_같은_폴더로_원천을_만드는_요청도_기다리지_않고_거절한다`, `test_원천_만들기가_끊긴_폴더는_같은_폴더의_폴더_목록도_기다리지_않고_503이다`. 설정에 `folder` 말고 다른 칸이 있으면 열쇠가 달라진다는 보충은 서버 경로 커넥터의 폴더 확인이 `folder` 칸만 저장하므로 지금 경로에서는 닿지 않는다.
- (놓친 것, Major) 변이 표의 원문 넷이 코드를 옮기며 사라졌다. `.scratch/source-sync/probes/pull_sources_mutations.toml`의 세 변이(5. 폴더가 지금 없는 원천과 글자로도 견주지 않는다, 6. 고치는 원천 자신의 폴더와도 겹친다고 본다, 19. 글자로 견줄 때 NFC로 맞추지 않는다)와 `schedule_mutations.toml`의 한 변이(15. 서버가 시간대 설정을 읽지 않고 서울로 계산한다)를 새 자리에 맞춰 고쳤다. `--check`로 원문이 한 번씩 있는 것을 보고(`변이 21 모두`, `변이 22 모두`), `--since a5cff30`으로 고른 네 변이를 실제로 돌려 모두 기대대로 빨강을 봤다(`변이 3 모두 기대대로`, `변이 1 모두 기대대로`). 되돌린 뒤 `git status`에 변이가 남지 않았다.
- (겨냥한 주장 4의 보충) `errors.py` 주석의 줄 나눔이 어긋났다(`source_protected`는 `default`와 앞에서 끊김). 다음 줄과 같이 이어 붙였다.

**남긴 것**

- (보류, Minor) `directory.scan()`이 폴더 안의 모든 항목을 이름순으로 정렬하고 항목마다 `os.stat`을 한다. 항목이 아주 많은 폴더는 10초 한도에 걸려 503이 될 수 있다. 얼마나 큰 폴더에서 걸리는지 재지 않았다. 명세가 1000개 넘는 폴더의 목록을 말하지만 파일이 많은 폴더의 시간은 말하지 않는다. 필요가 보이면 목록 전용 순회를 따로 만든다.
- (오탐) `text_overlaps`의 NFC 질문은 `tests/app/test_pull_sources_overlap.py`의 NFD 저장·NFC 새 폴더 시험이 이미 본다. 변이 19가 그 시험을 깨는 것으로 다시 보였다.

**다시 돌린 명령**: `uv run ruff format .`, `uv run ruff check .`, `uv run pyright`(0 errors), `tests/server/test_admin_source_folders.py`와 `tests/adapters/test_server_path_list_folders.py`(42건 통과). 전체 검사는 커밋이 부르는 pre-commit이 갈음한다.

**커밋 시도의 흔들림**: 첫 커밋 시도의 pre-commit에서 `tests/server/test_admin_pull_source_stuck_calls.py::test_답하지_않는_것으로_기억된_원천과는_기다리지_않고_글자로_견준다`가 `1.437 < 1.0`으로 한 번 실패했다(6235개 가운데 하나. 나머지 6234개 통과). 이 시험은 기억된 원천과 글자로 견주는 겹침 판정의 속도를 재는 것이고, 이 변경이 그 판정을 공유 함수로 옮겼으므로 겹침 쪽의 변화가 원인인지 따로 봤다. 그 파일 열세 건을 단독으로 돌리니 모두 통과했다(209.70초). 이 변경의 겹침 판정은 디스크를 부르지 않는 글자 견줌 그대로라 새 호출이 늘지 않았고, 부하 속 시간 단언이 넘은 사례로 보고 일지에만 적는다(`admin 08`과 `admin 02`의 일지가 같은 파일의 같은 종류 실패를 적었다).

## PR 봇 회차

- 첫 회차. CodeRabbit은 무료 한도로 리뷰를 하지 못했다(`Review rate limited`. 이 PR 직전 리뷰는 위 CLI 축이 했다). claude-review는 Critical·Major 없이 Minor 하나를 냈다. `ConnectorRegistry.list_folders`의 독스트링이 기억의 열쇠를 `{"folder": folder}`로 적어 구현(끝의 `/`를 떼고 NFC로 맞춤)과 달랐다. 맞는 지적이라 독스트링을 구현대로 고쳤다(포트의 계약 글이라 다른 구현을 만드는 사람이 읽는다). 검사 아홉이 모두 초록이었다(`verify` 포함).
- 반영 커밋의 pre-commit에서 이 변경이 더한 시간 단언 시험 넷(`tests/server/test_admin_source_folders.py`의 돌아오지 않는 폴더 시험, 끝의 슬래시 시험, 두 방향 시험 둘. 모두 기다리지 않고 답해야 하는 쪽의 `PROMPT_SECONDS`)이 부하 속에서 1초 상한을 넘었다(6235개 가운데 4개 실패. 출력에서 읽은 값은 1.75초와 1.45초 둘이다). 상한을 홀로 돌린 시간(0.1초)의 열 배로 둔 것이 검사 러너의 프로세스 나눔 속에서는 모자랐다(`.claude/rules/tests.md`의 시간 단언 항목). 끊긴 폴더를 기다렸다면 호출 한도만큼 걸리므로 한도를 2초에서 4초로, 기다리지 않는 상한을 1초에서 3초로 올려 둘이 여전히 갈리게 했다. 이 파일을 단독으로 돌려 모두 통과했다.
- 같은 커밋의 다음 시도에서는 기존 시험 `tests/server/test_admin_pull_source_stuck_calls.py::test_한도를_넘긴_요청이_끝난_뒤_다른_원천을_만드는_요청은_기다리지_않고_지난다`가 `1.422 < 1.0`으로 흔들렸다(6235개 가운데 1개). 이 파일은 첫 커밋 시도에서도 다른 시험 하나가 같은 모양으로 흔들렸고(위 "커밋 시도의 흔들림") `admin 08`, `admin 02`의 일지도 같은 파일의 같은 실패를 적었다. 이 변경이 그 파일의 도우미를 뽑으며 닿은 김에 같은 방식으로 한도를 2초에서 4초로, 기다리지 않는 상한을 1초에서 3초로 올렸다. 파일을 단독으로 돌려 통과했다.

## 04 병합 뒤(`origin/dev` 261f3aa를 합침)

- 04(쿠키 로그인과 요청 출처 검사)가 먼저 병합되어 `origin/dev`를 이 브랜치에 합쳤다. 글자 충돌은 `src/rag_engine/server/app.py`(04의 인증 라우터와 `guard`, 이 브랜치의 공유 `registry`)와 `tests/server/test_openapi_contract.py`(`OPERATION_COUNT`)에서 났고 둘 다 두 쪽을 모두 살려 풀었다. `OPERATION_COUNT`는 32다.
- `openapi.json`은 `uv run python tools/export_openapi.py`로, 화면의 API 코드는 `pnpm -C web generate:api-client`로 다시 냈다.
- 권한 표(`src/rag_engine/server/permissions.py`)에 `list_groups`와 `list_source_folders`를 `operate`·토큰 허용 줄로 더했다. 표를 모든 경로에 대 보는 `tests/server/test_permission_table.py`가 처음에 2건 빨개졌다. 폴더 목록이 503을 냈기 때문이다. `world` 고정물이 서버를 띄울 때 `RAG_SOURCES_DIR`의 기본값 `/sources`가 이 PC에 없었다. 고정물이 빈 임시 폴더를 만들어 그 값으로 주게 고쳤다(`tests/server/conftest.py`). 경로를 더하는 티켓의 시험이 서버 폴더 설정에 기대지 않게 하려는 것이다.
- 합친 뒤 영향받는 시험 일곱 파일(117건)과 `pyright`, `ruff`, `pnpm -C web verify`가 통과했다. 전체 시험은 커밋이 부르는 pre-commit이 갈음한다.
- 나란히 도는 07(PR #136)이 같은 파일(`openapi.json`, `permissions.py`, `errors.py` 등)을 고친다. 07이 나중에 병합되면 07 쪽이 같은 합침과 계약 재생성을 한다. 이 브랜치는 07의 권한 표 줄을 더하지 않는다.

## 07 병합 뒤(`origin/dev` 8a325b9를 한 번 더 합침)

- 07(동기화 취소, #136)이 먼저 병합되어 `origin/dev`를 한 번 더 합쳤다. 글자 충돌은 `domain/errors.py`(오류 코드 주석과 개수 문장), `server/admin_source_api.py`(독스트링과 import), `tests/domain/test_errors.py`(시험 이름), `tests/server/test_openapi_contract.py`(`OPERATION_COUNT`)에서 났고 둘 다 살려 풀었다. 문제 코드는 스물아홉(`folder_not_found`와 `sync_not_running`이 더해졌다), 오퍼레이션은 33개다.
- `openapi.json`과 화면의 API 코드는 dev 쪽 파일을 받은 뒤 `tools/export_openapi.py`와 `pnpm -C web generate:api-client`로 다시 냈다. 07의 권한 표 줄(`cancel_sync`)은 자동으로 합쳐져 있었다.
- 07이 새로 만든 시험의 가짜 레지스트리 `tests/support/gated_connectors.py`의 `GatedRegistry`에는 이 브랜치가 포트에 더한 `list_folders`가 없어 pyright가 8건 빨갰다. 다른 가짜 레지스트리처럼 `NotImplementedError`를 올리는 `list_folders`를 더했다.
- 합친 뒤 ruff, pyright, `lint-imports`, `pnpm -C web verify`와 영향받는 시험 일곱 파일이 통과했다. 전체 시험은 커밋이 부르는 pre-commit이 갈음한다.

## PR 봇 회차(병합 뒤 푸시 0ff7c51)

- 검사 열한 개가 모두 초록이었다(`verify`, `python`, `web`, `standalone` 포함). claude-review는 지적 없음이었다. CodeRabbit이 Minor 둘을 냈다. 하나는 `registry.py`에서, 다른 하나는 `tests/server/test_admin_source_folders.py`에서 같은 이야기다. 폴더 목록 호출의 막힘 열쇠는 끝의 `/`를 떼고 NFC로 맞춘 글자인데, 폴더 확인(`_guarded_folder`)은 저장된 원천 설정의 글자를 그대로 쓴다. 저장된 설정이 끝에 `/`가 있거나 NFD 글자면 두 열쇠가 달라 서로를 막지 못한다는 것이다.
- 고치지 않고 남겼다. 이유: Critical·Major가 아니고(영향은 멈춘 폴더 하나로 한정되며 호출마다 10초 뒤 503으로 끝난다) 두 번째 봇 회차는 Critical·Major만 고친다. 같은 열쇠 규칙을 폴더 확인 쪽에도 쓰는 일은 `ConnectorCallGuard`의 열쇠를 호출 장치 안에서 한 곳으로 정하는 변경이라 이 티켓의 범위를 넘는다. 이 PR이 보장하는 것은 폴더 목록끼리의 별칭(끝의 `/`, NFC)이 같은 열쇠가 되는 것이고, 폴더 확인과의 열쇠 일치는 저장된 설정이 이미 정규화된 경우에만 성립한다.
