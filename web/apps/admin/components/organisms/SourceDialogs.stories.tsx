// 확인 창 견본(보드 src-sync, src-cancel, src-delete, src-group-confirm). 지금 동기화(옵션 둘), 동기화 취소, 원천 지우기, 원천의
// 그룹 바꾸기, 요청이 실패한 모양이다.
import type { Meta } from "@storybook/react-vite";
import type { StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { failureOf } from "../../api/failure";
import { moveLinesOf } from "../../format/groups";
import { aGroup, inKnowledgeBases } from "../../testing/groups";
import { CancelSyncDialog, DeleteSourceDialog, MoveGroupDialog, SyncDialog } from "./SourceDialogs";

const meta = {
  title: "organisms/SourceDialogs",
  parameters: { layout: "fullscreen" },
} satisfies Meta;

export default meta;
type Story = StoryObj<typeof meta>;

const PROBLEM = {
  type: "about:blank",
  title: "충돌",
  status: 409,
  request_id: "0190f2c1-aaaa-7000-8000-00000000007a",
} as const;

/** 지금 동기화. 옵션은 모두 꺼져 있다. */
export const Sync: Story = {
  render: () => (
    <SyncDialog
      name="nas-manuals"
      folder="manuals"
      pending={false}
      failure={null}
      onStart={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(
      canvas.getByRole("dialog", { name: "nas-manuals를 지금 동기화합니다" }),
    ).toBeTruthy();
    await expect(canvas.getByRole("checkbox", { name: /모두 다시 읽기/ })).toBeTruthy();
    await expect(canvas.getByRole("checkbox", { name: /빈 목록도 반영/ })).toBeTruthy();
  },
};

/** 지금 동기화가 거절됐다(그 사이 동기화가 이미 시작됐다). */
export const SyncRejected: Story = {
  render: () => (
    <SyncDialog
      name="nas-manuals"
      folder="manuals"
      pending={false}
      failure={failureOf(409, { ...PROBLEM, code: "sync_in_progress" })}
      onStart={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("alert").textContent).toContain(
      "이 원천의 동기화가 이미 돌고 있습니다.",
    );
  },
};

/** 동기화 취소. 이미 반영된 문서가 남고 아직 지우지 않은 문서는 지우지 않는다고 알린다. */
export const Cancel: Story = {
  render: () => (
    <CancelSyncDialog
      name="nas-handbook"
      nextRun="11-27 00:00"
      pending={false}
      failure={null}
      onConfirm={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement).getByRole("dialog", { name: "동기화를 취소합니다" });
    await expect(dialog.textContent).toContain("이미 반영된 문서는 그대로 남습니다");
    await expect(dialog.textContent).toContain(
      "원천에서 사라진 문서 가운데 아직 지우지 않은 것은 지우지 않습니다",
    );
  },
};

/** 원천 지우기. */
export const Delete: Story = {
  render: () => (
    <DeleteSourceDialog
      name="nas-manuals"
      documents={1104}
      pull
      pending={false}
      failure={null}
      onConfirm={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("dialog", { name: "nas-manuals를 지웁니다" }),
    ).toBeTruthy();
  },
};

/** 원천의 그룹 바꾸기. 옮길 문서 수와, 두 그룹이 든 지식베이스마다 무엇이 달라지는지 알린다. */
export const MoveGroup: Story = {
  render: () => (
    <MoveGroupDialog
      name="nas-manuals"
      lines={moveLinesOf(
        1104,
        aGroup("설계 문서", { knowledge_bases: inKnowledgeBases("개발 문서") }),
        aGroup("개발 공통", { knowledge_bases: inKnowledgeBases("개발 문서", "전사 지식") }),
      )}
      onConfirm={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement).getByRole("dialog", {
      name: "nas-manuals의 그룹을 바꿉니다",
    });
    await expect(dialog.textContent).toContain("전사 지식 지식베이스에는 이 문서들의 조각을 새로");
  },
};

/** 앞선 지우기, 복구, 그룹 옮기기가 아직 끝나지 않았다(409). */
export const DeleteBlocked: Story = {
  render: () => (
    <DeleteSourceDialog
      name="nas-manuals"
      documents={1104}
      pull
      pending={false}
      failure={failureOf(409, { ...PROBLEM, code: "source_change_in_progress" })}
      onConfirm={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("alert").textContent).toContain(
      "앞선 지우기, 복구, 그룹 옮기기가 아직 끝나지 않았습니다.",
    );
  },
};
