// 지식베이스에 그룹을 넣는 창의 견본(보드 kb-add-group, 화면 22). 처음 모습, 이미 든 그룹이 "이미 들어 있음"으로 보이는 목록(목록을
// 연 채), 그룹을 고른 모습, 요청이 가는 중, 일부만 넣은 뒤의 실패 알림, 지식베이스가 삭제된 알림, 그룹 목록을 읽는 중과 읽지 못한
// 경우다. 창은 값을 props 로만 받으므로 견본은 값을 고정해 그린다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { KNOWLEDGE_BASE_DELETED } from "../../format/knowledgeBases";
import { GROUP_DELETED } from "../../format/groups";
import { aGroup } from "../../testing/groups";
import { aGroupId } from "../../testing/ids";
import { KnowledgeBaseAddGroupDialog } from "./KnowledgeBaseAddGroupDialog";

const GROUPS = [
  aGroup("기본", { is_default: true, document_count: 1284 }),
  aGroup("설비 매뉴얼", { document_count: 312 }),
  aGroup("점검 기록", { document_count: 48 }),
  aGroup("안전 규정", { document_count: 7 }),
];

const MEMBERS = [aGroupId("설비 매뉴얼"), aGroupId("점검 기록")];

const meta = {
  title: "organisms/KnowledgeBaseAddGroupDialog",
  component: KnowledgeBaseAddGroupDialog,
  parameters: { layout: "fullscreen" },
  args: {
    knowledgeBaseName: "설비 지식베이스",
    groups: GROUPS,
    memberIds: MEMBERS,
    value: [],
    onChange: fn(),
    pending: false,
    failures: [],
    alert: null,
    onSubmit: fn(),
    onClose: fn(),
  },
} satisfies Meta<typeof KnowledgeBaseAddGroupDialog>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 처음 모습. 고른 그룹이 없어 "그룹 넣기" 단추를 누를 수 없다. */
export const AddGroup: Story = {
  play: async ({ canvasElement }) => {
    const dialog = within(within(canvasElement).getByRole("dialog"));
    await expect(dialog.getByRole("button", { name: "그룹 넣기" }).hasAttribute("disabled")).toBe(
      true,
    );
    await expect(dialog.getByRole("button", { name: "취소" })).toBeTruthy();
  },
};

/** 목록을 연 모습. 이미 든 그룹은 체크된 채 눌리지 않고 "이미 들어 있음"이 붙으며, 나머지에는 문서 수가 붙는다. */
export const MembersListed: Story = {
  args: { groupsInitiallyOpen: true },
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement);
    await expect(dialog.getAllByText("이미 들어 있음")).toHaveLength(2);
    await expect(
      dialog.getByRole("checkbox", { name: "설비 매뉴얼" }).hasAttribute("disabled"),
    ).toBe(true);
    await expect(dialog.getByRole("checkbox", { name: "안전 규정" }).hasAttribute("disabled")).toBe(
      false,
    );
  },
};

/** 그룹 둘을 골랐다. 칩이 서고 단추를 누를 수 있다. */
export const Chosen: Story = {
  args: { groupsInitiallyOpen: true, value: [aGroupId("기본"), aGroupId("안전 규정")] },
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement);
    await expect(dialog.getByRole("button", { name: "안전 규정 빼기" })).toBeTruthy();
    await expect(dialog.getByRole("button", { name: "그룹 넣기" }).hasAttribute("disabled")).toBe(
      false,
    );
  },
};

/** 요청이 가는 중이다. 단추는 `loading` 이고 취소와 고르기가 막힌다. */
export const Pending: Story = {
  args: { value: [aGroupId("안전 규정")], pending: true },
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement);
    await expect(dialog.getByRole("button", { name: "취소" }).hasAttribute("disabled")).toBe(true);
    await expect(
      dialog.getByRole("button", { name: /그룹 고르기/u }).hasAttribute("disabled"),
    ).toBe(true);
  },
};

/** 일부만 넣었다. 넣은 그룹은 이미 든 그룹이 되고 넣지 못한 그룹의 이름과 까닭이 위험 알림에 선다. */
export const PartiallyAdded: Story = {
  args: {
    memberIds: [...MEMBERS, aGroupId("기본")],
    value: [aGroupId("안전 규정")],
    failures: [{ groupId: aGroupId("안전 규정"), name: "안전 규정", message: GROUP_DELETED }],
  },
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement);
    await expect(dialog.getByText("일부 그룹을 넣지 못했습니다")).toBeTruthy();
    await expect(dialog.getByText(GROUP_DELETED, { exact: false })).toBeTruthy();
  },
};

/** 창을 연 사이 지식베이스가 삭제됐다. 그룹 하나로 가르지 못한 실패라 그룹 이름 없이 알림만 선다. */
export const KnowledgeBaseGone: Story = {
  args: { value: [aGroupId("안전 규정")], alert: KNOWLEDGE_BASE_DELETED },
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement);
    await expect(dialog.getByText("그룹을 넣지 못했습니다")).toBeTruthy();
    await expect(dialog.getByText(KNOWLEDGE_BASE_DELETED)).toBeTruthy();
  },
};

/** 그룹 목록을 읽는 중이다. 고르기와 단추가 막혀 있다. */
export const ReadingGroups: Story = {
  args: { groups: null, groupsStatus: "reading" },
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement);
    await expect(dialog.getByText("그룹을 읽는 중입니다.")).toBeTruthy();
    await expect(
      dialog.getByRole("button", { name: /그룹 고르기/u }).hasAttribute("disabled"),
    ).toBe(true);
  },
};

/** 그룹 목록을 읽지 못했다. 창을 닫고 다시 열라는 안내가 선다. */
export const GroupsFailed: Story = {
  args: { groups: null, groupsStatus: "failed" },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText("그룹을 읽지 못했습니다. 창을 닫고 다시 여세요."),
    ).toBeTruthy();
  },
};
