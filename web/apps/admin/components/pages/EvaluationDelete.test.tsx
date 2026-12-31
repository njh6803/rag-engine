// 평가 세트와 지식베이스의 삭제 창이 함께 삭제되는 평가를 보이고, 도는 평가가 있으면 먼저 취소하게 하는 흐름(eval-screen
// 티켓 13, 그려 둔 보드 set-delete, set-delete-busy, kb-delete, kb-delete-busy). 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다.

import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, test } from "vitest";
import type { EvaluationBlocker } from "../../api/evaluations/runs";
import { KNOWLEDGE_BASE_DELETED } from "../../format/knowledgeBases";
import { serveEvaluationRuns } from "../../testing/evaluationRunServer";
import { aBlocker, aRun, atLocal } from "../../testing/evaluationRuns";
import { serveEvaluations } from "../../testing/evaluationServer";
import { aSetDetail } from "../../testing/evaluations";
import { serveKnowledgeBasesApi } from "../../testing/knowledgeBaseServer";
import { aKnowledgeBaseDetail } from "../../testing/knowledgeBases";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn } from "../../testing/session";
import { EvaluationRunRemove } from "./EvaluationRunRemove";
import { EvaluationSetPage } from "./EvaluationSetPage";
import { EvaluationsPage } from "./EvaluationsPage";
import { KnowledgeBaseDelete } from "./KnowledgeBaseDelete";
import { KnowledgeBasePage } from "./KnowledgeBasePage";

const RUNS = { count: 6, baseline_count: 1, baseline_started_at: atLocal(12, 2, 14, 10) };

function blockedScene(name: string): { blockers: EvaluationBlocker[] } {
  return { blockers: [aBlocker(name)] };
}

