// 짝 화면의 "지표의 흐름"(eval-screen 명세 "짝과 일정", 그려 둔 보드 pair, pair-drop, 티켓 21). 최근 끝난 실행의 고른 지표를
// 선 그래프로 보이고 기준 실행의 값을 점선으로 놓는다. 값이 둘이 안 되면 흐름이 없어 그리지 않는다(보드 pair-nobase).
// 서버 요청은 모르고 처리기로 받는다.

import { useId } from "react";
import type { EvaluationTrendRun, RunRow } from "../../api/evaluations/runs";
import { stageName } from "../../format/evaluationRuns";
import {
  hasTrend,
  TREND_METRICS,
  type TrendMetric,
  trendMetricLabel,
  trendMetricOf,
  trendSeries,
  trendText,
} from "../../format/evaluationTrend";
import { Tabs, tabIdOf } from "../molecules/Tabs";
import { TrendChart } from "../molecules/TrendChart";

export interface PairTrendProps {
  /** 최근의 끝난 실행. 오래된 것이 앞이다. */
  readonly runs: readonly EvaluationTrendRun[];
  readonly metric: TrendMetric;
  readonly onMetric: (metric: TrendMetric) => void;
}

export function EvaluationPairTrend({
  setName,
  baseline,
  runs,
  metric,
  onMetric,
}: PairTrendProps & {
  readonly setName: string;
  /** 기준 실행. 정하지 않았으면 null 이다. */
  readonly baseline: RunRow | null | undefined;
}) {
  const headingId = useId();
  const {
    stage,
    points,
    baseline: baselineValue,
  } = trendSeries(runs, baseline?.metrics?.stages, metric);
  if (!hasTrend(points)) {
    return null;
  }
  const note =
    baseline === null || baseline === undefined
      ? ""
      : baselineValue === null
        ? " 기준 실행은 이 단계를 재지 않아 점선이 없습니다."
        : " 점선은 기준 실행입니다.";
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-3">
      <div className="flex flex-col gap-1">
        <h2 id={headingId} className="text-body font-semibold">
          지표의 흐름
        </h2>
        <p className="text-small text-text-muted">{`${stageName(stage)}의 값입니다.${note}`}</p>
      </div>
      <div className="flex flex-col overflow-hidden rounded-l border border-border bg-bg-raised">
        <Tabs
          label="그래프의 지표"
          tabs={TREND_METRICS}
          current={metric}
          onSelect={(id) => {
            onMetric(trendMetricOf(id));
          }}
          scroll
        />
        <div role="tabpanel" aria-labelledby={tabIdOf(metric)} className="p-4">
          <div
            role="region"
            aria-label="지표의 흐름 그래프"
            tabIndex={0}
            className="overflow-x-auto focus-visible:outline-2 focus-visible:outline-focus-ring"
          >
            <TrendChart
              points={points}
              baseline={baselineValue}
              text={trendText(setName, trendMetricLabel(metric), points, baselineValue)}
            />
          </div>
        </div>
      </div>
    </section>
  );
}
