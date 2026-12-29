// 지식베이스 목록 화면의 견본(보드 kb-list). 틀(AdminFrame) 안에서 그린다. 기본 목록(기본 지식베이스, 재색인이 필요한 줄, 재색인이
// 도는 줄, 든 그룹이 없는 줄), 줄의 ⋯ 메뉴를 연 모습 둘(마지막 줄, 기본 지식베이스), 화면의 상태 셋(읽는 중, 빈 목록, 읽지
// 못함)이다. 좁은 폭의 사진은 사진 비교가 폭 320 으로도 찍는다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { RequestFailure } from "../../api/failure";
import { aKnowledgeBaseGroup } from "../../testing/knowledgeBases";
import { aKnowledgeBase } from "../../testing/dashboard";
import { expectEveryRowMenuShown } from "../../testing/rowMenus";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import { KnowledgeBasesView } from "./KnowledgeBasesView";

const account = (
  <AccountMenu
    name="ops-lead"
    tier="system_admin"
    pending={false}
    failed={false}
    onLogOut={fn(() => Promise.resolve())}
  />
);

const SCENE = [
  aKnowledgeBase({
    name: "default",
    groups: [aKnowledgeBaseGroup("기본", { is_default: true, document_count: 1284 })],
  }),
  aKnowledgeBase({
    name: "설비 지식베이스",
    description: "설비 매뉴얼과 점검 기록",
    document_count: 312,
    chunk_count: 4710,
    groups: [aKnowledgeBaseGroup("설비 매뉴얼"), aKnowledgeBaseGroup("점검 기록")],
    reindex_needed: true,
    reindex_reasons: ["chunking_settings_changed"],
  }),
  aKnowledgeBase({
    name: "전사 지식베이스",
    document_count: 614,
    chunk_count: 9876,
    groups: [
      aKnowledgeBaseGroup("인사 규정"),
      aKnowledgeBaseGroup("보안 지침"),
      aKnowledgeBaseGroup("복지"),
    ],
    building: {
      index_version_id: "0190f2c1-0000-7000-8000-0000000000d4",
      number: 4,
      total: 614,
      pending: 400,
      indexed: 214,
      failed: 0,
    },
  }),
  aKnowledgeBase({
    name: "보관 지식베이스",
    document_count: 0,
    chunk_count: 0,
    current_index_version: null,
    reindex_needed: true,
    reindex_reasons: ["no_current_version"],
  }),
];

const meta = {
  title: "organisms/KnowledgeBasesView",
  component: KnowledgeBasesView,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story) => (
      <AdminFrame nav={<AdminNav current="knowledgeBases" />} account={account}>
        <ScreenHeader
          title="지식베이스"
          description="지식베이스마다 넣은 그룹의 문서로 색인을 만듭니다. 검색은 지식베이스 하나를 골라 찾습니다."
        />
        <Story />
      </AdminFrame>
    ),
  ],
  args: { knowledgeBases: SCENE, reading: false, onDelete: fn() },
} satisfies Meta<typeof KnowledgeBasesView>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 기본 목록. 이름은 그 지식베이스 화면으로 가는 링크이고, 재색인이 필요하거나 도는 줄은 이름 아래에 그 사실을 적는다. */
export const Default: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("table", { name: "지식베이스" })).toBeTruthy();
    await expect(canvas.getByRole("link", { name: "설비 지식베이스" })).toBeTruthy();
    await expect(canvas.getByText("설비 매뉴얼, 점검 기록")).toBeTruthy();
    await expect(canvas.getByText("인사 규정, 보안 지침 외 1")).toBeTruthy();
    await expect(canvas.getByText("든 그룹이 없습니다")).toBeTruthy();
  },
};

/** 마지막 줄의 메뉴를 연 채다. */
export const RowMenu: Story = {
  args: { openMenuOf: "보관 지식베이스" },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("menuitem", { name: "수정" })).toBeTruthy();
    await expect(canvas.getByRole("menuitem", { name: "삭제" }).hasAttribute("disabled")).toBe(
      false,
    );
  },
};

/** 기본 지식베이스의 메뉴. 삭제는 눌리지 않고 그 아래에 까닭이 선다. */
export const DefaultRowMenu: Story = {
  args: { openMenuOf: "default" },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("menuitem", { name: "삭제" }).hasAttribute("disabled")).toBe(
      true,
    );
    await expect(canvas.getByText("기본 지식베이스는 삭제할 수 없습니다")).toBeTruthy();
  },
};

/** 줄마다 메뉴를 연다. 어느 줄에서나 항목이 모두 보이고 표는 밀리지 않는다. */
export const EveryRowMenu: Story = {
  tags: ["judgment"],
  play: async ({ canvasElement }) => {
    await expectEveryRowMenuShown(canvasElement, "지식베이스 표", 4);
  },
};

/** 지식베이스가 하나뿐인 표에서 메뉴를 연다. 표가 메뉴보다 낮아도 잘리지 않는다. */
export const SingleRowMenu: Story = {
  tags: ["judgment"],
  args: { knowledgeBases: SCENE.slice(0, 1) },
  play: async ({ canvasElement }) => {
    await expectEveryRowMenuShown(canvasElement, "지식베이스 표", 1);
  },
};

/** 아직 읽는 중이다. */
export const Loading: Story = {
  args: { knowledgeBases: null, reading: true },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("progressbar", { name: "지식베이스를 읽는 중" }),
    ).toBeTruthy();
  },
};

/** 지식베이스가 하나도 없다. */
export const Empty: Story = {
  args: { knowledgeBases: [] },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText("지식베이스가 없습니다. 지식베이스를 생성하세요."),
    ).toBeTruthy();
  },
};

/** 한 번도 읽지 못한 채 서버에 닿지 못했다. 알림만 선다. */
export const ReadFailed: Story = {
  args: { knowledgeBases: null, reading: false },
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
