// 결과 화면의 LLM 판정 자리(eval-screen 티켓 24, 명세 "LLM 판정과 빠진 정답 후보", 그려 둔 보드 judge-locked, judge-nokey,
// judge-confirm, judge-going, judge-failed, judge-skipped, judged). 상태마다 보이는 것과, 확인 창을 거치지 않고 판정이 걸리는
// 길이 없는지를 본다. 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다.

import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import type { EvaluationRun } from "../../api/evaluations/runs";
import { FAST_INTERVAL_MS, SLOW_INTERVAL_MS } from "../../hooks/usePolledRead";
import { serveEvaluationRuns, type RunScene } from "../../testing/evaluationRunServer";
import { aFinishedRun, aRun } from "../../testing/evaluationRuns";
import { serveEvaluations } from "../../testing/evaluationServer";
import { aSetDetail, coverageOf } from "../../testing/evaluations";
import { aKnowledgeBaseId } from "../../testing/ids";
import { aKnowledgeBaseDetail } from "../../testing/knowledgeBases";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn } from "../../testing/session";
import { EvaluationRunPage } from "./EvaluationRunPage";

type Judgment = EvaluationRun["judgment"];

const SET = {
  detail: aSetDetail("사내 규정 질의", {
    query_count: 310,
    document_count: 41,
    knowledge_bases: [coverageOf("전사 지식", 39)],
  }),
};

const ALLOWED = [aKnowledgeBaseDetail("전사 지식", { llm_export_allowed: true })];
const CONFIGURED = { judge_configured: true, judge_model: "claude-test" };

function judged(overrides: Partial<Judgment>): EvaluationRun {
  return aFinishedRun({
    judgment: {
      status: "none",
      progress: { measured: 0, total: 0 },
      reason: null,
      failure_category: null,
      model: null,
      finished_at: null,
      relevant_rate: null,
      agreement_rate: null,
      candidate_count: null,
      ...overrides,
    },
  });
}

function open(run: EvaluationRun, scene: RunScene = {}, address = "") {
  history.replaceState(null, "", `/evaluations/runs/${run.id}${address}`);
  signedIn();
  serveEvaluations([SET]);
  const server = serveEvaluationRuns({
    runs: [run],
    knowledgeBases: ALLOWED,
    options: CONFIGURED,
    ...scene,
  });
  renderPage(<EvaluationRunPage id={run.id} />);
  return server;
}

const text = (): string => document.body.textContent;
const posts = (server: ReturnType<typeof open>): string[] =>
  server.calls.filter((call) => call.method === "POST").map((call) => call.path);
const judgeButton = () => screen.findByRole("button", { name: "LLM으로 판정하기" });
const summary = () => screen.findByRole("region", { name: "요약 숫자" });

beforeEach(() => {
  history.replaceState(null, "", "/");
});

afterEach(() => {
  vi.useRealTimers();
});

