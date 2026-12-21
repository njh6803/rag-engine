// 대시보드 화면(`/`, admin 명세 "화면", 티켓 13). 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다. 숫자 카드, 수집 대기의 합, 검색이
// 없을 때의 말, 원천 표, 색인 칸, 첫 설치의 안내, 읽는 중과 읽지 못함의 갈래, 30초 주기와 새로 고침을 본다.

import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, test, vi } from "vitest";
import type { BackupWarning } from "../../api/dashboard";
import {
  aBackupStatus,
  aBackupWarning,
  aDashboard,
  aKnowledgeBase,
  anEmptyDashboard,
} from "../../testing/dashboard";
import { serveDashboard } from "../../testing/dashboardServer";
import { aKnowledgeBaseId } from "../../testing/ids";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn } from "../../testing/session";
import { aPushSource, aRecord, aSource, at } from "../../testing/sources";
import { DashboardPage } from "./DashboardPage";

function card(label: string): HTMLElement {
  const numbers = screen.getByRole("region", { name: "숫자" });
  const holder = within(numbers).getByText(label).parentElement;
  if (holder === null) {
    throw new Error(`${label} 카드가 없다`);
  }
  return holder;
}

function rowOf(name: string): HTMLElement {
  const table = screen.getByRole("table", { name: "원천" });
  const row = within(table).getByRole("link", { name }).closest("tr");
  if (row === null) {
    throw new Error(`${name} 의 줄이 없다`);
  }
  return row;
}

const SCENE = [
  aSource({
    name: "nas-manuals",
    last_sync: aRecord({ status: "failed", failure_code: "source_unreadable" }),
  }),
  aSource({
    name: "nas-handbook",
    schedule: "0 */6 * * *",
    next_run_at: at(11, 27, 0, 0),
    last_sync: aRecord({ status: "running", started_at: at(11, 26, 19, 26), finished_at: null }),
  }),
  aSource({
    name: "nas-policies",
    schedule: "0 3 * * 1",
    paused: true,
    next_run_at: null,
    last_sync: aRecord({ started_at: at(11, 23, 3, 0), finished_at: at(11, 23, 3, 1) }),
  }),
  aPushSource("groupware-push"),
  aPushSource("upload", 12),
];

describe("숫자 카드", () => {
  test("문서와 조각의 수를 천 단위로 끊어 보인다", async () => {
    signedIn();
    serveDashboard({ sources: SCENE });

    renderPage(<DashboardPage />);

    await screen.findByRole("region", { name: "숫자" });
    expect(within(card("문서")).getByText("1,284")).toBeTruthy();
    expect(within(card("조각")).getByText("18,902")).toBeTruthy();
  });

  test("수집 대기는 대기와 수집 중의 합이고 문서 화면으로 가는 링크다", async () => {
    signedIn();
    serveDashboard({
      dashboard: aDashboard({
        documents: {
          total: 10,
          waiting: 1,
          ingesting: 2,
          indexed: 7,
          no_knowledge_base: 0,
          skipped: 0,
          failed: 0,
        },
      }),
    });

    renderPage(<DashboardPage />);

    const link = await screen.findByRole("link", { name: "수집 대기 문서 3 건 보기" });
    expect(link.textContent).toBe("3");
    expect(link.getAttribute("href")).toBe("/documents");
  });

  test("실패한 문서가 있으면 문서 화면으로 가는 링크이고 없으면 0만 보인다", async () => {
    signedIn();
    serveDashboard();

    renderPage(<DashboardPage />);

    expect(await screen.findByRole("link", { name: "실패한 문서 2 건 보기" })).toBeTruthy();
  });

  test("지식베이스 없음인 문서가 있으면 그 수가 문서 화면으로 가는 링크다", async () => {
    signedIn();
    serveDashboard({
      dashboard: aDashboard({
        documents: {
          total: 14,
          waiting: 0,
          ingesting: 0,
          indexed: 2,
          no_knowledge_base: 12,
          skipped: 0,
          failed: 0,
        },
      }),
    });

    renderPage(<DashboardPage />);

    const link = await screen.findByRole("link", { name: "지식베이스 없음 문서 12 건 보기" });
    expect(link.textContent).toBe("12");
    expect(link.getAttribute("href")).toBe("/documents");
  });

  test("지식베이스 없음인 문서가 없으면 그 카드는 링크 없이 0만 보인다", async () => {
    signedIn();
    serveDashboard();

    renderPage(<DashboardPage />);

    await screen.findByRole("region", { name: "숫자" });
    expect(within(card("지식베이스 없음")).getByText("0")).toBeTruthy();
    expect(screen.queryByRole("link", { name: /지식베이스 없음 문서/ })).toBeNull();
  });

  test("수집 대기도 실패도 없으면 링크 없이 0만 보인다", async () => {
    signedIn();
    serveDashboard({
      dashboard: aDashboard({
        documents: {
          total: 10,
          waiting: 0,
          ingesting: 0,
          indexed: 10,
          no_knowledge_base: 0,
          skipped: 0,
          failed: 0,
        },
      }),
    });

    renderPage(<DashboardPage />);

    await screen.findByRole("region", { name: "숫자" });
    expect(within(card("수집 대기")).getByText("0")).toBeTruthy();
    expect(within(card("실패")).getByText("0")).toBeTruthy();
    expect(screen.queryByRole("link", { name: /문서 .* 건 보기/ })).toBeNull();
  });

  test("검색 지연은 가운데값과 느린 쪽을 밀리초로 보인다", async () => {
    signedIn();
    serveDashboard();

    renderPage(<DashboardPage />);

    await screen.findByRole("region", { name: "숫자" });
    const latency = within(card("최근 검색 지연"));
    expect(latency.getByText("182ms")).toBeTruthy();
    expect(latency.getByText("가운데값")).toBeTruthy();
    expect(latency.getByText("640ms")).toBeTruthy();
    expect(latency.getByText("느린 쪽")).toBeTruthy();
    expect(latency.getByText("최근 24시간, 검색 340건")).toBeTruthy();
  });

  test("검색이 한 건도 없으면 최근 24시간 검색 없음이라고 쓴다", async () => {
    signedIn();
    serveDashboard({
      dashboard: aDashboard({
        search_latency: { window_hours: 24, count: 0, p50_ms: null, p95_ms: null },
      }),
    });

    renderPage(<DashboardPage />);

    await screen.findByRole("region", { name: "숫자" });
    expect(within(card("최근 검색 지연")).getByText("최근 24시간 검색 없음")).toBeTruthy();
    expect(screen.queryByText("가운데값")).toBeNull();
  });
});

