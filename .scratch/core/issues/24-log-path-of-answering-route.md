# 24: 요청 로그에 실제로 답한 경로가 남는다

**What to build:** 서버는 요청마다 로그에 `http_request` 한 줄을 남기고, 그 줄의 `path`에 어느 경로가 답했는지 적는다. 지금은 주소의 모양만 맞고 메서드가 다른 경로도 먼저 등록되어 있으면 그것을 적는다. 그래서 평가 세트를 파일로 가져오는 요청(`POST /api/v1/admin/evaluation-sets/imports`)이 평가 세트 하나를 가리키는 경로(`/api/v1/admin/evaluation-sets/{set_id}`)로 남고, 로그만 보고 느리거나 실패한 요청을 찾는 운영자가 엉뚱한 경로를 보게 된다. 이 티켓이 끝나면 메서드가 맞는 요청의 `path`에는 실제로 그 요청에 답한 경로가 남는다.

**Blocked by:** 없음

**Status:** done

**앞 티켓:** `.scratch/core/issues/04-app-auth-logging.md`가 이 로그를 만들었다. 결함은 release-0-1 03의 세션이 시험 로그에서 봤다(일지 `docs/journal/2027-01-01-1501-cut-oversized-upload.md` "다음").

**본 것(커밋 `54931172`의 코드):** 서버가 여는 경로와 메서드의 짝 116개를 하나씩 `_path_template`과 같은 방법으로 골라 보니 셋이 틀렸다. `build_contract_assembly().routes`를 읽는 스크립트를 `uv run python`으로 손으로 돌려 봤고, 스크립트는 커밋하지 않았다. 시험은 이 가운데 계약 파일(`openapi.json`)에 든 108개를 본다. 나머지 8개는 계약 파일을 내는 주소와 API 문서 화면(`/openapi.json`, `/docs`, `/docs/oauth2-redirect`, `/redoc`)의 GET과 HEAD이고, 주소에 id 자리가 없다.

| 요청 | 지금 남는 `path` |
|---|---|
| `POST /api/v1/admin/evaluation-sets/imports` | `/api/v1/admin/evaluation-sets/{set_id}` |
| `POST /api/v1/admin/evaluation-schedules/preview` | `/api/v1/admin/evaluation-schedules/{schedule_id}` |
| `POST /api/v1/admin/documents/reingest-failed` | `/api/v1/admin/documents/{document_id}` |

- [x] 고치기 전에 실패하는 시험을 먼저 쓴다(원칙 I). 위 세 요청을 진짜 서버에 보내, 로그의 `path`가 보낸 주소와 같은지 본다.
- [x] 메서드까지 맞는 경로를 먼저 고르고, 없을 때만 주소만 맞는 첫 경로를 고른다. Starlette의 라우터가 요청을 넘길 경로를 고르는 차례와 같다.
- [x] 메서드가 틀린 요청은 지금처럼 주소가 맞는 경로의 템플릿이 남는다. 이것을 시험이 본다. 응답은 이 티켓이 바꾸지 않는다(일지의 "다음"은 405로 적었지만 지금은 404다. `/`에 마운트한 `/mcp` 하위 앱이 모든 주소를 받아 대신 답한다).
- [x] 계약 파일에 든 모든 경로와 메서드에서 로그에 남는 `path`가 그 경로의 템플릿과 같은지 시험이 본다. 경로를 더한 사람이 같은 모양의 겹침을 만들어도 잡힌다.
- [x] 실제 id와 쿼리 문자열이 로그에 남지 않는 것은 그대로다.
- [x] 검사 넷(테스트, 린트·서식, 타입 검사, 경계)이 초록이다.