describe("걸기 전", () => {
  test("허용하지 않은 지식베이스는 단추가 잠기고 까닭과 설정으로 가는 길이 보인다", async () => {
    const server = open(judged({}), {
      knowledgeBases: [aKnowledgeBaseDetail("전사 지식", { llm_export_allowed: false })],
    });

    expect(
      await screen.findByText("전사 지식 지식베이스는 LLM으로 내보내기를 허용하지 않습니다"),
    ).toBeTruthy();
    expect((await judgeButton()).hasAttribute("disabled")).toBe(true);
    expect(screen.getByRole("link", { name: "지식베이스 설정으로" }).getAttribute("href")).toBe(
      `/knowledge-bases/${aKnowledgeBaseId("전사 지식")}`,
    );
    expect(posts(server)).toEqual([]);
  });

  test("판정기가 없는 설치는 단추가 잠기고 까닭이 보인다", async () => {
    open(judged({}), { options: { judge_configured: false, judge_model: null } });

    expect(await screen.findByText("이 설치에는 판정기가 설정되지 않았습니다")).toBeTruthy();
    expect((await judgeButton()).hasAttribute("disabled")).toBe(true);
  });

  test("걸 수 있으면 확인 창을 거쳐야만 요청이 나간다", async () => {
    const server = open(judged({}));
    const user = userEvent.setup();
    await waitFor(async () => {
      expect((await judgeButton()).hasAttribute("disabled")).toBe(false);
    });

    await user.click(await judgeButton());
    const dialog = await screen.findByRole("dialog", { name: "LLM으로 관련성을 판정합니다" });
    expect(dialog.textContent).toContain("리랭크 뒤 위쪽 10개 조각");
    expect(dialog.textContent).toContain("많아야 3,060건(질의 306건에 10건씩)");
    expect(dialog.textContent).toContain("질의와 조각의 글이 설치 밖의 LLM으로 나갑니다");
    expect(dialog.textContent).toContain(
      "전사 지식 지식베이스는 LLM으로 내보내기를 허용한 상태입니다.",
    );
    expect(dialog.textContent).not.toContain("비용");
    expect(posts(server)).toEqual([]);

    await user.click(within(dialog).getByRole("button", { name: "취소" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(posts(server)).toEqual([]);

    await user.click(await judgeButton());
    await user.click(await screen.findByRole("button", { name: "판정 시작" }));

    expect(
      await screen.findByText("판정을 기다립니다. 앞의 평가나 판정이 끝나면 시작합니다."),
    ).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(posts(server)).toHaveLength(1);
    expect(posts(server)[0]).toMatch(/\/judgment$/u);
  });

  test("걸기가 거절되면 창에 까닭을 두고 닫지 않는다", async () => {
    open(judged({}), { judgmentRefusal: "llm_export_not_allowed" });
    const user = userEvent.setup();
    await waitFor(async () => {
      expect((await judgeButton()).hasAttribute("disabled")).toBe(false);
    });

    await user.click(await judgeButton());
    await user.click(await screen.findByRole("button", { name: "판정 시작" }));

    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText("판정을 걸지 못했습니다")).toBeTruthy();
    expect(dialog.textContent).toContain("이 지식베이스는 LLM으로 내보내기를 허용하지 않습니다.");
  });

  test("확인 창을 연 사이 다른 곳에서 건 판정이 읽히면 창을 치우고, 그 판정이 끝나도 다시 띄우지 않는다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const run = judged({});
    const server = open(run);
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    await waitFor(async () => {
      expect((await judgeButton()).hasAttribute("disabled")).toBe(false);
    });
    await user.click(await judgeButton());
    await screen.findByRole("dialog", { name: "LLM으로 관련성을 판정합니다" });

    server.change({ ...run, judgment: { ...run.judgment, status: "running" } });
    await act(() => vi.advanceTimersByTimeAsync(SLOW_INTERVAL_MS));
    await screen.findByText("LLM이 판정하고 있습니다");
    expect(screen.queryByRole("dialog")).toBeNull();

    server.change({ ...run, judgment: { ...run.judgment, status: "cancelled" } });
    await act(() => vi.advanceTimersByTimeAsync(FAST_INTERVAL_MS));
    await screen.findByRole("button", { name: "다시 판정하기" });
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  test("확인 창을 연 사이 다른 곳에서 건 판정이 끝까지 돌았으면 창을 치운다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const run = judged({});
    const server = open(run);
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    await waitFor(async () => {
      expect((await judgeButton()).hasAttribute("disabled")).toBe(false);
    });
    await user.click(await judgeButton());
    await screen.findByRole("dialog", { name: "LLM으로 관련성을 판정합니다" });

    server.change({ ...run, judgment: { ...run.judgment, status: "completed" } });
    await act(() => vi.advanceTimersByTimeAsync(SLOW_INTERVAL_MS));

    await screen.findByRole("region", { name: "LLM 관련성 판정" });
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  test("지식베이스의 허용을 읽지 못하면 단추가 잠기고 읽지 못했다고 알린다", async () => {
    signedIn();
    const run = judged({});
    history.replaceState(null, "", `/evaluations/runs/${run.id}`);
    serveEvaluations([SET]);
    serveEvaluationRuns({ runs: [run], options: CONFIGURED });
    network.use(
      http.get(api("/admin/knowledge-bases/:knowledge_base_id"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );
    renderPage(<EvaluationRunPage id={run.id} />);

    expect(await screen.findByText("판정을 걸 수 있는지 읽지 못했습니다")).toBeTruthy();
    expect((await judgeButton()).hasAttribute("disabled")).toBe(true);
  });
});

describe("대기와 판정 중", () => {
  test("대기는 기다린다는 말과 판정 취소이고, 취소하면 판정 취소됨이 된다", async () => {
    const server = open(judged({ status: "queued", progress: { measured: 0, total: 3060 } }));
    const user = userEvent.setup();

    expect(
      await screen.findByText("판정을 기다립니다. 앞의 평가나 판정이 끝나면 시작합니다."),
    ).toBeTruthy();
    expect(screen.getByText("판정 대기")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "LLM으로 판정하기" })).toBeNull();

    await user.click(screen.getByRole("button", { name: "판정 취소" }));

    expect(
      await screen.findByText(
        "판정을 취소했습니다. 3,060건 중 0건을 판정했고, 받은 판정은 남아 있습니다.",
      ),
    ).toBeTruthy();
    expect(screen.getByText("판정 취소됨")).toBeTruthy();
    expect(posts(server)).toEqual([expect.stringMatching(/\/judgment\/cancel$/u)]);

    // 다시 판정하기도 확인 창을 거친다.
    await user.click(screen.getByRole("button", { name: "다시 판정하기" }));
    await screen.findByRole("dialog", { name: "LLM으로 관련성을 판정합니다" });
    expect(posts(server)).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: "판정 시작" }));
    expect(await screen.findByText("판정 대기")).toBeTruthy();
    expect(posts(server)).toHaveLength(2);
  });

  test("판정 중은 진행과 지표를 함께 보이고 5초마다 읽는다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const server = open(judged({ status: "running", progress: { measured: 1140, total: 3060 } }));

    expect(await screen.findByText("LLM이 판정하고 있습니다")).toBeTruthy();
    expect(text()).toContain("3,060건 중 1,140건");
    const bar = screen.getByRole("progressbar", { name: "판정 진행" });
    expect(bar.getAttribute("aria-valuenow")).toBe("1140");
    expect(bar.getAttribute("aria-valuemax")).toBe("3060");
    expect(text()).toContain(
      "평가의 지표는 이미 나와 있습니다. 판정의 숫자와 빠진 정답 후보는 판정이 끝나면 붙습니다.",
    );
    expect((await summary()).textContent).toContain("0.915");
    expect(screen.getByRole("button", { name: "판정 취소" })).toBeTruthy();

    const first = server.runReads();
    await act(() => vi.advanceTimersByTimeAsync(FAST_INTERVAL_MS));
    await waitFor(() => {
      expect(server.runReads()).toBeGreaterThan(first);
    });
  });
});

