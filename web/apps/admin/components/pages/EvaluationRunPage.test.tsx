// 평가 실행 하나의 화면(eval-screen 티켓 13, 그려 둔 보드 going, waiting, canceled, failed). 상태마다 보이는 것, 취소의 확인,
// 같은 조건으로 다시 시작, 읽는 간격을 본다. 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다.

import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, test, vi } from "vitest";
import type { EvaluationRun } from "../../api/evaluations/runs";
import { FAST_INTERVAL_MS, SLOW_INTERVAL_MS } from "../../hooks/usePolledRead";
import { serveEvaluationRuns } from "../../testing/evaluationRunServer";
import { aFinishedRun, aRun, atLocal } from "../../testing/evaluationRuns";
import { serveEvaluations } from "../../testing/evaluationServer";
import { aSetDetail, coverageOf } from "../../testing/evaluations";
import { aKnowledgeBaseId, anEvaluationId } from "../../testing/ids";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn } from "../../testing/session";
import { EvaluationRunPage } from "./EvaluationRunPage";

const SET = {
  detail: aSetDetail("사내 규정 질의", {
    query_count: 310,
    document_count: 41,
    knowledge_bases: [coverageOf("전사 지식", 39), coverageOf("영업 지원", 6)],
  }),
};

function open(run: EvaluationRun) {
  signedIn();
  serveEvaluations([SET]);
  const server = serveEvaluationRuns({ runs: [run] });
  renderPage(<EvaluationRunPage id={run.id} />);
  return server;
}

async function heading() {
  return screen.findByRole("heading", { level: 1, name: "사내 규정 질의" });
}

afterEach(() => {
  vi.useRealTimers();
});

describe("도는 중", () => {
  test("시작한 사람, 진행, 지난 시간, 조건을 보이고 5초마다 읽는다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const started = new Date(Date.now() - 28 * 60_000).toISOString();
    const server = open(aRun("도는 것", { started_at: started }));

    await heading();
    expect(screen.getByText("평가 중")).toBeTruthy();
    expect(screen.getByText(/전사 지식 지식베이스에서 .*ops-lead가 시작했습니다\./u)).toBeTruthy();
    expect(screen.getByText("질의 310건 중 124건을 쟀습니다")).toBeTruthy();
    expect(screen.getByText("28분째")).toBeTruthy();
    expect(screen.getByRole("progressbar", { name: "평가 진행" })).toBeTruthy();
    const conditions = screen.getByRole("region", { name: "이 평가의 조건" });
    expect(conditions.textContent).toContain("310건, 시작한 때의 사본으로 잽니다");
    expect(conditions.textContent).toContain("색인 버전3");
    expect(conditions.textContent).toContain("리랭크 뒤까지");

    const first = server.runReads();
    await act(() => vi.advanceTimersByTimeAsync(FAST_INTERVAL_MS));
    await waitFor(() => {
      expect(server.runReads()).toBeGreaterThan(first);
    });
  });

  test("평가 취소는 확인한 뒤에 취소하고 바로 취소됨이 된다", async () => {
    const server = open(aRun("도는 것"));
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "평가 취소" }));
    const dialog = await screen.findByRole("dialog", { name: "평가 취소" });
    expect(dialog.textContent).toContain(
      "평가를 취소합니다. 310건 중 124건까지 쟀고, 일부만 잰 값으로는 지표를 내지 않습니다.",
    );
    expect(server.calls).toHaveLength(0);
    await user.click(within(dialog).getByRole("button", { name: "평가 취소" }));

    expect(await screen.findByText("kim.dev가 12-23 10:20에 취소했습니다")).toBeTruthy();
    expect(screen.getByText("취소됨")).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(server.calls.map((call) => call.method)).toEqual(["POST"]);
  });

  test("확인 창을 연 사이 평가가 끝나면 창이 내려간다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const run = aRun("도는 것");
    const server = open(run);
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    await user.click(await screen.findByRole("button", { name: "평가 취소" }));
    await screen.findByRole("dialog", { name: "평가 취소" });

    server.change({ ...run, status: "completed", progress: { measured: 310, total: 310 } });
    await act(() => vi.advanceTimersByTimeAsync(FAST_INTERVAL_MS));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(screen.getByRole("region", { name: "요약 숫자" })).toBeTruthy();
  });

  test("취소가 실패한 뒤 확인 창을 다시 열면 앞의 실패 알림이 없다", async () => {
    open(aRun("도는 것"));
    network.use(
      http.post(api("/admin/evaluation-runs/:run_id/cancel"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "평가 취소" }));
    const first = await screen.findByRole("dialog", { name: "평가 취소" });
    await user.click(within(first).getByRole("button", { name: "평가 취소" }));
    expect(await within(first).findByText("평가를 취소하지 못했습니다")).toBeTruthy();
    await user.click(within(first).getByRole("button", { name: "닫기" }));

    await user.click(screen.getByRole("button", { name: "평가 취소" }));

    const again = await screen.findByRole("dialog", { name: "평가 취소" });
    expect(within(again).queryByText("평가를 취소하지 못했습니다")).toBeNull();
  });

  test("늦게 온 취소 응답은 그사이 연 다시 시작 창을 닫지 않는다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const run = aRun("도는 것");
    const server = open(run);
    const cancelled: EvaluationRun = {
      ...run,
      status: "cancelled",
      cancelled_at: atLocal(12, 23, 10, 20),
      finished_at: atLocal(12, 23, 10, 20),
    };
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    let answered = false;
    network.use(
      http.post(api("/admin/evaluation-runs/:run_id/cancel"), async () => {
        await gate;
        answered = true;
        return HttpResponse.json(cancelled);
      }),
    );
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    await user.click(await screen.findByRole("button", { name: "평가 취소" }));
    const confirm = await screen.findByRole("dialog", { name: "평가 취소" });
    await user.click(within(confirm).getByRole("button", { name: "평가 취소" }));
    // 서버는 취소를 반영했고 응답만 늦다. 다음 읽기가 취소됨을 먼저 보인다.
    server.change(cancelled);
    await act(() => vi.advanceTimersByTimeAsync(FAST_INTERVAL_MS));
    await user.click(await screen.findByRole("button", { name: "같은 조건으로 다시 시작" }));
    await screen.findByRole("dialog", { name: "평가 시작" });

    release();
    await waitFor(() => {
      expect(answered).toBe(true);
    });
    await act(() => vi.advanceTimersByTimeAsync(FAST_INTERVAL_MS));

    expect(screen.queryByRole("dialog", { name: "평가 시작" })).toBeTruthy();
  });

  test("확인 창을 닫으면 취소하지 않는다", async () => {
    const server = open(aRun("도는 것"));
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "평가 취소" }));
    await user.click(
      within(await screen.findByRole("dialog")).getByRole("button", { name: "닫기" }),
    );

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(server.calls).toHaveLength(0);
  });
});

