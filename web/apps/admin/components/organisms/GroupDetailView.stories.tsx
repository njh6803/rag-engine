// 그룹 하나 화면의 견본(보드 group). 틀(AdminFrame) 안에서 그린다. 경로 줄, 제목과 UUID, 든 지식베이스, 문서와 원천, 설정, 삭제
// 절이 위에서 아래로 한 열로 서므로 좁은 폭(사진 비교의 폭 320)도 같은 구조다. 지식베이스에 든 그룹, 든 곳이 없는 그룹, 기본 그룹,
// 고친 설정, 칸마다의 거절, 칸을 가리지 못한 실패, 없는 UUID 의 안내다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { failureOf } from "../../api/failure";
import { aGroupDetail, inKnowledgeBases } from "../../testing/groups";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import { GroupDetailView } from "./GroupDetailView";
import { GroupNotFound } from "./GroupNotFound";

const account = (
  <AccountMenu
    name="ops-lead"
    tier="system_admin"
    pending={false}
    failed={false}
    onLogOut={fn(() => Promise.resolve())}
  />
);

const PROBLEM = {
  type: "about:blank",
  title: "문제",
  request_id: "0190f2c1-aaaa-7000-8000-00000000007a",
} as const;

const FILLED = aGroupDetail("설비 매뉴얼", {
  description: "점검과 교체 문서",
  knowledge_bases: inKnowledgeBases("설비 지식베이스", "전사 지식베이스"),
  document_count: 312,
  source_count: 1,
});

const meta = {
  title: "organisms/GroupDetailView",
  component: GroupDetailView,
  parameters: { layout: "fullscreen" },
  decorators: [
    (Story) => (
      <AdminFrame nav={<AdminNav current="groups" />} account={account}>
        <Story />
      </AdminFrame>
    ),
  ],
  args: {
    group: FILLED,
    settings: { name: FILLED.name, description: FILLED.description },
    onSettings: fn(),
    issues: {},
    saving: false,
    saveFailure: null,
    dirty: false,
    onSave: fn(),
    onReset: fn(),
    onDelete: fn(),
  },
} satisfies Meta<typeof GroupDetailView>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 지식베이스에 든 그룹. 든 지식베이스의 이름은 그 지식베이스 화면으로 가는 링크다. 고치지 않았으니 저장과 되돌리기가 꺼져 있다. */
export const Default: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("heading", { level: 1, name: "설비 매뉴얼" })).toBeTruthy();
    await expect(canvas.getByRole("link", { name: "문서 목록에서 보기" })).toBeTruthy();
    await expect(canvas.getByRole("link", { name: "설비 지식베이스" })).toBeTruthy();
    await expect(canvas.getByRole("button", { name: "저장" }).hasAttribute("disabled")).toBe(true);
    await expect(canvas.getByRole("button", { name: "그룹 삭제" }).hasAttribute("disabled")).toBe(
      false,
    );
  },
};

/** 어느 지식베이스에도 들지 않은 그룹. 그 문서는 검색되지 않는다. */
export const NotInAnyKnowledgeBase: Story = {
  args: {
    group: aGroupDetail("보관 문서", { description: "" }),
    settings: { name: "보관 문서", description: "" },
  },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText("어느 지식베이스에도 들어 있지 않습니다."),
    ).toBeTruthy();
  },
};

/** 기본 그룹. 기본 표지가 붙고 삭제 단추가 꺼지며 까닭이 선다. */
export const DefaultGroup: Story = {
  args: {
    group: aGroupDetail("기본", {
      is_default: true,
      description: "처음부터 있는 그룹",
      knowledge_bases: inKnowledgeBases("전사 지식베이스"),
      document_count: 1284,
      source_count: 3,
    }),
    settings: { name: "기본", description: "처음부터 있는 그룹" },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("button", { name: "그룹 삭제" }).hasAttribute("disabled")).toBe(
      true,
    );
    await expect(canvas.getByText("기본 그룹은 삭제할 수 없습니다.")).toBeTruthy();
  },
};

/** 이름을 고쳤다. 저장과 되돌리기가 눌린다. */
export const Edited: Story = {
  args: { settings: { name: "설비 점검 매뉴얼", description: FILLED.description }, dirty: true },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("button", { name: "저장" }).hasAttribute("disabled")).toBe(false);
    await expect(canvas.getByRole("button", { name: "되돌리기" }).hasAttribute("disabled")).toBe(
      false,
    );
  },
};

/** 같은 이름이 있다는 거절. 이름 칸 아래에 선다. */
export const NameTaken: Story = {
  args: {
    settings: { name: "인사 규정", description: FILLED.description },
    dirty: true,
    issues: { name: "같은 이름의 그룹이 이미 있습니다." },
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("같은 이름의 그룹이 이미 있습니다.")).toBeTruthy();
  },
};

/** 칸을 가리지 못한 실패. 설정 절 위쪽의 위험 알림으로 선다. */
export const SaveFailed: Story = {
  args: {
    settings: { name: "설비 점검 매뉴얼", description: FILLED.description },
    dirty: true,
    issues: { rest: "서버에 문제가 생겼습니다. 잠시 뒤 다시 하세요." },
    saveFailure: failureOf(500, { ...PROBLEM, status: 500, code: "internal_error" }),
  },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText("서버에 문제가 생겼습니다. 잠시 뒤 다시 하세요."),
    ).toBeTruthy();
  },
};

/** 저장하는 중. 칸이 잠기고 저장 단추가 도는 표시를 보인다. */
export const Saving: Story = {
  args: {
    settings: { name: "설비 점검 매뉴얼", description: FILLED.description },
    dirty: true,
    saving: true,
  },
};

/** 없는 UUID 의 주소. 그룹을 찾을 수 없다고 알리고 목록으로 가는 링크를 둔다. */
export const NotFound: Story = {
  render: () => <GroupNotFound />,
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("heading", { name: "그룹을 찾을 수 없습니다" })).toBeTruthy();
    await expect(canvas.getByRole("link", { name: "그룹 목록으로" }).getAttribute("href")).toBe(
      "/groups",
    );
  },
};
