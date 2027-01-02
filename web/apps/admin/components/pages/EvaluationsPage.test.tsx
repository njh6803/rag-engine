// 검색 평가의 첫 화면(`/evaluations`, eval-screen 티켓 07). 평가 세트 탭의 표와 세트가 없을 때의 화면, 탐색 줄, 생성 창,
// 삭제 창, "50건 더 보기"를 본다. 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다.

import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, test, vi } from "vitest";
import { SLOW_INTERVAL_MS } from "../../hooks/usePolledRead";
import { serveEvaluationRuns } from "../../testing/evaluationRunServer";
import { serveEvaluations, type EvaluationScene } from "../../testing/evaluationServer";
import { aSetDetail } from "../../testing/evaluations";
import { anEvaluationId } from "../../testing/ids";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn, visited } from "../../testing/session";
import { EvaluationsPage } from "./EvaluationsPage";

const RULES: EvaluationScene = {
  detail: aSetDetail("사내 규정 질의", {
    description: "인사팀이 모은 규정 질의",
    query_count: 310,
    needs_check: { query_count: 4, problems: [], knowledge_base: null },
  }),
  evaluated: ["전사 지식"],
};
const DEV: EvaluationScene = { detail: aSetDetail("개발 문서 질의", { query_count: 120 }) };

function open(scenes: readonly EvaluationScene[] = [RULES, DEV]) {
  history.replaceState(null, "", "/evaluations?tab=sets");
  signedIn();
  const server = serveEvaluations(scenes);
  renderPage(<EvaluationsPage />);
  return server;
}

async function table() {
  return screen.findByRole("table", { name: "평가 세트" });
}

describe("화면의 틀", () => {
  test("탐색에서 검색 평가 줄은 검색 시험 다음, 토큰 앞에 있고 이 화면이 현재 쪽이다", async () => {
    open();

    const nav = await screen.findByRole("navigation", { name: "관리자 페이지" });
    const links = within(nav)
      .getAllByRole("link")
      .map((link) => link.textContent);
    expect(links.indexOf("검색 평가")).toBe(links.indexOf("검색 시험") + 1);
    expect(links.indexOf("검색 평가")).toBe(links.indexOf("토큰") - 1);
    const link = within(nav).getByRole("link", { name: "검색 평가" });
    expect(link.getAttribute("href")).toBe("/evaluations");
    expect(link.getAttribute("aria-current")).toBe("page");
  });

  test("관리자에게도 검색 평가 줄이 보인다", async () => {
    history.replaceState(null, "", "/evaluations?tab=sets");
    signedIn({ tier: "admin" });
    serveEvaluations([RULES]);
    renderPage(<EvaluationsPage />);

    const nav = await screen.findByRole("navigation", { name: "관리자 페이지" });
    expect(within(nav).getByRole("link", { name: "검색 평가" })).toBeTruthy();
  });

  test("제목과 설명, 생성 단추, 세트 수를 적은 평가 세트 탭을 보이고 평가 시작 단추는 없다", async () => {
    open();

    expect(await screen.findByRole("heading", { level: 1, name: "검색 평가" })).toBeTruthy();
    expect(await screen.findByRole("button", { name: "평가 세트 생성" })).toBeTruthy();
    const tab = screen.getByRole("tab", { name: "평가 세트 2" });
    expect(tab.getAttribute("aria-selected")).toBe("true");
    expect(screen.queryByRole("button", { name: /평가 시작/u })).toBeNull();
  });

  test("탭을 누르면 주소의 질의 인자에 싣는다", async () => {
    serveEvaluationRuns();
    open();
    const user = userEvent.setup();

    await user.click(await screen.findByRole("tab", { name: "평가 결과" }));
    expect(location.search).toBe("?tab=results");
    await user.click(screen.getByRole("tab", { name: "평가 세트 2" }));

    expect(location.search).toBe("?tab=sets");
  });
});

