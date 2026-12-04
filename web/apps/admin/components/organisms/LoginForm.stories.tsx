// 로그인 화면의 입력 자리 견본(보드 fx-login). 보드의 상태마다 하나다. 두 폭(넓은 폭과 좁은 폭)은 스토리 시험과 사진 비교가
// 창 두 벌로 돈다. 입력 흐름(거절, 다시 시도, 이동)은 `pages/LoginPage.test.tsx` 가 본다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { RequestFailure } from "../../api/failure";
import { EntryFrame } from "../templates/EntryFrame";
import { LoginForm } from "./LoginForm";

const IDLE = { rejected: false, rejections: 0, failure: null, pending: false } as const;

const meta = {
  title: "organisms/LoginForm",
  component: LoginForm,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story) => (
      <EntryFrame>
        <Story />
      </EntryFrame>
    ),
  ],
  args: { notice: null, insecure: false, state: IDLE, onSubmit: fn(() => Promise.resolve()) },
} satisfies Meta<typeof LoginForm>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 처음 연 로그인 화면. */
export const Default: Story = {
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    await expect(screen.getByRole("heading", { level: 1, name: "로그인" })).toBeTruthy();
    await expect(screen.getByLabelText("계정 이름")).toBeTruthy();
    await expect(screen.getByLabelText("비밀번호")).toBeTruthy();
    await expect(screen.getByRole("button", { name: "로그인" })).toBeTruthy();
    await expect(screen.queryByRole("alert")).toBeNull();
  },
};

/** 이름이나 비밀번호가 맞지 않아 거절됐다. 이름 칸은 채워 두고 비밀번호 칸만 비운다. */
export const Rejected: Story = {
  args: { state: { ...IDLE, rejected: true, rejections: 1 } },
  play: async ({ canvasElement }) => {
    const alert = within(canvasElement).getByRole("alert");
    await expect(alert.textContent).toContain("로그인하지 못했습니다");
  },
};

/** 서버가 오류를 냈다. 거절과 달리 서버의 요청 식별자를 함께 보인다. */
export const ServerFailed: Story = {
  args: {
    state: {
      ...IDLE,
      failure: new RequestFailure(500, {
        type: "about:blank",
        title: "서버 오류",
        status: 500,
        code: "internal_error",
        request_id: "0190f2c1-aaaa-7000-8000-00000000007a",
      }),
    },
  },
};

/** 서버에 닿지 못했다. */
export const Unreachable: Story = {
  args: { state: { ...IDLE, failure: new RequestFailure(null, null) } },
};

/** 로그인 요청이 가는 중이다. 단추를 다시 누를 수 없다. */
export const Pending: Story = {
  args: { state: { ...IDLE, pending: true } },
};

/** 로그아웃한 뒤 온 화면. */
export const LoggedOut: Story = {
  args: { notice: "logged-out" },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("로그아웃했습니다")).toBeTruthy();
  },
};

/** 쉬는 시간이 지나거나 서버가 로그인을 끊어 쫓겨난 뒤 온 화면. */
export const Expired: Story = {
  args: { notice: "expired" },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("로그인이 끝났습니다")).toBeTruthy();
  },
};

/** 링크로 비밀번호를 정한 뒤 온 화면. */
export const PasswordSet: Story = {
  args: { notice: "password-set" },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("비밀번호를 정했습니다")).toBeTruthy();
  },
};

/** https 가 아닌 주소. 까닭을 알리고 로그인 단추를 막는다. */
export const Insecure: Story = {
  args: { insecure: true },
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    await expect(screen.getByText("이 주소에서는 로그인할 수 없습니다")).toBeTruthy();
    await expect(screen.getByRole("button", { name: "로그인" })).toHaveProperty("disabled", true);
  },
};
