// 평가 세트 하나의 화면(`/evaluations/sets/{id}`, eval-screen 티켓 07). 확인 필요 알림, 세트의 문서가 든 지식베이스 표,
// 질의의 표와 거르기와 "50건 더 보기", 질의의 추가·수정·삭제 창, 세트의 수정·삭제를 본다. 화면을 jsdom 에 그리고 HTTP 만
// MSW 가 받는다.

import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, test, vi } from "vitest";
import type { EvaluationQuery } from "../../api/evaluations";
import { SLOW_INTERVAL_MS } from "../../hooks/usePolledRead";
import { serveEvaluations, type EvaluationScene } from "../../testing/evaluationServer";
import { anEvidence, aQuery, aSetDetail, coverageOf } from "../../testing/evaluations";
import { anEvaluationId } from "../../testing/ids";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn, visited } from "../../testing/session";
import { aSource } from "../../testing/sources";
import { EvaluationSetPage } from "./EvaluationSetPage";

const SET_ID = anEvaluationId("set", "사내 규정 질의");

const TRAVEL = aQuery("해외 출장 숙박비 상한은 직급마다 얼마인가요?", {
  style_auto: true,
  tags: ["출장비", "표"],
  evidence: [anEvidence("passage", "policies/출장 규정.docx", { passage: "숙박비는 실비다" })],
});
const PENSION = aQuery("퇴직연금 중도 인출 조건", {
  style: "keyword",
  tags: ["복리후생"],
  evidence: [anEvidence("page", "policies/퇴직연금 규정.pdf", { page: 12 })],
});
const LEAVE = aQuery("연차는 입사 첫해에 며칠 생기나요?", {
  evidence: [
    anEvidence("passage", "policies/취업 규칙.pdf"),
    anEvidence("document", "policies/안내.docx"),
  ],
});
const GONE = aQuery("명예퇴직 신청 자격은 무엇인가요?", {
  evidence: [
    anEvidence("passage", "policies/명예퇴직 안내.docx", {
      problem: "document_deleted",
      present: false,
    }),
  ],
});
const PARTNER = aQuery("협력사 등록 절차", {
  style: "keyword",
  evidence: [
    anEvidence("document", "sales/등록 안내.pdf", {
      source: "nas-sales",
      problem: "document_not_in_knowledge_base",
    }),
  ],
});

const QUERIES = [TRAVEL, PENSION, LEAVE, GONE, PARTNER];

const DETAIL = aSetDetail("사내 규정 질의", {
  description: "인사팀이 모은 규정 질의입니다.",
  query_count: 5,
  tags: ["복리후생", "출장비", "표"],
  document_count: 41,
  needs_check: {
    query_count: 2,
    problems: [
      { problem: "document_deleted", query_count: 1 },
      { problem: "document_not_in_knowledge_base", query_count: 1 },
    ],
    knowledge_base: { id: "0190f2c1-0000-7000-8000-000000000009", name: "전사 지식" },
  },
  knowledge_bases: [coverageOf("전사 지식", 39), coverageOf("영업 지원", 6)],
});

const SCENE: EvaluationScene = { detail: DETAIL, queries: QUERIES };

function open(scene: EvaluationScene = SCENE, address = `/evaluations/sets/${SET_ID}`) {
  signedIn();
  history.replaceState(null, "", address);
  const server = serveEvaluations([scene], (query) =>
    query.endsWith("?") ? "sentence" : "keyword",
  );
  network.use(
    http.get(api("/admin/sources"), () =>
      HttpResponse.json({
        sources: [aSource({ name: "nas-policies" }), aSource({ name: "nas-sales" })],
      }),
    ),
  );
  renderPage(<EvaluationSetPage id={SET_ID} />);
  return server;
}

async function queries() {
  return screen.findByRole("table", { name: "질의" });
}

async function rowOf(text: string) {
  return within(await queries()).getByRole("row", { name: new RegExp(text.slice(0, 6), "u") });
}

function sent(server: { readonly calls: readonly { readonly body: unknown }[] }): unknown[] {
  return server.calls.map((call) => call.body);
}

