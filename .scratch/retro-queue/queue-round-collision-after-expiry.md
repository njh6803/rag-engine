# queue-round-collision-after-expiry: 나란히 병합되는 두 PR이 같은 대기열 항목의 승인 줄에 회차를 더해, 뒤에 병합하는 쪽이 dev를 합칠 때 그 한 줄이 충돌한다

**상태:** 열림
**어디로:** `tools/sibling_overlap.py`(함께 고친 파일이 대기열 항목이면 승인 줄에 더한 회차가 형제와 겹치는지 짚는다. 처방은 만료한 `queue-round-collision-in-parallel-prs`와 같다)
**승인:** 자체 승인 2026-12-14, queue-round-collision-in-parallel-prs의 3회차(더하는 것이라 다섯 번째에 반영한다. 충돌은 git이 알렸고 잃은 작업이 없어 손상이 아니다), 일지 2026-12-14-2146-diag-bundle-01-diag-volume-and-settings.md(4회차, 2026-12-15: 같은 PR 196이 같은 항목의 같은 줄에서 두 번째로 충돌했다. 첫 충돌 뒤 다른 PR 둘이 그 줄에 회차를 더해 dev를 다시 합칠 때 또 났다. 그 PR들의 일지가 이미 가리키는 번호를 다시 매기지 않고 내 회차를 맨 뒤에 붙였다. 항목마다 승인 줄의 가장 큰 회차를 이 항목의 회차로 세므로 다른 항목의 회차 수는 이 줄에 적지 않는다), 2026-12-23-0055-rewrap-write-failure-test-as-root.md(5회차), 2026-12-22-2330-doc-permission-design.md(6회차: PR 233과 PR 235가 `cloud-session-manual-setup`의 승인 줄에 같은 3회차를 더했다), 2026-12-23-0639-ci-python-job-timeout-margin.md(7회차: PR 238과 PR 241이 `measured-claim-conditions-after-guideline`과 `decision-word-residue-after-fix`의 승인 줄에 회차를 더했다. 열린 PR의 회차를 먼저 읽어 다음 수를 적었으므로 수는 겹치지 않았고 줄만 충돌했다), ADR 불필요

diag-bundle 티켓 01 세션이다. 대기열 항목 `coderabbit-limit-leaves-reflect-commit-unreviewed`의 승인 줄에 PR 192의 6회차를 더한 브랜치가, PR 193(group-kb 명세)이 먼저 dev에 병합되며 같은 줄에 7회차를 더한 뒤라 `origin/dev`를 합칠 때 그 한 줄이 충돌했다. 두 회차를 차례로 이어 붙여(PR 192가 6회차, PR 193이 7회차) 풀었고 잃은 것은 없다. 승인 줄 하나에 회차를 계속 덧붙이는 모양이라 같은 항목에 회차를 더하는 두 브랜치는 늘 같은 줄을 건드린다.
