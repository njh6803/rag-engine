// 모달 창(admin 명세 "화면"). 막을 눌러도 창의 포커스가 본문으로 빠지지 않아야 Tab 과 Esc 가 계속 창 안에서 듣는다.
//
// 브라우저는 포커스를 받지 못하는 곳을 누르면 포커스를 본문으로 옮긴다. jsdom 은 그 이동을 하지 않으므로, 이동을 일으키는 기본
// 동작을 막았는지(`mouseDown` 의 `preventDefault`)로 본다. 창 안은 막지 않는다. 막으면 입력칸을 눌러도 커서가 들어가지 않는다.

import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, test, vi } from "vitest";
import { Modal } from "./Modal";

function openModal(onClose: () => void = vi.fn()): HTMLElement {
  render(
    <Modal title="시험 창" onClose={onClose}>
      <input aria-label="이름" />
    </Modal>,
  );
  return screen.getByRole("dialog");
}

/** 창을 감싼 어두운 막. */
function backdropOf(dialog: HTMLElement): HTMLElement {
  const parent = dialog.parentElement;
  if (parent === null) {
    throw new Error("창을 감싼 막이 없다.");
  }
  return parent;
}

describe("Modal", () => {
  test("막을 눌러도 닫지 않고 포커스를 본문으로 빼앗기지 않는다", () => {
    const onClose = vi.fn();
    const dialog = openModal(onClose);

    const notPrevented = fireEvent.mouseDown(backdropOf(dialog));

    expect(notPrevented).toBe(false);
    expect(onClose).not.toHaveBeenCalled();
  });

  test("창 안을 누를 때는 기본 동작을 막지 않는다", () => {
    openModal();

    const notPrevented = fireEvent.mouseDown(screen.getByLabelText("이름"));

    expect(notPrevented).toBe(true);
  });

  test("Tab 이 닿지 않는 입력(tabindex -1)은 마지막 후보로 치지 않아 마지막 단추에서 처음으로 돌아온다", () => {
    render(
      <Modal title="시험 창" onClose={vi.fn()}>
        <button type="button">확인</button>
        <input type="file" tabIndex={-1} aria-label="숨긴 칸" />
      </Modal>,
    );
    const confirm = screen.getByRole("button", { name: "확인" });
    confirm.focus();

    const notPrevented = fireEvent.keyDown(confirm, { key: "Tab" });

    // 닫기가 첫째, 확인이 마지막 후보다. 숨긴 칸이 마지막이면 여기서 돌아오지 못해 포커스가 창 밖으로 나간다.
    expect(notPrevented).toBe(false);
    expect(document.activeElement).toBe(screen.getByRole("button", { name: "닫기" }));
  });

  test("Esc 가 닫는다", () => {
    const onClose = vi.fn();
    const dialog = openModal(onClose);

    fireEvent.keyDown(dialog, { key: "Escape" });

    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
