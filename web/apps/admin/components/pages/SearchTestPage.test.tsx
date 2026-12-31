// 검색 시험 화면(`/search`, 티켓 14, 명세 "검색 시험", 그려 둔 보드 try, try-states). 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다.
// 질문과 조건이 서버에 가는 본문, 결과 카드와 머리, 상태(읽는 중, 결과 없음, 현재 버전 없음, 읽지 못함), 서버가 거절한 까닭이 그 칸에
// 서는 것, 질문을 브라우저 저장소와 주소에 두지 않는 것을 본다.

import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, test } from "vitest";
import { aKnowledgeBase } from "../../testing/dashboard";
import { aGroupId, aKnowledgeBaseId } from "../../testing/ids";
import { aKnowledgeBaseGroup } from "../../testing/knowledgeBases";
import { api, network } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { aHit, aSearchResponse } from "../../testing/search";
import { searchRejects, searchUnavailable, serveSearch } from "../../testing/searchServer";
import { signedIn } from "../../testing/session";
import { SearchTestPage } from "./SearchTestPage";

function open(options: Parameters<typeof serveSearch>[0] = {}) {
  signedIn();
  const server = serveSearch(options);
  renderPage(<SearchTestPage />);
  return server;
}

async function ask(query: string): Promise<void> {
  const box = await screen.findByRole("textbox", { name: "질문" });
  await userEvent.clear(box);
  await userEvent.type(box, query);
}

/** 지식베이스 목록을 읽어 검색 단추가 켜질 때까지 기다렸다가 누른다. */
async function search(): Promise<void> {
  const button = await screen.findByRole("button", { name: "검색" });
  await waitFor(() => {
    expect(button.hasAttribute("disabled")).toBe(false);
  });
  await userEvent.click(button);
}

