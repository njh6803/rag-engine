# evaluation-sets-story-menu-flake: 평가 세트 화면의 Default 스토리가 storybook 시험에서 두 폭 모두 삭제 메뉴 항목을 찾지 못해 한 번 빨갰고, 다시 돌리자 통과했다

**상태:** 열림
**어디로:** `web/apps/admin/components/organisms/EvaluationSetsView.stories.tsx`(Default 스토리가 메뉴를 열고 삭제 항목을 찾는 자리. 까닭을 아직 가르지 않았다)
**승인:** 자체 승인 2026-12-29, 1회차(고침이지만 까닭을 모른다. 다시 나면 원인을 가려 고친다), 일지 2026-12-29-0043-last-reindex-and-history.md, ADR 불필요

`pnpm -C web run test:storybook`의 첫 실행에서 `menuitem`(이름은 평가 세트 삭제)을 찾지 못했다. `origin/dev` `fd27243f` 위에서 돌렸고, 그 앞의 eval-screen 27이 이 화면의 메뉴를 고쳤다. 그 변경이 까닭인지는 보지 않았다. 그때 이 브랜치는 이 화면을 고치지 않았다.
