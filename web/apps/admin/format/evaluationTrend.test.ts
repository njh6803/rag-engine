import { describe, expect, test } from "vitest";
import type { EvaluationTrendRun } from "../api/evaluations/runs";
import { aTrendRun, atLocal } from "../testing/evaluationRuns";
import {
  dayLabels,
  hasTrend,
  metricValue,
  sparklineDomain,
  sparklineText,
  tickIndexes,
  trendMetricOf,
  trendPoints,
  trendScale,
  trendStage,
  trendText,
} from "./evaluationTrend";

/** `day` 일에 끝난 실행 하나. 적중률@5는 `hitAt5` 다. */
function done(day: number, hitAt5: number) {
  return aTrendRun(`${String(day)}일`, { at: atLocal(12, day, 4, 0), fused: hitAt5, rerank: null });
}

function missing(day: number, status: EvaluationTrendRun["status"]) {
  return aTrendRun(`${String(day)}일`, {
    at: atLocal(12, day, 4, 0),
    status,
    fused: null,
    rerank: null,
  });
}

describe("그래프의 단계는 끝난 실행이 모두 잰 가장 뒤 단계다", () => {
  const reranked = aTrendRun("리랭크", { fused: 0.8, rerank: 0.9 });
  const plain = aTrendRun("합침", { fused: 0.8, rerank: null });

  test("모두 리랭크까지 쟀으면 리랭크 뒤다", () => {
    expect(trendStage([reranked, reranked])).toBe("rerank");
  });

  test("하나라도 재지 않았으면 합친 뒤다", () => {
    expect(trendStage([reranked, plain])).toBe("fused");
  });

  test("끝나지 못한 실행은 단계를 정하는 데 들지 않는다", () => {
    expect(trendStage([reranked, missing(3, "failed")])).toBe("rerank");
  });

  test("끝난 실행이 없으면 합친 뒤다", () => {
    expect(trendStage([missing(3, "failed")])).toBe("fused");
  });
});

describe("점은 고른 단계와 지표의 값이고 값이 없으면 상태 이름이 선다", () => {
  const runs = [
    aTrendRun("리랭크", { at: atLocal(12, 1, 4, 0), fused: 0.8, rerank: 0.9 }),
    missing(2, "not_started"),
    missing(3, "failed"),
    missing(4, "cancelled"),
    aTrendRun("빈", { at: atLocal(12, 5, 4, 0), fused: null, rerank: null }),
  ];

  test("단계와 지표를 고른다", () => {
    expect(trendPoints(runs, "rerank", "hit_at_5").map((point) => point.value)).toEqual([
      0.9,
      null,
      null,
      null,
      null,
    ]);
    expect(trendPoints(runs, "fused", "mrr")[0]?.value).toBe(
      metricValue(runs[0]?.stages.fused, "mrr"),
    );
  });

  test("값이 없는 까닭의 이름", () => {
    expect(trendPoints(runs, "fused", "hit_at_5").map((point) => point.gap)).toEqual([
      null,
      "시작하지 않음",
      "실패",
      "취소됨",
      "값 없음",
    ]);
  });

  test("값이 둘 이상이어야 흐름이다", () => {
    expect(hasTrend(trendPoints([done(1, 0.8), missing(2, "failed")], "fused", "hit_at_5"))).toBe(
      false,
    );
    expect(hasTrend(trendPoints([done(1, 0.8), done(2, 0.8)], "fused", "hit_at_5"))).toBe(true);
  });

  test("주소의 지표를 읽는다. 모르는 값이면 적중률@5다", () => {
    expect(trendMetricOf("mrr")).toBe("mrr");
    expect(trendMetricOf("recall")).toBe("recall");
    expect(trendMetricOf("그 밖")).toBe("hit_at_5");
    expect(trendMetricOf(null)).toBe("hit_at_5");
  });
});

