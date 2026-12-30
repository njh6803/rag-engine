// 문서 하나의 화면에서 지식베이스마다 갈리는 부분(group-kb 티켓 06, 화면 5). 문서가 지식베이스 둘 이상에 들면 머리의 지식베이스 칸에
// 지식베이스마다 색인 상태가 한 줄씩 서고, 조각 목록 위에 조각을 읽을 지식베이스를 고르는 칸이 선다. 한 지식베이스에만 든 문서는
// 지금의 모양 그대로이고 지식베이스 목록도 읽지 않는다. 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다.

import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, test, vi } from "vitest";
import type { DocumentRow } from "../../api/documents";
import type { ChunkRow } from "../../api/documents/view";
import { blockRow, chunkRow, documentRow } from "../../testing/documents";
import { aKnowledgeBaseId } from "../../testing/ids";
import { serveKnowledgeBasesApi } from "../../testing/knowledgeBaseServer";
import { aKnowledgeBaseDetail } from "../../testing/knowledgeBases";
import { api, network } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn } from "../../testing/session";
import { aSource } from "../../testing/sources";
import { DocumentPage } from "./DocumentPage";

const EQUIPMENT = "설비 지식베이스";
const COMPANY = "전사 지식베이스";

const DOCUMENT_ID = "0190f2c1-0000-7000-8000-0000000000aa";

function indexOf(
  name: string,
  overrides: Partial<DocumentRow["indexes"][number]> = {},
): DocumentRow["indexes"][number] {
  return {
    knowledge_base_id: aKnowledgeBaseId(name),
    knowledge_base: name,
    index_version: "current",
    status: "indexed",
    chunk_count: 3,
    error_code: null,
    old_settings: false,
    missing_by_model: false,
    model_changed: false,
    copy_waiting: null,
    ...overrides,
  };
}

const TWO = documentRow({
  id: DOCUMENT_ID,
  title: "장비 점검 매뉴얼 v4.pdf",
  indexes: [indexOf(EQUIPMENT, { chunk_count: 3 }), indexOf(COMPANY, { chunk_count: 1 })],
});

const EQUIPMENT_CHUNKS: readonly ChunkRow[] = [
  chunkRow(0, { text: "설비 청킹의 첫 조각이다." }),
  chunkRow(1, { text: "설비 청킹의 둘째 조각이다." }),
  chunkRow(2, { text: "설비 청킹의 셋째 조각이다." }),
];
const COMPANY_CHUNKS: readonly ChunkRow[] = [chunkRow(0, { text: "전사 청킹의 한 조각이다." })];

/** 이름이 `name` 이고 현재 색인 버전 번호가 `number` 인 지식베이스. */
function knowledgeBaseAt(name: string, number: number) {
  const base = aKnowledgeBaseDetail(name);
  if (base.current_index_version === null) {
    throw new Error("견본에 현재 색인 버전이 없다");
  }
  return { ...base, current_index_version: { ...base.current_index_version, number } };
}

/** 문서와 파싱 결과와 조각, 지식베이스 목록에 답한다. 조각은 질의의 `knowledge_base` 로 가른다(비면 설비 지식베이스). */
function serve(document: DocumentRow = TWO) {
  const chunkQueries: URLSearchParams[] = [];
  signedIn();
  const knowledgeBases = serveKnowledgeBasesApi([
    knowledgeBaseAt(EQUIPMENT, 3),
    knowledgeBaseAt(COMPANY, 2),
  ]);
  network.use(
    http.get(api("/admin/documents/:id"), () => HttpResponse.json(document)),
    http.get(api("/admin/sources"), () => HttpResponse.json({ sources: [aSource()] })),
    http.get(api("/admin/documents/:id/content"), () =>
      HttpResponse.json({ blocks: [blockRow(0, { text: "본문 한 문단이다." })], total: 1 }),
    ),
    http.get(api("/admin/documents/:id/chunks"), ({ request }) => {
      const query = new URL(request.url).searchParams;
      chunkQueries.push(query);
      const company = query.get("knowledge_base") === aKnowledgeBaseId(COMPANY);
      const chunks = company ? COMPANY_CHUNKS : EQUIPMENT_CHUNKS;
      return HttpResponse.json({
        knowledge_base: company ? COMPANY : EQUIPMENT,
        index_version: company ? 2 : 3,
        chunks,
        total: chunks.length,
      });
    }),
  );
  return { chunkQueries: () => chunkQueries, knowledgeBases };
}

