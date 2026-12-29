// 대시보드 "확인 필요" 상자의 재색인 실패 줄(qdrant-search 티켓 04, 그려 둔 보드 4c, 4d). 옛 색인을 그대로 둔 지식베이스의 줄이 서는
// 자리와 글과 단추를 본다. 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다.

import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, test } from "vitest";
import { aBackupStatus, aBackupWarning, aDashboard, aKnowledgeBase } from "../../testing/dashboard";
import { serveDashboard } from "../../testing/dashboardServer";
import { anInstallation } from "../../testing/knowledgeBases";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { aLastReindex, anIndexVersion } from "../../testing/reindexHistory";
import { signedIn } from "../../testing/session";
import { DashboardPage } from "./DashboardPage";

const KEPT = aKnowledgeBase({
  name: "개발 문서",
  current_index_version: anIndexVersion(2, { status: "current" }),
  reindex_needed: true,
  reindex_reasons: ["chunking_settings_changed"],
  last_reindex: aLastReindex({
    number: 3,
    outcome: "kept",
    failed_searchable: 5,
    top_failure_code: "embedding_unavailable",
  }),
});

const MODEL_CHANGED = { ...KEPT, reindex_reasons: ["embedding_changed" as const] };

async function attention() {
  return within(await screen.findByRole("region", { name: "확인 필요" }));
}

describe("옛 색인을 그대로 둔 지식베이스의 줄", () => {
  test("까닭과 답하는 색인 버전과 시작 단추가 서고 다시 색인해야 한다는 줄은 없다(4c)", async () => {
    signedIn();
    serveDashboard({ knowledgeBases: [KEPT] });

    renderPage(<DashboardPage />);

    const box = await attention();
    const title = box.getByText("개발 문서 재색인이 실패해 옛 색인을 그대로 씁니다");
    expect(title.textContent).toBe("경고: 개발 문서 재색인이 실패해 옛 색인을 그대로 씁니다");
    expect(
      box.getByText(
        "새 조각을 만든 문서가 하나도 없습니다. 임베딩 서버에 닿지 못했습니다. 검색은 색인 버전 2로 계속 답합니다. 까닭을 고친 뒤 다시 시작하세요.",
      ),
    ).toBeTruthy();
    expect(box.getByRole("button", { name: "재색인 시작" })).toBeTruthy();
    expect(box.queryByText("개발 문서 지식베이스를 다시 색인해야 합니다")).toBeNull();
    expect(box.getByText("1건")).toBeTruthy();
  });

  test("모델을 바꿨으면 검색되지 않는다는 위험 줄이 백업 위험보다 위에 선다(4d)", async () => {
    signedIn();
    serveDashboard({
      dashboard: aDashboard({ backup: aBackupStatus([aBackupWarning()]) }),
      knowledgeBases: [MODEL_CHANGED],
      installation: anInstallation({ embedding_model: "intfloat/multilingual-e5-large" }),
    });

    renderPage(<DashboardPage />);

    const box = await attention();
    // 백업 경고만으로도 상자가 먼저 선다. 지식베이스 목록은 따로 읽으므로 그 줄을 기다린다.
    await box.findByText("개발 문서 재색인이 실패해 검색되지 않습니다");
    const lines = box.getAllByRole("listitem");
    expect(lines.map((line) => line.textContent)).toEqual([
      expect.stringContaining("위험: 개발 문서 재색인이 실패해 검색되지 않습니다"),
      expect.stringContaining("가장 최근 예약 백업이 실패했습니다"),
    ]);
  });

  test("차원만 다른데 차원이 맞지 않는 실패가 가장 많으면 옛 색인이 답한다는 줄이다(4c)", async () => {
    signedIn();
    serveDashboard({
      knowledgeBases: [
        {
          ...MODEL_CHANGED,
          last_reindex: aLastReindex({
            outcome: "kept",
            failed_searchable: 5,
            top_failure_code: "embedding_dimension_mismatch",
          }),
        },
      ],
      installation: anInstallation({ embedding_dimensions: 768 }),
    });

    renderPage(<DashboardPage />);

    const box = await attention();
    expect(box.getByText("개발 문서 재색인이 실패해 옛 색인을 그대로 씁니다")).toBeTruthy();
    expect(box.queryByText("개발 문서 재색인이 실패해 검색되지 않습니다")).toBeNull();
  });

  test("시작이 거절되면 그 줄이 서 있는 동안 까닭을 알린다", async () => {
    signedIn();
    serveDashboard({ knowledgeBases: [KEPT] });
    network.use(
      http.post(api(`/admin/knowledge-bases/${KEPT.id}/reindex`), () =>
        HttpResponse.json(problem("database_unavailable", "데이터베이스", 503), { status: 503 }),
      ),
    );
    const user = userEvent.setup();
    renderPage(<DashboardPage />);

    await user.click((await attention()).getByRole("button", { name: "재색인 시작" }));

    await waitFor(() => {
      expect(screen.getByRole("alert").textContent).toContain("재색인을 시작하지 못했습니다");
    });
  });
});
