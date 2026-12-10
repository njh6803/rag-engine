// 백업 삭제 확인 창 견본(보드 bk-del-backup). 제목, 생성 시각과 생성 방법과 크기와 파일, 되돌릴 수 없다는 안내, 취소와 백업 삭제다.
// 창은 화면 위에 뜨므로 데코레이터가 이름만 든 본문을 뒤에 둔다. 지운 뒤에 창이 닫히고 목록을 다시 읽는 일, 이미 없거나 도는
// 백업이라 지우지 못했을 때 창 안에서 알리는 일은 화면 시험(`pages/BackupsPage.test`)이 본다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, screen, within } from "storybook/test";
import { DeleteBackupDialog } from "./DeleteBackupDialog";

const meta = {
  title: "organisms/DeleteBackupDialog",
  component: DeleteBackupDialog,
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
    backup: {
      name: "rag-engine-20261206T170000Z-daily.backup",
      when: "12-07 02:00",
      trigger: "daily 예약",
      size: "2.14 GB",
      failed: false,
    },
    onConfirm: fn(async () => {}),
    onClose: fn(),
  },
} satisfies Meta<typeof DeleteBackupDialog>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 다 된 백업을 지우는 창. 어느 백업인지 네 줄로 보이고, 서버 밖에 꺼내 둔 사본은 그대로라고 알린다. */
export const Confirm: Story = {
  play: async () => {
    const dialog = screen.getByRole("dialog", { name: "백업을 삭제합니다" });
    await expect(dialog).toBeVisible();
    await expect(
      within(dialog)
        .getAllByRole("term")
        .map((term) => term.textContent),
    ).toEqual(["생성 시각", "생성 방법", "크기", "파일"]);
    await expect(dialog).toHaveTextContent("12-07 02:00");
    await expect(dialog).toHaveTextContent("rag-engine-20261206T170000Z-daily.backup");
    await expect(dialog).toHaveTextContent("서버 밖에 꺼내 둔 사본은 그대로입니다.");
    await expect(within(dialog).getByRole("button", { name: "취소" })).toBeVisible();
    await expect(within(dialog).getByRole("button", { name: "백업 삭제" })).toBeVisible();
  },
};

/** 실패 기록을 지우는 창. 파일이 없어 크기는 줄표이고, 목록에서 그 기록만 지운다고 알린다. */
export const FailedRecord: Story = {
  args: {
    backup: {
      name: "rag-engine-20261205T170000Z-daily.backup",
      when: "12-06 02:00",
      trigger: "daily 예약",
      size: null,
      failed: true,
    },
  },
  play: async () => {
    const dialog = screen.getByRole("dialog", { name: "백업을 삭제합니다" });
    await expect(dialog).toHaveTextContent("목록에서 이 실패 기록을 삭제합니다.");
  },
};

/** Esc 는 창을 닫는다. */
export const CloseWithEscape: Story = {
  play: async ({ args, userEvent }) => {
    await userEvent.keyboard("{Escape}");
    await expect(args.onClose).toHaveBeenCalledTimes(1);
  },
};
