# journal-counts-stale-after-late-edits: 일지에 적은 수(정답 사진 206장, 수정 파일 8개)와 창 동작의 서술이 실제와 달랐는데 다시 대 보지 않아 PR 직전 리뷰가 잡았다

**상태:** 열림
**어디로:** `.claude/skills/implement/SKILL.md`(일지에 수나 동작을 적은 문장은 PR을 열기 직전에 `git diff --stat`과 그 코드로 다시 대 본다는 한 줄. 수는 자유 서술이라 검사로 옮길 길이 없다)
**승인:** 자체 승인 2026-12-03, 2회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-03-0041-admin-token-screen.md, 2026-12-03-0424-admin-reingest-one-document.md(2회차: 일지가 적은 수정 파일 30개와 미추적 소스 5개가 그 뒤 편집으로 31개와 6개가 되었는데 다시 대 보지 않아 PR 직전 리뷰(`coderabbit-review`)가 짚었다. 셀프 리뷰 절의 수는 리뷰 시점의 범위라 그대로 두었다), ADR 불필요

admin 12에서 일지가 정답 사진을 206장, 수정 파일을 8개로 적었으나 실제는 210장과 10개였고, 회수 창에도 요청 중 취소를 막는 갈래가 있는데 없다고 적었다. PR 직전 리뷰가 잡았다. 같은 꼴의 앞 항목은 `measured-claim-beyond-probe`(근거 문장)와 `spec-marker-count-check`(명세의 수)이고, 이 항목은 일지의 수와 동작 서술이다.
