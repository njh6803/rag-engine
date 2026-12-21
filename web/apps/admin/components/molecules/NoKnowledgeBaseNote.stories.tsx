// 문서 목록 위의 "지식베이스 없음" 안내 줄 견본(그려 둔 보드 doc-list). 그룹이 어느 지식베이스에도 들어 있지 않아 문서들이 검색되지
// 않는다고 알리고 지식베이스 목록으로 가는 링크를 둔다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, within } from "storybook/test";
import { NoKnowledgeBaseNote } from "./NoKnowledgeBaseNote";

const meta = {
  title: "molecules/NoKnowledgeBaseNote",
  component: NoKnowledgeBaseNote,
  decorators: [
    (Story) => (
      <div className="p-4">
        <Story />
      </div>
    ),
  ],
  args: { group: "신규 사업" },
} satisfies Meta<typeof NoKnowledgeBaseNote>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    await expect(
      screen.getByText(
        "신규 사업 그룹은 어느 지식베이스에도 들어 있지 않아 이 문서들이 검색되지 않습니다.",
      ),
    ).toBeTruthy();
    await expect(
      screen.getByRole("link", { name: "그룹을 지식베이스에 넣기" }).getAttribute("href"),
    ).toBe("/knowledge-bases");
  },
};
