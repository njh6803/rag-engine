// 관리자가 주소로 시스템 화면을 연 모양(보드 sys-denied). 틀 안에서 머리와 안내만 서고, 탐색에는 백업, 계정, 시스템 항목이 없다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import { SystemDenied } from "./SystemDenied";

const meta = {
  title: "organisms/SystemDenied",
  component: SystemDenied,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story) => (
      <AdminFrame
        nav={<AdminNav current={null} />}
        account={
          <AccountMenu
            name="kim.dev"
            tier="admin"
            pending={false}
            failed={false}
            onLogOut={fn(() => Promise.resolve())}
          />
        }
      >
        <Story />
      </AdminFrame>
    ),
  ],
} satisfies Meta<typeof SystemDenied>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 머리 "시스템" 아래에 안내만 선다. 읽는 값도 단추도 없다. */
export const Default: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("heading", { level: 1, name: "시스템" })).toBeVisible();
    await expect(canvas.getByRole("status")).toHaveTextContent("이 계정으로는 볼 수 없습니다");
    await expect(canvas.getByRole("status")).toHaveTextContent(
      "시스템 화면은 시스템 관리자만 다룹니다. 진단 묶음이 필요하면 시스템 관리자에게 알리세요.",
    );
    await expect(canvas.queryByRole("link", { name: "시스템" })).toBeNull();
    await expect(canvas.queryByRole("button", { name: "새로 고침" })).toBeNull();
  },
};
