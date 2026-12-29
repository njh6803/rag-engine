// 토큰 화면의 견본(보드 fx-tokens, fx-tokens-m). 틀(AdminFrame) 안에서 그린다. 기본 목록(마지막 줄의 메뉴를 연 채), 만료된 토큰이
// 든 목록, 토큰이 하나뿐인 목록(메뉴가 표에 잘리지 않는지), 화면의 상태 셋(읽는 중, 빈 목록, 읽지 못함)이다. 좁은 폭의 보드(fx-tokens-m)는 사진 비교가 폭 320 으로도 찍어 갈음한다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { RequestFailure } from "../../api/failure";
import { expectEveryRowMenuShown, expectMenuShown } from "../../testing/rowMenus";
import { aDeletedScope, aScope, aToken } from "../../testing/tokens";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import { TokensView } from "./TokensView";

const account = (
  <AccountMenu
    name="ops-lead"
    tier="system_admin"
    pending={false}
    failed={false}
    onLogOut={fn(() => Promise.resolve())}
  />
);

const NOW = new Date(2026, 11, 2, 12, 0, 0);

const SCENE = [
  aToken({
    name: "claude-desktop-team",
    created_at: new Date(2026, 10, 6, 13, 20).toISOString(),
  }),
  aToken({
    name: "groupware-push",
    role: "admin",
    expires_at: new Date(2027, 4, 31, 0, 0).toISOString(),
    created_at: new Date(2026, 10, 4, 16, 5).toISOString(),
  }),
  aToken({
    name: "support-bot",
    knowledge_bases: [aScope("default")],
    expires_at: new Date(2026, 11, 31, 0, 0).toISOString(),
    created_at: new Date(2026, 10, 12, 9, 30).toISOString(),
  }),
  aToken({
    name: "ops-script",
    role: "admin",
    created_at: new Date(2026, 10, 2, 10, 20).toISOString(),
  }),
];

const meta = {
  title: "organisms/TokensView",
  component: TokensView,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story, { args }) => (
      <AdminFrame nav={<AdminNav current="tokens" />} account={account}>
        <ScreenHeader
          title="토큰"
          {...(args.tokens === null ? {} : { count: String(args.tokens.length) })}
          description="프로그램(MCP 클라이언트, 문서를 보내는 시스템, 스크립트)이 이 서버를 부를 때 내는 인증 토큰입니다. 사람은 운영자 계정으로 로그인합니다."
        />
        <Story />
      </AdminFrame>
    ),
  ],
  args: { tokens: SCENE, reading: false, now: NOW, onRevoke: fn() },
} satisfies Meta<typeof TokensView>;

export default meta;
type Story = StoryObj<typeof meta>;

/**
 * 기본 목록. 보드대로 마지막 줄의 메뉴를 연 채다. 보드는 이 메뉴를 단추 위로 열어 그렸지만, 화면 아래에 자리가 있으면 단추
 * 아래에 연다.
 */
export const Default: Story = {
  args: { openMenuOf: "ops-script" },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("table", { name: "토큰" })).toBeTruthy();
    await expect(canvas.getByRole("menuitem", { name: "회수" })).toBeTruthy();
    await expect(canvas.queryByText("만료됨")).toBeNull();
  },
};

/** 만료된 토큰은 목록에 남고 "만료됨" 표지가 붙는다. */
export const WithExpired: Story = {
  args: {
    tokens: [
      ...SCENE.slice(0, 2),
      aToken({
        name: "support-bot",
        knowledge_bases: [aScope("default")],
        expires_at: new Date(2026, 10, 30, 0, 0).toISOString(),
        created_at: new Date(2026, 10, 12, 9, 30).toISOString(),
      }),
    ],
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getAllByText("만료됨")).toHaveLength(1);
  },
};

/**
 * 지운 지식베이스가 범위에 남은 토큰(보드 tok-list). 지운 것만 가리키면 "삭제된 지식베이스"와 UUID 앞부분이 서고, 살아 있는 것과
 * 섞이면 "삭제된 지식베이스 1개" 가 서며, 지운 것만 가리키는 토큰이 있으면 표 아래에 회수하고 새로 발급하라는 안내가 선다.
 */
export const WithDeletedKnowledgeBases: Story = {
  args: {
    tokens: [
      ...SCENE.slice(0, 3),
      aToken({
        name: "old-sales-bot",
        knowledge_bases: [aDeletedScope("0193c4a3-5b24-7000-8000-000000000001")],
        created_at: new Date(2026, 9, 20, 15, 10).toISOString(),
      }),
      aToken({
        name: "dev-assistant",
        knowledge_bases: [aScope("dev"), aDeletedScope("0193c4a3-5b24-7000-8000-000000000002")],
        expires_at: new Date(2027, 2, 31, 0, 0).toISOString(),
        created_at: new Date(2026, 10, 20, 11, 45).toISOString(),
      }),
    ],
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("0193c4a3-5b24…")).toBeTruthy();
    await expect(canvas.getByText("삭제된 지식베이스 1개")).toBeTruthy();
    await expect(
      canvas.getByText(
        "삭제된 지식베이스만 가리키는 토큰은 아무것도 찾지 못합니다. 회수하고 새로 발급하세요.",
      ),
    ).toBeTruthy();
  },
};

/** 토큰이 하나뿐이다(첫 발급 직후). 표가 메뉴보다 낮아도 메뉴가 표의 테두리에 잘리지 않는다. */
export const SingleToken: Story = {
  args: { tokens: SCENE.slice(0, 1), openMenuOf: "claude-desktop-team" },
  play: async ({ canvasElement }) => {
    await expectMenuShown(within(canvasElement).getByRole("menu"));
  },
};

/** 줄마다 메뉴를 연다. 어느 줄에서나 항목이 모두 보이고 표는 밀리지 않는다. */
export const EveryRowMenu: Story = {
  tags: ["judgment"],
  play: async ({ canvasElement }) => {
    await expectEveryRowMenuShown(canvasElement, "토큰 표", 4);
  },
};

/** 토큰이 하나뿐인 표에서 메뉴를 연다. 표가 메뉴보다 낮아도 잘리지 않는다. */
export const SingleRowMenu: Story = {
  tags: ["judgment"],
  args: { tokens: SCENE.slice(0, 1) },
  play: async ({ canvasElement }) => {
    await expectEveryRowMenuShown(canvasElement, "토큰 표", 1);
  },
};

/** 아직 읽는 중이다. */
export const Loading: Story = {
  args: { tokens: null, reading: true },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("progressbar", { name: "토큰을 읽는 중" }),
    ).toBeTruthy();
  },
};

/** 발급한 토큰이 하나도 없다. */
export const Empty: Story = {
  args: { tokens: [] },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("발급한 토큰이 없습니다.")).toBeTruthy();
  },
};

/** 한 번도 읽지 못한 채 서버에 닿지 못했다. 알림만 선다. */
export const ReadFailed: Story = {
  args: { tokens: null, reading: false },
  decorators: [
    (Story) => (
      <>
        <ReadFailureAlert
          since={new Date(2026, 11, 2, 11, 58)}
          readAt={null}
          error={new RequestFailure(null, null)}
        />
        <Story />
      </>
    ),
  ],
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("status").textContent).toContain(
      "서버에 닿지 않습니다",
    );
  },
};
