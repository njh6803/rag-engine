// 결과 화면의 "빠진 정답 후보" 탭과 "기대 근거에 추가" 창(eval-screen 티켓 25, 명세 "LLM 판정과 빠진 정답 후보", 그려 둔 보드 cands,
// cand-add). 판정이 끝나야 탭이 생기는 것, 줄마다 보이는 것과 거르기, 창에서 글귀를 골라 넣는 것, 거절의 안내를 본다. 화면을 jsdom 에
// 그리고 HTTP 만 MSW 가 받는다.

import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, test } from "vitest";
import type { EvaluationCandidate, EvaluationRun } from "../../api/evaluations/runs";
import { serveEvaluationRuns, type RunScene } from "../../testing/evaluationRunServer";
import { aCandidate, aFinishedRun, atLocal } from "../../testing/evaluationRuns";
import { serveEvaluations } from "../../testing/evaluationServer";
import { aSetDetail, coverageOf } from "../../testing/evaluations";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn } from "../../testing/session";
import { EvaluationRunPage } from "./EvaluationRunPage";

const SET = {
  detail: aSetDetail("사내 규정 질의", {
    query_count: 310,
    document_count: 41,
    knowledge_bases: [coverageOf("전사 지식", 39)],
  }),
};

const CEREMONY = "경조금 지급 기준";
const LEAVE = "병가를 쓰려면 진단서가 필요한가요?";

const CANDIDATES: readonly EvaluationCandidate[] = [
  aCandidate(CEREMONY, { style: "keyword", tags: ["복리후생"] }),
  aCandidate(LEAVE, {
    rank: 3,
    document_id: null,
    section: null,
    text: null,
    target_evidence: null,
  }),
  aCandidate("해외 출장 숙박비 상한", {
    tags: ["출장비"],
    added: { at: atLocal(12, 23, 10, 20), by: { kind: "token", name: "ci" } },
  }),
];

function judged(overrides: Partial<EvaluationRun["judgment"]> = {}): EvaluationRun {
  return aFinishedRun({
    query_tags: ["복리후생", "출장비"],
    judgment: {
      status: "completed",
      progress: { measured: 3060, total: 3060 },
      reason: null,
      failure_category: null,
      model: "claude-test",
      finished_at: atLocal(12, 23, 10, 0),
      relevant_rate: 0.194,
      agreement_rate: 0.948,
      candidate_count: 268,
      ...overrides,
    },
  });
}

function open(run: EvaluationRun, scene: RunScene = {}, address = "?tab=candidates") {
  history.replaceState(null, "", `/evaluations/runs/${run.id}${address}`);
  signedIn();
  serveEvaluations([SET]);
  const server = serveEvaluationRuns({ runs: [run], candidates: CANDIDATES, ...scene });
  renderPage(<EvaluationRunPage id={run.id} />);
  return server;
}

const row = async (query: string) => {
  const link = await screen.findByRole("link", { name: query });
  const found = link.closest("li");
  if (found === null) {
    throw new Error(`후보의 줄이 없다: ${query}`);
  }
  return within(found);
};

const dialog = () => within(screen.getByRole("dialog", { name: "기대 근거에 추가" }));
const passageField = () => dialog().getByRole<HTMLTextAreaElement>("textbox", { name: "글귀" });
/** 글귀 칸에 이어진 도움말이나 오류의 글. */
const passageNote = (): string =>
  (passageField().getAttribute("aria-describedby") ?? "")
    .split(" ")
    .map((id) => document.getElementById(id)?.textContent ?? "")
    .join(" ");
const hrefMatches =
  (pattern: RegExp) =>
  (element: unknown): boolean =>
    element instanceof HTMLAnchorElement && pattern.test(element.getAttribute("href") ?? "");

async function openDialog(query = CEREMONY) {
  const user = userEvent.setup();
  await user.click((await row(query)).getByRole("button", { name: "기대 근거에 추가" }));
  return user;
}

const posted = (server: ReturnType<typeof open>): unknown[] =>
  server.calls.filter((call) => call.method === "POST").map((call) => call.body);

/** 창의 조각 글에서 `text` 를 끌어 고른 것처럼 만든다. */
function select(text: string): void {
  const paragraph = dialog().getByRole("group", { name: "조각의 글" }).querySelector("p");
  const node = paragraph?.firstChild ?? null;
  if (node === null || node.textContent === null) {
    throw new Error("조각의 글이 없다");
  }
  const start = node.textContent.indexOf(text);
  const range = document.createRange();
  range.setStart(node, start);
  range.setEnd(node, start + text.length);
  act(() => {
    window.getSelection()?.removeAllRanges();
    window.getSelection()?.addRange(range);
    document.dispatchEvent(new Event("selectionchange"));
  });
}

beforeEach(() => {
  history.replaceState(null, "", "/");
});

