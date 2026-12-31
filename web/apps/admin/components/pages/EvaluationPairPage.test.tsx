// 짝(평가 세트와 지식베이스) 하나의 화면(eval-screen 티켓 16, 그려 둔 보드 pair, pair-nobase, run-delete). 지금 도는 평가,
// 지난 평가 실행의 표와 ⋯ 메뉴, 둘을 골라 비교로 가기, 기준 바꾸기, 삭제, 20건 더 보기를 본다. HTTP 만 MSW 가 받는다.

import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, test, vi } from "vitest";
import type { EvaluationRun, EvaluationTrendRun } from "../../api/evaluations/runs";
import { SLOW_INTERVAL_MS } from "../../hooks/usePolledRead";
import { serveEvaluationRuns } from "../../testing/evaluationRunServer";
import {
  aComparison,
  aDelta,
  aFinishedRun,
  aPairDetail,
  aRun,
  aTrendRun,
  atLocal,
} from "../../testing/evaluationRuns";
import { serveEvaluations } from "../../testing/evaluationServer";
import { aSetDetail, coverageOf } from "../../testing/evaluations";
import { aKnowledgeBaseId, anEvaluationId } from "../../testing/ids";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn } from "../../testing/session";
import { EvaluationPairPage } from "./EvaluationPairPage";

const SET_ID = anEvaluationId("set", "사내 규정 질의");
const BASE_ID = aKnowledgeBaseId("전사 지식");

const SET = {
  detail: aSetDetail("사내 규정 질의", {
    query_count: 310,
    document_count: 41,
    knowledge_bases: [coverageOf("전사 지식", 39)],
  }),
};

/** 끝난 실행 하나. `day` 일 `hour` 시에 시작했다. */
function finished(
  name: string,
  day: number,
  overrides: Partial<EvaluationRun> = {},
): EvaluationRun {
  return aFinishedRun({
    id: anEvaluationId("run", name),
    requested_at: atLocal(12, day, 3, 0),
    started_at: atLocal(12, day, 3, 0),
    finished_at: atLocal(12, day, 3, 41),
    baseline_comparison: aComparison({
      common_query_count: 302,
      stages: { rerank: aDelta(0.013, 0.011) },
    }),
    ...overrides,
  });
}

const BASELINE = finished("기준", 2, { is_baseline: true, baseline_comparison: null });
const OLDER = finished("이전", 7, {
  baseline_comparison: aComparison({
    common_query_count: 303,
    stages: { rerank: aDelta(0.003, 0) },
  }),
});
const NEWER = finished("이후", 14);
const CANCELLED = aRun("취소한 것", {
  status: "cancelled",
  requested_at: atLocal(12, 17, 15, 40),
  started_at: atLocal(12, 17, 15, 40),
});
const NOT_STARTED = aRun("건너뛴 것", {
  status: "not_started",
  started_at: null,
  settings: null,
  requested_at: atLocal(12, 19, 4, 0),
  not_started_reason: "queued",
  started_by: { kind: "schedule", name: "0 4 * * *" },
});
const RUNNING = aRun("도는 것", {
  requested_at: atLocal(12, 23, 9, 52),
  started_at: atLocal(12, 23, 9, 52),
});

const ALL = [BASELINE, OLDER, NEWER, CANCELLED, NOT_STARTED];

interface Scene {
  readonly runs?: readonly EvaluationRun[];
  readonly baseline?: EvaluationRun | null;
  readonly active?: readonly EvaluationRun[];
  readonly retentionDays?: number;
  readonly trend?: readonly EvaluationTrendRun[];
}

function open({
  runs = ALL,
  baseline = BASELINE,
  active = [],
  retentionDays = 90,
  trend = [],
}: Scene = {}) {
  signedIn();
  serveEvaluations([SET]);
  const server = serveEvaluationRuns({
    runs: [...runs, ...active],
    options: { retention_days: retentionDays },
    pairDetails: [
      aPairDetail({
        evaluation_set_id: SET_ID,
        knowledge_base_id: BASE_ID,
        baseline,
        active_runs: [...active],
        recent_runs: [...trend],
      }),
    ],
  });
  renderPage(<EvaluationPairPage setId={SET_ID} knowledgeBaseId={BASE_ID} />);
  return server;
}

