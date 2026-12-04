# 02: 서버 계약 파일과 화면의 API 코드

**What to build:** 서버의 경로와 칸을 적은 계약 파일 `openapi.json`이 저장소 뿌리에 선다. 서버가 경로나 칸을 바꾸면 그 파일이 낡았다고 파이썬 시험이 실패하고, 화면의 API 코드는 그 파일에서 만들어져 서버가 칸을 바꾸면 화면의 타입 검사가 잡는다(스토리 65). 지금의 오퍼레이션 26개를 포함해 모든 경로가 사람이 정한 `operationId`를 가진다. 운영자에게 보이는 동작은 아직 없다.

**Blocked by:** 01

**Status:** done

- [x] 서버의 앱에서 계약 파일을 내보내는 도구 하나를 둔다. 내보낼 때 제품 번호 칸(`info.version`)은 고정 값이다(명세 "웹 워크스페이스"). 커밋된 `openapi.json`이 지금의 서버와 같은지 보는 파이썬 시험을 두고, 그 시험은 언제나 돈다. 칸 하나를 바꾸고 파일을 다시 내지 않은 상태에서 그 시험이 실패하는 것을 한 번 손으로 본다.
- [x] 지금의 오퍼레이션 26개를 포함한 모든 경로에 `operation_id`를 적는다(명세 "권한 표"). 이름은 명세의 로그인과 계정 경로 표처럼 동사와 대상의 소문자 밑줄 꼴(`list_tokens`, `create_source` 같은 것)이다. FastAPI가 지은 자동 이름(경로와 메서드가 붙은 꼴)이 남으면 실패하는 시험을 둔다. `/mcp`는 하위 앱의 마운트라 계약 파일에 오퍼레이션이 없다.
- [x] 화면의 API 코드를 그 파일에서 만드는 도구를 agent-os의 웹 워크스페이스가 쓰는 것과 같은 것으로 들이고(ADR 0026), 만든 코드를 커밋한다. 웹 검사가 다시 만들어 커밋된 것과 같은지 본다. 계약 파일만 고치고 API 코드를 다시 만들지 않은 커밋에서 그 검사가 실패하는 것을 한 번 손으로 본다. 만든 코드도 원칙 II의 판정 범위이므로(ADR 0027), 이 저장소의 계약 파일에서 만든 코드에 `any`가 남는 자리가 있는지 본다. ADR 0027은 이 확인을 web 뼈대 티켓에 맡겼지만 만든 코드가 처음 나오는 것은 이 티켓이다. 남으면 agent-os처럼 만드는 스크립트가 그 자리를 `unknown`으로 바꾸고, 본 것을 Comments에 적는다.
- [x] 01이 세운 커밋 훅의 조건(`openapi.json`이 든 커밋에서 웹 검사가 돈다)이 이 파일로 실제로 걸리는지 커밋 하나로 확인한다.
- [x] 검사 넷과 웹 검사가 초록이다.

## Comments

- 계약 파일은 `tools/export_openapi.py`가 `rag_engine.server.contract`의 내용을 `openapi.json`으로 쓴다. 서버 조립을 `assemble_app`(FastAPI 앱과 라우트 목록)과 `create_app`(그 위에 미들웨어)으로 나눴다. 설정은 환경과 `.env`를 읽지 않는 고정 값이다(손으로 본 것: 엔진은 연결을 늦게 열어 데이터베이스 없이 내보낼 수 있다).
- 칸 하나를 바꾸고 파일을 다시 내지 않았을 때(앱 제목을 바꿨다) `tests/server/test_openapi_contract.py::test_커밋된_openapi_json은_지금의_서버와_같다`가 실패하는 것을 손으로 봤다.
- 만든 API 코드의 `any`: `web/packages/api-client/src/generated/openapi.ts`를 `\bany\b`, ` as `, `@ts-`로 찾았고 하나도 없었다(openapi-typescript 7.13.0, 손으로 봤다). agent-os가 고치던 재귀 `Json` 자리는 이 계약에 없고, `JsonValue`는 생성기가 `unknown`으로 냈다. 그래서 만드는 스크립트에는 `unknown`으로 바꾸는 고침을 넣지 않았다. 생기면 판정자(typescript-eslint)가 빨개지므로 그때 더한다.
- 계약 파일만 고치고 API 코드를 다시 만들지 않은 상태에서 `pnpm -C web run check:api-client`가 종료 코드 1로 실패하는 것을 손으로 봤다(`list_tokens`를 `list_all_tokens`로 바꿨다). 이어서 API 코드를 다시 만들면 `contract.test-d.ts`가 TS2344로 실패한다.
- 커밋 훅의 조건 확인: `openapi.json`이 든 첫 커밋(`fad75bd`)에서 pre-commit의 `web` 검사가 돌았고 83.0초에 통과했다. 같은 커밋에서 `pytest`(784.1초), `pyright`, `lint-imports`, `run-hooks` 등도 모두 통과했다.
- PR 직전 리뷰(CodeRabbit CLI)가 계약과 실제의 어긋남 둘을 짚어 고쳤다. `ingest_document`의 200 응답이 계약에 없던 것과 `SkipReason`의 설명이다. 오류 응답의 꼴, 인증 요구, `metadata` 타입, 토큰 발급의 모르는 키는 받는 티켓(10, 04, 15, 12)의 완료 조건에 적었다.
- PR 봇 회차가 짚은 생성 타입의 어긋남 둘을 고쳤다. 업로드의 `file` 칸은 `Blob`(브라우저의 `File`)이고, `SyncRequest`의 기본값 있는 칸은 선택이다(`defaultNonNullable: false`. 응답 모델의 기본값 칸도 선택이 되는 대가는 `ProblemDetails.type` 하나다). 둘 다 `contract.test-d.ts`가 고정한다. 생성 도구가 `import.meta.main`을 쓰므로 `web/package.json`의 `engines.node`를 `>=24.2 <25`로 올렸다.
- 사용자가 헌법 변경(`docs/constitution/tech.md`의 웹 세 행, 버전 2.0.3)을 승인했다("승인, 2.0.3으로 병합"). 03이 2.0.2를 먼저 가져가 이 티켓은 2.0.3이다.
- 만드는 도구는 agent-os의 `web/tools/generate-api-client.ts`에서 대상을 하나로 줄여 옮겼다. 위젯 관리 서버 대상과 `Json` 고침은 이 저장소에 없다. 요청을 보내는 `openapi-fetch` 클라이언트는 화면이 서버를 처음 부르는 티켓이 더한다(이 티켓은 타입만 낸다).