describe("화면의 머리와 알림", () => {
  test("경로, 이름, 설명과 수정한 때를 보이고 CSV 와 평가 시작 단추는 없다", async () => {
    open();

    expect(await screen.findByRole("heading", { level: 1, name: "사내 규정 질의" })).toBeTruthy();
    const path = screen.getByRole("navigation", { name: "경로" });
    expect(within(path).getByRole("link", { name: "검색 평가" }).getAttribute("href")).toBe(
      "/evaluations",
    );
    expect(within(path).getByRole("link", { name: "평가 세트" }).getAttribute("href")).toBe(
      "/evaluations?tab=sets",
    );
    expect(screen.getByText("인사팀이 모은 규정 질의입니다.", { exact: false })).toBeTruthy();
    expect(screen.getByText(/12-09 17:32에 수정했습니다\./u)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /CSV|평가 시작/u })).toBeNull();
  });

  test("확인 필요한 질의의 수와 까닭마다의 수를 지식베이스 이름과 함께 알린다", async () => {
    open();

    expect(await screen.findByText("기대 근거를 확인해야 하는 질의가 2건 있습니다")).toBeTruthy();
    expect(
      screen.getByText(
        "문서가 삭제된 것이 1건, 최근에 돌린 전사 지식에 없는 문서를 가리키는 것이 1건입니다. 기대 근거를 수정하거나 문서가 다시 들어올 때까지 지표에서 빠집니다.",
      ),
    ).toBeTruthy();
  });

  test("알림의 단추는 확인 필요만 거르고 주소에 싣는다", async () => {
    const server = open();
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "2건만 보기" }));

    expect(location.search).toBe("?needs_check=true");
    await waitFor(() => {
      expect(server.queryReads.at(-1)?.get("needs_check")).toBe("true");
    });
    const only: HTMLInputElement = screen.getByRole("checkbox", { name: /확인 필요만 보기/u });
    expect(only.checked).toBe(true);
  });

  test("알림의 단추는 다른 거르기를 풀어 그 수의 질의가 모두 보이게 한다", async () => {
    open(SCENE, `/evaluations/sets/${SET_ID}?style=keyword&tag=${encodeURIComponent("표")}`);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "2건만 보기" }));

    expect(location.search).toBe("?needs_check=true");
  });

  test("확인할 질의가 없으면 알림이 없다", async () => {
    open({
      detail: { ...DETAIL, needs_check: { query_count: 0, problems: [], knowledge_base: null } },
      queries: [TRAVEL],
    });

    await queries();
    expect(screen.queryByText(/기대 근거를 확인해야 하는/u)).toBeNull();
  });
});

describe("문서가 든 지식베이스", () => {
  test("세트의 문서 가운데 지식베이스마다 든 수를 보이고 최근 평가 칸은 없다", async () => {
    open();

    const table = await screen.findByRole("table", { name: "세트의 문서가 든 지식베이스" });
    const row = within(table).getByRole("row", { name: /전사 지식/u });
    expect(row.textContent).toContain("41건 중 39건");
    expect(within(table).queryByRole("columnheader", { name: "최근 평가" })).toBeNull();
    expect(screen.getByText(/가리키는 문서 41건이 어디에/u)).toBeTruthy();
  });
});

