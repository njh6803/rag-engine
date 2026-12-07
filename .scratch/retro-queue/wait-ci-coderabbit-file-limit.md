# wait-ci-coderabbit-file-limit: CodeRabbit이 파일 수 한도로 리뷰를 건너뛴 PR에서 `wait_ci`가 리뷰를 요청하지 않았다고 끝나 다시 요청하라고 안내한다

**상태:** 열림
**어디로:** `tools/wait_ci.py`(건너뜀의 까닭을 PR의 CodeRabbit 답 코멘트로 가르고, 파일 수 한도로 건너뛰었으면 다시 요청하라고 하지 않고 검사와 다른 봇 리뷰로 판정하라고 안내하며, 시간당 한도로 거절했으면(`Review rate limited`) 다시 요청하라고 하지 않고 한도와 풀리는 시각을 끝 줄에 적는다. 못 보는 것의 "파일 수 한도" 항목을 고친다)
**승인:** 자체 승인 2026-11-28, 1회차(도구의 버그를 고치는 것이라 사건 하나로 반영한다. 사건이 난 PR은 화면과 이름 바꾸기를 담아 그 PR에는 싣지 않았다), 일지 2026-11-26-1938-admin-screens.md, ADR 불필요. 2회차 2026-12-07, 일지 2026-12-07-1040-backup-upgrade-screens.md(PR 159. 까닭이 시간당 한도였다)

PR #127에서 `@coderabbitai review`를 남기자, CodeRabbit이 "Review skipped: 114 files exceed the limit of 100."으로 답했다. 머리 커밋의 CodeRabbit 체크 런은 SKIPPED였고, `wait_ci`가 찍은 그 상태의 설명은 "Review skipped: manual review required for this OSS repository"였다. `wait_ci`는 종료 4와 "리뷰가 요청되지 않았다. `@coderabbitai review` 를 남기고 다시 띄운다"로 끝났다. 체크 런은 요청 전의 건너뜀과 같은 꼴이라, 까닭은 PR에 달린 CodeRabbit의 답 코멘트에서 읽어야 한다. 다시 요청해도 파일 수가 그대로라 같은 한도에 걸릴 것으로 어림하고(다시 요청해 보지는 않았다), 그 요청은 시간당 한 번인 리뷰 한도(`docs/constitution/operations.md` 리뷰 파이프라인)를 쓸 것으로 어림한다(건너뛴 요청이 한도를 쓰는지는 재지 않았다). `next-session` `merge.md` 2에 CodeRabbit이 리뷰할 수 없는 PR의 회차를 세는 문장을 더하는 것은 고침이 아니라 더하는 것이라 이 항목에 싣지 않는다. 도구의 안내가 다음 할 일을 알리면 그 문장은 들지 않는다. 같은 도구의 다른 갈래는 `wait-ci-stale-review-state-on-rerequest`다. 스킬에 그 문장을 더하는 일은 `coderabbit-file-limit-request-wasted`가 싣는다.

2회차(PR 159): 반영 커밋을 푸시하고 `@coderabbitai review`를 남기자 CodeRabbit이 시간당 한도로 거절하는 답 코멘트를 달았다(같은 PR의 첫 리뷰가 그 시간의 한도를 썼다). 머리 커밋의 체크 런은 SKIPPED였고 설명은 1회차와 같은 "Review skipped: manual review required for this OSS repository"였으며, `wait_ci`는 같은 종료 4와 같은 다시 요청하라는 끝 줄로 끝났다. 까닭만 파일 수 한도에서 시간당 한도로 바뀌었고, 체크 런으로는 둘 다 요청 전의 건너뜀과 가를 수 없다. 한도가 풀리기 전에 다시 띄우면 같은 끝 줄을 되풀이할 것으로 어림한다(다시 띄우지 않았다).
