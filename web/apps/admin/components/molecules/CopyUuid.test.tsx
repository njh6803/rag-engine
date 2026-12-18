// UUID 복사(group-kb 티켓 05). 누르면 UUID 가 클립보드에 들어가고 알린다. 클립보드가 거절하거나 없는 브라우저에서는 UUID 를 눌러
// 전부 고르게 하는 안내가 선다. UUID 가 바뀌면 앞 UUID 의 복사 결과는 보이지 않는다.

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, test, vi } from "vitest";
import { CopyUuid } from "./CopyUuid";

const A = "0190f2c1-0000-7000-8000-0000000000a1";
const B = "0190f2c1-0000-7000-8000-0000000000b2";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("UUID 복사", () => {
  test("UUID 글자와 복사 단추가 보인다", () => {
    // 브라우저 환경에 클립보드가 없으면 단추를 두지 않으므로, 클립보드를 붙이는 설정을 먼저 한다.
    userEvent.setup();
    render(<CopyUuid value={A} />);

    expect(screen.getByText(A)).toBeTruthy();
    expect(screen.getByRole("button", { name: "UUID 복사" })).toBeTruthy();
  });

  test("누르면 UUID 36자를 클립보드에 넣고 복사했다고 알린다", async () => {
    const user = userEvent.setup();
    render(<CopyUuid value={A} />);

    await user.click(screen.getByRole("button", { name: "UUID 복사" }));

    expect(await screen.findByText("복사했습니다")).toBeTruthy();
    const copied = await navigator.clipboard.readText();
    expect(copied).toBe(A);
    expect(copied).toHaveLength(36);
  });

  test("UUID 가 바뀌면 앞 UUID 의 복사 결과를 새 UUID 아래에 보이지 않는다", async () => {
    const user = userEvent.setup();
    const view = render(<CopyUuid value={A} />);
    await user.click(screen.getByRole("button", { name: "UUID 복사" }));
    expect(await screen.findByText("복사했습니다")).toBeTruthy();

    view.rerender(<CopyUuid value={B} />);

    expect(screen.queryByText("복사했습니다")).toBeNull();
  });

  test("클립보드가 거절하면 직접 복사하는 방법을 알린다", async () => {
    const user = userEvent.setup();
    vi.spyOn(navigator.clipboard, "writeText").mockRejectedValue(new Error("거절"));
    render(<CopyUuid value={A} />);

    await user.click(screen.getByRole("button", { name: "UUID 복사" }));

    expect(
      await screen.findByText("복사하지 못했습니다. UUID를 눌러 전부 고른 뒤 직접 복사하세요."),
    ).toBeTruthy();
    expect(screen.queryByText("복사했습니다")).toBeNull();
  });

  test("클립보드가 없는 브라우저에서는 단추 없이 UUID 를 눌러 고르라고 안내한다", () => {
    const original = Object.getOwnPropertyDescriptor(navigator, "clipboard");
    Reflect.deleteProperty(navigator, "clipboard");
    try {
      render(<CopyUuid value={A} />);

      expect(screen.queryByRole("button", { name: "UUID 복사" })).toBeNull();
      expect(
        screen.getByText(
          "이 브라우저에서는 복사 단추를 쓸 수 없습니다. UUID를 눌러 전부 고른 뒤 복사하세요.",
        ),
      ).toBeTruthy();
      expect(screen.getByText(A)).toBeTruthy();
    } finally {
      if (original !== undefined) {
        Object.defineProperty(navigator, "clipboard", original);
      }
    }
  });
});
