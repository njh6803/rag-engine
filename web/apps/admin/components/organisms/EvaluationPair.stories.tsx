// 짝 하나의 화면 견본(보드 pair, pair-nobase, pair-drop, run-delete). 틀(AdminFrame) 안에서 그린다. 좁은 폭은 사진 비교가 창 폭을 줄여
// 찍는다. 삭제 확인 창도 여기서 그린다.
import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import { expect, fn, userEvent, waitFor, within } from "storybook/test";
import type { EvaluationSchedule } from "../../api/evaluations/schedules";
import type { EvaluationTrendRun, RunRow } from "../../api/evaluations/runs";
import { retentionSentence } from "../../format/evaluationPairs";
import { dropAlert } from "../../format/evaluationSchedules";
import type { TrendMetric } from "../../format/evaluationTrend";
import { aDropItem, aSchedule } from "../../testing/evaluationSchedules";
import {
  aComparison,
  aDelta,
  aFinishedRun,
  aRun,
  aStage,
  aTrendRun,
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

/** 그래프에 드는 끝난 실행 하나. 값이 null 이면 그 상태로 끝나지 못한 것이다. */
function point(
  day: number,
  value: number | null,
  status: EvaluationTrendRun["status"] = "completed",
  stage: "fused" | "rerank" = "rerank",
): EvaluationTrendRun {
  const measured = (of: "fused" | "rerank") => (stage === of ? value : null);
  return aTrendRun(`흐름 ${String(day)}일`, {
    at: atLocal(12, day, 4, 0),
    status,
    fused: stage === "rerank" && value !== null ? value - 0.06 : measured("fused"),
    rerank: measured("rerank"),
  });
}

/** 보드 pair 의 값 넷에 취소된 실행 하나를 더한 흐름. 그 자리가 비어 선이 끊긴다(명세: 값이 없는 실행). */
const TREND: readonly EvaluationTrendRun[] = [
  point(2, 0.901),
  point(7, 0.904),
  point(14, 0.908),
  point(17, null, "cancelled"),
  point(21, 0.915),
];

interface SceneProps {
  readonly rows: readonly RunRow[];
  readonly trend?: readonly EvaluationTrendRun[];
  readonly baseline: RunRow | null;
  readonly active?: readonly RunRow[];
  readonly selected?: readonly RunRow[];
  readonly schedule?: EvaluationSchedule | null;
  readonly drop?: Parameters<typeof EvaluationPairView>[0]["drop"];
}

function Scene({
  rows,
  trend = TREND,
  baseline,
  active = [],
  selected = [],
  schedule = aSchedule(),
  drop = null,
}: SceneProps) {
  const [metric, setMetric] = useState<TrendMetric>("hit_at_5");
  return (
    <AdminFrame
      nav={<AdminNav current="evaluations" evaluationWarning={drop !== null} />}
      account={account}
    >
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
        trend={{ runs: trend, metric, onMetric: setMetric }}
        drop={drop}
        schedule={schedule}
        incomparable={false}
        toggling={false}
        toggleFailure={null}
        onToggleSchedule={fn()}
        onCreateSchedule={fn()}
        onEditSchedule={fn()}
        runs={{
          rows,
          reading: false,
          hasMore: false,
          loadingMore: false,
          moreFailure: null,
          onMore: fn(),
          selected,
          onToggle: fn(),
          retention: retentionSentence(90, schedule),
          droppedRunId: drop?.runId ?? null,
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
    <Scene rows={ROWS} baseline={BASELINE} active={[RUNNING]} selected={[FIRST, BASELINE]} />
  ),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("table", { name: "지난 평가 실행" })).toBeVisible();
    await expect(canvas.getByRole("link", { name: "비교" })).toBeVisible();
    const chart = canvas.getByRole("group", { name: /^사내 규정 질의의 적중률@5\./u });
    // 기준의 점선과, 값이 없는 실행의 상태 이름이 그려진다.
    await expect(chart.querySelector('line[stroke-dasharray="4 4"]')).not.toBeNull();
    await expect(within(chart).getByText("취소됨")).toBeInTheDocument();
  },
};

/** 지표를 바꾸면 그래프가 그 지표를 그린다. 누른 탭에 초점 테두리가 남아 사진으로 찍지 않는다. */
export const MetricSwitched: Story = {
  tags: ["judgment"],
  render: () => <Scene rows={ROWS} baseline={BASELINE} />,
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(canvas.getByRole("tab", { name: "MRR" }));
    const chart = canvas.getByRole("group", { name: /^사내 규정 질의의 MRR\./u });
    await expect(within(chart).getByText("기준 0.781")).toBeInTheDocument();
    // 점에 올리면 그 실행의 날짜와 값이 말풍선에 뜬다.
    const surface = chart.querySelector(".recharts-surface");
    if (surface === null) {
      throw new Error("그래프가 그려지지 않았다");
    }
    const { left, top, height } = surface.getBoundingClientRect();
    await userEvent.pointer({
      target: surface,
      coords: { clientX: left + 56, clientY: top + height / 2 },
    });
    await waitFor(() => expect(chart).toHaveTextContent("12-02 0.781"));
  },
};

