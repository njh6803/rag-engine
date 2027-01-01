// 검색 평가 첫 화면의 평가 결과 탭 견본(보드 eval, eval-m, eval-round-failed). 틀(AdminFrame) 안에서 제목, 탭, 표를 그린다. 좁은 폭(320)의 사진이
// 보드 eval-m 의 쌓은 모양이다. 짝이 있을 때, 하나도 없을 때, 읽는 중이다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { Button } from "@rag-engine/ui";
import { expect, fn, within } from "storybook/test";
import {
  aDelta,
  aLatestRun,
  aPair,
  aStage,
  aTrendRun,
  atLocal,
} from "../../testing/evaluationRuns";
import { aDropItem, aFailureItem, aSchedule } from "../../testing/evaluationSchedules";
import { anEvaluationId } from "../../testing/ids";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { Tabs } from "../molecules/Tabs";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import { EvaluationAttentionBox } from "./EvaluationAttentionBox";
import { EvaluationResultsView } from "./EvaluationResultsView";

const account = (
  <AccountMenu
    name="ops-lead"
    tier="system_admin"
    pending={false}
    failed={false}
    onLogOut={fn(() => Promise.resolve())}
  />
);

function compared(
  hit: number,
  mrr: number,
  stage: string,
): NonNullable<ReturnType<typeof aLatestRun>["baseline_comparison"]> {
  return {
    baseline_run_id: anEvaluationId("run", "기준"),
    baseline_started_at: atLocal(12, 2, 14, 10),
    common_query_count: 302,
    baseline_measured_stages: [stage],
    stages: { [stage]: aDelta(hit, mrr) },
    evaluation_set_change: null,
  };
}

/** 12월의 그날들에 끝난 실행의 적중률@5. 단계마다 값이 하나다. */
function trend(stage: "fused" | "rerank", days: readonly (readonly [number, number])[]) {
  return days.map(([day, value]) =>
    aTrendRun(`${stage} ${String(day)}일`, {
      at: atLocal(12, day, 4, 0),
      fused: stage === "fused" ? value : value - 0.05,
      rerank: stage === "rerank" ? value : null,
    }),
  );
}

const PAIRS = [
  aPair(
    {
      has_baseline: true,
      schedule: aSchedule({ schedule: "0 4 * * *", next_run_at: atLocal(12, 24, 4, 0) }),
      baseline_stages: { fused: aStage(0.854, 0.712) },
      recent_runs: trend("fused", [
        [16, 0.854],
        [17, 0.854],
        [18, 0.866],
        [19, 0.854],
        [20, 0.854],
        [21, 0.854],
        [22, 0.866],
        [23, 0.805],
      ]),
      latest_run: aLatestRun("영업 최근", {
        started_at: atLocal(12, 23, 4, 0),
        stage: "fused",
        hit_at_5: 0.805,
        mrr: 0.668,
        baseline_comparison: compared(-0.049, -0.044, "fused"),
      }),
    },
    { set: "영업 문의 질의", knowledgeBase: "영업 지원", queries: 84 },
  ),
  aPair(
    {
      has_baseline: true,
      schedule: aSchedule(),
      baseline_stages: { rerank: aStage(0.901, 0.781) },
      recent_runs: trend("rerank", [
        [2, 0.901],
        [7, 0.904],
        [14, 0.908],
        [21, 0.915],
      ]),
      latest_run: aLatestRun("규정 최근", {
        started_at: atLocal(12, 21, 3, 0),
        hit_at_5: 0.915,
        mrr: 0.792,
        baseline_comparison: compared(0.013, 0.011, "rerank"),
      }),
      active_run: {
        run_id: anEvaluationId("run", "도는 것"),
        status: "running",
        progress: { measured: 124, total: 310 },
      },
    },
    { set: "사내 규정 질의", knowledgeBase: "전사 지식", queries: 310 },
  ),
  aPair({
    active_run: {
      run_id: anEvaluationId("run", "기다림"),
      status: "queued",
      progress: { measured: 0, total: 120 },
    },
  }),
];

