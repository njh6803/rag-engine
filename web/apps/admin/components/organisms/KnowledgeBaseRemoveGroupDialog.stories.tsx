// 지식베이스에서 그룹을 빼는 확인 창의 견본(보드 kb-remove-group, 화면 23). 처음 모습(그림의 "영업 지원에서 법무 그룹을 뺍니다"),
// 요청이 가는 중, 빼지 못한 알림, 지식베이스가 삭제된 알림, 문서 수와 조각 수를 읽는 중, 읽지 못한 경우, 그 사이 다른 운영자가
// 이미 뺀 그룹이다. 창은 값을 props 로만 받으므로 견본은 값을 고정해 그린다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { KNOWLEDGE_BASE_DELETED } from "../../format/knowledgeBases";
import { KnowledgeBaseRemoveGroupDialog } from "./KnowledgeBaseRemoveGroupDialog";

const meta = {
  title: "organisms/KnowledgeBaseRemoveGroupDialog",
  component: KnowledgeBaseRemoveGroupDialog,
  parameters: { layout: "fullscreen" },
  args: {
    knowledgeBaseName: "영업 지원",
    groupName: "법무",
    counts: { documents: 86, chunks: 1020 },
    pending: false,
    alert: null,
    onSubmit: fn(),
    onClose: fn(),
  },
} satisfies Meta<typeof KnowledgeBaseRemoveGroupDialog>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 그림 그대로의 모습. 지워지는 문서와 조각의 수가 목록 첫 줄에 서고, 취소와 위험 버튼 "그룹 빼기" 가 있다. */
export const RemoveGroup: Story = {
  play: async ({ canvasElement }) => {
    const dialog = within(within(canvasElement).getByRole("dialog"));
    await expect(dialog.getByText("영업 지원에서 법무 그룹을 뺍니다")).toBeTruthy();
    const items = dialog.getAllByRole("listitem").map((item) => item.textContent);
    await expect(items).toEqual([
      "법무 그룹의 문서 86건의 조각 1,020개를 이 지식베이스에서 바로 지웁니다.",
      "문서와 원본, 다른 지식베이스의 조각은 그대로입니다.",
      "다시 넣으면 조각을 새로 만듭니다.",
    ]);
    await expect(dialog.getByRole("button", { name: "취소" })).toBeTruthy();
    await expect(dialog.getByRole("button", { name: "그룹 빼기" }).hasAttribute("disabled")).toBe(
      false,
    );
  },
};

/** 요청이 가는 중이다. 단추는 `loading` 이고 취소가 막힌다. */
export const Pending: Story = {
  args: { pending: true },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("button", { name: "취소" }).hasAttribute("disabled"),
    ).toBe(true);
  },
};

/** 빼지 못했다. 창은 열린 채 위쪽 위험 알림에 까닭이 서고, 다시 시도할 수 있다. */
export const RemoveFailed: Story = {
  args: { alert: "서버에 문제가 생겼습니다. 잠시 뒤에 다시 하세요." },
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement);
    await expect(dialog.getByText("그룹을 빼지 못했습니다")).toBeTruthy();
    await expect(dialog.getByText("서버에 문제가 생겼습니다. 잠시 뒤에 다시 하세요.")).toBeTruthy();
    await expect(dialog.getByRole("button", { name: "그룹 빼기" }).hasAttribute("disabled")).toBe(
      false,
    );
  },
};

/** 창을 연 사이 지식베이스가 삭제됐다. 삭제됐다는 알림이 서고, 뒤 화면은 "찾을 수 없습니다" 로 바뀐다. */
export const KnowledgeBaseGone: Story = {
  args: { alert: KNOWLEDGE_BASE_DELETED },
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement);
    await expect(dialog.getByText("그룹을 빼지 못했습니다")).toBeTruthy();
    await expect(dialog.getByText(KNOWLEDGE_BASE_DELETED)).toBeTruthy();
  },
};

/** 문서 수와 조각 수를 읽는 중이다. 수가 없어 목록 대신 안내가 서고 "그룹 빼기" 를 누를 수 없다. */
export const Reading: Story = {
  args: { counts: null, status: "reading" },
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement);
    await expect(dialog.getByText("문서와 조각 수를 읽는 중입니다.")).toBeTruthy();
    await expect(dialog.getByRole("button", { name: "그룹 빼기" }).hasAttribute("disabled")).toBe(
      true,
    );
  },
};

/** 문서 수와 조각 수를 읽지 못했다. 창을 닫고 다시 열라는 안내가 서고 "그룹 빼기" 를 누를 수 없다. */
export const ReadFailed: Story = {
  args: { counts: null, status: "failed" },
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement);
    await expect(
      dialog.getByText("문서와 조각 수를 읽지 못했습니다. 창을 닫고 다시 여세요."),
    ).toBeTruthy();
    await expect(dialog.getByRole("button", { name: "그룹 빼기" }).hasAttribute("disabled")).toBe(
      true,
    );
  },
};

/** 창을 연 사이 다른 운영자가 이미 뺀 그룹이다. 뺄 것이 없다는 안내가 서고 "그룹 빼기" 를 누를 수 없다. */
export const AlreadyRemoved: Story = {
  args: { counts: null, status: "removed" },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText("이 그룹은 이미 이 지식베이스에서 빠져 있습니다."),
    ).toBeTruthy();
  },
};
