# 16: 문서의 조각과 파싱 결과

**What to build:** 운영자가 문서 하나를 열면 오른쪽에 그 문서의 조각이 차례대로, 왼쪽에 파서가 낸 파싱 결과가 나란히 보인다. 조각을 고르면 파싱 결과에서 그 조각이 나온 자리가 칠해진다(스토리 37). 문서의 상태와 실패 사유도 그 화면 위에 보인다.

**Blocked by:** 08, 10, 15

**Status:** ready-for-agent

- [ ] `GET /api/v1/admin/documents/{document_id}/chunks`를 더한다. 질의는 `knowledge_base`(비우면 그 문서의 그룹이 든 지식베이스 가운데 이름순으로 첫째), `limit`, `after`(조각의 차례 번호)이고 응답은 `{knowledge_base, index_version, chunks: [{id, ordinal, text, token_count, location}], total}`이다. 볼 판의 조각을 차례대로 내고, 임시 삭제한 문서는 빈 목록이다(명세 "화면이 쓰는 조회").
- [ ] `GET /api/v1/admin/documents/{document_id}/content`를 더한다. 질의는 `start`와 `limit`이고 응답은 `{blocks: [{ordinal, kind, text, level, page}], total}`이다. 파서가 낸 블록을 차례대로 낸다. 조각과 파싱 결과의 글은 로그에 남기지 않는다(원칙 V).
- [ ] 두 경로를 권한 표에 `operate`와 `admin` 토큰으로 더하고, 요청 로그가 경로의 틀을 찾는 목록에 더한다(`.claude/rules/server.md`).
- [ ] 문서 화면(`/documents/<문서 식별자>`)은 그려 둔 보드대로다. 왼쪽 칸은 탭이고 이 티켓에서는 "파싱 결과" 탭 하나를 둔다(원본 탭은 18이 더한다). 조각을 고르면 조각의 `block_range`로 파싱 결과의 블록을 칠하고 그 자리로 옮긴다. 문서 위에 상태 배지와 실패 사유를 보인다. 서버가 준 글은 글자로만 그린다(명세 "화면"). 문서 목록의 줄을 누르면 이 화면으로 온다(목록은 15가 짓는다).
- [ ] ①(서버의 HTTP 경로를 실제 테스트 PostgreSQL 위에서 부르는 시험)에서 명세 Testing Decisions ① 표의 "색인된 문서의 조각 목록과 파싱 결과를 읽는다" 줄을 본다. `knowledge_base`를 비웠을 때 이름순 첫째 지식베이스를 고르는 것도 본다. ③(화면 하나씩 Vitest와 MSW로 보는 시험과 Storybook 견본의 사진 비교)에서 화면의 상태(읽는 중, 조각 없음, 읽지 못함)와 칠하기를 보고, 탭 부품과 그려 둔 보드마다 견본을 사진으로 비교한다.
- [ ] ④(서버와 작업자와 관리자 페이지를 프로세스로 띄워 PR마다 도는 브라우저 시험)에 올린 문서로 "문서의 조각 목록과 파싱 결과를 연다"를 더한다.
- [ ] `openapi.json`과 화면의 API 코드를 다시 만들어 커밋한다.
- [ ] 검사 넷과 웹 검사가 초록이다.
