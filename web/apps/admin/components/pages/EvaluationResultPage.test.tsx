// 끝난 평가의 결과 화면(eval-screen 티켓 14, 그려 둔 보드 run, run-miss, run-noeval, run-all, run-settings). 요약의 숫자와 표, 주소에
// 실리는 탭과 거르기, 놓친 질의와 평가할 수 없는 질의, 그때의 설정, 기준 실행으로 정하기를 본다. 화면을 jsdom 에 그리고 HTTP
// 만 MSW 가 받는다.

import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, test } from "vitest";
import type { EvaluationRun, RunQuery } from "../../api/evaluations/runs";
import { serveEvaluationRuns, type RunScene } from "../../testing/evaluationRunServer";
import {
  aComparison,
  aDelta,
  aFinishedRun,
  aPairDetail,
  aRun,
  aRunQuery,
  atLocal,
} from "../../testing/evaluationRuns";
import { serveEvaluations } from "../../testing/evaluationServer";
import { aSetDetail, coverageOf } from "../../testing/evaluations";
import { anEvaluationId } from "../../testing/ids";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn, visited } from "../../testing/session";
import { EvaluationRunPage } from "./EvaluationRunPage";

const SET = {
  detail: aSetDetail("사내 규정 질의", {
    query_count: 310,
    document_count: 41,
    knowledge_bases: [coverageOf("전사 지식", 39)],
  }),
};

const QUERIES: readonly RunQuery[] = [
  aRunQuery("연차는 입사 첫해에 며칠 생기나요?", { tags: ["휴가"] }),
  aRunQuery("해외 출장 숙박비 상한", {
    outcome: "missed",
    miss_cause: "lost_in_rerank",
    tags: ["출장비", "표"],
    first_ranks: { vector: 3, keyword: null, fused: 8, rerank: null },
  }),
  aRunQuery("하도급 대금 지급 기한", {
    style: "keyword",
    outcome: "missed",
    miss_cause: "not_in_candidates",
    tags: ["계약"],
    first_ranks: { vector: null, keyword: null, fused: null, rerank: null },
  }),
  aRunQuery("재택근무 장비 지원 금액", {
    outcome: "unevaluable",
    first_ranks: {},
    evidence: [
      {
        kind: "passage",
        source: "nas-policies",
        key: "policies/복리후생 안내.docx",
        passage: "장비를 지원한다",
        page: null,
        document_id: anEvaluationId("document", "복리후생"),
        problem: "passage_not_in_document",
      },
      {
        kind: "document",
        source: "nas-sales",
        key: "sales/등록 안내.pdf",
        passage: null,
        page: null,
        document_id: null,
        problem: "document_not_in_knowledge_base",
      },
    ],
  }),
];

function open(run: EvaluationRun, scene: RunScene = {}, address = "") {
  history.replaceState(null, "", `/evaluations/runs/${run.id}${address}`);
  signedIn();
  serveEvaluations([SET]);
  const server = serveEvaluationRuns({ runs: [run], queries: QUERIES, ...scene });
  renderPage(<EvaluationRunPage id={run.id} />);
  return server;
}

const tab = (name: RegExp) => screen.findByRole("tab", { name });
const params = (): URLSearchParams => new URL(location.href).searchParams;
const text = (): string => document.body.textContent;

beforeEach(() => {
  history.replaceState(null, "", "/");
});

