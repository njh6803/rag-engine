# tools-md-hook-timings-load-on-tool-read: `tools/` 파일 하나를 읽으면 `.claude/rules/tools.md`가 통째로 실리는데, 그 큰 몫이 훅 시간을 잰 기록이다

**상태:** 열림
**어디로:** `.claude/rules/tools.md`의 `훅 하나가 Bash 호출마다` 항목을 `docs/` 아래의 참고 문서로 옮기고 링크 한 줄을 남긴다. 훅을 더할 때 값을 본다는 문장은 rules에 둔다
**승인:** 자체 승인 2026-12-23, 1회차(더하는 것으로 세어 다섯 번째에 반영한다), 일지 2026-12-23-1429-group-kb-14-install-guide-and-acceptance.md, ADR 불필요

이 세션은 `tools/check_ticket.py`에서 브랜치와 티켓의 짝 규칙만 보려 했고, 훅 시간 기록이 대부분인 규칙 파일이 함께 실렸다.
