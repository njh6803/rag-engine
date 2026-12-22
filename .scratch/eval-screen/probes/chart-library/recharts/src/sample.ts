// 프로브가 그리는 표본. 평가를 열두 번 돌린 결과의 지표 둘(0에서 1 사이)과 기준값이다.
export interface EvalPoint {
  /** 평가를 돌린 날(YYYY-MM-DD). */
  readonly ranAt: string;
  /** 적중률@5. */
  readonly hitRate5: number;
  /** MRR. */
  readonly mrr: number;
}

export interface EvalTrendChartProps {
  readonly points: readonly EvalPoint[];
  /** 기준 실행의 적중률@5. 가로선으로 그린다. */
  readonly baseline: number;
  readonly width: number;
  readonly height: number;
}

export const BASELINE = 0.8;

export const SAMPLE: readonly EvalPoint[] = [
  { ranAt: "2026-11-02", hitRate5: 0.78, mrr: 0.61 },
  { ranAt: "2026-11-09", hitRate5: 0.8, mrr: 0.63 },
  { ranAt: "2026-11-16", hitRate5: 0.81, mrr: 0.64 },
  { ranAt: "2026-11-23", hitRate5: 0.79, mrr: 0.62 },
  { ranAt: "2026-11-30", hitRate5: 0.83, mrr: 0.66 },
  { ranAt: "2026-12-01", hitRate5: 0.84, mrr: 0.67 },
  { ranAt: "2026-12-05", hitRate5: 0.82, mrr: 0.66 },
  { ranAt: "2026-12-08", hitRate5: 0.76, mrr: 0.58 },
  { ranAt: "2026-12-12", hitRate5: 0.77, mrr: 0.6 },
  { ranAt: "2026-12-15", hitRate5: 0.85, mrr: 0.69 },
  { ranAt: "2026-12-19", hitRate5: 0.86, mrr: 0.7 },
  { ranAt: "2026-12-22", hitRate5: 0.87, mrr: 0.71 },
];
