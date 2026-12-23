// UUID 복사 견본(보드 cmp-uuid). 고정폭 UUID 와 복사 단추다. 누르면 클립보드에 넣고 확인 표지와 "복사했습니다"를 보인다.
// 클립보드가 없는 브라우저의 안내는 단위 시험이 본다(견본은 브라우저의 클립보드를 그대로 쓴다).
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, within } from "storybook/test";
import { aGroupId } from "../../testing/ids";
import { CopyUuid } from "./CopyUuid";

const meta = {
  title: "molecules/CopyUuid",
  component: CopyUuid,
  decorators: [
    (Story) => (
      <div className="p-4">
        <Story />
      </div>
    ),
  ],
  args: { value: aGroupId("설비 매뉴얼") },
} satisfies Meta<typeof CopyUuid>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  play: async ({ canvasElement, args }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText(args.value)).toBeTruthy();
    await expect(canvas.getByRole("button", { name: "UUID 복사" })).toBeTruthy();
  },
};
