# admin 02: 서버 계약 파일 `openapi.json`과 화면의 API 코드를 세운다 · 2026-12-01

`admin 01`을 병합한 뒤 `next-session`이 낸 지시문으로 연 세션의 기록이다(Sonnet 5.5 / high). 시작 프롬프트는 `/implement .scratch/admin/issues/02-openapi-contract-and-api-client.md`이고, 브랜치는 `feature/02-openapi-contract-and-api-client`, 작업은 워크트리 `02-openapi-contract-and-api-client`에서 했다. 나란히 도는 티켓은 `03-operator-account-schema-and-commands`다.

## 준비

- 주 체크아웃이 `origin/dev`보다 뒤라서 `tidy-checkouts`로 당겼고(`ff9425d`에서 `dd8517b`), 병합된 워크트리 둘(`admin-spec`, `admin-tickets`)을 지웠다. `admin-tickets`는 쉬는 세션이 작업 디렉터리로 쥐고 있어 `end-holders`로 그 프로세스를 끈 뒤 지웠다.
- `tools/sibling_overlap.py`는 번호 겹침이 없다고 했다. 워크트리 `glossary-release-number-names`가 `src/rag_engine/server/admin_knowledge_base_api.py`와 `docs/constitution/README.md`를 함께 고치고 있어, 나중에 병합하는 쪽에 글자 충돌 후보다.

## 한 것

- 서버 조립을 둘로 나눴다. `assemble_app`이 FastAPI 앱과 라우트 목록을 만들고, `create_app`이 그 위에 미들웨어 둘을 씌운다. 계약 파일을 내보내는 쪽이 미들웨어 없이 앱만 쓰려는 것이다.
- `rag_engine.server.contract`가 계약 파일의 내용을 정한다. 설정을 고정 값으로 지어(환경과 `.env`를 읽지 않는다) 어느 기계에서 내보내도 같은 글이 나오고, 제품 번호 칸(`info.version`)은 `0.0.0`으로 고정한다. 내보내기 도구는 `tools/export_openapi.py`다. 파일이 서버와 같은지는 도구가 아니라 파이썬 시험(`tests/server/test_openapi_contract.py`)이 언제나 본다.
- 모든 REST 경로 26개에 `operation_id`를 적었다(`get_health`, `list_tokens`, `create_source`처럼 동사와 대상). 파이썬 시험 `tests/server/test_openapi_contract.py`가 커밋된 파일이 서버와 같은지, 모든 라우트에 이름이 있는지, 자동 이름 꼴이 남지 않았는지 본다. 데이터베이스가 필요 없어 언제나 돈다.
- 화면 쪽은 `web/packages/api-client`(`@rag-engine/api-client`)를 세웠다. `web/tools/generate-api-client.ts`가 `openapi.json`에서 `src/generated/openapi.ts`를 만든다(agent-os의 같은 이름 도구에서 대상을 하나로 줄여 옮겼다). `web verify`의 첫 단계 `check:api-client`가 다시 만든 결과와 커밋된 것이 바이트까지 같은지 본다. 타입 시험 `contract.test-d.ts`가 경로 목록과 오퍼레이션 이름과 응답 칸 이름을 고정한다.
- openapi-typescript 7.13.0(MIT)을 더했고 `docs/constitution/tech.md`에 적었다. 헌법 버전은 문구 수정이라 2.0.1로 올렸다.

## 손으로 본 것

- 서버 앱의 제목을 바꾸고 `openapi.json`을 다시 내지 않은 채 파이썬 시험을 돌렸다. 실패했고 "openapi.json이 지금의 서버와 다르다"를 말했다(되돌렸다).
- `openapi.json`에서 `list_tokens`를 `list_all_tokens`로 바꾸고 API 코드를 다시 만들지 않은 채 `pnpm -C web run check:api-client`를 쳤다. 종료 코드 1과 "생성물이 계약과 다르다"가 나왔다. 이어서 API 코드를 다시 만들고 `pnpm -C web run typecheck`를 치니 `contract.test-d.ts`의 오퍼레이션 이름 목록에서 TS2344로 실패했다. 화면의 타입 검사가 서버의 이름 변경을 잡는다(되돌렸다).
- 생성된 코드에 `any`, `as`, `@ts-` 가 있는지 `Grep`으로 찾았고 하나도 없었다. 재귀 `Json` 스키마도 이 서버의 계약에는 없고 `JsonValue`는 `unknown`으로 나온다. 그래서 agent-os와 달리 만드는 스크립트가 고칠 자리가 없다.

