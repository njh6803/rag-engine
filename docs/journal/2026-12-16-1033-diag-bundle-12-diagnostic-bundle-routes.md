# diag-bundle 12: 진단 묶음의 관리 API 경로 넷 · 2026-12-16

`diag-bundle` 티켓 묶음의 열두째 티켓(`.scratch/diag-bundle/issues/12-diagnostic-bundle-routes.md`)을 `/implement`로 구현한 세션의 기록이다(Sonnet 5.5 / high). 브랜치는 `feature/12-diagnostic-bundle-routes`이고 작업은 같은 이름의 워크트리에서 했다. 일이 일어난 차례대로 절을 덧붙인다.

## 준비

- 주 체크아웃이 아니라 새 세션에서 `EnterWorktree`로 워크트리에 먼저 들어간 뒤 브랜치를 티켓 이름에 맞췄다. 이 세션은 `tidy-checkouts`를 돌지 않았다(첫 세션이 돈다).
- 05 일지 끝의 "다음"과 05 티켓의 `## Comments`를 읽고 시작했다. 05가 넘긴 일(쓰기가 실패해 `DiagFolderError`가 올라오면 점검별 로그와 `diag_partial_cleanup_failed`가 남지 않는다)을 시작할 때 수용 기준 한 줄로 더했다.
- 컨텍스트가 한 번 압축되어 중간부터는 요약을 이어받아 일했다.

## 한 일

- 도메인: 오류 코드 넷(`diagnostic_bundle_not_found` 404, `diagnostic_bundle_in_progress` 409, `diagnostic_folder_unavailable` 503, `diagnostic_bundle_write_failed` 503)을 `errors.py`에 더하고 `problems.py`에 HTTP 코드와 제목을 달았다. 새 파일 `domain/diag_bundle_reading.py`는 가장 최근 묶음을 너그럽게 읽는다. 모르는 칸과 이름을 모르는 점검은 넘기고, 읽을 수 없는 파일(JSON이 아님, `format`이 1이 아님, `checks`가 목록이 아님, 아는 점검의 모양이 틀림)은 `None`을 낸다.
- 유스케이스: 새 파일 `app/manage_diag_bundles.py`에 폴더 확인, 목록(훑은 뒤 열기 전에 사라진 묶음은 빼고 그다음 묶음을 연다), 내려받기, 삭제, 생성 잠금(`CreationGate`)을 두었다. 폴더 오류는 503으로, 없는 묶음은 404로 바꾼다. `create_diag_bundle`은 묶음 쓰기가 실패하면 점검 결과만 실은 `DiagBundleNotWrittenError`(`DiagFolderError`의 하위)를 올린다. 원인 문장과 예외의 글은 싣지 않는다.
- 어댑터: `diag_bundle_log.py`의 `log_write_failed`가 그 오류에서 점검별 로그와 `diag_partial_cleanup_failed`를 먼저 남기고 `diag_bundle_failed`로 끝낸다. 서버 경로와 `diag create` 명령이 같은 도우미를 쓴다.
- 서버: 새 파일 `server/admin_diag_bundle_api.py`에 경로 넷(`list_diagnostic_bundles`, `create_diagnostic_bundle`(201), `download_diagnostic_bundle`, `delete_diagnostic_bundle`(204))을 두고 `app.py`가 `manage_system` 권한으로 조립한다. 요청마다 폴더를 먼저 확인하고, 이름은 폴더를 보기 전에 꼴로 거른다. `create_app`에 `service_reach`를 시험이 바꿔 끼우는 자리로 더했다.
- 계약과 화면: `openapi.json`과 화면 API 코드를 다시 만들었고(계약 시험의 `OPERATION_COUNT` 59에서 63), `contract.test-d.ts`에 경로, 스키마를 더하고 `messages.ts`에 오류 코드 넷의 화면 문구를 더했다.

## 검증