describe("판정 취소의 거절", () => {
  test("그사이 끝난 판정이라 거절된 취소의 알림은 다음 판정에 다시 뜨지 않는다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const run = judged({ status: "queued" });
    const done = { ...run, judgment: { ...run.judgment, status: "completed" as const } };
    const server = open(run);
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    network.use(
      http.post(api("/admin/evaluation-runs/:run_id/judgment/cancel"), () => {
        server.change(done);
        return HttpResponse.json(problem("judgment_not_running", "도는 판정이 아닙니다", 409), {
          status: 409,
        });
      }),
    );

    await user.click(await screen.findByRole("button", { name: "판정 취소" }));
    await screen.findByRole("region", { name: "LLM 관련성 판정" });
    server.change(run);
    await act(() => vi.advanceTimersByTimeAsync(SLOW_INTERVAL_MS));

    await screen.findByRole("button", { name: "판정 취소" });
    expect(screen.queryByText("판정을 취소하지 못했습니다")).toBeNull();
  });
});

describe("응답을 기다리는 취소", () => {
  test.each([
    ["failed", "judge_rejected", "다시 판정하기"],
    ["skipped", "llm_export_not_allowed", "LLM으로 판정하기"],
  ] as const)(
    "취소를 기다리는 동안 %s 로 끝난 판정은 다시 걸 수 없다",
    async (status, reason, label) => {
      vi.useFakeTimers({ shouldAdvanceTime: true });
      const run = judged({ status: "running", progress: { measured: 1, total: 10 } });
      const ended = { ...run, judgment: { ...run.judgment, status, reason } };
      const server = open(run);
      const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
      network.use(
        http.post(
          api("/admin/evaluation-runs/:run_id/judgment/cancel"),
          () => new Promise<Response>(() => undefined),
        ),
      );

      await user.click(await screen.findByRole("button", { name: "판정 취소" }));
      server.change(ended);
      await act(() => vi.advanceTimersByTimeAsync(FAST_INTERVAL_MS));

      const again = await screen.findByRole("button", { name: label });
      expect(again).toHaveProperty("disabled", true);
    },
  );
});

