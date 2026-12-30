// 끝난 평가의 질의 하나의 화면(eval-screen 티켓 15, 그려 둔 보드 miss, miss-piece, miss-side, miss-m, miss-m-piece). 보기 셋과
// 브라우저에 남는 고른 보기, 좁은 폭, 조각의 글과 문서 링크, 앞 질의와 다음 질의를 본다. 화면을 jsdom 에 그리고 HTTP 만
// MSW 가 받는다. 처리하지 않은 요청(문서의 본문을 읽는 것 같은)이 가면 시험이 빨갛다(`testing/setup.ts`).

import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import type { RunQueryDetail } from "../../api/evaluations/runs";
import { serveEvaluationRuns } from "../../testing/evaluationRunServer";
import { aFinishedRun, aRunHit, aRunQuery, aRunQueryDetail } from "../../testing/evaluationRuns";
import { anEvaluationId } from "../../testing/ids";
import { renderPage } from "../../testing/render";
import { signedIn } from "../../testing/session";
import { setViewportWidth } from "../../testing/viewport";
import { EvaluationRunQueryPage } from "./EvaluationRunQueryPage";

const RUN = aFinishedRun();
const GONE = "문서가 완전히 삭제되어 조각의 글이 없습니다";

const places = (ranks: Record<string, number>) =>
  Object.fromEntries(Object.entries(ranks).map(([stage, rank]) => [stage, { rank, score: 0.5 }]));

const EVIDENCE = aRunHit("2026 출장 규정", {
  section: ["제4장 해외 출장", "제17조 숙박비"],
  text: "해외 출장 숙박비는 직급별 상한 안에서 실비로 정산한다.",
  stages: places({ vector: 3, fused: 8, rerank: 14 }),
  matched_evidence: [0],
});
const WINNER = aRunHit("국내 여비", {
  text: "국내 출장 숙박비는 1박을 기준으로 실비로 정산한다.",
  stages: places({ vector: 1, keyword: 2, fused: 1, rerank: 1 }),
});
const RUNNER_UP = aRunHit("복리후생 안내", {
  text: "계약 숙소를 예약하면 회사가 바로 냅니다.",
  stages: places({ vector: 4, keyword: 1, fused: 2, rerank: 2 }),
});
const ERASED = aRunHit("삭제된 사례", {
  text: null,
  section: null,
  document_id: null,
  stages: places({ vector: 2, rerank: 3 }),
});

const EXPECTED: RunQueryDetail["evidence"][number] = {
  kind: "passage",
  source: "nas-policies",
  key: "policies/출장/2026 출장 규정.docx",
  passage: "해외 출장 숙박비는 직급별 상한 안에서 실비로 정산한다",
  page: null,
  document_id: anEvaluationId("document", "2026 출장 규정"),
  problem: null,
};

const MISSED = aRunQueryDetail("해외 출장 숙박비 상한은 얼마인가요?", {
  outcome: "missed",
  miss_cause: "lost_in_rerank",
  tags: ["출장비", "표"],
  first_ranks: { vector: 3, keyword: null, fused: 8, rerank: null },
  evidence: [EXPECTED],
  hits: [EVIDENCE, WINNER, RUNNER_UP, ERASED],
});

const OTHER = aRunQuery("하도급 대금 지급 기한", {
  style: "keyword",
  outcome: "missed",
  miss_cause: "lost_in_rerank",
});

function open(detail: RunQueryDetail = MISSED, address = "?tab=miss") {
  history.replaceState(null, "", `/evaluations/runs/${RUN.id}/queries/${detail.id}${address}`);
  signedIn();
  const server = serveEvaluationRuns({
    runs: [RUN],
    queries: [detail, OTHER],
    details: [detail],
  });
  renderPage(<EvaluationRunQueryPage runId={RUN.id} queryId={detail.id} />);
  return server;
}

const title = (name: string) => screen.findByRole("heading", { level: 1, name });
const views = () => within(screen.getByRole("group", { name: "보기" }));
const pressed = () =>
  views()
    .getAllByRole("button")
    .filter((button) => button.getAttribute("aria-pressed") === "true")
    .map((button) => button.textContent);
const text = (): string => document.body.textContent;
const panel = (name: string) => within(screen.getByRole("group", { name }));

