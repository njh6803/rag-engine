"use client";

// 평가 지표의 흐름을 visx 로 그린다. 선 둘(적중률@5, MRR), 기준값 가로선 하나, 점에 올리거나 포커스하면 뜨는 말풍선.
// visx 는 축, 선, 눈금 계산만 주고 나머지 SVG 는 직접 쓴다. 색은 디자인 토큰의 CSS 변수를 SVG 속성에 그대로 넣는다.
// any, 타입 단언, `!` 를 쓰지 않는다.
import { AxisBottom, AxisLeft } from "@visx/axis";
import { Group } from "@visx/group";
import { scaleLinear, scalePoint } from "@visx/scale";
import { Line, LinePath } from "@visx/shape";
import { Tooltip, useTooltip } from "@visx/tooltip";
import type { ReactNode } from "react";
import type { EvalPoint, EvalTrendChartProps } from "./sample.ts";

const MARGIN = { top: 16, right: 24, bottom: 32, left: 40 } as const;

const METRIC = new Intl.NumberFormat("ko-KR", {
  minimumFractionDigits: 3,
  maximumFractionDigits: 3,
});

function describe(point: EvalPoint): string {
  return `${point.ranAt} 적중률@5 ${METRIC.format(point.hitRate5)}, MRR ${METRIC.format(point.mrr)}`;
}

export function EvalTrendChart({
  points,
  baseline,
  width,
  height,
}: EvalTrendChartProps): ReactNode {
  const { tooltipOpen, tooltipData, tooltipLeft, tooltipTop, showTooltip, hideTooltip } =
    useTooltip<EvalPoint>();
  const innerWidth = width - MARGIN.left - MARGIN.right;
  const innerHeight = height - MARGIN.top - MARGIN.bottom;
  const x = scalePoint<string>({
    domain: points.map((point) => point.ranAt),
    range: [0, innerWidth],
  });
  const y = scaleLinear<number>({ domain: [0, 1], range: [innerHeight, 0] });
  const xOf = (point: EvalPoint): number => x(point.ranAt) ?? 0;
  // LinePath 의 data 는 바꿀 수 있는 배열(Datum[])만 받아 읽기 전용 배열을 복사해 넘긴다.
  const data = [...points];
  const step = x.step();
  const show = (point: EvalPoint): void => {
    showTooltip({
      tooltipData: point,
      tooltipLeft: MARGIN.left + xOf(point),
      tooltipTop: MARGIN.top + y(point.hitRate5),
    });
  };

  return (
    <div className="relative" style={{ width, height }}>
      <svg width={width} height={height} role="group" aria-label="검색 평가 지표의 흐름">
        <Group left={MARGIN.left} top={MARGIN.top}>
          <AxisLeft
            scale={y}
            numTicks={5}
            stroke="var(--border-control)"
            tickStroke="var(--border-control)"
            tickLabelProps={{
              fill: "var(--text-muted)",
              fontSize: 12,
              textAnchor: "end",
              dx: "-0.25em",
              dy: "0.25em",
            }}
          />
          <AxisBottom
            scale={x}
            top={innerHeight}
            stroke="var(--border-control)"
            tickStroke="var(--border-control)"
            tickLabelProps={{ fill: "var(--text-muted)", fontSize: 12, textAnchor: "middle" }}
          />
          <Line
            from={{ x: 0, y: y(baseline) }}
            to={{ x: innerWidth, y: y(baseline) }}
            stroke="var(--warning)"
            strokeDasharray="4 4"
          />
          <LinePath
            data={data}
            x={xOf}
            y={(point) => y(point.hitRate5)}
            stroke="var(--accent)"
            strokeWidth={2}
          />
          <LinePath
            data={data}
            x={xOf}
            y={(point) => y(point.mrr)}
            stroke="var(--info)"
            strokeWidth={2}
          />
          {points.map((point) => (
            <g key={point.ranAt}>
              <circle cx={xOf(point)} cy={y(point.hitRate5)} r={3} fill="var(--accent)" />
              <circle cx={xOf(point)} cy={y(point.mrr)} r={3} fill="var(--info)" />
              <rect
                x={xOf(point) - step / 2}
                y={0}
                width={step}
                height={innerHeight}
                fill="transparent"
                role="img"
                tabIndex={0}
                aria-label={describe(point)}
                onMouseEnter={() => {
                  show(point);
                }}
                onFocus={() => {
                  show(point);
                }}
                onMouseLeave={hideTooltip}
                onBlur={hideTooltip}
              />
            </g>
          ))}
        </Group>
      </svg>
      {tooltipOpen && tooltipData !== undefined ? (
        <Tooltip
          left={tooltipLeft}
          top={tooltipTop}
          unstyled
          applyPositionStyle
          className="rounded-m border border-border bg-bg-raised p-3 text-small text-text"
        >
          <p>{tooltipData.ranAt}</p>
          <p>적중률@5: {METRIC.format(tooltipData.hitRate5)}</p>
          <p>MRR: {METRIC.format(tooltipData.mrr)}</p>
        </Tooltip>
      ) : null}
    </div>
  );
}