describe("질의의 표", () => {
  test("질의마다 문체, 꼬리표, 기대 근거를 보이고 UUID 를 글자로 보이지 않는다", async () => {
    open();

    const travel = await rowOf(TRAVEL.query);
    expect(within(travel).getByText("문장형")).toBeTruthy();
    expect(within(travel).getByText("자동")).toBeTruthy();
    expect(within(travel).getByText("출장비, 표")).toBeTruthy();
    expect(travel.textContent).toContain("nas-policies");
    const link = within(travel).getByRole("link", { name: "policies/출장 규정.docx" });
    expect(link.getAttribute("href")).toBe(
      `/documents/${anEvaluationId("document", "nas-policies/policies/출장 규정.docx")}`,
    );
    expect(within(travel).getByText("문서와 글귀")).toBeTruthy();
    const pension = await rowOf(PENSION.query);
    expect(within(pension).getByText("문서와 쪽, 12쪽")).toBeTruthy();
    expect(within(pension).queryByText("자동")).toBeNull();
    const leave = await rowOf(LEAVE.query);
    expect(within(leave).getByText("없음")).toBeTruthy();
    expect(within(leave).getByText("문서와 글귀, 외 1곳")).toBeTruthy();
    expect(document.body.textContent).not.toMatch(/[0-9a-f]{8}-[0-9a-f]{4}-/u);
  });

  test("지금 문서와 맞지 않는 근거는 까닭을 보이고, 없는 문서는 누를 수 없다", async () => {
    open();

    const gone = await rowOf(GONE.query);
    expect(within(gone).getByText("문서가 삭제됐습니다")).toBeTruthy();
    expect(within(gone).queryByRole("link", { name: /명예퇴직 안내/u })).toBeNull();
    const partner = await rowOf(PARTNER.query);
    expect(within(partner).getByText("전사 지식에 없는 문서입니다")).toBeTruthy();
  });

  test("전체 수를 보인다", async () => {
    open();

    const heading = await screen.findByRole("heading", { level: 2, name: "질의" });
    expect(heading.parentElement?.textContent).toContain("5건");
  });

  test("질의가 없으면 추가를 안내한다", async () => {
    open({ detail: aSetDetail("사내 규정 질의"), queries: [] });

    expect(await screen.findByText("아직 질의가 없습니다. 질의를 추가하세요.")).toBeTruthy();
  });

  test("거른 조건에 맞는 질의가 없으면 그렇게 적는다", async () => {
    open(SCENE, `/evaluations/sets/${SET_ID}?kind=page&style=sentence`);

    expect(await screen.findByText("거른 조건에 맞는 질의가 없습니다.")).toBeTruthy();
  });

  test("쉰 건을 넘으면 50건 더 보기로 이어 읽는다", async () => {
    const many = Array.from({ length: 60 }, (_, index) => aQuery(`질의 ${String(index)}`));
    open({ detail: { ...DETAIL, query_count: 60 }, queries: many });
    const user = userEvent.setup();

    const table = await queries();
    expect(within(table).getAllByRole("row")).toHaveLength(51);
    await user.click(screen.getByRole("button", { name: "50건 더 보기" }));

    await waitFor(() => {
      expect(within(table).getAllByRole("row")).toHaveLength(61);
    });
    expect(screen.queryByRole("button", { name: "50건 더 보기" })).toBeNull();
  });
});

describe("거르기", () => {
  test("고른 조건을 주소에 싣고 그 조건으로 읽는다", async () => {
    const server = open();
    const user = userEvent.setup();
    await queries();

    await user.selectOptions(screen.getByRole("combobox", { name: "문체" }), "keyword");
    await user.selectOptions(screen.getByRole("combobox", { name: "꼬리표" }), "복리후생");
    await user.selectOptions(screen.getByRole("combobox", { name: "기대 근거" }), "page");

    expect(new URL(location.href).search).toBe(
      "?style=keyword&tag=%EB%B3%B5%EB%A6%AC%ED%9B%84%EC%83%9D&kind=page",
    );
    await waitFor(() => {
      const last = server.queryReads.at(-1);
      expect([last?.get("style"), last?.get("tag"), last?.get("evidence_kind")]).toEqual([
        "keyword",
        "복리후생",
        "page",
      ]);
    });
  });

  test("꼬리표 없음은 untagged 로 읽는다", async () => {
    const server = open();
    const user = userEvent.setup();
    await queries();

    await user.selectOptions(screen.getByRole("combobox", { name: "꼬리표" }), "꼬리표 없음");

    await waitFor(() => {
      expect(server.queryReads.at(-1)?.get("untagged")).toBe("true");
    });
    expect(location.search).toBe("?untagged=true");
  });

  test("주소의 조건으로 처음부터 거른다", async () => {
    open(SCENE, `/evaluations/sets/${SET_ID}?style=keyword`);

    const table = await queries();
    expect(within(table).getAllByRole("row")).toHaveLength(3);
    const style: HTMLSelectElement = screen.getByRole("combobox", { name: "문체" });
    expect(style.value).toBe("keyword");
  });
});

/** 질의 창의 "원천" 칸에 원천 목록이 실릴 때까지 기다린다. */
async function sourcesLoaded(dialog: HTMLElement): Promise<void> {
  await within(dialog).findAllByRole("option", { name: "nas-sales" });
}

