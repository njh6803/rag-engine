// 지표의 흐름 그래프 부품(eval-screen 티켓 21). 값이 없는 실행의 표시, 기준의 점선, 점과 "이번" 이름표, 화면 낭독기가 읽는 글을
// 본다. jsdom 에는 크기를 재는 것이 없어 Recharts 가 처음 크기(976×220)로 그린다. 실제 브라우저의 모양은 스토리 시험과 사진
// 비교가 본다.

import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test } from "vitest";
import { trendPoints, trendText } from "../../format/evaluationTrend";
import { aTrendRun, atLocal } from "../../testing/evaluationRuns";
import { TrendChart, TrendSparkline } from "./TrendChart";

function done(day: number, value: number) {
  return aTrendRun(`${String(day)}일`, { at: atLocal(12, day, 4, 0), fused: value, rerank: null });
}

function ended(day: number, status: "failed" | "cancelled" | "not_started") {
  return aTrendRun(`${String(day)}일`, {
    at: atLocal(12, day, 4, 0),
    status,
    fused: null,
    rerank: null,
  });
}

const RUNS = [done(16, 0.854), done(17, 0.866), ended(19, "not_started"), done(23, 0.805)];
const POINTS = trendPoints(RUNS, "fused", "hit_at_5");
const TEXT = trendText("영업 문의 질의", "적중률@5", POINTS, 0.854);

/** 점선(기준). `4 4` 는 짝 화면, `3 3` 은 첫 화면의 작은 그래프다. */
function dashed(chart: HTMLElement, pattern: string): number {
  return chart.querySelectorAll(`line[stroke-dasharray="${pattern}"]`).length;
}

describe("짝 화면의 그래프", () => {
  test("화면 낭독기는 날짜와 값과 상태 이름과 기준이 든 글 하나를 읽는다", () => {
    render(<TrendChart points={POINTS} baseline={0.854} text={TEXT} />);

    expect(screen.getByRole("group").getAttribute("aria-label")).toBe(
      "영업 문의 질의의 적중률@5. 12-16 0.854, 12-17 0.866, 12-19 시작하지 않음, 12-23 0.805. 기준 0.854",
    );
  });

  test("기준의 점선과 이름표, 가장 최근 값의 이름표를 그린다", () => {
    render(<TrendChart points={POINTS} baseline={0.854} text={TEXT} />);

    const chart = screen.getByRole("group");
    expect(dashed(chart, "4 4")).toBe(1);
    expect(within(chart).getByText("기준 0.854")).toBeTruthy();
    expect(within(chart).getByText("이번 0.805")).toBeTruthy();
  });

  test("기준이 없으면 점선이 없다", () => {
    render(<TrendChart points={POINTS} baseline={null} text={TEXT} />);

    const chart = screen.getByRole("group");
    expect(dashed(chart, "4 4")).toBe(0);
    expect(within(chart).queryByText(/^기준 /u)).toBeNull();
  });

  test("값이 없는 실행은 가로축 위의 빈 점과 상태 이름이다", () => {
    render(<TrendChart points={POINTS} baseline={0.854} text={TEXT} />);

    const chart = screen.getByRole("group");
    expect(within(chart).getByText("시작하지 않음")).toBeTruthy();
    const hollow = chart.querySelectorAll('circle[fill="var(--bg-raised)"][r="4"]');
    expect(hollow).toHaveLength(1);
  });

  test("가장 최근 실행이 값이 없으면 '이번' 이름표를 두지 않는다", () => {
    const points = trendPoints(
      [done(16, 0.854), done(17, 0.866), ended(23, "failed")],
      "fused",
      "hit_at_5",
    );
    render(<TrendChart points={points} baseline={0.854} text="글" />);

    expect(within(screen.getByRole("group")).queryByText(/^이번 /u)).toBeNull();
  });

  test("키보드로 초점을 옮기면 말풍선이 뜨고, 좌우 화살표로 실행을 옮기고, 떠나면 닫힌다", async () => {
    const user = userEvent.setup();
    render(<TrendChart points={POINTS} baseline={0.854} text={TEXT} />);

    await user.tab();
    expect((await screen.findByRole("status")).textContent).toBe("12-16 0.854");

    await user.keyboard("{ArrowRight}{ArrowRight}");
    await waitFor(() => {
      expect(screen.getByRole("status").textContent).toBe("12-19 시작하지 않음");
    });

    await user.tab();
    await waitFor(() => {
      expect(screen.queryByRole("status")).toBeNull();
    });
  });

  test("마우스로 누르면 초점이 옮지 않아, 마우스를 뗀 뒤에 말풍선이 남지 않는다", async () => {
    const user = userEvent.setup();
    render(<TrendChart points={POINTS} baseline={0.854} text={TEXT} />);

    await user.click(screen.getByRole("application"));
    await user.unhover(screen.getByRole("application"));

    expect(document.activeElement).toBe(document.body);
    await waitFor(() => {
      expect(screen.queryByRole("status")).toBeNull();
    });
  });

  test("지표를 바꾸면 그 지표의 값을 그린다", () => {
    const { rerender } = render(<TrendChart points={POINTS} baseline={0.854} text={TEXT} />);
    const mrr = trendPoints(RUNS, "fused", "mrr");

    rerender(<TrendChart points={mrr} baseline={0.734} text="MRR 글" />);

    const chart = screen.getByRole("group", { name: "MRR 글" });
    expect(within(chart).getByText("기준 0.734")).toBeTruthy();
    expect(within(chart).getByText("이번 0.685")).toBeTruthy();
  });

  test.each([
    // 값이 눈금의 맨 위면 "이번" 이름표를 위로 옮길 자리가 없다. 실제 서버에서 적중률 1.000 이 잘렸다.
    ["눈금의 맨 위", 1, 1],
    ["기준 바로 위", 0.9, 0.901],
    ["기준 바로 아래", 0.901, 0.9],
  ])("'이번'과 '기준' 이름표는 %s에서도 겹치지 않고 그림 안에 있다", (_, base, latest) => {
    const points = trendPoints([done(16, base), done(23, latest)], "fused", "hit_at_5");
    render(<TrendChart points={points} baseline={base} text="글" />);

    const chart = screen.getByRole("group");
    const height = (name: RegExp) =>
      Number(within(chart).getByText(name).closest("text")?.getAttribute("y"));
    const now = height(/^이번 /u);
    // 12px 글자의 절반보다 위(0)에 가깝지 않아야 잘리지 않는다.
    expect(now).toBeGreaterThanOrEqual(8);
    expect(Math.abs(now - height(/^기준 /u))).toBeGreaterThanOrEqual(15.9);
  });

  test("값이 없는 실행의 자리에서 선이 끊긴다", () => {
    render(<TrendChart points={POINTS} baseline={0.854} text={TEXT} />);

    const line = screen.getByRole("group").querySelector("path.recharts-line-curve");
    // 선 하나의 경로에서 새 조각은 `M` 으로 시작한다. 시작하지 않은 실행의 앞과 뒤가 두 조각이다.
    expect(line?.getAttribute("d")?.match(/M/gu)).toHaveLength(2);
  });

  test("세로 눈금은 값을 담는다", () => {
    render(<TrendChart points={POINTS} baseline={0.854} text={TEXT} />);

    const chart = screen.getByRole("group");
    for (const tick of ["0.78", "0.80", "0.82", "0.84", "0.86", "0.88"]) {
      expect(within(chart).getByText(tick)).toBeTruthy();
    }
  });
});

