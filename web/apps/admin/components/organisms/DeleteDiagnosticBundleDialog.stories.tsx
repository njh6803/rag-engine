// 진단 묶음 삭제 확인 창 견본(보드 sys-del). 제목, 생성 시각과 생성 방법과 크기와 파일, 되돌릴 수 없다는 안내, 취소와 진단 묶음 삭제다.
// 창은 화면 위에 뜨므로 데코레이터가 이름만 든 본문을 뒤에 둔다. 지운 뒤에 창이 닫히고 목록을 다시 읽는 일, 이미 없는 묶음을
// 성공으로 다루는 일, 다른 이유로 지우지 못했을 때 창 안에서 알리는 일은 화면 시험(`pages/SystemPage.test`)이 본다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, screen, within } from "storybook/test";
import { DeleteDiagnosticBundleDialog } from "./DeleteDiagnosticBundleDialog";

const meta = {
  title: "organisms/DeleteDiagnosticBundleDialog",
  component: DeleteDiagnosticBundleDialog,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story) => (
      <>
        <main className="p-4">
          <h1 className="text-title">시스템</h1>
        </main>
        <Story />
      </>
    ),
  ],
  args: {
    bundle: {
      name: "rag-engine-diag-20261212-1310.json",
      when: "12-12 22:10",
      via: "명령",
      size: "14.0 KB",
    },
    onConfirm: fn(async () => {}),
    onClose: fn(),
  },
} satisfies Meta<typeof DeleteDiagnosticBundleDialog>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 묶음 하나를 지우는 창. 어느 묶음인지 네 줄로 보이고, 내려받은 사본은 그대로라고 알린다. */
export const Confirm: Story = {
  play: async () => {
    const dialog = screen.getByRole("dialog", { name: "진단 묶음을 삭제합니다" });
    await expect(dialog).toBeVisible();
    await expect(
      within(dialog)
        .getAllByRole("term")
        .map((term) => term.textContent),
    ).toEqual(["생성 시각", "생성 방법", "크기", "파일"]);
    await expect(dialog).toHaveTextContent("12-12 22:10");
    await expect(dialog).toHaveTextContent("rag-engine-diag-20261212-1310.json");
    await expect(dialog).toHaveTextContent("내려받은 사본은 그대로입니다.");
    await expect(within(dialog).getByRole("button", { name: "취소" })).toBeVisible();
    await expect(within(dialog).getByRole("button", { name: "진단 묶음 삭제" })).toBeVisible();
  },
};

/** Esc 는 창을 닫는다. */
export const CloseWithEscape: Story = {
  play: async ({ args, userEvent }) => {
    await userEvent.keyboard("{Escape}");
    await expect(args.onClose).toHaveBeenCalledTimes(1);
  },
};
