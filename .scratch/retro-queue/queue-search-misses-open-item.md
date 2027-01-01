# queue-search-misses-open-item: 대기열에 새 항목을 쓰기 전의 찾기를 낱말 하나로 좁혀, 같은 사건을 15회차까지 센 열린 항목을 놓치고 새 항목을 만들어 PR 직전 리뷰가 잡았다

**상태:** 열림
**어디로:** `.claude/skills/retro/SKILL.md`(5단계의 항목 찾기에서 `<식별자>의`는 식별자를 감싼 백틱을 만나지 못한다. `<식별자>.의`처럼 사이를 `.`으로 둔 꼴도 함께 찾게 한다)
**승인:** 자체 승인 2027-01-01, 1회차(이미 있는 지침대로 찾지 않아 리뷰가 잡은 사건이라 회차로 센다), 일지 2027-01-01-0111-judge-takeover-test.md, ADR 불필요

찾은 낱말은 `commit-msg-after-slow-checks의`와 `check_commit_msg`였다. 열린 항목 `commit-msg-file-path-in-variable`은 닫힌 항목의 이름을 백틱으로 감싸 적어(`` `commit-msg-after-slow-checks`의 11회차 ``) 첫 낱말에 걸리지 않았고, 대상 파일의 전체 경로(`tools/hook_bash_commit_msg.py`)로는 찾지 않았다. 5단계는 대상 파일의 전체 경로로도 찾으라고 적는다.
