// 지표의 흐름 그래프가 짓는 값과 글(eval-screen 명세 "짝과 일정", 그려 둔 보드 pair, pair-drop, eval, 티켓 21). 서버의 값을
// 점, 눈금, 글로 바꾸기만 하고 요청하지 않는다. 짝 화면의 그래프와 첫 화면의 작은 그래프가 같은 규칙을 쓴다.

import type { EvaluationTrendRun, StageMetrics } from "../api/evaluations/runs";
import { runTime } from "./evaluationPairs";
import { withInstrumentParticle, withPastCopula } from "./korean";
import { monthDayTime } from "./time";

export const TREND_METRICS = [
  { id: "hit_at_5", label: "적중률@5" },
  { id: "mrr", label: "MRR" },
  { id: "recall", label: "재현율@10" },
  { id: "ndcg_at_10", label: "nDCG@10" },
  { id: "expected_document_ratio_at_10", label: "정답 문서 비율@10" },
] as const;

export type TrendMetric = (typeof TREND_METRICS)[number]["id"];
export type TrendStage = "fused" | "rerank";

/** 주소에 적은 지표. 모르는 값이면 첫 지표(적중률@5)다. */
export function trendMetricOf(value: string | null): TrendMetric {
  return TREND_METRICS.find((metric) => metric.id === value)?.id ?? "hit_at_5";
}

export function trendMetricLabel(id: TrendMetric): string {
  return TREND_METRICS.find((metric) => metric.id === id)?.label ?? "";
}

/** 끝까지 돈 실행이 모두 잰 가장 뒤 단계. 끝까지 돈 실행이 없으면 합친 뒤다. */
export function trendStage(runs: readonly EvaluationTrendRun[]): TrendStage {
  const completed = runs.filter((run) => run.status === "completed");
  return completed.length > 0 && completed.every((run) => run.rerank) ? "rerank" : "fused";
}

export function metricValue(metrics: StageMetrics | undefined, metric: TrendMetric): number | null {
  return metrics === undefined ? null : metrics[metric];
}

/** 그래프의 점 하나. 값이 없으면 `gap` 이 그 까닭의 이름이다. */
export interface TrendPoint {
  readonly id: string;
  /** 실행을 가리키는 때. */
  readonly at: string;
  readonly value: number | null;
  readonly gap: string | null;
}

const GAPS: Readonly<Partial<Record<EvaluationTrendRun["status"], string>>> = {
  failed: "실패",
  cancelled: "취소됨",
  not_started: "시작하지 않음",
};

export function trendPoints(
  runs: readonly EvaluationTrendRun[],
  stage: TrendStage,
  metric: TrendMetric,
): readonly TrendPoint[] {
  return runs.map((run) => {
    const value = metricValue(run.stages[stage], metric);
    return {
      id: run.run_id,
      at: runTime(run),
      value,
      // 끝까지 돌았어도 평가할 수 있는 질의가 없었으면 값이 없다.
      gap: value === null ? (GAPS[run.status] ?? "값 없음") : null,
    };
  });
}

export interface TrendSeries {
  readonly stage: TrendStage;
  readonly points: readonly TrendPoint[];
  /** 기준 실행의 값. 기준이 없거나 그 단계를 재지 않았으면 null 이다. */
  readonly baseline: number | null;
}

/** 그래프 하나가 그리는 것. 단계를 고르고, 그 단계의 점과 기준의 값을 낸다. */
export function trendSeries(
  runs: readonly EvaluationTrendRun[],
  baselineStages: Readonly<Record<string, StageMetrics>> | null | undefined,
  metric: TrendMetric,
): TrendSeries {
  const stage = trendStage(runs);
  return {
    stage,
    points: trendPoints(runs, stage, metric),
    baseline: metricValue(baselineStages?.[stage], metric),
  };
}

/** 값이 둘은 있어야 흐름을 그린다(보드 pair-nobase 는 끝난 평가가 하나라 그래프가 없다). */
export function hasTrend(points: readonly TrendPoint[]): boolean {
  return points.filter((point) => point.value !== null).length >= 2;
}

/** 가로축에 적는 날짜(`12-23`). */
export function dayLabels(points: readonly TrendPoint[]): readonly string[] {
  return points.map((point) => monthDayTime(point.at).slice(0, 5));
}

/** 글에서 실행을 가리키는 이름. 같은 날의 실행이 둘 이상이면 때를 붙여 가른다. */
export function pointNames(points: readonly TrendPoint[]): readonly string[] {
  const days = dayLabels(points);
  return points.map((point, index) => {
    const day = days[index] ?? "";
    return days.indexOf(day) === days.lastIndexOf(day) ? day : monthDayTime(point.at);
  });
}

