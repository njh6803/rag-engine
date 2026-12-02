// 쪽 넘기기 견본(보드 doc-list). 왼쪽에 걸러진 전체 수와 범위, 오른쪽에 이전, 쪽 번호, 다음이다. 첫 쪽에서는 이전을, 끝 쪽에서는 다음을
// 누를 수 없다. 문서가 없으면 범위 대신 0건만 보인다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, userEvent, within } from "storybook/test";
import { Pager } from "./Pager";

const meta = {
  title: "molecules/Pager",
  component: Pager,
  decorators: [
    (Story) => (
      <div className="p-4">
        <Story />
      </div>
    ),
  ],
  args: {
    total: 1284,
    from: 51,
    to: 100,
    page: 2,
    pages: 26,
    onPrevious: fn(),
    onNext: fn(),
  },
} satisfies Meta<typeof Pager>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Middle: Story = {
  play: async ({ canvasElement, args }) => {
    const screen = within(canvasElement);
    await expect(screen.getByText("1,284")).toBeTruthy();
    await expect(screen.getByText("51–100")).toBeTruthy();
    await expect(screen.getByText("2 / 26")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "다음" }));
    await expect(args.onNext).toHaveBeenCalledTimes(1);
    await userEvent.click(screen.getByRole("button", { name: "이전" }));
    await expect(args.onPrevious).toHaveBeenCalledTimes(1);
  },
};

export const FirstPage: Story = {
  args: { from: 1, to: 50, page: 1 },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("button", { name: "이전" }).hasAttribute("disabled"),
    ).toBe(true);
  },
};

export const LastPage: Story = {
  args: { from: 1251, to: 1284, page: 26 },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("button", { name: "다음" }).hasAttribute("disabled"),
    ).toBe(true);
  },
};

export const Empty: Story = {
  args: { total: 0, from: 0, to: 0, page: 1, pages: 1 },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("0")).toBeTruthy();
  },
};