describe("단계별 보기", () => {
  test("단계마다 위쪽 10개를 보이고 기대 근거의 순위를 위쪽 10개 안이면 순위로, 밖이면 10위 밖으로 적는다", async () => {
    open();
    await title(MISSED.query);
    expect(text()).toContain("합친 뒤 8위였던 조각을 리랭커가 10위 밖으로 내렸습니다.");
    const column = (name: string) => within(screen.getByRole("region", { name }));
    expect(column("벡터 검색").getByText("기대 근거 3위")).toBeDefined();
    expect(column("키워드 검색").getByText("기대 근거 10위 밖")).toBeDefined();
    expect(column("합친 뒤").getByText("기대 근거 8위")).toBeDefined();
    expect(column("리랭크 뒤").getByText("기대 근거 10위 밖")).toBeDefined();
    // 14위인 기대 근거 조각은 리랭크 뒤의 위쪽 10개에 없다.
    expect(column("리랭크 뒤").getAllByRole("button")).toHaveLength(3);
  });

  test("기대 근거가 든 조각의 글과 고른 조각의 글을 나란히 보인다", async () => {
    open();
    await title(MISSED.query);
    expect(panel("기대 근거가 든 조각").getByText(EVIDENCE.text ?? "")).toBeDefined();
    // 처음에는 마지막 단계의 첫 조각을 견준다.
    expect(panel("고른 조각, 리랭크 뒤 1위").getByText(WINNER.text ?? "")).toBeDefined();

    const keyword = within(screen.getByRole("region", { name: "키워드 검색" }));
    await userEvent.click(keyword.getByRole("button", { name: /복리후생 안내/ }));
    expect(panel("고른 조각, 키워드 검색 1위").getByText(RUNNER_UP.text ?? "")).toBeDefined();
  });

  test("맞는 조각이 색인에 없으면 순위 자리와 글 자리의 문장이 다르다", async () => {
    open(
      aRunQueryDetail("별표 3의 직급별 한도", {
        outcome: "missed",
        miss_cause: "no_matching_chunk",
        first_ranks: { vector: null, keyword: null, fused: null, rerank: null },
        evidence: [EXPECTED],
        hits: [WINNER, RUNNER_UP],
      }),
    );
    await title("별표 3의 직급별 한도");
    expect(screen.getAllByText("맞는 조각 없음")).toHaveLength(4);
    expect(text()).not.toContain("기대 근거 10위 밖");
    expect(panel("기대 근거가 든 조각").getByText("맞는 조각이 색인에 없습니다.")).toBeDefined();
  });
});

describe("조각의 글과 문서", () => {
  test("문서가 지금 있을 때만 문서 이름을 누를 수 있다", async () => {
    open();
    await title(MISSED.query);
    const vector = within(screen.getByRole("region", { name: "벡터 검색" }));
    await userEvent.click(vector.getByRole("button", { name: /삭제된 사례/ }));
    const chosen = panel("고른 조각, 벡터 검색 2위");
    expect(chosen.queryByRole("link", { name: "삭제된 사례.docx" })).toBeNull();
    expect(chosen.getByText("삭제된 사례.docx")).toBeDefined();
    expect(
      panel("기대 근거가 든 조각")
        .getByRole("link", { name: "2026 출장 규정.docx" })
        .getAttribute("href"),
    ).toBe(`/documents/${anEvaluationId("document", "2026 출장 규정")}`);
  });

  test("완전히 지워진 문서의 줄은 글 자리에 그렇게 적고 순위와 점수와 이름은 남는다", async () => {
    open();
    await title(MISSED.query);
    const vector = within(screen.getByRole("region", { name: "벡터 검색" }));
    const row = vector.getByRole("button", { name: /삭제된 사례/ });
    expect(row.textContent).toContain("2위");
    expect(row.textContent).toContain("0.500");
    await userEvent.click(row);
    expect(panel("고른 조각, 벡터 검색 2위").getByText(GONE)).toBeDefined();
  });

  test("저장된 조각이 하나도 없으면 빈 표 대신 저장된 조각이 없다고 적는다", async () => {
    open(aRunQueryDetail("옛 평가의 질의", { outcome: "missed", miss_cause: "not_in_candidates" }));
    await title("옛 평가의 질의");
    expect(screen.getByText("저장된 조각이 없습니다")).toBeDefined();
    expect(screen.queryByRole("region", { name: "벡터 검색" })).toBeNull();
    expect(screen.queryByRole("table")).toBeNull();
  });
});

