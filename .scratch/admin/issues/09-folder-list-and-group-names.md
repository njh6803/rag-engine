# 09: 폴더 목록과 그룹 이름 목록

**What to build:** 운영자가 가져오는 원천을 만들 때 쓸 서버 폴더의 목록을 관리 API로 한 단계씩 받는다. 다른 원천이 쓰는 폴더는 그 원천의 이름과 함께 고를 수 없다고 표시된다(스토리 45, 46). 원천 만들기 창이 고를 그룹 이름 목록도 받는다. 화면은 20이 짓는다.

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] `GET /api/v1/admin/source-folders`를 더한다. 질의 `path`와 `for_source`, 응답 `{path, folders: [{name, path, selectable, used_by, contains_used}], truncated}`는 명세 "폴더 목록"대로다. 한 번에 한 단계, 이름순으로 1000개까지 내고 넘으면 `truncated`가 참이다. 폴더만 내고 파일과 심볼릭 링크와 숨김 폴더는 내지 않는다.
- [ ] `used_by`, `contains_used`, `selectable`은 데이터베이스에 저장된 원천 폴더의 경로와 토막 단위로, 한글은 NFC로 맞춰 견주어 낸다. 견주는 대상은 원천 만들기의 겹침 판정과 같이 지우지 않은 서버 경로 원천뿐이고, `for_source`에 적은 원천은 뺀다.
- [ ] `path`의 모양은 서버 경로 원천의 폴더 설정과 같은 규칙으로 보고(어기면 422), 부모 폴더에서 토막을 하나씩 링크를 따르지 않고 열어 내려간다. 가는 길의 어느 토막이든 없거나 폴더가 아니거나 링크면 404 `folder_not_found`다. 부모 폴더를 읽지 못하거나 10초 안에 돌아오지 않으면 503 `source_unreadable`이고, 한도를 넘기고 돌아오지 않은 호출은 ADR 0023의 기억에 들어 같은 폴더의 다음 요청이 기다리지 않고 503이다(명세 "폴더 목록").
- [ ] `GET /api/v1/admin/groups`(응답 `{groups: [{name, description}]}`)를 더한다(명세 "화면이 쓰는 조회").
- [ ] `folder_not_found`를 Problem Details의 코드 집합에 더하고, 지금 작업 쪽 코드인 `source_unreadable`이 그 집합에 아직 없으면(18이 먼저 병합되지 않았으면) 함께 둔다. 코드를 정의한 자리가 적은 수를 고친다(명세 "오류 코드"). 병합 직전에 `git fetch origin` 뒤 `origin/dev`에 맞추고, 04가 먼저 병합됐으면 두 경로를 권한 표에 `operate`와 `admin` 토큰의 줄로 더해 전수 시험을 돌린다. 이 티켓이 먼저면 04가 병합 직전에 더한다.
- [ ] 요청 로그에 `path`의 값이 실리지 않는 것을 시험으로 본다(명세 "로그").
- [ ] ①(서버의 HTTP 경로를 실제 테스트 PostgreSQL 위에서 부르는 시험)에서 명세 Testing Decisions ① 표의 폴더 목록 두 줄과 그룹 이름 목록 줄을 본다. 1000개를 넘는 폴더에서 `truncated`가 참인 것과 다른 폴더의 목록이 막히지 않는 것도 본다.
- [ ] `openapi.json`과 화면의 API 코드를 다시 만들어 커밋한다.
- [ ] 검사 넷과 웹 검사가 초록이다.