describe("대기 중", () => {
  const waiting = (running: NonNullable<EvaluationRun["queue"]>["running"], ahead = 0) =>
    aRun("대기", {
      status: "queued",
      started_at: null,
      settings: null,
      progress: { measured: 0, total: 310 },
      queue: { waiting_ahead: ahead, running },
    });
  const other = {
    run_id: anEvaluationId("run", "앞"),
    kind: "evaluation" as const,
    evaluation_set_name: "영업 문의 질의",
    knowledge_base_name: "영업 지원",
    progress: { measured: 31, total: 84 },
  };

  test("앞에서 도는 것이 하나면 그것이 끝나면 이어서 시작한다고 적는다", async () => {
    open(waiting([other], 2));

    await heading();
    expect(screen.getByText("대기 중")).toBeTruthy();
    expect(screen.getByText(/ops-lead가 시작을 눌렀습니다\./u)).toBeTruthy();
    expect(
      screen.getByRole("link", { name: "영업 문의 질의, 영업 지원" }).getAttribute("href"),
    ).toBe(`/evaluations/runs/${other.run_id}`);
    expect(screen.getByText("앞의 평가가 끝나기를 기다립니다")).toBeTruthy();
    expect(document.body.textContent).toContain("84건 중 31건까지 돌았습니다.");
    expect(document.body.textContent).toContain("그 평가가 끝나면 이어서 시작합니다.");
    expect(document.body.textContent).toContain("앞에 기다리는 평가가 2건 더 있습니다.");
    expect(screen.getByRole("region", { name: "이 평가의 조건" }).textContent).toContain(
      "310건, 시작을 누른 때의 사본으로 잽니다",
    );
  });

  test("도는 것이 없으면 작업자를 확인하라고 적는다", async () => {
    open(waiting([]));

    await heading();
    expect(document.body.textContent).toContain(
      "지금 도는 평가가 없습니다. 이 화면이 몇 분째 그대로이면 작업자가 켜져 있는지 확인하세요.",
    );
    expect(document.body.textContent).not.toContain("앞에 기다리는");
  });
});