describe("요약", () => {
  test("머리에 언제 누가 시작해 얼마나 걸렸고 몇 건으로 계산했는지 적는다", async () => {
    open(aFinishedRun());

    await screen.findByRole("heading", { level: 1, name: "사내 규정 질의" });
    expect(text()).toContain(
      "전사 지식 지식베이스에서 12-21 03:00에 일정(매주 월요일 03:00)에 따라 시작해 41분 걸렸습니다. 질의 310건 가운데 306건으로 계산했습니다.",
    );
    expect(screen.queryByText("평가가 끝났습니다")).toBeNull();
  });

  test("마지막 단계의 큰 숫자 다섯과 기준과 견준 오르내림, 견준 질의의 수를 보인다", async () => {
    open(aFinishedRun());

    const numbers = await screen.findByRole("region", { name: "요약 숫자" });
    expect(numbers.textContent).toContain("0.915");
    expect(numbers.textContent).toContain("+0.013");
    expect(numbers.textContent).toContain("0.792");
    expect(numbers.textContent).toContain("0.826");
    expect(numbers.textContent).toContain("질의 306건 가운데 280건");
    expect(numbers.textContent).toContain("17건");
    expect(numbers.textContent).toContain("4건");
    expect(text()).toContain(
      "화살표는 기준 실행(12-02 14:10)과 함께 든 질의 302건으로 견준 차이입니다.",
    );
  });

  test("단계 표의 마지막 열은 정답 문서 비율@10이고 지표의 뜻에 그 줄이 있다", async () => {
    open(aFinishedRun());

    const table = await screen.findByRole("table", { name: "단계마다의 지표" });
    const heads = within(table)
      .getAllByRole("columnheader")
      .map((cell) => cell.textContent);
    expect(heads.slice(-2)).toEqual(["nDCG@10", "정답 문서 비율@10"]);
    const rows = within(table).getAllByRole("rowheader");
    expect(rows.map((cell) => cell.textContent.trim())).toEqual([
      "벡터 검색",
      "키워드 검색",
      "합친 뒤",
      "리랭크 뒤 마지막 단계",
    ]);
    expect(within(table).getAllByRole("row")[1]?.textContent).toContain("0.412");
    expect(text()).toContain(
      "정답 문서 비율@10위쪽 10개 가운데 기대 근거의 문서에서 나온 조각의 비율입니다.",
    );
  });

  test("좁은 폭의 나머지 지표는 눌러서 편다", async () => {
    open(aFinishedRun());
    const table = await screen.findByRole("table", { name: "단계마다의 지표" });
    const button = within(table).getByRole("button", { name: "리랭크 뒤의 나머지 지표" });
    expect(button.getAttribute("aria-expanded")).toBe("false");

    await userEvent
      .setup()
      .click(within(table).getByRole("button", { name: "리랭크 뒤의 나머지 지표" }));

    expect(button.getAttribute("aria-expanded")).toBe("true");
  });

  test("문체마다와 꼬리표마다의 표는 마지막 단계의 값이고 꼬리표 없음 줄이 있다", async () => {
    open(aFinishedRun());

    const styles = await screen.findByRole("table", { name: "문체마다의 지표" });
    expect(within(styles).getByRole("row", { name: /문장형/u }).textContent).toContain("0.929");
    const tags = screen.getByRole("table", { name: "꼬리표마다의 지표" });
    const names = within(tags)
      .getAllByRole("rowheader")
      .map((cell) => cell.textContent);
    expect(names).toEqual(["계약", "휴가", "꼬리표 없음"]);
    expect(within(tags).getByRole("row", { name: /꼬리표 없음/u }).textContent).toContain("118");
    expect(within(tags).getByRole("row", { name: /휴가/u }).textContent).toContain("없음");
  });

  test("문서만 적은 기대 근거가 섞였으면 알리고 그 질의로 가는 링크를 둔다", async () => {
    open(aFinishedRun({ has_document_only_evidence: true, document_only_evidence_count: 21 }));

    await screen.findByText("문서만 적은 기대 근거가 섞여 있습니다");
    expect(text()).toContain("기대 근거 가운데 21건은 문서만 적혀 있습니다.");
    expect(screen.getByRole("link", { name: "문서만 적은 질의 보기" }).getAttribute("href")).toBe(
      `/evaluations/sets/${anEvaluationId("set", "사내 규정 질의")}?kind=document`,
    );
  });

  test("섞이지 않았으면 알리지 않는다", async () => {
    open(aFinishedRun());

    await screen.findByRole("region", { name: "요약 숫자" });
    expect(screen.queryByText("문서만 적은 기대 근거가 섞여 있습니다")).toBeNull();
  });

  test("기준 실행과 함께 든 질의가 없으면 오르내림이 없다", async () => {
    open(aFinishedRun({ baseline_comparison: aComparison({ common_query_count: 0, stages: {} }) }));

    await screen.findByText("기준 실행과 함께 든 질의가 없습니다. 기준을 새로 정하세요.");
    expect(screen.getByRole("region", { name: "요약 숫자" }).textContent).not.toContain("+0.");
  });

  test("놓침의 수를 누르면 그 문체의 놓친 질의를 연다", async () => {
    const server = open(aFinishedRun());
    const user = userEvent.setup();

    await user.click(
      await screen.findByRole("button", { name: /문장형의 놓친 질의\s*8\s*건 보기/u }),
    );

    expect((await tab(/놓친 질의/u)).getAttribute("aria-selected")).toBe("true");
    expect([params().get("tab"), params().get("style")]).toEqual(["miss", "sentence"]);
    await waitFor(() => {
      expect(server.queryReads().at(-1)).toContain("style=sentence");
    });
    expect(server.queryReads().at(-1)).toContain("outcome=missed");
  });
});

