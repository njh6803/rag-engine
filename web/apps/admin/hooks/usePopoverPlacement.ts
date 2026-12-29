import { useLayoutEffect } from "react";
import { menuRight, menuTop } from "./menuPlacement";
import type { PopupMenu } from "./usePopupMenu";

/**
 * 열린 메뉴를 화면의 맨 위 층(popover)으로 올려 단추 바로 아래 오른쪽 끝에 맞춘다. 표를 감싼 영역(`ScrollRegion`)은 가로로
 * 밀리려고 `overflow` 를 가져서, 메뉴를 영역 안에 두면 마지막 줄 근처에서 영역 아래로 삐져나온 항목이 잘렸다. popover 는 조상의
 * `overflow` 에 잘리지 않고 문서의 DOM 자리(`rootRef` 의 후손)를 지켜서 메뉴 밖 누르기 판정은 그대로다. 스크롤하거나 창 크기가
 * 바뀌면 단추에서 떨어지므로 닫는다. popover 를 모르는 환경(jsdom)에서는 아무것도 하지 않고, 메뉴는 제자리에 그려진다.
 */
export function usePopoverPlacement(menu: PopupMenu): void {
  const { open, triggerRef, menuRef, close } = menu;
  useLayoutEffect(() => {
    const element = menuRef.current;
    if (!open || element === null || !("showPopover" in element)) {
      return;
    }
    // 속성은 여기서 붙인다. JSX 에 두면 popover 를 모르는 환경에서도 속성만으로 메뉴가 숨는다.
    element.popover = "manual";
    element.showPopover();
    element.style.inset = "auto";
    window.addEventListener("scroll", close, true);
    window.addEventListener("resize", close);
    return () => {
      if (element.matches(":popover-open")) {
        element.hidePopover();
      }
      window.removeEventListener("scroll", close, true);
      window.removeEventListener("resize", close);
    };
  }, [open, menuRef, close]);
  // 메뉴를 띄운 뒤에 잰다. 띄우기 전에는 메뉴가 단추 옆에서 폭을 차지해 단추를 왼쪽으로 민다. 의존 목록을 두지 않아 열린 채 다시
  // 그려질 때마다 맞춘다. 30초마다의 읽기로 앞의 줄이 빠지면 단추가 올라가고 메뉴도 따라간다. 화면이 스크롤되어 있어
  // 브라우저가 스크롤을 맞추면 메뉴는 위의 스크롤 처리로 닫힌다.
  useLayoutEffect(() => {
    const element = menuRef.current;
    const trigger = triggerRef.current;
    if (!open || element === null || trigger === null || !("showPopover" in element)) {
      return;
    }
    const at = trigger.getBoundingClientRect();
    const { width, height } = element.getBoundingClientRect();
    // 열려 있는 동안은 스크롤하면 닫히므로 화면 밖으로 나간 항목은 스크롤로 꺼낼 수 없다. 그래서 화면 안으로 조인다.
    element.style.top = `${String(menuTop(at, height, window.innerHeight))}px`;
    element.style.right = `${String(menuRight(at, width, document.documentElement.clientWidth))}px`;
  });
}