describe("다시 읽은 뒤", () => {
  /** 30초 뒤의 읽기를 지나게 한다. */
  const reread = () => act(() => vi.advanceTimersByTimeAsync(30_000));

  beforeEach(() => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
  });
  afterEach(() => {
    vi.useRealTimers();
  });

  test("고른 조각은 그대로이고 그 글은 새로 읽은 값이다", async () => {
    const server = open();
    await title(MISSED.query);
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    const keyword = () => within(screen.getByRole("region", { name: "키워드 검색" }));
    await user.click(keyword().getByRole("button", { name: /복리후생 안내/ }));

    // 그사이 그 문서가 완전히 삭제됐다.
    const erased = { ...RUNNER_UP, text: null, section: null, document_id: null };
    server.changeDetail({ ...MISSED, hits: [EVIDENCE, WINNER, erased, ERASED] });
    await reread();

    const chosen = panel("고른 조각, 키워드 검색 1위");
    await waitFor(() => {
      expect(chosen.getByText(GONE)).toBeDefined();
    });
    expect(
      keyword()
        .getByRole("button", { name: /복리후생 안내/ })
        .getAttribute("aria-pressed"),
    ).toBe("true");
  });

  test("펼친 글은 그대로 펼쳐져 있다", async () => {
    const server = open();
    await title(MISSED.query);
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    await user.click(views().getByRole("button", { name: "조각별" }));
    await user.click(screen.getByRole("button", { name: "복리후생 안내.docx의 글 보기" }));

    const renamed = { ...WINNER, document_name: "국내 여비 개정.docx" };
    server.changeDetail({ ...MISSED, hits: [EVIDENCE, renamed, RUNNER_UP, ERASED] });
    await reread();

    await waitFor(() => {
      expect(text()).toContain("국내 여비 개정.docx");
    });
    expect(text()).toContain(RUNNER_UP.text ?? "");
  });
});

describe("조각별 보기", () => {
  test("기대 근거가 든 조각이 맨 위이고 줄을 누르면 그때 검색한 글이 펼쳐진다", async () => {
    open();
    await title(MISSED.query);
    await userEvent.click(views().getByRole("button", { name: "조각별" }));
    const table = screen.getByRole("table", { name: "단계마다 조각의 순위와 점수" });
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows[0]?.textContent).toContain("2026 출장 규정.docx");
    expect(rows[0]?.textContent).toContain("10위 밖");
    expect(rows[0]?.textContent).toContain(EVIDENCE.text ?? "");
    expect(rows[2]?.textContent).toContain("복리후생 안내.docx");
    expect(rows[2]?.textContent).not.toContain(RUNNER_UP.text ?? "");

    await userEvent.click(
      within(table).getByRole("button", { name: "복리후생 안내.docx의 글 보기" }),
    );
    expect(table.textContent).toContain(RUNNER_UP.text ?? "");
  });

  test("펼친 글을 누르거나 선택해도 접히지 않고, 줄의 빈 곳은 펼치고 접는다", async () => {
    open();
    await title(MISSED.query);
    await userEvent.click(views().getByRole("button", { name: "조각별" }));
    const table = screen.getByRole("table", { name: "단계마다 조각의 순위와 점수" });
    await userEvent.click(within(table).getByText(EVIDENCE.text ?? ""));
    expect(table.textContent).toContain(EVIDENCE.text ?? "");
    const row = within(table).getAllByRole("row")[1];
    await userEvent.click(within(row ?? table).getByText("8위"));
    expect(table.textContent).not.toContain(EVIDENCE.text ?? "");
  });

  test("다른 단계에만 있던 조각은 단추를 눌러야 보인다", async () => {
    const elsewhere = aRunHit("보안 서약서", { stages: places({ keyword: 8 }) });
    open({ ...MISSED, hits: [...MISSED.hits, elsewhere] });
    await title(MISSED.query);
    await userEvent.click(views().getByRole("button", { name: "조각별" }));
    expect(text()).not.toContain("보안 서약서.docx");
    await userEvent.click(screen.getByRole("button", { name: "다른 단계에만 있던 조각 1개 보기" }));
    expect(text()).toContain("보안 서약서.docx");
  });
});

