// 지표의 흐름 그래프(eval-screen 명세 "짝과 일정", ADR 0036 "그래프 라이브러리", 그려 둔 보드 pair, pair-drop, eval, 티켓 21).
// Recharts 를 부르는 곳은 이 파일뿐이다(eslint.config.mjs 가 다른 곳의 import 를 막는다). 쓰는 쪽은 점과 글만 넘긴다.
// - 움직임은 끈다. 사진 비교가 흔들리지 않게 한다.
// - 말풍선의 원본 데이터(payload)는 타입이 any 라 읽지 않고, 가로 자리의 번호로 우리가 가진 점을 찾는다(원칙 II).
// - 화면 낭독기는 날짜와 값이 다 든 글 하나를 읽는다. 큰 그래프는 묶음(`group`)의 이름으로, 작은 그래프는 그림(`img`)의
//   이름으로 단다. 큰 그래프는 키보드 탐색(accessibilityLayer)을 켜서 초점을 두면 말풍선이 뜨고 좌우 화살표로 옮긴다.
//   마우스로 누르는 것은 초점을 옮기지 않는다. 옮기면 마우스를 뗀 뒤에도 첫 점의 말풍선이 남는다.
// - `data-chart-library` 는 스토리 시험의 class 판정이 Recharts 의 class 를 받는 범위다. 화면에서는 이 부품만 둔다(판정
//   스토리가 그 범위를 흉내 낸다).
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceDot,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  usePlotArea,
  XAxis,
  YAxis,
} from "recharts";
import {
  dayLabels,
  pointNames,
  sparklineDomain,
  tickIndexes,
  trendScale,
  type TrendPoint,
  type TrendScale,
  valueText,
} from "../../format/evaluationTrend";

const HEIGHT = 220;
const WIDTH = 976;
/** 그림이 눌리지 않는 가장 좁은 폭. 이보다 좁은 칸에서는 옆으로 민다. */
const MIN_WIDTH = 640;
const MARGIN = { top: 16, right: 96, bottom: 0, left: 0 };
const Y_WIDTH = 52;
const X_HEIGHT = 32;
/** 세로 눈금 사이를 그리는 높이. 이름표 둘이 겹치는지 값의 차이를 화면 거리로 바꿔 본다. */
const PLOT_HEIGHT = HEIGHT - MARGIN.top - X_HEIGHT;
/** 이름표 두 줄이 겹치지 않는 거리. */
const LABEL_GAP = 16;
/** 상태 이름을 눕히지 않고 적을 수 있는 점 사이의 거리. */
const FLAT_NAME_SLOT = 84;

const MUTED = "var(--text-muted)";
const TEXT = { fill: MUTED, fontSize: 12 };
const MONO = { ...TEXT, fontFamily: "var(--mono)" };

/** 가로축의 날짜 하나. 겹치는 자리는 비운다. */
function DayTick({
  x,
  y,
  index,
  labels,
}: {
  readonly x: number;
  readonly y: number;
  readonly index: number;
  readonly labels: readonly string[];
}) {
  const plot = usePlotArea();
  const shown = tickIndexes(labels.length, plot?.width ?? WIDTH);
  return shown.includes(index) ? (
    <text x={x} y={y} dy={14} textAnchor="middle" {...MONO}>
      {labels[index]}
    </text>
  ) : (
    <g />
  );
}

/**
 * 값이 없는 실행의 상태 이름. 점 사이가 좁으면 눕혀 적어 이웃과 겹치지 않게 한다. 자리는 첫 점과 마지막 점이 그림 영역의 양
 * 끝에 놓이는 것(여백 없음)으로 계산한다. 라벨이 받는 상자(viewBox)의 타입은 any 가 섞여 있어 읽지 않는다(원칙 II).
 */
function GapName({
  index,
  count,
  name,
}: {
  readonly index: number;
  readonly count: number;
  readonly name: string | null;
}) {
  const plot = usePlotArea();
  if (plot === undefined) {
    return null;
  }
  const slot = plot.width / Math.max(count - 1, 1);
  const x = plot.x + slot * index;
  const bottom = plot.y + plot.height;
  return slot >= FLAT_NAME_SLOT ? (
    <text x={x} y={bottom - 8} textAnchor="middle" {...TEXT}>
      {name}
    </text>
  ) : (
    <text transform={`translate(${String(x + 4)} ${String(bottom - 10)}) rotate(-90)`} {...TEXT}>
      {name}
    </text>
  );
}

/**
 * "이번" 이름표가 "기준" 이름표와 겹칠 때 옮길 거리(아래가 양수). 값이 기준 이상이면 위로, 아니면 아래로 옮기되, 위에
 * 자리가 없으면(기준이 눈금의 맨 위) 아래로 옮긴다.
 */
function lastLabelShift(last: number, baseline: number, scale: TrendScale): number {
  const place = (value: number) =>
    MARGIN.top + ((scale.max - value) / (scale.max - scale.min)) * PLOT_HEIGHT;
  const own = place(last);
  const base = place(baseline);
  if (Math.abs(own - base) >= LABEL_GAP) {
    return 0;
  }
  const above = base - LABEL_GAP;
  const target = last >= baseline && above >= LABEL_GAP / 2 ? above : base + LABEL_GAP;
  return target - own;
}

interface TrendChartProps {
  readonly points: readonly TrendPoint[];
  /** 기준 실행의 값. 기준이 없거나 그 단계를 재지 않았으면 null 이다. */
  readonly baseline: number | null;
  /** 화면 낭독기가 읽는 글. */
  readonly text: string;
}

