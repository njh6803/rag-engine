// 두 실행 비교의 견본(보드 compare). 틀(AdminFrame) 안에서 그린다. 정답 문서 비율@10이 든 지표 표를 함께 찍는다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, within } from "storybook/test";
import type { Comparison } from "../../api/evaluations/runs";
import {
  aComparisonResult,
  aFinishedRun,
  comparedRun,
  atLocal,
} from "../../testing/evaluationRuns";
import { anEvaluationId } from "../../testing/ids";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import { EvaluationComparisonView } from "./EvaluationComparisonView";

const account = (
  <AccountMenu
    name="ops-lead"
    tier="system_admin"
    pending={false}
    failed={false}
    onLogOut={fn(() => Promise.resolve())}
  />
);

const LEFT = comparedRun(
  aFinishedRun({
    id: anEvaluationId("run", "기준"),
    started_at: atLocal(12, 2, 14, 10),
    is_baseline: true,
    progress: { measured: 303, total: 303 },
  }),
);
const RIGHT = comparedRun(
  aFinishedRun({ id: anEvaluationId("run", "최근"), started_at: atLocal(12, 21, 3, 0) }),
);

const COMPARISON: Comparison = aComparisonResult({
  left: LEFT,
  right: RIGHT,
  same_conditions: ["knowledge_base", "embedding_model", "reranker", "min_score"],
});

function Scene({ comparison }: { readonly comparison: Comparison }) {
  return (
    <AdminFrame nav={<AdminNav current="evaluations" />} account={account}>
      <EvaluationComparisonView
        comparison={comparison}
        reading={false}
        pendingStage={null}
        pair={{
          setId: anEvaluationId("set", "사내 규정 질의"),
          knowledgeBaseId: RIGHT.knowledge_base_id,
          name: "사내 규정 질의, 전사 지식",
        }}
        left={LEFT.run_id}
        right={RIGHT.run_id}
        options={[
          { value: LEFT.run_id, label: "12-02 14:10, 전사 지식 (기준 실행)" },
          { value: RIGHT.run_id, label: "12-21 03:00, 전사 지식" },
        ]}
        onRuns={fn()}
        onStage={fn()}
        change="newly_missed"
        onChange={fn()}
      />
    </AdminFrame>
  );
}

const meta = {
  title: "organisms/EvaluationComparisonView",
  parameters: { layout: "fullscreen" },
} satisfies Meta;

export default meta;
type Story = StoryObj<typeof meta>;

/** 보드 compare. 조건 셋이 다르고 새로 놓친 질의를 본다. */
export const Default: Story = {
  render: () => <Scene comparison={COMPARISON} />,
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("table", { name: "지표" })).toBeVisible();
    await expect(canvas.getByRole("rowheader", { name: "정답 문서 비율@10" })).toBeVisible();
  },
};