function evidence(dialog: HTMLElement, number: number) {
  return within(within(dialog).getByRole("group", { name: `기대 근거 ${String(number)}` }));
}

describe("질의 추가", () => {
  async function openAdd(user: ReturnType<typeof userEvent.setup>) {
    await user.click(await screen.findByRole("button", { name: "질의 추가" }));
    const dialog = screen.getByRole("dialog", { name: "질의 추가" });
    await sourcesLoaded(dialog);
    return dialog;
  }

  test("고르지 않은 문체는 비워 보내고, 저장 전에 추정을 자동과 함께 보인다", async () => {
    const server = open();
    const user = userEvent.setup();
    const dialog = await openAdd(user);

    await user.type(within(dialog).getByRole("textbox", { name: "질의" }), "병가 일수는?");
    await waitFor(() => {
      expect(server.previews.at(-1)).toBe("병가 일수는?");
    });
    const style: HTMLSelectElement = within(dialog).getByRole("combobox", { name: "문체" });
    await waitFor(() => {
      expect(style.value).toBe("sentence");
    });
    expect(within(dialog).getByText("자동")).toBeTruthy();

    await user.type(within(dialog).getByRole("textbox", { name: "꼬리표 선택" }), "휴가, 근무");
    const first = evidence(dialog, 1);
    await user.selectOptions(first.getByRole("combobox", { name: "원천" }), "nas-policies");
    await user.type(first.getByRole("textbox", { name: "문서 키" }), "policies/취업 규칙.pdf");
    await user.type(first.getByRole("textbox", { name: "글귀" }), "병가는 60일이다");
    await user.click(within(dialog).getByRole("button", { name: "저장" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(sent(server)).toEqual([
      {
        query: "병가 일수는?",
        style: null,
        tags: ["휴가", "근무"],
        evidence: [
          {
            kind: "passage",
            source: "nas-policies",
            key: "policies/취업 규칙.pdf",
            passage: "병가는 60일이다",
          },
        ],
      },
    ]);
  });

  test("고른 문체는 보내고 자동 표시가 사라진다", async () => {
    const server = open();
    const user = userEvent.setup();
    const dialog = await openAdd(user);

    await user.type(within(dialog).getByRole("textbox", { name: "질의" }), "병가 일수는?");
    await user.selectOptions(within(dialog).getByRole("combobox", { name: "문체" }), "keyword");
    expect(within(dialog).queryByText("자동")).toBeNull();
    const first = evidence(dialog, 1);
    await user.click(first.getByRole("radio", { name: "문서만" }));
    await user.type(first.getByRole("textbox", { name: "문서 키" }), "a.pdf");
    await user.click(within(dialog).getByRole("button", { name: "저장" }));

    await waitFor(() => {
      expect(sent(server)).toEqual([
        {
          query: "병가 일수는?",
          style: "keyword",
          tags: [],
          evidence: [{ kind: "document", source: "nas-policies", key: "a.pdf" }],
        },
      ]);
    });
  });

  test("쪽 방식은 쪽을 숫자로 보내고, 근거를 더 넣고 뺀다", async () => {
    const server = open();
    const user = userEvent.setup();
    const dialog = await openAdd(user);

    await user.type(within(dialog).getByRole("textbox", { name: "질의" }), "q");
    await user.click(within(dialog).getByRole("button", { name: "기대 근거 추가" }));
    await user.click(within(dialog).getByRole("button", { name: "기대 근거 추가" }));
    await user.click(within(dialog).getByRole("button", { name: "기대 근거 2 빼기" }));
    const second = evidence(dialog, 2);
    await user.click(second.getByRole("radio", { name: "문서와 쪽" }));
    await user.type(second.getByRole("textbox", { name: "문서 키" }), "b.pdf");
    await user.type(second.getByRole("textbox", { name: "쪽" }), "12");
    const first = evidence(dialog, 1);
    await user.click(first.getByRole("radio", { name: "문서만" }));
    await user.type(first.getByRole("textbox", { name: "문서 키" }), "a.pdf");
    await user.selectOptions(second.getByRole("combobox", { name: "원천" }), "nas-sales");
    await user.click(within(dialog).getByRole("button", { name: "저장" }));

    await waitFor(() => {
      expect(sent(server)).toEqual([
        {
          query: "q",
          style: null,
          tags: [],
          evidence: [
            { kind: "document", source: "nas-policies", key: "a.pdf" },
            { kind: "page", source: "nas-sales", key: "b.pdf", page: 12 },
          ],
        },
      ]);
    });
  });

  test("비어 있는 칸은 보내기 전에 알린다", async () => {
    const server = open();
    const user = userEvent.setup();
    const dialog = await openAdd(user);

    await user.click(within(dialog).getByRole("button", { name: "저장" }));

    expect(within(dialog).getByText("질의를 적으세요.")).toBeTruthy();
    expect(within(dialog).getByText("문서 키를 적으세요.")).toBeTruthy();
    expect(within(dialog).getByText("글귀를 적으세요.")).toBeTruthy();
    expect(server.calls).toEqual([]);
  });

  test("쪽이 1 이상의 정수가 아니면 알린다", async () => {
    const server = open();
    const user = userEvent.setup();
    const dialog = await openAdd(user);

    await user.type(within(dialog).getByRole("textbox", { name: "질의" }), "q");
    const first = evidence(dialog, 1);
    await user.click(first.getByRole("radio", { name: "문서와 쪽" }));
    await user.type(first.getByRole("textbox", { name: "문서 키" }), "a.pdf");
    await user.type(first.getByRole("textbox", { name: "쪽" }), "1.5");
    await user.click(within(dialog).getByRole("button", { name: "저장" }));

    expect(within(dialog).getByText("쪽은 1 이상의 정수로 적습니다.")).toBeTruthy();
    expect(server.calls).toEqual([]);
  });

  test.each([
    [
      "passage_not_in_document",
      "문서와 글귀",
      "글귀",
      "이 글귀가 문서에 없습니다. 문서의 문장을 그대로 옮겨 적거나 방식을 바꾸세요.",
    ],
    [
      "evidence_document_not_found",
      "문서만",
      null,
      "그 원천에 이 키의 문서가 없거나 삭제됐습니다. 원천과 문서 키를 확인하세요.",
    ],
    [
      "page_not_in_document",
      "문서와 쪽",
      "쪽",
      "이 쪽이 문서에 없습니다. 문서의 쪽 번호를 확인하거나 방식을 바꾸세요.",
    ],
  ] as const)(
    "서버가 %s 로 거절하면 그 기대 근거에 알린다",
    async (code, method, field, message) => {
      open();
      network.use(
        http.post(api("/admin/evaluation-sets/:set_id/queries"), () =>
          HttpResponse.json({ ...problem(code, "거절", 422), evidence_index: 1 }, { status: 422 }),
        ),
      );
      const user = userEvent.setup();
      const dialog = await openAdd(user);

      await user.type(within(dialog).getByRole("textbox", { name: "질의" }), "q");
      await user.click(within(dialog).getByRole("button", { name: "기대 근거 추가" }));
      for (const number of [1, 2]) {
        const block = evidence(dialog, number);
        await user.click(block.getByRole("radio", { name: method }));
        await user.type(block.getByRole("textbox", { name: "문서 키" }), `${String(number)}.pdf`);
        if (field !== null) {
          await user.type(block.getByRole("textbox", { name: field }), "1");
        }
      }
      await user.click(within(dialog).getByRole("button", { name: "저장" }));

      const second = evidence(dialog, 2);
      expect(await second.findByText(message)).toBeTruthy();
      expect(evidence(dialog, 1).queryByText(message)).toBeNull();
    },
  );

  test("삭제한 원천은 선택지에 내지 않는다", async () => {
    open();
    network.use(
      http.get(api("/admin/sources"), () =>
        HttpResponse.json({
          sources: [
            aSource({ name: "nas-old", deleted_at: "2026-12-01T00:00:00Z" }),
            aSource({ name: "nas-policies" }),
            aSource({ name: "nas-sales" }),
          ],
        }),
      ),
    );
    const user = userEvent.setup();
    const dialog = await openAdd(user);

    const select: HTMLSelectElement = evidence(dialog, 1).getByRole("combobox", { name: "원천" });
    expect(select.value).toBe("nas-policies");
    expect([...select.options].map((option) => option.value)).toEqual([
      "nas-policies",
      "nas-sales",
    ]);
  });

  test("원천 목록을 읽지 못하면 창에 알린다", async () => {
    open();
    network.use(
      http.get(api("/admin/sources"), () =>
        HttpResponse.json(problem("internal_error", "원천을 읽지 못했습니다", 500), {
          status: 500,
        }),
      ),
    );
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "질의 추가" }));
    const dialog = screen.getByRole("dialog", { name: "질의 추가" });

    expect(await within(dialog).findByText("원천 목록을 읽지 못했습니다")).toBeTruthy();
  });

  test("추정이 실패하면 앞 글의 추정을 남기지 않는다", async () => {
    const server = open();
    const user = userEvent.setup();
    const dialog = await openAdd(user);
    const query = within(dialog).getByRole("textbox", { name: "질의" });
    await user.type(query, "병가 일수는?");
    expect(await within(dialog).findByText("자동")).toBeTruthy();

    network.use(
      http.post(api("/admin/evaluation-query-style-preview"), () =>
        HttpResponse.json(problem("internal_error", "오류", 500), { status: 500 }),
      ),
    );
    await user.type(query, " 다시");

    await waitFor(() => {
      expect(within(dialog).queryByText("자동")).toBeNull();
    });
    expect(server.calls).toEqual([]);
  });

  test("기대 근거가 스무 개면 더 넣지 못한다", async () => {
    open();
    const user = userEvent.setup();
    const dialog = await openAdd(user);
    const add = within(dialog).getByRole("button", { name: "기대 근거 추가" });

    for (let count = 1; count < 20; count += 1) {
      await user.click(add);
    }

    expect(within(dialog).getByRole("group", { name: "기대 근거 20" })).toBeTruthy();
    expect(add.hasAttribute("disabled")).toBe(true);
  });
});

