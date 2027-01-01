// 지식베이스 삭제 확인 창의 견본(보드 kb-delete, 화면 24). 처음 모습(그림의 "영업 지원 지식베이스를 삭제합니다"), 요청이 가는 중,
// 삭제하지 못한 알림, 지식베이스가 이미 삭제된 알림, 수를 읽는 중, 읽지 못한 경우다. 창은 값을 props 로만 받으므로 견본은 값을 고정해
// 그린다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { KNOWLEDGE_BASE_DELETED } from "../../format/knowledgeBases";
import { KnowledgeBaseDeleteDialog } from "./KnowledgeBaseDeleteDialog";

const meta = {
  title: "organisms/KnowledgeBaseDeleteDialog",
  component: KnowledgeBaseDeleteDialog,
  parameters: { layout: "fullscreen" },
  args: {
    knowledgeBaseName: "영업 지원",
    facts: {
      chunks: 6210,
      readerTokens: 1,
      version: "1",
      groupNames: ["영업 자료", "법무"],
      evaluationRuns: {
        count: 14,
        baseline_count: 1,
        baseline_started_at: new Date(2026, 11, 10, 11, 30).toISOString(),
      },
      evaluationSchedules: { count: 1, schedule: "0 4 * * *" },
    },
    pending: false,
    alert: null,
    onSubmit: fn(),
    onClose: fn(),
  },
} satisfies Meta<typeof KnowledgeBaseDeleteDialog>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 그림 그대로의 모습. 지워지는 조각, reader 토큰, 현재 색인 버전이 칸에 서고, 취소와 위험 버튼 "지식베이스 삭제" 가 있다. */
export const DeleteKnowledgeBase: Story = {
  play: async ({ canvasElement }) => {
    const dialog = within(within(canvasElement).getByRole("dialog"));
    await expect(dialog.getByText("영업 지원 지식베이스를 삭제합니다")).toBeTruthy();
    await expect(dialog.getByText("6,210")).toBeTruthy();
    await expect(
      dialog.getByText(
        "지식베이스와 그 조각, 이 지식베이스로 돌린 평가 실행과 일정을 바로 삭제합니다. 되돌릴 수 없습니다.",
      ),
    ).toBeTruthy();
    await expect(dialog.getByText("14건, 기준 실행 12-10 11:30 포함")).toBeTruthy();
    await expect(dialog.getByRole("button", { name: "취소" })).toBeTruthy();
    await expect(
      dialog.getByRole("button", { name: "지식베이스 삭제" }).hasAttribute("disabled"),
    ).toBe(false);
  },
};

/** 도는 평가가 있어 삭제할 수 없다(그려 둔 보드 kb-delete-busy). */
export const Busy: Story = {
  args: {
    blocked: {
      title: "도는 평가가 있어 삭제할 수 없습니다",
      body: "영업 문의 질의의 평가가 84건 중 31건까지 돌았습니다. 먼저 취소한 뒤 삭제하세요.",
      action: "평가 취소",
      onCancel: fn(),
    },
  },
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement);
    await expect(dialog.getByRole("button", { name: "평가 취소" })).toBeTruthy();
    await expect(
      dialog.getByRole("button", { name: "지식베이스 삭제" }).hasAttribute("disabled"),
    ).toBe(true);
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

/** 삭제하지 못했다. 창은 열린 채 위쪽 위험 알림에 까닭이 서고, 다시 시도할 수 있다. */
export const DeleteFailed: Story = {
  args: { alert: "서버에 문제가 생겼습니다. 잠시 뒤에 다시 하세요." },
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement);
    await expect(dialog.getByText("지식베이스를 삭제하지 못했습니다")).toBeTruthy();
    await expect(dialog.getByText("서버에 문제가 생겼습니다. 잠시 뒤에 다시 하세요.")).toBeTruthy();
  },
};

/** 창을 연 사이 지식베이스가 삭제됐다. 삭제됐다는 알림이 선다. */
export const KnowledgeBaseGone: Story = {
  args: { alert: KNOWLEDGE_BASE_DELETED },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText(KNOWLEDGE_BASE_DELETED)).toBeTruthy();
  },
};

/** 지워지는 것의 수를 읽는 중이다. 칸 대신 안내가 서고 "지식베이스 삭제" 를 누를 수 없다. */
export const Reading: Story = {
  args: { facts: null, status: "reading" },
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement);
    await expect(dialog.getByText("지워지는 것의 수를 읽는 중입니다.")).toBeTruthy();
    await expect(
      dialog.getByRole("button", { name: "지식베이스 삭제" }).hasAttribute("disabled"),
    ).toBe(true);
  },
};

/** 수를 읽지 못했다. 창을 닫고 다시 열라는 안내가 서고 "지식베이스 삭제" 를 누를 수 없다. */
export const ReadFailed: Story = {
  args: { facts: null, status: "failed" },
  play: async ({ canvasElement }) => {
    const dialog = within(canvasElement);
    await expect(
      dialog.getByText("지워지는 것의 수를 읽지 못했습니다. 창을 닫고 다시 여세요."),
    ).toBeTruthy();
    await expect(
      dialog.getByRole("button", { name: "지식베이스 삭제" }).hasAttribute("disabled"),
    ).toBe(true);
  },
};
