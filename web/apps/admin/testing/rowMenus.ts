// 줄 끝 ⋯ 메뉴가 실제로 보이는지 견본의 play 가 재는 도우미. 잘림은 배치가 있는 브라우저에서만 드러나 jsdom 시험은 보지 못한다.
import { expect, userEvent, within } from "storybook/test";
import { VIEWPORTS } from "../.storybook/viewports";

/** 다음 프레임까지 기다린다. 스크롤 이벤트는 `requestAnimationFrame` 의 콜백보다 먼저 온다. */
function nextFrame(): Promise<number> {
  return new Promise((resolve) => {
    requestAnimationFrame(resolve);
  });
}

/**
 * 요소가 보이게 화면을 옮기고, 그 스크롤의 이벤트가 지나가기를 기다린다. 글꼴이 도착하면 표의 높이가 1px 바뀌고, 화면이 스크롤되어
 * 있으면 브라우저가 스크롤을 맞추며 그 이벤트가 메뉴를 닫는다. 그래서 글꼴부터 기다린다.
 */
export async function bringIntoView(element: HTMLElement): Promise<void> {
  await document.fonts.ready;
  element.scrollIntoView({ block: "nearest" });
  await nextFrame();
}

/** 열린 메뉴가 네 귀퉁이와 항목마다의 가운데까지 보이는가. 잘리거나 가려진 자리를 짚으면 메뉴 밖의 요소가 나온다. */
export async function expectMenuShown(menu: HTMLElement): Promise<void> {
  const { left, right, top, bottom } = menu.getBoundingClientRect();
  // 둥근 모서리의 바깥을 짚지 않게 안쪽으로 들어온다.
  for (const x of [left + 8, right - 8]) {
    for (const y of [top + 8, bottom - 8]) {
      await expect(menu.contains(document.elementFromPoint(x, y)), "메뉴의 귀퉁이").toBe(true);
    }
  }
  for (const item of within(menu).getAllByRole("menuitem")) {
    const at = item.getBoundingClientRect();
    const shown = document.elementFromPoint(at.left + at.width / 2, at.top + at.height / 2);
    await expect(item.contains(shown), `"${item.textContent}" 항목의 가운데`).toBe(true);
  }
}

/** 열린 메뉴가 화면 안에 모두 들고, 넓은 폭에서는 오른쪽 끝이 단추의 오른쪽 끝에 맞는가. */
export async function expectAtTrigger(menu: HTMLElement, trigger: HTMLElement): Promise<void> {
  const at = menu.getBoundingClientRect();
  const width = document.documentElement.clientWidth;
  await expect(at.left).toBeGreaterThanOrEqual(0);
  await expect(at.right).toBeLessThanOrEqual(width);
  await expect(at.top).toBeGreaterThanOrEqual(0);
  await expect(at.bottom).toBeLessThanOrEqual(window.innerHeight);
  if (width >= VIEWPORTS.wide.width) {
    await expect(at.right).toBeCloseTo(trigger.getBoundingClientRect().right, 0);
  }
}

/** 표의 줄마다 메뉴를 차례로 열어, 항목이 모두 보이고 표가 위아래로 밀리지 않는지 본다. */
export async function expectEveryRowMenuShown(
  canvasElement: HTMLElement,
  regionName: string,
  rows: number,
): Promise<void> {
  const region = within(canvasElement).getByRole("region", { name: regionName });
  const triggers = within(region)
    .getAllByRole("button")
    .filter((button) => button.getAttribute("aria-haspopup") === "menu");
  await expect(triggers).toHaveLength(rows);
  for (const trigger of triggers) {
    // 화면 밖의 단추를 그대로 누르면 시험 도구가 옮긴 포커스가 화면을 스크롤하고, 그 스크롤이 방금 연 메뉴를 닫는다.
    await bringIntoView(trigger);
    await userEvent.click(trigger);
    const menu = within(region).getByRole("menu");
    await expectMenuShown(menu);
    await expectAtTrigger(menu, trigger);
    await expect(region.scrollTop, "표가 위아래로 밀린 거리").toBe(0);
    await userEvent.keyboard("{Escape}");
    await expect(within(region).queryByRole("menu")).toBeNull();
  }
}