describe("질의 수정과 삭제", () => {
  async function openEdit(user: ReturnType<typeof userEvent.setup>, query: EvaluationQuery) {
    await user.click(within(await queries()).getByRole("button", { name: query.query }));
    const dialog = screen.getByRole("dialog", { name: "질의 수정" });
    await sourcesLoaded(dialog);
    return dialog;
  }

  test("저장된 값을 채워 보이고, 자동인 문체를 건드리지 않으면 비워 보낸다", async () => {
    const server = open();
    const user = userEvent.setup();
    const dialog = await openEdit(user, TRAVEL);

    const text: HTMLTextAreaElement = within(dialog).getByRole("textbox", { name: "질의" });
    expect(text.value).toBe(TRAVEL.query);
    expect(within(dialog).getByText("자동")).toBeTruthy();
    const passage: HTMLTextAreaElement = evidence(dialog, 1).getByRole("textbox", { name: "글귀" });
    expect(passage.value).toBe("숙박비는 실비다");
    await user.click(within(dialog).getByRole("button", { name: "저장" }));

    await waitFor(() => {
      expect(sent(server)).toEqual([
        {
          query: TRAVEL.query,
          style: null,
          tags: ["출장비", "표"],
          evidence: [
            {
              kind: "passage",
              source: "nas-policies",
              key: "policies/출장 규정.docx",
              passage: "숙박비는 실비다",
            },
          ],
        },
      ]);
    });
    expect(server.calls[0]?.method).toBe("PUT");
  });

  test("사람이 고른 문체는 그대로 보낸다", async () => {
    const server = open();
    const user = userEvent.setup();
    const dialog = await openEdit(user, PENSION);

    expect(within(dialog).queryByText("자동")).toBeNull();
    await user.click(within(dialog).getByRole("button", { name: "저장" }));

    await waitFor(() => {
      expect(sent(server)).toEqual([expect.objectContaining({ style: "keyword" })]);
    });
  });

  test("줄의 메뉴에서 삭제를 확인하고 지운다", async () => {
    const server = open();
    const user = userEvent.setup();

    await user.click(
      within(await rowOf(TRAVEL.query)).getByRole("button", { name: `${TRAVEL.query} 동작` }),
    );
    await user.click(screen.getByRole("menuitem", { name: "삭제" }));
    const dialog = screen.getByRole("dialog", { name: "질의를 삭제합니다" });
    expect(
      within(dialog).getByText("이 질의를 삭제합니다. 지난 평가 실행에는 그때의 사본이 남습니다."),
    ).toBeTruthy();
    await user.click(within(dialog).getByRole("button", { name: "질의 삭제" }));

    await waitFor(() => {
      expect(screen.queryByRole("button", { name: TRAVEL.query })).toBeNull();
    });
    expect(server.calls.map((call) => call.method)).toEqual(["DELETE"]);
  });
});

