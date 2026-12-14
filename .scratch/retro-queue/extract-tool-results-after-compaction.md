# extract-tool-results-after-compaction: 압축 뒤 일지의 준비 절을 쓰려고 세션 기록에서 도구 호출과 결과를 뽑는 스크래치 스크립트를 새로 썼다

**상태:** 열림
**어디로:** `tools/extract_asks.py`(세션 기록 JSONL에서 줄 범위를 받아 도구 호출의 명령과 결과 머리, 에이전트의 글을 차례대로 내는 모드를 더한다. 지금은 `asks`와 `agents`뿐이다)
**승인:** 자체 승인 2026-12-07, 13회차(`extract-asks-tool`의 10회차. 더하는 것이고 다섯 번째를 넘어 chore 배치 조건이다), 일지 2026-12-07-1040-backup-upgrade-screens.md, 2026-12-07-1805-backup-upgrade-spec.md(11회차: 명세 세션도 압축 뒤 "준비" 절을 쓰려고 줄 범위의 글과 도구 호출과 결과를 뽑는 `dump_text.py`를 스크래치에 새로 썼다. 선택 화면을 뽑는 `extract_ask.py`도 새로 썼는데 그 일은 `asks` 모드가 이미 한다), 2026-12-08-1043-adr-0028-skipped-schedule-job.md(12회차: 압축 뒤 PR 직전 리뷰의 원 보고를 꺼내려고 스크래치에 `find_report.py`를 새로 썼다. 그 일은 `agents` 모드가 이미 한다. 그 도구를 가리키는 글이 `.claude/skills/grilling/SKILL.md` 한 곳뿐이라, 압축 뒤 `code-review` 6단계 끝과 `retro`를 읽는 자리에서는 닿지 않았다. 반영할 때 그 두 자리에 포인터를 둘지도 함께 본다), 2026-12-13-1159-diag-bundle-screens.md(13회차: 압축 뒤 일지의 "준비"와 "사용자가 넘긴 것"을 쓰려고 `tidy-checkouts`·`EnterWorktree`의 명령과 결과를 뽑는 `tidy_extract.py`와 첫 메시지를 뽑는 `first_msg.py`를 스크래치에 새로 썼다), 2026-12-13-1713-group-kb-screens.md(14회차: 압축 뒤 선택 화면의 답을 뽑는 `ask_dump.py`, PR 직전 리뷰 브리프의 밀 주장을 뽑는 `find_brief.py`, 아티팩트 호출의 입력을 뽑는 `last_artifact.py`를 스크래치에 새로 썼다. 앞의 둘은 `tools/extract_asks.py`의 `asks`와 `agents` 모드가 이미 한다), ADR 불필요

backup-upgrade 화면 세션은 컨텍스트가 압축된 뒤에 일지를 썼다. 질문과 답은 `tools/extract_asks.py asks`로 꺼냈지만, "준비" 절의 사실(`tidy-checkouts`가 지우고 남긴 워크트리와 까닭, 브랜치를 바꾼 커밋, 휴지통에 남은 것)은 요약에 없어 세션 기록을 다시 봐야 했다. 그 도구에는 도구 호출과 결과를 꺼내는 모드가 없어 스크래치에 `early_log.py`와 `early_text.py`를 새로 쓰고, `judge` 결과 한 줄을 꺼내려고 파이썬 한 줄을 더 쳤다. 닫힌 `extract-asks-tool`이 센 사건(세션 기록에서 글을 뽑는 스크립트를 세션마다 다시 쓴다)과 같은 꼴이다.

`agents` 모드가 `user` 줄에 든 서브에이전트 보고를 읽지 못해 스크립트를 다시 쓴 일은 extract-asks-misses-user-line-handback이 따로 든다. 반영할 때 두 항목을 함께 본다.
