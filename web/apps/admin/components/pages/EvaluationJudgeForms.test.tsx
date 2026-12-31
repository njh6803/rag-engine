// 평가 시작 창과 일정 창의 "끝나면 LLM으로 판정하기"와 짝 화면의 LLM 판정 줄(eval-screen 티켓 24, 그려 둔 보드 start,
// start-locked, sched, sched-new). 걸 수 없으면 칸이 잠기고 까닭이 보이며, 켠 때에만 `judge` 를 보낸다. 화면을 jsdom 에
// 그리고 HTTP 만 MSW 가 받는다.

import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, test, vi } from "vitest";
import type { EvaluationSchedule } from "../../api/evaluations/schedules";
import { serveEvaluationRuns, type RunScene } from "../../testing/evaluationRunServer";
import { aFinishedRun, aPairDetail, aRun } from "../../testing/evaluationRuns";
import { serveSchedules } from "../../testing/evaluationScheduleServer";
import { aSchedule } from "../../testing/evaluationSchedules";
import { serveEvaluations } from "../../testing/evaluationServer";
import { aSetDetail, coverageOf } from "../../testing/evaluations";
import { aKnowledgeBaseId, anEvaluationId } from "../../testing/ids";
import { aKnowledgeBaseDetail } from "../../testing/knowledgeBases";
import { anInstallation, summaryOf } from "../../testing/knowledgeBases";
import { api, network, problem } from "../../testing/network";
import { SLOW_INTERVAL_MS } from "../../hooks/usePolledRead";
import { renderPage } from "../../testing/render";
import { signedIn } from "../../testing/session";
import { EvaluationPairPage } from "./EvaluationPairPage";
import { EvaluationRunPage } from "./EvaluationRunPage";

const SET_ID = anEvaluationId("set", "사내 규정 질의");
const BASE_ID = aKnowledgeBaseId("전사 지식");
const LABEL = "끝나면 LLM으로 판정하기";

const SET = {
  detail: aSetDetail("사내 규정 질의", {
    query_count: 310,
    knowledge_bases: [coverageOf("전사 지식", 39)],
  }),
};

const allowed = (value: boolean) => [
  aKnowledgeBaseDetail("전사 지식", { llm_export_allowed: value }),
];
const CONFIGURED = { judge_configured: true, judge_model: "claude-test" };

afterEach(() => {
  vi.useRealTimers();
});

/** 멈춘 실행의 "같은 조건으로 다시 시작"으로 시작 창을 연다. */
async function openStart(judge: boolean, scene: RunScene = {}) {
  const run = aRun("취소", { status: "cancelled", judge });
  signedIn();
  serveEvaluations([SET]);
  const server = serveEvaluationRuns({
    runs: [run],
    knowledgeBases: allowed(true),
    options: CONFIGURED,
    ...scene,
  });
  renderPage(<EvaluationRunPage id={run.id} />);
  const user = userEvent.setup();
  await user.click(await screen.findByRole("button", { name: "같은 조건으로 다시 시작" }));
  const dialog = await screen.findByRole("dialog", { name: "평가 시작" });
  return { server, user, dialog };
}

async function submitStart(
  user: ReturnType<typeof userEvent.setup>,
  dialog: HTMLElement,
): Promise<void> {
  const submit = within(dialog).getByRole("button", { name: "평가 시작" });
  await waitFor(() => {
    expect(submit).toHaveProperty("disabled", false);
  });
  await user.click(submit);
}

const checkbox = (dialog: HTMLElement) => within(dialog).getByRole("checkbox", { name: LABEL });

