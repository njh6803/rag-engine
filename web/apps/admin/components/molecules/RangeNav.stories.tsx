// 범위 넘기기 견본(보드 doc-view). 왼쪽에 지금 보는 범위와 전체 수("39–43 / 86"), 오른쪽에 이전과 다음이다. 첫 토막에서는 이전을, 끝
// 토막에서는 다음을 누를 수 없고, 새로 읽는 중이면 둘 다 누를 수 없다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, userEvent, within } from "storybook/test";
import { RangeNav } from "./RangeNav";

const meta = {
  title: "molecules/RangeNav",
  component: RangeNav,
  decorators: [
    (Story) => (
      <div className="p-4">
        <Story />
      </div>
    ),
  ],
  args: {
    label: "조각 쪽 넘기기",
    from: 39,
    to: 43,
    total: 86,
    canPrevious: true,
    canNext: true,
    onPrevious: fn(),
    onNext: fn(),
  },
} satisfies Meta<typeof RangeNav>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Middle: Story = {
  play: async ({ canvasElement, args }) => {
    const screen = within(canvasElement);
    await expect(screen.getByText("39–43")).toBeTruthy();
    await expect(screen.getByText(/86/u)).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "다음" }));
    await expect(args.onNext).toHaveBeenCalledTimes(1);
    await userEvent.click(screen.getByRole("button", { name: "이전" }));
    await expect(args.onPrevious).toHaveBeenCalledTimes(1);
  },
};

export const First: Story = {
  args: { from: 1, to: 20, canPrevious: false },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("button", { name: "이전" }).hasAttribute("disabled"),
    ).toBe(true);
  },
};

export const Last: Story = {
  args: { from: 81, to: 86, canNext: false },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("button", { name: "다음" }).hasAttribute("disabled"),
    ).toBe(true);
  },
};

/** 새로 읽는 중이다. 두 단추를 모두 누를 수 없다. */
export const Busy: Story = {
  args: { busy: true },
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    await expect(screen.getByRole("button", { name: "이전" }).hasAttribute("disabled")).toBe(true);
    await expect(screen.getByRole("button", { name: "다음" }).hasAttribute("disabled")).toBe(true);
  },
};