describe("원천 표", () => {
  test("머리 칸 넷과 원천마다 한 줄이 선다", async () => {
    signedIn();
    serveDashboard({ sources: SCENE });

    renderPage(<DashboardPage />);

    const table = await screen.findByRole("table", { name: "원천" });
    const heads = within(table)
      .getAllByRole("columnheader")
      .map((head) => head.textContent);
    expect(heads).toEqual(["이름", "종류", "마지막 동기화", "다음 실행"]);
    expect(within(table).getAllByRole("row")).toHaveLength(1 + SCENE.length);
  });

  test("가져오는 원천은 마지막 동기화의 결과와 다음 실행을 보인다", async () => {
    signedIn();
    serveDashboard({ sources: SCENE });

    renderPage(<DashboardPage />);
    await screen.findByRole("table", { name: "원천" });

    const manuals = within(rowOf("nas-manuals"));
    expect(manuals.getByText("서버 폴더")).toBeTruthy();
    expect(manuals.getByText("실패")).toBeTruthy();
    expect(manuals.getByText("11-26 17:36")).toBeTruthy();
    expect(manuals.getByText("11-27 02:00")).toBeTruthy();
    const policies = within(rowOf("nas-policies"));
    expect(policies.getByText("성공")).toBeTruthy();
    expect(policies.getByText("일시 중지")).toBeTruthy();
  });

  test("돌고 있는 동기화는 몇 분째인지 보인다", async () => {
    signedIn();
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2026, 10, 26, 19, 38, 30));
    serveDashboard({ sources: SCENE });

    renderPage(<DashboardPage />);
    await screen.findByRole("table", { name: "원천" });

    expect(within(rowOf("nas-handbook")).getByText("동기화 중")).toBeTruthy();
    expect(within(rowOf("nas-handbook")).getByText("12분째")).toBeTruthy();
    vi.useRealTimers();
  });

  test("밀어 넣는 원천은 일정 없음이 서고 이름은 그 원천의 화면으로 가는 링크다", async () => {
    signedIn();
    serveDashboard({ sources: SCENE });

    renderPage(<DashboardPage />);
    await screen.findByRole("table", { name: "원천" });

    const push = within(rowOf("groupware-push"));
    expect(push.getByText("수집 API")).toBeTruthy();
    expect(push.getAllByText("일정 없음")).toHaveLength(2);
    expect(within(rowOf("upload")).getByText("파일 올리기")).toBeTruthy();
    expect(push.getByRole("link").getAttribute("href")).toBe("/sources/groupware-push");
  });

  test("지운 원천은 표에 없다", async () => {
    signedIn();
    serveDashboard({
      sources: [aSource(), aSource({ name: "nas-archive", deleted_at: at(11, 12, 9, 0) })],
    });

    renderPage(<DashboardPage />);
    await screen.findByRole("table", { name: "원천" });

    expect(screen.queryByRole("link", { name: "nas-archive" })).toBeNull();
    expect(screen.getByRole("link", { name: "nas-manuals" })).toBeTruthy();
  });

  test("원천이 하나도 없으면 그렇게 알린다", async () => {
    signedIn();
    serveDashboard({ sources: [] });

    renderPage(<DashboardPage />);

    expect(await screen.findByText("아직 원천이 없습니다.")).toBeTruthy();
    expect(screen.queryByRole("table", { name: "원천" })).toBeNull();
  });
});

