// 지식베이스 화면의 색인 절에 서는 알림(qdrant-search 티켓 04, 그려 둔 보드 9a, 9c, 9d, 9f). 옛 색인을 그대로 쓴다는 알림, 남은 실패의
// 상자, 알림이 하나만 서는 차례를 본다. 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다.

import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, test } from "vitest";
import type { Installation, KnowledgeBaseDetail } from "../../api/knowledgeBases";
import { monthDayTime } from "../../format/time";
import { aKnowledgeBaseId } from "../../testing/ids";
import { serveKnowledgeBasesApi } from "../../testing/knowledgeBaseServer";
import { aKnowledgeBaseDetail, anInstallation } from "../../testing/knowledgeBases";
import { renderPage } from "../../testing/render";
import { aLastReindex, anIndexVersion } from "../../testing/reindexHistory";
import { signedIn } from "../../testing/session";
import { KnowledgeBasePage } from "./KnowledgeBasePage";

const KEPT = aLastReindex({
  number: 3,
  outcome: "kept",
  failed_searchable: 5,
  top_failure_code: "embedding_unavailable",
});
const CURRENT = anIndexVersion(2, { status: "current" });
const WHEN = monthDayTime(CURRENT.finished_at ?? "");

const BUILDING = {
  index_version_id: "0190f2c1-0000-7000-8000-0000000000d4",
  number: 4,
  total: 10,
  pending: 5,
  indexed: 5,
  failed: 0,
};

/** 번호 2를 쓰는 지식베이스. 넘긴 칸만 바뀐다. */
function aBase(overrides: Partial<KnowledgeBaseDetail> = {}): KnowledgeBaseDetail {
  return aKnowledgeBaseDetail("설비", { current_index_version: CURRENT, ...overrides });
}

/** 청킹 설정을 바꾼 재색인이 실패해 옛 색인을 그대로 둔 지식베이스. */
function aKeptBase(overrides: Partial<KnowledgeBaseDetail> = {}): KnowledgeBaseDetail {
  return aBase({
    reindex_needed: true,
    reindex_reasons: ["chunking_settings_changed"],
    last_reindex: KEPT,
    ...overrides,
  });
}

const misses = (searchable: number, missing: number, byModel = 0) => ({
  searchable,
  missing,
  missing_by_model: byModel,
});

async function openIndexSection(
  knowledgeBase: KnowledgeBaseDetail,
  installation: Installation = anInstallation(),
) {
  signedIn();
  const server = serveKnowledgeBasesApi([knowledgeBase], { installation });
  renderPage(<KnowledgeBasePage id={aKnowledgeBaseId("설비")} />);
  const heading = await screen.findByRole("heading", { name: "색인" });
  const section = heading.closest("section");
  if (section === null) {
    throw new Error("색인 절이 없다");
  }
  return { server, section: within(section), text: () => section.textContent };
}

const TITLES = {
  progress: "다시 색인하는 중입니다",
  kept: "재색인이 실패해 옛 색인을 그대로 씁니다",
  unusable: "재색인이 실패해 이 지식베이스가 검색되지 않습니다",
  needed: "다시 색인해야 합니다",
  misses: "재색인이 끝났지만 2건이 실패했습니다",
} as const;