export function TrendChart({ points, baseline, text }: TrendChartProps) {
  const values = points.flatMap((point) => (point.value === null ? [] : [point.value]));
  const scale = trendScale(baseline === null ? values : [...values, baseline]);
  const days = dayLabels(points);
  const names = pointNames(points);
  const rows = points.map((point, index) => ({ index, value: point.value }));
  const last = points.at(-1)?.value ?? null;
  const lift = baseline === null || last === null ? 0 : lastLabelShift(last, baseline, scale);
  return (
    <div data-chart-library="recharts" role="group" aria-label={text}>
      <ResponsiveContainer
        width="100%"
        height={HEIGHT}
        minWidth={MIN_WIDTH}
        initialDimension={{ width: WIDTH, height: HEIGHT }}
      >
        <LineChart
          data={rows}
          margin={MARGIN}
          aria-label="좌우 화살표 키로 실행을 옮긴다"
          onMouseDown={(_, event) => {
            event.preventDefault();
          }}
        >
          <CartesianGrid stroke="var(--border)" vertical={false} />
          <XAxis
            dataKey="index"
            height={X_HEIGHT}
            interval={0}
            axisLine={false}
            tickLine={false}
            tick={({ x, y, index }) => (
              <DayTick x={Number(x)} y={Number(y)} index={index} labels={days} />
            )}
          />
          <YAxis
            width={Y_WIDTH}
            domain={[scale.min, scale.max]}
            ticks={[...scale.ticks]}
            interval={0}
            axisLine={false}
            tickLine={false}
            tick={MONO}
            tickFormatter={(value: number) => value.toFixed(2)}
          />
          <Tooltip
            isAnimationActive={false}
            // 값이 없는 실행에도 말풍선을 띄워 상태 이름을 보인다. 켜 두면 Recharts 가 빈 값의 말풍선을 숨긴다.
            filterNull={false}
            cursor={{ stroke: "var(--border-control)" }}
            content={({ active, label }) => {
              const found = points[Number(label)];
              if (!active || found === undefined) {
                return null;
              }
              return (
                <div
                  role="status"
                  className="rounded-m border border-border bg-bg-raised px-3 py-2 text-small text-text shadow-float"
                >
                  <span className="font-mono">{names[Number(label)]}</span>{" "}
                  <span className="font-medium">
                    {found.value === null ? found.gap : valueText(found.value)}
                  </span>
                </div>
              );
            }}
          />
          {baseline === null ? null : (
            <ReferenceLine
              y={baseline}
              stroke={MUTED}
              strokeWidth={1.5}
              strokeDasharray="4 4"
              label={{ value: `기준 ${valueText(baseline)}`, position: "right", ...TEXT }}
            />
          )}
          <Line
            dataKey="value"
            stroke="var(--accent)"
            strokeWidth={2}
            dot={{ r: 4, fill: "var(--accent)", stroke: "var(--bg-raised)", strokeWidth: 2 }}
            activeDot={{ r: 5, fill: "var(--accent)", stroke: "var(--bg-raised)", strokeWidth: 2 }}
            isAnimationActive={false}
          />
          {points.map((point, index) =>
            point.gap === null ? null : (
              <ReferenceDot
                key={point.id}
                x={index}
                y={scale.min}
                r={4}
                fill="var(--bg-raised)"
                stroke={MUTED}
                strokeWidth={1.5}
                label={<GapName index={index} count={points.length} name={point.gap} />}
              />
            ),
          )}
          {last === null ? null : (
            <ReferenceDot
              x={points.length - 1}
              y={last}
              r={0}
              label={{
                value: `이번 ${valueText(last)}`,
                position: "right",
                dy: lift,
                fill: "var(--text)",
                fontSize: 12,
                fontWeight: 600,
              }}
            />
          )}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

const SPARK_WIDTH = 132;
const SPARK_HEIGHT = 32;

/** 첫 화면의 작은 그래프. 선과 기준의 점선과 마지막 점만 그린다. */
export function TrendSparkline({ points, baseline, text }: TrendChartProps) {
  const values = points.flatMap((point) => (point.value === null ? [] : [point.value]));
  const domain = sparklineDomain(baseline === null ? values : [...values, baseline]);
  const rows = points.map((point, index) => ({ index, value: point.value }));
  const last = points.findLastIndex((point) => point.value !== null);
  return (
    <div data-chart-library="recharts" role="img" aria-label={text}>
      <LineChart
        width={SPARK_WIDTH}
        height={SPARK_HEIGHT}
        data={rows}
        margin={{ top: 6, right: 6, bottom: 6, left: 6 }}
        accessibilityLayer={false}
      >
        <YAxis hide type="number" domain={[...domain]} />
        {baseline === null ? null : (
          <ReferenceLine y={baseline} stroke={MUTED} strokeWidth={1} strokeDasharray="3 3" />
        )}
        <Line
          dataKey="value"
          stroke="var(--accent)"
          strokeWidth={2}
          isAnimationActive={false}
          dot={({ cx, cy, index }) => {
            // 마지막 점과, 앞뒤가 비어 선이 닿지 않는 점만 찍는다.
            const alone =
              (points[index - 1]?.value ?? null) === null &&
              (points[index + 1]?.value ?? null) === null;
            return points[index]?.value !== null && (index === last || alone) ? (
              <circle
                key={index}
                cx={cx}
                cy={cy}
                r={index === last ? 4 : 2}
                fill="var(--accent)"
                stroke="var(--bg-raised)"
                strokeWidth={index === last ? 2 : 0}
              />
            ) : (
              <g key={index} />
            );
          }}
        />
      </LineChart>
    </div>
  );
}
