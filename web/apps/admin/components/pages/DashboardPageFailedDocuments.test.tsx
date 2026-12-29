// 대시보드 "확인 필요" 상자의 실패한 문서 줄(qdrant-search 티켓 06, 그려 둔 보드 8a, 8b, 10a). 줄의 글과 까닭과 자리, "모두 다시 수집"
// 단추가 요청이 가는 동안 꺼지는 것과 끝난 뒤의 글 셋을 본다. 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다.

import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, test } from "vitest";
import type { Dashboard } from "../../api/dashboard";
import {
  aBackupStatus,
  aBackupWarning,
  aDashboard,
  aKnowledgeBase,
  someFailedDocuments,
} from "../../testing/dashboard";
import { serveDashboard } from "../../testing/dashboardServer";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { aLastReindex, anIndexVersion } from "../../testing/reindexHistory";
import { signedIn } from "../../testing/session";
import { DashboardPage } from "./DashboardPage";

const UNAVAILABLE = "임베딩 서버에 닿지 못했습니다. 서버가 돌고 있는지 확인하세요.";
const UNPARSED = "문서를 읽지 못했습니다. 파일이 깨졌거나 읽을 수 없는 모양일 수 있습니다.";

function failing(failed: Partial<Dashboard["failed_documents"]> = {}): Dashboard {
  return aDashboard({ failed_documents: someFailedDocuments(failed) });
}

async function attention() {
  return within(await screen.findByRole("region", { name: "확인 필요" }));
}

/** 실패한 문서 줄 하나. */
async function failedRow(): Promise<HTMLElement> {
  const box = await attention();
  const title = await box.findByText(/^실패한 문서가 .*건 있습니다$/);
  const row = title.closest("li");
  if (row === null) {
    throw new Error("실패한 문서의 줄이 목록의 칸이 아닙니다.");
  }
  return row;
}

/** 숫자를 따로 감싼 문장은 글자가 나뉘어 있어 문장 전체의 글로 찾는다. */
function sentence(row: HTMLElement, text: string) {
  return within(row).getByText(
    (_, element) => element?.tagName === "SPAN" && element.textContent === text,
  );
}

/** 다시 수집 요청에 답한다. 돌려주는 `calls` 는 받은 요청의 수이고 `release` 를 부를 때까지 답을 미룬다. */
function serveReingest(answer: { reingested: number; remaining: number }) {
  let calls = 0;
  let release = () => {};
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  network.use(
    http.post(api("/admin/documents/reingest-failed"), async () => {
      calls += 1;
      await held;
      return HttpResponse.json(answer, { status: 202 });
    }),
  );
  return { calls: () => calls, release };
}

