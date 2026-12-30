// 평가 실행 하나의 화면 견본(보드 going, waiting, canceled, failed). 틀(AdminFrame) 안에서 상태마다 그린다. 끝난 평가는 결과 화면을
// 짓기 전까지의 모습이다. 취소 확인 창도 여기서 그린다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import type { EvaluationRun } from "../../api/evaluations/runs";
import { aRun, aRunSettings, aStage, atLocal } from "../../testing/evaluationRuns";
import { anEvaluationId } from "../../testing/ids";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import { EvaluationCancelDialog } from "./EvaluationCancelDialog";
import { EvaluationRunView } from "./EvaluationRunView";

const account = (
  <AccountMenu
    name="ops-lead"
    tier="system_admin"
    pending={false}
    failed={false}
    onLogOut={fn(() => Promise.resolve())}
  />
);

function Scene({ run }: { readonly run: EvaluationRun }) {
  return (
    <AdminFrame nav={<AdminNav current="evaluations" />} account={account}>
      <EvaluationRunView
        run={run}
        now={new Date(2026, 11, 23, 10, 20)}
        onCancel={fn()}
        onRestart={fn()}
      />
    </AdminFrame>
  );
}

const meta = {
  title: "organisms/EvaluationRunView",
  parameters: { layout: "fullscreen" },
} satisfies Meta;

export default meta;
type Story = StoryObj<typeof meta>;

/** 도는 중이다(보드 going). */
export const Going: Story = {
  render: () => <Scene run={aRun("도는 것")} />,
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("progressbar", { name: "평가 진행" })).toBeTruthy();
    await expect(canvas.getByText("28분째")).toBeTruthy();
  },
};

/** 앞에서 하나가 돌고 있어 기다린다(보드 waiting). */
export const Waiting: Story = {
  render: () => (
    <Scene
      run={aRun(
        "대기",
        {
          status: "queued",
          started_at: null,
          settings: null,
          progress: { measured: 0, total: 120 },
          requested_at: atLocal(12, 23, 10, 5),
          queue: {
            waiting_ahead: 0,
            running: [
              {
                run_id: anEvaluationId("run", "앞"),
                kind: "evaluation",
                evaluation_set_name: "사내 규정 질의",
                knowledge_base_name: "전사 지식",
                progress: { measured: 124, total: 310 },
              },
            ],
          },
        },
        { set: "개발 문서 질의", knowledgeBase: "개발 문서" },
      )}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("앞의 평가가 끝나기를 기다립니다")).toBeTruthy();
  },
};

/** 취소했다(보드 canceled). */
export const Canceled: Story = {
  render: () => (
    <Scene
      run={aRun("취소", {
        status: "cancelled",
        progress: { measured: 88, total: 310 },
        requested_at: atLocal(12, 17, 15, 40),
        finished_at: atLocal(12, 17, 15, 52),
        cancelled_at: atLocal(12, 17, 15, 52),
        cancelled_by: { kind: "account", name: "ops-lead" },
      })}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement).getByRole("button", { name: "같은 조건으로 다시 시작" }),
    ).toBeTruthy();
  },
};

/** 색인이 바뀌어 멈췄다(보드 failed). */
export const Failed: Story = {
  render: () => (
    <Scene
      run={aRun(
        "실패",
        {
          status: "failed",
          failure_code: "index_version_changed",
          changed_index_version_number: 2,
          settings: { ...aRunSettings(), index_version_number: 1 },
          progress: { measured: 40, total: 120 },
          requested_at: atLocal(12, 15, 14, 2),
          finished_at: atLocal(12, 15, 14, 30),
        },
        { set: "개발 문서 질의", knowledgeBase: "개발 문서" },
      )}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("alert")).toBeTruthy();
  },
};

/** 끝났다. 결과 화면을 짓기 전까지의 모습이다. */
export const Finished: Story = {
  render: () => (
    <Scene
      run={aRun("끝", {
        status: "completed",
        progress: { measured: 310, total: 310 },
        finished_at: atLocal(12, 23, 10, 33),
        metrics: { stages: { rerank: aStage(0.915, 0.792) }, styles: {}, tags: {} },
      })}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("평가가 끝났습니다")).toBeTruthy();
  },
};

/** 취소 확인 창. */
export const Cancel: Story = {
  render: () => (
    <EvaluationCancelDialog
      measured={124}
      total={310}
      pending={false}
      failure={null}
      onConfirm={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByRole("dialog", { name: "평가 취소" })).toBeTruthy();
  },
};
