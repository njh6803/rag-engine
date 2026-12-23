"use client";

// 평가 지표의 흐름을 Chart.js 와 react-chartjs-2 로 그린다. 선 둘(적중률@5, MRR), 기준값 가로선 하나, 점에 올리면 뜨는 말풍선.
// - Chart.js 는 canvas 에 그려 CSS 변수(var(--accent))를 읽지 못한다. 색은 글자 값으로 받아야 해서 `colors` 를 따로 받는다.
//   실제 화면에서는 getComputedStyle 로 변수를 풀어 넘기고, 테마나 모드가 바뀌면 다시 풀어야 한다.
// - 기준값 가로선은 Chart.js 본체에 없어(chartjs-plugin-annotation 이 따로 있다) 값이 고른 데이터 묶음 하나로 그린다.
// any, 타입 단언, `!` 를 쓰지 않는다.
import {
  CategoryScale,
  Chart as ChartJS,
  LinearScale,
  LineElement,
  PointElement,
  Tooltip,
  type ChartData,
  type ChartOptions,
} from "chart.js";
import type { ReactNode } from "react";
import { Line } from "react-chartjs-2";
import type { EvalTrendChartProps } from "./sample.ts";

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, Tooltip);

export interface TrendColors {
  readonly hitRate5: string;
  readonly mrr: string;
  readonly baseline: string;
  readonly grid: string;
  readonly text: string;
}

/** 프로브의 기본 색. 디자인 토큰 녹청 라이트의 accent, info, warning, border, text-muted 값이다. */
export const DEFAULT_COLORS: TrendColors = {
  hitRate5: "#056868",
  mrr: "#0859ac",
  baseline: "#7f4f00",
  grid: "#e1e5e8",
  text: "#606466",
};

const METRIC = new Intl.NumberFormat("ko-KR", {
  minimumFractionDigits: 3,
  maximumFractionDigits: 3,
});

export function EvalTrendChart({
  points,
  baseline,
  width,
  height,
  colors = DEFAULT_COLORS,
}: EvalTrendChartProps & { readonly colors?: TrendColors }): ReactNode {
  const data: ChartData<"line", number[], string> = {
    labels: points.map((point) => point.ranAt),
    datasets: [
      {
        label: "적중률@5",
        data: points.map((point) => point.hitRate5),
        borderColor: colors.hitRate5,
        backgroundColor: colors.hitRate5,
        pointRadius: 3,
      },
      {
        label: "MRR",
        data: points.map((point) => point.mrr),
        borderColor: colors.mrr,
        backgroundColor: colors.mrr,
        pointRadius: 3,
      },
      {
        label: "기준",
        data: points.map(() => baseline),
        borderColor: colors.baseline,
        borderDash: [4, 4],
        pointRadius: 0,
        pointHitRadius: 0,
      },
    ],
  };
  const options: ChartOptions<"line"> = {
    responsive: false,
    animation: false,
    interaction: { mode: "index", intersect: false },
    scales: {
      x: { grid: { display: false }, ticks: { color: colors.text } },
      y: { min: 0, max: 1, grid: { color: colors.grid }, ticks: { color: colors.text } },
    },
    plugins: {
      tooltip: {
        callbacks: {
          label: (item) => {
            const value = item.parsed.y;
            return `${item.dataset.label ?? ""}: ${value === null ? "-" : METRIC.format(value)}`;
          },
        },
      },
    },
  };
  return (
    <Line
      data={data}
      options={options}
      width={width}
      height={height}
      role="img"
      aria-label="검색 평가 지표의 흐름"
      fallbackContent={<p>평가를 돌린 날마다의 적중률@5 와 MRR, 그리고 기준값</p>}
    />
  );
}
