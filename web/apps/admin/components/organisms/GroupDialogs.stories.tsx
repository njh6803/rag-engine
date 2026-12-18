// 그룹 화면의 창 견본(보드 group-create, group-edit, group-delete-denied, group-delete). 생성 창(처음, 칸마다의 거절, 칸을 가리지
// 못한 실패, 요청 중), 수정 창(UUID 가 함께 선다), 삭제 거부 창(남은 수 넷과 날짜, 문서만 남은 경우), 삭제 확인 창(처음, 창을 연
// 사이 그룹이 삭제된 경우), 삭제 누른 뒤 그룹을 읽는 창이다. 창은 값을 props 로만 받으므로 견본은 값을 고정해 그린다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { failureOf } from "../../api/failure";
import { aGroupId } from "../../testing/ids";
import {
  GroupCheckingDialog,
  GroupConfirmDialog,
  GroupDeniedDialog,
  GroupFormDialog,
} from "./GroupDialogs";

const meta = {
  title: "organisms/GroupDialogs",
  parameters: { layout: "fullscreen" },
} satisfies Meta;

export default meta;
type Story = StoryObj<typeof meta>;

const PROBLEM = {
  type: "about:blank",
  title: "문제",
  request_id: "0190f2c1-aaaa-7000-8000-00000000007a",
} as const;

const SERVER_ERROR = failureOf(500, { ...PROBLEM, status: 500, code: "internal_error" });
const GROUP_GONE = failureOf(404, { ...PROBLEM, status: 404, code: "group_not_found" });