describe("놓친 질의", () => {
  test("탭을 바꾸면 주소에 실리고, 떨어진 곳마다의 수와 설명, 순위를 보인다", async () => {
    open(aFinishedRun());
    const user = userEvent.setup();

    await user.click(await tab(/놓친 질의 17/u));

    expect(params().get("tab")).toBe("miss");
    const causes = screen.getByRole("list", { name: "떨어진 곳" });
    const lines = within(causes)
      .getAllByRole("listitem")
      .map((line) => line.textContent);
    expect(lines).toEqual([
      "맞는 조각이 없음3건기대 근거가 어느 조각에도 온전히 들지 않았습니다",
      "후보에 들지 못함5건벡터 후보에도 키워드 후보에도 없었습니다",
      "합칠 때 밀림2건합친 순위가 낮아 리랭커에 들지 못했습니다",
      "리랭크에서 밀림7건리랭커까지 갔지만 위쪽 10개 안에 들지 못했습니다",
    ]);
    const table = await screen.findByRole("table", { name: "놓친 질의" });
    const row = within(table).getByRole("row", { name: /해외 출장 숙박비 상한/u });
    expect(row.textContent).toContain("문장형, 출장비, 표");
    expect(
      within(row)
        .getAllByRole("cell")
        .slice(1)
        .map((cell) => cell.textContent),
    ).toEqual(["3위", "10위 밖", "8위", "10위 밖", "리랭크에서 밀림"]);
  });

  test("질의를 누르면 거르기를 주소에 싣고 그 질의의 화면으로 간다", async () => {
    const run = aFinishedRun();
    open(run, {}, "?tab=miss&miss_cause=lost_in_rerank");

    const table = await screen.findByRole("table", { name: "놓친 질의" });
    const link = within(table).getByRole("link", { name: "해외 출장 숙박비 상한" });
    const found = QUERIES.find((query) => query.query === "해외 출장 숙박비 상한");
    expect(link.getAttribute("href")).toBe(
      `/evaluations/runs/${run.id}/queries/${found?.id ?? ""}?tab=miss&miss_cause=lost_in_rerank`,
    );
  });

  test("리랭크를 재지 않은 실행은 떨어진 곳이 셋이고 합칠 때 밀림의 설명이 다르다", async () => {
    const run = aFinishedRun({ rerank: false, missed_by_cause: { lost_in_fusion: 2 } });
    open(run, {}, "?tab=miss");

    const causes = await screen.findByRole("list", { name: "떨어진 곳" });
    expect(within(causes).getAllByRole("listitem")).toHaveLength(3);
    expect(causes.textContent).toContain("합친 순위가 10위 밖이었습니다");
    const table = await screen.findByRole("table", { name: "놓친 질의" });
    expect(
      within(table)
        .getAllByRole("columnheader")
        .map((cell) => cell.textContent),
    ).toEqual(["질의", "벡터", "키워드", "합친 뒤", "떨어진 곳"]);
  });

  test("주소의 거르기로 열고, 거르기를 바꾸면 주소와 요청이 따른다", async () => {
    const server = open(aFinishedRun(), {}, "?tab=miss&miss_cause=not_in_candidates");

    const table = await screen.findByRole("table", { name: "놓친 질의" });
    expect(within(table).getAllByRole("row")).toHaveLength(2);
    expect(screen.getByRole("combobox", { name: "떨어진 곳" })).toHaveProperty(
      "value",
      "not_in_candidates",
    );
    const user = userEvent.setup();
    await user.selectOptions(screen.getByRole("combobox", { name: "떨어진 곳" }), "");
    await user.selectOptions(screen.getByRole("combobox", { name: "꼬리표" }), "계약");

    expect([params().get("miss_cause"), params().get("tag")]).toEqual([null, "계약"]);
    await waitFor(() => {
      expect(new URLSearchParams(server.queryReads().at(-1)).get("tag")).toBe("계약");
    });
  });
});