describe("끝나지 않고 남은 판정", () => {
  test("실패는 까닭의 문장과 다시 판정하기이고 지표는 그대로다", async () => {
    const server = open(
      judged({ status: "failed", reason: "judge_rejected", failure_category: "usage_limit" }),
    );
    const user = userEvent.setup();

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("LLM 판정을 끝내지 못했습니다");
    expect(alert.textContent).toContain(
      "LLM이 요청을 거절했습니다(사용 한도 초과). 평가의 지표는 그대로이고, 판정의 숫자와 빠진 정답 후보는 내지 않았습니다.",
    );
    expect((await summary()).textContent).toContain("0.915");
    expect(screen.getByText("판정 실패")).toBeTruthy();
    expect(screen.queryByRole("region", { name: "LLM 관련성 판정" })).toBeNull();

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "다시 판정하기" }).hasAttribute("disabled")).toBe(
        false,
      );
    });
    await user.click(screen.getByRole("button", { name: "다시 판정하기" }));
    await screen.findByRole("dialog", { name: "LLM으로 관련성을 판정합니다" });
    expect(posts(server)).toEqual([]);
  });

  test("실패한 판정을 다시 걸 수 없는 지식베이스면 단추가 잠기고 까닭이 보인다", async () => {
    open(judged({ status: "failed", reason: "worker_lost" }), {
      knowledgeBases: [aKnowledgeBaseDetail("전사 지식", { llm_export_allowed: false })],
    });

    expect(
      await screen.findByText("전사 지식 지식베이스는 LLM으로 내보내기를 허용하지 않습니다"),
    ).toBeTruthy();
    expect(screen.getByRole("button", { name: "다시 판정하기" }).hasAttribute("disabled")).toBe(
      true,
    );
  });

  test("건너뜀은 까닭과 설정으로 가는 길이고, 허용하면 LLM으로 판정하기를 걸 수 있다", async () => {
    open(judged({ status: "skipped", reason: "llm_export_not_allowed" }));

    expect(await screen.findByText("LLM 판정을 건너뛰었습니다")).toBeTruthy();
    expect(text()).toContain(
      "일정은 판정까지 하도록 정해져 있지만, 평가가 끝났을 때 전사 지식 지식베이스의 LLM으로 내보내기 허용이 꺼져 있었습니다.",
    );
    expect(screen.getByText("판정 건너뜀")).toBeTruthy();
    expect(screen.getByRole("link", { name: "지식베이스 설정으로" })).toBeTruthy();
    await waitFor(async () => {
      expect((await judgeButton()).hasAttribute("disabled")).toBe(false);
    });
  });

  test("멈춤은 허용이 꺼져 있으면 설정으로 가는 길만 있다", async () => {
    open(judged({ status: "stopped", progress: { measured: 1140, total: 3060 } }), {
      knowledgeBases: [aKnowledgeBaseDetail("전사 지식", { llm_export_allowed: false })],
    });

    expect(
      await screen.findByText(
        "LLM으로 내보내기 허용이 꺼져 판정을 멈췄습니다. 3,060건 중 1,140건을 판정했고, 받은 판정은 남아 있습니다.",
      ),
    ).toBeTruthy();
    expect(screen.getByText("판정 멈춤")).toBeTruthy();
    expect(screen.getByRole("link", { name: "지식베이스 설정으로" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "다시 판정하기" })).toBeNull();
  });

  test("멈춤은 허용이 다시 켜졌으면 다시 판정하기도 보인다", async () => {
    open(judged({ status: "stopped", progress: { measured: 1140, total: 3060 } }));

    expect(await screen.findByRole("button", { name: "다시 판정하기" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "지식베이스 설정으로" })).toBeTruthy();
  });
});