describe("검색한다", () => {
  test("질문을 넣고 검색하면 질문과 지식베이스와 기본 결과 수를 보내고 결과 머리를 보인다", async () => {
    const server = open();

    await ask("월간 점검에서 확인할 항목");
    await search();

    expect(await screen.findByRole("heading", { name: "결과 4건, 182ms 걸림" })).toBeTruthy();
    expect(server.bodies).toEqual([
      {
        query: "월간 점검에서 확인할 항목",
        knowledge_base: aKnowledgeBaseId("default"),
        top_k: 10,
      },
    ]);
  });

  test("처음 고른 지식베이스는 이름이 아니라 기본 표시(is_default)로 정한다", async () => {
    const server = open({
      knowledgeBases: [
        aKnowledgeBase({ name: "default", is_default: false }),
        aKnowledgeBase({ name: "인사 규정", is_default: true }),
      ],
    });

    await ask("월간 점검");
    await search();

    await screen.findByRole("heading", { name: "결과 4건, 182ms 걸림" });
    expect(server.bodies).toEqual([
      { query: "월간 점검", knowledge_base: aKnowledgeBaseId("인사 규정"), top_k: 10 },
    ]);
  });

  test("결과마다 순위, 점수, 문서 제목과 문서 화면 링크, 원천과 키, 근거 위치, 갱신 시각을 보인다", async () => {
    open();

    await ask("월간 점검");
    await search();

    const cards = await screen.findAllByRole("article");
    expect(cards).toHaveLength(4);
    const first = within(cards[0] ?? document.body);
    expect(first.getByText("1위")).toBeTruthy();
    expect(first.getByText("점수 0.82")).toBeTruthy();
    expect(first.getByRole("link", { name: "장비 점검 매뉴얼 v4.pdf" }).getAttribute("href")).toBe(
      "/documents/0190f2c1-0000-7000-8000-0000000000d1",
    );
    expect(first.getByText("nas-manuals")).toBeTruthy();
    expect(first.getByText("manuals/점검/장비 점검 매뉴얼 v4.pdf")).toBeTruthy();
    expect(first.getByText("12쪽, 3. 점검 주기 > 3.2 월간 점검, 표")).toBeTruthy();
    expect(within(cards[1] ?? document.body).getByText("2위")).toBeTruthy();
    expect(within(cards[3] ?? document.body).getByText("점수 0.61")).toBeTruthy();
  });

  test("더 보기를 누르면 조각 글이 펼쳐지고 접기를 누르면 접힌다", async () => {
    open();

    await ask("월간 점검");
    await search();

    const card = within((await screen.findAllByRole("article"))[1] ?? document.body);
    const more = card.getByRole("button", { name: "더 보기" });
    expect(more.getAttribute("aria-expanded")).toBe("false");
    await userEvent.click(more);
    expect(card.getByRole("button", { name: "접기" }).getAttribute("aria-expanded")).toBe("true");
    expect(
      card.getByRole("link", { name: "문서 화면에서 이 조각 보기" }).getAttribute("href"),
    ).toBe("/documents/0190f2c1-0000-7000-8000-0000000000d2");
    await userEvent.click(card.getByRole("button", { name: "접기" }));
    expect(card.getByRole("button", { name: "더 보기" })).toBeTruthy();
  });

  test("결과 수, 최소 점수, 갱신일 범위를 바꾸면 본문에 그대로 실린다", async () => {
    const server = open();

    await ask("월간 점검");
    const topK = await screen.findByRole("textbox", { name: "결과 수" });
    await userEvent.clear(topK);
    await userEvent.type(topK, "3");
    await userEvent.type(screen.getByRole("textbox", { name: /^최소 점수/ }), "0.5");
    fireEvent.change(screen.getByLabelText("이후"), { target: { value: "2026-11-01" } });
    fireEvent.change(screen.getByLabelText("이전"), { target: { value: "2026-11-30" } });
    await search();

    await screen.findByRole("heading", { name: "결과 4건, 182ms 걸림" });
    expect(server.bodies).toEqual([
      {
        query: "월간 점검",
        knowledge_base: aKnowledgeBaseId("default"),
        top_k: 3,
        min_score: 0.5,
        updated_after: new Date(2026, 10, 1).toISOString(),
        updated_before: new Date(2026, 10, 30).toISOString(),
      },
    ]);
  });

  test("지식베이스가 여럿이면 고른 지식베이스의 UUID 로 찾는다", async () => {
    const server = open({
      knowledgeBases: [aKnowledgeBase(), aKnowledgeBase({ name: "handbook" })],
    });

    await ask("월간 점검");
    await userEvent.selectOptions(await screen.findByRole("combobox", { name: "지식베이스" }), [
      "handbook",
    ]);
    await search();

    await screen.findByRole("heading", { name: "결과 4건, 182ms 걸림" });
    expect(server.bodies).toEqual([
      { query: "월간 점검", knowledge_base: aKnowledgeBaseId("handbook"), top_k: 10 },
    ]);
  });

  test("그룹을 고르면 그 UUID 로 걸러 찾고 결과 카드마다 그룹 이름을 보인다", async () => {
    const server = open({
      knowledgeBases: [
        aKnowledgeBase({
          groups: [
            aKnowledgeBaseGroup("인사 규정", { document_count: 1312 }),
            aKnowledgeBaseGroup("개발 공통"),
          ],
        }),
      ],
      // 카드마다 그 조각이 속한 그룹이 다르다.
      answer: () =>
        aSearchResponse({
          results: [
            aHit({ group_id: aGroupId("인사 규정"), group: "인사 규정" }),
            aHit({
              chunk_id: "0190f2c1-0000-7000-8000-0000000000c2",
              rank: 2,
              group_id: aGroupId("개발 공통"),
              group: "개발 공통",
            }),
          ],
        }),
    });

    await ask("월간 점검");
    await userEvent.click(await screen.findByRole("button", { name: /그룹 고르기/ }));
    // 목록의 이름 옆에 그 그룹의 문서 수가 보인다.
    expect(screen.getByText("문서 1,312건")).toBeTruthy();
    await userEvent.click(screen.getByRole("checkbox", { name: "인사 규정" }));
    await userEvent.keyboard("{Escape}");
    await search();

    const cards = await screen.findAllByRole("article");
    expect(server.bodies).toEqual([
      {
        query: "월간 점검",
        knowledge_base: aKnowledgeBaseId("default"),
        groups: [aGroupId("인사 규정")],
        top_k: 10,
      },
    ]);
    expect(within(cards[0] ?? document.body).getByText("인사 규정")).toBeTruthy();
    expect(within(cards[1] ?? document.body).getByText("개발 공통")).toBeTruthy();
  });

  test("지식베이스를 바꾸면 고른 그룹이 비고 목록은 새 지식베이스에 든 그룹이다", async () => {
    const server = open({
      knowledgeBases: [
        aKnowledgeBase({
          groups: [aKnowledgeBaseGroup("인사 규정"), aKnowledgeBaseGroup("개발 공통")],
        }),
        aKnowledgeBase({ name: "handbook", groups: [aKnowledgeBaseGroup("개발 공통")] }),
      ],
    });

    await ask("월간 점검");
    await userEvent.click(await screen.findByRole("button", { name: /그룹 고르기/ }));
    // 두 지식베이스에 모두 든 그룹을 고르고 지식베이스를 바꿔도 그 그룹이 남지 않아야 한다.
    await userEvent.click(screen.getByRole("checkbox", { name: "개발 공통" }));
    await userEvent.keyboard("{Escape}");
    expect(screen.getAllByText("개발 공통").length).toBeGreaterThan(0);
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "지식베이스" }), [
      "handbook",
    ]);

    // 거르기가 비어 칩이 사라졌고, 목록에는 새 지식베이스에 든 그룹만 있다.
    expect(screen.queryByText("개발 공통")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: /그룹 고르기/ }));
    expect(screen.queryByRole("checkbox", { name: "인사 규정" })).toBeNull();
    expect(screen.getByRole("checkbox", { name: "개발 공통", checked: false })).toBeTruthy();
    await userEvent.keyboard("{Escape}");
    await search();

    await screen.findByRole("heading", { name: "결과 4건, 182ms 걸림" });
    expect(server.bodies).toEqual([
      { query: "월간 점검", knowledge_base: aKnowledgeBaseId("handbook"), top_k: 10 },
    ]);
  });

  test("화면은 서버가 준 차례와 순위를 그대로 보이고 점수로 다시 늘어놓지 않는다", async () => {
    // 첫째의 점수가 둘째보다 낮다. 화면이 점수로 줄을 세우면 두 카드의 차례가 바뀐다.
    open({
      answer: () =>
        aSearchResponse({
          results: [
            aHit({
              chunk_id: "0190f2c1-0000-7000-8000-0000000000c9",
              title: "위쪽 문서",
              rank: 1,
              score: 0.4,
            }),
            aHit({ title: "아래쪽 문서", rank: 2, score: 0.9 }),
          ],
        }),
    });

    await ask("월간 점검");
    await search();

    const cards = await screen.findAllByRole("article");
    expect(cards.map((card) => within(card).getAllByRole("link")[0]?.textContent)).toEqual([
      "위쪽 문서",
      "아래쪽 문서",
    ]);
    expect(within(cards[0] ?? document.body).getByText("1위")).toBeTruthy();
    expect(within(cards[1] ?? document.body).getByText("2위")).toBeTruthy();
  });
});

