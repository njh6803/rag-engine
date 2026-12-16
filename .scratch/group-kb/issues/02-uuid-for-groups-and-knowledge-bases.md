# 02: 그룹과 지식베이스를 이름 대신 UUID로 받고 UUID를 함께 내보낸다

**What to build:** 프로그램이 그룹과 지식베이스를 UUID(서버가 만들 때 붙이는 36자 식별자)로만 가리킨다. 수집 API에 그룹의 UUID를 적어 문서를 보내고(스토리 65), AI 클라이언트는 지식베이스 목록 도구가 내는 UUID로 검색하며(스토리 70, 72), 이름을 적어 보낸 옛 호출은 조용히 다른 결과를 받지 않고 오류를 받는다(스토리 67). 그룹이나 지식베이스를 적지 않은 호출은 전처럼 기본 그룹과 기본 지식베이스를 쓴다(스토리 66, 71). 이름을 받던 입력과, 그 UUID를 얻는 출력 칸을 한 티켓에 둔다. 입력만 먼저 바꾸면 그 사이의 dev에서 MCP 클라이언트와 화면이 보낼 UUID를 얻을 길이 없기 때문이다(명세 "티켓을 나눌 때 함께 둘 것"). 서버와 함께 그 입력을 부르는 화면의 코드, 브라우저 장면의 검색 도우미, 계약 시험, 도구의 설명 글, 업그레이드 원고를 고친다. 서버만 먼저 고치면 dev의 화면이 이름을 보내 깨진다.

**Blocked by:** 01(헌법 원칙 VII에 정식 릴리스 전의 예외를 더한다)

**Status:** done