describe("평가 세트의 삭제", () => {
  const SET = aSetDetail("사내 규정 질의", {
    query_count: 310,
    evaluation_runs_to_delete: RUNS,
    evaluation_schedules_to_delete: { count: 1, schedule: "0 3 * * 1" },
  });

  function open(state: { blockers: EvaluationBlocker[] }) {
    signedIn();
    history.replaceState(null, "", `/evaluations/sets/${SET.id}`);
    serveEvaluations([{ detail: SET }]);
    const server = serveEvaluationRuns({ runs: [aRun("막는 것")] });
    network.use(
      http.get(api("/admin/evaluation-sets/:set_id"), () =>
        HttpResponse.json({ ...SET, evaluation_blockers: state.blockers }),
      ),
    );
    renderPage(<EvaluationSetPage id={SET.id} />);
    return server;
  }

  async function openDialog(user: ReturnType<typeof userEvent.setup>) {
    await user.click(await screen.findByRole("button", { name: "평가 세트 동작" }));
    await user.click(screen.getByRole("menuitem", { name: "평가 세트 삭제" }));
    return screen.findByRole("dialog", { name: "사내 규정 질의 평가 세트를 삭제합니다" });
  }

  test("함께 삭제되는 일정이 하나면 그 때를 적는다", async () => {
    open({ blockers: [] });
    const user = userEvent.setup();

    const dialog = await openDialog(user);

    expect(await within(dialog).findByText("1건, 매주 월요일 03:00")).toBeTruthy();
  });

  test("함께 삭제되는 평가 실행의 수와 기준 실행의 시각을 보인다", async () => {
    open({ blockers: [] });
    const user = userEvent.setup();

    const dialog = await openDialog(user);

    expect(await within(dialog).findByText("6건, 기준 실행 12-02 14:10 포함")).toBeTruthy();
    expect(within(dialog).getByRole("button", { name: "평가 세트 삭제" })).toHaveProperty(
      "disabled",
      false,
    );
    expect(within(dialog).queryByRole("button", { name: "평가 취소" })).toBeNull();
  });

  test("취소가 거절된 뒤 다시 열면 앞의 실패 알림이 없다", async () => {
    const state = blockedScene("없는 것");
    open(state);
    const user = userEvent.setup();
    const dialog = await openDialog(user);
    await user.click(await within(dialog).findByRole("button", { name: "평가 취소" }));
    const confirm = await screen.findByRole("dialog", { name: "평가 취소" });
    // 그 실행이 서버에 없어 취소가 404 로 거절된다.
    await user.click(within(confirm).getByRole("button", { name: "평가 취소" }));
    expect(await within(confirm).findByText("평가를 취소하지 못했습니다")).toBeTruthy();
    await user.click(within(confirm).getByRole("button", { name: "닫기" }));

    const again = await screen.findByRole("dialog", {
      name: "사내 규정 질의 평가 세트를 삭제합니다",
    });
    await user.click(await within(again).findByRole("button", { name: "평가 취소" }));

    const reopened = await screen.findByRole("dialog", { name: "평가 취소" });
    expect(within(reopened).queryByText("평가를 취소하지 못했습니다")).toBeNull();
  });

  test("지워지는 것을 읽지 못하면 까닭을 보이고 삭제를 누를 수 없다", async () => {
    open({ blockers: [] });
    const user = userEvent.setup();
    await screen.findByRole("button", { name: "평가 세트 동작" });
    network.use(
      http.get(api("/admin/evaluation-sets/:set_id"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );

    const dialog = await openDialog(user);

    expect(await within(dialog).findByText("지워지는 것을 읽지 못했습니다")).toBeTruthy();
    expect(dialog.textContent).toContain("서버에 문제가 생겼습니다.");
    expect(within(dialog).getByRole("button", { name: "평가 세트 삭제" })).toHaveProperty(
      "disabled",
      true,
    );
  });

  test("도는 평가가 있으면 삭제를 누를 수 없고, 확인한 뒤 취소하면 삭제할 수 있다", async () => {
    const state = blockedScene("막는 것");
    const server = open(state);
    const user = userEvent.setup();
    const dialog = await openDialog(user);

    expect(await within(dialog).findByText("도는 평가가 있어 삭제할 수 없습니다")).toBeTruthy();
    expect(dialog.textContent).toContain(
      "12-23 09:52에 시작한 평가가 310건 중 124건까지 돌았습니다. 먼저 취소한 뒤 삭제하세요.",
    );
    expect(within(dialog).getByRole("button", { name: "평가 세트 삭제" })).toHaveProperty(
      "disabled",
      true,
    );
    await user.click(within(dialog).getByRole("button", { name: "평가 취소" }));

    const confirm = await screen.findByRole("dialog", { name: "평가 취소" });
    expect(confirm.textContent).toContain("310건 중 124건까지 쟀고");
    expect(server.calls).toHaveLength(0);
    state.blockers = [];
    await user.click(within(confirm).getByRole("button", { name: "평가 취소" }));

    const again = await screen.findByRole("dialog", {
      name: "사내 규정 질의 평가 세트를 삭제합니다",
    });
    await waitFor(() => {
      expect(within(again).getByRole("button", { name: "평가 세트 삭제" })).toHaveProperty(
        "disabled",
        false,
      );
    });
    expect(server.calls.map((call) => call.method)).toEqual(["POST"]);
  });
});

describe("첫 화면에서 여는 평가 세트의 삭제", () => {
  test("창을 연 사이 삭제된 세트면 알리고 목록을 다시 읽는다", async () => {
    signedIn();
    history.replaceState(null, "", "/evaluations?tab=sets");
    serveEvaluations([{ detail: aSetDetail("사내 규정 질의") }]);
    renderPage(<EvaluationsPage />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "사내 규정 질의 동작" }));
    // 다른 운영자가 먼저 삭제했다.
    serveEvaluations([]);
    await user.click(screen.getByRole("menuitem", { name: "평가 세트 삭제" }));

    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText("평가 세트를 찾을 수 없습니다.")).toBeTruthy();
    await waitFor(() => {
      expect(screen.queryByRole("link", { name: "사내 규정 질의" })).toBeNull();
    });
  });
});