describe("보내기 전에 막는 것", () => {
  test("질문이 비었으면 요청 없이 질문 칸에 알린다", async () => {
    const server = open();

    await search();

    expect(await screen.findByText("질문을 적으세요.")).toBeTruthy();
    expect(server.bodies).toEqual([]);
  });

  test("결과 수가 숫자가 아니면 요청 없이 그 칸에 알린다", async () => {
    const server = open();

    await ask("월간 점검");
    const topK = await screen.findByRole("textbox", { name: "결과 수" });
    await userEvent.clear(topK);
    await userEvent.type(topK, "열 개");
    await search();

    expect(await screen.findByText("결과 수는 정수로 적으세요.")).toBeTruthy();
    expect(server.bodies).toEqual([]);
  });

  test("최소 점수의 범위는 화면이 막지 않고 서버의 판정을 따른다", async () => {
    const server = open({ answer: () => searchRejects("min_score") });

    await ask("월간 점검");
    await userEvent.type(await screen.findByRole("textbox", { name: /^최소 점수/ }), "1.5");
    await search();

    expect(server.bodies).toHaveLength(1);
    expect(
      await screen.findByText(
        "최소 점수는 0 이상 1 이하의 수로 적으세요. 리랭커가 없는 지식베이스에는 쓸 수 없습니다.",
      ),
    ).toBeTruthy();
  });

  test("서버가 거절한 칸은 칸 아래에만 서고 위 알림은 따로 서지 않는다", async () => {
    open({ answer: () => searchRejects("top_k") });

    await ask("월간 점검");
    await search();

    expect(
      await screen.findByText(
        "결과 수가 허용 범위 밖입니다. 1 이상이고 서버가 정한 상한 이하인 정수로 적으세요.",
      ),
    ).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  test("서버가 거절한 칸을 고치면 그 칸의 말이 걷힌다", async () => {
    open({ answer: () => searchRejects("min_score") });

    await ask("월간 점검");
    const minScore = await screen.findByRole("textbox", { name: /^최소 점수/ });
    await userEvent.type(minScore, "1.5");
    await search();
    const message =
      "최소 점수는 0 이상 1 이하의 수로 적으세요. 리랭커가 없는 지식베이스에는 쓸 수 없습니다.";
    expect(await screen.findByText(message)).toBeTruthy();

    await userEvent.clear(minScore);

    expect(screen.queryByText(message)).toBeNull();
  });

  test("고를 지식베이스가 하나도 없으면 요청 없이 위 알림으로 알린다", async () => {
    const server = open({ knowledgeBases: [] });

    await ask("월간 점검");
    await search();

    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText("검색할 수 없습니다")).toBeTruthy();
    expect(within(alert).getByText("찾을 지식베이스를 고르세요.")).toBeTruthy();
    expect(server.bodies).toEqual([]);
  });

  test("서버가 칸을 가리지 못하고 거절하면 위 알림으로 선다", async () => {
    open({ answer: () => searchRejects("knowledge_base") });

    await ask("월간 점검");
    await search();

    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText("검색하지 못했습니다")).toBeTruthy();
    expect(within(alert).getByText("입력한 값이 맞지 않습니다. 고쳐서 다시 하세요.")).toBeTruthy();
  });
});

