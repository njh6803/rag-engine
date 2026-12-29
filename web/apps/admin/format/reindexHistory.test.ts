// '마지막 재색인' 칸과 '재색인 기록' 표의 글(qdrant-search 티켓 03, 명세 "화면: 지식베이스"). 까닭과 결과의 글은 명세의 글자
// 그대로이고, 첫 색인과 도는 중인 재색인은 표에 넣지 않는다. 시각은 화면 시간대로 쓰므로 기대값도 `monthDayTime` 으로 짓는다.

import { describe, expect, test } from "vitest";
import type { IndexVersion } from "../api/knowledgeBases";
import { aLastReindex, anIndexVersion } from "../testing/reindexHistory";
import { lastReindexFact, reindexHistoryOf } from "./reindexHistory";
import { monthDayTime } from "./time";

const FINISHED = "2026-12-24T01:05:00Z";

const REASON_CASES: [string, Partial<IndexVersion>, string][] = [
  [
    "청킹 설정은 바뀐 칸의 이름을 쓴다",
    { reindex_reasons: ["chunking_settings_changed"], changed_chunking: ["max_tokens"] },
    "조각 최대 크기를 바꿈",
  ],
  [
    "겹침",
    { reindex_reasons: ["chunking_settings_changed"], changed_chunking: ["overlap_tokens"] },
    "겹침을 바꿈",
  ],
  [
    "청킹 전략",
    { reindex_reasons: ["chunking_settings_changed"], changed_chunking: ["strategy"] },
    "청킹 전략을 바꿈",
  ],
  ["임베딩 모델", { reindex_reasons: ["embedding_changed"] }, "임베딩 모델을 바꿈"],
  ["조각 나누기", { reindex_reasons: ["chunker_changed"] }, "새 릴리스가 조각 나누기를 바꿈"],
  ["낱말 분석기", { reindex_reasons: ["tokenizer_changed"] }, "새 릴리스가 낱말 분석기를 바꿈"],
  ["색인 형식", { reindex_reasons: ["schema_changed"] }, "새 릴리스가 색인 형식을 바꿈"],
  ["색인 버전 없음", { reindex_reasons: ["no_current_version"] }, "색인 버전이 없었음"],
  ["까닭 없음", { reindex_reasons: [] }, "직접 시작함"],
  [
    "여럿은 쉼표로 잇는다",
    {
      reindex_reasons: ["embedding_changed", "chunking_settings_changed", "tokenizer_changed"],
      changed_chunking: ["max_tokens", "overlap_tokens"],
    },
    "임베딩 모델을 바꿈, 조각 최대 크기를 바꿈, 겹침을 바꿈, 새 릴리스가 낱말 분석기를 바꿈",
  ],
];

describe("마지막 재색인 칸", () => {
  test("재색인한 적이 없으면 없음이다", () => {
    expect(lastReindexFact(null)).toEqual({ when: null, text: "없음", tone: "none" });
  });

  test("이 기능 전에 끝난 재색인이면 번호와 시작한 때만 있고 기록 없음이다", () => {
    const last = aLastReindex({
      finished_at: null,
      outcome: null,
      failed_searchable: null,
      failed_missing: null,
    });

    expect(lastReindexFact(last)).toEqual({ when: null, text: "기록 없음", tone: "none" });
  });

  test("모두 성공하면 끝난 때와 모두 성공이다", () => {
    expect(lastReindexFact(aLastReindex({ finished_at: FINISHED }))).toEqual({
      when: monthDayTime(FINISHED),
      text: "모두 성공",
      tone: "success",
    });
  });

  test("실패는 검색되는 것과 빠진 것을 합쳐 센다", () => {
    const last = aLastReindex({ failed_searchable: 3, failed_missing: 2 });

    expect(lastReindexFact(last)).toMatchObject({ text: "5건 실패", tone: "danger" });
  });

  test("옛 색인을 그대로 두면 바꾸지 못함이다", () => {
    const last = aLastReindex({ outcome: "kept", failed_searchable: 2 });

    expect(lastReindexFact(last)).toMatchObject({ text: "바꾸지 못함", tone: "danger" });
  });
});

describe("재색인 기록", () => {
  test("첫 색인과 도는 중인 재색인은 넣지 않고 서버가 준 차례로 낸다", () => {
    const versions = [
      anIndexVersion(4, { status: "building", outcome: null }),
      anIndexVersion(3),
      anIndexVersion(2),
      anIndexVersion(1, { reindex_reasons: null, outcome: null }),
    ];

    expect(reindexHistoryOf(versions).map((row) => row.number)).toEqual([3, 2]);
  });

  test("최근 20건까지다", () => {
    const versions = Array.from({ length: 25 }, (_, index) => anIndexVersion(26 - index));

    const rows = reindexHistoryOf(versions);

    expect(rows).toHaveLength(20);
    expect(rows.at(0)?.number).toBe(26);
    expect(rows.at(-1)?.number).toBe(7);
  });

  test.each(REASON_CASES)("까닭: %s", (_name, overrides, expected) => {
    const [row] = reindexHistoryOf([anIndexVersion(2, overrides)]);

    expect(row?.reasons).toBe(expected);
  });

  test.each([
    [{ failed_searchable: 0, failed_missing: 0 }, "모두 성공", "success"],
    [{ failed_searchable: 5, failed_missing: 0 }, "5건 실패, 옛 설정의 조각으로 검색됨", "danger"],
    [{ failed_searchable: 0, failed_missing: 3 }, "3건 실패, 검색에서 빠짐", "danger"],
    [
      { failed_searchable: 3, failed_missing: 2 },
      "5건 실패(3건은 옛 설정의 조각으로 검색됨, 2건은 검색에서 빠짐)",
      "danger",
    ],
    [
      { outcome: "kept", failed_searchable: 2, failed_missing: 0 },
      "실패, 옛 색인을 그대로 둠",
      "danger",
    ],
  ] as const)("결과: %o", (overrides, text, tone) => {
    const [row] = reindexHistoryOf([anIndexVersion(2, overrides)]);

    expect(row).toMatchObject({ result: text, tone });
  });

  test("이 기능 전에 끝난 재색인은 까닭과 끝난 때가 없고 결과가 기록 없음이다", () => {
    const version = anIndexVersion(2, {
      reindex_reasons: null,
      changed_chunking: null,
      finished_at: null,
      outcome: null,
      failed_searchable: null,
      failed_missing: null,
    });

    const [row] = reindexHistoryOf([version]);

    expect(row).toMatchObject({
      startedAt: monthDayTime(version.created_at),
      finishedAt: null,
      reasons: null,
      result: "기록 없음",
      tone: "none",
    });
  });
});