- 시험은 가짜 폴더로 도는 단위 시험과 실제 uvicorn과 테스트 PostgreSQL로 도는 서버 시험이다. 구현을 먼저 짓고 시험을 뒤에 썼다. 그래서 `tools/mutate.py`로 변이를 넣어 빨강을 확인했다(표 `.scratch/diag-bundle/probes/diag_bundle_routes_mutations.toml`, 변이 열한 개).
- 변이가 잡은 것: 시스템 권한을 관리자 쿠키와 인증 토큰에 여는 것, 권한 표의 줄 하나를 빼는 것, `nosniff` 머리를 빼는 것, 이름 꼴을 거르기 전에 폴더부터 보는 것, 쓰기 실패 때 점검별 로그를 빼는 것, 점검 완료 로그에 원인 문장을 싣는 것, 사라진 묶음을 목록에 남기는 것, 잠금에서 `finally`를 빼는 것, `format`의 참거짓을 1로 받는 것, 깊은 중첩 JSON의 `RecursionError`를 잡지 않는 것이다.
- 전체 러너(`tools/run_checks.py`)는 7903개가 통과하고 하나가 실패했다. 권한 표 시험(`test_표대로_시스템_관리자의_쿠키는_모든_줄을_연다`)이 진단 묶음 폴더가 설정에 없는 서버에서 목록을 불러 503을 받았다. 서버 시험의 공용 `world`(`tests/server/conftest.py`)가 진단 묶음 폴더를 임시 폴더로 주게 고쳐 통과시켰다.

## 셀프 리뷰

범위는 기준 `4d781dc`, 수정한 파일 17개, 미추적 9개, 커밋 0개다. 표준 축은 sonnet, high로, 명세 축은 세션의 모델로 돌렸다.

### 표준 축의 지적과 판정

- **Major, 깊게 중첩한 JSON이 `RecursionError`를 낸다.** `read_checks`가 `ValueError`만 잡아, 사람이 폴더에 넣은 파일이 가장 최근이면 목록이 500이 된다. 두 축이 모두 냈다. → 고쳤다. `(ValueError, RecursionError)`로 잡고 시험 둘(최상위와 `checks` 안의 깊은 중첩)을 더했다. 변이 하나가 그 시험의 빨강을 잰다.
- **Minor, `create_app` 독스트링의 "일곱"과 `service_reach` 설명 없음.** → "여덟"로 고치고 설명을 더했다.
- **Minor, `domain/diag_bundles.py`에 남은 미래형**("12번 티켓은 ... 쓰게 된다", "글로도 쓰게 되므로"). → 현재형으로 고쳤다.
- **Minor, 화면 문구가 명세와 다르다**(`diagnostic_bundle_in_progress`). 명세 475행은 "이미 진단 묶음을 생성하는 중입니다. 잠시 뒤 '새로 고침'을 누르세요."이고 사용자가 화면 동작 말을 "생성"으로 정했다(기억 `feedback-screen-action-words`). → 화면 문구를 명세 그대로로 고치고 서버의 제목과 잠금의 오류 글(`problems.py`, `CreationGate`)도 "생성하는 중"으로 맞췄다. 변이 표의 표지도 바꿨다.
- **Minor, 폴더 밖 이름 시험이 상태 코드만 본다.** 404나 422만 받아 이름이 폴더까지 갔는지는 가리지 못했다. → 폴더 어댑터의 `read`와 `delete`를 감시해, 폴더에 닿은 호출이 0임을 단언한다.
- **Minor, 티켓 항목에 시험이 없다**("읽은 뒤에 지워져도 답은 잘리지 않는다"). → 남겼다. 답은 파일을 바이트로 다 읽은 뒤 `Response(content=바이트)`로 내므로 읽은 뒤의 삭제가 답에 닿을 길이 없다. 그 길을 밟는 시험은 텅 빈 단언이 된다.
- **기준선 냄새.** 같은 `except DiagFolderError`를 503으로 바꾸는 줄이 네 번 나오는 것은 `_unavailable()`로 모았다. `DiagBundleNotWrittenError.removed_partials`는 지금 시험만 읽지만 `DiagBundleCreated`와 같은 네 칸을 나르는 자리라 남겼다. 계정 심기 코드가 같은 `world`와 `unavailable_world`도 남겼다(고칠 이득이 작다).
- 원칙 V(예외의 글이 새는 길), 층 경계, 이름 꼴의 거절(끝의 줄바꿈, 없는 날짜, 유니코드 숫자), 오류 코드 수 마흔여섯과 오퍼레이션 수 63의 잔존은 통과했다.

### 명세 축의 지적과 판정