describe("평가할 수 없음과 모든 질의", () => {
  test("맞지 않는 기대 근거마다 문서와 까닭을 보인다", async () => {
    open(aFinishedRun(), {}, "?tab=unevaluable");

    const table = await screen.findByRole("table", { name: "평가할 수 없는 질의" });
    expect(within(table).getAllByRole("row")).toHaveLength(3);
    expect(table.textContent).toContain("글귀가 문서에 없습니다");
    expect(table.textContent).toContain("전사 지식에 없는 문서입니다");
    const link = within(table).getByRole("link", { name: "policies/복리후생 안내.docx" });
    expect(link.getAttribute("href")).toBe(`/documents/${anEvaluationId("document", "복리후생")}`);
    expect(within(table).queryByRole("link", { name: "sales/등록 안내.pdf" })).toBeNull();
    expect(screen.getByRole("link", { name: "평가 세트에서 수정하기" })).toBeTruthy();
  });

  test("모든 질의는 결과와 순위를 보이고 결과로 거른다", async () => {
    const server = open(aFinishedRun(), {}, "?tab=all");

    const table = await screen.findByRole("table", { name: "모든 질의" });
    expect(within(table).getAllByRole("row")).toHaveLength(5);
    const row = within(table).getByRole("row", { name: /재택근무/u });
    expect(row.textContent).toContain("평가할 수 없음");
    expect(row.textContent).toContain("없음");

    await userEvent.setup().selectOptions(screen.getByRole("combobox", { name: "결과" }), "found");

    expect(params().get("outcome")).toBe("found");
    await waitFor(() => {
      expect(server.queryReads().at(-1)).toContain("outcome=found");
    });
  });

  test("질의가 50건을 넘으면 50건 더 보기로 잇는다", async () => {
    const many = Array.from({ length: 51 }, (_, index) => aRunQuery(`질의 ${String(index)}`));
    open(aFinishedRun(), { queries: many }, "?tab=all");

    const table = await screen.findByRole("table", { name: "모든 질의" });
    expect(within(table).getAllByRole("row")).toHaveLength(51);
    await userEvent.setup().click(screen.getByRole("button", { name: "50건 더 보기" }));

    await waitFor(() => {
      expect(within(table).getAllByRole("row")).toHaveLength(52);
    });
    expect(screen.queryByRole("button", { name: "50건 더 보기" })).toBeNull();
  });
});

