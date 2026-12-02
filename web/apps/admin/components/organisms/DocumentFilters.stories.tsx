// 문서 목록의 거르기 견본(보드 doc-list). 찾는 칸, 원천, 상태, 지운 문서도 보기 스위치다. 좁은 폭에서는 칸이 줄을 바꿔 선다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, userEvent, within } from "storybook/test";
import { DocumentFilters } from "./DocumentFilters";

const meta = {
  title: "organisms/DocumentFilters",
  component: DocumentFilters,
  decorators: [
    (Story) => (
      <div className="p-4">
        <Story />
      </div>
    ),
  ],
  args: {
    search: "",
    onSearch: fn(),
    sources: ["nas-manuals", "nas-handbook", "nas-policies", "groupware-push", "upload"],
    source: null,
    onSource: fn(),
    status: null,
    onStatus: fn(),
    includeDeleted: false,
    onIncludeDeleted: fn(),
  },
} satisfies Meta<typeof DocumentFilters>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    await expect(screen.getByLabelText("제목이나 키")).toBeTruthy();
    await expect(
      within(screen.getByLabelText("상태"))
        .getAllByRole("option")
        .map((option) => option.textContent),
    ).toEqual(["모든 상태", "대기", "수집 중", "성공", "건너뜀", "실패"]);
    await expect(screen.getByRole("switch", { name: "지운 문서도 보기" })).toBeTruthy();
  },
};

export const Filtered: Story = {
  args: { search: "점검", source: "upload", status: "failed", includeDeleted: true },
};

/** 고르면 고른 값을 알린다. 모든 상태를 고르면 null 이다. */
export const Chosen: Story = {
  play: async ({ canvasElement, args }) => {
    const screen = within(canvasElement);
    await userEvent.selectOptions(screen.getByLabelText("상태"), "failed");
    await expect(args.onStatus).toHaveBeenCalledWith("failed");
    await userEvent.selectOptions(screen.getByLabelText("원천"), "upload");
    await expect(args.onSource).toHaveBeenCalledWith("upload");
    await userEvent.click(screen.getByRole("switch", { name: "지운 문서도 보기" }));
    await expect(args.onIncludeDeleted).toHaveBeenCalledWith(true);
  },
};
