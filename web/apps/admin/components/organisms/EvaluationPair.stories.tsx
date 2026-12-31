// 짝 하나의 화면 견본(보드 pair, pair-nobase, run-delete). 틀(AdminFrame) 안에서 그린다. 좁은 폭은 사진 비교가 창 폭을 줄여
// 찍는다. 삭제 확인 창도 여기서 그린다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, userEvent, within } from "storybook/test";
import type { RunRow } from "../../api/evaluations/runs";
import {
  aComparison,
  aDelta,
  aFinishedRun,
  aRun,
  aStage,
  atLocal,
} from "../../testing/evaluationRuns";
import { anEvaluationId } from "../../testing/ids";
import { bringIntoView, expectAtTrigger, expectMenuShown } from "../../testing/rowMenus";
import { AdminFrame } from "../templates/AdminFrame";
import { AccountMenu } from "./AccountMenu";
import { AdminNav } from "./AdminNav";
import { EvaluationPairView } from "./EvaluationPairView";
import { EvaluationRunDeleteDialog } from "./EvaluationRunDeleteDialog";

const account = (
  <AccountMenu
    name="ops-lead"
    tier="system_admin"
    pending={false}
    failed={false}
    onLogOut={fn(() => Promise.resolve())}
  />
);

/** 끝난 실행 하나. `day` 일 `hour` 시에 일정으로 돌았다. */
function finished(
  day: number,
  hour: number,
  hitAt5: number,
  overrides: Partial<RunRow> = {},
): RunRow {
  const run = aFinishedRun({
    id: anEvaluationId("run", `${String(day)}일`),
    requested_at: atLocal(12, day, hour, 0),
    started_at: atLocal(12, day, hour, 0),
    finished_at: atLocal(12, day, hour, 41),
    baseline_comparison: aComparison({
      common_query_count: 302,
      stages: { rerank: aDelta(hitAt5 - 0.901, hitAt5 - 0.904) },
    }),
  });
  return {
    ...run,
    metrics:
      run.metrics === null
        ? null
        : {
            ...run.metrics,
            stages: { ...run.metrics.stages, rerank: aStage(hitAt5, hitAt5 - 0.12) },
          },
    ...overrides,
  };
}

const BASELINE = finished(2, 14, 0.901, {
  is_baseline: true,
  baseline_comparison: null,
  started_by: { kind: "account", name: "ops-lead" },
});
const FIRST = finished(21, 3, 0.915);
const ROWS: readonly RunRow[] = [
  FIRST,
  aRun("취소", {
    status: "cancelled",
    requested_at: atLocal(12, 17, 15, 40),
    started_at: atLocal(12, 17, 15, 40),
  }),
  finished(14, 3, 0.908),
  finished(7, 3, 0.904, {
    baseline_comparison: aComparison({
      common_query_count: 303,
      stages: { rerank: aDelta(0.003, 0.002) },
    }),
  }),
  BASELINE,
];

const RUNNING = aRun("도는 것", {
  requested_at: atLocal(12, 23, 9, 52),
  started_at: atLocal(12, 23, 9, 52),
});

interface SceneProps {
  readonly rows: readonly RunRow[];
  readonly baseline: RunRow | null;
  readonly active?: readonly RunRow[];
  readonly selected?: readonly string[];
}

function Scene({ rows, baseline, active = [], selected = [] }: SceneProps) {
  return (
    <AdminFrame nav={<AdminNav current="evaluations" />} account={account}>
      <EvaluationPairView
        setId={anEvaluationId("set", "사내 규정 질의")}
        setName="사내 규정 질의"
        knowledgeBaseName="전사 지식"
        queryCount={310}
        baseline={baseline}
        active={active}
        baselinePending={false}
        onStart={fn()}
        onCancel={fn()}
        runs={{
          rows,
          reading: false,
          hasMore: false,
          loadingMore: false,
          moreFailure: null,
          onMore: fn(),
          selected,
          onToggle: fn(),
          retention:
            "끝난 지 90일이 지난 평가 실행은 삭제합니다. 기준 실행과, 끝까지 돈 가장 최근 실행은 남깁니다.",
          onSetBaseline: fn(),
          onRestart: fn(),
          onDelete: fn(),
        }}
      />
    </AdminFrame>
  );
}

const meta = {
  title: "organisms/EvaluationPairView",
  parameters: { layout: "fullscreen" },
} satisfies Meta;

export default meta;
type Story = StoryObj<typeof meta>;

/** 보드 pair. 평가 하나가 돌고 있고 비교할 둘을 골랐다. */
export const Default: Story = {
  render: () => (
    <Scene rows={ROWS} baseline={BASELINE} active={[RUNNING]} selected={[FIRST.id, BASELINE.id]} />
  ),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("table", { name: "지난 평가 실행" })).toBeVisible();
    await expect(canvas.getByRole("link", { name: "비교" })).toBeVisible();
  },
};

/** 보드 pair-nobase. 기준 실행이 없는 짝. */
export const WithoutBaseline: Story = {
  render: () => (
    <Scene
      rows={[
        finished(15, 16, 0.883, { baseline_comparison: null }),
        aRun("실패", {
          status: "failed",
          failure_code: "embedding_unavailable",
          requested_at: atLocal(12, 15, 14, 2),
          started_at: atLocal(12, 15, 14, 2),
        }),
      ]}
      baseline={null}
      active={[
        aRun("대기", {
          status: "queued",
          started_at: null,
          requested_at: atLocal(12, 23, 10, 5),
        }),
      ]}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(within(canvasElement).getByText("기준 실행이 없습니다")).toBeVisible();
  },
};

/**
 * 지난 평가 실행의 줄에서 ⋯ 메뉴를 연 모습. 화면이 창보다 길면 전체를 찍는 사진이 창 높이를 바꿔 메뉴가 닫히므로, 넓은 폭의
 * 창에 다 들어오게 줄을 둘만 둔다. 좁은 폭의 사진은 같은 까닭으로 메뉴가 닫힌 모습이고, 메뉴가 열려 보이는지는 시험이 본다.
 */
export const RowMenu: Story = {
  render: () => <Scene rows={[FIRST, BASELINE]} baseline={BASELINE} />,
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const trigger = canvas.getByRole("button", { name: "12-21 03:00 실행의 동작" });
    await bringIntoView(trigger);
    await userEvent.click(trigger);
    const menu = await canvas.findByRole("menu");
    await expectMenuShown(menu);
    await expectAtTrigger(menu, trigger);
  },
};

/** 보드 run-delete. 기준 실행의 삭제 확인. */
export const DeleteBaseline: Story = {
  render: () => (
    <EvaluationRunDeleteDialog
      run={{
        startedAt: atLocal(12, 2, 14, 10),
        hitAt5: 0.901,
        mrr: 0.781,
        isBaseline: true,
      }}
      pending={false}
      failure={null}
      onConfirm={fn()}
      onClose={fn()}
    />
  ),
  play: async ({ canvasElement }) => {
    await expect(
      within(canvasElement.ownerDocument.body).getByText(/기준 실행입니다\./u),
    ).toBeVisible();
  },
};
