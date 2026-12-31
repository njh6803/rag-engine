# 19: 그룹 화면의 "문서 목록에서 보기"가 그 그룹으로 거른다

**What to build:** 그룹 화면에서 "문서 목록에서 보기"를 누르면 문서 화면이 그 그룹의 문서만 보인다. 지금은 거르기 없이 모든 문서가 보일 수 있다. 문서 화면(`DocumentsPage.tsx`의 `groupFromAddress`)은 처음 그려질 때 주소의 `?group=`을 읽는데, Next의 `Link`로 넘어간 첫 그림에서는 주소가 아직 앞 화면의 것이다. 평가 결과 화면의 링크 둘에서 같은 원인을 실제 브라우저로 확인했다(`.scratch/eval-screen/probes/link-address/`). 이 링크는 브라우저로 확인하지 않았다. 첫 일은 다시 만들어 보는 것이다.

**Blocked by:** None (can start immediately)

**Status:** in-progress

- [x] 실제 브라우저에서 고치기 전의 동작을 확인한다. 거르기가 빠지지 않으면 그 결과를 `## Comments`에 적고 티켓을 `wontfix`로 닫는다.
- [x] 그룹 화면과 그룹 삭제 창의 "문서 목록에서 보기"를 눌러 넘어가면 문서 목록이 그 그룹으로 걸러진다.
- [x] `hooks/useCurrentUrl.ts`의 머리 주석 "화면 이동은 전체를 새로 불러온다"를 지금 코드에 맞춘다. 메뉴를 비롯한 여러 자리가 Next의 `Link`를 쓴다.
- [ ] 검사 넷(테스트, 린트·서식, 타입 검사, 경계)과 웹 검사(`pnpm -C web verify`)가 초록이다.

## Comments

- 2026-12-31: 고치기 전 코드에서 거르기가 빠지는 것을 실제 브라우저로 확인했다. 그룹 장면(`web/apps/admin/e2e/group-kb.e2e.ts`)에 두 링크를 누르는 걸음을 더하고 `pnpm -C web e2e group-kb`를 돌리니, 주소는 `?group=<그룹 UUID>`인데 "그룹" 거르기 칸의 값이 빈 값(모든 그룹)이었다. 그룹 화면의 링크만 `<a>`로 바꾼 상태에서는 삭제 창의 링크에서 같은 모양으로 실패했고, 둘 다 바꾼 뒤에는 통과했다(세 번 모두 손으로 돌려 봤다).
- 2026-12-31: 고친 방법은 eval-screen 14와 같다. 두 링크를 `<a>`로 바꿔 화면 전체를 새로 불러온다. 같은 원인의 린트 규칙은 대기열 `next-link-first-render-reads-old-address`가 든다.
