# queue-round-collision-after-expiry: 나란히 병합되는 두 PR이 같은 대기열 항목의 승인 줄에 회차를 더해, 뒤에 병합하는 쪽이 dev를 합칠 때 그 한 줄이 충돌한다

**상태:** 열림
**어디로:** `tools/sibling_overlap.py`(함께 고친 파일이 대기열 항목이면 승인 줄에 더한 회차가 형제와 겹치는지 짚는다. 처방은 만료한 `queue-round-collision-in-parallel-prs`와 같다)
**승인:** 자체 승인 2026-12-14, queue-round-collision-in-parallel-prs의 3회차(더하는 것이라 다섯 번째에 반영한다. 충돌은 git이 알렸고 잃은 작업이 없어 손상이 아니다), 일지 2026-12-14-2146-diag-bundle-01-diag-volume-and-settings.md, ADR 불필요

diag-bundle 티켓 01 세션이다. 대기열 항목 `coderabbit-limit-leaves-reflect-commit-unreviewed`의 승인 줄에 PR 192의 6회차를 더한 브랜치가, PR 193(group-kb 명세)이 먼저 dev에 병합되며 같은 줄에 7회차를 더한 뒤라 `origin/dev`를 합칠 때 그 한 줄이 충돌했다. 두 회차를 차례로 이어 붙여(PR 192가 6회차, PR 193이 7회차) 풀었고 잃은 것은 없다. 승인 줄 하나에 회차를 계속 덧붙이는 모양이라 같은 항목에 회차를 더하는 두 브랜치는 늘 같은 줄을 건드린다.
