# adr-rule-cites-agent-os-adr-number: `.claude/rules/adr.md`가 agent-os의 ADR 0033 이력을 번호만으로 들어, 이 저장소에 ADR 0033이 생기면 그 줄이 이 저장소의 ADR을 가리키는 것으로 읽힌다

**상태:** 열림
**어디로:** `.claude/rules/adr.md` 8행(괄호 속 "ADR 0033 이력 2026-10-20" 앞에 agent-os의 ADR이라고 적는다. 같은 파일이 번호만으로 드는 다른 ADR과 대기열 번호도 이 저장소의 것인지 하나씩 대 보고, 아닌 것에는 같은 말을 붙인다)
**승인:** 자체 승인 2026-12-23, `tools-md-agent-os-refs`의 3회차(만료한 그 항목이 2회차다. 고침이라 추가 기준 횟수를 보지 않고 반영한다), 일지 2026-12-22-2330-eval-screen-design.md, ADR 불필요

eval-screen 설계 세션이 이 저장소의 새 ADR(검색 평가를 관리자 페이지에서 돌리는 결정)을 처음에는 0033번으로 썼다. 그 규칙 파일은 `docs/adr/` 아래 파일을 열 때 실리고, 8행은 `domain-modeling`을 부르는 근거로 "ADR 0033 이력 2026-10-20"을 든다. 그 이력은 규칙 파일을 옮겨 온 agent-os의 것이고, 그 세션이 쓴 ADR에는 이력 절이 없다. `git grep -n -F 'ADR 0033' -- .claude tools`로 나온 다른 넷은 앞에 "agent-os"가 붙어 있거나 번호가 agent-os의 기록이라고 밝힌 주석 안에 있었다(2026-12-22에 봤다).

그 세션의 ADR은 커밋 직전(2026-12-23)에 0036번으로 옮겼다. `tools/sibling_overlap.py`가 열린 PR #233의 ADR 0033(`0033-who-can-see-a-document-is-set-by-the-groups-visibility-and-targets-and-narrowed-per-document.md`)과 번호가 겹친다고 알렸기 때문이다. 그래서 이 저장소의 ADR 0033은 PR #233이 병합될 때 생기고, 8행은 그때부터 그 ADR을 가리키는 것으로 읽힌다.

같은 파일의 둘째 항목은 "ADR 0005의 문장(티켓마다 `feature/` 브랜치를 딴다)"을 드는데, 이 저장소의 ADR 0005는 REST와 MCP를 한 앱이 여는 결정이다(`docs/adr/0005-rest-and-mcp-in-one-fastapi-app.md`). 그래서 8행만 고치지 않고 파일의 번호 인용을 모두 대 본다.

설계 PR(`docs/eval-screen-design`)은 하네스 파일을 싣지 않기로 했고 셀프 리뷰도 끝난 뒤라 그 세션에서 반영하지 않았다. `tools/check_adr_pointers.py`는 `docs/adr` 밖의 평문 언급을 보지 않는다고 그 규칙 파일이 적는다.