describe("지식베이스의 삭제", () => {
  const BASE = aKnowledgeBaseDetail("영업 지원", {
    chunk_count: 6210,
    evaluation_runs_to_delete: RUNS,
  });

  test("도는 평가가 있으면 평가 세트를 적어 알리고 삭제를 누를 수 없다", async () => {
    signedIn();
    const state = blockedScene("막는 것");
    const server = serveEvaluationRuns({ runs: [aRun("막는 것")] });
    serveKnowledgeBasesApi([BASE]);
    network.use(
      http.get(api("/admin/knowledge-bases/:knowledge_base_id"), () =>
        HttpResponse.json({ ...BASE, evaluation_blockers: state.blockers }),
      ),
    );
    renderPage(<KnowledgeBasePage id={BASE.id} />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "지식베이스 삭제" }));

    const dialog = await screen.findByRole("dialog", {
      name: "영업 지원 지식베이스를 삭제합니다",
    });
    expect(await within(dialog).findByText("6건, 기준 실행 12-02 14:10 포함")).toBeTruthy();
    expect(dialog.textContent).toContain("영업 문의 질의의 평가가 310건 중 124건까지 돌았습니다.");
    expect(within(dialog).getByRole("button", { name: "지식베이스 삭제" })).toHaveProperty(
      "disabled",
      true,
    );
    expect(within(dialog).getByRole("button", { name: "닫기" })).toBeTruthy();

    // 확인 창을 거쳐 취소하면 삭제 창으로 돌아오고 삭제할 수 있다.
    await user.click(within(dialog).getByRole("button", { name: "평가 취소" }));
    const confirm = await screen.findByRole("dialog", { name: "평가 취소" });
    state.blockers = [];
    await user.click(within(confirm).getByRole("button", { name: "평가 취소" }));
    const again = await screen.findByRole("dialog", { name: "영업 지원 지식베이스를 삭제합니다" });
    await waitFor(() => {
      expect(within(again).getByRole("button", { name: "지식베이스 삭제" })).toHaveProperty(
        "disabled",
        false,
      );
    });
    expect(server.calls.map((call) => call.method)).toEqual(["POST"]);
  });

  test("취소한 뒤 다시 읽지 못하면 앞서 읽은 값을 둔 채 알린다", async () => {
    signedIn();
    const state = { failing: false };
    serveEvaluationRuns({ runs: [aRun("막는 것")] });
    serveKnowledgeBasesApi([BASE]);
    network.use(
      http.get(api("/admin/knowledge-bases/:knowledge_base_id"), () =>
        state.failing
          ? HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 })
          : HttpResponse.json({ ...BASE, evaluation_blockers: [aBlocker("막는 것")] }),
      ),
    );
    renderPage(<KnowledgeBasePage id={BASE.id} />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "지식베이스 삭제" }));
    const dialog = await screen.findByRole("dialog", {
      name: "영업 지원 지식베이스를 삭제합니다",
    });
    await user.click(await within(dialog).findByRole("button", { name: "평가 취소" }));
    const confirm = await screen.findByRole("dialog", { name: "평가 취소" });
    state.failing = true;
    await user.click(within(confirm).getByRole("button", { name: "평가 취소" }));

    const again = await screen.findByRole("dialog", { name: "영업 지원 지식베이스를 삭제합니다" });
    expect(await within(again).findByText("값을 새로 읽지 못했습니다")).toBeTruthy();
    expect(within(again).getByText("6건, 기준 실행 12-02 14:10 포함")).toBeTruthy();
  });

  test("다시 읽다가 삭제된 것을 알면 삭제됐다고만 알린다", async () => {
    signedIn();
    const state = { gone: false };
    serveEvaluationRuns({ runs: [aRun("막는 것")] });
    network.use(
      http.get(api("/admin/knowledge-bases/:knowledge_base_id"), () =>
        state.gone
          ? HttpResponse.json(problem("knowledge_base_not_found", "지식베이스가 없습니다", 404), {
              status: 404,
            })
          : HttpResponse.json({ ...BASE, evaluation_blockers: [aBlocker("막는 것")] }),
      ),
    );
    renderPage(
      <KnowledgeBaseDelete
        id={BASE.id}
        name="영업 지원"
        onDeleted={() => undefined}
        onUnfinished={() => undefined}
        onClose={() => undefined}
      />,
    );
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "평가 취소" }));
    const confirm = await screen.findByRole("dialog", { name: "평가 취소" });
    state.gone = true;
    await user.click(within(confirm).getByRole("button", { name: "평가 취소" }));

    expect(await screen.findByText(KNOWLEDGE_BASE_DELETED)).toBeTruthy();
    expect(screen.queryByText("값을 새로 읽지 못했습니다")).toBeNull();
  });
});