## 셀프 리뷰(`/code-review origin/dev`, 기준 `dd8517b`)

표준 축과 명세 축을 나란히 돌렸고, 보고를 받은 이 턴에 아래로 옮겼다.

**고친 것**

- `tools/export_openapi.py`의 `--check`를 지웠다. 같은 판정을 파이썬 시험이 이미 언제나 하고 있어 둘이 되풀이였고, 도구는 파일을 쓰는 일만 맡는다. 이에 맞춰 도구와 시험의 독스트링, `.claude/rules/server.md`, 이 일지의 문장을 고쳤다.
- `contract.py`의 상수 이름을 `CONTRACT_VERSION`에서 `FIXED_PRODUCT_NUMBER`로 바꿨다. 헌법 원칙 VII의 "계약 버전"과 이 칸(제품 번호)은 다른 말이라 같은 이름을 쓰면 읽는 사람이 섞는다. 쓰이지 않던 `build_contract_app`도 지웠다.
- `web/tools/generate-api-client.ts`의 머리 주석이 "만드는 차례는 셋"이라 적고 없는 `adjust` 단계를 가리켰다. 둘로 줄이고, 이 계약의 출력에는 `any`가 나오지 않아 고치는 단계가 없다고 적었다.
- 웹 검사 목록을 적은 살아 있는 문서 셋(`CLAUDE.md`, `README.md`, `.github/workflows/ci.yml`)에 "만든 API 코드가 계약 파일과 같은지" 단계를 더했다. `pnpm -C web verify`가 이 단계로 시작하게 바뀐 변경이라, 옛 목록이 남으면 거짓이 된다.
- `web/tools/generate-api-client.test.ts`의 거의 같은 헬퍼 둘을 하나(`checkWithEdit`)로 모았다.
- `tests/server/test_openapi_contract.py`의 26이라는 수를 상수 `OPERATION_COUNT`로 모았다. 실제로는 오퍼레이션 수를 세던 시험의 이름이 "스물여섯이 모두 계약 파일에 있다"라서, 하는 일에 맞게 바꿨다.

**남긴 것**

- 헌법 패치 번호(2.0.1)와 `tech.md` 수정은 ADR 0026이 정한 스택에 openapi-typescript를 적은 것이라 ADR 없이 올렸다. 리뷰는 이 올림에 사용자의 명시한 승인이 없었다고 짚었다. 병합 전 보고에서 사용자에게 알린다.
- 형제 `03-operator-account-schema-and-commands`는 헌법 2.0.2를 쓰고 있고 `CLAUDE.md`, `README.md`, `docs/constitution/README.md`, `docs/constitution/tech.md`를 함께 고친다. 나중에 병합하는 쪽이 글자 충돌을 푼다. 03이 서버 경로를 더하면 `OPERATION_COUNT`와 `contract.test-d.ts`의 고정 목록도 같이 고쳐야 한다.
- `glossary-release-number-names` 워크트리도 `admin_knowledge_base_api.py`와 `docs/constitution/README.md`를 고친다. 같은 이유로 글자 충돌 후보다.

**다시 돌린 명령**

- `uv run ruff format .`, `uv run ruff check .`, `uv run pyright`, `uv run lint-imports`: 모두 종료 코드 0.
- `uv run pytest tests/server/test_openapi_contract.py tests/tools/test_export_openapi.py`: 종료 코드 0.
- `pnpm -C web verify`: 종료 코드 0.
- `uv run python tools/sibling_overlap.py`: 번호 겹침 없음.
- 전체 `pytest`와 나머지 검사는 커밋이 부르는 pre-commit이 갈음했다. 커밋 `fad75bd`에서 `web`(83.0초, `openapi.json`이 든 커밋이라 돌았다), `pytest`(784.1초), `pyright`, `pyright-linux`, `lint-imports`, `check-type-escapes`, `check-instructions`, `run-hooks`, 헌법 버전 검사가 모두 통과했다.

