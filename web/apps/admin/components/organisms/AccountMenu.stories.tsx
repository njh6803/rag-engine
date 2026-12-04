// 계정 자리와 그 메뉴 견본(보드 cmp-account, fx-account-menu). 닫힌 모양, 연 모양, 로그아웃이 가는 중, 로그아웃하지 못한 모양이다.
// 넓은 폭에서는 옆 탐색의 맨 아래에 서고 좁은 폭에서는 위 막대의 오른쪽에 선다. 그래서 틀(AdminFrame)에 넣어 그린다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, userEvent, within } from "storybook/test";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";

const meta = {
  title: "organisms/AccountMenu",
  component: AccountMenu,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story) => (
      <AdminFrame nav={<AdminNav current="dashboard" />} account={<Story />}>
        {null}
      </AdminFrame>
    ),
  ],
  args: {
    name: "kim.dev",
    tier: "system_admin",
    pending: false,
    failed: false,
    onLogOut: fn(() => Promise.resolve()),
  },
} satisfies Meta<typeof AccountMenu>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 닫힌 모양. 단추의 이름에 계정 이름과 단계가 든다. */
export const Closed: Story = {
  play: async ({ canvasElement }) => {
    const button = within(canvasElement).getByRole("button", {
      name: "계정 메뉴 열기, kim.dev 시스템 관리자",
    });
    await expect(button.getAttribute("aria-expanded")).toBe("false");
  },
};

/** 연 모양. 사진에 남기려고 처음부터 연다. */
export const Open: Story = {
  args: { initiallyOpen: true },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("menuitem", { name: "로그아웃" })).toBeTruthy();
    // 비밀번호 바꾸기는 내 비밀번호 화면으로 가는 링크이고 로그아웃 위에 선다(글은 보드 cmp-account 를 따른다).
    const items = within(canvasElement).getAllByRole("menuitem");
    await expect(items.map((item) => item.textContent)).toEqual(["비밀번호 바꾸기", "로그아웃"]);
    await expect(
      within(canvasElement).getByRole("menuitem", { name: "비밀번호 바꾸기" }),
    ).toHaveAttribute("href", "/password");
  },
};

/** 관리자 계정. */
export const Admin: Story = {
  args: { name: "park.ops", tier: "admin", initiallyOpen: true },
};

/** 로그아웃 요청이 가는 중. 메뉴를 닫을 수 없다. */
export const LoggingOut: Story = {
  args: { initiallyOpen: true, pending: true },
  play: async ({ canvasElement, args }) => {
    const item = within(canvasElement).getByRole("menuitem", { name: "로그아웃" });
    await expect(item.getAttribute("aria-busy")).toBe("true");
    await userEvent.click(item);
    await expect(args.onLogOut).not.toHaveBeenCalled();
  },
};

/** 쿠키를 지우는 응답을 받지 못해 로그아웃하지 못했다. */
export const LogOutFailed: Story = {
  args: { initiallyOpen: true, failed: true },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("alert").textContent).toBe(
      "로그아웃하지 못했습니다. 다시 누르세요.",
    );
  },
};

/** 눌러서 연 뒤 로그아웃을 부른다. */
export const LogOutPressed: Story = {
  play: async ({ canvasElement, args }) => {
    const screen = within(canvasElement);
    await userEvent.click(screen.getByRole("button", { name: /^계정 메뉴 열기/ }));
    await userEvent.click(await screen.findByRole("menuitem", { name: "로그아웃" }));
    await expect(args.onLogOut).toHaveBeenCalledTimes(1);
  },
};
