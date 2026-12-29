# wait-ci-gh-pr-view-in-cloud: 클라우드 세션에서 `tools/wait_ci.py`가 `gh pr view`의 HTTP 403으로 세 번 실패하고 종료 4로 끝나, 병합 절차의 대기를 띄우지 못한다

**상태:** 닫힘 (.scratch/harness/issues/cloud-gh-rest-calls.md, 2026-12-29, `tools/wait_ci.py`가 PR의 머리, 충돌 여부, 검사를 모두 `gh api`로 읽는다. `tools/`에서 `gh pr`를 부르는 자리는 `hook_pr_head_sync` 하나가 남았고, 두는 까닭은 티켓에 있다)
**어디로:** `tools/wait_ci.py`(`fetch_pr`가 PR의 머리, 병합할 수 있는지, 검사 묶음을 읽는 `gh pr view <번호> --json headRefOid,mergeable,statusCheckRollup`을 REST인 `gh api`로 바꾼다. 같은 함수가 체크 런 목록과 combined status는 이미 `gh api`로 읽는다)
**승인:** 자체 승인 2026-12-24, 1회차(고침이라 사건 하나로 반영한다. 도구를 고치는 일은 문서만 든 설계 PR의 범위 밖이라 그 세션에서 반영하지 않았다), 일지 2026-12-24-1100-change-log-design.md, 2026-12-28-1211-eval-05-evidence-check.md(2회차, 2026-12-28: 지시문이 이 도구가 실패한다고 알려 주어 돌리지 않았고, 커밋의 체크 런을 `gh api`로 읽고 PR 구독으로 깨어나는 것으로 대신했다), 2026-12-28-1315-api-port-and-reader-token-spec.md(3회차: 2는 열린 PR 283이 먼저 적었다), ADR 불필요

change-log 설계의 클라우드 세션이 PR 255의 검사를 기다리려고 `uv run python tools/wait_ci.py 255`를 돌렸다. 출력은 `HTTP 403: GitHub GraphQL is not available from Claude Code sessions`로 시작하는 줄 셋과 `끝: gh 가 연달아 3번 실패했다. 위 오류를 사람에게 알린다`였고 종료 코드는 4였다. 그 세션은 그 머리의 체크 런 목록을 `gh api`로 직접 읽고 PR 구독 이벤트로 깨어나는 것으로 대신했다.

같은 결함이 `tools/tidy_checkouts.py`에서 난 것이 대기열 `tidy-checkouts-gh-graphql-in-cloud`다. 두 사례이므로, 반영할 때 `tools/`에서 `gh pr`을 부르는 나머지 자리도 함께 찾아 한 번에 바꾼다.
