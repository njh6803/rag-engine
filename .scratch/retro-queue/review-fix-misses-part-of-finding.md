# review-fix-misses-part-of-finding: 리뷰의 지적 하나가 청한 것이 둘 이상인데 하나만 고치고 고쳤다고 답해, PR 봇이 같은 스레드에 다시 냈다

**상태:** 열림
**어디로:** `.claude/skills/code-review/SKILL.md` 6단계 1에 한 줄(고쳤다고 적기 전에 지적의 글이 청한 것을 하나씩 짚어 고친 것과 대 본다. 검사로는 두지 않는다. 지적의 글을 읽어야 해서 기계로 가를 규칙이 없다)
**승인:** 자체 승인 2026-12-24, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-24-1039-qdrant-search-design.md, 2026-12-28-1130-query-server-tickets.md(2회차), 2026-12-29-2033-doc-permission-spec.md(3회차), ADR 불필요

qdrant-search 설계 세션이다. PR 256의 CodeRabbit 첫 회차 18건을 모두 고쳤다고 답했는데, 셋은 지적이 청한 것 가운데 하나를 빠뜨렸다. 기다리기에 기한을 두면서 마지막으로 받은 오류를 알리라는 말을, 되돌리기를 `finally`로 옮기면서 되돌리지 못했을 때 할 일을 알리라는 말을, 같은 질의를 돌게 고치면서 같은 횟수로 돌라는 말을 놓쳤다. CodeRabbit이 1분쯤 뒤에 스레드마다 다시 짚었고, 파이썬 파일이 든 커밋이 하나 더 들어 전체 pytest와 CI를 한 번 더 돌았다. 지적을 닫기 전에 대 보는 것이 빠진 이웃 항목이 `triage-handoff-skips-finding-case`다. 반영할 때 함께 본다.

이웃 항목 `review-fix-misses-sibling-sentence`는 지적이 청하지 않았지만 같은 전제에 걸리는 문장을 남긴 일이다. 반영할 때 함께 본다.
