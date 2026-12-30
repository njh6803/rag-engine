// 질의 하나의 화면이 짓는 글과 조각을 늘어놓는 규칙(eval-screen 명세 "화면"의 "결과", 티켓 15).

import { describe, expect, test } from "vitest";
import type { MissCause } from "../api/evaluations/runs";
import { aRunHit, aRunQuery } from "../testing/evaluationRuns";
import {
  evidencePlaceText,
  evidenceRank,
  hiddenRanksLabel,
  mainEvidenceHit,
  measuredStages,
  pieceRows,
  querySentence,
  scoreText,
  stageTop,
} from "./evaluationQueryResult";

const places = (ranks: Record<string, number>) =>
  Object.fromEntries(Object.entries(ranks).map(([stage, rank]) => [stage, { rank, score: 0.5 }]));

const evidence = aRunHit("기대 근거", {
  stages: places({ vector: 3, fused: 8, rerank: 14 }),
  matched_evidence: [0],
});
const first = aRunHit("1위", { stages: places({ vector: 1, keyword: 2, fused: 1, rerank: 1 }) });
const second = aRunHit("2위", { stages: places({ vector: 2, fused: 2, rerank: 2 }) });
const keywordOnly = aRunHit("키워드만", { stages: places({ keyword: 1 }) });
const LOST = aRunQuery("놓침", { outcome: "missed", miss_cause: "lost_in_rerank" });

describe("단계와 순위", () => {
  test("리랭크를 재지 않은 실행에는 리랭크 뒤 단계가 없다", () => {
    expect(measuredStages(true)).toEqual(["vector", "keyword", "fused", "rerank"]);
    expect(measuredStages(false)).toEqual(["vector", "keyword", "fused"]);
  });

  test("단계의 위쪽 10개를 순위의 차례로 낸다", () => {
    const eleventh = aRunHit("11위", { stages: places({ rerank: 11 }) });
    expect(stageTop([second, eleventh, evidence, first], "rerank")).toEqual([first, second]);
  });

  test("기대 근거의 순위는 위쪽 10개 안이면 순위이고 밖이면 10위 밖이다", () => {
    expect(evidenceRank([first, evidence], "fused")).toBe(8);
    expect(evidenceRank([first, evidence], "rerank")).toBeNull();
    expect(evidencePlaceText(LOST, [evidence], "fused")).toBe("기대 근거 8위");
    expect(evidencePlaceText(LOST, [evidence], "rerank")).toBe("기대 근거 10위 밖");
  });

  test("맞는 조각이 색인에 없으면 순위 자리의 문장이 다르다", () => {
    const query = aRunQuery("q", { outcome: "missed", miss_cause: "no_matching_chunk" });
    expect(evidencePlaceText(query, [first], "vector")).toBe("맞는 조각 없음");
  });

  test("점수는 단계의 점수 크기에 맞춘 자릿수로 적는다", () => {
    expect(scoreText("vector", 0.8712)).toBe("0.871");
    expect(scoreText("keyword", 18.4201)).toBe("18.42");
    expect(scoreText("fused", 0.032522)).toBe("0.0325");
    expect(scoreText("rerank", 0.9)).toBe("0.900");
  });

  test("조각별 보기는 기대 근거가 든 조각을 맨 위에 두고 그 아래에 고른 단계의 위쪽 10개를 둔다", () => {
    const rows = pieceRows([second, keywordOnly, first, evidence], "rerank");
    expect(rows.rows).toEqual([evidence, first, second]);
    expect(rows.others).toEqual([keywordOnly]);
  });

  test.each([
    [[3], "3위 보기"],
    [[9, 10], "9위와 10위 보기"],
    [[3, 4, 5, 6, 7], "3위부터 7위까지 5개 보기"],
  ])("접어 둔 순위 %j 를 펼치는 단추", (ranks, label) => {
    expect(hiddenRanksLabel(ranks)).toBe(label);
  });

  test("견줄 기대 근거 조각은 뒤 단계에서 순위가 높은 것이다", () => {
    const earlier = aRunHit("앞 단계", {
      stages: places({ vector: 1, fused: 3 }),
      matched_evidence: [1],
    });
    expect(mainEvidenceHit([earlier, evidence], true)).toBe(evidence);
    expect(mainEvidenceHit([earlier, evidence], false)).toBe(earlier);
    expect(mainEvidenceHit([first], true)).toBeNull();
  });
});

describe("질의 하나의 설명 문장", () => {
  const missed = (miss_cause: MissCause, fused: number | null) =>
    aRunQuery("q", {
      outcome: "missed",
      miss_cause,
      first_ranks: { vector: null, keyword: null, fused, rerank: null },
    });

  test.each([
    [
      "no_matching_chunk",
      true,
      "맞는 조각이 색인에 없습니다. 기대 근거가 어느 조각에도 온전히 들지 않았습니다.",
    ],
    ["not_in_candidates", true, "기대 근거가 든 조각이 벡터 후보에도 키워드 후보에도 없었습니다."],
    ["lost_in_fusion", true, "기대 근거가 든 조각의 합친 순위가 낮아 리랭커에 들지 못했습니다."],
    ["lost_in_fusion", false, "기대 근거가 든 조각의 합친 순위가 10위 밖이었습니다."],
    ["lost_in_rerank", true, "합친 뒤 10위 밖이던 조각을 리랭커도 10위 안으로 올리지 못했습니다."],
  ] as const)("놓친 질의 %s(리랭크 %s)", (cause, rerank, sentence) => {
    expect(querySentence(missed(cause, null), rerank)).toBe(sentence);
  });

  test("합친 뒤 위쪽에 있던 조각을 리랭커가 내렸으면 그 순위를 적는다", () => {
    expect(querySentence(missed("lost_in_rerank", 8), true)).toBe(
      "합친 뒤 8위였던 조각을 리랭커가 10위 밖으로 내렸습니다.",
    );
  });

  test("찾은 질의는 마지막으로 잰 단계의 순위를 적는다", () => {
    const found = aRunQuery("q", { first_ranks: { vector: 1, keyword: 1, fused: 4, rerank: 2 } });
    expect(querySentence(found, true)).toBe("리랭크 뒤 2위에서 기대 근거를 찾았습니다.");
    expect(querySentence(found, false)).toBe("합친 뒤 4위에서 기대 근거를 찾았습니다.");
  });

  test("평가할 수 없는 질의는 평가할 수 없었다고 적는다", () => {
    const query = aRunQuery("q", { outcome: "unevaluable", first_ranks: {} });
    expect(querySentence(query, true)).toBe(
      "평가할 때 기대 근거가 문서와 맞지 않아 평가할 수 없었습니다.",
    );
  });
});