describe("옛 색인을 그대로 쓴다는 알림", () => {
  test("끝난 때와 까닭과 옛 색인이 답한다는 말과 시작 단추가 선다(9d)", async () => {
    const { section, text } = await openIndexSection(aKeptBase());

    expect(section.getByText(TITLES.kept)).toBeTruthy();
    expect(text()).toContain(
      `${WHEN}에 끝났습니다. 새 조각을 만든 문서가 하나도 없습니다. 임베딩 서버에 닿지 못했습니다. 검색은 색인 버전 2로 계속 답합니다. 까닭을 고친 뒤 다시 시작하세요.`,
    );
    expect(section.getByRole("img", { name: "경고" })).toBeTruthy();
    expect(section.queryByText(TITLES.needed)).toBeNull();
    expect(section.getAllByRole("button", { name: "재색인 시작" })).toHaveLength(1);
  });

  test("모델을 바꿨으면 검색되지 않는다는 위험 알림이다(9f)", async () => {
    const { section, text } = await openIndexSection(
      aKeptBase({ reindex_reasons: ["embedding_changed"] }),
      anInstallation({ embedding_model: "intfloat/multilingual-e5-large" }),
    );

    expect(section.getByText(TITLES.unusable)).toBeTruthy();
    expect(text()).toContain("임베딩 모델을 바꾼 재색인이라 옛 색인으로는 검색할 수 없습니다.");
    expect(section.getByRole("img", { name: "위험" })).toBeTruthy();
  });

  test("차원만 다른데 차원이 맞지 않는 실패가 가장 많으면 옛 색인이 답한다(9d)", async () => {
    const { section } = await openIndexSection(
      aKeptBase({
        reindex_reasons: ["embedding_changed"],
        last_reindex: { ...KEPT, top_failure_code: "embedding_dimension_mismatch" },
      }),
      anInstallation({ embedding_dimensions: 768 }),
    );

    expect(section.getByText(TITLES.kept)).toBeTruthy();
    expect(section.queryByText(TITLES.unusable)).toBeNull();
  });

  test("시작을 누르면 재색인을 요청하고 알림이 진행 줄로 바뀐다", async () => {
    const { section, server } = await openIndexSection(aKeptBase());
    const user = userEvent.setup();

    await user.click(section.getByRole("button", { name: "재색인 시작" }));

    await waitFor(() => {
      expect(section.queryByText(TITLES.kept)).toBeNull();
    });
    expect(section.getByRole("progressbar")).toBeTruthy();
    expect(server.calls.map((call) => call.method)).toEqual(["POST"]);
  });
});

describe("남은 실패의 상자", () => {
  test("옛 조각으로 검색되는 실패는 문서 보기 링크와 함께 선다(9a)", async () => {
    const { section, text } = await openIndexSection(aBase({ reindex_misses: misses(5, 0) }));

    expect(section.getByText("재색인이 끝났지만 5건이 실패했습니다")).toBeTruthy();
    expect(text()).toContain(
      `${WHEN}에 끝났습니다. 실패한 5건은 옛 설정의 조각으로 계속 검색됩니다.`,
    );
    expect(section.getByRole("link", { name: "문서 보기" }).getAttribute("href")).toBe(
      "/documents",
    );
    expect(section.queryByRole("button", { name: "재색인 시작" })).toBeNull();
  });

  test("모델을 바꿔 빠진 문서는 옛 조각을 쓸 수 없다고 말한다(9c)", async () => {
    const { section, text } = await openIndexSection(aBase({ reindex_misses: misses(0, 3, 3) }));

    expect(section.getByText("재색인이 끝났지만 3건이 검색에서 빠졌습니다")).toBeTruthy();
    expect(text()).toContain(
      "임베딩 모델을 바꾼 재색인이라 실패한 문서의 옛 조각을 쓸 수 없습니다.",
    );
  });
});

describe("색인 절의 알림은 하나만 선다", () => {
  const everything = {
    building: BUILDING,
    reindex_needed: true,
    reindex_reasons: ["chunking_settings_changed" as const],
    last_reindex: KEPT,
    reindex_misses: misses(2, 0),
  };

  test.each([
    ["재색인의 진행", everything, "progress"],
    ["옛 색인을 그대로 씀", { ...everything, building: null }, "kept"],
    ["다시 색인해야 함", { ...everything, building: null, last_reindex: null }, "needed"],
    [
      "남은 실패",
      { ...everything, building: null, reindex_needed: false, reindex_reasons: [] },
      "misses",
    ],
  ] as const)("겹치면 %s 이 먼저다", async (_case, overrides, shown) => {
    const { section, text } = await openIndexSection(
      aBase({ ...overrides, reindex_reasons: [...overrides.reindex_reasons] }),
    );

    expect(text()).toContain(TITLES[shown]);
    for (const [name, title] of Object.entries(TITLES)) {
      if (name !== shown) {
        expect(section.queryByText(title)).toBeNull();
      }
    }
  });
});
