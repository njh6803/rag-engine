import { describe, expect, it } from "vitest";

import { menuRight, menuTop } from "./menuPlacement";

// 화면 높이 800, 가장자리 여백 8, 단추와 메뉴 사이 4 를 기준으로 한다. 단추는 높이가 32 다.
const VIEWPORT = 800;

describe("메뉴의 위 끝", () => {
  it("아래에 자리가 있으면 단추 바로 아래(단추 아래 끝 + 4)에 둔다", () => {
    expect(menuTop({ top: 100, bottom: 132 }, 144, VIEWPORT)).toBe(136);
  });

  it("아래가 모자라고 위에 자리가 있으면 단추 위로 올린다", () => {
    expect(menuTop({ top: 700, bottom: 732 }, 144, VIEWPORT)).toBe(552);
  });

  it("아래도 위도 모자라면 단추를 가리더라도 메뉴 전체가 화면 안에 든다", () => {
    // 화면 높이 200 에 단추가 80~112, 메뉴 높이가 144 인 경우다. 아래로는 260 까지 내려가고 위로는 -68 에서 시작한다.
    const top = menuTop({ top: 80, bottom: 112 }, 144, 200);
    expect(top).toBe(48);
    expect(top + 144).toBeLessThanOrEqual(200 - 8);
  });

  it("메뉴가 화면보다 크면 위 끝을 가장자리 여백에 둔다", () => {
    expect(menuTop({ top: 80, bottom: 112 }, 400, 200)).toBe(8);
  });

  it("단추가 화면 위로 밀려 나가 있어도 메뉴는 가장자리 여백 아래에 둔다", () => {
    expect(menuTop({ top: -60, bottom: -28 }, 144, VIEWPORT)).toBe(8);
  });
});

describe("메뉴의 오른쪽 끝(화면 오른쪽 가장자리에서 잰 px)", () => {
  // 화면 폭 320, 가장자리 여백 8 을 기준으로 한다.
  it("왼쪽에 자리가 있으면 단추의 오른쪽 끝에 맞춘다", () => {
    expect(menuRight({ right: 280 }, 140, 320)).toBe(40);
  });

  it("단추가 화면 오른쪽 밖으로 밀려 있으면 가장자리 여백에 둔다", () => {
    expect(menuRight({ right: 700 }, 140, 320)).toBe(8);
  });

  it("단추가 왼쪽에 있어 메뉴가 화면 밖으로 나가면 왼쪽 가장자리 여백에 둔다", () => {
    // 폭 140 인 메뉴의 왼쪽 끝이 8 이면 오른쪽 끝은 148 이고, 화면 오른쪽에서 172 다.
    expect(menuRight({ right: 56 }, 140, 320)).toBe(172);
  });

  it("메뉴가 화면보다 넓으면 글이 시작하는 왼쪽 끝을 화면 안에 둔다", () => {
    expect(menuRight({ right: 280 }, 400, 320)).toBe(-88);
  });
});
