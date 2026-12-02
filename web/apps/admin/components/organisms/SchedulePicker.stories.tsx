// 일정 고르기 견본(보드 cmp-schedule). 틀 다섯(매일, 매주, 정해 둔 간격마다, 직접 쓰기, 일정 없음)과 서버가 표현식을 거절한 모양,
// 막힌 모양이다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { draftOf } from "../../format/schedule";
import { SchedulePicker } from "./SchedulePicker";

const meta = {
  title: "organisms/SchedulePicker",
  component: SchedulePicker,
  parameters: { layout: "padded" },
  args: {
    draft: { ...draftOf(null), kind: "daily" },
    onChange: fn(),
    error: null,
    disabled: false,
  },
} satisfies Meta<typeof SchedulePicker>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 매일 02:00. 그려 둔 보드가 처음 보이는 틀이다. */
export const Daily: Story = {
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("radio", { name: "매일" })).toHaveProperty(
      "checked",
      true,
    );
  },
};

/** 매주 월요일 03:00. */
export const Weekly: Story = {
  args: { draft: { ...draftOf(null), kind: "weekly" } },
};

/** 6시간마다. */
export const Interval: Story = {
  args: { draft: { ...draftOf(null), kind: "interval" } },
};

/** 표현식을 직접 쓴다. */
export const Cron: Story = {
  args: { draft: { ...draftOf(null), kind: "cron", cron: "*/30 8-18 * * 1-5" } },
};

/** 서버가 직접 쓴 표현식을 거절했다. 말은 표현식 칸 아래에 선다. */
export const CronRejected: Story = {
  args: {
    draft: { ...draftOf(null), kind: "cron", cron: "99 * * * *" },
    error: "일정 표현식이 맞지 않습니다. 분, 시, 일, 월, 요일 다섯 칸을 띄어 쓰세요.",
  },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement)
        .getByRole("textbox", { name: "cron 표현식" })
        .getAttribute("aria-invalid"),
    ).toBe("true");
  },
};

/** 일정이 없다. 사람이 지금 동기화를 누를 때만 읽어 온다. */
export const None: Story = {
  args: { draft: draftOf(null) },
};

/** 요청이 가는 동안 막힌다. */
export const Disabled: Story = {
  args: { disabled: true },
};
