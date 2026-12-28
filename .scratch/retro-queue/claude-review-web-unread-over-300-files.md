# claude-review-web-unread-over-300-files: 변경 파일이 300개를 넘는 PR에서 claude-review가 diff를 받지 못해 화면 코드를 읽지 않고 "지적 없음"으로 끝났다

**상태:** 열림
**어디로:** `.github/workflows/claude-code-review.yml`(바뀐 파일 목록을 받는 앞 스텝이 사진(`*.png`)을 뺀 목록을 파일로 두고, 절차 1이 `gh pr diff`가 실패하면 그 목록의 파일을 작업 트리에서 읽게 한다. 허용 도구는 넓히지 않는다. 이 워크플로를 바꾸는 PR은 따로 먼저 병합한다)
**승인:** 자체 승인 2026-12-28, 1회차(고침이라 사건 하나로 반영한다), 일지 2026-12-28-1202-eval-07-evaluation-set-screens.md, ADR 불필요

PR 297은 메뉴에 항목이 늘어 정답 사진 536장이 바뀌었고 변경 파일이 632개였다. claude-review는 `gh pr diff`가 파일 300개 상한으로 실패해 `src/rag_engine/`의 파일만 열었고 `web/`의 화면 코드와 테스트는 읽지 못했다고 코멘트에 적었다. 큰 PR에서 일부만 읽는 다른 까닭(출력 잘림)은 `claude-review-partial-read-big-docs-pr`이 든다.