describe("상태", () => {
  test("검색하는 동안 읽는 중 표시가 서고 단추가 잠긴다", async () => {
    let release: (() => void) | undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    signedIn();
    serveSearch();
    network.use(
      http.post(api("/admin/search"), async () => {
        await gate;
        return HttpResponse.json(aSearchResponse());
      }),
    );
    renderPage(<SearchTestPage />);

    await ask("월간 점검");
    await search();

    expect(await screen.findByRole("progressbar", { name: "검색하는 중" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "검색" }).getAttribute("aria-busy")).toBe("true");
    release?.();
    expect(await screen.findByRole("heading", { name: "결과 4건, 182ms 걸림" })).toBeTruthy();
    expect(screen.queryByRole("progressbar", { name: "검색하는 중" })).toBeNull();
  });

  test("결과가 없으면 0건과 걸린 시간, 다음에 해 볼 일을 보인다", async () => {
    open({ answer: () => aSearchResponse({ results: [], took_ms: 95.6 }) });

    await ask("없는 말");
    await search();

    expect(await screen.findByRole("heading", { name: "결과 0건, 96ms 걸림" })).toBeTruthy();
    expect(screen.getByText("맞는 조각이 없습니다.")).toBeTruthy();
    expect(
      screen.getByText(
        "질문을 다른 말로 바꾸거나, 최소 점수를 낮추거나, 갱신일 범위를 넓혀 보세요.",
      ),
    ).toBeTruthy();
    expect(screen.queryByRole("article")).toBeNull();
  });

  test("현재 색인 버전이 없는 지식베이스는 지식베이스 목록으로 가려 알리고 검색을 보내지 않는다", async () => {
    const server = open({ knowledgeBases: [aKnowledgeBase({ current_index_version: null })] });

    expect(
      await screen.findByText("지식베이스 default에는 아직 현재 색인 버전이 없습니다"),
    ).toBeTruthy();
    await ask("월간 점검");
    expect(screen.getByRole("button", { name: "검색" })).toHaveProperty("disabled", true);
    expect(server.bodies).toEqual([]);
  });

  test("서버가 검색을 못 하면 알림과 요청 식별자를 보이고 적은 질문은 그대로 둔다", async () => {
    open({ answer: () => searchUnavailable() });

    await ask("월간 점검");
    await search();

    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText("검색하지 못했습니다")).toBeTruthy();
    expect(
      within(alert).getByText("지금은 검색을 쓸 수 없습니다. 잠시 뒤에 다시 하세요."),
    ).toBeTruthy();
    expect(within(alert).getByText("0190f2c1-0000-7000-8000-000000000001")).toBeTruthy();
    expect(screen.getByRole("textbox", { name: "질문" })).toHaveProperty("value", "월간 점검");
  });

  test.each([
    {
      cause: "qdrant_unreachable",
      message:
        "Qdrant에 닿지 못했습니다. 문서와 조각은 그대로 있습니다. Qdrant 컨테이너가 돌고 있는지 확인한 뒤 다시 검색하세요. MCP 클라이언트의 검색도 오류를 받습니다.",
    },
    {
      cause: "qdrant_refused",
      message:
        "Qdrant가 요청을 거절했습니다. 대시보드에 알림이 있으면 그대로 따르고, 없으면 Qdrant 컨테이너의 로그에서 까닭을 확인하세요. MCP 클라이언트의 검색도 오류를 받습니다.",
    },
    {
      cause: "embedding_model_changed",
      message:
        "임베딩 모델이 바뀌어 지금 색인으로는 검색할 수 없습니다. 재색인이 끝나면 다시 검색됩니다. 재색인 중이 아니면 지식베이스 화면에서 '재색인 시작'을 누르세요. MCP 클라이언트의 검색도 그때까지 오류를 받습니다.",
    },
  ])("까닭이 $cause 이면 그 까닭의 글과 요청 식별자를 보인다", async ({ cause, message }) => {
    open({ answer: () => searchUnavailable(cause) });

    await ask("월간 점검");
    await search();

    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText("지금은 검색할 수 없습니다")).toBeTruthy();
    expect(within(alert).getByText(message)).toBeTruthy();
    expect(within(alert).getByText("0190f2c1-0000-7000-8000-000000000001")).toBeTruthy();
  });

  test("검색 사본을 채우는 중이면 검색한 지식베이스의 이름과 대시보드 링크를 보인다", async () => {
    open({
      knowledgeBases: [aKnowledgeBase({ name: "전사 지식" })],
      answer: () => searchUnavailable("search_copy_filling"),
    });

    await ask("월간 점검");
    await search();

    expect(await screen.findByText("검색을 준비하는 중입니다")).toBeTruthy();
    expect(
      screen.getByText(
        "전사 지식의 검색 사본을 조각에서 다시 채우고 있습니다. 다 채우면 저절로 검색됩니다. MCP 클라이언트의 검색도 그때까지 오류를 받습니다.",
      ),
    ).toBeTruthy();
    expect(screen.getByRole("link", { name: "대시보드에서 진행 보기" }).getAttribute("href")).toBe(
      "/",
    );
    expect(screen.queryByRole("alert")).toBeNull();
  });

  test("검색한 뒤에 지식베이스를 바꿔도 채우는 중의 알림은 검색한 지식베이스를 말한다", async () => {
    open({
      knowledgeBases: [aKnowledgeBase(), aKnowledgeBase({ name: "handbook" })],
      answer: () => searchUnavailable("search_copy_filling"),
    });

    await ask("월간 점검");
    await search();
    expect(await screen.findByText(/^default의 검색 사본을/)).toBeTruthy();
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "지식베이스" }), [
      "handbook",
    ]);

    expect(screen.getByText(/^default의 검색 사본을/)).toBeTruthy();
    expect(screen.queryByText(/^handbook의 검색 사본을/)).toBeNull();
  });

  test("화면이 모르는 까닭이면 까닭이 없는 때의 글을 보인다", async () => {
    open({ answer: () => searchUnavailable("something_new") });

    await ask("월간 점검");
    await search();

    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText("검색하지 못했습니다")).toBeTruthy();
    expect(
      within(alert).getByText("지금은 검색을 쓸 수 없습니다. 잠시 뒤에 다시 하세요."),
    ).toBeTruthy();
  });

  test("서버에 닿지 못했을 때도 알리고 다시 검색하면 알림이 걷힌다", async () => {
    open({ answer: (nth) => (nth === 1 ? Response.error() : aSearchResponse()) });

    await ask("월간 점검");
    await search();
    expect(await screen.findByText("서버에 닿지 못했습니다. 잠시 뒤에 다시 하세요.")).toBeTruthy();

    await search();

    expect(await screen.findByRole("heading", { name: "결과 4건, 182ms 걸림" })).toBeTruthy();
    expect(screen.queryByText("검색하지 못했습니다")).toBeNull();
  });

  test("계약과 다른 응답을 받아도 검색하는 중에 갇히지 않고 실패로 알린다", async () => {
    const hit = aHit();
    open({
      answer: () =>
        HttpResponse.json({
          ...aSearchResponse(),
          results: [{ ...hit, location: { ...hit.location, block_range: [1] } }],
        }),
    });

    await ask("월간 점검");
    await search();

    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText("검색하지 못했습니다")).toBeTruthy();
    expect(screen.queryByRole("progressbar", { name: "검색하는 중" })).toBeNull();
  });

  test("지식베이스 목록을 읽지 못하면 알리고 검색 단추를 잠근다", async () => {
    signedIn();
    network.use(http.get(api("/admin/knowledge-bases"), () => HttpResponse.error()));
    renderPage(<SearchTestPage />);

    expect(await screen.findByText(/서버에 닿지 않습니다/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "검색" })).toHaveProperty("disabled", true);
  });

  test("지식베이스 목록을 읽었는데 비어 있으면 읽는 중이 아니라 없다고 알린다", async () => {
    open({ knowledgeBases: [] });

    expect(await screen.findByRole("option", { name: "지식베이스가 없습니다" })).toBeTruthy();
    expect(screen.queryByRole("option", { name: "읽는 중" })).toBeNull();
  });
});

