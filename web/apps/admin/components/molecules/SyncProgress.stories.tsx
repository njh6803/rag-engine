// 동기화의 진행 막대 견본(admin 명세 "동기화의 진행"). 처리한 수 나누기 목록의 수, 목록을 받는 중, 파일이 하나도 없는 다 찬 막대다.
// 처리한 수가 없는 옛 기록에는 막대를 그리지 않으므로 견본이 없다(단위 시험이 본다).
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, within } from "storybook/test";
import { aRecord } from "../../testing/sources";
import { SyncProgress } from "./SyncProgress";

const running = { status: "running", finished_at: null } as const;

const meta = {
  title: "molecules/SyncProgress",
  component: SyncProgress,
  decorators: [
    (Story) => (
      <div className="max-w-panel p-4">
        <Story />
      </div>
    ),
  ],
  args: { record: aRecord({ ...running, listed: 152, processed: 96 }) },
} satisfies Meta<typeof SyncProgress>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 목록 152개 가운데 96개를 처리했다. */
export const Bar: Story = {
  play: async ({ canvasElement }) => {
    const bar = within(canvasElement).getByRole("progressbar");
    await expect(bar.getAttribute("aria-valuenow")).toBe("96");
    await expect(bar.getAttribute("aria-valuemax")).toBe("152");
  },
};

/** 목록을 아직 받지 못했다. 막대 대신 도는 표시다. */
export const Listing: Story = {
  args: { record: aRecord({ ...running, listed: null, processed: null }) },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("목록을 받는 중")).toBeTruthy();
  },
};

/** 읽을 파일이 하나도 없다. 0 으로 나누지 않고 다 찬 막대다. */
export const EmptyFolder: Story = {
  args: { record: aRecord({ ...running, listed: 0, processed: 0 }) },
  play: async ({ canvasElement }) => {
    const bar = within(canvasElement).getByRole("progressbar");
    await expect(bar.getAttribute("aria-valuenow")).toBe(bar.getAttribute("aria-valuemax"));
  },
};