function render(): void {
  renderPage(<DocumentPage id={DOCUMENT_ID} />);
}

/** 머리의 지식베이스 칸. 이름이 "지식베이스" 인 용어에 딸린 설명이다. */
async function knowledgeBaseFact(): Promise<HTMLElement> {
  const term = await screen.findByText("지식베이스", { selector: "dt" });
  const fact = term.nextElementSibling;
  if (!(fact instanceof HTMLElement)) {
    throw new Error("지식베이스 칸의 설명이 없다");
  }
  return fact;
}

describe("지식베이스 둘에 든 문서의 머리", () => {
  test("지식베이스마다 한 줄씩, 버전 번호와 검색되는지를 보인다", async () => {
    serve();

    render();

    const fact = within(await knowledgeBaseFact());
    expect(await fact.findByText(/색인 버전 3에서 검색됩니다/u)).toBeTruthy();
    expect(fact.getByText(/색인 버전 2에서 검색됩니다/u)).toBeTruthy();
    expect(fact.getByText(EQUIPMENT)).toBeTruthy();
    expect(fact.getByText(COMPANY)).toBeTruthy();
  });

  test("조각이 없는 지식베이스는 검색되지 않는다고 쓴다", async () => {
    serve(
      documentRow({
        id: DOCUMENT_ID,
        indexes: [indexOf(EQUIPMENT), indexOf(COMPANY, { chunk_count: 0 })],
      }),
    );

    render();

    const fact = within(await knowledgeBaseFact());
    expect(await fact.findByText(/색인 버전 2에 없어 검색되지 않습니다/u)).toBeTruthy();
  });

  test("만드는 중인 버전은 새 색인 버전에 반영하는 중이라고 쓴다", async () => {
    serve(
      documentRow({
        id: DOCUMENT_ID,
        indexes: [
          indexOf(EQUIPMENT),
          indexOf(COMPANY),
          indexOf(COMPANY, { index_version: "building", status: "pending", chunk_count: 0 }),
        ],
      }),
    );

    render();

    const fact = within(await knowledgeBaseFact());
    expect(await fact.findByText(/새 색인 버전에 반영하는 중입니다/u)).toBeTruthy();
  });

  test("색인에 실패해 조각이 없는 지식베이스는 검색되지 않는다고 쓴다", async () => {
    serve(
      documentRow({
        id: DOCUMENT_ID,
        indexes: [
          indexOf(EQUIPMENT),
          indexOf(COMPANY, {
            status: "failed",
            chunk_count: 0,
            error_code: "embedding_unavailable",
            old_settings: false,
            missing_by_model: false,
            model_changed: false,
            copy_waiting: null,
          }),
        ],
      }),
    );

    render();

    const fact = within(await knowledgeBaseFact());
    expect(await fact.findByText(/색인 버전 2에 없어 검색되지 않습니다/u)).toBeTruthy();
  });
});