describe("그때의 설정", () => {
  test.each([
    [0.3, "0.30"],
    [0.004, "0.004"],
    [0.125, "0.125"],
  ])("최소 점수 %s 는 저장된 정밀도를 잃지 않고 %s 로 보인다", async (stored, shown) => {
    const settings = aFinishedRun({ min_score_stage: true }).settings;
    if (settings === null) {
      throw new Error("끝난 실행에는 설정이 있다");
    }
    open(aFinishedRun({ settings: { ...settings, min_score: stored } }), {}, "?tab=settings");

    const base = await screen.findByLabelText("지식베이스");
    expect(base.textContent).toContain(`최소 점수${shown}후보 수`);
  });

  test("지식베이스 설정과 후보 수, 세트의 상태를 보인다", async () => {
    open(aFinishedRun({ evaluation_set_changed: false }), {}, "?tab=settings");

    const base = await screen.findByLabelText("지식베이스");
    expect(base.textContent).toContain("청킹구조 우선, 최대 512토큰, 겹침 64토큰");
    expect(base.textContent).toContain("후보 수50");
    expect(base.textContent).toContain("최소 점수없음");
    const set = screen.getByLabelText("평가 세트와 시작");
    expect(set.textContent).toContain("세트의 상태이 평가 뒤로 수정되지 않았습니다");
    expect(set.textContent).toContain("시작한 것일정, 매주 월요일 03:00");
    expect(set.textContent).toContain("돈 시간12-21 03:00부터 03:41까지");
    expect(set.textContent).toContain("잰 곳까지리랭크 뒤");
  });

  test("지금 세트의 지문이 다르면 수정됐다고 적는다", async () => {
    open(aFinishedRun({ evaluation_set_changed: true }), {}, "?tab=settings");

    const set = await screen.findByLabelText("평가 세트와 시작");
    expect(set.textContent).toContain("이 평가 뒤에 질의나 기대 근거가 수정됐습니다");
  });
});

describe("기준 실행으로 정하기", () => {
  const puts = (server: { readonly calls: readonly { readonly method: string }[] }) =>
    server.calls.filter((call) => call.method === "PUT");

  test("기준이 없는 짝은 되묻지 않고 정하고, 오르내림이 사라진다", async () => {
    const server = open(aFinishedRun());
    const user = userEvent.setup();

    await screen.findByRole("region", { name: "요약 숫자" });
    expect(screen.getByRole("region", { name: "요약 숫자" }).textContent).toContain("+0.013");
    await user.click(screen.getByRole("button", { name: "기준 실행으로 정하기" }));

    await screen.findByText("이 평가가 기준 실행입니다. 뒤의 평가를 이 값과 견줍니다.");
    expect(puts(server)).toHaveLength(1);
    expect(screen.getByRole("region", { name: "요약 숫자" }).textContent).not.toContain("+0.013");
    expect(screen.queryByRole("button", { name: "기준 실행으로 정하기" })).toBeNull();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  test("기준이 이미 있으면 언제 것을 언제 것으로 바꾸는지 되묻는다", async () => {
    const baseline = aRun("기준", {
      status: "completed",
      is_baseline: true,
      started_at: atLocal(12, 2, 14, 10),
    });
    const server = open(aFinishedRun(), {
      pairDetails: [aPairDetail({ baseline })],
    });
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "기준 실행으로 정하기" }));
    const dialog = await screen.findByRole("dialog", { name: "기준 실행 바꾸기" });
    expect(dialog.textContent).toContain(
      "기준 실행을 12-02 14:10에서 12-21 03:00으로 바꿉니다. 오르내림과 떨어짐을 새 기준과 견줍니다.",
    );
    expect(puts(server)).toHaveLength(0);
    await user.click(within(dialog).getByRole("button", { name: "닫기" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(puts(server)).toHaveLength(0);

    await user.click(screen.getByRole("button", { name: "기준 실행으로 정하기" }));
    await user.click(
      within(await screen.findByRole("dialog")).getByRole("button", { name: "기준 바꾸기" }),
    );

    await screen.findByText("이 평가가 기준 실행입니다. 뒤의 평가를 이 값과 견줍니다.");
    expect(puts(server)).toHaveLength(1);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  test("정하지 못하면 까닭을 알린다", async () => {
    open(aFinishedRun());
    network.use(
      http.put(api("/admin/evaluation-runs/:run_id/baseline"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );

    await userEvent
      .setup()
      .click(await screen.findByRole("button", { name: "기준 실행으로 정하기" }));

    expect(await screen.findByText("기준 실행을 정하지 못했습니다")).toBeTruthy();
  });
});

describe("머리의 메뉴", () => {
  test("끝난 평가는 기준으로 정하기와 같은 조건으로 다시 시작이 있다", async () => {
    open(aFinishedRun());
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "이 실행의 동작" }));
    expect(screen.getAllByRole("menuitem").map((item) => item.textContent)).toEqual([
      "기준 실행으로 정하기",
      "같은 조건으로 다시 시작",
      "평가 실행 삭제",
    ]);
    await user.click(screen.getByRole("menuitem", { name: "같은 조건으로 다시 시작" }));

    expect(await screen.findByRole("dialog", { name: "평가 시작" })).toBeTruthy();
  });

  test("기준 실행은 기준으로 정하기가 없고 기준 실행 표지가 있다", async () => {
    open(aFinishedRun({ is_baseline: true, baseline_comparison: null }));
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "이 실행의 동작" }));

    expect(screen.getAllByRole("menuitem").map((item) => item.textContent)).toEqual([
      "같은 조건으로 다시 시작",
      "평가 실행 삭제",
    ]);
    expect(screen.getByText("기준 실행")).toBeTruthy();
  });
});

