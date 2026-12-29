// 재색인 뒤에 뜨는 알림 둘(qdrant-search 티켓 04). 옛 색인을 그대로 쓴다는 알림이 서는 조건과 두 갈래, 남은 실패의 상자의 글을 본다.

import { describe, expect, test } from "vitest";
import type { LastReindex } from "../api/knowledgeBases";
import { aKnowledgeBase } from "../testing/dashboard";
import { aKnowledgeBaseDetail, anInstallation } from "../testing/knowledgeBases";
import { aLastReindex, anIndexVersion } from "../testing/reindexHistory";
import {
  failureSentence,
  keptDashboardTitle,
  keptReindexOf,
  keptTitle,
  remainingMissesOf,
} from "./reindexNotice";

const KEPT = aLastReindex({
  outcome: "kept",
  failed_searchable: 5,
  top_failure_code: "embedding_unavailable",
});

const CURRENT = anIndexVersion(2, { status: "current" });

const BUILDING = {
  index_version_id: "0190f2c1-0000-7000-8000-0000000000d4",
  number: 4,
  total: 10,
  pending: 10,
  indexed: 0,
  failed: 0,
};

/** 옛 색인을 그대로 둔 지식베이스. 청킹 설정을 바꾼 재색인이 실패했다. */
const kept = (overrides: Parameters<typeof aKnowledgeBase>[0] = {}) =>
  aKnowledgeBase({
    current_index_version: CURRENT,
    reindex_needed: true,
    reindex_reasons: ["chunking_settings_changed"],
    last_reindex: KEPT,
    ...overrides,
  });

describe("옛 색인을 그대로 쓴다는 알림이 서는 조건", () => {
  test("마지막 재색인이 그대로 둠이고 까닭이 남아 있고 돌고 있지 않으면 선다", () => {
    expect(keptReindexOf(kept(), anInstallation())).toEqual({
      severity: "warning",
      finishedAt: KEPT.finished_at,
      body: "새 조각을 만든 문서가 하나도 없습니다. 임베딩 서버에 닿지 못했습니다. 검색은 색인 버전 2로 계속 답합니다. 까닭을 고친 뒤 다시 시작하세요.",
    });
  });

  test.each([
    ["재색인한 적이 없으면", { last_reindex: null }],
    ["마지막 재색인이 새 색인으로 바뀌었으면", { last_reindex: aLastReindex() }],
    ["설정을 되돌려 까닭이 없으면", { reindex_needed: false, reindex_reasons: [] }],
    ["재색인을 다시 시작해 돌고 있으면", { building: BUILDING }],
  ])("%s 서지 않는다", (_case, overrides) => {
    expect(keptReindexOf(kept(overrides), anInstallation())).toBeNull();
  });

  test("검색이 멈춘 지식베이스에는 옛 색인이 답한다고 하지 않는다", () => {
    const notice = keptReindexOf(kept({ search_blocked: true }), anInstallation());
    expect(notice?.body).not.toContain("계속 답합니다");
  });
});

describe("옛 색인으로 검색할 수 있는지", () => {
  const changed = (
    installation: Parameters<typeof anInstallation>[0],
    topFailureCode: LastReindex["top_failure_code"] = "embedding_unavailable",
  ) =>
    keptReindexOf(
      kept({
        reindex_reasons: ["embedding_changed"],
        last_reindex: { ...KEPT, top_failure_code: topFailureCode },
      }),
      anInstallation(installation),
    );

  test("임베딩 모델을 바꿨으면 검색할 수 없다고 말한다", () => {
    const notice = changed({ embedding_model: "intfloat/multilingual-e5-large" });
    expect(notice?.severity).toBe("danger");
    expect(notice?.body).toBe(
      "새 조각을 만든 문서가 하나도 없습니다. 임베딩 서버에 닿지 못했습니다. 임베딩 모델을 바꾼 재색인이라 옛 색인으로는 검색할 수 없습니다. 까닭을 고친 뒤 다시 시작하세요.",
    );
  });

  test("이름은 같고 차원만 다른데 차원이 맞지 않는 실패가 가장 많으면 옛 색인이 답한다", () => {
    const notice = changed({ embedding_dimensions: 768 }, "embedding_dimension_mismatch");
    expect(notice?.severity).toBe("warning");
    expect(notice?.body).toContain("임베딩 결과의 차원이 색인과 맞지 않습니다.");
    expect(notice?.body).toContain("검색은 색인 버전 2로 계속 답합니다.");
  });

  test("이름은 같고 차원만 달라도 다른 실패가 가장 많으면 검색할 수 없다", () => {
    expect(changed({ embedding_dimensions: 768 })?.severity).toBe("danger");
  });

  test("이름이 다르면 차원이 맞지 않는 실패가 가장 많아도 검색할 수 없다", () => {
    const notice = changed(
      { embedding_model: "intfloat/multilingual-e5-large", embedding_dimensions: 768 },
      "embedding_dimension_mismatch",
    );
    expect(notice?.severity).toBe("danger");
  });

  test("이름도 차원도 같은데 모델이 바뀐 까닭이면 검색할 수 없다", () => {
    expect(changed({}, "embedding_dimension_mismatch")?.severity).toBe("danger");
  });

  test("까닭에 임베딩 모델이 없으면 차원과 상관없이 옛 색인이 답한다", () => {
    const notice = keptReindexOf(kept(), anInstallation({ embedding_dimensions: 768 }));
    expect(notice?.severity).toBe("warning");
  });
});