describe("멈춘 평가", () => {
  const cancelled = aRun("취소", {
    status: "cancelled",
    progress: { measured: 88, total: 310 },
    finished_at: atLocal(12, 17, 15, 52),
    cancelled_at: atLocal(12, 17, 15, 52),
    cancelled_by: { kind: "account", name: "ops-lead" },
  });

  test("취소됨은 누가 언제 취소했는지와 어디까지 쟀는지 보인다", async () => {
    open(cancelled);

    await heading();
    expect(screen.getByText("ops-lead가 12-17 15:52에 취소했습니다")).toBeTruthy();
    expect(document.body.textContent).toContain(
      "질의 310건 중 88건까지 쟀을 때입니다. 일부만 잰 값은 다른 평가와 견줄 수 없어 지표를 내지 않습니다.",
    );
  });

  test("같은 조건으로 다시 시작은 세트, 지식베이스, 잴 곳을 채운 시작 창을 연다", async () => {
    const server = open({
      ...cancelled,
      rerank: false,
      knowledge_base_id: aKnowledgeBaseId("영업 지원"),
      knowledge_base_name: "영업 지원",
    });
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "같은 조건으로 다시 시작" }));
    const dialog = await screen.findByRole("dialog", { name: "평가 시작" });
    const chosen = await within(dialog).findByRole("radio", { name: /영업 지원/u });
    expect(chosen).toHaveProperty("checked", true);
    expect(within(dialog).getByRole("checkbox", { name: "리랭크까지 재기" })).toHaveProperty(
      "checked",
      false,
    );
    const submit = within(dialog).getByRole("button", { name: "평가 시작" });
    // 단추는 설치의 값까지 읽어야 눌린다.
    await waitFor(() => {
      expect(submit).toHaveProperty("disabled", false);
    });
    await user.click(submit);

    await waitFor(() => {
      expect(server.calls).toHaveLength(1);
    });
    expect(server.calls[0]?.body).toEqual({
      evaluation_set_id: anEvaluationId("set", "사내 규정 질의"),
      knowledge_base_id: aKnowledgeBaseId("영업 지원"),
      rerank: false,
    });
  });

  test("실패는 까닭을 보이고 같은 조건으로 다시 시작이 있다", async () => {
    open(
      aRun("실패", {
        status: "failed",
        failure_code: "index_version_changed",
        changed_index_version_number: 4,
        finished_at: atLocal(12, 23, 10, 0),
      }),
    );

    await heading();
    const alert = screen.getByRole("alert");
    expect(alert.textContent).toContain("평가하는 동안 색인이 바뀌어 멈췄습니다");
    expect(alert.textContent).toContain("색인 버전이 3에서 4로 바뀌었습니다");
    expect(screen.getByRole("button", { name: "같은 조건으로 다시 시작" })).toBeTruthy();
    expect(screen.getByRole("region", { name: "이 평가의 조건" }).textContent).toContain(
      "시작할 때 3",
    );
  });

  test("끝난 평가는 30초마다 읽는다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const server = open(aFinishedRun());

    await screen.findByRole("region", { name: "요약 숫자" });
    const first = server.runReads();
    await act(() => vi.advanceTimersByTimeAsync(FAST_INTERVAL_MS));
    expect(server.runReads()).toBe(first);
    await act(() => vi.advanceTimersByTimeAsync(SLOW_INTERVAL_MS));
    await waitFor(() => {
      expect(server.runReads()).toBeGreaterThan(first);
    });
  });

  test("없는 평가 실행은 찾을 수 없다고 알린다", async () => {
    signedIn();
    serveEvaluationRuns();
    renderPage(<EvaluationRunPage id={anEvaluationId("run", "없음")} />);

    expect(await screen.findByText("평가 실행을 찾을 수 없습니다")).toBeTruthy();
    expect(screen.getByRole("link", { name: "검색 평가로" })).toBeTruthy();
  });
});

describe("시작하지 않은 회차", () => {
  const skipped = aRun("건너뜀", {
    status: "not_started",
    started_at: null,
    settings: null,
    progress: { measured: 0, total: 0 },
    started_by: { kind: "schedule", name: "0 3 * * 1" },
    requested_at: atLocal(12, 19, 4, 0),
    not_started_reason: "running",
  });

  test("시작했다고 적지 않고 까닭을 보인다. 조건은 보이지 않는다", async () => {
    open(skipped);

    await heading();
    expect(screen.getByText("시작하지 않음")).toBeTruthy();
    expect(document.body.textContent).toContain(
      "전사 지식 지식베이스에서 12-19 04:00에 일정(매주 월요일 03:00)의 평가를 시작하지 않았습니다.",
    );
    expect(screen.getByRole("heading", { name: "앞 평가가 돌고 있었습니다" })).toBeTruthy();
    expect(screen.queryByRole("region", { name: "이 평가의 조건" })).toBeNull();
    expect(screen.queryByRole("button", { name: "평가 취소" })).toBeNull();
  });

  test("메뉴에는 삭제만 있다", async () => {
    open(skipped);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "이 실행의 동작" }));

    expect(screen.getAllByRole("menuitem").map((item) => item.textContent)).toEqual([
      "평가 실행 삭제",
    ]);
  });

  test("앞 평가가 대기 중이었으면 그렇게 적는다", async () => {
    open({ ...skipped, not_started_reason: "queued" });

    expect(
      await screen.findByRole("heading", { name: "앞 평가가 대기 중이었습니다" }),
    ).toBeTruthy();
  });
});