describe("첫 화면의 작은 그래프", () => {
  test("선과 기준의 점선과 마지막 점만 그린다", () => {
    const points = trendPoints([done(1, 0.9), done(2, 0.91), done(3, 0.92)], "fused", "hit_at_5");
    render(<TrendSparkline points={points} baseline={0.9} text="작은 글" />);

    const chart = screen.getByRole("img", { name: "작은 글" });
    expect(dashed(chart, "3 3")).toBe(1);
    expect(chart.querySelectorAll("circle")).toHaveLength(1);
    expect(chart.querySelector("text")).toBeNull();
  });

  test.each([
    // 기준이 홀로 가장 낮거나 높고 폭이 0.02 이상이면, 세로 범위의 끝이 기준과 같아야 점선이 버려지지 않는다.
    [0.6, 1],
    [0.2, 0.4],
    [0.15, 0.35],
    [1, 0.6],
    [0.901, 0.881],
  ])("기준 %s, 값 %s 에서도 기준의 점선을 그린다", (base, value) => {
    const points = trendPoints([done(1, value), done(2, value)], "fused", "hit_at_5");
    render(<TrendSparkline points={points} baseline={base} text="작은 글" />);

    expect(dashed(screen.getByRole("img"), "3 3")).toBe(1);
  });

  test("앞뒤가 비어 선이 닿지 않는 점도 찍는다", () => {
    const points = trendPoints(
      [done(1, 0.9), ended(2, "failed"), done(3, 0.91), ended(4, "failed"), done(5, 0.92)],
      "fused",
      "hit_at_5",
    );
    render(<TrendSparkline points={points} baseline={null} text="작은 글" />);

    expect(screen.getByRole("img").querySelectorAll("circle")).toHaveLength(3);
  });
});