describe("실패한 문서의 줄", () => {
  test("건수와 검색 여부와 까닭과 '문서 보기'와 '모두 다시 수집'이 선다(8a)", async () => {
    signedIn();
    serveDashboard({ dashboard: failing() });

    renderPage(<DashboardPage />);

    const found = await failedRow();
    const row = within(found);
    expect(row.getByText("실패한 문서가 7건 있습니다").textContent).toBe(
      "경고: 실패한 문서가 7건 있습니다",
    );
    expect(row.getByRole("list", { name: "실패한 까닭" }).textContent).toBe(
      `5건${UNAVAILABLE}2건${UNPARSED}`,
    );
    expect(
      sentence(found, "5건은 앞서 만든 조각으로 계속 검색되고, 2건은 검색되지 않습니다."),
    ).toBeTruthy();
    expect(row.getByRole("link", { name: "문서 보기" }).getAttribute("href")).toBe("/documents");
    expect(row.getByRole("button", { name: "모두 다시 수집" })).toBeTruthy();
  });

  test.each([
    {
      name: "모두 검색되면",
      failed: { searchable: 7, not_searchable: 0 },
      text: "7건 모두 앞서 만든 조각으로 계속 검색됩니다.",
    },
    {
      name: "모두 검색되지 않고 까닭이 섞였으면",
      failed: { searchable: 0, not_searchable: 3 },
      text: "3건 모두 검색되지 않습니다.",
    },
    {
      name: "모두 검색되지 않고 모델을 바꾼 재색인 때문이면(8b)",
      failed: { searchable: 0, not_searchable: 3, not_searchable_all_by_model: true },
      text: "3건 모두 검색되지 않습니다. 임베딩 모델을 바꾼 재색인이라 옛 조각을 쓸 수 없습니다.",
    },
    {
      name: "일부만 검색되고 빠진 것이 모두 모델 때문이면",
      failed: { searchable: 1, not_searchable: 2, not_searchable_all_by_model: true },
      text: "1건은 앞서 만든 조각으로 계속 검색되고, 2건은 검색되지 않습니다. 임베딩 모델을 바꾼 재색인이라 옛 조각을 쓸 수 없습니다.",
    },
    {
      name: "수가 많으면 천 단위로 끊어",
      failed: { searchable: 5000, not_searchable: 3000 },
      text: "5,000건은 앞서 만든 조각으로 계속 검색되고, 3,000건은 검색되지 않습니다.",
    },
  ])("$name 그 말을 한다", async ({ failed, text }) => {
    signedIn();
    serveDashboard({ dashboard: failing(failed) });

    renderPage(<DashboardPage />);

    expect(sentence(await failedRow(), text)).toBeTruthy();
  });

  test("까닭이 여섯 가지 이상이면 나머지를 한 줄로 묶고, 모르는 코드는 코드를 보인다", async () => {
    signedIn();
    serveDashboard();
    const served = failing({
      searchable: 0,
      not_searchable: 40,
      other_reason_count: 3,
      other_document_count: 12,
    });
    // 화면보다 서버가 먼저 새 코드를 낸 때의 글은 생성 타입에 없어, 가짜 서버가 날 글로 답한다.
    network.use(
      http.get(api("/admin/dashboard"), () =>
        HttpResponse.json({
          ...served,
          failed_documents: {
            ...served.failed_documents,
            reasons: [
              { error_code: "embedding_unavailable", documents: 12 },
              { error_code: "parse_failed", documents: 8 },
              { error_code: "internal_error", documents: 5 },
              { error_code: "parse_timeout", documents: 2 },
              { error_code: "a_new_code", documents: 1 },
            ],
          },
        }),
      ),
    );

    renderPage(<DashboardPage />);

    const lines = within(
      within(await failedRow()).getByRole("list", { name: "실패한 까닭" }),
    ).getAllByRole("listitem");
    expect(lines.map((line) => line.textContent)).toEqual([
      `12건${UNAVAILABLE}`,
      `8건${UNPARSED}`,
      "5건서버에 문제가 생겼습니다. 잠시 뒤에 다시 하세요.",
      "2건문서를 읽는 데 시간이 너무 오래 걸려 멈췄습니다.",
      "1건실패했습니다. 오류 코드: a_new_code",
      "그 밖의 까닭 3가지로 12건",
    ]);
  });

  test("위험 줄 아래에, 다른 경고 줄 위에 선다", async () => {
    signedIn();
    const kept = aKnowledgeBase({
      name: "개발 문서",
      current_index_version: anIndexVersion(2, { status: "current" }),
      reindex_needed: true,
      reindex_reasons: ["chunking_settings_changed"],
      last_reindex: aLastReindex({ outcome: "kept", top_failure_code: "embedding_unavailable" }),
    });
    serveDashboard({
      dashboard: aDashboard({
        failed_documents: someFailedDocuments(),
        backup: aBackupStatus([
          aBackupWarning(),
          aBackupWarning({
            kind: "none_enabled",
            schedule_name: null,
            at: null,
            code: null,
          }),
        ]),
      }),
      knowledgeBases: [kept],
    });

    renderPage(<DashboardPage />);

    const box = await attention();
    await box.findByText("개발 문서 재색인이 실패해 옛 색인을 그대로 씁니다");
    // 까닭의 목록도 목록 칸이라, 상자의 줄은 첫 목록의 바로 아래 칸만 센다.
    const rows = box.getAllByRole("list")[0]?.children ?? [];
    expect([...rows].map((row) => row.textContent)).toEqual([
      expect.stringContaining("가장 최근 예약 백업이 실패했습니다"),
      expect.stringContaining("실패한 문서가 7건 있습니다"),
      expect.stringContaining("개발 문서 재색인이 실패해 옛 색인을 그대로 씁니다"),
      expect.stringContaining("켜진 백업 예약이 없습니다"),
    ]);
    expect(box.getByText("4건")).toBeTruthy();
  });

  test("실패한 문서가 없으면 줄이 서지 않는다", async () => {
    signedIn();
    serveDashboard({ dashboard: aDashboard({ backup: aBackupStatus([aBackupWarning()]) }) });

    renderPage(<DashboardPage />);

    const box = await attention();
    expect(box.getByText("1건")).toBeTruthy();
    expect(box.queryByRole("button", { name: "모두 다시 수집" })).toBeNull();
  });
});

