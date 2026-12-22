"use client";

// 평가 지표의 흐름을 Recharts 로 그린다. 선 둘(적중률@5, MRR), 기준값 가로선 하나, 점에 올리면 뜨는 말풍선.
// 색은 디자인 토큰의 CSS 변수(var(--accent) 등)를 SVG 속성에 그대로 넣는다. any, 타입 단언, `!` 를 쓰지 않는다.
import type { ReactNode } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  Tooltip,
  XAxis,
  YAxis,
  type TooltipContentProps,
} from "recharts";
import type { EvalPoint, EvalTrendChartProps } from "./sample.ts";

const METRIC = new Intl.NumberFormat("ko-KR", {
  minimumFractionDigits: 3,
  maximumFractionDigits: 3,
});

function TrendTooltip({ active, label, payload }: TooltipContentProps): ReactNode {
  if (!active || payload.length === 0) {
    return null;
  }
  return (
    <div className="rounded-m border border-border bg-bg-raised p-3 text-small text-text">
      <p>{label}</p>
      <ul>
        {payload.map((entry) => (
          <li key={entry.graphicalItemId}>
            {entry.name}: {typeof entry.value === "number" ? METRIC.format(entry.value) : "-"}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function EvalTrendChart({
  points,
  baseline,
  width,
  height,
}: EvalTrendChartProps): ReactNode {
  return (
    <LineChart<EvalPoint>
      width={width}
      height={height}
      data={points}
      accessibilityLayer
      title="검색 평가 지표의 흐름"
      desc="평가를 돌린 날마다의 적중률@5 와 MRR, 그리고 기준값"
    >
      <CartesianGrid stroke="var(--border)" vertical={false} />
      <XAxis
        dataKey="ranAt"
        stroke="var(--border-control)"
        tick={{ fill: "var(--text-muted)", fontSize: 12 }}
      />
      <YAxis
        domain={[0, 1]}
        stroke="var(--border-control)"
        tick={{ fill: "var(--text-muted)", fontSize: 12 }}
      />
      <Tooltip content={TrendTooltip} isAnimationActive={false} />
      <ReferenceLine
        y={baseline}
        stroke="var(--warning)"
        strokeDasharray="4 4"
        label={{ value: "기준", position: "insideTopRight", fill: "var(--text-muted)" }}
      />
      <Line
        type="linear"
        dataKey="hitRate5"
        name="적중률@5"
        stroke="var(--accent)"
        strokeWidth={2}
        dot={{ r: 3 }}
        isAnimationActive={false}
      />
      <Line
        type="linear"
        dataKey="mrr"
        name="MRR"
        stroke="var(--info)"
        strokeWidth={2}
        dot={{ r: 3 }}
        isAnimationActive={false}
      />
    </LineChart>
  );
}
