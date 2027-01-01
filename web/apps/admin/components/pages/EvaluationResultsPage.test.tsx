// 검색 평가의 평가 결과 탭과 평가 시작 창(eval-screen 티켓 13, 그려 둔 보드 eval, start, start-locked). 화면을 jsdom 에
// 그리고 HTTP 만 MSW 가 받는다.

import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { FAST_INTERVAL_MS, SLOW_INTERVAL_MS } from "../../hooks/usePolledRead";
import { serveEvaluationRuns, type RunScene } from "../../testing/evaluationRunServer";
import {
  aDelta,
  aLatestRun,
  aPair,
  aPairDetail,
  aRun,
  aStage,
  aTrendRun,
  atLocal,
} from "../../testing/evaluationRuns";
import { serveEvaluations, type EvaluationScene } from "../../testing/evaluationServer";
import { aSetDetail, coverageOf } from "../../testing/evaluations";
import { aKnowledgeBaseId, anEvaluationId } from "../../testing/ids";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn, visited } from "../../testing/session";
import { EvaluationsPage } from "./EvaluationsPage";

const RULES_SET: EvaluationScene = {
  detail: aSetDetail("사내 규정 질의", {
    query_count: 310,
    document_count: 41,
    knowledge_bases: [
      { ...coverageOf("전사 지식", 39), current_version_number: 3 },
      {
        ...coverageOf("영업 지원", 6),
        current_version_number: 1,
        reranker_enabled: false,
      },
      { ...coverageOf("개발 문서", 0), current_version_number: 2, reindexing: true },
    ],
  }),
};
const SALES_SET: EvaluationScene = { detail: aSetDetail("영업 문의 질의", { query_count: 84 }) };

const RULES_PAIR = aPair(
  {
    has_baseline: true,
    latest_run: aLatestRun("규정 최근", {
      started_at: new Date(2026, 11, 21, 3, 0).toISOString(),
      hit_at_5: 0.915,
      mrr: 0.792,
      baseline_comparison: {
        baseline_run_id: anEvaluationId("run", "기준"),
        baseline_started_at: new Date(2026, 11, 2, 14, 10).toISOString(),
        common_query_count: 302,
        baseline_measured_stages: ["vector", "keyword", "fused", "rerank"],
        stages: { rerank: aDelta(0.013, 0.011) },
        evaluation_set_change: null,
      },
    }),
    active_run: {
      run_id: anEvaluationId("run", "도는 것"),
      status: "running",
      progress: { measured: 124, total: 310 },
    },
  },
  { set: "사내 규정 질의", knowledgeBase: "전사 지식", queries: 310 },
);
const DEV_PAIR = aPair();

interface Open extends RunScene {
  readonly sets?: readonly EvaluationScene[];
  readonly address?: string;
}

function open({ sets = [RULES_SET, SALES_SET], address = "/evaluations", ...runs }: Open = {}) {
  history.replaceState(null, "", address);
  signedIn();
  serveEvaluations(sets);
  const server = serveEvaluationRuns(runs);
  renderPage(<EvaluationsPage />);
  return server;
}

async function table() {
  return screen.findByRole("table", { name: "세트와 지식베이스마다의 결과" });
}

beforeEach(() => {
  history.replaceState(null, "", "/evaluations");
});

afterEach(() => {
  vi.useRealTimers();
});