describe("평가 시작 창", () => {
  test("켜면 judge 를 보내고 많아야 몇 건 나가는지 적는다", async () => {
    const { server, user, dialog } = await openStart(false);

    await waitFor(() => {
      expect(checkbox(dialog)).toHaveProperty("disabled", false);
    });
    expect(checkbox(dialog)).toHaveProperty("checked", false);
    expect(dialog.textContent).toContain(
      "위쪽 10개 조각이 질의와 관련 있는지 LLM이 봅니다. 켜면 많아야 3,100건의 질의와 조각의 글이 설치 밖의 LLM으로 나갑니다.",
    );
    expect(dialog.textContent).not.toContain("비용");
    await user.click(checkbox(dialog));
    await submitStart(user, dialog);

    await waitFor(() => {
      expect(server.calls).toHaveLength(1);
    });
    expect(server.calls[0]?.body).toMatchObject({ judge: true });
  });

  test("같은 조건으로 다시 시작은 판정 칸도 채운다", async () => {
    const { dialog } = await openStart(true);

    await waitFor(() => {
      expect(checkbox(dialog)).toHaveProperty("checked", true);
    });
  });

  test("허용하지 않은 지식베이스는 잠기고 설정으로 가며 judge 를 보내지 않는다", async () => {
    const { server, user, dialog } = await openStart(true, { knowledgeBases: allowed(false) });

    await within(dialog).findByText(
      "전사 지식 지식베이스가 LLM으로 내보내기를 허용하지 않아 고를 수 없습니다.",
    );
    expect(checkbox(dialog)).toHaveProperty("disabled", true);
    expect(checkbox(dialog)).toHaveProperty("checked", false);
    expect(
      within(dialog).getByRole("link", { name: "지식베이스 설정으로" }).getAttribute("href"),
    ).toBe(`/knowledge-bases/${BASE_ID}`);
    await submitStart(user, dialog);

    await waitFor(() => {
      expect(server.calls).toHaveLength(1);
    });
    expect(server.calls[0]?.body).not.toHaveProperty("judge");
  });

  test("지식베이스를 바꾸면 판정 칸을 다시 고르게 끈다", async () => {
    signedIn();
    const run = aRun("취소", { status: "cancelled", judge: true });
    serveEvaluations([
      {
        detail: aSetDetail("사내 규정 질의", {
          query_count: 310,
          knowledge_bases: [coverageOf("전사 지식", 39), coverageOf("영업 지원", 6)],
        }),
      },
    ]);
    serveEvaluationRuns({
      runs: [run],
      options: CONFIGURED,
      knowledgeBases: [
        aKnowledgeBaseDetail("전사 지식", { llm_export_allowed: true }),
        aKnowledgeBaseDetail("영업 지원", { llm_export_allowed: true }),
      ],
    });
    renderPage(<EvaluationRunPage id={run.id} />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "같은 조건으로 다시 시작" }));
    const dialog = await screen.findByRole("dialog", { name: "평가 시작" });
    await waitFor(() => {
      expect(checkbox(dialog)).toHaveProperty("checked", true);
    });

    await user.click(within(dialog).getByRole("radio", { name: /영업 지원/u }));

    expect(checkbox(dialog)).toHaveProperty("checked", false);
  });

  test("고른 지식베이스가 삭제돼 다른 것으로 바뀌면 판정 칸을 끈다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const run = aRun("취소", { status: "cancelled", judge: true });
    const both = aSetDetail("사내 규정 질의", {
      query_count: 310,
      knowledge_bases: [coverageOf("전사 지식", 39), coverageOf("영업 지원", 6)],
    });
    signedIn();
    serveEvaluations([{ detail: both }]);
    serveEvaluationRuns({
      runs: [run],
      options: CONFIGURED,
      knowledgeBases: [
        aKnowledgeBaseDetail("전사 지식", { llm_export_allowed: true }),
        aKnowledgeBaseDetail("영업 지원", { llm_export_allowed: true }),
      ],
    });
    renderPage(<EvaluationRunPage id={run.id} />);
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    await user.click(await screen.findByRole("button", { name: "같은 조건으로 다시 시작" }));
    const dialog = await screen.findByRole("dialog", { name: "평가 시작" });
    await waitFor(() => {
      expect(checkbox(dialog)).toHaveProperty("checked", true);
    });

    network.use(
      http.get(api("/admin/evaluation-sets/:set_id"), () =>
        HttpResponse.json({ ...both, knowledge_bases: [coverageOf("영업 지원", 6)] }),
      ),
    );
    await act(() => vi.advanceTimersByTimeAsync(SLOW_INTERVAL_MS));

    await waitFor(() => {
      expect(within(dialog).queryByRole("radio", { name: /전사 지식/u })).toBeNull();
    });
    expect(checkbox(dialog)).toHaveProperty("checked", false);
  });

  test("허용을 읽기 전에는 평가를 시작하지 못해 다시 시작의 판정이 말없이 빠지지 않는다", async () => {
    const run = aRun("취소", { status: "cancelled", judge: true });
    signedIn();
    serveEvaluations([SET]);
    serveEvaluationRuns({ runs: [run], options: CONFIGURED });
    network.use(
      http.get(api("/admin/knowledge-bases"), () => new Promise<Response>(() => undefined)),
    );
    renderPage(<EvaluationRunPage id={run.id} />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "같은 조건으로 다시 시작" }));
    const dialog = await screen.findByRole("dialog", { name: "평가 시작" });
    await waitFor(() => {
      expect(within(dialog).getByRole("checkbox", { name: "리랭크까지 재기" })).toHaveProperty(
        "disabled",
        false,
      );
    });

    expect(within(dialog).getByRole("button", { name: "평가 시작" })).toHaveProperty(
      "disabled",
      true,
    );
  });

  test("허용을 읽지 못하면 까닭을 적고 판정 없이 시작할 수 있다", async () => {
    const run = aRun("취소", { status: "cancelled", judge: true });
    signedIn();
    serveEvaluations([SET]);
    const server = serveEvaluationRuns({ runs: [run], options: CONFIGURED });
    network.use(
      http.get(api("/admin/knowledge-bases"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );
    renderPage(<EvaluationRunPage id={run.id} />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "같은 조건으로 다시 시작" }));
    const dialog = await screen.findByRole("dialog", { name: "평가 시작" });

    await within(dialog).findByText("판정을 걸 수 있는지 읽지 못해 고를 수 없습니다.");
    await submitStart(user, dialog);

    await waitFor(() => {
      expect(server.calls).toHaveLength(1);
    });
    expect(server.calls[0]?.body).not.toHaveProperty("judge");
  });

  test("판정기 설정을 읽지 못하면 까닭을 적는다", async () => {
    const run = aRun("취소", { status: "cancelled", judge: true });
    signedIn();
    serveEvaluations([SET]);
    serveEvaluationRuns({ runs: [run], knowledgeBases: allowed(true) });
    network.use(
      http.get(api("/admin/evaluation-options"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );
    renderPage(<EvaluationRunPage id={run.id} />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "같은 조건으로 다시 시작" }));
    const dialog = await screen.findByRole("dialog", { name: "평가 시작" });

    await within(dialog).findByText("판정을 걸 수 있는지 읽지 못해 고를 수 없습니다.");
    expect(checkbox(dialog)).toHaveProperty("disabled", true);
  });

  test("판정기가 없는 설치는 잠기고 까닭이 보인다", async () => {
    const { dialog } = await openStart(false, {
      options: { judge_configured: false, judge_model: null },
    });

    await within(dialog).findByText("이 설치에는 판정기가 설정되지 않아 고를 수 없습니다.");
    expect(checkbox(dialog)).toHaveProperty("disabled", true);
  });
});