describe("탭과 수", () => {
  test("판정이 끝난 평가에는 탭이 후보의 수와 함께 생기고 요약의 판정 숫자 옆에도 보인다", async () => {
    open(judged(), {}, "");

    expect(await screen.findByRole("tab", { name: /빠진 정답 후보\s*268/ })).toBeTruthy();
    const block = within(screen.getByRole("region", { name: "LLM 관련성 판정" }));
    expect(block.getByText("268건")).toBeTruthy();
    expect(block.getByText("기대 근거에 없는데 관련 있다고 봄")).toBeTruthy();
  });

  test("판정이 끝나지 않은 평가에는 탭이 없고 주소가 후보 탭이어도 요약을 보인다", async () => {
    const server = open(judged({ status: "cancelled", candidate_count: null }));

    expect(await screen.findByRole("tab", { name: "요약", selected: true })).toBeTruthy();
    expect(screen.queryByRole("tab", { name: /빠진 정답 후보/ })).toBeNull();
    expect(server.candidateReads()).toEqual([]);
  });
});

describe("목록", () => {
  test("줄마다 질의, 순위, 문서, 절, 조각의 글과 단추를 보인다", async () => {
    open(judged());

    const found = await row(CEREMONY);

    expect(found.getByText("키워드형")).toBeTruthy();
    expect(found.getByText(/리랭크 뒤 2위/)).toBeTruthy();
    expect(found.getByRole("link", { name: "신규 입사자 안내.hwpx" })).toSatisfy(
      hrefMatches(/^\/documents\//),
    );
    expect(found.getByText("5. 복리후생 > 경조금")).toBeTruthy();
    expect(found.getByText(/본인 결혼은 500,000원/)).toBeTruthy();
    expect(found.getByRole("button", { name: "기대 근거에 추가" }).hasAttribute("disabled")).toBe(
      false,
    );
    expect(screen.getByRole("link", { name: CEREMONY })).toSatisfy(hrefMatches(/\/queries\//));
    expect(screen.getByRole("region", { name: "빠진 정답 후보" }).textContent).toContain("268건");
  });

  test("글이 비워진 조각은 글 없이 보이고 추가할 수 없다", async () => {
    open(judged());

    const found = await row(LEAVE);

    expect(found.getByText("문서가 완전히 삭제되어 조각의 글이 없습니다")).toBeTruthy();
    expect(found.queryByRole("button", { name: "기대 근거에 추가" })).toBeNull();
    expect(found.queryByRole("link", { name: "신규 입사자 안내.hwpx" })).toBeNull();
  });

  test("추가한 줄은 단추 대신 누가 언제 했는지와 평가 세트로 가는 길을 보인다", async () => {
    const run = judged();
    open(run);

    const found = await row("해외 출장 숙박비 상한");

    expect(found.getByText("추가함")).toBeTruthy();
    expect(found.getByText("토큰 ci, 12-23 10:20")).toBeTruthy();
    expect(found.getByRole("link", { name: "평가 세트에서 보기" }).getAttribute("href")).toBe(
      `/evaluations/sets/${run.evaluation_set_id}`,
    );
    expect(found.queryByRole("button", { name: "기대 근거에 추가" })).toBeNull();
  });

  test("문체와 꼬리표로 거르면 서버에 그 조건으로 읽는다", async () => {
    const server = open(judged());
    await row(CEREMONY);
    const user = userEvent.setup();

    await user.selectOptions(screen.getByRole("combobox", { name: "문체" }), "keyword");
    await waitFor(() => {
      expect(screen.queryByRole("link", { name: LEAVE })).toBeNull();
    });
    await user.selectOptions(screen.getByRole("combobox", { name: "꼬리표" }), "복리후생");

    await waitFor(() => {
      const asked = new URLSearchParams(server.candidateReads().at(-1));
      expect([asked.get("style"), asked.get("tag")]).toEqual(["keyword", "복리후생"]);
    });
    expect(location.search).toContain("tab=candidates");
  });

  test("스무 건이 넘으면 20건 더 보기로 늘린다", async () => {
    const many = Array.from({ length: 25 }, (_, index) => aCandidate(`질의 ${String(index)}`));
    open(judged(), { candidates: many });
    await row("질의 0");
    expect(screen.queryByRole("link", { name: "질의 20" })).toBeNull();

    await userEvent.setup().click(screen.getByRole("button", { name: "20건 더 보기" }));

    expect(await screen.findByRole("link", { name: "질의 24" })).toBeTruthy();
  });

  test("후보가 없으면 없다고 적는다", async () => {
    open(judged({ candidate_count: 0 }), { candidates: [] });

    expect(await screen.findByText("빠진 정답 후보가 없습니다.")).toBeTruthy();
  });
});

describe("추가하는 창", () => {
  test("질의, 조각, 지금의 기대 근거를 보이고 글귀를 끌어 고르면 칸에 들어간다", async () => {
    const server = open(judged());
    const user = await openDialog();

    expect(dialog().getByText(CEREMONY)).toBeTruthy();
    expect(dialog().getByText("policies/복리후생 안내.docx")).toBeTruthy();
    expect(dialog().getByText("문서만")).toBeTruthy();
    expect(
      dialog().getByRole<HTMLInputElement>("radio", { name: "글귀를 골라 추가" }).checked,
    ).toBe(true);
    expect(dialog().getByText(/지금 보는 평가의 숫자는 바뀌지 않습니다/)).toBeTruthy();

    select("본인 결혼은 500,000원");

    expect(passageField().value).toBe("본인 결혼은 500,000원");
    await user.click(dialog().getByRole("button", { name: "추가" }));
    expect(await (await row(CEREMONY)).findByText("추가함")).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(posted(server)).toEqual([{ kind: "passage", passage: "본인 결혼은 500,000원" }]);
  });

  test("글자판만으로도 글귀를 적고, 비우고 누르면 요청 없이 칸에 알린다", async () => {
    const server = open(judged());
    const user = await openDialog();

    await user.click(dialog().getByRole("button", { name: "추가" }));
    expect(passageNote()).toMatch(/글귀를 적으세요/);
    await user.type(passageField(), "30일 안에 신청합니다");
    await user.click(dialog().getByRole("button", { name: "추가" }));

    await waitFor(() => {
      expect(posted(server)).toEqual([{ kind: "passage", passage: "30일 안에 신청합니다" }]);
    });
  });

  test("문서만으로 추가하면 글귀 없이 보낸다", async () => {
    const server = open(judged());
    const user = await openDialog();

    await user.click(dialog().getByRole("radio", { name: "문서만으로 추가" }));
    expect(dialog().queryByRole("textbox", { name: "글귀" })).toBeNull();
    await user.click(dialog().getByRole("button", { name: "추가" }));

    await waitFor(() => {
      expect(posted(server)).toEqual([{ kind: "document" }]);
    });
  });

  test.each([
    [
      { code: "evaluation_query_changed", status: 409 } as const,
      "평가 세트가 그사이 바뀌어 이 질의를 찾지 못했습니다. 평가 세트에서 직접 추가하세요.",
    ],
    [
      { code: "too_many_evidence", status: 422 } as const,
      "질의 하나의 기대 근거는 20개까지입니다. 평가 세트에서 이 질의의 기대 근거를 줄인 뒤 추가하세요.",
    ],
  ])(
    "$0.code 로 거절되면 무엇을 할지와 평가 세트로 가는 길을 창에 보인다",
    async (refusal, message) => {
      const run = judged();
      open(run, { candidateRefusal: refusal });
      const user = await openDialog();
      await user.click(dialog().getByRole("radio", { name: "문서만으로 추가" }));

      await user.click(dialog().getByRole("button", { name: "추가" }));

      expect(await dialog().findByText(message)).toBeTruthy();
      expect(dialog().getByRole("link", { name: "평가 세트 열기" }).getAttribute("href")).toBe(
        `/evaluations/sets/${run.evaluation_set_id}`,
      );
    },
  );

  test("글귀 칸의 거절은 조각에서 골라 달라고 칸에 알린다", async () => {
    open(judged(), { candidateRefusal: { code: "validation_error", status: 422 } });
    const user = await openDialog();
    await user.type(passageField(), "조각에 없는 글");

    await user.click(dialog().getByRole("button", { name: "추가" }));

    await waitFor(() => {
      expect(passageNote()).toMatch(/조각의 글에 있는 글귀를/);
    });
  });

  test("요청이 가는 동안 끌어 고른 글은 칸을 바꾸지 않고, 거절은 칸에 알린다", async () => {
    open(judged());
    let refuse = (): void => undefined;
    const held = new Promise<void>((resolve) => {
      refuse = resolve;
    });
    network.use(
      http.post(api("/admin/evaluation-runs/:run_id/candidates/:hit_id/evidence"), async () => {
        await held;
        const errors = [{ loc: ["body", "passage"], type: "invalid_value", msg: "글귀" }];
        return HttpResponse.json(
          { ...problem("validation_error", "입력이 올바르지 않습니다", 422), errors },
          { status: 422 },
        );
      }),
    );
    const user = await openDialog();
    await user.type(passageField(), "조각에 없는 글");
    await user.click(dialog().getByRole("button", { name: "추가" }));

    select("30일 안에 신청합니다");
    // jsdom 은 선택이 바뀐 사건을 다음 차례에 한 번 더 보낸다. 브라우저처럼 요청이 가는 동안 닿게 흘려보낸다.
    await act(async () => {
      await new Promise((resolve) => {
        setTimeout(resolve, 20);
      });
    });
    refuse();

    await waitFor(() => {
      expect(passageNote()).toMatch(/조각의 글에 있는 글귀를/);
    });
    expect(passageField().value).toBe("조각에 없는 글");
  });

  test("취소하면 아무것도 보내지 않고 다시 열면 빈 칸이다", async () => {
    const server = open(judged());
    const user = await openDialog();
    await user.type(passageField(), "적다 만 글");

    await user.click(dialog().getByRole("button", { name: "취소" }));
    await openDialog();

    expect(passageField().value).toBe("");
    expect(posted(server)).toEqual([]);
  });
});
