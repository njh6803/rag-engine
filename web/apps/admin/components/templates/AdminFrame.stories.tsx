// 화면의 틀 견본(보드 cmp-nav, cmp-topbar, dash-error). 넓은 폭은 옆 탐색(256px)과 본문, 좁은 폭은 위 막대 두 줄이다. 옆 탐색과
// 위 막대는 따로 그린 두 벌이 아니라 배치만 바뀌는 요소 하나라, 같은 스토리를 두 폭으로 찍는다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { AccountMenu } from "../organisms/AccountMenu";
import { AdminNav } from "../organisms/AdminNav";
import { AdminFrame } from "./AdminFrame";

const account = (
  <AccountMenu
    name="kim.dev"
    tier="system_admin"
    pending={false}
    failed={false}
    onLogOut={fn(() => Promise.resolve())}
  />
);

const meta = {
  title: "templates/AdminFrame",
  component: AdminFrame,
  parameters: { layout: "fullscreen" },
  args: { nav: <AdminNav current="dashboard" />, account },
} satisfies Meta<typeof AdminFrame>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 로그인한 계정을 읽은 뒤의 틀. */
export const Default: Story = {
  args: {
    children: (
      <>
        <ScreenHeader title="대시보드" />
        <p className="text-body text-text-muted">이 화면은 아직 비어 있습니다.</p>
      </>
    ),
  },
  play: async ({ canvasElement }) => {
    const screen = within(canvasElement);
    const nav = screen.getByRole("navigation", { name: "관리자 페이지" });
    await expect(
      within(nav).getByRole("link", { name: "대시보드" }).getAttribute("aria-current"),
    ).toBe("page");
    await expect(screen.getByRole("heading", { level: 1, name: "대시보드" })).toBeTruthy();
  },
};

/** 시스템 관리자의 틀에 백업 경고가 있을 때(보드 cmp-nav, cmp-topbar). 옆 탐색과 위 막대 모두 백업 항목에 경고 세모가 붙는다. */
export const WithBackupWarning: Story = {
  args: {
    nav: <AdminNav current="dashboard" showAccounts showBackups backupWarning />,
    children: (
      <>
        <ScreenHeader title="대시보드" />
        <p className="text-body text-text-muted">이 화면은 아직 비어 있습니다.</p>
      </>
    ),
  },
  play: async ({ canvasElement }) => {
    const nav = within(canvasElement).getByRole("navigation", { name: "관리자 페이지" });
    await expect(within(nav).getByRole("link", { name: "백업, 확인 필요" })).toBeTruthy();
    await expect(within(nav).getByRole("link", { name: "계정" })).toBeTruthy();
  },
};

/** 계정을 읽는 동안. 틀만 서고 본문과 계정 자리는 비어 있다. */
export const Loading: Story = {
  args: { account: undefined, children: undefined },
};

/** 값을 새로 읽지 못했을 때. 마지막으로 읽은 값은 그대로 두고 위에 알림을 보인다. */
export const ReadFailed: Story = {
  args: {
    children: (
      <>
        <ReadFailureAlert
          since={new Date(2026, 11, 2, 19, 39)}
          readAt={new Date(2026, 11, 2, 19, 38)}
          error={new TypeError("fetch failed")}
        />
        <ScreenHeader title="대시보드" />
        <p className="text-body text-text-muted">이 화면은 아직 비어 있습니다.</p>
      </>
    ),
  },
  play: async ({ canvasElement }) => {
    const alert = within(canvasElement).getByRole("status");
    await expect(alert.textContent).toContain("값을 새로 읽지 못했습니다");
    await expect(alert.textContent).toContain("19:39부터 서버에 닿지 않습니다.");
    await expect(alert.textContent).toContain("아래는 19:38에 읽은 값입니다.");
  },
};
