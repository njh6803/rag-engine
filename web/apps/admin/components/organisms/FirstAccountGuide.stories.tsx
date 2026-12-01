// 계정이 하나도 없는 서버의 로그인 화면 견본(보드 fx-login-first). 입력 칸 대신 첫 계정을 만드는 명령을 안내한다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, within } from "storybook/test";
import { EntryFrame } from "../templates/EntryFrame";
import { FirstAccountGuide } from "./FirstAccountGuide";

const meta = {
  title: "organisms/FirstAccountGuide",
  component: FirstAccountGuide,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story) => (
      <EntryFrame>
        <Story />
      </EntryFrame>
    ),
  ],
} satisfies Meta<typeof FirstAccountGuide>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    await expect(
      screen.getByRole("heading", { level: 1, name: "첫 계정을 만듭니다" }),
    ).toBeTruthy();
    await expect(
      screen.getByText("docker compose exec server rag-engine create-system-admin <계정 이름>"),
    ).toBeTruthy();
    await expect(screen.getByRole("button", { name: "명령 복사" })).toBeTruthy();
    await expect(screen.getByRole("button", { name: "새로 고침" })).toBeTruthy();
  },
};