describe("모두 다시 수집", () => {
  test("요청이 끝날 때까지 단추가 꺼지고 끝나면 건 수를 알리고 집계를 다시 읽는다", async () => {
    signedIn();
    const server = serveDashboard({ dashboard: failing() });
    const reingest = serveReingest({ reingested: 7, remaining: 0 });
    const user = userEvent.setup();
    renderPage(<DashboardPage />);
    const button = within(await failedRow()).getByRole("button", { name: "모두 다시 수집" });
    const readsBefore = server.reads();

    await user.click(button);
    await waitFor(() => {
      expect(button.hasAttribute("disabled")).toBe(true);
    });
    await user.click(button);
    expect(screen.queryByText(/다시 수집합니다/)).toBeNull();

    reingest.release();

    await screen.findByText("실패한 문서 7건을 다시 수집합니다.");
    await waitFor(() => {
      expect(button.hasAttribute("disabled")).toBe(false);
    });
    expect(reingest.calls()).toBe(1);
    await waitFor(() => {
      expect(server.reads()).toBeGreaterThan(readsBefore);
    });
  });

  test.each([
    {
      name: "다시 수집할 문서가 없으면",
      answer: { reingested: 0, remaining: 0 },
      text: "다시 수집할 문서가 없습니다.",
    },
    {
      name: "시간이 모자라 남았으면",
      answer: { reingested: 5000, remaining: 3000 },
      text: "실패한 문서 5,000건을 다시 수집합니다. 3,000건이 남았습니다. 한 번 더 누르세요.",
    },
  ])("$name 그 글을 알린다", async ({ answer, text }) => {
    signedIn();
    serveDashboard({ dashboard: failing() });
    const reingest = serveReingest(answer);
    reingest.release();
    const user = userEvent.setup();
    renderPage(<DashboardPage />);

    await user.click(within(await failedRow()).getByRole("button", { name: "모두 다시 수집" }));

    expect((await screen.findByText(text)).closest('[role="status"]')).not.toBeNull();
    expect(reingest.calls()).toBe(1);
  });

  test("요청이 실패하면 까닭을 알리고 단추를 다시 누를 수 있다", async () => {
    signedIn();
    serveDashboard({ dashboard: failing() });
    network.use(
      http.post(api("/admin/documents/reingest-failed"), () =>
        HttpResponse.json(problem("database_unavailable", "데이터베이스", 503), { status: 503 }),
      ),
    );
    const user = userEvent.setup();
    renderPage(<DashboardPage />);
    const button = within(await failedRow()).getByRole("button", { name: "모두 다시 수집" });

    await user.click(button);

    await waitFor(() => {
      expect(screen.getByRole("alert").textContent).toContain("다시 수집하지 못했습니다");
    });
    expect(screen.getByRole("alert").textContent).toContain("데이터베이스에 닿지 못했습니다.");
    expect(button.hasAttribute("disabled")).toBe(false);
  });

  test("실패한 문서가 없어지면 옛 실패 알림을 지워, 새 실패가 생겨도 되살아나지 않는다", async () => {
    signedIn();
    const served = { dashboard: failing() };
    serveDashboard(served);
    network.use(
      http.post(api("/admin/documents/reingest-failed"), () =>
        HttpResponse.json(problem("database_unavailable", "데이터베이스", 503), { status: 503 }),
      ),
    );
    const user = userEvent.setup();
    renderPage(<DashboardPage />);
    await user.click(within(await failedRow()).getByRole("button", { name: "모두 다시 수집" }));
    await screen.findByText("다시 수집하지 못했습니다");

    served.dashboard = aDashboard();
    await user.click(screen.getByRole("button", { name: "새로 고침" }));
    await waitFor(() => {
      expect(screen.queryByText(/^실패한 문서가 /)).toBeNull();
    });
    served.dashboard = failing();
    await user.click(screen.getByRole("button", { name: "새로 고침" }));
    await failedRow();

    expect(screen.queryByText("다시 수집하지 못했습니다")).toBeNull();
  });
});