test("기준 실행이 마지막 단계를 재지 않았으면 단계 표의 함께 잰 단계에만 화살표가 있다", async () => {
  open(
    aFinishedRun({
      baseline_comparison: aComparison({
        baseline_measured_stages: ["vector", "keyword", "fused"],
        stages: { fused: aDelta(0.007, 0.004) },
      }),
    }),
  );

  await screen.findByText(/기준 실행은 합친 뒤까지만 쟀습니다\./u);
  expect(screen.getByRole("region", { name: "요약 숫자" }).textContent).not.toContain("+0.");
  const table = screen.getByRole("table", { name: "단계마다의 지표" });
  expect(within(table).getByRole("row", { name: /^합친 뒤/u }).textContent).toContain("+0.007");
  expect(within(table).getByRole("row", { name: /리랭크 뒤/u }).textContent).not.toContain("+0.");
});

describe("리뷰에서 더한 것", () => {
  test("평가할 수 없는 질의의 글은 평가 세트의 그 질의를 여는 링크다", async () => {
    open(aFinishedRun(), {}, "?tab=unevaluable");

    const table = await screen.findByRole("table", { name: "평가할 수 없는 질의" });
    expect(
      within(table).getByRole("link", { name: "재택근무 장비 지원 금액" }).getAttribute("href"),
    ).toBe(
      `/evaluations/sets/${anEvaluationId("set", "사내 규정 질의")}?query=${anEvaluationId("query", "원본 재택근무 장비 지원 금액")}`,
    );
  });

  test("꼬리표 선택지는 실행의 질의에 쓰인 것 모두다", async () => {
    open(aFinishedRun({ query_tags: ["계약", "평가 불가에만", "휴가"] }), {}, "?tab=all");

    const select = await screen.findByRole("combobox", { name: "꼬리표" });
    expect(
      within(select)
        .getAllByRole("option")
        .map((option) => option.textContent),
    ).toEqual(["모든 꼬리표", "계약", "평가 불가에만", "휴가", "꼬리표 없음"]);
  });

  test("최소 점수가 있는 실행은 거른 뒤의 참고 줄이 있다", async () => {
    const run = aFinishedRun({ min_score_stage: true });
    open(run);

    const table = await screen.findByRole("table", { name: "단계마다의 지표" });
    expect(within(table).getByRole("row", { name: /최소 점수로 거른 뒤/u }).textContent).toContain(
      "참고",
    );
  });

  test("되묻는 창이 열린 동안 다른 기준이 생기면 새 기준으로 다시 묻는다", async () => {
    const at = (minute: number, name: string) =>
      aRun(name, {
        status: "completed",
        is_baseline: true,
        started_at: atLocal(12, 2, 14, minute),
      });
    const server = open(aFinishedRun(), { pairDetails: [aPairDetail({ baseline: at(10, "앞") })] });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "기준 실행으로 정하기" }));
    const dialog = await screen.findByRole("dialog", { name: "기준 실행 바꾸기" });

    network.use(
      http.get(api("/admin/evaluation-pairs/:set_id/:kb_id"), () =>
        HttpResponse.json(aPairDetail({ baseline: at(40, "남이 정한") })),
      ),
    );
    await user.click(within(dialog).getByRole("button", { name: "기준 바꾸기" }));

    await waitFor(() => {
      expect(screen.getByRole("dialog").textContent).toContain("12-02 14:40에서");
    });
    expect(server.calls.filter((call) => call.method === "PUT")).toHaveLength(0);
    await user.click(
      within(screen.getByRole("dialog")).getByRole("button", { name: "기준 바꾸기" }),
    );
    await waitFor(() => {
      expect(server.calls.filter((call) => call.method === "PUT")).toHaveLength(1);
    });
  });

  test("주소의 모르는 떨어진 곳은 거르지 않는다", async () => {
    const server = open(aFinishedRun(), {}, "?tab=miss&miss_cause=toString");

    await screen.findByRole("table", { name: "놓친 질의" });
    expect(server.queryReads().at(-1)).not.toContain("miss_cause");
  });
});

