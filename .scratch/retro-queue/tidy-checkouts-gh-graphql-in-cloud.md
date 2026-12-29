# tidy-checkouts-gh-graphql-in-cloud: 클라우드 세션에서 `tools/tidy_checkouts.py judge`가 `gh pr list`의 HTTP 403으로 종료 3이 되어 병합된 워크트리와 브랜치를 판정하지 못한다

**상태:** 닫힘 (.scratch/harness/issues/cloud-gh-rest-calls.md, 2026-12-29, `tools/tidy_checkouts.py`가 병합된 PR을 `gh api`로 닫힌 PR의 목록에서 쪽마다 읽는다)
**어디로:** `tools/tidy_checkouts.py`(병합된 PR을 읽는 `gh pr list --state merged`를 REST인 `gh api`로 바꾼다. 선례는 `tools/sibling_overlap.py`가 열린 PR을 읽는 길이다. 그 도구의 독스트링에 두 길의 걸린 시간을 견준 글이 있으니 함께 본다)
**승인:** 자체 승인 2026-12-23, 1회차(고침이라 추가 기준 횟수를 보지 않고 반영한다), 일지 2026-12-23-0552-doc-freshness-screens.md, ADR 불필요

doc-freshness 설계의 클라우드 세션이 병합 뒤 이 도구를 돌리다 막혔고, 그 세션의 지시문이 이 사건을 넘겼다. 클라우드 세션에서는 `gh`의 GraphQL이 막히고 REST는 된다(`.claude/rules/tools.md` 25행). 이 세션은 로컬이라 다시 재현하지 않았다.

대기열 `cloud-session-manual-setup`은 컨테이너에서 손으로 맞추면 풀리는 것을 다루고, 이 항목은 도구가 부르는 길을 바꿔야 풀린다. 같은 결함이 `tools/wait_ci.py`에서 난 것은 대기열 `wait-ci-gh-pr-view-in-cloud`다.