function openPair(schedule: EvaluationSchedule | null, scene: RunScene = {}) {
  const baseline = aFinishedRun({ is_baseline: true, baseline_comparison: null });
  signedIn();
  serveEvaluations([SET]);
  serveEvaluationRuns({
    runs: [baseline],
    knowledgeBases: allowed(true),
    options: CONFIGURED,
    ...scene,
  });
  const server = serveSchedules({
    pair: aPairDetail({
      evaluation_set_id: SET_ID,
      knowledge_base_id: BASE_ID,
      baseline,
      active_runs: [],
    }),
    schedule,
  });
  renderPage(<EvaluationPairPage setId={SET_ID} knowledgeBaseId={BASE_ID} />);
  return server;
}

async function openDialog(user: ReturnType<typeof userEvent.setup>, button: string) {
  await user.click(await screen.findByRole("button", { name: button }));
  return screen.findByRole("dialog", { name: /평가 일정/u });
}

describe("일정 창", () => {
  test("켜면 judge 를 보내고 회차마다 몇 건인지 적는다", async () => {
    const server = openPair(null);
    const user = userEvent.setup();
    const dialog = await openDialog(user, "일정 생성");

    await waitFor(() => {
      expect(checkbox(dialog)).toHaveProperty("disabled", false);
    });
    expect(dialog.textContent).toContain(
      "켜면 회차마다 많아야 3,100건의 질의와 조각의 글이 설치 밖의 LLM으로 나갑니다.",
    );
    await user.click(checkbox(dialog));
    await user.click(within(dialog).getByRole("button", { name: "일정 생성" }));

    await waitFor(() => {
      expect(server.calls).toHaveLength(1);
    });
    expect(server.calls[0]?.body).toMatchObject({ judge: true });
  });

  test("허용하지 않으면 잠기고 지식베이스 설정으로 간다", async () => {
    openPair(null, { knowledgeBases: allowed(false) });
    const user = userEvent.setup();
    const dialog = await openDialog(user, "일정 생성");

    await within(dialog).findByText(
      "전사 지식 지식베이스가 LLM으로 내보내기를 허용하지 않아 고를 수 없습니다.",
    );
    expect(checkbox(dialog)).toHaveProperty("disabled", true);
    expect(within(dialog).getByRole("link", { name: "지식베이스 설정으로" })).toBeTruthy();
  });

  test("판정기 설정을 읽지 못하면 읽는 중에 머물지 않고 까닭을 적는다", async () => {
    openPair(null);
    network.use(
      http.get(api("/admin/evaluation-options"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );
    const user = userEvent.setup();
    const dialog = await openDialog(user, "일정 생성");

    await within(dialog).findByText("판정을 걸 수 있는지 읽지 못해 고를 수 없습니다.");
    expect(checkbox(dialog)).toHaveProperty("disabled", true);
  });

  test("새로 켠 뒤 허용이 꺼지면 칸이 꺼지고 judge 를 보내지 않는다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const server = openPair(null);
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    const dialog = await openDialog(user, "일정 생성");
    await waitFor(() => {
      expect(checkbox(dialog)).toHaveProperty("disabled", false);
    });
    await user.click(checkbox(dialog));

    network.use(
      http.get(api("/admin/knowledge-bases"), () =>
        HttpResponse.json({
          knowledge_bases: allowed(false).map(summaryOf),
          installation: anInstallation(),
        }),
      ),
    );
    await act(() => vi.advanceTimersByTimeAsync(SLOW_INTERVAL_MS));

    await within(dialog).findByText(
      "전사 지식 지식베이스가 LLM으로 내보내기를 허용하지 않아 고를 수 없습니다.",
    );
    expect(checkbox(dialog)).toHaveProperty("checked", false);
    await user.click(within(dialog).getByRole("button", { name: "일정 생성" }));
    await waitFor(() => {
      expect(server.calls).toHaveLength(1);
    });
    expect(server.calls[0]?.body).not.toHaveProperty("judge");
  });

  test("켜 둔 일정은 허용이 꺼져도 끌 수 있고, 다른 칸만 고치면 judge 를 보내지 않는다", async () => {
    const server = openPair(aSchedule({ judge: true }), { knowledgeBases: allowed(false) });
    const user = userEvent.setup();
    const dialog = await openDialog(user, "일정 수정");

    await within(dialog).findByText(
      "전사 지식 지식베이스가 LLM으로 내보내기를 허용하지 않아 회차마다 판정을 건너뜁니다.",
    );
    expect(checkbox(dialog)).toHaveProperty("checked", true);
    expect(checkbox(dialog)).toHaveProperty("disabled", false);
    await user.click(within(dialog).getByRole("checkbox", { name: "리랭크까지 재기" }));
    await user.click(within(dialog).getByRole("button", { name: "저장" }));

    await waitFor(() => {
      expect(server.calls).toHaveLength(1);
    });
    expect(server.calls[0]?.body).toEqual({ rerank: false });
  });

  test("켜 둔 판정을 끄면 judge: false 를 보낸다", async () => {
    const server = openPair(aSchedule({ judge: true }));
    const user = userEvent.setup();
    const dialog = await openDialog(user, "일정 수정");

    await waitFor(() => {
      expect(checkbox(dialog)).toHaveProperty("disabled", false);
    });
    await user.click(checkbox(dialog));
    await user.click(within(dialog).getByRole("button", { name: "저장" }));

    await waitFor(() => {
      expect(server.calls).toHaveLength(1);
    });
    expect(server.calls[0]?.body).toEqual({ judge: false });
  });

  test.each([
    [true, "끝나면 판정"],
    [false, "하지 않음"],
  ])("짝 화면의 일정 상자는 판정을 걸었는지(%s) 적는다", async (judge, text) => {
    openPair(aSchedule({ judge }));

    const region = await screen.findByRole("region", { name: "일정" });
    const term = await within(region).findByText("LLM 판정");
    expect(term.parentElement?.textContent).toBe(`LLM 판정${text}`);
  });
});
