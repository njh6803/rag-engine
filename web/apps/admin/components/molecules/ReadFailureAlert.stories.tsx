// 값을 새로 읽지 못했을 때의 알림 견본(보드 dash-error). 서버에 닿지 못한 모양과 서버가 오류를 낸 모양, 읽어 둔 값이 없는 모양이다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, within } from "storybook/test";
import { RequestFailure } from "../../api/failure";
import { ReadFailureAlert } from "./ReadFailureAlert";

const meta = {
  title: "molecules/ReadFailureAlert",
  component: ReadFailureAlert,
  args: {
    since: new Date(2026, 11, 2, 19, 39),
    readAt: new Date(2026, 11, 2, 19, 38),
    error: new RequestFailure(null, null),
  },
} satisfies Meta<typeof ReadFailureAlert>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 서버에 닿지 못했다. 서버가 돌고 있는지 확인하라고 권한다. */
export const Unreachable: Story = {
  play: async ({ canvasElement }) => {
    const alert = within(canvasElement).getByRole("status");
    await expect(alert.textContent).toContain("서버가 돌고 있는지 확인하세요.");
  },
};

/** 서버가 오류를 냈다. 코드의 말과 요청 식별자를 보인다. */
export const ServerError: Story = {
  args: {
    error: new RequestFailure(500, {
      type: "about:blank",
      title: "서버 오류",
      status: 500,
      code: "internal_error",
      request_id: "0190f2c1-aaaa-7000-8000-00000000007a",
    }),
  },
  play: async ({ canvasElement }) => {
    const alert = within(canvasElement).getByRole("status");
    await expect(alert.textContent).toContain("서버에 문제가 생겼습니다. 잠시 뒤에 다시 하세요.");
    await expect(alert.textContent).toContain("0190f2c1-aaaa-7000-8000-00000000007a");
  },
};

/** 읽어 둔 값이 없다. "아래는 … 읽은 값입니다"를 빼고 알린다. */
export const NothingRead: Story = {
  args: { readAt: null },
  play: async ({ canvasElement }) => {
    const alert = within(canvasElement).getByRole("status");
    await expect(alert.textContent).not.toContain("읽은 값입니다");
  },
};
