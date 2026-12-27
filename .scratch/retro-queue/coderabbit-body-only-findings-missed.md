# coderabbit-body-only-findings-missed: CodeRabbit 리뷰의 지적 가운데 줄에 달리지 않고 리뷰 본문에만 있는 것을 줄별 코멘트만 세다가 놓쳤다

**상태:** 열림
**어디로:** `.claude/skills/next-session/merge.md` "병합 전" 2(봇 회차)의 반영에 한 줄(CodeRabbit의 지적은 줄별 코멘트(`pulls/<번호>/comments`)와 리뷰 본문(`pulls/<번호>/reviews`)의 "Outside diff"와 "Additional comments" 묶음을 함께 센다)
**승인:** 자체 승인 2026-12-24, 1회차(더하는 것이라 다섯 번째에 반영한다. 커밋 전에 셀프 리뷰가 찾아 잃은 것이 없어 손상이 아니다), 일지 2026-12-24-1245-query-server-design.md, ADR 불필요

query-server 설계 PR #265의 첫 봇 회차다. CodeRabbit 리뷰의 지적은 Major 둘과 Minor 여섯이었는데, 줄에 단 코멘트는 다섯이고 나머지 셋은 리뷰 본문의 "Outside diff" 묶음(하나)과 "Additional comments" 묶음(둘)에만 있었다. 이 세션은 줄별 코멘트 다섯과 본문에서 낱말로 찾은 하나만 세어 둘(ADR 0025의 다른 문장에 다는 표시, 일지의 비밀번호 확인 범위)을 판정 없이 지나쳤다. 리뷰 본문을 추리려고 쓴 스크립트가 본문의 묶음까지 지운 탓이다. 반영 커밋 전에 돌린 셀프 리뷰의 명세 축이 리뷰 본문을 `gh api`로 다시 읽어 찾았다.