- **(c) 깊은 중첩 JSON의 500.** 표준 축과 같다. 위에서 고쳤다.
- **(c) 가장 최근 묶음을 읽다 폴더 오류가 나면 `checks`가 `null`이다.** 명세가 `null`로 답하는 경우로 든 넷에 없는 확장이다. → 남기고 `manage_diag_bundles.py` 독스트링에 적었다. 폴더는 요청 앞에서 이미 확인했고, 한 묶음의 읽기 실패로 목록 전체를 막지 않으려는 것이다. 티켓 `## Comments`에도 적는다.
- **(b) 독스트링이 반쪽이다.** `create_diag_bundle.py`는 점검 로그를 `DiagBundleCreated`가 싣는다고만 적었고, `manage_diag_bundles.py` 머리는 503이 목록의 가장 최근 읽기에는 해당하지 않는다는 말이 없었다. → 둘 다 고쳤다.
- **(b) 변이 표 머리가 "구현을 먼저 짓고 나서 썼다"고 적었다.** 원칙 I을 어긴 사실이다. → 그대로 둔다. 정직한 기록이고 그래서 변이로 빨강을 확인했다.
- **(d) 생성 중에 끊겨 `CancelledError`가 나면, 쓰기 스레드가 이름을 건 뒤라면 그대로 끝나고 잠금은 풀린다.** 그 틈에 들어온 둘째 생성과 겹쳐 돌 수 있다. 이름은 덮어쓰지 않고 다음 초로 밀리며 임시 파일은 한 시간 전에는 치우지 않아 데이터는 안전하다. 명세가 "끊겨도 잠금은 풀린다"로 허용한 틈이다. → 남겼다.
- **(d) 가장 최근이 아닌 묶음이 훑은 뒤 사라지면 `items`에 남는다.** 목록은 훑은 때의 모습이고 그 사이에 사라진 묶음은 `items`에 남는다(그 묶음의 내려받기는 404다. PR 직전 리뷰가 이 문장의 첫 판정을 바로잡았다). 명세의 "훑는 도중에 사라진 파일은 뺀다"는 폴더 어댑터의 훑기가 이미 지킨다. → 남겼다.
- 경로 넷의 메서드, 경로, 상태 코드, 응답 칸의 이름과 차례, 권한, 응답 머리 넷, 20초 한도, 폴더 없음 문구는 명세와 맞았다.

### 다시 돌린 명령

- `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`(0 오류), 고친 자리의 시험 167개, `pnpm -C web verify`(58 파일, 1691 시험)가 초록이다.

## PR 직전 리뷰

커밋 `8eefd631`(기준 `4d781dca`)을 CodeRabbit CLI 리뷰와 버그·성능 리뷰(`bug-perf-review`)에 함께 넘겼다. 버그·성능 리뷰에는 셀프 리뷰를 반영하며 새로 쓴 문장을 밀 주장으로 나열했다(깊은 중첩 `RecursionError`, 목록의 폴더 오류 확장, `DiagBundleNotWrittenError`의 고정 글, 끊김 틈의 안전 주장, 일지의 사실 주장, 읽은 뒤의 삭제).

### 버그·성능 리뷰의 지적과 판정

- **Major, 짝 없는 서로게이트(`\ud800`)가 든 `message`나 `code`를 글로 받아 목록이 500이 된다.** 묶음이 JSON으로는 올바르지만 응답을 UTF-8로 내보내다 `UnicodeEncodeError`가 난다. `read_checks`의 "글이면 받는다"가 이 값까지 받는 것이 원인이고, 지울 때까지 화면이 목록을 못 불러 화면에서는 지울 수 없다. `RecursionError`와 같은 종류의 구멍이다. → 고친다. 이름을 아는 점검의 `code`와 `message`를 `encode("utf-8")`로 시험해 실패하면 그 묶음을 읽지 못한 것(`None`)으로 센다. 시험을 더한다.
- **Minor, `read_checks`가 이벤트 루프에서 돈다.** 사람이 넣은 아주 큰 파일(67MB를 재면 약 1.1초)이 가장 최근이면 루프가 그만큼 막힌다. 서버가 만든 묶음은 약 400바이트다. → `asyncio.to_thread`로 옮긴다. 크기 상한은 두지 않는다. 사람이 넣은 파일일 때만 생기는 일이고 상한의 값을 명세가 정하지 않았다. 내려받기가 파일을 통째로 읽는 것도 같은 까닭으로 남긴다.
- **Minor, 일지의 문장 "열지 않는 항목이라 응답에서 관측되지 않는다"가 틀리다.** 가장 최근이 아닌 묶음이 훑은 뒤 사라지면 `items`에 그대로 남아 있고 그 묶음의 내려받기는 404다. → 문장을 "목록은 훑은 때의 모습이고 그 사이에 사라진 묶음은 `items`에 남는다"로 고친다.
- 따라가 보고 닫은 것: `True`와 `1.0`은 `None`이고, 깊이 50만 중첩과 BOM이 붙은 파일과 4300자를 넘는 정수가 든 파일도 `None`이다. 실제 `LocalDiagBundleFolder.write`를 두 스레드로 같은 시각에 겹쳐 돌려 보니 이름이 덮어써지지 않고 하나는 다음 초로 밀렸으며, 첫째를 끊은 경우에도 둘째가 온전히 남았다(끊김 틈의 안전 주장이 맞다). 오류 코드 46개, 변이 11개, `OPERATION_COUNT = 63`, 화면 문구와 명세 475행의 일치도 맞았다.