describe("질문은 저장하지 않는다", () => {
  test("화면에 약속을 적어 둔다", async () => {
    open();

    expect(await screen.findByText("질문은 저장하지 않습니다.")).toBeTruthy();
  });

  test("질문 칸은 브라우저의 입력 기록에 올리지 않게 자동 완성을 끈다", async () => {
    open();

    const box = await screen.findByRole("textbox", { name: "질문" });

    expect(box.getAttribute("autocomplete")).toBe("off");
  });

  test("검색해도 질문은 주소나 브라우저 저장소에 남지 않는다", async () => {
    open();

    await ask("비밀스러운 질문");
    await search();
    await screen.findByRole("heading", { name: "결과 4건, 182ms 걸림" });

    expect(location.search).toBe("");
    expect(location.hash).toBe("");
    // 키가 하나도 없으니 질문이 키에도 값에도 들어 있을 수 없다.
    expect(Object.keys(localStorage)).toEqual([]);
    expect(Object.keys(sessionStorage)).toEqual([]);
  });
});

describe("탐색", () => {
  test("옆 탐색에 검색 시험 줄이 서고 이 화면이 지금 화면이다", async () => {
    open();

    const link = await screen.findByRole("link", { name: "검색 시험" });

    expect(link.getAttribute("href")).toBe("/search");
    expect(link.getAttribute("aria-current")).toBe("page");
  });
});
