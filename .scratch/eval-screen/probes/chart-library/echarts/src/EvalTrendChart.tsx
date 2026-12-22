"use client";

// 평가 지표의 흐름을 Apache ECharts 와 echarts-for-react 로 그린다. 선 둘(적중률@5, MRR), 기준값 가로선 하나(markLine),
// 점에 올리면 뜨는 말풍선. 쓰는 조각만 등록해 묶음을 줄이고(echarts/core), 그리는 방식은 SVG 를 고른다.
// 색에 CSS 변수(var(--accent))를 넣어 본다. ECharts 가 그 글자를 그대로 내는지는 render.tsx 가 본다.
// any, 타입 단언, `!` 를 쓰지 않는다. 다만 감싸개의 option 칸은 타입이 any 라 감싸개는 설정을 검사하지 않는다.
import { LineChart, type LineSeriesOption } from "echarts/charts";
import {
  GridComponent,
  MarkLineComponent,
  TooltipComponent,
  type GridComponentOption,
  type MarkLineComponentOption,
  type TooltipComponentOption,
} from "echarts/components";
import * as echarts from "echarts/core";
import { SVGRenderer } from "echarts/renderers";
import ReactEChartsCore from "echarts-for-react/lib/core";
import type { ReactNode } from "react";
import type { EvalPoint, EvalTrendChartProps } from "./sample.ts";

echarts.use([LineChart, GridComponent, TooltipComponent, MarkLineComponent, SVGRenderer]);

export type TrendOption = echarts.ComposeOption<
  LineSeriesOption | GridComponentOption | TooltipComponentOption | MarkLineComponentOption
>;

const METRIC = new Intl.NumberFormat("ko-KR", {
  minimumFractionDigits: 3,
  maximumFractionDigits: 3,
});

export function trendOption(points: readonly EvalPoint[], baseline: number): TrendOption {
  return {
    animation: false,
    grid: { left: 40, right: 24, top: 16, bottom: 32 },
    tooltip: {
      trigger: "axis",
      valueFormatter: (value) => (typeof value === "number" ? METRIC.format(value) : "-"),
    },
    xAxis: {
      type: "category",
      data: points.map((point) => point.ranAt),
      axisLine: { lineStyle: { color: "var(--border-control)" } },
      axisLabel: { color: "var(--text-muted)" },
    },
    yAxis: {
      type: "value",
      min: 0,
      max: 1,
      splitLine: { lineStyle: { color: "var(--border)" } },
      axisLabel: { color: "var(--text-muted)" },
    },
    series: [
      {
        type: "line",
        name: "적중률@5",
        data: points.map((point) => point.hitRate5),
        lineStyle: { color: "var(--accent)" },
        itemStyle: { color: "var(--accent)" },
        markLine: {
          silent: true,
          symbol: "none",
          lineStyle: { color: "var(--warning)", type: "dashed" },
          label: { formatter: "기준" },
          data: [{ yAxis: baseline }],
        },
      },
      {
        type: "line",
        name: "MRR",
        data: points.map((point) => point.mrr),
        lineStyle: { color: "var(--info)" },
        itemStyle: { color: "var(--info)" },
      },
    ],
  };
}

export function EvalTrendChart({
  points,
  baseline,
  width,
  height,
}: EvalTrendChartProps): ReactNode {
  return (
    <ReactEChartsCore
      echarts={echarts}
      option={trendOption(points, baseline)}
      notMerge
      opts={{ renderer: "svg", width, height }}
      style={{ width, height }}
      role="img"
      aria-label="검색 평가 지표의 흐름"
    />
  );
}