### CodeRabbit CLI의 지적과 판정

- **파일 크기의 상한이 없다(사람이 넣은 큰 파일을 목록이 통째로 읽는다).** → 남긴다. 버그·성능 리뷰가 같은 지점을 이미 냈다. 상한의 값은 명세가 정하지 않았고, 서버가 만든 묶음은 약 400바이트라 사람이 넣은 파일일 때만 생기는 일이다. 값은 명세 결정이라 이 티켓이 정하지 않는다. 파싱 때문에 이벤트 루프가 막히는 부분만 `asyncio.to_thread`로 고쳤다.
- **"생성 전체의 한도는 20초다"라는 독스트링이 틀린 것 같다(묶음을 쓰는 시간이 한도 밖이다).** → 말은 맞고 거짓 양성은 아니다. 20초는 점검에만 걸리고 쓰기는 한도 밖이라, 독스트링을 "점검 전체의 한도는 20초다(묶음을 쓰는 일은 그 한도 밖이다)"로 고쳤다.
- **`DiagBundleNotWrittenError`의 독스트링이 "치운 일"이라고 써 낡은 임시 파일을 치우지 못한 경우를 가린다.** → 고쳤다. "치우지 못한 일의 로그"로 바로잡았다.
- **짝 없는 서로게이트와 `read_checks`의 이벤트 루프 점유.** 버그·성능 리뷰의 같은 지적과 겹쳐 위 절의 판정으로 고쳤다.

### 반영 뒤 다시 돌린 명령

- 서로게이트 시험 셋(도메인 둘, 서버 하나)과 열두 번째 변이(`diag_bundle_routes_mutations.toml` 12번, 기대 빨강·결과 빨강)를 더했다. `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`(0 오류), `uv run lint-imports`(계약 2 유지)가 초록이다. 영향받는 시험 파일 여덟 개(진단 묶음 읽기·관리·생성·로그·관리 API·계약·권한 표·오류 코드)는 193개가 모두 통과했다. 웹은 이 반영에서 바뀌지 않아 다시 돌리지 않았다. 전체 검사는 커밋의 pre-commit이 돌린다.

### origin/dev 합치기(티켓 06의 병합 뒤)