describe("고른 보기", () => {
  test("마지막에 고른 보기를 브라우저에 값 하나로 두고 다시 열면 그 보기다", async () => {
    open();
    await title(MISSED.query);
    expect(pressed()).toEqual(["단계별"]);
    await userEvent.click(views().getByRole("button", { name: "조각별" }));
    expect(Object.keys(localStorage)).toHaveLength(1);
    expect(Object.values(localStorage)).toEqual(["piece"]);
  });

  test("저장된 보기로 연다", async () => {
    localStorage.setItem("rag-engine.evaluation-query-view", "piece");
    open();
    await title(MISSED.query);
    expect(pressed()).toEqual(["조각별"]);
    expect(screen.getByRole("table", { name: "단계마다 조각의 순위와 점수" })).toBeDefined();
  });

  test("목록 옆을 고른 브라우저를 폭 375로 열면 단계별로 보인다", async () => {
    localStorage.setItem("rag-engine.evaluation-query-view", "side");
    setViewportWidth(375);
    open();
    await title(MISSED.query);
    expect(
      views()
        .getAllByRole("button")
        .map((button) => button.textContent),
    ).toEqual(["단계별", "조각별"]);
    expect(pressed()).toEqual(["단계별"]);
    expect(screen.queryByRole("complementary")).toBeNull();
    // 좁은 화면에서 본 것만으로는 저장한 값이 바뀌지 않는다.
    expect(localStorage.getItem("rag-engine.evaluation-query-view")).toBe("side");
  });

  test("목록 옆 보기는 질의 목록 옆에 고른 질의를 연다", async () => {
    localStorage.setItem("rag-engine.evaluation-query-view", "side");
    open();
    const side = within(await screen.findByRole("complementary"));
    expect(pressed()).toEqual(["목록 옆"]);
    expect(side.getByRole("heading", { name: MISSED.query })).toBeDefined();
    const list = within(await screen.findByRole("table", { name: "놓친 질의" }));
    expect(text()).toContain("놓친 질의 2건 중 1번째");
    expect(list.getByRole("link", { name: OTHER.query }).getAttribute("href")).toBe(
      `/evaluations/runs/${RUN.id}/queries/${OTHER.id}?tab=miss`,
    );
    expect(side.getByRole("link", { name: "닫기" }).getAttribute("href")).toBe(
      `/evaluations/runs/${RUN.id}?tab=miss`,
    );
    // 단계의 순위를 탭에 적고, 탭을 고르면 그 단계의 조각이 글과 함께 보인다.
    await userEvent.click(side.getByRole("tab", { name: /키워드 검색/ }));
    expect(side.getByRole("tabpanel").textContent).toContain(RUNNER_UP.text ?? "");
  });
});

describe("좁은 화면", () => {
  test("단계를 하나씩 골라 보고 기대 근거의 글이 펼쳐져 있다", async () => {
    setViewportWidth(375);
    open();
    await title(MISSED.query);
    const stages = () => within(screen.getByRole("group", { name: "단계" }));
    expect(
      stages()
        .getByRole("button", { name: /리랭크 뒤/ })
        .getAttribute("aria-pressed"),
    ).toBe("true");
    expect(text()).toContain("기대 근거가 10위 밖입니다");
    await userEvent.click(stages().getByRole("button", { name: /합친 뒤/ }));
    expect(text()).not.toContain("기대 근거가 10위 밖입니다");
    expect(text()).toContain(EVIDENCE.text ?? "");
    expect(text()).not.toContain(RUNNER_UP.text ?? "");
  });

  test("조각별 보기는 조각마다의 순위를 카드로 보인다", async () => {
    setViewportWidth(375);
    open();
    await title(MISSED.query);
    await userEvent.click(views().getByRole("button", { name: "조각별" }));
    const list = screen.getByRole("list", { name: "조각마다의 순위" });
    const first = within(list).getAllByRole("listitem")[0];
    expect(first?.textContent).toContain("2026 출장 규정.docx");
    expect(first?.textContent).toContain("벡터3위");
    expect(first?.textContent).toContain("리랭크 뒤10위 밖");
    // 좁은 화면은 기대 근거가 든 조각의 글만 펼쳐 두고, 사실 칸의 기대 근거는 방식만 적는다.
    expect(first?.textContent).toContain(EVIDENCE.text ?? "");
    expect(text()).not.toContain(WINNER.text ?? "");
    expect(text()).toContain("문서와 글귀");
    expect(text()).not.toContain("문서와 글귀:");
  });

  // 근거가 둘이고 하나는 위쪽에 있어도, 어느 단계의 위쪽에도 없는 다른 근거 조각의 글을 볼 길이 있어야 한다.
  const ELSEWHERE = aRunHit("별표 상한", {
    text: "별표 2의 직급별 상한은 다음과 같다.",
    stages: places({ vector: 40, fused: 35 }),
    matched_evidence: [1],
  });
  const BEYOND = { ...EVIDENCE, stages: places({ vector: 23 }) };

  test("좁은 화면의 단계별은 위쪽 10개에 없는 기대 근거 조각을 모두 10위 밖으로 보인다", async () => {
    setViewportWidth(375);
    open({ ...MISSED, miss_cause: "lost_in_fusion", hits: [BEYOND, ELSEWHERE, WINNER] });
    await screen.findByRole("list", { name: "기대 근거가 든 조각" });
    // 벡터 검색에는 23위, 40위라는 실제 순위가 있다. 그 단계를 골라도 "10위 밖"이다.
    const stages = within(screen.getByRole("group", { name: "단계" }));
    await userEvent.click(stages.getByRole("button", { name: /벡터/ }));
    const found = screen.getByRole("list", { name: "기대 근거가 든 조각" });
    expect(within(found).getAllByRole("listitem")).toHaveLength(2);
    expect(found.textContent).toContain(EVIDENCE.text ?? "");
    expect(found.textContent).toContain(ELSEWHERE.text ?? "");
    expect(found.textContent).toContain("10위 밖");
    expect(found.textContent).not.toContain("23위");
  });

  test("목록 옆 판은 위쪽 10개에 없는 기대 근거 조각을 모두 보인다", async () => {
    localStorage.setItem("rag-engine.evaluation-query-view", "side");
    open({ ...MISSED, hits: [EVIDENCE, ELSEWHERE, WINNER] });
    const found = await screen.findByRole("group", { name: "기대 근거가 든 조각" });
    expect(found.textContent).toContain(ELSEWHERE.text ?? "");
    expect(found.textContent).not.toContain(EVIDENCE.text ?? "");
  });

  test("넓은 화면의 단계별은 위쪽 10개에 없는 다른 기대 근거 조각의 글도 함께 보인다", async () => {
    open({ ...MISSED, hits: [EVIDENCE, ELSEWHERE, WINNER] });
    await title(MISSED.query);
    const panels = screen.getAllByRole("group", { name: "기대 근거가 든 조각" });
    expect(panels).toHaveLength(2);
    expect(panels[1]?.textContent).toContain(ELSEWHERE.text ?? "");
  });
});

