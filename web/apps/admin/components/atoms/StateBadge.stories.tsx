// 상태 배지 견본(보드 cmp-badge). 열두 상태를 모두 한 줄에 놓는다. 글자와 아이콘 모양이 함께 상태를 알린다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, within } from "storybook/test";
import { BADGE_STATES, StateBadge } from "./StateBadge";

const meta = {
  title: "atoms/StateBadge",
  component: StateBadge,
  decorators: [
    (Story) => (
      <div className="p-4">
        <Story />
      </div>
    ),
  ],
  args: { state: "indexed" },
} satisfies Meta<typeof StateBadge>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Indexed: Story = {
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("성공")).toBeTruthy();
  },
};

/** 문서의 상태 일곱. 대기, 수집 중, 성공, 지식베이스 없음, 건너뜀, 실패, 임시 삭제다. */
export const DocumentStates: Story = {
  render: () => (
    <div className="flex flex-wrap items-center gap-3">
      <StateBadge state="pending" />
      <StateBadge state="running" />
      <StateBadge state="indexed" />
      <StateBadge state="no_knowledge_base" />
      <StateBadge state="skipped" />
      <StateBadge state="failed" />
      <StateBadge state="deleted" />
    </div>
  ),
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    for (const text of [
      "대기",
      "수집 중",
      "성공",
      "지식베이스 없음",
      "건너뜀",
      "실패",
      "임시 삭제",
    ]) {
      await expect(screen.getByText(text)).toBeTruthy();
    }
  },
};

/** 보드에 있는 열두 상태 모두. 같은 글자(성공)를 쓰는 상태가 여럿이라 글자 대신 개수를 본다. */
export const AllStates: Story = {
  render: () => (
    <div className="flex flex-wrap items-center gap-3">
      {BADGE_STATES.map((state) => (
        <StateBadge key={state} state={state} />
      ))}
    </div>
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getAllByText(/./u)).toHaveLength(BADGE_STATES.length);
  },
};