describe("끝난 판정", () => {
  const done = {
    status: "completed",
    progress: { measured: 3060, total: 3060 },
    model: "claude-test",
    finished_at: "2026-12-21T00:00:00Z",
    relevant_rate: 0.194,
    agreement_rate: 0.948,
  } as const;

  test("참고 숫자 둘이 붙고 판정 단추는 없다", async () => {
    open(judged(done));

    const section = await screen.findByRole("region", { name: "LLM 관련성 판정" });
    expect(section.textContent).toContain("리랭크 뒤 위쪽 10개 조각이 질의와 관련 있는지");
    expect(section.textContent).toContain("관련 있다고 본 비율0.194");
    expect(section.textContent).toContain("기대 근거와 같은 판단0.948");
    expect(screen.getByText("판정 끝남")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "LLM으로 판정하기" })).toBeNull();
    expect(screen.queryByRole("button", { name: "다시 판정하기" })).toBeNull();
  });

  test("판정한 조각이 없으면 0%가 아니라 까닭이 보인다", async () => {
    open(judged({ ...done, relevant_rate: null, agreement_rate: null }));

    const section = await screen.findByRole("region", { name: "LLM 관련성 판정" });
    expect(section.textContent).toContain("관련 있다고 본 비율판정한 조각이 없습니다");
    expect(section.textContent).toContain("기대 근거와 같은 판단판정한 조각이 없습니다");
    expect(section.textContent).not.toContain("0.000");
  });

  test("기대 근거에 닿은 조각이 없으면 같은 판단의 자리만 다른 까닭이다", async () => {
    open(judged({ ...done, agreement_rate: null }));

    const section = await screen.findByRole("region", { name: "LLM 관련성 판정" });
    expect(section.textContent).toContain("관련 있다고 본 비율0.194");
    expect(section.textContent).toContain(
      "기대 근거와 같은 판단판정한 조각 가운데 기대 근거에 닿은 것이 없습니다",
    );
  });

  test("판정이 끝난 실행은 쓰지 않는 지식베이스의 허용을 읽지 않는다", async () => {
    const run = judged(done);
    signedIn();
    history.replaceState(null, "", `/evaluations/runs/${run.id}`);
    serveEvaluations([SET]);
    serveEvaluationRuns({ runs: [run], options: CONFIGURED });
    let reads = 0;
    network.use(
      http.get(api("/admin/knowledge-bases/:knowledge_base_id"), () => {
        reads += 1;
        return HttpResponse.json(ALLOWED[0]);
      }),
    );
    renderPage(<EvaluationRunPage id={run.id} />);

    await screen.findByRole("region", { name: "LLM 관련성 판정" });
    expect(reads).toBe(0);
  });

  test("그때의 설정에 걸어 두었는지와 어떻게 됐는지를 함께 적는다", async () => {
    open(judged(done), {}, "?tab=settings");

    const box = await screen.findByText("LLM 판정");
    expect(box.parentElement?.textContent).toContain("나중에 걸어 판정 끝남(claude-test");
  });
});

describe("평가의 진행과 대기 화면", () => {
  test.each([
    [true, "끝나면 판정"],
    [false, "하지 않음"],
  ])("조건에 판정을 걸었는지(%s) 적는다", async (judge, shown) => {
    open(aRun("도는 것", { judge }));

    const term = await screen.findByText("LLM 판정");
    expect(term.parentElement?.textContent).toBe(`LLM 판정${shown}`);
  });

  test("앞에서 판정이 돌고 있으면 그 판정의 진행을 적는다", async () => {
    open(
      aRun("기다리는 것", {
        status: "queued",
        started_at: null,
        queue: {
          waiting_ahead: 0,
          running: [
            {
              run_id: aRun("앞의 것").id,
              kind: "judgment",
              evaluation_set_name: "사내 규정 질의",
              knowledge_base_name: "전사 지식",
              progress: { measured: 1140, total: 3060 },
            },
          ],
        },
      }),
    );

    await screen.findByText("앞의 판정이 끝나기를 기다립니다");
    expect(text()).toContain(
      "사내 규정 질의, 전사 지식의 판정이 3,060건 중 1,140건까지 돌았습니다.",
    );
    expect(text()).toContain("그 판정이 끝나면 이어서 시작합니다.");
  });
});