describe("조각을 읽을 지식베이스 고르기", () => {
  test("고르는 칸에 지식베이스마다 조각 수가 붙고 처음에는 이름순 첫째가 골라져 있다", async () => {
    serve();

    render();

    const picker = await screen.findByRole("combobox", { name: "지식베이스" });
    expect(
      within(picker)
        .getAllByRole("option")
        .map((option) => option.textContent),
    ).toEqual([`${EQUIPMENT} (조각 3)`, `${COMPANY} (조각 1)`]);
    expect(picker).toHaveProperty("value", aKnowledgeBaseId(EQUIPMENT));
    expect(screen.getByText("지식베이스마다 청킹이 달라 조각이 다릅니다.")).toBeTruthy();
  });

  test("고르기 전에는 지식베이스를 비운 채 읽고 서버가 이름순 첫째를 고르게 한다", async () => {
    const served = serve();

    render();
    await screen.findByText("설비 청킹의 첫 조각이다.");

    expect(served.chunkQueries()[0]?.has("knowledge_base")).toBe(false);
  });

  test("다른 지식베이스를 고르면 그 UUID 로 조각을 다시 읽고 그 지식베이스의 조각을 보인다", async () => {
    const served = serve();
    const user = userEvent.setup();
    render();
    const picker = await screen.findByRole("combobox", { name: "지식베이스" });
    await screen.findByText("설비 청킹의 첫 조각이다.");

    await user.selectOptions(picker, aKnowledgeBaseId(COMPANY));

    expect(await screen.findByText("전사 청킹의 한 조각이다.")).toBeTruthy();
    expect(screen.queryByText("설비 청킹의 첫 조각이다.")).toBeNull();
    expect(served.chunkQueries().at(-1)?.get("knowledge_base")).toBe(aKnowledgeBaseId(COMPANY));
    expect(screen.getByRole("heading", { level: 2, name: "조각 1" })).toBeTruthy();
  });

  test("지식베이스를 바꾸면 고른 조각과 칠한 자리를 비운다", async () => {
    serve();
    const user = userEvent.setup();
    render();
    const first = await screen.findByText("설비 청킹의 첫 조각이다.");
    await user.click(first);
    // 지식베이스를 고르는 칸(`<select>`)의 선택된 `<option>`도 option 역할이라 조각 목록 안으로 범위를 좁힌다.
    const selectedChunks = () =>
      within(screen.getByRole("listbox", { name: "조각" })).queryAllByRole("option", {
        selected: true,
      });
    await waitFor(() => {
      expect(selectedChunks()).toHaveLength(1);
    });

    await user.selectOptions(
      screen.getByRole("combobox", { name: "지식베이스" }),
      aKnowledgeBaseId(COMPANY),
    );

    await screen.findByText("전사 청킹의 한 조각이다.");
    expect(selectedChunks()).toHaveLength(0);
  });

  test("고른 지식베이스가 문서의 목록에서 빠지면 고른 조각을 비우고 서버가 다시 고르게 한다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const served = serve();
      let current: DocumentRow = TWO;
      network.use(http.get(api("/admin/documents/:id"), () => HttpResponse.json(current)));
      const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
      render();
      const picker = await screen.findByRole("combobox", { name: "지식베이스" });
      await screen.findByText("설비 청킹의 첫 조각이다.");
      await user.selectOptions(picker, aKnowledgeBaseId(COMPANY));
      await user.click(await screen.findByText("전사 청킹의 한 조각이다."));
      const selectedChunks = () =>
        within(screen.getByRole("listbox", { name: "조각" })).queryAllByRole("option", {
          selected: true,
        });
      await waitFor(() => {
        expect(selectedChunks()).toHaveLength(1);
      });

      // 같은 문서를 다른 그룹으로 다시 수집해 전사 지식베이스에서 빠진다. 문서는 30초마다 다시 읽힌다.
      current = documentRow({
        id: DOCUMENT_ID,
        title: TWO.title,
        indexes: [indexOf(EQUIPMENT, { chunk_count: 3 })],
      });
      await act(async () => {
        await vi.advanceTimersByTimeAsync(30_500);
      });

      await screen.findByText("설비 청킹의 첫 조각이다.");
      expect(selectedChunks()).toHaveLength(0);
      expect(served.chunkQueries().at(-1)?.has("knowledge_base")).toBe(false);
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("지식베이스 하나에만 든 문서", () => {
  test("고르는 칸이 없고 지식베이스 목록도 읽지 않는다", async () => {
    // 지식베이스 목록의 가짜 서버를 두지 않는다. 읽으려 하면 처리기가 없는 요청으로 시험이 빨개진다.
    signedIn();
    network.use(
      http.get(api("/admin/documents/:id"), () =>
        HttpResponse.json(documentRow({ id: DOCUMENT_ID, indexes: [indexOf(EQUIPMENT)] })),
      ),
      http.get(api("/admin/sources"), () => HttpResponse.json({ sources: [aSource()] })),
      http.get(api("/admin/documents/:id/content"), () =>
        HttpResponse.json({ blocks: [blockRow(0, { text: "본문 한 문단이다." })], total: 1 }),
      ),
      http.get(api("/admin/documents/:id/chunks"), () =>
        HttpResponse.json({
          knowledge_base: EQUIPMENT,
          index_version: 3,
          chunks: EQUIPMENT_CHUNKS,
          total: EQUIPMENT_CHUNKS.length,
        }),
      ),
    );

    render();

    await screen.findByText("설비 청킹의 첫 조각이다.");
    expect(screen.queryByRole("combobox", { name: "지식베이스" })).toBeNull();
    expect(screen.getByText(/색인 버전 3에서 검색됩니다/u)).toBeTruthy();
  });
});