/** 키보드만으로 그래프의 값을 읽는다. 초점 테두리가 보이고 좌우 화살표가 실행을 옮긴다. 초점 모양이라 사진으로 찍지 않는다. */
export const Keyboard: Story = {
  tags: ["judgment"],
  render: () => <Scene rows={ROWS} baseline={BASELINE} />,
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const chart = canvas.getByRole("group", { name: /^사내 규정 질의의 적중률@5\./u });
    const surface = within(chart).getByRole("application");
    canvas.getByRole("tab", { name: "적중률@5" }).focus();
    // 그래프를 감싼 가로로 미는 영역이 먼저 초점을 받고, 한 번 더 누르면 그래프로 들어간다.
    await userEvent.tab();
    await userEvent.tab();
    await expect(surface).toHaveFocus();
    await expect(getComputedStyle(surface).outlineStyle).toBe("solid");
    await waitFor(() => expect(chart).toHaveTextContent("12-02 0.901"));
    await userEvent.keyboard("{ArrowRight}");
    await waitFor(() => expect(chart).toHaveTextContent("12-07 0.904"));
  },
};

/** 모든 실행이 1.000 이다. 기준과 이번의 이름표가 눈금의 맨 위에서 겹치지 않는다. */
export const Perfect: Story = {
  render: () => (
    <Scene
      rows={[FIRST, BASELINE]}
      baseline={{
        ...BASELINE,
        metrics: { stages: { rerank: aStage(1, 1) }, styles: {}, tags: {}, untagged: {} },
      }}
      trend={[point(2, 1), point(7, 1), point(14, 1)]}
    />
  ),
  play: async ({ canvasElement }) => {
    const chart = within(canvasElement).getByRole("group");
    await expect(within(chart).getByText("이번 1.000")).toBeInTheDocument();
  },
};

/** 실행 30개. 점 사이가 좁아 날짜는 건너뛰어 적고 상태 이름은 눕혀 적는다. 값이 없는 실행이 이어진다. */
export const Crowded: Story = {
  render: () => (
    <Scene
      rows={[FIRST, BASELINE]}
      baseline={BASELINE}
      trend={Array.from({ length: 30 }, (_, index) => {
        const day = index + 1;
        if (day === 9 || day === 10) {
          return point(day, null, "failed");
        }
        return day === 20 ? point(day, null, "not_started") : point(day, 0.88 + (day % 5) / 100);
      })}
    />
  ),
  play: async ({ canvasElement }) => {
    const chart = within(canvasElement).getByRole("group");
    await expect(within(chart).getAllByText("실패")).toHaveLength(2);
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
      schedule={null}
      // 끝난 평가가 하나뿐이라 흐름을 그리지 않는다.
      trend={[point(14, null, "failed"), point(15, 0.883)]}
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
    await expect(within(canvasElement).queryByRole("heading", { name: "지표의 흐름" })).toBeNull();
  },
};

