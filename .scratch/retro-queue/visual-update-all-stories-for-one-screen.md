# visual-update-all-stories-for-one-screen: 화면 하나만 고쳤는데 비교용 사진을 모두 다시 찍어 21분을 기다렸다

**상태:** 열림
**어디로:** `web/apps/admin/visual/playwright.config.ts`(정답 사진을 다시 만드는 명령을 적은 주석에, `-g <스토리 이름>`으로 고친 화면만 찍는 길을 적는다. 전체를 대 보는 일은 CI의 `visual` 잡이 한다)
**승인:** 자체 승인 2026-12-28, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-28-2335-eval-22-llm-export-switch.md, ADR 불필요 2회차 2026-12-31, 일지 2026-12-31-0620-eval-15-query-result-screen.md.

eval-screen 22는 지식베이스 상세 화면만 고쳤다. `pnpm -C web visual:admin:update`를 인자 없이 쳐서 752건이 21분 돌았고, 바뀐 사진은 그 화면의 60장뿐이었다. 그사이 `dev`가 움직여 다시 찍을 때는 `pnpm -C web visual:admin:update -g organisms-knowledgebasedetailview`로 좁혔다. 이 인자는 `web/tools/visual.ts`의 머리 주석에만 적혀 있다.
