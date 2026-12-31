// 일정 창 셋, 떨어진 짝의 화면, "확인 필요"의 상자와 메뉴의 세모(eval-screen 티켓 20, 그려 둔 보드 sched-new, sched,
// sched-delete, pair-drop, eval, dash). 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다.

import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, test, vi } from "vitest";
import type { EvaluationRun } from "../../api/evaluations/runs";
import type { EvaluationAttention, EvaluationSchedule } from "../../api/evaluations/schedules";
import { SLOW_INTERVAL_MS } from "../../hooks/usePolledRead";
import { aDashboard, aKnowledgeBase } from "../../testing/dashboard";
import { serveDashboard } from "../../testing/dashboardServer";
import { serveEvaluationRuns } from "../../testing/evaluationRunServer";
import {
  aComparison,
  aDelta,
  aFinishedRun,
  aPair,
  aPairDetail,
  aRun,
  atLocal,
} from "../../testing/evaluationRuns";
import { serveSchedules } from "../../testing/evaluationScheduleServer";
import { aDropItem, aFailureItem, aSchedule } from "../../testing/evaluationSchedules";
import { serveEvaluations } from "../../testing/evaluationServer";
import { aSetDetail, coverageOf } from "../../testing/evaluations";
import { aKnowledgeBaseId, anEvaluationId } from "../../testing/ids";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn } from "../../testing/session";
import { DashboardPage } from "./DashboardPage";
import { EvaluationPairPage } from "./EvaluationPairPage";
import { EvaluationSetPage } from "./EvaluationSetPage";
import { EvaluationsPage } from "./EvaluationsPage";

const SET_ID = anEvaluationId("set", "사내 규정 질의");
const BASE_ID = aKnowledgeBaseId("전사 지식");

const SET = {
  detail: aSetDetail("사내 규정 질의", {
    query_count: 310,
    knowledge_bases: [coverageOf("전사 지식", 39)],
  }),
};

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

interface PairScene {
  readonly schedule?: EvaluationSchedule | null;
  readonly baseline?: EvaluationRun | null;
  readonly runs?: readonly EvaluationRun[];
  readonly attention?: readonly EvaluationAttention[];
}

function openPair({
  schedule = null,
  baseline = BASELINE,
  runs = [BASELINE],
  attention = [],
}: PairScene = {}) {
  signedIn();
  serveEvaluations([SET]);
  serveEvaluationRuns({ runs: [...runs] });
  const server = serveSchedules({
    pair: aPairDetail({
      evaluation_set_id: SET_ID,
      knowledge_base_id: BASE_ID,
      baseline,
      active_runs: [],
    }),
    schedule,
    attention,
  });
  renderPage(<EvaluationPairPage setId={SET_ID} knowledgeBaseId={BASE_ID} />);
  return server;
}

async function section() {
  return screen.findByRole("region", { name: "일정" });
}

async function openCreate(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole("button", { name: "일정 생성" }));
  return screen.findByRole("dialog", { name: "평가 일정 생성" });
}

async function openEdit(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole("button", { name: "일정 수정" }));
  return screen.findByRole("dialog", { name: "평가 일정 수정" });
}

