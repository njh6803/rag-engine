// 그룹 목록 화면의 견본(보드 group-list). 틀(AdminFrame) 안에서 그린다. 기본 목록(마지막 줄의 메뉴를 연 채), 기본 그룹의 메뉴(삭제가
// 꺼지고 까닭이 선다), 그룹이 하나뿐인 목록, 화면의 상태 셋(읽는 중, 빈 목록, 읽지 못함)이다. 좁은 폭의 사진은 사진 비교가 폭 320 으로도
// 찍는다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { RequestFailure } from "../../api/failure";
import { aGroup, inKnowledgeBases } from "../../testing/groups";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import { GroupsView } from "./GroupsView";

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
  aGroup("기본", {
    is_default: true,
    description: "처음부터 있는 그룹",
    knowledge_bases: inKnowledgeBases("전사 지식베이스", "설비 지식베이스"),
    document_count: 1284,
    source_count: 3,
  }),
  aGroup("설비 매뉴얼", {
    description: "점검과 교체 문서",
    knowledge_bases: inKnowledgeBases("설비 지식베이스"),
    document_count: 312,
    source_count: 1,
  }),
  aGroup("인사 규정", {
    knowledge_bases: inKnowledgeBases("전사 지식베이스"),
    document_count: 48,
    source_count: 1,
  }),
  aGroup("보관 문서", { description: "아직 어느 지식베이스에도 넣지 않았다" }),
];

const meta = {
  title: "organisms/GroupsView",
  component: GroupsView,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story) => (
      <AdminFrame nav={<AdminNav current="groups" />} account={account}>
        <ScreenHeader
          title="그룹"
          description="문서가 속하는 묶음입니다. 원천과 올린 파일은 그룹 하나에 문서를 넣고, 그룹을 지식베이스에 넣으면 그 문서가 검색됩니다."
        />
        <Story />
      </AdminFrame>
    ),
  ],
  args: { groups: SCENE, reading: false, onEdit: fn(), onDelete: fn() },
} satisfies Meta<typeof GroupsView>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 기본 목록. 마지막 줄의 메뉴를 연 채다(마지막 줄이라 메뉴가 단추 위로 열린다). 지식베이스에 들지 않은 그룹은 점선 원과 흐린 글이다. */
export const Default: Story = {
  args: { openMenuOf: "보관 문서" },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("table", { name: "그룹" })).toBeTruthy();
    await expect(canvas.getByRole("menuitem", { name: "수정" })).toBeTruthy();
    await expect(canvas.getByText("어느 지식베이스에도 들어 있지 않습니다")).toBeTruthy();
    await expect(canvas.getByText("전사 지식베이스, 설비 지식베이스")).toBeTruthy();
  },
};

/** 기본 그룹의 메뉴. 삭제는 눌리지 않고 그 아래에 까닭이 선다. */
export const DefaultGroupMenu: Story = {
  args: { openMenuOf: "기본" },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("menuitem", { name: "삭제" }).hasAttribute("disabled")).toBe(
      true,
    );
    await expect(canvas.getByText("기본 그룹은 삭제할 수 없습니다")).toBeTruthy();
  },
};

/** 그룹이 기본 그룹 하나뿐이다. 그 한 줄이 마지막 줄이라 메뉴가 위로 열리는데 표 머리 위로 잘리지 않아야 한다. */
export const SingleGroup: Story = {
  args: { groups: SCENE.slice(0, 1), openMenuOf: "기본" },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("menuitem", { name: "수정" })).toBeTruthy();
  },
};

/** 아직 읽는 중이다. */
export const Loading: Story = {
  args: { groups: null, reading: true },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("progressbar", { name: "그룹을 읽는 중" }),
    ).toBeTruthy();
  },
};

/** 그룹이 하나도 없다. */
export const Empty: Story = {
  args: { groups: [] },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText("그룹이 없습니다. 그룹을 생성하세요."),
    ).toBeTruthy();
  },
};

/** 한 번도 읽지 못한 채 서버에 닿지 못했다. 알림만 선다. */
export const ReadFailed: Story = {
  args: { groups: null, reading: false },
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
