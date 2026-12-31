// 두 실행 비교 화면(`/evaluations/compare`, eval-screen 티켓 16, 그려 둔 보드 compare). 달라진 조건, 견준 질의의 문장,
// 지표와 문체·꼬리표의 표, 순위가 바뀐 질의, 고르는 칸과 좌우 바꾸기, 주소를 본다. HTTP 만 MSW 가 받는다.

import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, test, vi } from "vitest";
import type { Comparison, EvaluationRun } from "../../api/evaluations/runs";
import { SLOW_INTERVAL_MS } from "../../hooks/usePolledRead";
import { serveEvaluationRuns } from "../../testing/evaluationRunServer";
import { aComparisonResult, aFinishedRun, aRun, atLocal } from "../../testing/evaluationRuns";
import { anEvaluationId } from "../../testing/ids";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn } from "../../testing/session";
import { EvaluationComparePage } from "./EvaluationComparePage";

function finished(
  name: string,
  day: number,
  overrides: Partial<EvaluationRun> = {},
): EvaluationRun {
  return aFinishedRun({
    id: anEvaluationId("run", name),
    requested_at: atLocal(12, day, 3, 0),
    started_at: atLocal(12, day, 3, 0),
    ...overrides,
  });
}

const BASELINE = finished("기준", 2, { is_baseline: true });
const MIDDLE = finished("중간", 14);
const LATEST = finished("최근", 21);
/** 같은 세트를 다른 지식베이스에 돌린 실행. */
const ELSEWHERE = aFinishedRun({
  id: anEvaluationId("run", "영업"),
  knowledge_base_id: aRun("x", {}, { knowledgeBase: "영업 지원" }).knowledge_base_id,
  knowledge_base_name: "영업 지원",
  requested_at: atLocal(12, 20, 3, 0),
  started_at: atLocal(12, 20, 3, 0),
});

interface Scene {
  readonly comparison?: Comparison;
  readonly left?: string | null;
  readonly right?: string | null;
  readonly query?: string;
}

function open({
  comparison = aComparisonResult(),
  left = BASELINE.id,
  right = LATEST.id,
  query = "",
}: Scene = {}) {
  signedIn();
  const params = new URLSearchParams(query);
  if (left !== null) {
    params.set("left", left);
  }
  if (right !== null) {
    params.set("right", right);
  }
  history.replaceState(null, "", `/evaluations/compare?${params.toString()}`);
  const server = serveEvaluationRuns({
    runs: [BASELINE, MIDDLE, LATEST, ELSEWHERE],
    comparison,
  });
  renderPage(<EvaluationComparePage />);
  return server;
}

async function conditions() {
  return screen.findByRole("region", { name: "달라진 조건" });
}

beforeEach(() => {
  history.replaceState(null, "", "/");
});

describe("조건과 견준 질의", () => {
  test("견준 수와 뺀 수를 적고 다른 조건만 줄로, 같은 조건은 이름만 적는다", async () => {
    open();

    const section = await conditions();
    expect(
      screen.getByText(
        "둘에 함께 든 질의 302건으로 견줍니다. 오른쪽에만 든 질의 4건과 왼쪽에만 든 질의 1건은 뺐습니다. 어느 한쪽에서 평가할 수 없는 질의 2건도 뺐습니다.",
      ),
    ).toBeTruthy();
    const rows = within(section)
      .getAllByRole("row")
      .slice(1)
      .map((row) => row.textContent);
    expect(rows).toEqual([
      "청킹의 겹침32토큰64토큰",
      "색인 버전23",
      `평가 세트사내 규정 질의, 질의 310건, 12-09 17:32에 수정사내 규정 질의, 질의 310건, 12-09 17:32에 수정`,
    ]);
    expect(section.textContent).toContain("지식베이스, 임베딩 모델, 리랭커, 최소 점수는 같습니다.");
  });

  test("다른 조건이 없으면 없다고 적는다", async () => {
    open({ comparison: aComparisonResult({ differences: [] }) });

    const section = await conditions();
    expect(section.textContent).toContain("달라진 조건이 없습니다.");
    expect(within(section).queryByRole("table")).toBeNull();
  });
});