/** 합친 뒤 단계까지만 매일 04:00 에 돈 실행. `metrics` 는 그 단계의 두 값이다. */
function daily(day: number, hitAt5: number, mrr: number): RunRow {
  return finished(day, 4, hitAt5, {
    rerank: false,
    started_by: { kind: "schedule", name: "0 4 * * *" },
    metrics: {
      ...aFinishedRun({ rerank: false }).metrics,
      styles: {},
      tags: {},
      untagged: {},
      stages: { fused: aStage(hitAt5, mrr) },
    },
    baseline_comparison: aComparison({
      common_query_count: 82,
      stages: { fused: aDelta(hitAt5 - 0.854, mrr - 0.712) },
    }),
  });
}

const DROPPED = daily(23, 0.805, 0.668);
const DROP_ITEM = aDropItem();
const DROP_ALERT = dropAlert(DROP_ITEM, {
  run: DROPPED,
  schedule: aSchedule({ rerank: false }),
});

/** 합친 뒤 단계로 견주는 짝의 기준 실행. 그래프의 기준선이 그 단계의 값이다. */
const FUSED_BASELINE: RunRow = {
  ...BASELINE,
  rerank: false,
  metrics: { stages: { fused: aStage(0.854, 0.712) }, styles: {}, tags: {}, untagged: {} },
};

/** 보드 pair-drop. 일정으로 돈 평가가 떨어졌고, 앞 평가가 대기 중이라 시작하지 않은 회차가 있다. */
export const Dropped: Story = {
  render: () => (
    <Scene
      rows={[
        DROPPED,
        daily(22, 0.866, 0.716),
        aRun("시작하지 않음", {
          status: "not_started",
          not_started_reason: "queued",
          started_at: null,
          requested_at: atLocal(12, 19, 4, 0),
          finished_at: atLocal(12, 19, 4, 0),
          started_by: { kind: "schedule", name: "0 4 * * *" },
        }),
        FUSED_BASELINE,
      ]}
      baseline={FUSED_BASELINE}
      trend={[
        point(16, 0.854, "completed", "fused"),
        point(17, 0.866, "completed", "fused"),
        point(18, 0.854, "completed", "fused"),
        point(19, null, "not_started", "fused"),
        point(20, 0.854, "completed", "fused"),
        point(21, 0.854, "completed", "fused"),
        point(22, 0.866, "completed", "fused"),
        point(23, 0.805, "completed", "fused"),
      ]}
      schedule={aSchedule({
        schedule: "0 4 * * *",
        rerank: false,
        next_run_at: atLocal(12, 24, 4, 0),
      })}
      drop={
        DROP_ALERT === null
          ? null
          : { ...DROP_ALERT, runId: DROPPED.id, baselineRunId: FUSED_BASELINE.id }
      }
    />
  ),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByRole("link", { name: "기준과 비교" })).toBeVisible();
    await expect(canvas.getByText("앞 평가가 대기 중이었습니다")).toBeVisible();
    await expect(canvas.getByText("떨어짐")).toBeVisible();
    const chart = canvas.getByRole("group", { name: /^사내 규정 질의의 적중률@5\./u });
    await expect(within(chart).getByText("시작하지 않음")).toBeInTheDocument();
    await expect(within(chart).getByText("이번 0.805")).toBeInTheDocument();
  },
};

/** 꺼진 일정. "꺼짐"과 "다음 실행 없음"이 선다. */
export const ScheduleOff: Story = {
  render: () => (
    <Scene
      rows={[BASELINE]}
      baseline={BASELINE}
      schedule={aSchedule({ enabled: false, next_run_at: null })}
    />
  ),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(canvas.getByText("꺼짐")).toBeVisible();
    await expect(canvas.getByText("다음 실행 없음")).toBeVisible();
  },
};

/**
 * 지난 평가 실행의 줄에서 ⋯ 메뉴를 연 모습. 화면이 창보다 길면 전체를 찍는 사진이 창 높이를 바꿔 메뉴가 닫히므로, 넓은 폭의
 * 창에 다 들어오게 줄을 둘만 둔다. 좁은 폭의 사진은 같은 까닭으로 메뉴가 닫힌 모습이고, 메뉴가 열려 보이는지는 시험이 본다.
 */
export const RowMenu: Story = {
  render: () => <Scene rows={[FIRST, BASELINE]} trend={[]} baseline={BASELINE} schedule={null} />,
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