describe("평가 결과 탭", () => {
  test("메뉴를 누르면 평가 결과 탭이 먼저 보이고 평가 시작 단추가 선다", async () => {
    open({ pairs: [RULES_PAIR] });

    await table();
    expect(screen.getByRole("tab", { name: "평가 결과" }).getAttribute("aria-selected")).toBe(
      "true",
    );
    expect(screen.getByRole("button", { name: "평가 시작" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "평가 세트 생성" })).toBeNull();
  });

  test("짝마다 이름과 지표, 기준과 견준 오르내림, 최근 평가, 도는 평가의 진행을 보인다", async () => {
    open({ pairs: [RULES_PAIR] });

    const row = within(await table()).getByRole("row", { name: /사내 규정 질의/u });
    expect(within(row).getByText("전사 지식, 질의 310건")).toBeTruthy();
    expect(row.textContent).toContain("0.915");
    expect(row.textContent).toContain("기준보다 오름 +0.013");
    expect(row.textContent).toContain("기준보다 오름 +0.011");
    expect(row.textContent).toContain("12-21 03:00");
    expect(row.textContent).toContain("리랭크 뒤 단계");
    expect(row.textContent).toContain("평가 중");
    expect(row.textContent).toContain("310건 중 124건");
    const progress = within(row).getByRole("link", { name: /310건 중 124건/u });
    expect(progress.getAttribute("href")).toBe(
      `/evaluations/runs/${anEvaluationId("run", "도는 것")}`,
    );
  });

  test("끝난 평가가 없는 짝은 지표 자리에 값이 없고 대기 중을 보인다", async () => {
    open({
      pairs: [
        aPair({
          latest_run: null,
          active_run: {
            run_id: anEvaluationId("run", "기다림"),
            status: "queued",
            progress: { measured: 0, total: 120 },
          },
        }),
      ],
    });

    const row = within(await table()).getByRole("row", { name: /개발 문서 질의/u });
    expect(row.textContent).toContain("대기 중");
    expect(row.textContent).toContain("끝난 평가 없음");
    expect(within(row).queryByRole("button", { name: /기준으로 정하기/u })).toBeNull();
  });

  test("기준이 없는 짝은 되묻지 않고 기준 실행으로 정하고 목록을 다시 읽는다", async () => {
    const server = open({ pairs: [DEV_PAIR] });
    const user = userEvent.setup();

    const row = within(await table()).getByRole("row", { name: /개발 문서 질의/u });
    expect(row.textContent).toContain("기준 실행이 없습니다");
    await user.click(
      within(row).getByRole("button", {
        name: "개발 문서 질의의 12-15 16:20 결과를 기준으로 정하기",
      }),
    );

    await waitFor(() => {
      expect(screen.queryByRole("button", { name: /기준으로 정하기/u })).toBeNull();
    });
    expect(server.calls).toEqual([
      {
        method: "PUT",
        path: `/api/v1/admin/evaluation-runs/${anEvaluationId("run", "개발 문서 질의 최근")}/baseline`,
        body: null,
      },
    ]);
  });

  test("목록을 읽은 뒤 기준이 생긴 짝은 되묻고서 바꾼다", async () => {
    const baseline = aRun("남이 정한 기준", {
      status: "completed",
      is_baseline: true,
      started_at: atLocal(12, 2, 14, 10),
    });
    const server = open({
      pairs: [DEV_PAIR],
      pairDetails: [
        aPairDetail({ baseline }, { set: "개발 문서 질의", knowledgeBase: "개발 문서" }),
      ],
    });
    const user = userEvent.setup();

    const row = within(await table()).getByRole("row", { name: /개발 문서 질의/u });
    await user.click(
      within(row).getByRole("button", {
        name: "개발 문서 질의의 12-15 16:20 결과를 기준으로 정하기",
      }),
    );
    const dialog = await screen.findByRole("dialog", { name: "기준 실행 바꾸기" });
    expect(dialog.textContent).toContain("기준 실행을 12-02 14:10에서 12-15 16:20으로 바꿉니다.");
    expect(server.calls).toHaveLength(0);
    await user.click(within(dialog).getByRole("button", { name: "기준 바꾸기" }));

    await waitFor(() => {
      expect(server.calls.map((call) => call.method)).toEqual(["PUT"]);
    });
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  test("돌린 평가가 없으면 평가를 시작하라고 안내한다", async () => {
    open();

    expect(await screen.findByText("아직 돌린 평가가 없습니다")).toBeTruthy();
  });

  test("도는 평가가 있으면 5초마다 읽는다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const server = open({ pairs: [RULES_PAIR] });
    await table();
    const first = server.pairReads();

    await act(() => vi.advanceTimersByTimeAsync(FAST_INTERVAL_MS));
    await waitFor(() => {
      expect(server.pairReads()).toBeGreaterThan(first);
    });
  });

  test("도는 평가가 없으면 5초 뒤에는 다시 읽지 않고 30초 뒤에 읽는다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const server = open({ pairs: [DEV_PAIR] });
    await table();
    const first = server.pairReads();

    await act(() => vi.advanceTimersByTimeAsync(FAST_INTERVAL_MS));
    expect(server.pairReads()).toBe(first);

    await act(() => vi.advanceTimersByTimeAsync(SLOW_INTERVAL_MS));
    await waitFor(() => {
      expect(server.pairReads()).toBeGreaterThan(first);
    });
  });

  test("평가 세트 탭의 줄 메뉴에서 그 세트로 평가를 시작한다", async () => {
    open({ address: "/evaluations?tab=sets" });
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "영업 문의 질의 동작" }));
    await user.click(screen.getByRole("menuitem", { name: "이 세트로 평가 시작" }));

    const dialog = await screen.findByRole("dialog", { name: "평가 시작" });
    expect(within(dialog).getByRole("combobox", { name: "평가 세트" })).toHaveProperty(
      "value",
      anEvaluationId("set", "영업 문의 질의"),
    );
  });
});

