// 화면 머리 견본(보드 dash). 제목 `h1`, 흐린 설명, 오른쪽의 동작이다. 좁은 폭에서는 동작이 제목 아래로 내려간다.
import { Button } from "@rag-engine/ui";
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, within } from "storybook/test";
import { ScreenHeader } from "./ScreenHeader";

const meta = {
  title: "molecules/ScreenHeader",
  component: ScreenHeader,
  decorators: [
    (Story) => (
      <div className="p-4">
        <Story />
      </div>
    ),
  ],
  args: { title: "대시보드" },
} satisfies Meta<typeof ScreenHeader>;

export default meta;
type Story = StoryObj<typeof meta>;

export const TitleOnly: Story = {
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("heading", { level: 1, name: "대시보드" }),
    ).toBeTruthy();
  },
};

export const WithDescriptionAndAction: Story = {
  args: {
    description: "30초마다 새로 읽습니다. 19:38에 읽었습니다.",
    action: <Button variant="secondary">새로 고침</Button>,
  },
};
