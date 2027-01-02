// 끝난 평가의 결과 화면이 짓는 글(eval-screen 티켓 14). 떨어진 곳의 설명 두 가지, 순위의 글, 놓친 질의의 수, 머리 문장, 기준과
// 견준 갈래마다의 문장, 기준을 바꾸는 확인 문장을 본다.

import { describe, expect, test } from "vitest";
import { aComparison, aDelta, aRun, aStage, atLocal } from "../testing/evaluationRuns";
import {
  baselineChangeSentence,
  comparisonNote,
  headerSentence,
  missCauseDescription,
  missCauses,
  missedCount,
  rankText,
  starterText,
} from "./evaluationResults";

const metrics = (queries: number, hitAt10: number) => ({
  ...aStage(hitAt10, 0.5),
  queries,
  hit_at_10: hitAt10,
});

describe("떨어진 곳", () => {
  test("합칠 때 밀림의 설명은 리랭크를 쟀을 때와 재지 않았을 때가 다르다", () => {
    expect(missCauseDescription("lost_in_fusion", true)).toBe(
      "합친 순위가 낮아 리랭커에 들지 못했습니다",
    );
    expect(missCauseDescription("lost_in_fusion", false)).toBe("합친 순위가 10위 밖이었습니다");
  });

  test("리랭크를 재지 않은 실행에는 리랭크에서 밀림이 없다", () => {
    expect(missCauses(true)).toEqual([
      "no_matching_chunk",
      "not_in_candidates",
      "lost_in_fusion",
      "lost_in_rerank",
    ]);
    expect(missCauses(false)).toEqual(["no_matching_chunk", "not_in_candidates", "lost_in_fusion"]);
  });
});

describe("수와 순위", () => {
  test("순위는 위이고, 위쪽 10개에 없으면 10위 밖이다", () => {
    expect(rankText(3)).toBe("3위");
    expect(rankText(null)).toBe("10위 밖");
  });

  test("놓친 질의의 수는 적중률@10에서 센다", () => {
    expect(missedCount(metrics(306, (306 - 17) / 306))).toBe(17);
    expect(missedCount(metrics(3, 1))).toBe(0);
  });
});

describe("머리 문장", () => {
  const finished = {
    status: "completed",
    started_at: atLocal(12, 21, 3, 0),
    finished_at: atLocal(12, 21, 3, 41),
    progress: { measured: 310, total: 310 },
    metrics: {
      stages: { rerank: metrics(306, 0.9) },
      styles: {},
      tags: {},
      untagged: {},
    },
  } as const;

  test("누가 언제 시작해 얼마나 걸렸는지와 계산한 질의의 수를 적는다", () => {
    const run = aRun("끝", { ...finished, started_by: { kind: "schedule", name: "0 3 * * 1" } });
    expect(headerSentence(run)).toBe(
      "전사 지식 지식베이스에서 12-21 03:00에 일정(매주 월요일 03:00)에 따라 시작해 41분 걸렸습니다. 질의 310건 가운데 306건으로 계산했습니다.",
    );
    expect(headerSentence({ ...run, started_by: { kind: "token", name: "야간" } })).toContain(
      "12-21 03:00에 토큰 야간이 시작해",
    );
  });

  test("시작한 것은 계정 이름, 토큰 이름, 일정과 때다", () => {
    expect(starterText({ kind: "account", name: "ops-lead" })).toBe("ops-lead");
    expect(starterText({ kind: "token", name: "야간" })).toBe("토큰 야간");
    expect(starterText({ kind: "schedule", name: "0 3 * * 1" })).toBe("일정, 매주 월요일 03:00");
  });
});

describe("기준과 견준 문장", () => {
  const run = (overrides: Parameters<typeof aRun>[1]) =>
    aRun("끝", { status: "completed", ...overrides });

  test("기준 자신과 기준이 없는 실행", () => {
    expect(comparisonNote(run({ is_baseline: true }))).toEqual([
      "이 평가가 기준 실행입니다. 뒤의 평가를 이 값과 견줍니다.",
    ]);
    expect(comparisonNote(run({}))).toEqual([
      "기준 실행이 없습니다. 기준을 정하면 오르내림이 보입니다.",
    ]);
  });

  test("견준 질의의 수를 적고, 함께 든 질의가 없으면 기준을 새로 정하라고 한다", () => {
    expect(comparisonNote(run({ baseline_comparison: aComparison() }))).toEqual([
      "화살표는 기준 실행(12-02 14:10)과 함께 든 질의 302건으로 견준 차이입니다.",
    ]);
    expect(
      comparisonNote(
        run({ baseline_comparison: aComparison({ common_query_count: 0, stages: {} }) }),
      ),
    ).toEqual(["기준 실행과 함께 든 질의가 없습니다. 기준을 새로 정하세요."]);
  });

  test("기준 실행이 마지막 단계를 재지 않았으면 그 말을 적는다", () => {
    const comparison = aComparison({
      baseline_measured_stages: ["vector", "keyword", "fused"],
      stages: { fused: aDelta(0.01, 0.01) },
    });
    expect(comparisonNote(run({ baseline_comparison: comparison }))).toEqual([
      "기준 실행은 합친 뒤까지만 쟀습니다.",
      "단계 표의 화살표는 기준 실행(12-02 14:10)과 함께 든 질의 302건으로 견준 차이입니다.",
    ]);
  });

  test("세트가 수정된 때가 기준 실행 뒤인지 이 평가 뒤인지 가른다", () => {
    const changed = (since: "baseline" | "run") =>
      comparisonNote(
        run({
          baseline_comparison: aComparison({
            evaluation_set_change: { since, modified_at: atLocal(12, 9, 17, 32) },
          }),
        }),
      )[1];
    expect(changed("baseline")).toBe(
      "기준 실행 뒤에 평가 세트가 수정되어(12-09 17:32) 그대로 견주기는 어렵습니다.",
    );
    expect(changed("run")).toBe(
      "이 평가 뒤에 평가 세트가 수정되어(12-09 17:32) 그대로 견주기는 어렵습니다.",
    );
  });
});

test("기준을 바꾸는 확인 문장은 언제 것을 언제 것으로 바꾸는지 적는다", () => {
  expect(baselineChangeSentence(atLocal(12, 2, 14, 10), atLocal(12, 21, 3, 0))).toBe(
    "기준 실행을 12-02 14:10에서 12-21 03:00으로 바꿉니다. 오르내림과 떨어짐을 새 기준과 견줍니다.",
  );
});