/** 평가 시작 창을 열고, 지식베이스의 고르기가 서고 시작 단추가 눌릴 때까지 기다린다. */
async function openStart(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole("button", { name: "평가 시작" }));
  const dialog = await screen.findByRole("dialog", { name: "평가 시작" });
  await within(dialog).findByRole("radio", { name: /전사 지식/u });
  // 단추는 설치의 값까지 읽어야 눌린다. 그 전에 누르면 아무 일도 없다.
  await waitFor(() => {
    expect(within(dialog).getByRole("button", { name: "평가 시작" })).toHaveProperty(
      "disabled",
      false,
    );
  });
  return dialog;
}

describe("평가 시작 창", () => {
  test("지식베이스마다 색인 버전과 리랭커 사용, 세트의 문서 수를 보인다", async () => {
    open();
    const user = userEvent.setup();

    const dialog = await openStart(user);

    const first = within(dialog).getByRole("radio", { name: /전사 지식/u });
    expect(first).toHaveProperty("checked", true);
    expect(dialog.textContent).toContain("색인 버전 3, 리랭커 사용");
    expect(dialog.textContent).toContain("색인 버전 1, 리랭커 쓰지 않음");
    expect(dialog.textContent).toContain("세트의 문서 41건 중 39건");
    expect(within(dialog).getByRole("checkbox", { name: "리랭크까지 재기" })).toHaveProperty(
      "checked",
      true,
    );
  });

  test("앞에 줄 선 평가의 수와 이 짝의 지난 걸린 시간을 알린다", async () => {
    open({
      options: { running_evaluations: 1, waiting_evaluations: 1 },
      pairDetails: [
        aPairDetail({
          last_duration_seconds_with_rerank: 41 * 60,
          last_duration_seconds_without_rerank: 90,
        }),
      ],
    });
    const user = userEvent.setup();

    const dialog = await openStart(user);

    expect(await within(dialog).findByText("앞에 평가가 2건 있습니다")).toBeTruthy();
    expect(dialog.textContent).toContain("지금 도는 1건과 기다리는 1건 다음에 시작합니다.");
    expect(await within(dialog).findByText("이 짝의 지난 평가는 41분 걸렸습니다.")).toBeTruthy();

    await user.click(within(dialog).getByRole("checkbox", { name: "리랭크까지 재기" }));

    expect(within(dialog).getByText("이 짝의 지난 평가는 1분 걸렸습니다.")).toBeTruthy();
  });

  test("리랭커를 쓰지 않는 지식베이스를 고르면 처음 값이 꺼짐이다", async () => {
    open();
    const user = userEvent.setup();
    const dialog = await openStart(user);

    await user.click(within(dialog).getByRole("radio", { name: /영업 지원/u }));

    expect(within(dialog).getByRole("checkbox", { name: "리랭크까지 재기" })).toHaveProperty(
      "checked",
      false,
    );
    expect(dialog.textContent).toContain(
      "이 지식베이스는 리랭커를 쓰지 않아 처음 값이 꺼짐입니다.",
    );
  });

  test("재색인 중인 지식베이스와 이미 도는 짝은 알리고 막지 않는다", async () => {
    open({
      pairDetails: [
        aPairDetail(
          { active_runs: [aRun("도는 것")] },
          { set: "사내 규정 질의", knowledgeBase: "개발 문서" },
        ),
      ],
    });
    const user = userEvent.setup();
    const dialog = await openStart(user);

    await user.click(within(dialog).getByRole("radio", { name: /개발 문서/u }));

    expect(
      await within(dialog).findByText(
        "이 짝의 평가가 이미 돌고 있습니다(310건 중 124건). 시작하면 그 뒤에 줄을 섭니다.",
      ),
    ).toBeTruthy();
    expect(dialog.textContent).toContain(
      "이 지식베이스는 재색인 중입니다. 평가가 끝나기 전에 재색인이 끝나면 평가가 실패로 끝납니다.",
    );
    expect(within(dialog).getByRole("button", { name: "평가 시작" })).toHaveProperty(
      "disabled",
      false,
    );
  });

  test("리랭커 서버가 없으면 리랭크까지 재기가 잠기고 까닭을 보이며 끈 채로 시작한다", async () => {
    const server = open({ options: { reranker_installed: false } });
    const user = userEvent.setup();
    const dialog = await openStart(user);

    const box = within(dialog).getByRole("checkbox", { name: "리랭크까지 재기" });
    expect(box).toHaveProperty("disabled", true);
    expect(box).toHaveProperty("checked", false);
    expect(dialog.textContent).toContain("이 설치에는 리랭커 서버가 없어");
    await user.click(within(dialog).getByRole("button", { name: "평가 시작" }));

    await waitFor(() => {
      expect(server.calls).toHaveLength(1);
    });
    expect(server.calls[0]?.body).toEqual({
      evaluation_set_id: anEvaluationId("set", "사내 규정 질의"),
      knowledge_base_id: aKnowledgeBaseId("전사 지식"),
      rerank: false,
    });
  });

  test("화면을 옮겨 가는 동안 다시 눌러도 평가는 하나만 시작한다", async () => {
    const server = open();
    const user = userEvent.setup();
    const dialog = await openStart(user);
    const submit = within(dialog).getByRole("button", { name: "평가 시작" });

    await user.click(submit);
    await waitFor(() => {
      expect(visited()).toHaveLength(1);
    });
    await user.click(submit);

    expect(server.calls).toHaveLength(1);
  });

  test("창을 연 사이 새 세트가 생겨도 고른 세트가 바뀌지 않는다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    open();
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    const dialog = await openStart(user);
    const select = within(dialog).getByRole("combobox", { name: "평가 세트" });
    const chosen = anEvaluationId("set", "사내 규정 질의");
    expect(select).toHaveProperty("value", chosen);
    serveEvaluations([{ detail: aSetDetail("방금 만든 세트") }, RULES_SET, SALES_SET]);

    await act(() => vi.advanceTimersByTimeAsync(SLOW_INTERVAL_MS));
    await waitFor(() => {
      expect(within(select).getAllByRole("option")).toHaveLength(3);
    });

    expect(select).toHaveProperty("value", chosen);
  });

  test("다시 열면 앞 창이 읽어 둔 목록이 아니라 새로 읽은 목록에서 고른다", async () => {
    open();
    const user = userEvent.setup();
    const first = await openStart(user);
    await user.click(within(first).getByRole("button", { name: "취소" }));
    // 창을 닫은 사이 첫 세트가 삭제됐다.
    serveEvaluations([SALES_SET]);

    await user.click(screen.getByRole("button", { name: "평가 시작" }));
    const dialog = await screen.findByRole("dialog", { name: "평가 시작" });
    const select = await within(dialog).findByRole("combobox", { name: "평가 세트" });

    await waitFor(() => {
      expect(select).toHaveProperty("value", anEvaluationId("set", "영업 문의 질의"));
    });
    expect(within(select).getAllByRole("option")).toHaveLength(1);
  });

  test("창을 연 사이 새 지식베이스가 앞에 생겨도 고른 지식베이스가 바뀌지 않는다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    open();
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    const dialog = await openStart(user);
    serveEvaluations([
      {
        detail: {
          ...RULES_SET.detail,
          knowledge_bases: [coverageOf("새 지식", 0), ...RULES_SET.detail.knowledge_bases],
        },
      },
      SALES_SET,
    ]);

    await act(() => vi.advanceTimersByTimeAsync(SLOW_INTERVAL_MS));
    await within(dialog).findByRole("radio", { name: /새 지식/u });

    expect(within(dialog).getByRole("radio", { name: /전사 지식/u })).toHaveProperty(
      "checked",
      true,
    );
  });

  test("시작하면 그 실행의 화면으로 간다", async () => {
    const server = open();
    const user = userEvent.setup();
    const dialog = await openStart(user);

    await user.click(within(dialog).getByRole("button", { name: "평가 시작" }));

    await waitFor(() => {
      expect(visited()).toEqual([`/evaluations/runs/${anEvaluationId("run", "새 평가")}`]);
    });
    expect(server.calls[0]?.body).toEqual({
      evaluation_set_id: anEvaluationId("set", "사내 규정 질의"),
      knowledge_base_id: aKnowledgeBaseId("전사 지식"),
      rerank: true,
    });
  });
});