describe("지표", () => {
  test("지표 표에 정답 문서 비율@10을 두고 문체와 꼬리표마다 적중률@5를 견준다", async () => {
    open();

    const table = await screen.findByRole("table", { name: "지표" });
    const names = within(table)
      .getAllByRole("rowheader")
      .map((cell) => cell.textContent);
    expect(names).toEqual([
      "적중률@1",
      "적중률@5",
      "적중률@10",
      "MRR",
      "재현율@10",
      "nDCG@10",
      "정답 문서 비율@10",
    ]);
    const headers = within(table)
      .getAllByRole("columnheader")
      .map((cell) => cell.textContent);
    expect(headers).toEqual(["지표", "12-02 03:00 기준", "12-21 03:00", "차이"]);
    const hit = within(table).getByRole("row", { name: /적중률@5/u });
    expect(hit.textContent).toContain("0.901");
    expect(hit.textContent).toContain("0.914");
    expect(hit.textContent).toContain("+0.013");

    const groups = screen.getByRole("table", { name: "문체와 꼬리표마다 적중률@5" });
    expect(
      within(groups)
        .getAllByRole("rowheader")
        .map((cell) => cell.textContent),
    ).toEqual(["문장형", "키워드형", "계약", "출장비"]);
    expect(within(groups).getByRole("row", { name: /출장비/u }).textContent).toContain("−0.037");
  });

  test("왼쪽이 기준 실행이 아니면 화살표가 견준 상대를 왼쪽이라고 읽는다", async () => {
    open({ left: MIDDLE.id });

    const table = await screen.findByRole("table", { name: "지표" });
    expect(within(table).getByRole("row", { name: /적중률@5/u }).textContent).toContain(
      "왼쪽보다 오름 +0.013",
    );
  });

  test("지식베이스가 다르면 열 이름에 지식베이스를 함께 적는다", async () => {
    open({ right: ELSEWHERE.id });

    const table = await screen.findByRole("table", { name: "지표" });
    expect(
      within(table)
        .getAllByRole("columnheader")
        .map((cell) => cell.textContent),
    ).toEqual(["지표", "12-02 03:00, 전사 지식 기준", "12-20 03:00, 영업 지원", "차이"]);
  });

  test("함께 든 질의가 없으면 지표 표 없이 적는다", async () => {
    open({
      comparison: aComparisonResult({
        metrics: null,
        styles: {},
        tags: {},
        query_counts: { common: 0, left_only: 310, right_only: 310, unevaluable: 0 },
      }),
    });

    await conditions();
    expect(screen.getByText(/둘에 함께 든 질의가 없습니다\./u)).toBeTruthy();
    expect(screen.queryByRole("table", { name: "지표" })).toBeNull();
  });
});

describe("순위가 바뀐 질의", () => {
  test("다섯 갈래의 수를 보이고 줄은 오른쪽 실행의 질의 화면으로 간다", async () => {
    open();

    const tabs = await screen.findByRole("tablist", { name: "순위가 바뀐 질의" });
    expect(
      within(tabs)
        .getAllByRole("tab")
        .map((tab) => tab.textContent),
    ).toEqual(["새로 놓침 6", "새로 찾음 8", "내려감 23", "올라감 33", "그대로 232"]);
    const link = screen.getByRole("link", {
      name: "해외 출장 숙박비 상한은 직급마다 얼마인가요?",
    });
    expect(link.getAttribute("href")).toBe(
      `/evaluations/runs/${LATEST.id}/queries/${anEvaluationId("query", "오른쪽 해외 출장 숙박비 상한은 직급마다 얼마인가요?")}`,
    );
    const row = link.closest("tr");
    expect(row?.textContent).toContain("문장형, 출장비, 표");
    expect(row?.textContent).toContain("4위");
    expect(row?.textContent).toContain("10위 밖");
    expect(screen.getByText("전체 6건 가운데 처음 2건을 보입니다.")).toBeTruthy();
  });

  test("갈래를 고르면 그 줄만 보이고 주소에 싣는다", async () => {
    open();
    const user = userEvent.setup();

    await user.click(await screen.findByRole("tab", { name: "내려감 23" }));

    const row = screen.getByRole("link", { name: "연차 이월" }).closest("tr");
    expect(row?.textContent).toContain("5위 내림");
    expect(new URL(location.href).searchParams.get("changes")).toBe("moved_down");
    await user.click(screen.getByRole("tab", { name: "그대로 232" }));
    expect(screen.getByText("해당하는 질의가 없습니다.")).toBeTruthy();
  });
});

