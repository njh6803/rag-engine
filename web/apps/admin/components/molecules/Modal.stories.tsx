// 모달 창 견본. 어두운 막 위의 창 하나다. 제목이 창의 이름이고, 열리면 포커스가 창으로 들어오며, Esc 와 닫기 단추가 닫는다. 막을 눌러서는
// 닫지 않는다(올리는 도중 실수로 누르면 올리기가 끊긴다).
import { Button } from "@rag-engine/ui";
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, userEvent, within } from "storybook/test";
import { Modal } from "./Modal";

const meta = {
  title: "molecules/Modal",
  component: Modal,
  parameters: { layout: "fullscreen" },
  args: {
    title: "문서를 지웁니다",
    onClose: fn(),
    children: (
      <>
        <p className="text-body text-text-muted">창 안에 들어가는 글입니다.</p>
        <div className="flex justify-end gap-2">
          <Button variant="secondary">취소</Button>
          <Button variant="danger">지우기</Button>
        </div>
      </>
    ),
  },
} satisfies Meta<typeof Modal>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement).getByRole("dialog", { name: "문서를 지웁니다" });
    await expect(dialog.getAttribute("aria-modal")).toBe("true");
    await expect(document.activeElement).toBe(dialog);
  },
};

/** 제목이 길어도 창 안에서 줄을 바꾼다. */
export const LongTitle: Story = {
  args: {
    title:
      "아주아주아주긴파일이름이_붙은_분기별_점검_일지_2026년_11월_최종_수정본_검토용.pdf 문서를 지웁니다",
  },
};

/** Esc 와 닫기 단추가 닫는다. */
export const Closing: Story = {
  play: async ({ canvasElement, args }) => {
    const dialog = within(canvasElement).getByRole("dialog", { name: "문서를 지웁니다" });
    await userEvent.click(within(dialog).getByRole("button", { name: "닫기" }));
    await expect(args.onClose).toHaveBeenCalledTimes(1);
    await userEvent.keyboard("{Escape}");
    await expect(args.onClose).toHaveBeenCalledTimes(2);
  },
};

/** Tab 은 창 안에서만 돈다. 마지막 단추에서 Tab 을 누르면 첫 단추(닫기)로 돌아온다. */
export const FocusStaysInside: Story = {
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement).getByRole("dialog", { name: "문서를 지웁니다" });
    await userEvent.click(within(dialog).getByRole("button", { name: "지우기" }));
    await userEvent.tab();
    await expect(document.activeElement).toBe(within(dialog).getByRole("button", { name: "닫기" }));
  },
};
