// 운영자 계정 목록 견본(보드 fx-accounts, fx-accounts-m). 처음 모양, 비활성 계정도 보는 모양, 줄 끝 메뉴를 연 모양, 읽는 중,
// 읽지 못한 모양, 계정이 없는 모양이다. 잠김은 시각이 먼 미래(2099년)라 언제 열어도 잠겨 있다. 시각 글자는 시간대에 따라
// 달라 play 가 글자를 단언하지 않는다. 사진은 Asia/Seoul 로 찍힌다. 메뉴의 규칙과 창을 지나는 행동은 화면 시험
// (`pages/AccountsPage.test`)이 본다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import type { AccountRow } from "../../api/accounts";
import { RequestFailure } from "../../api/failure";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { AccountList } from "./AccountList";

/** 보드 fx-accounts 의 계정. 시각은 보드의 Asia/Seoul 글자가 나오는 UTC 값이다. */
const ACCOUNTS: readonly AccountRow[] = [
  {
    name: "ops-lead",
    tier: "system_admin",
    state: "active",
    locked_until: null,
    created_at: "2026-11-02T01:00:00Z",
  },
  {
    name: "kim.dev",
    tier: "admin",
    state: "active",
    locked_until: null,
    created_at: "2026-11-03T00:12:00Z",
  },
  {
    name: "park.sre",
    tier: "admin",
    state: "active",
    locked_until: "2099-01-01T06:42:00Z",
    created_at: "2026-11-05T05:30:00Z",
  },
  {
    name: "lee.qa",
    tier: "admin",
    state: "password_unset",
    locked_until: null,
    created_at: "2026-11-26T06:18:00Z",
  },
  {
    name: "choi.ml",
    tier: "admin",
    state: "disabled",
    locked_until: null,
    created_at: "2026-11-10T02:05:00Z",
  },
];

const meta = {
  title: "organisms/AccountList",
  component: AccountList,
  args: {
    accounts: ACCOUNTS,
    reading: false,
    now: new Date("2026-11-27T00:00:00Z"),
    onRefresh: fn(),
    currentName: "ops-lead",
    tokenMinutes: 5,
    addressOf: (token: string) => `https://rag.example.com:8443/set-password#${token}`,
    actions: {
      create: fn(() => Promise.resolve({ kind: "taken" as const })),
      issueLink: fn(() =>
        Promise.resolve({
          name: "lee.qa",
          token: "7Hq2xK9mTz",
          expiresAt: "2026-11-27T06:18:00Z",
        }),
      ),
      enable: fn(async () => {}),
      disable: fn(async () => {}),
      unlock: fn(async () => {}),
    },
  },
} satisfies Meta<typeof AccountList>;

export default meta;
type Story = StoryObj<typeof meta>;

/**
 * 기본 목록. 비활성 계정(choi.ml)은 숨었고 로그인한 계정의 줄에 "지금 계정"이 붙는다. 열 머리는 `<th scope="col">` 이다.
 * 잠긴 계정에는 잠김 배지와 풀리는 시각이 선다.
 */
export const List: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    // 계정 수는 제목 옆에 서지만 제목의 이름에는 들지 않는다.
    await expect(canvas.getByRole("heading", { level: 1, name: "운영자 계정" })).toBeVisible();
    await expect(canvas.getByText("5", { selector: "span" })).toBeVisible();
    const table = canvas.getByRole("table", { name: "운영자 계정" });
    await expect(
      within(table)
        .getAllByRole("columnheader")
        .map((head) => head.textContent),
    ).toEqual(["계정 이름", "단계", "상태", "만든 시각", "동작"]);
    await expect(within(table).getByText("지금 계정")).toBeVisible();
    await expect(within(table).queryByText("choi.ml")).toBeNull();
    await expect(within(table).getByText("잠김")).toBeVisible();
    await expect(within(table).getByText(/^\d\d:\d\d까지$/)).toBeVisible();
    await expect(within(table).getByText("비밀번호 미설정")).toBeVisible();
    await expect(canvas.getByRole("button", { name: "계정 만들기" })).toBeVisible();
    await expect(canvas.getByRole("button", { name: "새로 고침" })).toBeVisible();
    await expect(canvas.getByRole("switch", { name: "비활성 계정도 보기" })).not.toBeChecked();
    // 시스템 관리자의 줄에는 메뉴 단추가 없고, 다른 계정마다 하나씩 있다.
    await expect(within(table).queryByRole("button", { name: "ops-lead의 동작" })).toBeNull();
    await expect(within(table).getAllByRole("button", { name: /의 동작$/ })).toHaveLength(3);
  },
};

/** "비활성 계정도 보기"를 켠 모양. 비활성 계정이 흐린 배지와 함께 보인다. */
export const WithInactive: Story = {
  args: { preview: { showInactive: true } },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const table = canvas.getByRole("table", { name: "운영자 계정" });
    await expect(canvas.getByRole("switch", { name: "비활성 계정도 보기" })).toBeChecked();
    await expect(within(table).getByText("choi.ml")).toBeVisible();
    await expect(within(table).getByText("비활성")).toBeVisible();
  },
};

/** 잠긴 계정의 줄 끝 메뉴가 열린 모양(보드 fx-accounts). 링크 만들기, 잠금 풀기, 가름선 아래 비활성으로 바꾸기다. */
export const MenuOpen: Story = {
  args: { preview: { openMenuOf: "park.sre" } },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const menu = canvas.getByRole("menu", { name: "park.sre의 동작" });
    await expect(menu).toBeVisible();
    await expect(
      within(menu)
        .getAllByRole("menuitem")
        .map((item) => item.textContent),
    ).toEqual(["비밀번호 링크 만들기", "잠금 풀기", "비활성으로 바꾸기"]);
    await expect(getComputedStyle(menu).boxShadow).not.toBe("none");
  },
};

/** 첫 읽기가 가는 중. 목록 자리에 읽는 중 표시만 서고 머리와 단추는 이미 있다. */
export const Reading: Story = {
  args: { accounts: null, reading: true },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("progressbar", { name: "계정을 읽는 중" })).toBeVisible();
    await expect(canvas.queryByRole("table")).toBeNull();
  },
};

/** 계정 목록을 읽지 못했다. 보인 목록이 없어 알림만 선다. 다시 읽기와 계정 만들기는 남는다. */
export const ReadFailed: Story = {
  args: {
    accounts: null,
    reading: false,
    notice: (
      <ReadFailureAlert
        since={new Date("2026-11-27T00:00:00Z")}
        readAt={null}
        error={new RequestFailure(null, null)}
      />
    ),
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    // 읽지 못한 알림은 경고라 화면 읽기 프로그램이 읽던 글을 끊지 않는 `status` 로 선다.
    await expect(canvas.getByRole("status")).toHaveTextContent("값을 새로 읽지 못했습니다");
    await expect(canvas.queryByRole("table")).toBeNull();
    await expect(canvas.getByRole("button", { name: "계정 만들기" })).toBeVisible();
  },
};

/** 비활성만 있고 스위치가 꺼져 보일 계정이 없다. */
export const NothingToShow: Story = {
  args: {
    accounts: [
      {
        name: "choi.ml",
        tier: "admin",
        state: "disabled",
        locked_until: null,
        created_at: "2026-11-10T02:05:00Z",
      },
    ],
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("보일 계정이 없습니다.")).toBeVisible();
    await expect(canvas.queryByRole("table")).toBeNull();
  },
};