const meta = {
  title: "organisms/EvaluationResultsView",
  component: EvaluationResultsView,
  parameters: { layout: "fullscreen" },
  args: { failures: [], pairs: PAIRS, reading: false, pending: false, onSetBaseline: fn() },
  decorators: [
    (Story, { parameters }) => (
      <AdminFrame
        nav={<AdminNav current="evaluations" evaluationWarning={parameters["warning"] === true} />}
        account={account}
      >
        <ScreenHeader
          title="검색 평가"
          description="평가 세트의 질의로 지식베이스를 검색해, 찾아야 할 문서를 얼마나 잘 찾는지 잽니다."
          action={<Button variant="primary">평가 시작</Button>}
        />
        <Tabs
          label="검색 평가"
          tabs={[
            { id: "results", label: "평가 결과" },
            { id: "sets", label: "평가 세트", count: "3" },
          ]}
          current="results"
          onSelect={fn()}
        />
        <Story />
      </AdminFrame>
    ),
  ],
} satisfies Meta<typeof EvaluationResultsView>;

export default meta;
type Story = StoryObj<typeof meta>;

/** 짝이 셋이다. 기준보다 내림, 도는 평가가 있는 짝, 기준이 없고 대기 중인 짝이다. */
export const Default: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("table", { name: "세트와 지식베이스마다의 결과" })).toBeTruthy();
    await expect(canvas.getByRole("progressbar", { name: "평가 진행" })).toBeTruthy();
    await expect(canvas.getByText("기준 실행이 없습니다")).toBeTruthy();
    // 작은 그래프는 넓은 폭의 표에만 있다.
    const charts = canvas.queryAllByRole("img", { name: /의 적중률@5\./u });
    await expect(charts).toHaveLength(window.matchMedia("(min-width: 768px)").matches ? 2 : 0);
  },
};

/** 돌린 평가가 하나도 없다. */
export const Empty: Story = {
  args: { pairs: [] },
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("아직 돌린 평가가 없습니다")).toBeTruthy();
  },
};

/** 아직 읽는 중이다. */
export const Loading: Story = {
  args: { pairs: null, reading: true },
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("progressbar", { name: "평가 결과를 읽는 중" }),
    ).toBeTruthy();
  },
};

/** 보드 eval. 일정으로 돈 평가가 떨어져 표 위에 "확인 필요"가 서고 메뉴에 경고 세모가 붙는다. */
export const Dropped: Story = {
  parameters: { warning: true },
  render: (args) => (
    <>
      <EvaluationAttentionBox items={[aDropItem()]} />
      <EvaluationResultsView {...args} />
    </>
  ),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("link", { name: "결과 보기" })).toBeVisible();
    await expect(canvas.getByRole("link", { name: "검색 평가, 확인 필요" })).toBeVisible();
  },
};

/** 보드 eval-round-failed. 일정으로 돌린 평가가 실패했다. 그 짝의 "최근 평가"에 실패 배지가 함께 선다. */
export const RoundFailed: Story = {
  parameters: { warning: true },
  args: { failures: [aFailureItem()] },
  render: (args) => (
    <>
      <EvaluationAttentionBox items={[aFailureItem()]} />
      <EvaluationResultsView {...args} />
    </>
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("link", { name: "자세히 보기" })).toBeVisible();
  },
};

/** 한 짝에 떨어짐과 실패가 함께 서서 "확인 필요"가 두 줄이다. */
export const TwoAttention: Story = {
  parameters: { warning: true },
  args: { failures: [aFailureItem()] },
  render: (args) => (
    <>
      <EvaluationAttentionBox items={[aFailureItem(), aDropItem()]} />
      <EvaluationResultsView {...args} />
    </>
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("2건")).toBeVisible();
  },
};