describe("색인 칸", () => {
  test("지식베이스마다 한 줄씩 이름, 현재 색인 버전, 조각 수를 보인다. 이름은 그 지식베이스의 화면으로 가는 링크다", async () => {
    signedIn();
    serveDashboard({
      knowledgeBases: [
        aKnowledgeBase(),
        aKnowledgeBase({ name: "legal", chunk_count: 6210, current_index_version: null }),
      ],
    });

    renderPage(<DashboardPage />);

    const table = await screen.findByRole("table", { name: "색인" });
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(3);
    const first = within(rows[1] ?? table);
    expect(first.getByRole("link", { name: "default" }).getAttribute("href")).toBe(
      `/knowledge-bases/${aKnowledgeBaseId("default")}`,
    );
    expect(first.getByText("기본")).toBeTruthy();
    expect(first.getByText("3")).toBeTruthy();
    expect(first.getByText("18,902")).toBeTruthy();
    const second = within(rows[2] ?? table);
    expect(second.getByRole("link", { name: "legal" }).getAttribute("href")).toBe(
      `/knowledge-bases/${aKnowledgeBaseId("legal")}`,
    );
    expect(second.getByText("아직 없음")).toBeTruthy();
    expect(second.getByText("6,210")).toBeTruthy();
  });

  test("색인 칸 아래에 지식베이스 화면으로 가는 링크가 있다", async () => {
    signedIn();
    serveDashboard();

    renderPage(<DashboardPage />);

    const index = await screen.findByRole("region", { name: "색인" });
    expect(
      within(index).getByRole("link", { name: "지식베이스 화면으로" }).getAttribute("href"),
    ).toBe("/knowledge-bases");
  });

  test("색인 버전을 만드는 중이면 그 진행을 이름 아래에 쓴다", async () => {
    signedIn();
    serveDashboard({
      knowledgeBases: [
        aKnowledgeBase({
          building: {
            index_version_id: "0190f2c1-0000-7000-8000-0000000000d4",
            number: 4,
            total: 1284,
            pending: 1000,
            indexed: 280,
            failed: 4,
          },
        }),
      ],
    });

    renderPage(<DashboardPage />);

    expect(
      await screen.findByText(
        "새 색인 버전을 만드는 중입니다. 문서 1,284건 가운데 284건을 처리했습니다.",
      ),
    ).toBeTruthy();
  });

  test("다시 색인해야 하는 지식베이스의 줄에는 경고 표지가 붙는다", async () => {
    signedIn();
    serveDashboard({
      knowledgeBases: [
        aKnowledgeBase({ reindex_needed: true, reindex_reasons: ["chunker_changed"] }),
      ],
    });

    renderPage(<DashboardPage />);

    const table = await screen.findByRole("table", { name: "색인" });
    expect(within(table).getByRole("img", { name: "재색인 필요" })).toBeTruthy();
  });

  test("현재 색인 버전이 아직 없으면 아직 없음이라고 쓴다", async () => {
    signedIn();
    serveDashboard({
      knowledgeBases: [aKnowledgeBase({ current_index_version: null, chunk_count: 0 })],
    });

    renderPage(<DashboardPage />);

    const table = await screen.findByRole("table", { name: "색인" });
    expect(within(table).getByText("아직 없음")).toBeTruthy();
  });
});

describe("확인 필요 상자의 지식베이스 줄", () => {
  test("검색이 멈춘 지식베이스는 이름과 그 화면으로 가는 링크가 든 경고 줄로 선다", async () => {
    signedIn();
    serveDashboard({
      knowledgeBases: [aKnowledgeBase({ name: "sales", search_blocked: true })],
    });

    renderPage(<DashboardPage />);

    const box = within(await screen.findByRole("region", { name: "확인 필요" }));
    expect(box.getByText("sales 지식베이스의 검색이 멈췄습니다")).toBeTruthy();
    expect(
      box.getByText(
        "최소 점수 기본값이 남아 있는데 설치에 리랭커가 없습니다. 지식베이스 설정에서 최소 점수를 비우면 검색이 돌아옵니다.",
      ),
    ).toBeTruthy();
    expect(box.getByRole("link", { name: "지식베이스 설정으로" }).getAttribute("href")).toBe(
      `/knowledge-bases/${aKnowledgeBaseId("sales")}`,
    );
    expect(box.getByText("1건")).toBeTruthy();
  });

  test("임베딩 모델이 바뀐 지식베이스의 줄에는 그 화면으로 가는 링크가 붙는다", async () => {
    signedIn();
    serveDashboard({
      knowledgeBases: [
        aKnowledgeBase({ reindex_needed: true, reindex_reasons: ["embedding_changed"] }),
      ],
    });

    renderPage(<DashboardPage />);

    const box = within(await screen.findByRole("region", { name: "확인 필요" }));
    expect(box.getByRole("link", { name: "지식베이스 화면으로" }).getAttribute("href")).toBe(
      `/knowledge-bases/${aKnowledgeBaseId("default")}`,
    );
  });

  test("임베딩 모델이 바뀌지 않은 재색인 줄에는 그 링크가 없다", async () => {
    signedIn();
    serveDashboard({ knowledgeBases: [NEEDS_REINDEX_CHUNKER] });

    renderPage(<DashboardPage />);

    const box = within(await screen.findByRole("region", { name: "확인 필요" }));
    expect(box.queryByRole("link", { name: "지식베이스 화면으로" })).toBeNull();
  });

  test("재색인과 검색 멈춤이 겹친 지식베이스는 줄 둘을 세운다", async () => {
    signedIn();
    serveDashboard({
      knowledgeBases: [
        aKnowledgeBase({
          reindex_needed: true,
          reindex_reasons: ["chunker_changed"],
          search_blocked: true,
        }),
      ],
    });

    renderPage(<DashboardPage />);

    const box = within(await screen.findByRole("region", { name: "확인 필요" }));
    expect(box.getByText("default 지식베이스를 다시 색인해야 합니다")).toBeTruthy();
    expect(box.getByText("default 지식베이스의 검색이 멈췄습니다")).toBeTruthy();
    expect(box.getByText("2건")).toBeTruthy();
  });
});

