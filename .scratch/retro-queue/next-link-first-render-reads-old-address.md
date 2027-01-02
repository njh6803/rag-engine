# next-link-first-render-reads-old-address: 주소의 질의 인자를 첫 그림에서 읽는 화면으로 가는 링크를 Next의 `Link`로 써서, 링크를 눌러 넘어가면 수정 창이 뜨지 않고 거르기가 빠졌다

**상태:** 열림
**어디로:** `web/eslint.config.mjs`(`Link`의 `href`에 질의 인자가 있으면 알리는 규칙)
**승인:** 자체 승인 2026-12-30, 1회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-31-0000-eval-14-result-screen.md, 2026-12-31-0846-group-19-group-filter-lost-on-link.md(2회차, 2026-12-31: 그룹 화면과 그룹 삭제 창의 문서 화면 링크가 같은 꼴이었다. 삭제 창의 링크는 `href={documentsHref}`처럼 변수로 넘겨, 글자에서 질의 인자를 찾는 규칙은 못 잡을 수 있다), ADR 불필요

화면 시험(jsdom)은 주소를 먼저 바꾸고 화면을 그려 이 길을 지나지 않는다. PR 직전 리뷰가 가능성으로 보고했고 실제 브라우저에서 확인했다(`.scratch/eval-screen/probes/link-address/`).
