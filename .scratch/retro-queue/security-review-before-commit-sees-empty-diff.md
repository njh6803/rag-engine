# security-review-before-commit-sees-empty-diff: 작업을 커밋하기 전에 내장 `/security-review`를 불러, 리뷰에 실린 diff가 비어 있었다

**상태:** 열림
**어디로:** `.claude/settings.json`(Skill 도구로 `security-review`를 부를 때 작업 트리에 커밋하지 않은 변경이 있으면 알리는 계기 훅)
**승인:** 자체 승인 2026-12-29, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-29-0019-eval-09-run-evaluation-on-worker.md, ADR 불필요

PR 템플릿은 작업을 커밋하고 기준 브랜치를 합친 뒤에 돌리라고 적는다. 이 세션은 커밋 전에 불렀고, 스킬이 실은 `DIFF CONTENT`와 `FILES MODIFIED`가 빈 출력이었다. 리뷰하는 서브에이전트에게 미커밋 변경과 새 파일을 직접 읽으라고 적어 범위는 빠지지 않았다.