export function valueText(value: number): string {
  return value.toFixed(3);
}

/** 화면 낭독기가 읽는 글. 실행마다의 날짜와 값(없으면 상태 이름)과 기준의 값이다. */
export function trendText(
  setName: string,
  metricName: string,
  points: readonly TrendPoint[],
  baseline: number | null,
): string {
  const names = pointNames(points);
  const listed = points
    .map((point, index) => {
      const found = point.value === null ? (point.gap ?? "") : valueText(point.value);
      return `${names[index] ?? ""} ${found}`;
    })
    .join(", ");
  const base = baseline === null ? "" : `. 기준 ${valueText(baseline)}`;
  return `${setName}의 ${metricName}. ${listed}${base}`;
}

/** 첫 화면의 작은 그래프를 화면 낭독기가 읽는 글. 가장 최근의 값이 기준에서 어떻게 됐는지를 말한다. */
export function sparklineText(
  setName: string,
  points: readonly TrendPoint[],
  baseline: number | null,
): string {
  const head = `${setName}의 적중률@5`;
  const found = points.findLastIndex((point) => point.value !== null);
  const point = points[found];
  if (point?.value === null || point === undefined) {
    return head;
  }
  const value = valueText(point.value);
  const day = dayLabels(points)[found] ?? "";
  const from = baseline === null ? "" : `기준 ${valueText(baseline)}에서 `;
  if (found !== points.length - 1) {
    return `${head}. ${from}${day}에 ${withPastCopula(value)}습니다`;
  }
  if (baseline === null) {
    return `${head}. 최근(${day}) ${value}입니다`;
  }
  const to = `최근(${day}) ${withInstrumentParticle(value)}`;
  const shown = valueText(baseline);
  const move = value === shown ? "그대로입니다" : value > shown ? "올랐습니다" : "내려갔습니다";
  return `${head}. ${from}${to} ${move}`;
}

export interface TrendScale {
  readonly min: number;
  readonly max: number;
  readonly ticks: readonly number[];
}

/** 눈금 사이의 후보(천분율). 눈금이 여섯 칸을 넘지 않는 첫 값을 쓴다. */
const STEPS = [20, 50, 100, 200] as const;
const MAX_INTERVALS = 6;

/** 부동소수의 끝자리를 털어 낸 천분율. */
function permille(value: number): number {
  return Math.round(value * 1_000_000) / 1000;
}

/** 값과 기준을 담는 세로 눈금. 아래로 한 칸, 위로 반 칸의 여유를 두고 눈금에 맞춘다(보드 pair, pair-drop 의 눈금). */
export function trendScale(values: readonly number[]): TrendScale {
  const low = permille(Math.min(...values));
  const high = permille(Math.max(...values));
  let step: number = STEPS[STEPS.length - 1] ?? 200;
  let from = 0;
  let to = 1000;
  for (const candidate of STEPS) {
    from = Math.max(0, Math.floor((low - candidate) / candidate) * candidate);
    to = Math.min(1000, Math.ceil((high + candidate / 2) / candidate) * candidate);
    step = candidate;
    if ((to - from) / candidate <= MAX_INTERVALS) {
      break;
    }
  }
  const ticks = Array.from(
    { length: Math.round((to - from) / step) + 1 },
    (_, index) => (from + index * step) / 1000,
  );
  return { min: from / 1000, max: to / 1000, ticks };
}

/** 작은 그래프의 세로 범위. 값의 폭이 0.02보다 좁으면 가운데를 두고 0.02로 넓힌다(보드 eval). */
export function sparklineDomain(values: readonly number[]): readonly [number, number] {
  const low = Math.min(...values);
  const high = Math.max(...values);
  // 모자란 폭만 양쪽에 더한다. 가운데에서 다시 계산하면 끝이 `0.6000000000000001` 처럼 값에서 어긋나, 그 끝에 놓인 기준의
  // 점선을 Recharts 가 범위 밖으로 보고 버린다.
  const pad = Math.max(0, 0.02 - (high - low)) / 2;
  return [low - pad, high + pad];
}

/** 날짜 하나가 차지하는 폭(12px 고정폭 글자 다섯과 사이). */
const TICK_WIDTH = 44;

/** 가로축에 날짜를 적을 점. 겹치지 않는 간격으로 마지막 점부터 거슬러 고른다. */
export function tickIndexes(count: number, plotWidth: number): readonly number[] {
  const slot = count > 1 ? plotWidth / (count - 1) : plotWidth;
  const every = Math.max(1, Math.ceil(TICK_WIDTH / Math.max(slot, 1)));
  return Array.from({ length: count }, (_, index) => index).filter(
    (index) => (count - 1 - index) % every === 0,
  );
}