async function table() {
  return screen.findByRole("table", { name: "지난 평가 실행" });
}

/** 표에서 `time` 에 시작한 실행의 줄. */
async function row(time: string) {
  const link = within(await table()).getByRole("link", { name: time });
  const found = link.closest("tr");
  if (found === null) {
    throw new Error(`${time} 의 줄이 없다`);
  }
  return within(found);
}

async function menuOf(time: string) {
  const user = userEvent.setup();
  await user.click((await row(time)).getByRole("button", { name: `${time} 실행의 동작` }));
  const menu = await screen.findByRole("menu");
  return { user, menu };
}

describe("읽기", () => {
  test("지난 평가 실행만 읽지 못하면 그 읽기가 마지막으로 읽은 때를 적는다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.setSystemTime(new Date(2026, 11, 31, 14, 0));
    open();
    await table();
    network.use(
      http.get(api("/admin/evaluation-runs"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );

    await act(() => vi.advanceTimersByTimeAsync(SLOW_INTERVAL_MS * 10));

    const alert = (await screen.findByText("값을 새로 읽지 못했습니다")).closest("[role]");
    expect(alert?.textContent).toContain("아래는 14:00에 읽은 값입니다.");
  });

  test("주소의 지식베이스 식별자가 대문자여도 짝을 연다", async () => {
    signedIn();
    serveEvaluations([SET]);
    serveEvaluationRuns({
      runs: ALL,
      pairDetails: [
        aPairDetail({
          evaluation_set_id: SET_ID,
          knowledge_base_id: BASE_ID,
          baseline: BASELINE,
          active_runs: [],
        }),
      ],
    });
    renderPage(
      <EvaluationPairPage setId={SET_ID.toUpperCase()} knowledgeBaseId={BASE_ID.toUpperCase()} />,
    );

    expect(await table()).toBeTruthy();
  });
});

describe("머리와 지금 도는 평가", () => {
  test("짝의 이름과 질의 수, 기준 실행을 적고 평가 세트와 평가 시작을 둔다", async () => {
    open();

    expect(
      await screen.findByRole("heading", { level: 1, name: "사내 규정 질의, 전사 지식" }),
    ).toBeTruthy();
    expect(
      screen.getByText(
        "질의 310건을 전사 지식 지식베이스에서 찾습니다. 기준 실행은 12-02 03:00입니다.",
      ),
    ).toBeTruthy();
    expect(screen.getByRole("link", { name: "평가 세트 보기" }).getAttribute("href")).toBe(
      `/evaluations/sets/${SET_ID}`,
    );
    await userEvent.setup().click(screen.getByRole("button", { name: "평가 시작" }));
    expect(await screen.findByRole("dialog", { name: "평가 시작" })).toBeTruthy();
  });

  test("도는 평가를 따로 보이고 취소를 확인한 뒤에 보낸다. 지난 평가 실행의 표에는 없다", async () => {
    const server = open({ active: [RUNNING] });
    const user = userEvent.setup();

    const section = await screen.findByRole("region", { name: "지금 도는 평가" });
    expect(section.textContent).toContain("310건 중 124건");
    expect(section.textContent).toContain("12-23 09:52에 ops-lead가 시작했습니다.");
    expect(within(section).getByRole("link", { name: "진행 보기" }).getAttribute("href")).toBe(
      `/evaluations/runs/${RUNNING.id}`,
    );
    expect(within(await table()).queryByRole("link", { name: "12-23 09:52" })).toBeNull();

    await user.click(within(section).getByRole("button", { name: "평가 취소" }));
    const dialog = await screen.findByRole("dialog", { name: "평가 취소" });
    expect(server.calls).toHaveLength(0);
    await user.click(within(dialog).getByRole("button", { name: "평가 취소" }));

    await waitFor(() => {
      expect(server.calls.map((call) => call.path)).toEqual([
        `/api/v1/admin/evaluation-runs/${RUNNING.id}/cancel`,
      ]);
    });
  });
});

describe("지난 평가 실행", () => {
  test("줄마다 값과 기준과 견준 오르내림, 시작한 것을 보인다", async () => {
    open({ retentionDays: 30 });

    const newer = await row("12-14 03:00");
    expect(newer.getByText("끝남")).toBeTruthy();
    expect(newer.getByText("0.915")).toBeTruthy();
    expect(newer.getByText("+0.013")).toBeTruthy();
    expect(newer.getByText("일정, 매주 월요일 03:00")).toBeTruthy();
    expect((await row("12-02 03:00")).getByText("기준")).toBeTruthy();
    expect((await row("12-17 15:40")).getAllByText("없음")).toHaveLength(2);
    expect(screen.getByText("5건")).toBeTruthy();
    expect(
      screen.getByText(
        "오르내림은 기준 실행과 함께 든 질의만으로 계산합니다. 견준 질의는 12-07이 303건이고, 12-14가 302건입니다.",
      ),
    ).toBeTruthy();
    expect(
      screen.getByText(
        "끝난 지 30일이 지난 평가 실행은 삭제합니다. 기준 실행과, 끝까지 돈 가장 최근 실행은 남깁니다.",
      ),
    ).toBeTruthy();
  });

  test("⋯ 메뉴는 상태에 따라 되는 것만 보인다", async () => {
    open();
    const names = async (time: string) => {
      const { user, menu } = await menuOf(time);
      const items = within(menu)
        .getAllByRole("menuitem")
        .map((item) => item.textContent);
      await user.keyboard("{Escape}");
      return items;
    };

    expect(await names("12-14 03:00")).toEqual([
      "기준 실행으로 정하기",
      "같은 조건으로 다시 시작",
      "평가 실행 삭제",
    ]);
    expect(await names("12-02 03:00")).toEqual(["같은 조건으로 다시 시작", "평가 실행 삭제"]);
    expect(await names("12-17 15:40")).toEqual(["같은 조건으로 다시 시작", "평가 실행 삭제"]);
    expect(await names("12-19 04:00")).toEqual(["평가 실행 삭제"]);
  });

  test("둘을 고르면 앞의 것이 왼쪽인 비교로 가고 셋째는 고르지 못한다", async () => {
    open();
    const user = userEvent.setup();
    const box = async (time: string) =>
      within(await table()).getByRole("checkbox", { name: `${time} 고르기` });

    expect(await box("12-17 15:40")).toHaveProperty("disabled", true);
    await user.click(await box("12-14 03:00"));
    expect(screen.queryByRole("link", { name: "비교" })).toBeNull();
    await user.click(await box("12-02 03:00"));

    expect(screen.getByText("2건을 골랐습니다.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "비교" }).getAttribute("href")).toBe(
      `/evaluations/compare?left=${BASELINE.id}&right=${NEWER.id}`,
    );
    expect(await box("12-07 03:00")).toHaveProperty("disabled", true);
    await user.click(await box("12-02 03:00"));
    expect(await box("12-07 03:00")).toHaveProperty("disabled", false);
  });

  test("고른 실행을 삭제하면 고른 것에서 빠진다", async () => {
    open();
    const user = userEvent.setup();
    const box = async (time: string) =>
      within(await table()).getByRole("checkbox", { name: `${time} 고르기` });
    await user.click(await box("12-14 03:00"));
    await user.click(await box("12-07 03:00"));

    await user.click((await row("12-14 03:00")).getByRole("button", { name: /실행의 동작/u }));
    await user.click(await screen.findByRole("menuitem", { name: "평가 실행 삭제" }));
    const dialog = await screen.findByRole("dialog", { name: "평가 실행을 삭제합니다" });
    await user.click(within(dialog).getByRole("button", { name: "평가 실행 삭제" }));

    expect(await screen.findByText("1건을 골랐습니다.")).toBeTruthy();
    expect(await box("12-02 03:00")).toHaveProperty("disabled", false);
  });

  test("기준을 바꾸기 전에 지금의 기준을 적어 되묻는다", async () => {
    const server = open();
    const { user, menu } = await menuOf("12-14 03:00");

    await user.click(within(menu).getByRole("menuitem", { name: "기준 실행으로 정하기" }));
    const dialog = await screen.findByRole("dialog", { name: "기준 실행 바꾸기" });
    expect(dialog.textContent).toContain("12-02 03:00에서 12-14 03:00으로 바꿉니다");
    await user.click(within(dialog).getByRole("button", { name: "기준 바꾸기" }));

    await waitFor(() => {
      expect(server.calls.map((call) => [call.method, call.path])).toEqual([
        ["PUT", `/api/v1/admin/evaluation-runs/${NEWER.id}/baseline`],
      ]);
    });
  });

  test("기준이 없으면 가장 최근에 끝난 실행을 기준으로 정하는 단추를 둔다", async () => {
    const runs = [OLDER, NEWER].map((run) => ({ ...run, baseline_comparison: null }));
    const server = open({ runs, baseline: null });
    const user = userEvent.setup();

    expect(await screen.findByText("기준 실행이 없습니다")).toBeTruthy();
    expect(screen.getByText("질의 310건을 전사 지식 지식베이스에서 찾습니다.")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "12-14 03:00 결과를 기준으로 정하기" }));

    await waitFor(() => {
      expect(server.calls.map((call) => [call.method, call.path])).toEqual([
        ["PUT", `/api/v1/admin/evaluation-runs/${NEWER.id}/baseline`],
      ]);
    });
  });

  test("기준 실행의 삭제 창은 기준이 없어진다고 적고, 확인하면 삭제한다", async () => {
    const server = open();
    const { user, menu } = await menuOf("12-02 03:00");

    await user.click(within(menu).getByRole("menuitem", { name: "평가 실행 삭제" }));
    const dialog = await screen.findByRole("dialog", { name: "평가 실행을 삭제합니다" });
    expect(dialog.textContent).toContain("기준 실행입니다. 삭제하면 이 짝에 기준이 없어져");
    expect(dialog.textContent).toContain("0.915");
    expect(dialog.textContent).toContain("0.792");
    expect(server.calls).toHaveLength(0);
    await user.click(within(dialog).getByRole("button", { name: "평가 실행 삭제" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    await waitFor(() => {
      expect(screen.queryByRole("link", { name: "12-02 03:00" })).toBeNull();
    });
    expect(server.calls.map((call) => call.method)).toEqual(["DELETE"]);
  });

  test("기준이 아닌 실행의 삭제 창에는 기준의 문장이 없고, 취소하면 삭제하지 않는다", async () => {
    const server = open();
    const { user, menu } = await menuOf("12-17 15:40");

    await user.click(within(menu).getByRole("menuitem", { name: "평가 실행 삭제" }));
    const dialog = await screen.findByRole("dialog", { name: "평가 실행을 삭제합니다" });
    expect(dialog.textContent).not.toContain("기준");
    expect(dialog.textContent).toContain("되돌릴 수 없습니다.");
    await user.click(within(dialog).getByRole("button", { name: "취소" }));

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(server.calls).toHaveLength(0);
  });

  test("삭제가 거절되면 창에 까닭을 적고 남는다", async () => {
    open();
    network.use(
      http.delete(api("/admin/evaluation-runs/:run_id"), () =>
        HttpResponse.json(problem("evaluation_in_progress", "판정이 돕니다", 409), { status: 409 }),
      ),
    );
    const { user, menu } = await menuOf("12-14 03:00");
    await user.click(within(menu).getByRole("menuitem", { name: "평가 실행 삭제" }));
    const dialog = await screen.findByRole("dialog", { name: "평가 실행을 삭제합니다" });
    await user.click(within(dialog).getByRole("button", { name: "평가 실행 삭제" }));

    expect(await within(dialog).findByText("평가 실행을 삭제하지 못했습니다")).toBeTruthy();
  });

  test("이미 없는 실행의 삭제는 삭제된 것으로 본다", async () => {
    const server = open();
    const { user, menu } = await menuOf("12-14 03:00");
    await user.click(within(menu).getByRole("menuitem", { name: "평가 실행 삭제" }));
    const dialog = await screen.findByRole("dialog", { name: "평가 실행을 삭제합니다" });
    server.remove(NEWER.id);

    await user.click(within(dialog).getByRole("button", { name: "평가 실행 삭제" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    await waitFor(() => {
      expect(screen.queryByRole("link", { name: "12-14 03:00" })).toBeNull();
    });
  });

  test("응답이 실패여도 다시 읽어, 서버가 이미 삭제한 줄은 내려간다", async () => {
    const server = open();
    network.use(
      http.delete(api("/admin/evaluation-runs/:run_id"), () => {
        server.remove(NEWER.id);
        return HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 });
      }),
    );
    const { user, menu } = await menuOf("12-14 03:00");
    await user.click(within(menu).getByRole("menuitem", { name: "평가 실행 삭제" }));
    const dialog = await screen.findByRole("dialog", { name: "평가 실행을 삭제합니다" });

    await user.click(within(dialog).getByRole("button", { name: "평가 실행 삭제" }));

    expect(await within(dialog).findByText("평가 실행을 삭제하지 못했습니다")).toBeTruthy();
    await waitFor(() => {
      expect(screen.queryByRole("link", { name: "12-14 03:00", hidden: true })).toBeNull();
    });
  });

  test("고른 건수는 처음부터 있는 상태 영역에서 알린다", async () => {
    open();
    const user = userEvent.setup();
    const found = await row("12-14 03:00");
    const before = screen
      .getByText("둘을 고르면 나란히 비교할 수 있습니다")
      .closest('[role="status"]');

    await user.click(found.getByRole("checkbox"));

    expect(before).not.toBeNull();
    expect(screen.getByText("1건을 골랐습니다.").closest('[role="status"]')).toBe(before);
  });

  test("고른 실행이 새 실행에 밀려 첫 쪽을 벗어나도 고른 채다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const runs = Array.from({ length: 20 }, (_, index) =>
      finished(`실행 ${String(index)}`, index + 1),
    );
    const server = open({ runs, baseline: null });
    const user = userEvent.setup();
    await user.click((await row("12-01 03:00")).getByRole("checkbox"));

    server.change(finished("새 실행", 25));
    await act(() => vi.advanceTimersByTimeAsync(SLOW_INTERVAL_MS));
    await waitFor(() => {
      expect(screen.queryByRole("link", { name: "12-01 03:00" })).toBeNull();
    });

    expect(screen.getByText("1건을 골랐습니다.")).toBeTruthy();
    await user.click((await row("12-25 03:00")).getByRole("checkbox"));
    const older = anEvaluationId("run", "실행 0");
    const newer = anEvaluationId("run", "새 실행");
    expect(screen.getByRole("link", { name: "비교" }).getAttribute("href")).toBe(
      `/evaluations/compare?left=${older}&right=${newer}`,
    );
  });

  test("20건씩 더 읽는다", async () => {
    const runs = Array.from({ length: 25 }, (_, index) =>
      finished(`실행 ${String(index)}`, index + 1),
    );
    open({ runs, baseline: null });
    const user = userEvent.setup();

    const found = await table();
    expect(within(found).getAllByRole("row")).toHaveLength(21);
    await user.click(screen.getByRole("button", { name: "20건 더 보기" }));

    await waitFor(() => {
      expect(within(found).getAllByRole("row")).toHaveLength(26);
    });
    expect(screen.queryByRole("button", { name: "20건 더 보기" })).toBeNull();
  });

  test("실행이 없는 짝은 없다고 적는다", async () => {
    open({ runs: [], baseline: null });

    expect(await screen.findByText("지난 평가 실행이 없습니다.")).toBeTruthy();
  });
});

describe("없는 짝", () => {
  test("삭제된 지식베이스의 짝은 찾을 수 없다고 적는다", async () => {
    signedIn();
    serveEvaluations([SET]);
    serveEvaluationRuns({});
    network.use(
      http.get(api("/admin/evaluation-pairs/:set_id/:kb_id"), () =>
        HttpResponse.json(problem("knowledge_base_not_found", "없습니다", 404), { status: 404 }),
      ),
    );
    renderPage(<EvaluationPairPage setId={SET_ID} knowledgeBaseId={BASE_ID} />);

    expect(await screen.findByRole("heading", { name: "평가 짝을 찾을 수 없습니다" })).toBeTruthy();
  });

  test("식별자 모양이 아닌 주소도 찾을 수 없다고 적는다", async () => {
    signedIn();
    renderPage(<EvaluationPairPage setId="이름" knowledgeBaseId={BASE_ID} />);

    expect(await screen.findByRole("heading", { name: "평가 짝을 찾을 수 없습니다" })).toBeTruthy();
  });
});

describe("지표의 흐름", () => {
  const TREND = [
    aTrendRun("첫째", { at: atLocal(12, 2, 3, 0), rerank: 0.901 }),
    aTrendRun("둘째", { at: atLocal(12, 7, 3, 0), rerank: 0.915 }),
  ];
  const chart = (name: RegExp) => screen.findByRole("group", { name });

  test("짝의 응답에 든 실행을 그리고 단계와 기준의 말을 적는다", async () => {
    open({ trend: TREND });

    const found = await chart(/^사내 규정 질의의 적중률@5\./u);
    expect(found.getAttribute("aria-label")).toBe(
      "사내 규정 질의의 적중률@5. 12-02 0.901, 12-07 0.915. 기준 0.915",
    );
    expect(screen.getByText("리랭크 뒤 단계의 값입니다. 점선은 기준 실행입니다.")).toBeTruthy();
  });

  test("지표를 고르면 주소에 적고 그 지표를 그린다. 적중률@5로 돌아오면 지운다", async () => {
    open({ trend: TREND });
    const user = userEvent.setup();
    await chart(/의 적중률@5\./u);

    await user.click(screen.getByRole("tab", { name: "MRR" }));

    await chart(/^사내 규정 질의의 MRR\./u);
    expect(new URL(location.href).searchParams.get("metric")).toBe("mrr");
    await user.click(screen.getByRole("tab", { name: "적중률@5" }));
    expect(new URL(location.href).searchParams.has("metric")).toBe(false);
  });

  test("주소에 적은 지표로 연다", async () => {
    history.replaceState(null, "", "/?metric=recall");
    open({ trend: TREND });

    await chart(/^사내 규정 질의의 재현율@10\./u);
    expect(screen.getByRole("tab", { name: "재현율@10" }).getAttribute("aria-selected")).toBe(
      "true",
    );
  });

  test("기준이 그 단계를 재지 않았으면 점선이 없다는 것을 적는다", async () => {
    const fusedOnly = aFinishedRun({ is_baseline: true, rerank: false });
    open({ trend: TREND, baseline: fusedOnly });

    await chart(/의 적중률@5\./u);
    expect(
      screen.getByText(
        "리랭크 뒤 단계의 값입니다. 기준 실행은 이 단계를 재지 않아 점선이 없습니다.",
      ),
    ).toBeTruthy();
  });

  test("기준이 없으면 기준의 말이 없다", async () => {
    open({ trend: TREND, baseline: null });

    await chart(/의 적중률@5\./u);
    expect(screen.getByText("리랭크 뒤 단계의 값입니다.")).toBeTruthy();
  });

  test("값이 하나뿐이면 흐름을 그리지 않는다", async () => {
    open({ trend: [TREND[0] ?? aTrendRun("없음")] });
    await table();

    expect(screen.queryByRole("heading", { name: "지표의 흐름" })).toBeNull();
  });
});
