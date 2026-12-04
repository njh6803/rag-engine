// 탐색 항목 견본(보드 cmp-nav). 지금 화면의 항목과 다른 항목이다. 아이콘은 넓은 폭에서만 보인다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, within } from "storybook/test";
import { AdminNav } from "../organisms/AdminNav";

const meta = {
  title: "molecules/NavItem",
  component: AdminNav,
  decorators: [
    (Story) => (
      <nav aria-label="관리자 페이지" className="flex w-nav flex-col gap-1 p-3">
        <Story />
      </nav>
    ),
  ],
} satisfies Meta<typeof AdminNav>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 지금 보는 화면의 항목. 반투명 칠과 `aria-current` 가 있다. */
export const Current: Story = {
  args: { current: "dashboard" },
  play: async ({ canvasElement }) => {
    const link = within(canvasElement).getByRole("link", { name: "대시보드" });
    await expect(link.getAttribute("aria-current")).toBe("page");
  },
};

/** 다른 화면의 항목. */
export const Other: Story = {
  args: { current: null },
  play: async ({ canvasElement }) => {
    const link = within(canvasElement).getByRole("link", { name: "대시보드" });
    await expect(link.getAttribute("aria-current")).toBeNull();
  },
};
