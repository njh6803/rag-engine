// 원천과 동기화 기록의 상태 배지 견본(보드 cmp-badge). 상태 스무 가지를 글자와 아이콘으로 함께 보인다(만료됨은 토큰 화면이, 백업 중은 백업 화면이, 문제와 확인 못 함은 시스템 화면의 점검 결과가 쓴다. 정상은 점검 결과 상자가 지금은 쓰지 않고(모두 정상이면 한 문장이다) 보드 cmp-badge의 모양을 견본으로만 둔다). 색만으로 상태를 가르지 않는다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, within } from "storybook/test";
import { StateBadge } from "./StateBadge";

const meta = {
  title: "molecules/StateBadge",
  component: StateBadge,
  args: { state: "succeeded" },
} satisfies Meta<typeof StateBadge>;

export default meta;
type Story = StoryObj<typeof meta>;

const TEXTS = [
  ["queued", "대기"],
  ["syncing", "동기화 중"],
  ["cancelling", "취소하는 중"],
  ["succeeded", "성공"],
  ["failed", "실패"],
  ["cancelled", "취소됨"],
  ["paused", "일시 중지"],
  ["deleted", "임시 삭제"],
  ["deleting", "지우는 중"],
  ["restoring", "복구하는 중"],
  ["not_started", "건너뜀"],
  ["expired", "만료됨"],
  ["backing_up", "백업 중"],
  ["eval_waiting", "대기 중"],
  ["evaluating", "평가 중"],
  ["eval_done", "끝남"],
  ["eval_not_started", "시작하지 않음"],
  ["ok", "정상"],
  ["problem", "문제"],
  ["unchecked", "확인 못 함"],
] as const;

/** 상태 스무 가지를 한 줄에 하나씩 늘어놓는다. */
export const All: Story = {
  render: () => (
    <div className="flex flex-col items-start gap-2 p-4">
      {TEXTS.map(([state]) => (
        <StateBadge key={state} state={state} />
      ))}
    </div>
  ),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    for (const [, text] of TEXTS) {
      await expect(canvas.getByText(text)).toBeTruthy();
    }
  },
};

/** 점검 결과의 표지는 상태의 글 대신 개수를 붙인 글을 보인다("문제 2"). 아이콘과 색은 상태의 것 그대로다. */
export const Counted: Story = {
  render: () => (
    <div className="flex flex-col items-start gap-2 p-4">
      <StateBadge state="problem" label="문제 2" />
      <StateBadge state="unchecked" label="확인 못 함 1" />
    </div>
  ),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("문제 2")).toBeTruthy();
    await expect(canvas.getByText("확인 못 함 1")).toBeTruthy();
  },
};