describe("옛 색인 알림의 글", () => {
  test.each([
    ["embedding_rejected", "임베딩 서버가 이 문서의 글을 받아 주지 않았습니다."],
    ["parse_failed", "문서를 읽지 못했습니다."],
  ] as const)("실패 %s 는 한 문장으로 말한다", (code, sentence) => {
    const notice = keptReindexOf(
      kept({ last_reindex: { ...KEPT, top_failure_code: code } }),
      anInstallation(),
    );
    expect(notice?.body).toContain(
      `하나도 없습니다. ${sentence} 검색은 색인 버전 2로 계속 답합니다.`,
    );
  });

  test("화면이 말을 모르는 코드는 코드를 그대로 말한다", () => {
    expect(failureSentence("new_code")).toBe("가장 많은 실패의 오류 코드는 new_code입니다.");
  });

  test("제목은 화면과 대시보드, 두 급한 정도에 따라 다르다", () => {
    expect(keptTitle({ severity: "warning" })).toBe("재색인이 실패해 옛 색인을 그대로 씁니다");
    expect(keptTitle({ severity: "danger" })).toBe(
      "재색인이 실패해 이 지식베이스가 검색되지 않습니다",
    );
    expect(keptDashboardTitle("개발 문서", { severity: "warning" })).toBe(
      "개발 문서 재색인이 실패해 옛 색인을 그대로 씁니다",
    );
    expect(keptDashboardTitle("개발 문서", { severity: "danger" })).toBe(
      "개발 문서 재색인이 실패해 검색되지 않습니다",
    );
  });
});

describe("남은 실패의 상자", () => {
  const misses = (searchable: number, missing: number, byModel = 0) =>
    remainingMissesOf(
      aKnowledgeBaseDetail("설비", {
        current_index_version: CURRENT,
        reindex_misses: { searchable, missing, missing_by_model: byModel },
      }),
    );

  test("모두 옛 조각으로 검색되면 실패했다고 말한다", () => {
    expect(misses(5, 0)).toEqual({
      title: "재색인이 끝났지만 5건이 실패했습니다",
      finishedAt: CURRENT.finished_at,
      body: "실패한 5건은 옛 설정의 조각으로 계속 검색됩니다. 까닭을 고친 뒤 다시 수집하면 새 설정의 조각으로 바뀝니다.",
    });
  });

  test("모두 모델을 바꿔 빠졌으면 그 까닭을 말한다", () => {
    expect(misses(0, 3, 3)).toEqual({
      title: "재색인이 끝났지만 3건이 검색에서 빠졌습니다",
      finishedAt: CURRENT.finished_at,
      body: "임베딩 모델을 바꾼 재색인이라 실패한 문서의 옛 조각을 쓸 수 없습니다. 까닭을 고친 뒤 다시 수집하면 다시 검색됩니다.",
    });
  });

  test("빠진 문서 가운데 모델 때문이 아닌 것이 있으면 모델을 말하지 않는다", () => {
    expect(misses(0, 3, 2)?.body).toBe(
      "실패한 3건은 지금 내용으로 만든 조각이 없어 검색되지 않습니다. 까닭을 고친 뒤 다시 수집하면 다시 검색됩니다.",
    );
  });

  test("섞였으면 두 수를 나눠 말한다", () => {
    expect(misses(3, 2, 2)).toEqual({
      title: "재색인이 끝났지만 2건이 검색에서 빠졌습니다",
      finishedAt: CURRENT.finished_at,
      body: "실패한 5건 가운데 3건은 옛 설정의 조각으로 계속 검색되고, 2건은 검색되지 않습니다. 까닭을 고친 뒤 다시 수집하세요.",
    });
  });

  test("남은 것이 없으면 서지 않는다", () => {
    expect(misses(0, 0)).toBeNull();
  });

  test("첫 색인에서 실패한 문서는 재색인의 상자에 넣지 않는다", () => {
    const first = aKnowledgeBaseDetail("설비", {
      current_index_version: anIndexVersion(1, { status: "current" }),
      reindex_misses: { searchable: 0, missing: 2, missing_by_model: 0 },
    });
    expect(remainingMissesOf(first)).toBeNull();
  });
});