const NEEDS_REINDEX_CHUNKER = aKnowledgeBase({
  reindex_needed: true,
  reindex_reasons: ["chunker_changed"],
});

const BUILDING = {
  index_version_id: "0190f2c1-0000-7000-8000-0000000000d4",
  number: 4,
  total: 18902,
  pending: 6492,
  indexed: 12400,
  failed: 10,
};

const NEEDS_REINDEX = aKnowledgeBase({
  reindex_needed: true,
  reindex_reasons: ["chunker_changed", "tokenizer_changed"],
});

function attention(): HTMLElement {
  return screen.getByRole("region", { name: "확인 필요" });
}

describe("확인 필요 상자", () => {
  test("다시 색인할 까닭이 없으면 상자가 없다", async () => {
    signedIn();
    serveDashboard();

    renderPage(<DashboardPage />);

    await screen.findByRole("region", { name: "색인" });
    expect(screen.queryByRole("region", { name: "확인 필요" })).toBeNull();
  });

  test("다시 색인할 지식베이스는 까닭과 범위와 검색 문장이 든 줄 하나로 선다", async () => {
    signedIn();
    serveDashboard({ knowledgeBases: [NEEDS_REINDEX, aKnowledgeBase({ name: "legal" })] });

    renderPage(<DashboardPage />);

    const box = within(await screen.findByRole("region", { name: "확인 필요" }));
    expect(box.getByText("1건")).toBeTruthy();
    expect(box.getByText("default 지식베이스를 다시 색인해야 합니다")).toBeTruthy();
    expect(
      box.getByText(
        "새 릴리스가 조각 나누기를 바꿨습니다. 새 릴리스가 낱말 분석기를 바꿨습니다. " +
          "문서를 처음부터 다시 색인합니다. 문서가 많으면 오래 걸립니다. " +
          "재색인하는 동안 검색은 지금의 색인 버전 3으로 답합니다.",
      ),
    ).toBeTruthy();
    expect(box.getByRole("button", { name: "재색인 시작" })).toBeTruthy();
    expect(box.getByText("경고:")).toBeTruthy();
  });

  test("낱말 분석기만 바뀌었으면 키워드 토큰만 다시 만든다고 쓴다", async () => {
    signedIn();
    serveDashboard({
      knowledgeBases: [
        aKnowledgeBase({ reindex_needed: true, reindex_reasons: ["tokenizer_changed"] }),
      ],
    });

    renderPage(<DashboardPage />);

    await screen.findByRole("region", { name: "확인 필요" });
    expect(attention().textContent).toContain("조각의 키워드 토큰만 다시 만듭니다.");
  });

  test("현재 색인 버전이 없으면 검색 문장이 없다", async () => {
    signedIn();
    serveDashboard({
      knowledgeBases: [
        aKnowledgeBase({
          current_index_version: null,
          reindex_needed: true,
          reindex_reasons: ["no_current_version"],
        }),
      ],
    });

    renderPage(<DashboardPage />);

    await screen.findByRole("region", { name: "확인 필요" });
    expect(attention().textContent).toContain("아직 색인 버전이 없습니다.");
    expect(attention().textContent).not.toContain("재색인하는 동안 검색은");
  });

  test("지식베이스마다 줄이 서고 건수를 센다", async () => {
    signedIn();
    serveDashboard({
      knowledgeBases: [
        NEEDS_REINDEX,
        aKnowledgeBase({
          name: "legal",
          reindex_needed: true,
          reindex_reasons: ["schema_changed"],
        }),
      ],
    });

    renderPage(<DashboardPage />);

    const box = within(await screen.findByRole("region", { name: "확인 필요" }));
    expect(box.getByText("2건")).toBeTruthy();
    expect(box.getAllByRole("listitem")).toHaveLength(2);
    expect(box.getAllByRole("button", { name: "재색인 시작" })).toHaveLength(2);
  });

  test("문서가 하나도 없는 첫 설치에서도 서고 숫자 카드는 그대로 없다", async () => {
    signedIn();
    serveDashboard({ dashboard: anEmptyDashboard(), knowledgeBases: [NEEDS_REINDEX] });

    renderPage(<DashboardPage />);

    await screen.findByRole("region", { name: "확인 필요" });
    expect(screen.getByText("아직 문서가 없습니다. 파일을 올리거나 원천을 만드세요.")).toBeTruthy();
    expect(screen.queryByRole("region", { name: "숫자" })).toBeNull();
  });

  test("재색인 시작을 누르면 요청하는 동안 단추가 막히고 성공하면 진행 줄로 바뀐다", async () => {
    signedIn();
    let started = false;
    let release: () => void = () => undefined;
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    serveDashboard();
    network.use(
      http.get(api("/admin/knowledge-bases"), () =>
        HttpResponse.json({
          knowledge_bases: [
            started ? aKnowledgeBase({ building: BUILDING, reindex_needed: true }) : NEEDS_REINDEX,
          ],
        }),
      ),
      http.post(api(`/admin/knowledge-bases/${NEEDS_REINDEX.id}/reindex`), async () => {
        await held;
        started = true;
        return HttpResponse.json(
          { index_version_id: BUILDING.index_version_id, jobs_enqueued: 18902 },
          { status: 202 },
        );
      }),
    );
    const user = userEvent.setup();
    renderPage(<DashboardPage />);
    await user.click(await screen.findByRole("button", { name: "재색인 시작" }));

    const pending = within(attention()).getByRole("button", { name: "재색인 시작" });
    expect(pending.hasAttribute("disabled")).toBe(true);
    release();

    expect(await screen.findByText("default 지식베이스를 다시 색인하는 중입니다")).toBeTruthy();
    expect(within(attention()).queryByRole("button", { name: "재색인 시작" })).toBeNull();
  });

  test("이미 재색인이 돌고 있어 거절되면 까닭을 알리고 단추를 되살린다", async () => {
    signedIn();
    serveDashboard({ knowledgeBases: [NEEDS_REINDEX] });
    network.use(
      http.post(api(`/admin/knowledge-bases/${NEEDS_REINDEX.id}/reindex`), () =>
        HttpResponse.json(problem("reindex_in_progress", "재색인 중", 409), { status: 409 }),
      ),
    );
    const user = userEvent.setup();
    renderPage(<DashboardPage />);
    await user.click(await screen.findByRole("button", { name: "재색인 시작" }));

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("재색인을 시작하지 못했습니다");
    expect(alert.textContent).toContain("재색인이 아직 끝나지 않았습니다. 끝난 뒤에 다시 하세요.");
    expect(
      within(attention()).getByRole("button", { name: "재색인 시작" }).hasAttribute("disabled"),
    ).toBe(false);
  });

  test("재색인이 도는 지식베이스는 진행 줄과 수와 안내를 보이고 단추는 없다", async () => {
    signedIn();
    serveDashboard({
      knowledgeBases: [aKnowledgeBase({ building: BUILDING, reindex_needed: true })],
    });

    renderPage(<DashboardPage />);

    const box = within(await screen.findByRole("region", { name: "확인 필요" }));
    expect(box.getByText("default 지식베이스를 다시 색인하는 중입니다")).toBeTruthy();
    expect(box.getByRole("progressbar", { name: "재색인 진행" })).toBeTruthy();
    expect(box.getByText("12,410 / 18,902 문서")).toBeTruthy();
    expect(
      box.getByText(
        "색인 버전 4를 만듭니다. 그동안 검색은 색인 버전 3으로 답합니다. 끝나면 이 표시가 사라집니다.",
      ),
    ).toBeTruthy();
    expect(box.queryByRole("button", { name: "재색인 시작" })).toBeNull();
    expect(box.queryByText("경고:")).toBeNull();
  });

  test("거절된 뒤 다음 읽기에서 재색인이 돌고 있으면 옛 실패 알림은 걷힌다", async () => {
    signedIn();
    let running = false;
    serveDashboard();
    network.use(
      http.get(api("/admin/knowledge-bases"), () =>
        HttpResponse.json({
          knowledge_bases: [
            running ? aKnowledgeBase({ building: BUILDING, reindex_needed: true }) : NEEDS_REINDEX,
          ],
        }),
      ),
      http.post(api(`/admin/knowledge-bases/${NEEDS_REINDEX.id}/reindex`), () => {
        // 다른 곳에서 먼저 시작한 재색인이 있어 거절되고, 그 뒤 읽기에는 진행 줄이 선다.
        running = true;
        return HttpResponse.json(problem("reindex_in_progress", "재색인 중", 409), {
          status: 409,
        });
      }),
    );
    const user = userEvent.setup();
    renderPage(<DashboardPage />);
    await user.click(await screen.findByRole("button", { name: "재색인 시작" }));
    await screen.findByRole("alert");

    // 머리의 "새로 고침" 은 30초 주기 읽기와 같은 읽기를 바로 돌린다.
    await user.click(screen.getByRole("button", { name: "새로 고침" }));

    expect(await screen.findByText("default 지식베이스를 다시 색인하는 중입니다")).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();

    // 그 재색인이 끝나 다시 경고 줄로 서도, 누르지 않은 옛 실패 알림은 되살아나지 않는다.
    running = false;
    await user.click(screen.getByRole("button", { name: "새로 고침" }));

    expect(await screen.findByRole("button", { name: "재색인 시작" })).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  test("관리자 단계 계정도 같은 줄과 같은 단추를 본다", async () => {
    signedIn({ tier: "admin" });
    serveDashboard({ knowledgeBases: [NEEDS_REINDEX] });

    renderPage(<DashboardPage />);

    const box = within(await screen.findByRole("region", { name: "확인 필요" }));
    expect(box.getByText("default 지식베이스를 다시 색인해야 합니다")).toBeTruthy();
    expect(box.getByRole("button", { name: "재색인 시작" }).hasAttribute("disabled")).toBe(false);
  });

  test("시스템 관리자 계정도 같은 줄과 같은 단추를 본다", async () => {
    signedIn({ tier: "system_admin" });
    serveDashboard({ knowledgeBases: [NEEDS_REINDEX] });

    renderPage(<DashboardPage />);

    const box = within(await screen.findByRole("region", { name: "확인 필요" }));
    expect(box.getByText("default 지식베이스를 다시 색인해야 합니다")).toBeTruthy();
    expect(box.getByRole("button", { name: "재색인 시작" }).hasAttribute("disabled")).toBe(false);
  });

  test("색인 칸에는 옛 재색인 안내 문단이 없다", async () => {
    signedIn();
    serveDashboard({ knowledgeBases: [NEEDS_REINDEX] });

    renderPage(<DashboardPage />);

    const index = await screen.findByRole("region", { name: "색인" });
    expect(within(index).queryByText(/설정이 바뀌어 지금의 색인 버전과 달라졌습니다/)).toBeNull();
  });
});

const NONE_ENABLED = aBackupWarning({
  kind: "none_enabled",
  schedule_name: null,
  at: null,
  code: null,
});
const MISSED = aBackupWarning({ kind: "missed", code: null, more: 0 });

function withBackup(...warnings: BackupWarning[]) {
  return aDashboard({ backup: aBackupStatus(warnings) });
}

describe("확인 필요 상자의 백업 경고", () => {
  test("경고가 없으면 백업 줄이 없다", async () => {
    signedIn();
    serveDashboard();

    renderPage(<DashboardPage />);

    await screen.findByRole("region", { name: "색인" });
    // 옆 탐색에는 백업 항목이 있으므로 글 전체가 아니라 백업 줄이 서는 확인 필요 상자를 본다.
    expect(screen.queryByRole("region", { name: "확인 필요" })).toBeNull();
    expect(screen.queryByText(/예약 백업/)).toBeNull();
  });

  test("마지막 백업 실패는 서버의 일정 시간대로 쓴 시각과 까닭이 든 위험 줄이다", async () => {
    signedIn();
    serveDashboard({ dashboard: withBackup(aBackupWarning()) });

    renderPage(<DashboardPage />);

    const box = within(await screen.findByRole("region", { name: "확인 필요" }));
    expect(box.getByText("1건")).toBeTruthy();
    expect(box.getByText("가장 최근 예약 백업이 실패했습니다")).toBeTruthy();
    expect(box.getByText("위험:")).toBeTruthy();
    expect(
      box.getByText(
        "12-07 02:00의 daily 예약: 백업 볼륨에 남은 자리가 모자랍니다. " +
          "다음 예약 백업이 성공하면 이 경고가 사라집니다.",
      ),
    ).toBeTruthy();
  });

  test("예약이 여럿이면 실패한 예약마다 줄이 선다", async () => {
    signedIn();
    serveDashboard({
      dashboard: withBackup(
        aBackupWarning({ schedule_name: "daily" }),
        aBackupWarning({ schedule_name: "weekly", code: "write_failed" }),
      ),
    });

    renderPage(<DashboardPage />);

    const box = within(await screen.findByRole("region", { name: "확인 필요" }));
    expect(box.getByText("2건")).toBeTruthy();
    expect(box.getAllByText("가장 최근 예약 백업이 실패했습니다")).toHaveLength(2);
    expect(box.getByText(/weekly 예약: 백업 볼륨에 쓰지 못했습니다\./)).toBeTruthy();
  });

  test("제때 시작되지 않음은 밀린 예약 수까지 한 줄로 쓴다", async () => {
    signedIn();
    serveDashboard({ dashboard: withBackup({ ...MISSED, more: 2 }) });

    renderPage(<DashboardPage />);

    const box = within(await screen.findByRole("region", { name: "확인 필요" }));
    expect(box.getByText("예약 백업이 제때 생성되지 않았습니다")).toBeTruthy();
    expect(
      box.getByText(
        "12-07 02:00의 daily 예약: 백업이 시작되지 않았습니다. 작업자가 떠 있는지 확인하세요. " +
          "밀린 예약이 2개 더 있습니다.",
      ),
    ).toBeTruthy();
  });

  test("켜진 예약이 없으면 경고 줄이고 첫 설치에서도 선다", async () => {
    signedIn();
    serveDashboard({ dashboard: anEmptyDashboard() });

    renderPage(<DashboardPage />);

    const box = within(await screen.findByRole("region", { name: "확인 필요" }));
    expect(box.getByText("켜진 백업 예약이 없습니다")).toBeTruthy();
    expect(box.getByText("경고:")).toBeTruthy();
    expect(
      box.getByText("예약이 없거나 모두 꺼져 있어 백업이 저절로 생성되지 않습니다."),
    ).toBeTruthy();
    expect(screen.getByText("아직 문서가 없습니다. 파일을 올리거나 원천을 만드세요.")).toBeTruthy();
  });

  test("백업 줄이 재색인 줄 위에 서고 건수는 둘을 합친다", async () => {
    signedIn();
    serveDashboard({
      dashboard: withBackup(aBackupWarning(), MISSED, NONE_ENABLED),
      knowledgeBases: [NEEDS_REINDEX],
    });

    renderPage(<DashboardPage />);

    const box = within(await screen.findByRole("region", { name: "확인 필요" }));
    expect(box.getByText("4건")).toBeTruthy();
    const titles = box.getAllByRole("listitem").map((item) => item.textContent);
    expect(titles).toHaveLength(4);
    expect(titles[0]).toContain("가장 최근 예약 백업이 실패했습니다");
    expect(titles[1]).toContain("예약 백업이 제때 생성되지 않았습니다");
    expect(titles[2]).toContain("켜진 백업 예약이 없습니다");
    expect(titles[3]).toContain("default 지식베이스를 다시 색인해야 합니다");
  });

  test("지식베이스 목록을 아직 읽지 못해도 백업 경고는 선다", async () => {
    signedIn();
    serveDashboard({ dashboard: withBackup(aBackupWarning()) });
    network.use(
      http.get(api("/admin/knowledge-bases"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );

    renderPage(<DashboardPage />);

    const box = within(await screen.findByRole("region", { name: "확인 필요" }));
    expect(box.getByText("가장 최근 예약 백업이 실패했습니다")).toBeTruthy();
  });

  test("시스템 관리자에게는 백업 화면으로 가는 링크가 선다", async () => {
    signedIn({ tier: "system_admin" });
    serveDashboard({ dashboard: withBackup(aBackupWarning(), NONE_ENABLED) });

    renderPage(<DashboardPage />);

    const box = within(await screen.findByRole("region", { name: "확인 필요" }));
    const links = box.getAllByRole("link", { name: "백업 화면으로" });
    expect(links).toHaveLength(2);
    expect(links[0]?.getAttribute("href")).toBe("/backups");
    expect(box.queryByText(/시스템 관리자에게 알리세요/)).toBeNull();
  });

  test("관리자 단계 계정에게는 링크 대신 시스템 관리자에게 알리라는 안내가 선다", async () => {
    signedIn({ tier: "admin" });
    serveDashboard({ dashboard: withBackup(aBackupWarning()) });

    renderPage(<DashboardPage />);

    const box = within(await screen.findByRole("region", { name: "확인 필요" }));
    expect(box.getByText("가장 최근 예약 백업이 실패했습니다")).toBeTruthy();
    expect(
      box.getByText("백업은 시스템 관리자가 다룹니다. 시스템 관리자에게 알리세요."),
    ).toBeTruthy();
    expect(box.queryByRole("link", { name: "백업 화면으로" })).toBeNull();
  });
});

describe("머리", () => {
  test("30초마다 새로 읽는다는 말과 읽은 때를 보이고 탐색의 대시보드 줄이 현재 쪽이다", async () => {
    signedIn();
    serveDashboard();

    renderPage(<DashboardPage />);

    expect(
      await screen.findByText(/30초마다 새로 읽습니다\. \d\d:\d\d에 읽었습니다\./),
    ).toBeTruthy();
    const nav = screen.getByRole("navigation", { name: "관리자 페이지" });
    expect(within(nav).getByRole("link", { name: "대시보드" }).getAttribute("aria-current")).toBe(
      "page",
    );
  });
});

describe("첫 설치", () => {
  test("문서가 하나도 없으면 숫자와 표 대신 시작 안내를 보인다", async () => {
    signedIn();
    serveDashboard({ dashboard: anEmptyDashboard(), sources: SCENE });

    renderPage(<DashboardPage />);

    expect(
      await screen.findByText("아직 문서가 없습니다. 파일을 올리거나 원천을 만드세요."),
    ).toBeTruthy();
    expect(screen.getByRole("link", { name: "파일 올리기" }).getAttribute("href")).toBe(
      "/documents",
    );
    expect(screen.getByRole("link", { name: "원천 보기" }).getAttribute("href")).toBe("/sources");
    expect(screen.queryByRole("region", { name: "숫자" })).toBeNull();
    expect(screen.queryByRole("table", { name: "원천" })).toBeNull();
  });
});

describe("읽는 동안과 읽은 뒤의 갈래", () => {
  test("읽는 동안에는 읽는 중을 보이고 숫자는 없다", async () => {
    signedIn();
    let release: () => void = () => undefined;
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    serveDashboard();
    network.use(
      http.get(api("/admin/dashboard"), async () => {
        await held;
        return HttpResponse.json(aDashboard());
      }),
    );

    renderPage(<DashboardPage />);

    expect(await screen.findByRole("progressbar", { name: "대시보드를 읽는 중" })).toBeTruthy();
    expect(screen.queryByRole("region", { name: "숫자" })).toBeNull();
    release();
    expect(await screen.findByRole("region", { name: "숫자" })).toBeTruthy();
  });

  test("한 번도 읽지 못한 채 실패하면 까닭을 알리고 숫자는 없다", async () => {
    signedIn();
    serveDashboard();
    network.use(
      http.get(api("/admin/dashboard"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );

    renderPage(<DashboardPage />);

    const alert = await screen.findByRole("status");
    expect(alert.textContent).toContain("값을 새로 읽지 못했습니다");
    expect(alert.textContent).toContain("서버에 문제가 생겼습니다.");
    expect(screen.queryByRole("region", { name: "숫자" })).toBeNull();
    expect(screen.queryByRole("progressbar")).toBeNull();
  });

  test("읽은 뒤에 실패하면 마지막 값을 둔 채 알림을 보인다", async () => {
    signedIn();
    serveDashboard({ sources: SCENE });
    const user = userEvent.setup();
    renderPage(<DashboardPage />);
    await screen.findByRole("region", { name: "숫자" });
    network.use(
      http.get(api("/admin/dashboard"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );

    await user.click(screen.getByRole("button", { name: "새로 고침" }));

    const alert = await screen.findByRole("status");
    expect(alert.textContent).toContain("아래는");
    expect(within(card("문서")).getByText("1,284")).toBeTruthy();
    expect(screen.getByRole("table", { name: "원천" })).toBeTruthy();
  });
});

describe("다시 읽는 주기", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  async function elapse(ms: number): Promise<void> {
    await act(async () => {
      await vi.advanceTimersByTimeAsync(ms);
    });
  }

  test("돌고 있는 동기화가 있어도 5초에는 읽지 않고 30초마다 읽는다", async () => {
    vi.useFakeTimers({
      toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval", "Date"],
    });
    signedIn();
    const server = serveDashboard({ sources: SCENE });
    renderPage(<DashboardPage />);
    await elapse(100);
    const first = server.reads();

    await elapse(5_000);
    expect(server.reads()).toBe(first);

    await elapse(26_000);
    expect(server.reads()).toBe(first + 1);
  });

  test("집계를 읽지 못해도 원천을 새로 읽으면 돌고 있는 동기화의 경과 시간이 늘어난다", async () => {
    vi.useFakeTimers({
      toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval", "Date"],
    });
    vi.setSystemTime(new Date(2026, 10, 26, 19, 38, 30));
    signedIn();
    serveDashboard({ sources: SCENE });
    renderPage(<DashboardPage />);
    await elapse(100);
    expect(within(rowOf("nas-handbook")).getByText("12분째")).toBeTruthy();
    network.use(
      http.get(api("/admin/dashboard"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );

    // 가짜 시계로 한 번에 넘기면 응답을 받는 실제 비동기 처리가 그 사이에 끝나지 않는다. 시계를 먼저 넘기고 "새로 고침"으로
    // 원천을 읽게 한 뒤, 그 읽기가 끝나 표에 반영되기를 기다린다.
    await elapse(300_000);
    act(() => {
      screen.getByRole("button", { name: "새로 고침" }).click();
    });

    await vi.waitFor(() => {
      expect(within(rowOf("nas-handbook")).getByText("17분째")).toBeTruthy();
    });
  });

  test("새로 고침을 누르면 바로 다시 읽는다", async () => {
    signedIn();
    const server = serveDashboard();
    const user = userEvent.setup();
    renderPage(<DashboardPage />);
    await screen.findByRole("region", { name: "숫자" });
    const before = server.reads();

    await user.click(screen.getByRole("button", { name: "새로 고침" }));

    await expect.poll(() => server.reads()).toBeGreaterThan(before);
  });
});
