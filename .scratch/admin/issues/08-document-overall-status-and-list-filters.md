# 08: 화면의 문서 상태와 문서 목록 거르기

**What to build:** 문서 응답이 화면에 보일 문서 상태(대기, 수집 중, 성공, 건너뜀, 실패, 임시 삭제)와 실패 사유를 하나로 싣는다. 운영자가 문서 목록을 그 상태로 거르고 제목이나 키의 일부로 찾으며, 걸러진 전체 수를 받는다(스토리 34, 35). 화면은 15가 짓는다.

**Blocked by:** 02

**Status:** done

- [x] 문서 응답에 `overall_status`와 `overall_error_code`를 더한다. 값은 명세 "화면이 쓰는 조회"의 차례로 서버가 낸다. 임시 삭제는 `deleted`, 문서 상태가 `failed`면 `failed`, `skipped`면 `skipped`, 색인 작업이 돌지 않는 `received`는 `waiting`, 색인 작업이 도는 `received`와 볼 판 가운데 `pending`이거나 아직 없는 것이 있는 `parsed`는 `ingesting`, 볼 판 하나라도 `failed`면 `failed`, 모두 `indexed`면 `indexed`다. 볼 판이 하나도 없는 `parsed`는 `indexed`다. 재색인으로 건설 중인 판은 상태를 바꾸지 않는다.
- [x] 문서 목록의 질의에 `overall_status`(여러 번 적을 수 있다)와 `q`(제목이나 키의 부분 일치, 대소문자를 가르지 않는다)를 더하고 응답에 걸러진 전체 수 `total`을 더한다. 지금의 `status`, `group`, `source`, `key`, `limit`, `after`는 그대로다.
- [x] 요청 로그에 `q`의 값이 실리지 않는 것을 시험으로 본다(명세 "로그"). 새 경로는 없어 권한 표는 그대로다.
- [x] ①(서버의 HTTP 경로를 실제 테스트 PostgreSQL 위에서 부르는 시험)에서 명세 Testing Decisions ① 표의 "문서를 올리고 작업자를 단계마다 멈춰 가며 문서 목록을 읽는다"를 본다. `overall_status`가 `waiting`, `ingesting`, `indexed`로 바뀌고 거른 목록과 `total`이 맞는다. 실패한 판이 있는 문서의 `overall_error_code`가 그 판의 오류 코드인 것과 재색인으로 건설 중인 판이 있어도 상태가 그대로인 것도 본다.
- [x] `openapi.json`과 화면의 API 코드를 다시 만들어 커밋한다.
- [x] 검사 넷과 웹 검사가 초록이다.

## Comments

- 명세("화면이 쓰는 조회")의 "색인 작업이 돌고 있지 않으면"과 이 티켓의 "색인 작업이 돌지 않는"을 실행 중(`running`)이 아닌 것으로 읽었다. 문서를 올린 직후 작업자가 아직 그 작업을 꺼내지 않은 `received`가 `waiting`이고, 작업자가 꺼내 실행하는 동안이 `ingesting`이다. 대기 중(`queued`)도 "돈다"로 읽으면 올린 문서가 처음부터 `ingesting`이라 `waiting`이 거의 나오지 않고, 티켓의 ① 장면이 말하는 `waiting`에서 `ingesting`으로 바뀜을 볼 수 없다. 명세 문장은 고치지 않았다.