describe("평가 세트의 표", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  test("세트마다 이름과 설명, 질의, 확인 필요, 돌린 지식베이스, 수정한 때를 보인다", async () => {
    open();

    const row = within(await table()).getByRole("row", { name: /인사팀이 모은/u });
    const link = within(row).getByRole("link", { name: "사내 규정 질의" });
    expect(link.getAttribute("href")).toBe(
      `/evaluations/sets/${anEvaluationId("set", "사내 규정 질의")}`,
    );
    expect(within(row).getByText("310")).toBeTruthy();
    expect(within(row).getByText("4건")).toBeTruthy();
    expect(within(row).getByText("전사 지식")).toBeTruthy();
    expect(within(row).getByText("12-09 17:32")).toBeTruthy();
    const other = within(await table()).getByRole("row", { name: /개발 문서 질의/u });
    expect(within(other).getByText("없음")).toBeTruthy();
    expect(within(other).getByText("돌린 적 없음")).toBeTruthy();
    expect(
      screen.getByText(/확인 필요는 기대 근거가 지금 문서와 맞지 않는 질의의 수입니다/u),
    ).toBeTruthy();
  });

  test("세트가 쉰 건을 넘으면 50건 더 보기로 이어 읽는다", async () => {
    const many = Array.from({ length: 53 }, (_, index) => ({
      detail: aSetDetail(`세트 ${String(index + 1).padStart(2, "0")}`),
    }));
    open(many);
    const user = userEvent.setup();

    const found = await table();
    expect(within(found).getAllByRole("row")).toHaveLength(51);
    await user.click(screen.getByRole("button", { name: "50건 더 보기" }));

    await waitFor(() => {
      expect(within(found).getAllByRole("row")).toHaveLength(54);
    });
    expect(screen.queryByRole("button", { name: "50건 더 보기" })).toBeNull();
  });

  test("더 보기가 실패하면 읽은 줄을 둔 채 까닭을 알리고, 다시 누르면 다시 읽는다", async () => {
    const many = Array.from({ length: 53 }, (_, index) => ({
      detail: aSetDetail(`세트 ${String(index + 1).padStart(2, "0")}`),
    }));
    open(many);
    // 둘째 쪽(`after` 가 있다)을 처음 읽을 때만 실패한다. 그 밖의 읽기는 앞에 둔 처리기가 답한다.
    let failures = 0;
    network.use(
      http.get(api("/admin/evaluation-sets"), ({ request }) => {
        if (failures > 0 || !new URL(request.url).searchParams.has("after")) {
          return undefined;
        }
        failures += 1;
        return HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 });
      }),
    );
    const user = userEvent.setup();
    const found = await table();

    await user.click(screen.getByRole("button", { name: "50건 더 보기" }));

    expect(await screen.findByText("평가 세트를 더 읽지 못했습니다")).toBeTruthy();
    expect(screen.queryByText("값을 새로 읽지 못했습니다")).toBeNull();
    expect(within(found).getAllByRole("row")).toHaveLength(51);

    await user.click(screen.getByRole("button", { name: "50건 더 보기" }));

    await waitFor(() => {
      expect(within(found).getAllByRole("row")).toHaveLength(54);
    });
    expect(screen.queryByText("평가 세트를 더 읽지 못했습니다")).toBeNull();
  });

  test("서버가 계속 실패하면 더 보기를 눌러도 맨 위의 알림이 남는다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    open(
      Array.from({ length: 53 }, (_, index) => ({ detail: aSetDetail(`세트 ${String(index)}`) })),
    );
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    await table();
    network.use(
      http.get(api("/admin/evaluation-sets"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );
    await act(() => vi.advanceTimersByTimeAsync(SLOW_INTERVAL_MS));
    await screen.findByText("값을 새로 읽지 못했습니다");

    await user.click(screen.getByRole("button", { name: "50건 더 보기" }));

    expect(await screen.findByText("평가 세트를 더 읽지 못했습니다")).toBeTruthy();
    expect(screen.getByText("값을 새로 읽지 못했습니다")).toBeTruthy();
  });

  test("읽지 못하면 알림을 보인다", async () => {
    history.replaceState(null, "", "/evaluations?tab=sets");
    signedIn();
    network.use(
      http.get(api("/admin/evaluation-sets"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );
    renderPage(<EvaluationsPage />);

    expect(await screen.findByText("값을 새로 읽지 못했습니다")).toBeTruthy();
  });
});

describe("세트가 없을 때", () => {
  test("안내를 보이고 화면에서 입력하는 단추가 생성 창을 연다", async () => {
    open([]);
    const user = userEvent.setup();

    expect(
      await screen.findByRole("heading", { level: 2, name: "아직 평가 세트가 없습니다" }),
    ).toBeTruthy();
    expect(screen.queryByRole("button", { name: "평가 세트 생성" })).toBeNull();
    expect(screen.queryByRole("tab")).toBeNull();
    await user.click(screen.getByRole("button", { name: "화면에서 한 건씩 입력하기" }));

    expect(screen.getByRole("dialog", { name: "평가 세트 생성" })).toBeTruthy();
  });
});

