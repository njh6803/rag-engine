# commit-msg-file-path-in-variable: 메시지 파일의 경로를 변수로 적은 `git commit -F "$S/…"`를 훅이 지나쳐, 72자를 넘은 제목이 전체 검사를 다 돈 뒤에야 막혔다

**상태:** 열림
**어디로:** `tools/hook_bash_commit_msg.py`(같은 명령의 앞에서 글자 그대로 대입한 변수를 풀어 `-F`의 경로를 본다)
**승인:** 자체 승인 2026-12-22, 11회차(`commit-msg-after-slow-checks`의 11회차), 일지 2026-12-22-1941-open-session-window-title.md, 2026-12-24-1743-db-source-tickets.md(12회차: 제목이 87자였고 전체 검사 1,862초를 돈 뒤 막혔다. 메시지 파일의 경로가 같은 명령의 앞에서 대입한 변수였다), 2026-12-24-2134-change-log-screens.md(13회차: `git commit -F $S/commit6.txt`로 81자 제목을 보내, 전체 검사 약 29분이 모두 통과한 뒤에야 막혔다), 2026-12-29-0318-cloud-gh-rest-calls.md(14회차: `git commit -F $S/msg.txt`로 74자 제목을 보내, pytest 1715.0초가 통과한 뒤에야 막혔다), 2026-12-31-1210-release-0-1-spec.md(15회차: `git commit -F "$S/commit_3.txt"`로 92자 제목을 보내, pytest 2153.7초가 통과한 뒤에야 막혔다), 2027-01-01-0111-judge-takeover-test.md(16회차: `git commit -F "$S/blank/judge-commit.txt"`로 89자 제목을 보내, pytest 2972.5초가 통과한 뒤에야 막혔다), ADR 불필요

제목이 74자였고 pytest 1249.1초를 돈 뒤 막혔다. 훅을 직접 불러 보니 경로를 글자 그대로 적은 같은 명령은 막았고 변수가 든 명령은 지나갔다.