describe("화면 낭독기가 읽는 글", () => {
  const runs = [done(16, 0.854), missing(19, "not_started"), done(23, 0.805)];
  const points = trendPoints(runs, "fused", "hit_at_5");

  test("날짜와 값과 상태 이름과 기준이 든다", () => {
    expect(trendText("영업 문의 질의", "적중률@5", points, 0.854)).toBe(
      "영업 문의 질의의 적중률@5. 12-16 0.854, 12-19 시작하지 않음, 12-23 0.805. 기준 0.854",
    );
  });

  test("기준이 없으면 기준의 말이 없다", () => {
    expect(trendText("영업 문의 질의", "적중률@5", points, null)).toBe(
      "영업 문의 질의의 적중률@5. 12-16 0.854, 12-19 시작하지 않음, 12-23 0.805",
    );
  });

  test("같은 날의 실행은 때를 붙여 가른다", () => {
    const sameDay = trendPoints(
      [done(3, 0.8), aTrendRun("또", { at: atLocal(12, 3, 9, 30), fused: 0.9, rerank: null })],
      "fused",
      "hit_at_5",
    );
    expect(dayLabels(sameDay)).toEqual(["12-03", "12-03"]);
    expect(trendText("세트", "MRR", sameDay, null)).toBe(
      "세트의 MRR. 12-03 04:00 0.800, 12-03 09:30 0.900",
    );
  });

  test.each([
    // 기준과 견준 방향과 조사는 마지막 값의 끝 숫자를 따른다.
    [[done(16, 0.9), done(23, 0.805)], 0.854, "기준 0.854에서 최근(12-23) 0.805로 내려갔습니다"],
    [[done(16, 0.9), done(23, 0.903)], 0.854, "기준 0.854에서 최근(12-23) 0.903으로 올랐습니다"],
    [[done(16, 0.9), done(23, 0.854)], 0.854, "기준 0.854에서 최근(12-23) 0.854로 그대로입니다"],
    [[done(16, 0.9), done(23, 0.805)], null, "최근(12-23) 0.805입니다"],
    [[done(22, 0.866), missing(23, "failed")], 0.854, "기준 0.854에서 12-22에 0.866이었습니다"],
    [[done(22, 0.854), missing(23, "failed")], null, "12-22에 0.854였습니다"],
  ])(
    "첫 화면의 작은 그래프는 가장 최근 값이 기준에서 어떻게 됐는지 말한다: %#",
    (runsOfRow, baseline, sentence) => {
      expect(
        sparklineText("영업 문의 질의", trendPoints(runsOfRow, "fused", "hit_at_5"), baseline),
      ).toBe(`영업 문의 질의의 적중률@5. ${sentence}`);
    },
  );
});

describe("세로 눈금은 값과 기준을 아래 한 칸, 위 반 칸의 여유를 두고 담는다", () => {
  // 확정한 그림 pair 와 pair-drop 의 눈금이다.
  test("0.901부터 0.915까지는 0.88에서 0.94", () => {
    expect(trendScale([0.901, 0.904, 0.908, 0.915, 0.901])).toEqual({
      min: 0.88,
      max: 0.94,
      ticks: [0.88, 0.9, 0.92, 0.94],
    });
  });

  test("0.805부터 0.866까지는 0.78에서 0.88", () => {
    expect(trendScale([0.854, 0.866, 0.805, 0.854])).toEqual({
      min: 0.78,
      max: 0.88,
      ticks: [0.78, 0.8, 0.82, 0.84, 0.86, 0.88],
    });
  });

  test("폭이 넓으면 눈금 사이를 넓힌다", () => {
    const scale = trendScale([0.2, 0.9]);
    expect(scale.ticks.length).toBeLessThanOrEqual(7);
    expect(scale.min).toBeLessThanOrEqual(0.2);
    expect(scale.max).toBeGreaterThanOrEqual(0.9);
  });

  test("0과 1을 넘지 않는다", () => {
    expect(trendScale([0, 1])).toMatchObject({ min: 0, max: 1 });
    expect(trendScale([1, 1])).toMatchObject({ max: 1 });
  });

  test.each([
    [0.6, 1],
    [0.2, 0.4],
    [0.15, 0.35],
    [0.901, 0.881],
  ])("작은 그래프의 세로 범위는 값 %s 과 %s 를 끝까지 담는다", (first, second) => {
    const [from, to] = sparklineDomain([first, second]);
    expect(from).toBeLessThanOrEqual(Math.min(first, second));
    expect(to).toBeGreaterThanOrEqual(Math.max(first, second));
  });

  test.each([
    // 확정한 그림 eval 의 작은 그래프다. 값의 폭이 0.02보다 좁으면 0.02로 넓혀 작은 흔들림을 크게 그리지 않는다.
    [
      [0.901, 0.904, 0.908, 0.915, 0.901],
      [0.898, 0.918],
    ],
    [
      [0.854, 0.866, 0.805, 0.854],
      [0.805, 0.866],
    ],
    [
      [0.5, 0.5],
      [0.49, 0.51],
    ],
  ])("작은 그래프의 세로 범위는 값의 폭이 좁으면 0.02로 넓힌다: %#", (values, [min, max]) => {
    const [from, to] = sparklineDomain(values);
    expect(from).toBeCloseTo(min ?? 0, 6);
    expect(to).toBeCloseTo(max ?? 0, 6);
  });
});

describe("가로 눈금은 겹치지 않게 뒤에서부터 고른다", () => {
  test("자리가 넉넉하면 모두 적는다", () => {
    expect(tickIndexes(4, 800)).toEqual([0, 1, 2, 3]);
  });

  test("좁으면 건너뛰되 마지막은 늘 적는다", () => {
    const found = tickIndexes(30, 500);
    expect(found.at(-1)).toBe(29);
    const gaps = found.slice(1).map((index, at) => index - (found[at] ?? 0));
    expect(new Set(gaps).size).toBe(1);
    expect(gaps[0]).toBeGreaterThan(1);
  });

  test("점이 하나면 그것만 적는다", () => {
    expect(tickIndexes(1, 500)).toEqual([0]);
  });
});