- [x] 시작할 때 01이 dev에서 done인지 본다. 이 티켓은 검색 도구의 형식(`format_version`)을 `1.1.0` 그대로 두고 주소의 `/api/v1`도 그대로 둔다(ADR 0031). PR 서식의 "계약 영향" 칸에 01이 적은 가리는 법대로 답한다. 바꾸는 칸이 출시 후보에 나간 칸이라 PR 제목에 느낌표를 붙이고 업그레이드 원고를 싣는다(ADR 0031 "깨는 변경을 알리는 길").
- [x] 그룹이나 지식베이스를 가리키는 입력이 모두 UUID만 받는다(ADR 0030의 자리 목록, 명세 "이름과 식별자", "MCP 도구", "수집 API와 관리 명령", "관리 API의 그 밖의 자리"). 인자의 이름은 그대로 둔다. MCP 검색 도구의 `knowledge_base`와 `filter.groups`, 수집 API의 `group`, 관리 명령 `ingest --group`, 관리 API의 지식베이스 하나 보기와 재색인 시작의 주소(`operation_id`는 그대로), 토큰 발급의 `knowledge_bases`, 문서 목록의 `group` 질의, 문서 조각 목록의 `knowledge_base` 질의, 검색 시험의 `knowledge_base`, 원천 만들기의 `group`이다.
- [x] UUID 모양이 아닌 값은 관리 API와 수집 API에서 422 `validation_error`, MCP 도구에서 `invalid_argument`로 거부하고, `ingest --group`은 인자 오류로 끝난다. 없는 UUID는 지금 규칙대로 `knowledge_base_not_found`와 `group_not_found`이고, 검색의 그룹 거르기에서 없는 그룹은 오류 없이 빈 결과다. 토큰 발급에서 없는 지식베이스의 UUID는 지금 없는 이름에 내는 오류 그대로다.
- [x] UUID를 얻는 출력 칸을 더한다(명세 "티켓을 나눌 때 함께 둘 것"의 목록). 그룹 목록과 지식베이스 응답의 `id`, 지식베이스 응답의 `is_default`, 검색 도구 결과의 `knowledge_base_id`, 문서 정보 도구의 `group_id`, 지식베이스 목록 도구의 `id`와 `groups`(항목은 `id`, `name`, `description`), 문서 응답의 `group_id`와 색인 줄(`indexes`)의 `knowledge_base_id`, 원천 응답의 `group_id`, 검색 시험 응답의 `knowledge_base_id`다. 토큰의 범위 밖 지식베이스를 목록 도구와 문서 정보에서 빼는 지금 규칙은 그대로다.
- [x] 모양이 바뀌는 칸 둘을 바꾼다. 문서 정보 도구의 `chunk_counts`는 지식베이스 이름을 열쇠로 둔 사전에서 항목의 목록(`knowledge_base_id`, `knowledge_base`, `chunk_count`)이 되고, 토큰 응답(발급과 목록)의 `knowledge_bases`는 이름의 목록에서 항목의 목록(`id`, `name`)이 된다. 삭제된 지식베이스의 `name`이 `null`인 경우는 지식베이스 삭제가 생기는 10이 화면에 보인다. 이 티켓에서는 응답의 모양만 그렇게 둔다.
- [x] 이름을 적어 알리는 글은 이름과 UUID를 함께 적는다(명세 "이름과 식별자"의 끝). 서버와 작업자의 로그는 이름 뒤에 UUID를 괄호로 붙인다. 준비 명령이 찍는 "재색인 필요" 한 줄은 03이 고친다. 단위 시험이 그 글의 꼴을 본다. (02에서 확인한 것: 서버와 작업자의 로그와 오류 글에는 지식베이스나 그룹의 이름을 싣는 곳이 없어 붙일 자리가 없고, 그 꼴을 볼 단위 시험도 없다. 이름을 싣는 글이 생기는 티켓이 이 줄을 따른다.)
- [x] 도구의 설명 글과 인자의 설명 글을 "이름" 대신 "UUID"로 고치고, 지식베이스나 그룹의 UUID는 지식베이스 목록 도구에서 얻는다는 한 문장을 검색 도구의 설명에 더한다(명세 "MCP 도구").
- [x] 화면의 코드가 이름 대신 UUID를 보낸다. 화면의 API 코드를 계약 파일에서 다시 만들고, 지식베이스 하나 보기와 재색인 시작을 부르는 대시보드, 문서 목록의 거르기, 문서 조각 목록, 검색 시험, 원천 만들기 창, 토큰 목록이 새 칸으로 돈다. 검색 시험 화면의 지식베이스 첫 선택은 이름 `default` 대신 응답의 `is_default`로 고른다(명세 "화면").
- [x] 토큰 발급 창(화면 8)의 지식베이스 칸을 여러 개 고르기로 짓는다. 지식베이스를 이름으로 보이고 UUID를 보내며, 역할이 admin이면 꺼진다(명세 "화면", 화면 그림 `.scratch/group-kb/design/tok-issue.dc.html`). 여러 개 고르기 부품(`design/cmp-multi.dc.html`)을 화면 부품 패키지에 둘지 관리자 페이지 안에 둘지는 지금 부품의 자리 규칙(`.claude/rules/`의 웹 규칙)대로 정한다. 그 부품이 쓰는 새 아이콘(chevron-down)은 그림의 모양과 선 굵기를 따른다. 사진 비교(`web/apps/admin/visual/stories.visual.ts`)에 그 창의 상태를 더한다.
- [x] 브라우저 장면이 MCP로 검색하는 도우미(`web/apps/admin/e2e/mcp.ts`)가 지식베이스의 UUID를 받고, 지금 있는 장면이 이름으로 부르던 자리를 UUID로 고친다(명세 "브라우저 장면"의 끝).
- [x] 루트 README의 `ingest --group` 예시를 UUID로 고친다. 닫힌 기능의 명세와 티켓이 이름으로 적은 문장은 기록이라 고치지 않고, 이 티켓이 고치는 코드의 독스트링이 그 명세의 절을 근거로 들던 자리는 이 기능 명세의 절로 고쳐 적는다(명세 "고칠 문서").
- [x] 업그레이드 시험의 견본을 만드는 절차가 이름으로 부르던 자리를 UUID로 고친다(ADR 0030 "구현 티켓이 고치는 것", 선례 `tests/upgrade/`).
- [x] 업그레이드 원고(`docs/release-notes/upgrade/`)를 싣는다(명세 "고칠 문서"의 업그레이드 안내 여섯 가운데 이 티켓의 것). 이름으로 부르던 설정(AI 클라이언트의 지식베이스 이름, 문서를 보내는 시스템의 그룹 이름, 토큰 발급 요청의 지식베이스 이름, 관리 API를 부르는 스크립트)을 UUID로 고쳐야 한다는 것과 UUID를 찾는 곳(지식베이스 목록 도구, 관리 API의 그룹 목록과 지식베이스 목록), 이름이 UUID 모양인 그룹이나 지식베이스를 데이터베이스에 직접 넣은 설치가 확인할 것(ADR 0030 Consequences), 문서 정보 도구의 `chunk_counts`와 토큰 응답의 `knowledge_bases`의 모양이 바뀐 것이다.
- [x] 서버 시험이 이름에서 UUID로 바뀐 입력마다 셋을 본다(명세 "서버 시험과 계약 시험"). 이름을 보낸 호출이 관리 API와 수집 API에서 422 `validation_error`, MCP 도구에서 `invalid_argument`인지, 없는 UUID가 자리마다 정한 결과인지, 적지 않은 호출이 기본 지식베이스와 기본 그룹을 쓰는지다. 관리 API 응답에 더한 UUID 칸(그룹 목록과 지식베이스 응답의 `id`, 문서 응답의 `group_id`와 `indexes`의 `knowledge_base_id`, 원천 응답의 `group_id`, 검색 시험 응답의 `knowledge_base_id`)이 실리는지도 본다(명세 "서버 시험과 계약 시험"의 원천 응답의 `group_id`). 기본 그룹과 기본 지식베이스의 이름을 고친 뒤의 호출은 이름을 고치는 경로가 생기는 05와 07이 본다.
- [x] 계약 시험이 MCP 클라이언트로 접속해 출력을 본다(원칙 VII. 선례 `tests/contract/test_search_tool.py`, `tests/contract/test_read_tools.py`, `tests/contract/test_tool_errors.py`). 검색 결과의 `knowledge_base_id`, 문서 정보의 `group_id`와 목록이 된 `chunk_counts`, 지식베이스 목록의 `id`와 `groups`, 토큰의 범위 밖 지식베이스가 목록에 없는 것, `format_version`이 `1.1.0` 그대로인 것, 도구의 설명 글이 UUID를 어디서 얻는지 적는 것이다. 토큰 발급과 응답의 모양은 `tests/server/test_token_admin_api.py`와 `tests/app/test_tokens.py`를 선례로 본다.
- [x] 명령 시험이 `ingest --group`이 UUID를 받고, UUID 모양이 아닌 값에서 인자 오류로 끝나며, 적지 않으면 기본 그룹에 넣는지 본다(선례 `tests/test_ingest_command.py`).
- [x] 화면 단위 시험이 고친 화면들의 요청이 UUID를 싣는지와, 토큰 발급 창이 고른 지식베이스의 UUID 목록을 보내고 admin 역할에서 칸이 꺼지는지 본다.
- [x] 검사 넷(테스트, 린트·서식, 타입 검사, 경계)과 웹 검사(`pnpm -C web verify`)가 초록이다.
