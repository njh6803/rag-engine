// 비활성으로 바꾸기 창 견본(보드 fx-accounts-deactivate). 제목과 네 줄, 취소와 비활성으로 바꾸기다. 창은 화면 위에 뜨므로
// 데코레이터가 이름만 든 본문을 뒤에 둔다. 바꾼 뒤에 창이 닫히고 목록을 다시 읽는 일, 실패하면 창 안에서 알리는 일은 화면
// 시험(`pages/AccountsPage.test`)이 본다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, screen, within } from "storybook/test";
import { DisableAccountDialog } from "./DisableAccountDialog";

const meta = {
  title: "organisms/DisableAccountDialog",
  component: DisableAccountDialog,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story) => (
      <>
        <main className="p-4">
          <h1 className="text-title">운영자 계정</h1>
        </main>
        <Story />
      </>
    ),
  ],
  args: { name: "choi.ml", tokenMinutes: 5, onConfirm: fn(async () => {}), onClose: fn() },
} satisfies Meta<typeof DisableAccountDialog>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 처음 연 모양. 제목에 계정 이름이 있고 줄이 넷이며, 첫 줄은 로그인이 끊기는 분이다. */
export const Confirm: Story = {
  play: async () => {
    const dialog = screen.getByRole("dialog", { name: "choi.ml을 비활성으로 바꿉니다" });
    await expect(dialog).toBeVisible();
    const lines = within(dialog).getAllByRole("listitem");
    await expect(lines.map((line) => line.textContent)).toEqual([
      "이 계정의 로그인은 길어야 5분 안에 모두 끊깁니다.",
      "이 이름으로 새 계정을 만들 수 없습니다.",
      "로그인 기록에 남은 이름은 그대로입니다.",
      "언제든 활성으로 되돌릴 수 있습니다.",
    ]);
    await expect(within(dialog).getByRole("button", { name: "취소" })).toBeVisible();
    await expect(within(dialog).getByRole("button", { name: "비활성으로 바꾸기" })).toBeVisible();
  },
};

/** Esc 는 창을 닫는다. */
export const CloseWithEscape: Story = {
  play: async ({ args, userEvent }) => {
    await userEvent.keyboard("{Escape}");
    await expect(args.onClose).toHaveBeenCalledTimes(1);
  },
};
