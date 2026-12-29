# coderabbit-request-on-over-100-file-pr: 변경 파일이 105개인 PR에 병합 절차대로 `@coderabbitai review`를 두 번 남겼고 리뷰도 답도 받지 못했다

**상태:** 열림
**어디로:** `.claude/skills/next-session/merge.md`(2의 대기 단계에 문장 하나를 더한다. PR의 변경 파일 수를 세어 100개를 넘으면 `@coderabbitai review`를 남기지 않고, CodeRabbit 리뷰는 PR 직전 CLI 리뷰의 판정으로 갈음하며 PR 코멘트에 그렇게 한 줄 남기라고 적는다. 만료된 `coderabbit-file-limit-request-wasted`가 든 문장과 같다)
**승인:** 자체 승인 2026-12-23, `coderabbit-file-limit-request-wasted`의 3회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-22-2330-eval-screen-design.md, 2026-12-28-1202-eval-07-evaluation-set-screens.md(4회차, 2026-12-28: 파일 632개인 PR 297에 요청을 남겼고 31분이 지나도 리뷰와 답이 없었다), ADR 불필요

PR 238(eval-screen 설계)은 변경 파일이 105개이고 그 가운데 83개가 옮겨 온 그래프 프로브다. `merge.md`가 시키는 대로 `@coderabbitai review`를 남겼고(04:27), `tools/wait_ci.py`가 다시 요청하라고 끝나서 한 번 더 남겼다(05:01). CodeRabbit은 두 번 모두 답 코멘트를 달지 않았고 리뷰하지 않았다.

PR 127과 PR 130에서는 CodeRabbit이 파일 수가 100개를 넘는다고 답했다(대기열 `wait-ci-coderabbit-file-limit`와 만료된 `coderabbit-file-limit-request-wasted`의 본문). 이번에는 답이 없어서 까닭이 파일 수 한도인지 시간당 한도인지 가르지 못했다. 다만 파일 수를 먼저 세었다면 두 요청 모두 남기지 않았을 것이다.

도구 쪽의 고침(다시 요청하라는 안내)은 `wait-ci-coderabbit-file-limit`이 맡는다. 그 항목의 5회차가 같은 사건이다.
