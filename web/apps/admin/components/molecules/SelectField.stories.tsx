// 고르기 칸 견본(보드 doc-list 의 원천·상태 칸). 위에 이름, 아래에 브라우저의 `<select>` 다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, userEvent, within } from "storybook/test";
import { SelectField } from "./SelectField";

const meta = {
  title: "molecules/SelectField",
  component: SelectField,
  decorators: [
    (Story) => (
      <div className="p-4">
        <Story />
      </div>
    ),
  ],
  args: {
    label: "상태",
    value: "",
    options: [
      { value: "", label: "모든 상태" },
      { value: "waiting", label: "대기" },
      { value: "ingesting", label: "수집 중" },
      { value: "indexed", label: "성공" },
    ],
    onChange: fn(),
  },
} satisfies Meta<typeof SelectField>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByLabelText("상태")).toBeTruthy();
  },
};

export const Chosen: Story = {
  args: { value: "indexed" },
};

/** 고르면 고른 항목의 값을 알린다. */
export const Changed: Story = {
  play: async ({ canvasElement, args }) => {
    await userEvent.selectOptions(within(canvasElement).getByLabelText("상태"), "waiting");
    await expect(args.onChange).toHaveBeenCalledWith("waiting");
  },
};
