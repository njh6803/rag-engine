// 문서 지우기 확인 창 견본(보드 doc-delete). 처음 모양, 지우는 중, 서버가 지우지 못한 모양이다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, userEvent, within } from "storybook/test";
import { failureOf } from "../../api/failure";
import { DeleteDocumentDialog } from "./DeleteDocumentDialog";

const meta = {
  title: "organisms/DeleteDocumentDialog",
  component: DeleteDocumentDialog,
  parameters: { layout: "fullscreen" },
  args: {
    title: "스캔본 계약서.pdf",
    pending: false,
    failure: null,
    onConfirm: fn(),
    onCancel: fn(),
  },
} satisfies Meta<typeof DeleteDocumentDialog>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  play: async ({ canvasElement, args }) => {
    const dialog = within(canvasElement).getByRole("dialog", {
      name: "스캔본 계약서.pdf 문서를 지웁니다",
    });
    await expect(within(dialog).getByText(/30일 안에는/u)).toBeTruthy();
    await userEvent.click(within(dialog).getByRole("button", { name: "지우기" }));
    await expect(args.onConfirm).toHaveBeenCalledTimes(1);
    await userEvent.click(within(dialog).getByRole("button", { name: "취소" }));
    await expect(args.onCancel).toHaveBeenCalledTimes(1);
  },
};

/** 지우는 요청이 가는 중. 지우기 단추를 다시 눌러도 요청을 더 보내지 않는다. */
export const Pending: Story = {
  args: { pending: true },
  play: async ({ canvasElement, args }) => {
    const button = within(canvasElement).getByRole("button", { name: "지우기" });
    await expect(button.getAttribute("aria-busy")).toBe("true");
    await userEvent.click(button);
    await expect(args.onConfirm).not.toHaveBeenCalled();
  },
};

/** 서버가 지우지 못했다. 까닭을 창 안에 보이고 창은 닫지 않는다. */
export const Failed: Story = {
  args: {
    failure: failureOf(409, {
      type: "about:blank",
      title: "진행 중",
      status: 409,
      code: "source_change_in_progress",
      request_id: "0190f2c1-0000-7000-8000-000000000001",
    }),
  },
  play: async ({ canvasElement }) => {
    const alert = within(canvasElement).getByRole("alert");
    await expect(alert.textContent).toContain("문서를 지우지 못했습니다");
    await expect(alert.textContent).toContain(
      "앞선 지우기, 복구, 그룹 옮기기가 아직 끝나지 않았습니다",
    );
  },
};
