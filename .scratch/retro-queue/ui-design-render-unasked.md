# ui-design-render-unasked: 화면을 그리는 세션이 사람이 청하지 않았는데 내장 브라우저로 아티팩트를 열어 그림을 보려 했다

**상태:** 만료 2026-12-28
**어디로:** 훅 후보(PreToolUse. 내장 브라우저의 `navigate`·`preview_start`가 claude.ai 아티팩트 주소를 열 때 `.claude/skills/ui-design/SKILL.md` 5의 "찍어 보거나 렌더해 확인하는 일은 사람이 청할 때만 한다"를 돌려준다. 그 문장이 이미 있는데 어겨졌으므로 지침 다음 층이다)
**승인:** 자체 승인 2026-12-13, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-13-1159-diag-bundle-screens.md, ADR 불필요

diag-bundle 화면 세션은 쪽 2를 다 올린 뒤 그림을 보려고 내장 브라우저로 아티팩트 주소를 열었다. claude.ai 로그인 화면이 떠 보지 못하고 탭을 닫았다. 같은 기능의 충돌 목록 `.scratch/diag-bundle/design/frontend-design-conflicts.md`도 "사람이 청할 때만 렌더하거나 찍는다"를 적고 있었다.

이웃 항목은 ui-design-board-height-unmeasured다. 같은 문장을 따르느라 재지 않은 화면의 잘림을 사람이 찾은 일이라, 반영할 때 함께 본다.
