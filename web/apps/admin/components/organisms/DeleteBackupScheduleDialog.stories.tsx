// 백업 예약 삭제 확인 창 견본(보드 bk-del-sched). 제목, 그 예약이 생성한 백업은 삭제하지 않고 남긴다는 안내와 남는 백업의 수,
// 남은 백업은 더는 저절로 삭제되지 않는다는 안내, 되돌릴 수 없다는 안내, 취소와 예약 삭제다. 창은 화면 위에 뜨므로 데코레이터가
// 이름만 든 본문을 뒤에 둔다. 지운 뒤에 창이 닫히고 예약을 다시 읽는 일, 이미 없는 예약이라 지우지 못했을 때 창 안에서 알리는
// 일은 화면 시험(`pages/BackupSchedules.test`)이 본다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, screen, within } from "storybook/test";
import { DeleteBackupScheduleDialog } from "./DeleteBackupScheduleDialog";

const meta = {
  title: "organisms/DeleteBackupScheduleDialog",
  component: DeleteBackupScheduleDialog,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story) => (
      <>
        <main className="p-4">
          <h1 className="text-title">백업</h1>
        </main>
        <Story />
      </>
    ),
  ],
  args: {
    schedule: { name: "daily", backupCount: 7 },
    onConfirm: fn(async () => {}),
    onClose: fn(),
  },
} satisfies Meta<typeof DeleteBackupScheduleDialog>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 만든 백업이 있는 예약을 지우는 창. 남는 백업의 수를 먼저 알리고 위험 단추는 "예약 삭제"다. */
export const Confirm: Story = {
  play: async () => {
    const dialog = screen.getByRole("dialog", { name: "daily 예약을 삭제합니다" });
    await expect(dialog).toBeVisible();
    await expect(dialog).toHaveTextContent("이 예약이 생성한 백업 7개는 삭제하지 않고 남깁니다.");
    await expect(dialog).toHaveTextContent("남은 백업은 더는 저절로 삭제되지 않습니다.");
    await expect(dialog).toHaveTextContent("되돌릴 수 없습니다.");
    await expect(within(dialog).getByRole("button", { name: "취소" })).toBeVisible();
    await expect(within(dialog).getByRole("button", { name: "예약 삭제" })).toBeVisible();
  },
};

/** 다 된 백업이 없는 예약. 0개여도 두 안내가 그대로 선다(만드는 중이던 백업과 실패 기록이 남을 수 있다). */
export const NoBackups: Story = {
  args: { schedule: { name: "hourly-check", backupCount: 0 } },
  play: async () => {
    const dialog = screen.getByRole("dialog", { name: "hourly-check 예약을 삭제합니다" });
    await expect(dialog).toHaveTextContent("이 예약이 생성한 백업 0개는 삭제하지 않고 남깁니다.");
    await expect(dialog).toHaveTextContent("남은 백업은 더는 저절로 삭제되지 않습니다.");
  },
};

/** Esc 는 창을 닫는다. */
export const CloseWithEscape: Story = {
  play: async ({ args, userEvent }) => {
    await userEvent.keyboard("{Escape}");
    await expect(args.onClose).toHaveBeenCalledTimes(1);
  },
};