test("첫 화면에서 기준 정하기가 실패해도 목록을 다시 읽는다", async () => {
  const server = open({ pairs: [DEV_PAIR] });
  network.use(
    http.put(api("/admin/evaluation-runs/:run_id/baseline"), () =>
      HttpResponse.json(problem("evaluation_run_not_found", "실행이 없습니다", 404), {
        status: 404,
      }),
    ),
  );
  const row = within(await table()).getByRole("row", { name: /개발 문서 질의/u });
  const before = server.pairReads();

  await userEvent.setup().click(
    within(row).getByRole("button", {
      name: "개발 문서 질의의 12-15 16:20 결과를 기준으로 정하기",
    }),
  );

  expect(await screen.findByText("기준 실행을 정하지 못했습니다")).toBeTruthy();
  await waitFor(() => {
    expect(server.pairReads()).toBeGreaterThan(before);
  });
});

describe("짝의 화면", () => {
  test("짝의 이름은 짝의 화면으로 간다", async () => {
    const pair = aPair();
    open({ pairs: [pair] });

    const link = await screen.findByRole("link", { name: "개발 문서 질의" });
    expect(link.getAttribute("href")).toBe(
      `/evaluations/pairs/${pair.evaluation_set_id}/${pair.knowledge_base_id}`,
    );
  });
});