## PR 직전 리뷰(`coderabbit-review`, CLI 축)

CLI는 끝까지 돌았다(`review_completed`, `Seat: not assigned`, 지적 7건). 판정은 유효 5, 보류 1, 오탐 1이었고 아래로 옮겼다.

**고친 것**

- `ingest_document`가 같은 본문을 다시 올렸을 때의 200을 계약에 적지 않았다(`ingest_api.py`가 `unchanged`면 200으로 바꾼다). 응답 목록에 200(`IngestResponse`)을 더하고 `openapi.json`과 API 코드를 다시 만들었다. 시험 `test_수집_경로는_바뀌지_않은_문서의_200과_받은_문서의_202를_모두_계약에_적는다`를 먼저 실패시켰다.
- `SkipReason`의 설명이 "문서 상태가 `skipped`일 때만 있다"였는데, 건너뛴 문서를 지워도 까닭은 남는다(`DocumentResponse.skip_reason`의 설명). "건너뛴 문서에 붙고, 그 문서를 지워도 남는다"로 고쳤고 시험 `test_건너뜀_까닭의_설명은_지운_문서에도_남는다는_뜻을_말한다`를 먼저 실패시켰다.

**남긴 것(받는 티켓의 완료 조건에 적었다. 받는 티켓은 모두 02를 선행으로 둔다)**

- 오류 응답의 미디어 타입과 422의 꼴이 실제와 다르다. 이 티켓이 만든 어긋남이 아니라 FastAPI의 기본 문서화이고, 오류 본문을 처음 읽는 쪽이 티켓 10(공통 요청 층)이라 거기에 적었다. 이 티켓의 범위(경로, 칸, `operation_id`)에도 없고, 02는 타입만 내고 요청 클라이언트는 더하지 않는다.
- 인증 요구(`securitySchemes`, 401·403)가 계약에 없다. 권한 표를 다루는 티켓 04에 적었다.
- `metadata`의 타입이 실제 전송 형식(JSON 문자열)과 다르다. 올리기 코드를 짓는 티켓 15에 적었다.
- `IssueTokenRequest`가 모르는 키를 조용히 버려 의도보다 넓은 `reader` 토큰이 나올 수 있다(원칙 V). 이 티켓 앞부터 있던 동작이고 거절로 바꾸면 API의 동작이 바뀌므로 티켓 12에 사용자에게 묻고 정하라고 적었다.
- 계약 내용이 환경 변수와 `.env`에서 격리된다는 시험이 없다(Minor). 지금은 설정 값이 스키마에 실리지 않아 환경이 달라도 차이가 나지 않는다. 설정이 스키마에 실리는 칸이 생기면 그 변경이 시험을 더한다.
- 라우트 수 시험이 수만 견준다(Minor). 라우터를 더하며 목록에 넣고 `OPERATION_COUNT`도 같이 올리면 통과한다.
- 알 수 없는 옵션(`--chek`)을 계약 경로로 읽는다(Minor). 파일이 없어 생성기가 쓰기 전에 던지므로 해롭지 않다.

**오탐**: `web/package.json`의 openapi-typescript가 잠금 파일에 없다는 지적. 잠금 파일에 이미 들어 있고(`^7.13.0`, 7.13.0) `pnpm -C web verify`가 통과했다.

**다시 돌린 명령**: 계약 시험 `tests/server/test_openapi_contract.py`와 `tests/tools/test_export_openapi.py`가 통과했다. 나머지는 이 변경을 싣는 두 번째 커밋의 pre-commit이 갈음한다. 그 첫 시도에서 `tests/server/test_admin_pull_source_stuck_calls.py::test_같은_폴더로_다시_온_요청은_기다리지_않고_같은_422를_받는다`가 `1.11 < 1.0`으로 한 번 실패했다(6026개 가운데 하나). 이 변경이 닿는 코드가 아니고, 같은 파일 열세 시험이 단독으로는 모두 통과했다(테스트 PostgreSQL을 띄워 134.62초). 부하 속 시간 단언이 넘은 사례로 보고 일지에만 적는다.
