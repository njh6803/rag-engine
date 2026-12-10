// 탐색 항목 견본(보드 cmp-nav). 지금 화면의 항목과 다른 항목이다. 아이콘은 넓은 폭에서만 보인다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, within } from "storybook/test";
import { AdminNav } from "../organisms/AdminNav";

const meta = {
  title: "molecules/NavItem",
  component: AdminNav,
  decorators: [
    (Story) => (
      <nav aria-label="관리자 페이지" className="flex w-nav flex-col gap-1 p-3">
        <Story />
      </nav>
    ),
  ],
} satisfies Meta<typeof AdminNav>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 지금 보는 화면의 항목. 반투명 칠과 `aria-current` 가 있다. */
export const Current: Story = {
  args: { current: "dashboard" },
  play: async ({ canvasElement }) => {
    const link = within(canvasElement).getByRole("link", { name: "대시보드" });
    await expect(link.getAttribute("aria-current")).toBe("page");
  },
};

/** 다른 화면의 항목. */
export const Other: Story = {
  args: { current: null },
  play: async ({ canvasElement }) => {
    const link = within(canvasElement).getByRole("link", { name: "대시보드" });
    await expect(link.getAttribute("aria-current")).toBeNull();
  },
};

/** 시스템 관리자의 탐색. 백업 항목이 토큰과 계정 사이에 서고, 경고가 없으면 이름이 "백업"이다. */
export const WithBackups: Story = {
  args: { current: null, showAccounts: true, showBackups: true },
  play: async ({ canvasElement }) => {
    const nav = within(canvasElement);
    const names = nav.getAllByRole("link").map((link) => link.textContent);
    await expect(names.indexOf("백업")).toBe(names.indexOf("토큰") + 1);
    await expect(names.indexOf("계정")).toBe(names.indexOf("백업") + 1);
    await expect(nav.getByRole("link", { name: "백업" })).toBeVisible();
  },
};

/** 백업 경고가 있을 때. 백업 항목 옆에 경고 세모가 붙고 화면 읽기 프로그램에는 "백업, 확인 필요"로 읽힌다. */
export const BackupsWarning: Story = {
  args: { current: null, showAccounts: true, showBackups: true, backupWarning: true },
  play: async ({ canvasElement }) => {
    const link = within(canvasElement).getByRole("link", { name: "백업, 확인 필요" });
    await expect(link).toBeVisible();
    await expect(link.getAttribute("href")).toBe("/backups");
  },
};

/** 백업 화면을 보는 중이고 경고도 있다. 반투명 칠과 세모가 함께 선다. */
export const BackupsCurrentWithWarning: Story = {
  args: { current: "backups", showAccounts: true, showBackups: true, backupWarning: true },
  play: async ({ canvasElement }) => {
    const link = within(canvasElement).getByRole("link", { name: "백업, 확인 필요" });
    await expect(link.getAttribute("aria-current")).toBe("page");
  },
};