describe("고르는 칸", () => {
  test("같은 평가 세트의 끝난 실행을 지식베이스를 가리지 않고 보이고, 고르면 다시 견주어 주소에 싣는다", async () => {
    const server = open();
    const user = userEvent.setup();

    const left = await screen.findByRole("combobox", { name: "왼쪽" });
    await waitFor(() => {
      expect(within(left).getAllByRole("option")).toHaveLength(4);
    });
    expect(
      within(left)
        .getAllByRole("option")
        .map((option) => option.textContent),
    ).toEqual([
      "12-21 03:00, 전사 지식",
      "12-20 03:00, 영업 지원",
      "12-14 03:00, 전사 지식",
      "12-02 03:00, 전사 지식 (기준 실행)",
    ]);

    await user.selectOptions(left, MIDDLE.id);

    await waitFor(() => {
      expect(server.comparisonReads().at(-1)).toBe(
        `left_run_id=${MIDDLE.id}&right_run_id=${LATEST.id}`,
      );
    });
    expect(new URL(location.href).searchParams.get("left")).toBe(MIDDLE.id);
  });

  test("고를 실행의 목록을 읽지 못하면 비교를 둔 채 알린다", async () => {
    open();
    network.use(
      http.get(api("/admin/evaluation-runs"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );

    await conditions();
    expect(await screen.findByText("값을 새로 읽지 못했습니다")).toBeTruthy();
  });

  test("고를 실행의 목록은 한 번 읽은 뒤에는 다시 읽지 않는다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let listReads = 0;
    open();
    network.use(
      http.get(api("/admin/evaluation-runs"), () => {
        listReads += 1;
        return undefined;
      }),
    );
    await conditions();
    await waitFor(() => {
      expect(within(screen.getByLabelText("왼쪽")).getAllByRole("option")).toHaveLength(4);
    });

    await act(() => vi.advanceTimersByTimeAsync(SLOW_INTERVAL_MS * 3));

    expect(listReads).toBe(1);
  });

  test("세트가 바뀐 뒤 그 세트의 목록을 읽지 못하면 다시 읽는다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const user = userEvent.setup();
    const otherSet = anEvaluationId("set", "다른 세트");
    const other = finished("다른 세트의 실행", 15, { evaluation_set_id: otherSet });
    let failed = 0;
    signedIn();
    history.replaceState(null, "", `/evaluations/compare?left=${other.id}&right=${LATEST.id}`);
    serveEvaluationRuns({ runs: [BASELINE, LATEST, other], comparison: aComparisonResult() });
    network.use(
      http.get(api("/admin/evaluation-runs"), ({ request }) => {
        if (new URL(request.url).searchParams.get("evaluation_set_id") !== otherSet) {
          return undefined;
        }
        failed += 1;
        return HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 });
      }),
    );
    renderPage(<EvaluationComparePage />);
    await conditions();
    await waitFor(() => {
      expect(within(screen.getByLabelText("왼쪽")).getAllByRole("option").length).toBeGreaterThan(
        1,
      );
    });

    await user.click(screen.getByRole("button", { name: "좌우 바꾸기" }));
    await waitFor(() => {
      expect(failed).toBe(1);
    });
    await act(() => vi.advanceTimersByTimeAsync(SLOW_INTERVAL_MS));

    await waitFor(() => {
      expect(failed).toBeGreaterThan(1);
    });
  });

  test("단계를 바꿔 읽는 동안에는 지표와 고른 단계를 그대로 둔다", async () => {
    const user = userEvent.setup();
    open();
    await conditions();
    let release = (): void => undefined;
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    network.use(
      http.get(api("/admin/evaluation-comparisons"), async () => {
        await held;
        return undefined;
      }),
    );

    await user.selectOptions(screen.getByRole("combobox", { name: "단계" }), "vector");

    expect(screen.getByRole("table", { name: "지표" })).toBeTruthy();
    expect(screen.getByRole("combobox", { name: "단계" })).toHaveProperty("value", "vector");
    release();
  });

  test("주소의 식별자가 대문자여도 고른 실행이 선택지에 한 번씩만 있다", async () => {
    open({ left: BASELINE.id.toUpperCase(), right: LATEST.id.toUpperCase() });

    await conditions();
    await waitFor(() => {
      expect(within(screen.getByLabelText("왼쪽")).getAllByRole("option")).toHaveLength(4);
    });
    expect(screen.getByLabelText("왼쪽")).toHaveProperty("value", BASELINE.id);
  });

  test("좌우 바꾸기는 둘을 맞바꾼다", async () => {
    const server = open();
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "좌우 바꾸기" }));

    await waitFor(() => {
      expect(server.comparisonReads().at(-1)).toBe(
        `left_run_id=${LATEST.id}&right_run_id=${BASELINE.id}`,
      );
    });
    const url = new URL(location.href);
    expect([url.searchParams.get("left"), url.searchParams.get("right")]).toEqual([
      LATEST.id,
      BASELINE.id,
    ]);
  });

  test("단계를 고르면 주소에 싣고 그 단계로 묻는다", async () => {
    const server = open();
    const user = userEvent.setup();

    await user.selectOptions(await screen.findByRole("combobox", { name: "단계" }), "fused");

    await waitFor(() => {
      expect(server.comparisonReads().at(-1)).toContain("stage=fused");
    });
    expect(new URL(location.href).searchParams.get("stage")).toBe("fused");
  });

  test("주소의 단계로 읽는다", async () => {
    const server = open({ query: "stage=vector" });

    await conditions();
    expect(server.comparisonReads()[0]).toContain("stage=vector");
  });

  test("두 실행이 모두 잰 단계가 아니면 처음 단계로 돌아간다", async () => {
    const server = open({ query: "stage=min_score" });
    network.use(
      http.get(api("/admin/evaluation-comparisons"), ({ request }) =>
        new URL(request.url).searchParams.has("stage")
          ? HttpResponse.json(problem("validation_error", "입력", 422), { status: 422 })
          : HttpResponse.json(aComparisonResult()),
      ),
    );

    await conditions();
    expect(new URL(location.href).searchParams.has("stage")).toBe(false);
    expect(server.calls).toHaveLength(0);
  });
});

describe("견줄 수 없는 주소", () => {
  test.each([
    ["실행이 하나뿐", { right: null }],
    ["식별자 모양이 아니", { left: "abc" }],
  ])("%s면 고를 곳을 알린다", async (_name, scene) => {
    open(scene);

    expect(await screen.findByRole("heading", { name: "비교할 두 평가를 고르세요" })).toBeTruthy();
  });

  test("삭제된 실행이면 찾을 수 없다고 적는다", async () => {
    open({ left: anEvaluationId("run", "삭제된 것") });

    expect(
      await screen.findByRole("heading", { name: "평가 실행을 찾을 수 없습니다" }),
    ).toBeTruthy();
  });

  test("끝나지 않은 평가면 견줄 수 없다고 적는다", async () => {
    open();
    network.use(
      http.get(api("/admin/evaluation-comparisons"), () =>
        HttpResponse.json(problem("evaluation_not_completed", "끝나지 않았습니다", 409), {
          status: 409,
        }),
      ),
    );

    expect(
      await screen.findByRole("heading", { name: "끝까지 돈 평가만 견줄 수 있습니다" }),
    ).toBeTruthy();
  });
});