describe("생성 창", () => {
  async function openCreate(user: ReturnType<typeof userEvent.setup>) {
    await user.click(await screen.findByRole("button", { name: "평가 세트 생성" }));
    return screen.getByRole("dialog", { name: "평가 세트 생성" });
  }

  test("이름과 설명을 보내고 그 세트의 화면으로 간다", async () => {
    const server = open();
    const user = userEvent.setup();
    const dialog = await openCreate(user);

    await user.type(within(dialog).getByRole("textbox", { name: "이름" }), " 영업 문의 ");
    await user.type(within(dialog).getByRole("textbox", { name: /설명/u }), "자주 받는 문의");
    await user.click(within(dialog).getByRole("button", { name: "생성" }));

    await waitFor(() => {
      expect(visited()).toEqual([`/evaluations/sets/${anEvaluationId("set", "영업 문의")}`]);
    });
    expect(server.calls.map((call) => call.body)).toEqual([
      { name: "영업 문의", description: "자주 받는 문의" },
    ]);
  });

  test("이름이 비면 보내지 않고 칸에 알린다", async () => {
    const server = open();
    const user = userEvent.setup();
    const dialog = await openCreate(user);

    await user.click(within(dialog).getByRole("button", { name: "생성" }));

    expect(
      within(dialog).getByText("이름은 1자 이상 100자 이하로 적습니다. 줄 바꿈은 쓸 수 없습니다."),
    ).toBeTruthy();
    expect(server.calls).toEqual([]);
  });

  test("같은 이름이 있으면 이름 칸에 알린다", async () => {
    open();
    const user = userEvent.setup();
    const dialog = await openCreate(user);

    await user.type(within(dialog).getByRole("textbox", { name: "이름" }), "사내 규정 질의");
    await user.click(within(dialog).getByRole("button", { name: "생성" }));

    expect(await within(dialog).findByText("같은 이름의 평가 세트가 이미 있습니다.")).toBeTruthy();
    expect(visited()).toEqual([]);
  });
});

describe("삭제", () => {
  test("줄의 메뉴에서 열고 질의 수와 남는 것을 보인 뒤 삭제하면 목록을 다시 읽는다", async () => {
    const server = open();
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "사내 규정 질의 동작" }));
    await user.click(screen.getByRole("menuitem", { name: "평가 세트 삭제" }));

    const dialog = screen.getByRole("dialog", { name: "사내 규정 질의 평가 세트를 삭제합니다" });
    expect(within(dialog).getByText("310건")).toBeTruthy();
    expect(
      within(dialog).getByText(/되돌릴 수 없습니다. 문서와 지식베이스는 그대로 남습니다/u),
    ).toBeTruthy();
    const remove = within(dialog).getByRole("button", { name: "평가 세트 삭제" });
    // 함께 삭제되는 것을 읽어야 누를 수 있다.
    await waitFor(() => {
      expect(remove).toHaveProperty("disabled", false);
    });
    await user.click(remove);

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    await waitFor(() => {
      expect(screen.queryByRole("link", { name: "사내 규정 질의" })).toBeNull();
    });
    expect(server.calls.map((call) => call.method)).toEqual(["DELETE"]);
  });

  test("삭제가 실패하면 창 안에 알린다", async () => {
    open();
    network.use(
      http.delete(api("/admin/evaluation-sets/:set_id"), () =>
        HttpResponse.json(problem("evaluation_set_not_found", "세트가 없습니다", 404), {
          status: 404,
        }),
      ),
    );
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "사내 규정 질의 동작" }));
    await user.click(screen.getByRole("menuitem", { name: "평가 세트 삭제" }));
    const dialog = screen.getByRole("dialog");
    const remove = within(dialog).getByRole("button", { name: "평가 세트 삭제" });
    // 함께 삭제되는 것을 읽어야 누를 수 있다.
    await waitFor(() => {
      expect(remove).toHaveProperty("disabled", false);
    });
    await user.click(remove);

    expect(await within(dialog).findByText("평가 세트를 찾을 수 없습니다.")).toBeTruthy();
  });
});