describe("세트의 수정과 삭제", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  async function pick(user: ReturnType<typeof userEvent.setup>, item: string) {
    await user.click(await screen.findByRole("button", { name: "평가 세트 동작" }));
    await user.click(screen.getByRole("menuitem", { name: item }));
  }

  test("이름과 설명을 채워 보이고 고친 칸만 보낸다", async () => {
    const server = open();
    const user = userEvent.setup();

    await pick(user, "이름과 설명 수정");
    const dialog = screen.getByRole("dialog", { name: "평가 세트 수정" });
    const name: HTMLInputElement = within(dialog).getByRole("textbox", { name: "이름" });
    expect(name.value).toBe("사내 규정 질의");
    await user.clear(name);
    await user.type(name, "규정 질의");
    await user.click(within(dialog).getByRole("button", { name: "저장" }));

    expect(await screen.findByRole("heading", { level: 1, name: "규정 질의" })).toBeTruthy();
    expect(sent(server)).toEqual([{ name: "규정 질의" }]);
  });

  test("창을 연 사이 다른 운영자가 고친 설명은 이름만 저장할 때 보내지 않는다", async () => {
    // 창을 연 사이의 30초마다 읽기를 앞당긴다.
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const server = open();
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });

    await pick(user, "이름과 설명 수정");
    const dialog = screen.getByRole("dialog", { name: "평가 세트 수정" });
    network.use(
      http.get(api("/admin/evaluation-sets/:set_id"), () =>
        HttpResponse.json({ ...DETAIL, description: "다른 운영자가 고친 설명입니다." }),
      ),
    );
    await act(() => vi.advanceTimersByTimeAsync(SLOW_INTERVAL_MS));
    await screen.findByText("다른 운영자가 고친 설명입니다.", { exact: false });
    const name = within(dialog).getByRole("textbox", { name: "이름" });
    await user.clear(name);
    await user.type(name, "규정 질의");
    await user.click(within(dialog).getByRole("button", { name: "저장" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(sent(server)).toEqual([{ name: "규정 질의" }]);
  });

  test("삭제하면 평가 세트 목록으로 간다", async () => {
    open();
    const user = userEvent.setup();

    await pick(user, "평가 세트 삭제");
    const dialog = screen.getByRole("dialog", { name: "사내 규정 질의 평가 세트를 삭제합니다" });
    expect(within(dialog).getByText("5건")).toBeTruthy();
    await user.click(within(dialog).getByRole("button", { name: "평가 세트 삭제" }));

    await waitFor(() => {
      expect(visited()).toEqual(["/evaluations?tab=sets"]);
    });
  });
});

describe("없는 평가 세트", () => {
  test("찾을 수 없다고 알리고 목록으로 가는 링크를 둔다", async () => {
    signedIn();
    network.use(
      http.get(api("/admin/evaluation-sets/:set_id"), () =>
        HttpResponse.json(problem("evaluation_set_not_found", "세트가 없습니다", 404), {
          status: 404,
        }),
      ),
      http.get(api("/admin/evaluation-sets/:set_id/queries"), () =>
        HttpResponse.json(problem("evaluation_set_not_found", "세트가 없습니다", 404), {
          status: 404,
        }),
      ),
    );
    renderPage(<EvaluationSetPage id={SET_ID} />);

    expect(await screen.findByText("평가 세트를 찾을 수 없습니다.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "평가 세트 목록으로" }).getAttribute("href")).toBe(
      "/evaluations?tab=sets",
    );
  });
});