test("주소로 연 탭에서 다른 탭에 갔다 돌아와도 읽어 둔 목록을 바로 보인다", async () => {
  open(aFinishedRun(), {}, "?tab=all");
  const user = userEvent.setup();
  await screen.findByRole("table", { name: "모든 질의" });

  await user.click(await tab(/놓친 질의/u));
  await screen.findByRole("table", { name: "놓친 질의" });
  await user.click(await tab(/모든 질의/u));

  expect(await screen.findByRole("table", { name: "모든 질의" })).toBeTruthy();
});

test("고른 탭을 다시 눌러도 거르기가 남는다", async () => {
  open(aFinishedRun(), {}, "?tab=miss&style=keyword");
  await screen.findByRole("table", { name: "놓친 질의" });

  await userEvent.setup().click(await tab(/놓친 질의/u));

  expect(params().get("style")).toBe("keyword");
  expect(screen.getByRole("combobox", { name: "문체" })).toHaveProperty("value", "keyword");
});

describe("짝과 비교, 삭제", () => {
  test("경로의 짝 이름은 짝의 화면으로 간다", async () => {
    const run = aFinishedRun();
    open(run);

    const path = await screen.findByRole("navigation", { name: "경로" });
    expect(
      within(path).getByRole("link", { name: "사내 규정 질의, 전사 지식" }).getAttribute("href"),
    ).toBe(`/evaluations/pairs/${run.evaluation_set_id}/${run.knowledge_base_id}`);
  });

  test("요약 아래에 기준 실행이 왼쪽인 비교로 가는 링크를 둔다", async () => {
    const run = aFinishedRun();
    open(run);

    const link = await screen.findByRole("link", { name: "기준 실행과 나란히 비교" });
    expect(link.getAttribute("href")).toBe(
      `/evaluations/compare?left=${anEvaluationId("run", "기준")}&right=${run.id}`,
    );
  });

  test("기준 실행과 견준 것이 없으면 비교 링크가 없다", async () => {
    open(aFinishedRun({ is_baseline: true, baseline_comparison: null }));

    await screen.findByRole("region", { name: "요약 숫자" });
    expect(screen.queryByRole("link", { name: "기준 실행과 나란히 비교" })).toBeNull();
  });

  test("머리의 메뉴로 삭제하면 확인한 뒤 짝의 화면으로 간다", async () => {
    const run = aFinishedRun();
    const server = open(run);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "이 실행의 동작" }));
    await user.click(screen.getByRole("menuitem", { name: "평가 실행 삭제" }));
    const dialog = await screen.findByRole("dialog", { name: "평가 실행을 삭제합니다" });
    expect(dialog.textContent).not.toContain("기준 실행입니다");
    await user.click(within(dialog).getByRole("button", { name: "평가 실행 삭제" }));

    await waitFor(() => {
      expect(visited()).toEqual([
        `/evaluations/pairs/${run.evaluation_set_id}/${run.knowledge_base_id}`,
      ]);
    });
    expect(server.calls.map((call) => [call.method, call.path])).toEqual([
      ["DELETE", `/api/v1/admin/evaluation-runs/${run.id}`],
    ]);
  });
});