- 푸시 직전 `origin/dev`에 티켓 06(#202)이 들어와 합쳤다. 글자 충돌은 `create_diag_bundle.py`의 `create_diag_bundle` 독스트링 한 곳이었고, 06의 `read_limit` 설명과 이 티켓의 `DiagBundleNotWrittenError` 문장을 한 문장으로 이었다.
- 글자 충돌 밖의 어긋남 둘을 고쳤다. 06이 `CreateDiagBundleDeps`에 `schema`와 `migration_chain`을 필수 칸으로 더해 서버 조립(`server/app.py`)이 타입 오류가 됐다. 06이 독스트링으로 일러 둔 대로 서버가 이미 가진 엔진을 돌려주는 `PostgresSchemaRevisionReader(lambda: engine)`와 `revision_chain()`을 넘기고 `dispose`는 부르지 않는다(엔진은 서버의 lifespan이 닫는다). 둘째로 점검이 하나에서 둘(데이터베이스, 마이그레이션)이 되어, 점검이 하나라고 가정한 내 시험 셋(`test_create_diag_bundle.py` 둘, `test_admin_diag_bundles.py` 하나)을 둘로 고쳤다.
- 합친 뒤 `uv run ruff check .`, `uv run ruff format --check .`, `uv run pyright`(0 오류), `uv run lint-imports`가 초록이고, 관련 시험(`tests/app`, `tests/domain`, 서버 관리 시험 셋, 명령 시험) 1564개 가운데 위 셋만 실패해 고쳤으며 고친 두 파일 98개가 통과했다.

## 회고

후보 여섯을 냈다. 승인 넷(회차 둘, 새 항목 둘), 기각 둘, 넘김 없음. 만료할 항목은 없었다.

- **승인: `stale-editor-pyright-diagnostics`의 3회차.** 사건: 파일을 고칠 때마다, 그리고 `origin/dev`를 합친 뒤에 편집기가 `reportUnknown*`, `Attribute "MIGRATION" is unknown`, `is not defined` 같은 진단을 수십 줄 붙였다. `uv run pyright`는 매번 0 오류였다. 층: 검사가 판정하는 것이 아니라 읽는 쪽의 판단이라 `CLAUDE.md` 환경 함정 한 줄 후보로 두고 다섯 번째에 반영한다. 되돌림: 항목 파일의 승인 줄이다.
- **승인: `server-test-readtimeout-under-load`의 9회차.** 사건: 병합 커밋의 pre-commit pytest가 `test_admin_backup_schedules.py`의 시험 하나(`httpcore.ReadTimeout`)로 26분 끝에 막았고, 그 파일만 홀로 돌리자 통과했다. 이 항목은 이미 8회차라 chore 계기다. 이 PR은 기능 PR이라 시험을 고쳐 싣지 않았다.
- **승인: 새 항목 `precommit-oom-under-sibling-sessions`(만료한 `concurrent-checks-exhaust-memory`의 4회차).** 사건: 둘째 시도에서 `pyright-linux`가 Node 메모리 부족으로, `run-hooks`가 종료 코드 3221225773으로, `pytest`가 `access violation`과 4200초 한도로 죽었다. 실패한 시험은 없었는데 70분이 갔고 셋째 시도에서 같은 변경이 통과했다. 층: `tools/run_checks.py`가 부하를 알리는 한 줄(막지 않는다). 되돌림: 새 파일 하나다.
- **승인: 새 항목 `human-file-parse-exception-gaps`(3회차).** 사건: 사람이 폴더에 둘 수 있는 파일을 읽는 `read_checks`가 `RecursionError`(셀프 리뷰 두 축)와 짝 없는 서로게이트(PR 직전 `bug-perf-review`)를 빠뜨렸다. 같은 꼴을 backup-upgrade 05의 셀프 리뷰도 잡았다(`tests/adapters/test_backup_folder_deep_json.py` 독스트링). 층: 검사로 옮기면 `json.loads`가 받는 바이트의 출처를 몰라 거짓 양성이 많아, `CODING_STANDARDS.md`의 판단 기준 한 줄 후보로 둔다. 되돌림: 새 파일 하나다.
- **기각: 병합으로 들어온 06이 `CreateDiagBundleDeps`에 필수 칸을 더해 서버 조립이 어긋나고, 점검이 하나에서 둘이 되어 내 시험 셋이 깨진 것.** 글자 충돌은 한 곳이었고 나머지는 `uv run pyright`와 pytest가 합친 직후 바로 잡았다. 이미 있는 검사가 그 자리에서 알렸다.
- **기각: 독스트링과 주석을 고친 뒤 줄 길이(E501)가 두 번 넘친 것.** 편집 뒤 훅이 그 자리에서 알렸고 `tools/rewrap_comments.py`로 바로 고쳤다.

## 다음

- **티켓 13이 시스템 화면의 릴리스와 묶음 목록을 그린다.** 이 PR의 목록 응답(`latest.checks`가 `null`이면 "가장 최근 묶음을 읽지 못함")과 오류 코드 넷(`diagnostic_folder_unavailable`, `diagnostic_bundle_not_found`, `diagnostic_bundle_in_progress`, `diagnostic_bundle_write_failed`)의 화면 문구가 이미 `web/apps/admin/api/failure/messages.ts`에 있다. 14가 생성과 명령 절을, 15가 설치 안내와 일곱 장면을 이어 한다(15는 11도 기다린다).
- **후속 후보(Minor): 사람이 폴더에 넣은 큰 파일의 크기 상한.** 목록이 가장 최근 묶음을, 내려받기가 고른 묶음을 통째로 읽는다(67MB는 파싱에 약 1.1초이고 지금은 스레드에서 돈다). 상한의 값을 명세가 정하지 않아 명세 결정이 먼저다. 서버가 만든 묶음은 약 400바이트라 사람이 넣은 파일일 때만 생긴다.
- **회차 5 이상 대기열 항목은 chore 배치 계기로 이미 서 있다**(`server-test-readtimeout-under-load` 9회차를 포함해 스물일곱 개). 이 기능의 마지막 티켓(15)을 닫은 뒤에 `next-session`이 고른다.