describe("일정 창", () => {
  test("일정이 없는 짝은 안내와 일정 생성 단추를 둔다", async () => {
    openPair();

    const region = await section();
    expect(within(region).getByText("일정이 없습니다")).toBeTruthy();
    expect(within(region).getByRole("button", { name: "일정 생성" })).toBeTruthy();
  });

  test("매일을 고르면 cron 표현식으로 바꿔 미리 보고 저장한다", async () => {
    const server = openPair();
    const user = userEvent.setup();
    const dialog = await openCreate(user);

    await user.selectOptions(within(dialog).getByRole("combobox", { name: "매일 시각" }), "4");

    expect(await within(dialog).findByText("매일 04:00에 평가합니다.")).toBeTruthy();
    const runs = await within(dialog).findByRole("list", { name: "다음 실행" });
    expect(within(runs).getAllByRole("listitem")).toHaveLength(3);
    expect(server.previews.at(-1)).toBe("0 4 * * *");
    await user.click(within(dialog).getByRole("button", { name: "일정 생성" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(server.calls.map((call) => [call.method, call.body])).toEqual([
      [
        "POST",
        {
          evaluation_set_id: SET_ID,
          knowledge_base_id: BASE_ID,
          schedule: "0 4 * * *",
          rerank: true,
          drop_threshold: 0.02,
        },
      ],
    ]);
    const region = await section();
    expect(await within(region).findByText("0 4 * * *")).toBeTruthy();
    expect(within(region).getByText("리랭크 뒤까지")).toBeTruthy();
  });

  test("기준 실행이 있으면 폭의 설명이 그 적중률@5로 예를 들고, 고친 폭을 따른다", async () => {
    openPair();
    const user = userEvent.setup();
    const dialog = await openCreate(user);

    expect(dialog.textContent).not.toContain("기준 실행이 없습니다");
    const field = within(dialog).getByRole("textbox", { name: "알리는 하락 폭" });
    await user.clear(field);
    await user.type(field, "0.05");

    // 기준 실행의 리랭크 뒤 적중률@5는 0.915 이고, 리랭크를 끄면 합친 뒤 단계의 0.856 으로 견준다.
    expect(dialog.textContent).toContain("기준 실행의 적중률@5가 0.915이면, 0.865보다");
    await user.click(within(dialog).getByRole("checkbox", { name: "리랭크까지 재기" }));
    expect(dialog.textContent).toContain("기준 실행의 적중률@5가 0.856이면, 0.806보다");
  });

  test("기준 실행이 없으면 떨어졌는지 알리지 못한다고 안내한다", async () => {
    openPair({ baseline: null });
    const user = userEvent.setup();

    const dialog = await openCreate(user);

    expect(within(dialog).getByText("기준 실행이 없습니다")).toBeTruthy();
    expect(dialog.textContent).toContain(
      "일정은 돌지만 기준이 없어 떨어졌는지 알리지 못합니다. 이 짝의 화면에서 기준 실행을 정하세요.",
    );
  });

  test("틀린 폭과 칸이 모자란 표현식은 보내지 않는다", async () => {
    const server = openPair();
    const user = userEvent.setup();
    const dialog = await openCreate(user);
    await user.click(within(dialog).getByRole("radio", { name: "직접 쓰기(cron 표현식)" }));
    await user.type(within(dialog).getByRole("textbox", { name: "cron 표현식" }), "0 4 1 *");
    const field = within(dialog).getByRole("textbox", { name: "알리는 하락 폭" });
    await user.clear(field);
    await user.type(field, "0");

    await user.click(within(dialog).getByRole("button", { name: "일정 생성" }));

    expect(dialog.textContent).toContain("다섯 칸이어야 합니다. 지금은 네 칸입니다.");
    expect(dialog.textContent).toContain("0보다 크고 1 이하인 수를 소수 셋째 자리까지 적으세요.");
    expect(server.calls).toEqual([]);
  });

  test("서버가 거절한 표현식의 글은 직접 쓰기 칸 아래에 선다", async () => {
    openPair();
    const user = userEvent.setup();
    const dialog = await openCreate(user);
    await user.click(within(dialog).getByRole("radio", { name: "직접 쓰기(cron 표현식)" }));
    await user.type(within(dialog).getByRole("textbox", { name: "cron 표현식" }), "99 * * * *");
    network.use(
      http.post(api("/admin/evaluation-schedules"), () =>
        HttpResponse.json(
          {
            ...problem("validation_error", "틀린 요청", 422),
            errors: [
              { loc: ["body", "schedule"], msg: "없는 분입니다.", type: "invalid_schedule" },
            ],
          },
          { status: 422 },
        ),
      ),
    );

    await user.click(within(dialog).getByRole("button", { name: "일정 생성" }));

    expect(await within(dialog).findByText("없는 분입니다.")).toBeTruthy();
    expect(screen.getByRole("dialog", { name: "평가 일정 생성" })).toBeTruthy();
  });

  test("풀 수 없는 표현식의 일정은 직접 쓰기로 열리고, 끄면 꺼짐과 다음 실행 없음이 된다", async () => {
    const server = openPair({ schedule: aSchedule({ schedule: "*/7 1-5 * * *" }) });
    const user = userEvent.setup();
    const dialog = await openEdit(user);

    const custom = within(dialog).getByRole("textbox", { name: "cron 표현식" });
    expect(custom).toHaveProperty("value", "*/7 1-5 * * *");
    await user.click(within(dialog).getByRole("switch", { name: "일정 켜기" }));
    await user.click(within(dialog).getByRole("button", { name: "저장" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(server.calls.map((call) => [call.method, call.body])).toEqual([
      ["PATCH", { enabled: false }],
    ]);
    const region = await section();
    expect(await within(region).findByText("꺼짐")).toBeTruthy();
    expect(within(region).getByText("다음 실행 없음")).toBeTruthy();
  });

  test("수정은 고친 칸만 보낸다", async () => {
    const server = openPair({ schedule: aSchedule() });
    const user = userEvent.setup();
    const dialog = await openEdit(user);
    const field = within(dialog).getByRole("textbox", { name: "알리는 하락 폭" });
    await user.clear(field);
    await user.type(field, "0.05");

    await user.click(within(dialog).getByRole("button", { name: "저장" }));

    await waitFor(() => {
      expect(server.calls).toHaveLength(1);
    });
    expect(server.calls[0]?.body).toEqual({ drop_threshold: 0.05 });
  });

  // 서버는 받은 표현식을 적은 그대로 저장한다. 칸 사이에 빈칸이 더 있는 표현식(이 시험의 값)은 틀로 읽히지 않아 직접 쓰기로
  // 열리고, 창이 보내는 값은 앞뒤 빈칸만 뗀 글이다. 그래서 저장된 글과 견주면 고치지 않은 일정을 보내 다른 운영자가 고친
  // 일정을 되돌린다.
  test("저장된 표현식에 빈칸이 더 있어도 고치지 않았으면 일정을 보내지 않는다", async () => {
    const server = openPair({ schedule: aSchedule({ schedule: " 0  2 * * * " }) });
    const user = userEvent.setup();
    const dialog = await openEdit(user);
    const field = within(dialog).getByRole("textbox", { name: "알리는 하락 폭" });
    await user.clear(field);
    await user.type(field, "0.05");

    await user.click(within(dialog).getByRole("button", { name: "저장" }));

    await waitFor(() => {
      expect(server.calls).toHaveLength(1);
    });
    expect(server.calls[0]?.body).toEqual({ drop_threshold: 0.05 });
  });

  test("일정 구역의 스위치로 끄고 켠다", async () => {
    const server = openPair({ schedule: aSchedule() });
    const user = userEvent.setup();
    const region = await section();

    await user.click(within(region).getByRole("switch", { name: "일정 켜기" }));

    expect(await within(region).findByText("꺼짐")).toBeTruthy();
    expect(server.calls.map((call) => [call.method, call.body])).toEqual([
      ["PATCH", { enabled: false }],
    ]);
    await user.click(within(region).getByRole("switch", { name: "일정 켜기" }));
    await waitFor(() => {
      expect(server.calls.at(-1)?.body).toEqual({ enabled: true });
    });
    // 다시 켜면 서버가 다음 실행 시각을 새로 정한다.
    await waitFor(() => {
      expect(within(region).queryByText("다음 실행 없음")).toBeNull();
    });
  });

  test("스위치가 거절되면 까닭을 알린다", async () => {
    openPair({ schedule: aSchedule() });
    const user = userEvent.setup();
    const region = await section();
    network.use(
      http.patch(api("/admin/evaluation-schedules/:schedule_id"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );

    await user.click(within(region).getByRole("switch", { name: "일정 켜기" }));

    expect(await within(region).findByText("일정을 바꾸지 못했습니다")).toBeTruthy();
  });

  test("스위치의 실패 알림은 일정 창을 열면 걷힌다", async () => {
    openPair({ schedule: aSchedule() });
    const user = userEvent.setup();
    const region = await section();
    network.use(
      http.patch(api("/admin/evaluation-schedules/:schedule_id"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );
    await user.click(within(region).getByRole("switch", { name: "일정 켜기" }));
    expect(await within(region).findByText("일정을 바꾸지 못했습니다")).toBeTruthy();

    await openEdit(user);

    expect(screen.queryByText("일정을 바꾸지 못했습니다")).toBeNull();
  });

  test("설치의 값을 읽지 못하면 알리고, 다시 읽히면 일정을 생성할 수 있다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    openPair();
    let down = true;
    network.use(
      http.get(api("/admin/evaluation-options"), () =>
        down
          ? HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 })
          : HttpResponse.json({
              max_queries: 1000,
              retention_days: 90,
              reranker_installed: true,
              judge_configured: false,
              judge_model: null,
              running_evaluations: 0,
              waiting_evaluations: 0,
            }),
      ),
    );

    expect(await screen.findByText("값을 새로 읽지 못했습니다")).toBeTruthy();
    down = false;
    await act(() => vi.advanceTimersByTimeAsync(SLOW_INTERVAL_MS));
    await waitFor(() => {
      expect(screen.queryByText("값을 새로 읽지 못했습니다")).toBeNull();
    });
  });

  test("리랭커 서버가 없는데 리랭크까지 재는 일정이면 회차가 실패한다고 알린다", async () => {
    signedIn();
    serveEvaluations([SET]);
    serveEvaluationRuns({ runs: [BASELINE], options: { reranker_installed: false } });
    serveSchedules({
      pair: aPairDetail({
        evaluation_set_id: SET_ID,
        knowledge_base_id: BASE_ID,
        baseline: BASELINE,
        active_runs: [],
      }),
      schedule: aSchedule({ rerank: true }),
    });
    renderPage(<EvaluationPairPage setId={SET_ID} knowledgeBaseId={BASE_ID} />);
    const user = userEvent.setup();

    const dialog = await openEdit(user);

    expect(
      await within(dialog).findByText(
        "이 설치에는 리랭커 서버가 없어 리랭크까지 재는 회차는 실패합니다. 끄면 합친 뒤 단계까지만 잽니다.",
      ),
    ).toBeTruthy();
  });

  test("삭제를 취소하면 수정 창에서 고친 값이 남는다", async () => {
    const server = openPair({ schedule: aSchedule() });
    const user = userEvent.setup();
    const dialog = await openEdit(user);
    const field = within(dialog).getByRole("textbox", { name: "알리는 하락 폭" });
    await user.clear(field);
    await user.type(field, "0.05");

    await user.click(within(dialog).getByRole("button", { name: "일정 삭제" }));
    const confirm = await screen.findByRole("dialog", {
      name: "사내 규정 질의, 전사 지식 일정을 삭제합니다",
    });
    await user.click(within(confirm).getByRole("button", { name: "취소" }));

    const again = screen.getByRole("dialog", { name: "평가 일정 수정" });
    expect(within(again).getByRole("textbox", { name: "알리는 하락 폭" })).toHaveProperty(
      "value",
      "0.05",
    );
    expect(server.calls).toEqual([]);
  });

  test("삭제를 확인하면 보내고 일정이 없는 안내로 돌아간다", async () => {
    const server = openPair({ schedule: aSchedule() });
    const user = userEvent.setup();
    const dialog = await openEdit(user);
    await user.click(within(dialog).getByRole("button", { name: "일정 삭제" }));

    const confirm = await screen.findByRole("dialog", {
      name: "사내 규정 질의, 전사 지식 일정을 삭제합니다",
    });
    expect(confirm.textContent).toContain(
      "매주 월요일 03:00의 평가를 더는 시작하지 않습니다. 지난 평가 실행과 기준 실행은 그대로 남습니다.",
    );
    expect(server.calls).toEqual([]);
    await user.click(within(confirm).getByRole("button", { name: "일정 삭제" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(server.calls.map((call) => call.method)).toEqual(["DELETE"]);
    expect(await within(await section()).findByText("일정이 없습니다")).toBeTruthy();
  });

  test("켜진 일정이 있으면 보관의 문장에 일정의 표시에 쓰는 실행도 남긴다고 적는다", async () => {
    openPair({ schedule: aSchedule() });

    expect(
      await screen.findByText(
        "끝난 지 90일이 지난 평가 실행은 삭제합니다. 기준 실행과, 끝까지 돈 가장 최근 실행, 일정의 표시에 쓰는 실행은 남깁니다.",
      ),
    ).toBeTruthy();
  });
});

const DROPPED = finished("떨어진 것", 23, {
  rerank: false,
  started_by: { kind: "schedule", name: "0 4 * * *" },
});
const SKIPPED = aRun("건너뛴 것", {
  status: "not_started",
  started_at: null,
  settings: null,
  requested_at: atLocal(12, 19, 4, 0),
  not_started_reason: "queued",
  started_by: { kind: "schedule", name: "0 4 * * *" },
});
const DROP = aDropItem(
  { baseline_run_id: BASELINE.id },
  { set: "사내 규정 질의", knowledgeBase: "전사 지식" },
);

describe("떨어진 짝의 화면", () => {
  test("알림과 비교 링크, 떨어진 줄, 시작하지 않은 까닭을 보이고 메뉴에 세모가 붙는다", async () => {
    openPair({
      schedule: aSchedule({ schedule: "0 4 * * *", rerank: false }),
      runs: [{ ...DROPPED, id: DROP.run_id }, SKIPPED, BASELINE],
      attention: [DROP],
    });

    expect(await screen.findByText("적중률@5가 기준 실행보다 0.049 떨어졌습니다")).toBeTruthy();
    expect(screen.getByRole("link", { name: "기준과 비교" }).getAttribute("href")).toBe(
      `/evaluations/compare?left=${BASELINE.id}&right=${DROP.run_id}`,
    );
    const table = await screen.findByRole("table", { name: "지난 평가 실행" });
    expect(within(table).getByText("떨어짐")).toBeTruthy();
    expect(within(table).getByText("앞 평가가 대기 중이었습니다")).toBeTruthy();
    expect(screen.getByRole("link", { name: "검색 평가, 확인 필요" })).toBeTruthy();
  });

  test("다른 짝의 떨어짐은 이 짝에 서지 않는다", async () => {
    openPair({ attention: [aDropItem()] });

    await screen.findByRole("table", { name: "지난 평가 실행" });
    expect(screen.queryByRole("link", { name: "기준과 비교" })).toBeNull();
    expect(screen.queryByText("떨어짐")).toBeNull();
  });

  test("일정으로 돈 실행이 기준과 함께 든 질의가 없으면 기준을 새로 정하라고 한다", async () => {
    openPair({
      schedule: aSchedule(),
      runs: [
        finished("함께 없음", 23, {
          started_by: { kind: "schedule", name: "0 3 * * 1" },
          baseline_comparison: aComparison({ common_query_count: 0, stages: {} }),
        }),
        BASELINE,
      ],
    });

    expect(
      await within(await section()).findByText(
        "기준 실행과 함께 든 질의가 없어 떨어졌는지 알리지 못합니다. 기준을 새로 정하세요.",
      ),
    ).toBeTruthy();
  });
});

const INCOMPARABLE =
  "기준 실행과 함께 든 질의가 없어 떨어졌는지 알리지 못합니다. 기준을 새로 정하세요.";

function uncomparedRun(day: number): EvaluationRun {
  return finished(`함께 없는 ${String(day)}`, day, {
    started_by: { kind: "schedule", name: "0 3 * * 1" },
    baseline_comparison: aComparison({ common_query_count: 0, stages: {} }),
  });
}

describe("기준을 새로 정하라는 안내", () => {
  test("꺼진 일정에는 없다", async () => {
    openPair({
      schedule: aSchedule({ enabled: false, next_run_at: null }),
      runs: [uncomparedRun(23), BASELINE],
    });

    await screen.findByRole("table", { name: "지난 평가 실행" });
    expect(screen.queryByText(INCOMPARABLE)).toBeNull();
  });

  test("기준 실행보다 앞에 끝난 회차만 있으면 없다", async () => {
    const newer = finished("새 기준", 25, {
      is_baseline: true,
      baseline_comparison: null,
      started_by: { kind: "account", name: "ops-lead" },
    });
    openPair({ schedule: aSchedule(), baseline: newer, runs: [newer, uncomparedRun(23)] });

    await screen.findByRole("table", { name: "지난 평가 실행" });
    expect(screen.queryByText(INCOMPARABLE)).toBeNull();
  });
});

describe("확인 필요", () => {
  function openEvaluations(attention: readonly EvaluationAttention[]) {
    history.replaceState(null, "", "/evaluations");
    signedIn();
    serveEvaluations([SET]);
    serveEvaluationRuns({
      pairs: [aPair({ schedule: aSchedule({ schedule: "0 4 * * *" }) })],
    });
    const server = serveSchedules({ attention });
    renderPage(<EvaluationsPage />);
    return server;
  }

  test("항목마다 한 줄씩 보이고 메뉴의 검색 평가에 세모가 붙었다가, 없어지면 사라진다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const server = openEvaluations([aFailureItem(), aDropItem()]);

    const box = await screen.findByRole("region", { name: "확인 필요" });
    expect(within(box).getAllByRole("listitem")).toHaveLength(2);
    expect(box.textContent).toContain("영업 문의 질의의 평가가 실패했습니다");
    expect(box.textContent).toContain(
      "영업 문의 질의의 적중률@5가 기준 실행보다 0.049 떨어졌습니다",
    );
    expect(screen.getByRole("link", { name: "검색 평가, 확인 필요" })).toBeTruthy();
    expect(within(box).queryByRole("button")).toBeNull();

    server.changeAttention([]);
    await act(() => vi.advanceTimersByTimeAsync(SLOW_INTERVAL_MS));

    await waitFor(() => {
      expect(screen.queryByRole("region", { name: "확인 필요" })).toBeNull();
    });
    expect(screen.queryByRole("link", { name: "검색 평가, 확인 필요" })).toBeNull();
    expect(screen.getByRole("link", { name: "검색 평가" })).toBeTruthy();
  });

  test("실패한 짝의 줄은 최근 평가에 실패 배지와 그 회차의 때를 보이고 그 실행으로 간다", async () => {
    const failure = aFailureItem({}, { set: "사내 규정 질의", knowledgeBase: "전사 지식" });
    history.replaceState(null, "", "/evaluations");
    signedIn();
    serveEvaluations([SET]);
    serveEvaluationRuns({
      pairs: [
        aPair(
          { evaluation_set_id: SET_ID, knowledge_base_id: BASE_ID },
          { set: "사내 규정 질의", knowledgeBase: "전사 지식" },
        ),
      ],
    });
    serveSchedules({ attention: [failure] });
    renderPage(<EvaluationsPage />);

    const table = await screen.findByRole("table", { name: "세트와 지식베이스마다의 결과" });
    const link = await within(table).findByRole("link", { name: /12-23 04:00/u });
    expect(link.getAttribute("href")).toBe(`/evaluations/runs/${failure.run_id}`);
    expect(within(link).getByText("실패")).toBeTruthy();
  });

  test("지식베이스 이름 속의 소수는 고정폭으로 가르지 않는다", async () => {
    openEvaluations([aDropItem({}, { set: "사내 규정 질의", knowledgeBase: "매뉴얼 v1.5" })]);

    const box = await screen.findByRole("region", { name: "확인 필요" });
    expect(within(box).queryByText("1.5")).toBeNull();
    expect(within(box).getByText("0.854")).toBeTruthy();
  });

  test("첫 화면의 줄에 다음 일정을 적는다", async () => {
    openEvaluations([]);

    const table = await screen.findByRole("table", { name: "세트와 지식베이스마다의 결과" });
    expect(within(table).getByRole("columnheader", { name: "다음 일정" })).toBeTruthy();
    expect(table.textContent).toContain("12-28 03:00매일");
  });

  test("목록을 보이지 않는 화면은 메뉴의 세모를 위해 한 번만 읽는다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    signedIn();
    serveEvaluations([SET]);
    const server = serveSchedules({ attention: [aDropItem()] });
    history.replaceState(null, "", `/evaluations/sets/${SET.detail.id}`);
    renderPage(<EvaluationSetPage id={SET.detail.id} />);

    expect(await screen.findByRole("link", { name: "검색 평가, 확인 필요" })).toBeTruthy();
    await act(() => vi.advanceTimersByTimeAsync(SLOW_INTERVAL_MS * 3));

    expect(server.attentionReads()).toBe(1);
  });

  test("대시보드는 다른 항목을 그대로 두고 항목마다 한 줄을 더하며, 메뉴의 세모는 그 응답을 따른다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    signedIn();
    const dashboard = aDashboard({ evaluation_attention: [aDropItem()] });
    serveDashboard({
      dashboard,
      knowledgeBases: [
        aKnowledgeBase({ reindex_needed: true, reindex_reasons: ["tokenizer_changed"] }),
      ],
    });
    // 목록 경로는 비어 있다. 대시보드의 세모는 상자와 같은 응답에서 온다.
    const server = serveSchedules();
    renderPage(<DashboardPage />);

    const box = await screen.findByRole("region", { name: "확인 필요" });
    await waitFor(() => {
      expect(within(box).getAllByRole("listitem")).toHaveLength(2);
    });
    expect(box.textContent).toContain("2건");
    expect(box.textContent).toContain("적중률@5가 0.854에서 0.805로 내려갔습니다.");
    expect(box.textContent).not.toContain("이 일정이 정한 폭");
    expect(within(box).getByRole("button", { name: "재색인 시작" })).toBeTruthy();

    expect(screen.getByRole("link", { name: "검색 평가, 확인 필요" })).toBeTruthy();
    network.use(http.get(api("/admin/dashboard"), () => HttpResponse.json(aDashboard())));
    await act(() => vi.advanceTimersByTimeAsync(SLOW_INTERVAL_MS));

    await waitFor(() => {
      expect(screen.queryByRole("link", { name: "검색 평가, 확인 필요" })).toBeNull();
    });
    expect(server.attentionReads()).toBe(0);
  });
});
