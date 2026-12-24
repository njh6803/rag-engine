# extract-asks-misses-user-line-handback: 세션 기록에서 서브에이전트의 보고를 뽑는 도구가 `user` 줄에 든 보고를 읽지 않아 스크래치 스크립트를 다시 썼다

**상태:** 열림
**어디로:** `tools/extract_asks.py`의 `agents` 모드(보고를 `type: user` 줄에서도 읽고, `<agent-message from="…">` 앞에 머리 문장이 있어도 맞게 한다. 독스트링의 "읽는 줄"과 `tests/tools/test_extract_asks.py`에 그 입력을 더한다. 도구가 기록의 새 모양을 놓치는 것을 고치는 일이라 사건 하나로 반영한다. 이 사건이 난 PR은 문서만 싣는 설계 PR이라 도구를 함께 고치지 못했다. 2회차의 모양도 함께 고친다. 보고가 서브에이전트 기록 `subagents/agent-*.jsonl`의 마지막 `SubagentHandback` 호출 입력에만 있고 메인 기록의 알림은 그 자리를 가리키기만 하면, 그 파일을 열어 보고를 읽는다. 지금 독스트링은 그 폴더를 열지 않는다고 적는다)
**승인:** 자체 승인 2026-12-13, 2회차, 일지 2026-12-12-2340-group-kb-design.md, 2026-12-13-1159-diag-bundle-screens.md(2회차: 압축 뒤 조사 보고 둘을 찾으려고 `agents` 모드를 쳤는데 보고를 찾지 못했다. 메인 기록의 작업 알림에는 보고가 `SubagentHandback` 호출에 있고 여기서 되풀이하지 않는다는 문장만 있었고, 보고는 서브에이전트 기록에 있었다), 2026-12-23-1610-db-source-design.md(3회차), 2026-12-24-0900-hwp-binary-design.md(4회차), ADR 불필요

group-kb 설계 세션이다. 셀프 리뷰 표준 축의 보고를 받은 뒤 컨텍스트가 압축되어 `uv run python tools/extract_asks.py agents <세션 기록>`으로 원문을 찾았는데, 도구가 그 에이전트를 "보고가 기록에 없다"로 냈다. 그때 기록에 든 서브에이전트는 열둘이었고(하나는 아직 돌고 있었다) 도구가 보고를 낸 것은 셋이었다.

세션 기록을 스크래치 스크립트로 세어 보니(커밋한 프로브가 아니다) 보고 글이 `queue-operation` 줄의 처음에 든 에이전트가 넷이고, `type: user` 줄에 `Another Claude session sent a message:`라는 머리 문장 뒤로 든 에이전트가 여덟이었다. 도구는 보고를 `queue-operation`의 `enqueue` 줄과 `attachment`의 `queued_command`에서만 읽고(그 독스트링의 "읽는 줄"), 보고를 알아보는 패턴이 글의 처음에 묶여 있다. 그래서 스크래치에 `find_report.py`를 새로 써서 원문을 꺼냈다.

세션 기록에서 글을 뽑는 스크립트를 다시 쓴 꼴은 열린 항목 extract-tool-results-after-compaction과 같다. 그 항목은 모드를 더하는 처방이고, 이 항목은 이미 있는 모드가 기록의 새 모양을 놓친 것을 고치는 처방이다. 반영할 때 두 항목을 함께 본다.