/** 생성 창. 처음 모습이다. */
export const Create: Story = {
  render: () => (
    <GroupFormDialog
      mode={{ kind: "create" }}
      value={{ name: "", description: "" }}
      onChange={fn()}
      issues={{}}
      pending={false}
      failure={null}
      onSubmit={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    const dialog = within(within(canvasElement).getByRole("dialog", { name: "그룹 생성" }));
    await expect(dialog.getByRole("button", { name: "생성" })).toBeTruthy();
    await expect(
      dialog.getByText(
        "생성한 그룹은 지식베이스에 넣어야 그 문서가 검색됩니다. 지식베이스 화면에서 넣습니다.",
      ),
    ).toBeTruthy();
  },
};

/** 이름이 겹친다는 거절. 이름 칸 아래에 선다. */
export const CreateNameTaken: Story = {
  render: () => (
    <GroupFormDialog
      mode={{ kind: "create" }}
      value={{ name: "설비 매뉴얼", description: "점검과 교체 문서" }}
      onChange={fn()}
      issues={{ name: "같은 이름의 그룹이 이미 있습니다." }}
      pending={false}
      failure={null}
      onSubmit={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("같은 이름의 그룹이 이미 있습니다.")).toBeTruthy();
  },
};

/** 이름과 설명이 모두 규칙에 어긋났다. 칸마다 규칙 문장이 선다. */
export const CreateInvalid: Story = {
  render: () => (
    <GroupFormDialog
      mode={{ kind: "create" }}
      value={{ name: "", description: "가".repeat(501) }}
      onChange={fn()}
      issues={{
        name: "이름은 1자 이상 50자 이하로 적습니다. 줄 바꿈과 UUID 모양의 글자는 쓸 수 없습니다.",
        description: "설명은 500자 이하로 적습니다.",
      }}
      pending={false}
      failure={null}
      onSubmit={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement);
    await expect(dialog.getByText("설명은 500자 이하로 적습니다.")).toBeTruthy();
  },
};

/** 칸을 가리지 못한 실패. 창 위쪽의 위험 알림으로 선다. */
export const CreateFailed: Story = {
  render: () => (
    <GroupFormDialog
      mode={{ kind: "create" }}
      value={{ name: "설비 매뉴얼", description: "" }}
      onChange={fn()}
      issues={{ rest: "서버에 문제가 생겼습니다. 잠시 뒤 다시 하세요." }}
      pending={false}
      failure={SERVER_ERROR}
      onSubmit={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    const alert = within(canvasElement).getByRole("alert");
    await expect(within(alert).getByText("그룹을 생성하지 못했습니다")).toBeTruthy();
  },
};

/** 요청이 가는 중. 칸이 잠기고 생성 단추가 도는 표시를 보이며 창은 닫히지 않는다. */
export const CreatePending: Story = {
  render: () => (
    <GroupFormDialog
      mode={{ kind: "create" }}
      value={{ name: "설비 매뉴얼", description: "" }}
      onChange={fn()}
      issues={{}}
      pending
      failure={null}
      onSubmit={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("button", { name: "취소" }).hasAttribute("disabled"),
    ).toBe(true);
  },
};

/** 수정 창. UUID 와 복사 단추, 이름을 수정해도 UUID 는 그대로라는 안내가 함께 선다. */
export const Edit: Story = {
  render: () => (
    <GroupFormDialog
      mode={{ kind: "edit", uuid: aGroupId("설비 매뉴얼") }}
      value={{ name: "설비 매뉴얼", description: "점검과 교체 문서" }}
      onChange={fn()}
      issues={{}}
      pending={false}
      failure={null}
      onSubmit={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    const dialog = within(within(canvasElement).getByRole("dialog", { name: "그룹 수정" }));
    await expect(dialog.getByText(aGroupId("설비 매뉴얼"))).toBeTruthy();
    await expect(dialog.getByRole("button", { name: "UUID 복사" })).toBeTruthy();
    await expect(dialog.getByRole("button", { name: "저장" })).toBeTruthy();
  },
};

/** 삭제 거부 창. 문서, 임시 삭제한 문서, 원천, 보관 중인 원천이 남았다. 삭제 단추는 눌리지 않는다. */
export const Denied: Story = {
  render: () => (
    <GroupDeniedDialog
      name="설비 매뉴얼"
      remaining={{
        documentCount: 312,
        deletedDocumentCount: 4,
        sourceCount: 1,
        deletedSourceCount: 1,
        retentionEndsAt: "2026-12-28T12:00:00Z",
      }}
      documentsHref={`/documents?group=${aGroupId("설비 매뉴얼")}`}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    const dialog = within(
      within(canvasElement).getByRole("dialog", { name: "설비 매뉴얼 그룹을 삭제할 수 없습니다" }),
    );
    await expect(dialog.getByRole("button", { name: "그룹 삭제" }).hasAttribute("disabled")).toBe(
      true,
    );
    await expect(dialog.getAllByText("12-28")).toHaveLength(2);
    await expect(dialog.getByRole("link", { name: "문서 목록에서 보기" })).toBeTruthy();
  },
};

/** 문서만 남았다. 0건인 줄에는 날짜나 링크를 달지 않는다. */
export const DeniedDocumentsOnly: Story = {
  render: () => (
    <GroupDeniedDialog
      name="인사 규정"
      remaining={{
        documentCount: 48,
        deletedDocumentCount: 0,
        sourceCount: 0,
        deletedSourceCount: 0,
        retentionEndsAt: null,
      }}
      documentsHref={`/documents?group=${aGroupId("인사 규정")}`}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).queryByText(/보관 기간이 끝나는/u)).toBeNull();
  },
};

/** 삭제 확인 창. 비어 있는 그룹만 여기에 온다. */
export const Confirm: Story = {
  render: () => (
    <GroupConfirmDialog
      name="보관 문서"
      pending={false}
      failure={null}
      onConfirm={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    const dialog = within(
      within(canvasElement).getByRole("dialog", { name: "보관 문서 그룹을 삭제합니다" }),
    );
    await expect(dialog.getByRole("button", { name: "그룹 삭제" })).toBeTruthy();
  },
};

/** 확인 창을 연 사이 다른 운영자가 그룹을 삭제했다. 창은 열린 채 그 문장이 위쪽 알림으로 선다. */
export const ConfirmGone: Story = {
  render: () => (
    <GroupConfirmDialog
      name="보관 문서"
      pending={false}
      failure={GROUP_GONE}
      message="이 그룹이 삭제되었습니다. 목록을 다시 확인하세요."
      onConfirm={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText("이 그룹이 삭제되었습니다. 목록을 다시 확인하세요."),
    ).toBeTruthy();
  },
};

/** 삭제를 누른 뒤 그룹을 읽는 동안. 읽기가 끝나면 거부 창이나 확인 창으로 바뀐다. */
export const Checking: Story = {
  render: () => <GroupCheckingDialog name="설비 매뉴얼" failure={null} onClose={fn()} />,
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("남은 문서와 원천을 세는 중입니다.")).toBeTruthy();
  },
};

/** 그룹을 읽지 못했다. 창은 닫기만 남는다. */
export const CheckingFailed: Story = {
  render: () => (
    <GroupCheckingDialog
      name="설비 매뉴얼"
      failure={SERVER_ERROR}
      message="서버에 문제가 생겼습니다. 잠시 뒤 다시 하세요."
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("그룹을 읽지 못했습니다")).toBeTruthy();
  },
};