test("목록 옆의 판은 접어 둔 순위를 단추로 펼친다", async () => {
  localStorage.setItem("rag-engine.evaluation-query-view", "side");
  const third = aRunHit("셋째 조각", { stages: places({ vector: 5 }) });
  open({ ...MISSED, hits: [...MISSED.hits, third] });
  const side = within(await screen.findByRole("complementary"));
  await userEvent.click(side.getByRole("tab", { name: /벡터 검색/ }));
  const panelText = () => side.getByRole("tabpanel").textContent;
  expect(panelText()).not.toContain("셋째 조각.docx");
  await userEvent.click(side.getByRole("button", { name: "4위와 5위 보기" }));
  expect(panelText()).toContain("셋째 조각.docx");
});

describe("목록에서 옮겨 다니기", () => {
  test("앞 질의와 다음 질의는 거르기를 그대로 두고 옮겨 간다", async () => {
    const server = open(MISSED, "?tab=miss&miss_cause=lost_in_rerank");
    await title(MISSED.query);
    await waitFor(() => {
      expect(screen.getByRole("link", { name: "다음 질의" }).getAttribute("href")).toBe(
        `/evaluations/runs/${RUN.id}/queries/${OTHER.id}?tab=miss&miss_cause=lost_in_rerank`,
      );
    });
    expect(screen.getByRole("button", { name: "앞 질의" })).toHaveProperty("disabled", true);
    expect(screen.getByRole("navigation", { name: "경로" }).textContent).toContain("1 / 2");
    expect(screen.getByRole("link", { name: "놓친 질의" }).getAttribute("href")).toBe(
      `/evaluations/runs/${RUN.id}?tab=miss&miss_cause=lost_in_rerank`,
    );
    const asked = new URLSearchParams(server.queryReads()[0]);
    expect(asked.get("outcome")).toBe("missed");
    expect(asked.get("miss_cause")).toBe("lost_in_rerank");
  });

  test("주소에 탭이 없으면 놓친 질의는 놓친 질의의 목록에서 옮겨 다닌다", async () => {
    open(MISSED, "");
    await title(MISSED.query);
    expect(await screen.findByRole("link", { name: "놓친 질의" })).toBeDefined();
  });

  test("없는 질의의 주소는 찾을 수 없다고 적는다", async () => {
    history.replaceState(null, "", `/evaluations/runs/${RUN.id}/queries/x`);
    signedIn();
    serveEvaluationRuns({ runs: [RUN] });
    renderPage(
      <EvaluationRunQueryPage runId={RUN.id} queryId={anEvaluationId("query", "없는 것")} />,
    );
    expect(
      await screen.findByRole("heading", { name: "평가 결과의 질의를 찾을 수 없습니다" }),
    ).toBeDefined();
  });
});
