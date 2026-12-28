// 줄 끝 메뉴를 띄울 때 메뉴의 위 끝(화면 맨 위에서 잰 px)과 오른쪽 끝(화면 오른쪽 가장자리에서 잰 px)을 고른다. 메뉴는 화면에 고정(`position: fixed`)이고 열려 있는 동안
// 스크롤하면 닫히므로, 화면 밖으로 나간 항목은 고를 방법이 없다.

/** 메뉴와 화면 가장자리 사이에 두는 간격(px). */
const MENU_EDGE = 8;
/** 메뉴와 단추 사이에 두는 간격(px). */
const GAP = 4;

/**
 * 단추 바로 아래에 두고, 아래에 자리가 모자라고 위에 자리가 있으면 단추 위로 올린다. 위아래 모두 모자라면 단추를 가리더라도
 * 메뉴 전체가 화면 안에 들도록 조인다. 메뉴가 화면보다 크면 맨 위 항목이 보이도록 위 끝을 가장자리 여백에 둔다.
 */
export function menuTop(
  trigger: { readonly top: number; readonly bottom: number },
  height: number,
  viewportHeight: number,
): number {
  const lowest = viewportHeight - MENU_EDGE - height;
  let top = trigger.bottom + GAP;
  if (top > lowest && trigger.top - GAP - height >= MENU_EDGE) {
    top = trigger.top - GAP - height;
  }
  return Math.max(MENU_EDGE, Math.min(top, lowest));
}

/**
 * 메뉴의 오른쪽 끝을 단추의 오른쪽 끝에 맞춘다. 단추가 화면 오른쪽 밖으로 밀려 있거나, 단추가 왼쪽에 있어 메뉴의 왼쪽이 화면
 * 밖으로 나가면 메뉴 전체가 화면 안에 들도록 옮긴다. 메뉴가 화면보다 넓으면 글이 시작하는 왼쪽 끝을 가장자리 여백에 둔다.
 */
export function menuRight(
  trigger: { readonly right: number },
  width: number,
  viewportWidth: number,
): number {
  return Math.min(
    Math.max(MENU_EDGE, viewportWidth - trigger.right),
    viewportWidth - MENU_EDGE - width,
  );
}
