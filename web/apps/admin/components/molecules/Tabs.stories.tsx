// 탭 줄 견본(보드 doc-view). 문서 화면은 "파싱 결과" 탭 하나만 두거나(원본이 없는 문서) "원본" 탭을 더해 둘을 둔다. 두 모양을 같이 그려, 고른 탭만 아래 줄이
// 강조색이고 글이 진한 것을 본다. 탭을 누르거나 좌우 화살표 키를 누르면 그 탭을 알린다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, userEvent, within } from "storybook/test";
import { Tabs } from "./Tabs";

const meta = {
  title: "molecules/Tabs",
  component: Tabs,
  decorators: [
    (Story) => (
      <div className="p-4">
        <Story />
      </div>
    ),
  ],
  args: {
    label: "문서 보기",
    tabs: [{ id: "parsed", label: "파싱 결과" }],
    current: "parsed",
    onSelect: fn(),
  },
} satisfies Meta<typeof Tabs>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 탭이 하나다. 고른 탭이다. */
export const OneTab: Story = {
  play: async ({ canvasElement }) => {
    const tab = within(canvasElement).getByRole("tab", { name: "파싱 결과" });
    await expect(tab.getAttribute("aria-selected")).toBe("true");
  },
};

const TWO = [
  { id: "parsed", label: "파싱 결과" },
  { id: "original", label: "원본" },
];

/** 탭이 둘이다. 고르지 않은 탭을 누르면 그 탭을 알리고, 오른쪽 화살표는 다음 탭을 고른다. */
export const TwoTabs: Story = {
  args: { tabs: TWO },
  play: async ({ canvasElement, args }) => {
    const screen = within(canvasElement);
    await expect(screen.getByRole("tab", { name: "원본" }).getAttribute("aria-selected")).toBe(
      "false",
    );
    await userEvent.click(screen.getByRole("tab", { name: "원본" }));
    await expect(args.onSelect).toHaveBeenLastCalledWith("original");
    screen.getByRole("tab", { name: "파싱 결과" }).focus();
    await userEvent.keyboard("{ArrowRight}");
    await expect(args.onSelect).toHaveBeenCalledTimes(2);
    await expect(args.onSelect).toHaveBeenLastCalledWith("original");
  },
};

export const SecondSelected: Story = {
  args: { tabs: TWO, current: "original" },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("tab", { name: "원본" }).getAttribute("aria-selected"),
    ).toBe("true");
  },
};