describe("도는 판정이 막는 삭제", () => {
  const SET = aSetDetail("사내 규정 질의", { query_count: 310 });
  const judging = aBlocker("판정 중", {
    kind: "judgment",
    status: "completed",
    progress: { measured: 1140, total: 3060 },
  });

  test("평가 세트의 창은 판정 취소를 두고, 확인한 뒤에 판정을 취소하면 삭제할 수 있다", async () => {
    signedIn();
    history.replaceState(null, "", `/evaluations/sets/${SET.id}`);
    serveEvaluations([{ detail: SET }]);
    const state = { blockers: [judging] };
    const server = serveEvaluationRuns({
      runs: [aRun("판정 중", { status: "completed" })],
    });
    network.use(
      http.get(api("/admin/evaluation-sets/:set_id"), () =>
        HttpResponse.json({ ...SET, evaluation_blockers: state.blockers }),
      ),
    );
    renderPage(<EvaluationSetPage id={SET.id} />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "평가 세트 동작" }));
    await user.click(screen.getByRole("menuitem", { name: "평가 세트 삭제" }));
    const dialog = await screen.findByRole("dialog", {
      name: "사내 규정 질의 평가 세트를 삭제합니다",
    });

    expect(await within(dialog).findByText("도는 판정이 1건 있습니다")).toBeTruthy();
    expect(within(dialog).queryByRole("button", { name: "평가 취소" })).toBeNull();
    expect(within(dialog).getByRole("button", { name: "평가 세트 삭제" })).toHaveProperty(
      "disabled",
      true,
    );
    await user.click(within(dialog).getByRole("button", { name: "판정 취소" }));
    const confirm = await screen.findByRole("dialog", { name: "판정 취소" });
    expect(confirm.textContent).toContain(
      "판정을 취소합니다. 3,060건 중 1,140건을 판정했고, 받은 판정은 남습니다.",
    );
    expect(server.calls).toEqual([]);
    state.blockers = [];
    await user.click(within(confirm).getByRole("button", { name: "판정 취소" }));

    const again = await screen.findByRole("dialog", {
      name: "사내 규정 질의 평가 세트를 삭제합니다",
    });
    await waitFor(() => {
      expect(within(again).getByRole("button", { name: "평가 세트 삭제" })).toHaveProperty(
        "disabled",
        false,
      );
    });
    expect(server.calls.map((call) => call.path)).toEqual([
      expect.stringMatching(/\/judgment\/cancel$/u),
    ]);
  });

  test("평가 실행의 삭제 창도 도는 판정을 알리고 판정 취소 뒤에 삭제한다", async () => {
    signedIn();
    const run = aRun("판정 중", {
      status: "completed",
      judgment: {
        status: "running",
        progress: { measured: 1140, total: 3060 },
        reason: null,
        failure_category: null,
        model: "claude-test",
        finished_at: null,
        relevant_rate: null,
        agreement_rate: null,
        candidate_count: null,
      },
    });
    serveEvaluations([{ detail: SET }]);
    const server = serveEvaluationRuns({ runs: [run] });
    renderPage(
      <EvaluationRunRemove
        run={run}
        onDeleted={() => undefined}
        onFailed={() => undefined}
        onClose={() => undefined}
      />,
    );
    const user = userEvent.setup();
    const dialog = await screen.findByRole("dialog", { name: "평가 실행을 삭제합니다" });

    expect(await within(dialog).findByText("도는 판정이 1건 있습니다")).toBeTruthy();
    expect(dialog.textContent).toContain("3,060건 중 1,140건까지 돌았습니다.");
    expect(within(dialog).getByRole("button", { name: "평가 실행 삭제" })).toHaveProperty(
      "disabled",
      true,
    );
    await user.click(within(dialog).getByRole("button", { name: "판정 취소" }));
    const confirm = await screen.findByRole("dialog", { name: "판정 취소" });
    await user.click(within(confirm).getByRole("button", { name: "판정 취소" }));

    const again = await screen.findByRole("dialog", { name: "평가 실행을 삭제합니다" });
    await waitFor(() => {
      expect(within(again).getByRole("button", { name: "평가 실행 삭제" })).toHaveProperty(
        "disabled",
        false,
      );
    });
    expect(within(again).queryByText("도는 판정이 1건 있습니다")).toBeNull();
    expect(server.calls.map((call) => call.path)).toEqual([
      expect.stringMatching(/\/judgment\/cancel$/u),
    ]);
  });

  test("평가 실행의 삭제 창은 판정 취소 뒤에 다시 읽지 못하면 옛 값이라고 알린다", async () => {
    signedIn();
    const done = aRun("판정 중", { status: "completed" });
    const judging = { ...done, judgment: { ...done.judgment, status: "running" as const } };
    serveEvaluations([{ detail: SET }]);
    serveEvaluationRuns({ runs: [judging] });
    renderPage(
      <EvaluationRunRemove
        run={judging}
        onDeleted={() => undefined}
        onFailed={() => undefined}
        onClose={() => undefined}
      />,
    );
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "판정 취소" }));
    const confirm = await screen.findByRole("dialog", { name: "판정 취소" });
    network.use(
      http.get(api("/admin/evaluation-runs/:run_id"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );
    await user.click(within(confirm).getByRole("button", { name: "판정 취소" }));

    const again = await screen.findByRole("dialog", { name: "평가 실행을 삭제합니다" });
    expect(await within(again).findByText("값을 새로 읽지 못했습니다")).toBeTruthy();
  });

  test("그사이 끝난 판정이라 취소가 거절되면 실행의 삭제 창으로 돌아와 삭제할 수 있다", async () => {
    signedIn();
    const done = aRun("판정 중", { status: "completed" });
    const judging = { ...done, judgment: { ...done.judgment, status: "running" as const } };
    serveEvaluations([{ detail: SET }]);
    const server = serveEvaluationRuns({ runs: [judging] });
    network.use(
      http.post(api("/admin/evaluation-runs/:run_id/judgment/cancel"), () => {
        server.change(done);
        return HttpResponse.json(problem("judgment_not_running", "도는 판정이 아닙니다", 409), {
          status: 409,
        });
      }),
    );
    renderPage(
      <EvaluationRunRemove
        run={judging}
        onDeleted={() => undefined}
        onFailed={() => undefined}
        onClose={() => undefined}
      />,
    );
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "판정 취소" }));
    const confirm = await screen.findByRole("dialog", { name: "판정 취소" });
    await user.click(within(confirm).getByRole("button", { name: "판정 취소" }));

    const again = await screen.findByRole("dialog", { name: "평가 실행을 삭제합니다" });
    await waitFor(() => {
      expect(within(again).getByRole("button", { name: "평가 실행 삭제" })).toHaveProperty(
        "disabled",
        false,
      );
    });
  });
});