describe("적중률@5의 흐름", () => {
  const trend = (values: readonly number[]) =>
    values.map((value, index) =>
      aTrendRun(`흐름 ${String(index)}`, { at: atLocal(12, 15 + index, 4, 0), rerank: value }),
    );
  const drawn = aPair(
    {
      has_baseline: true,
      baseline_stages: { rerank: aStage(0.854, 0.7) },
      recent_runs: trend([0.866, 0.805]),
    },
    { set: "영업 문의 질의", knowledgeBase: "영업 지원", queries: 84 },
  );

  test("짝의 줄에 작은 그래프를 그리고 기준에서 어떻게 됐는지 읽어 준다", async () => {
    const asked: string[] = [];
    const note = ({ request }: { readonly request: Request }): void => {
      asked.push(new URL(request.url).pathname);
    };
    network.events.on("request:start", note);
    open({ pairs: [drawn] });

    const row = within(await table()).getByRole("row", { name: /영업 문의 질의/u });
    expect(within(row).getByRole("img").getAttribute("aria-label")).toBe(
      "영업 문의 질의의 적중률@5. 기준 0.854에서 최근(12-16) 0.805로 내려갔습니다",
    );
    // 줄마다 요청을 더 보내지 않는다.
    network.events.removeListener("request:start", note);
    const perRow = asked.filter((path) => /\/evaluation-(runs|pairs\/)/u.test(path));
    expect([asked.length > 0, perRow]).toEqual([true, []]);
  });

  test("기준이 없는 짝은 흐름 칸에 단추가 서고, 값이 둘이면 작은 그래프도 선다", async () => {
    open({
      pairs: [
        aPair({ recent_runs: trend([0.8, 0.883]) }),
        aPair({}, { set: "영업 문의 질의", knowledgeBase: "영업 지원", queries: 84 }),
      ],
    });

    const [withTrend, without] = within(await table())
      .getAllByRole("row")
      .slice(1);
    const cell = (row: HTMLElement | undefined) => {
      if (row === undefined) {
        throw new Error("줄이 없다");
      }
      return within(row).getAllByRole("cell")[3] ?? row;
    };
    expect(within(cell(withTrend)).getByRole("img")).toBeTruthy();
    expect(within(cell(withTrend)).getByRole("button").textContent).toBe("기준으로 정하기");
    expect(within(cell(without)).queryByRole("img")).toBeNull();
    expect(within(cell(without)).getByRole("button").textContent).toBe("기준으로 정하기");
  });
});
