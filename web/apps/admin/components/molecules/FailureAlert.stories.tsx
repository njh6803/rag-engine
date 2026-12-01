// 실패 알림 견본. 까닭을 사람의 말로 적고, 서버가 준 요청 식별자가 있으면 고정폭으로 함께 보인다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, within } from "storybook/test";
import { FailureAlert } from "./FailureAlert";

const meta = {
  title: "molecules/FailureAlert",
  component: FailureAlert,
  args: {
    title: "로그인한 계정을 읽지 못했습니다",
    message: "서버에 닿지 못했습니다. 잠시 뒤에 다시 하세요.",
    requestId: null,
  },
} satisfies Meta<typeof FailureAlert>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Unreachable: Story = {
  play: async ({ canvasElement }) => {
    const alert = within(canvasElement).getByRole("alert");
    await expect(alert.textContent).not.toContain("요청 식별자");
  },
};

export const WithRequestId: Story = {
  args: {
    message: "서버에 문제가 생겼습니다. 잠시 뒤에 다시 하세요.",
    requestId: "0190f2c1-aaaa-7000-8000-00000000007a",
  },
  play: async ({ canvasElement }) => {
    const alert = within(canvasElement).getByRole("alert");
    await expect(alert.textContent).toContain("0190f2c1-aaaa-7000-8000-00000000007a");
  },
};
