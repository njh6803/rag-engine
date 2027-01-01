// 평가 시작 창의 견본(보드 start, start-locked). 창은 값을 props 로만 받으므로 견본은 값을 고정해 그린다. 처음 모습, 리랭커를
// 쓰지 않는 지식베이스를 고른 모습, 리랭커 서버가 없고 재색인 중인 모습, 이 짝의 평가가 이미 도는 모습, 내보내기를 허용하지
// 않아 판정 칸이 잠긴 모습(보드 start-locked)이다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import { coverageOf } from "../../testing/evaluations";
import { aKnowledgeBaseId, anEvaluationId } from "../../testing/ids";
import { EvaluationStartDialog } from "./EvaluationStartDialog";

const BASES = [
  { ...coverageOf("전사 지식", 39), current_version_number: 3 },
  { ...coverageOf("영업 지원", 6), reranker_enabled: false },
  { ...coverageOf("개발 문서", 0), current_version_number: 2 },
];

const SETS = ["사내 규정 질의", "영업 문의 질의", "개발 문서 질의"].map((name, index) => ({
  id: anEvaluationId("set", name),
  name,
  description: "",
  created_at: new Date(2026, 11, 1).toISOString(),
  modified_at: new Date(2026, 11, 9).toISOString(),
  query_count: [310, 84, 120][index] ?? 0,
  needs_check_count: 0,
  evaluated_knowledge_bases: [],
}));

const meta = {
  title: "organisms/EvaluationStartDialog",
  component: EvaluationStartDialog,
  parameters: { layout: "fullscreen" },
  args: {
    sets: SETS,
    setId: anEvaluationId("set", "사내 규정 질의"),
    onSet: fn(),
    knowledgeBases: BASES,
    documentCount: 41,
    knowledgeBaseId: aKnowledgeBaseId("전사 지식"),
    onKnowledgeBase: fn(),
    rerankerInstalled: true,
    rerank: true,
    onRerank: fn(),
    judgeLock: null,
    judge: false,
    onJudge: fn(),
    queue: {
      title: "앞에 평가가 2건 있습니다",
      body: "작업자마다 평가를 한 번에 하나씩 돌립니다. 지금 도는 1건과 기다리는 1건 다음에 시작합니다.",
    },
    lastDuration: "이 짝의 지난 평가는 41분 걸렸습니다.",
    busy: null,
    readFailure: null,
    failure: null,
    pending: false,
    onSubmit: fn(),
    onClose: fn(),
  },
} satisfies Meta<typeof EvaluationStartDialog>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 그림 그대로의 모습(보드 start). */
export const Default: Story = {
  play: async ({ canvasElement }) => {
    const dialog = within(within(canvasElement).getByRole("dialog", { name: "평가 시작" }));
    await expect(dialog.getByRole("checkbox", { name: "리랭크까지 재기" })).toBeTruthy();
    await expect(dialog.getByText("앞에 평가가 2건 있습니다")).toBeTruthy();
  },
};

/** 리랭커를 쓰지 않는 지식베이스를 골라 처음 값이 꺼짐이다(보드 start-locked 의 지식베이스와 도움말). */
export const RerankerUnused: Story = {
  args: {
    knowledgeBaseId: aKnowledgeBaseId("영업 지원"),
    rerank: false,
    queue: null,
    lastDuration: null,
  },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByText(/이 지식베이스는 리랭커를 쓰지 않아 처음 값이 꺼짐입니다/u),
    ).toBeTruthy();
  },
};

/** 내보내기를 허용하지 않아 판정 칸이 잠겼다(보드 start-locked). */
export const JudgeLocked: Story = {
  args: {
    knowledgeBaseId: aKnowledgeBaseId("영업 지원"),
    rerank: false,
    judgeLock: "not_allowed",
    queue: null,
    lastDuration: null,
  },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("checkbox", { name: "끝나면 LLM으로 판정하기" }),
    ).toBeDisabled();
  },
};

/** 리랭커 서버가 없어 리랭크가 잠기고, 재색인 중인 지식베이스를 골랐다. */
export const Locked: Story = {
  args: {
    rerankerInstalled: false,
    rerank: false,
    knowledgeBases: [{ ...coverageOf("전사 지식", 39), reindexing: true }],
    queue: null,
    lastDuration: null,
  },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement)
        .getByRole("checkbox", { name: "리랭크까지 재기" })
        .hasAttribute("disabled"),
    ).toBe(true);
  },
};

/** 이 짝의 평가가 이미 돌고 있다. */
export const PairBusy: Story = {
  args: {
    busy: "이 짝의 평가가 이미 돌고 있습니다(310건 중 124건). 시작하면 그 뒤에 줄을 섭니다.",
    queue: null,
  },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("이 짝의 평가")).toBeTruthy();
  },
};
