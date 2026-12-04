---
paths:
  - "src/rag_engine/server/**"
---

# HTTP 표면 규칙

원천은 ADR 0005(REST와 MCP를 한 FastAPI 앱이 연다)와 ADR 0001(MCP로는 읽기 도구만), 그리고 `tests/contract/`의 계약 시험이다. 코드와 다르면 코드를 고치거나 ADR을 남긴다. 층의 import 경계는 `pyproject.toml`의 import-linter 계약이 판정한다.

- MCP 하위 앱(`MCPServer.streamable_http_app()`)은 자기 안에 `/mcp` 경로를 두므로 `"/"`에 마운트하고, REST 경로를 모두 더한 뒤 마지막에 마운트한다. `"/"` 마운트는 모든 경로를 받는다.
- 마운트한 하위 앱의 lifespan은 돌지 않는다. 최상위 FastAPI의 lifespan이 `session_manager.run()`을 연다(ADR 0005 결과).
- `transport_security`를 주지 않으면 MCP는 localhost Host만 받는다. `create_app`이 `RAG_ALLOWED_HOSTS`와 늘 받는 `localhost`·`127.0.0.1`을 `값`과 `값:*` 두 꼴로 펼쳐 넘긴다(`assemble_app`). SDK의 `host:*`는 포트가 붙은 Host만 받아 기본 포트의 `Host: host`가 421이 되기 때문이다(ADR 0014).
- `create_app`이 FastAPI 앱 바깥에 순수 ASGI 미들웨어 둘을 씌운다. 가장 바깥이 요청 문맥(요청 ID, `X-Request-Id`, `http_request` 로그, 처리하지 못한 예외의 500 Problem), 그 안쪽이 인증이다. 인증은 요청을 이 차례로 가른다. `/health`는 판정 없이 지나고, `/mcp`는 인증 토큰만 보며, `Authorization` 머리가 있으면 토큰 요청이라 지금의 판정 그대로이고(`reader`가 `/mcp` 밖을 부르면 403, 쿠키도 요청 출처 검사도 보지 않는다), 머리가 없으면 쿠키 요청이라 요청 출처 검사(어기면 403)와 공개 경로 넷을 거쳐 쿠키 `__Host-rag_at`의 짧은 JWT를 검증한다(없거나 틀리거나 만료면 401). 경로를 찾은 뒤의 권한은 라우터마다 건 의존성 `check_permission`이 `server/permissions.py`의 표(열쇠는 `operation_id`)로 판정한다. 경로를 더하면 그 표에 줄을 함께 더한다(`tests/server/test_permission_table.py`가 계약 파일과 맞대어 막는다). `BaseHTTPMiddleware`로 바꾸지 않는다. 스트리밍 응답과 예외 전파가 달라진다.
- 로그에 남기는 경로는 라우트 템플릿(`/api/v1/admin/tokens/{token_id}`)이다. 실제 값과 쿼리 문자열을 싣지 않는다. FastAPI는 `include_router`한 라우터를 `app.routes`에 펼치지 않으므로, 새 라우터를 더하면 `assemble_app`이 `RestAssembly.routes`에 모아 `create_app`이 요청 문맥 미들웨어에 넘기는 라우트 목록에도 그 라우터의 `routes`를 더한다.
- 모든 REST 경로는 사람이 정한 `operation_id`를 적는다(`list_tokens`, `create_source`처럼 동사와 대상의 소문자 밑줄 꼴). FastAPI가 함수 이름과 경로로 짓는 자동 이름이 남으면 `tests/server/test_openapi_contract.py`가 실패한다. 이름이 화면의 API 코드와 권한 표의 열쇠라서 함수 이름을 고쳐도 바뀌면 안 된다.
- 서버의 경로나 칸을 바꾸면 저장소 뿌리의 계약 파일 `openapi.json`을 `uv run python tools/export_openapi.py`로 다시 내보내고, 화면의 API 코드를 `pnpm -C web run generate:api-client`로 다시 만들어 같은 커밋에 싣는다. 파일이 서버와 같은지는 위 파이썬 시험이 언제나 보고, 만든 API 코드가 파일과 같은지는 웹 검사(`pnpm -C web verify`)가 본다. `/mcp`는 하위 앱이라 계약 파일에 없다. 계약 파일의 내용(조립, 고정한 설정, 제품 번호 칸의 고정 값)은 `rag_engine.server.contract`가 정한다.
- MCP로 여는 도구는 읽기 도구뿐이고, 계약 시험이 도구마다 읽기 전용 표지(`read_only_hint`)를 본다. 그 표지는 보안 장치가 아니라 계약의 표시다. 쓰기는 관리 API와 수집 API로 연다(ADR 0001).
