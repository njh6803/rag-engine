// 문서 하나의 화면(`/documents/<식별자>`, admin 16). 머리와 사실 칸, 탭 하나, 파싱 결과의 블록, 조각 목록, 조각을 고르면 그 자리를 칠하고
// 옮기는 것, 두 목록을 나눠 읽는 것, 읽는 중과 조각 없음과 읽지 못함의 상태를 본다. 주 이음매다. 화면을 jsdom 에 그리고 HTTP 만 MSW 가
// 받는다. 어느 질의로 읽었는지는 받은 요청으로 본다.

import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, test, vi } from "vitest";
import type { DocumentRow, SourceRow } from "../../api/documents";
import type { BlockRow, ChunkRow } from "../../api/documents/view";
import { blockRow, chunkRow, documentRow } from "../../testing/documents";
import { aGroupId } from "../../testing/ids";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { scrollIntoView } from "../../testing/scroll";
import { signedIn } from "../../testing/session";
import { aPushSource, aSource } from "../../testing/sources";
import { DocumentPage } from "./DocumentPage";

const DOCUMENT = documentRow({
  id: "0190f2c1-0000-7000-8000-0000000000aa",
  title: "장비 점검 매뉴얼 v4.pdf",
  key: "manuals/점검/장비 점검 매뉴얼 v4.pdf",
  source: "nas-manuals",
  size_bytes: 2_516_582,
});

/** 보드 doc-view 의 장면. 절 둘과 표 하나가 든 블록 여덟 개다. */
const BLOCKS: readonly BlockRow[] = [
  blockRow(0, { kind: "heading", level: 1, text: "3. 점검 주기" }),
  blockRow(1, { kind: "heading", level: 2, text: "3.1 일일 점검" }),
  blockRow(2, { text: "일일 점검은 매일 작업 시작 전에 실시한다." }),
  blockRow(3, { kind: "heading", level: 2, text: "3.2 월간 점검" }),
  blockRow(4, { text: "월간 점검에서는 배전반 온도를 확인한다." }),
  blockRow(5, {
    kind: "table",
    text: "항목 | 기준 | 조치\n배전반 온도 | 60℃ 이하 | 넘으면 부하를 줄이고 보고\n비상 발전기 시동 | 10초 안에 시동 | 늦으면 정비 요청",
  }),
  blockRow(6, { page: 13, text: "연간 점검은 외부 공인 기관에 맡긴다." }),
  blockRow(7, { kind: "list_item", page: 13, text: "점검 결과서는 5년 동안 보관한다." }),
];

const CHUNKS: readonly ChunkRow[] = [
  chunkRow(0, {
    text: "3. 점검 주기 3.1 일일 점검 일일 점검은 매일 작업 시작 전에 실시한다.",
    location: {
      page: 12,
      section: ["3. 점검 주기", "3.1 일일 점검"],
      block_kind: "heading",
      block_range: [0, 2],
    },
  }),
  chunkRow(1, {
    text: "월간 점검에서는 배전반 온도를 확인한다. | 항목 | 기준 | 조치 |",
    location: {
      page: 12,
      section: ["3. 점검 주기", "3.2 월간 점검"],
      block_kind: "table",
      block_range: [3, 5],
    },
  }),
  chunkRow(2, {
    text: "연간 점검은 외부 공인 기관에 맡긴다. 점검 결과서는 5년 동안 보관한다.",
    location: { page: 13, section: [], block_kind: "paragraph", block_range: [6, 7] },
  }),
];

interface Served {
  /** 조각 목록 요청의 질의. 보낸 차례다. */
  readonly chunkQueries: () => URLSearchParams[];
  /** 파싱 결과 요청의 질의. 보낸 차례다. */
  readonly contentQueries: () => URLSearchParams[];
}

interface Content {
  readonly document?: DocumentRow;
  /** 조각 전체. 요청의 `after` 와 `limit` 으로 잘라 준다. */
  readonly chunks?: readonly ChunkRow[];
  /** 블록 전체. 요청의 `start` 와 `limit` 으로 잘라 준다. */
  readonly blocks?: readonly BlockRow[];
  readonly knowledgeBase?: string | null;
  readonly indexVersion?: number | null;
  /** 지우지 않은 원천. 처음 값은 문서의 원천(`nas-manuals`, 폴더 `manuals`) 하나다. */
  readonly sources?: readonly SourceRow[];
}

/** 문서 하나와 그 조각과 파싱 결과에 답한다. 서버처럼 질의의 `after`, `start`, `limit` 으로 자른다. */
function serve({
  document: served = DOCUMENT,
  chunks = CHUNKS,
  blocks = BLOCKS,
  knowledgeBase = "default",
  indexVersion = 3,
  sources = [aSource()],
}: Content = {}): Served {
  const chunkQueries: URLSearchParams[] = [];
  const contentQueries: URLSearchParams[] = [];
  signedIn();
  network.use(
    http.get(api("/admin/documents/:id"), () => HttpResponse.json(served)),
    http.get(api("/admin/sources"), () => HttpResponse.json({ sources })),
    http.get(api("/admin/documents/:id/chunks"), ({ request }) => {
      const query = new URL(request.url).searchParams;
      chunkQueries.push(query);
      const afterText = query.get("after");
      const after = afterText === null ? -1 : Number(afterText);
      const limit = Number(query.get("limit") ?? "50");
      return HttpResponse.json({
        knowledge_base: knowledgeBase,
        index_version: indexVersion,
        chunks: chunks.filter((chunk) => chunk.ordinal > after).slice(0, limit),
        total: chunks.length,
      });
    }),
    http.get(api("/admin/documents/:id/content"), ({ request }) => {
      const query = new URL(request.url).searchParams;
      contentQueries.push(query);
      const start = Number(query.get("start") ?? "0");
      const limit = Number(query.get("limit") ?? "200");
      return HttpResponse.json({
        blocks: blocks.slice(start, start + limit),
        total: blocks.length,
      });
    }),
  );
  return { chunkQueries: () => chunkQueries, contentQueries: () => contentQueries };
}

/** 목록의 n번째. 없으면 시험이 틀린 것이라 던진다(타입 단언 없이 값을 좁힌다). */
function nth<T>(items: readonly T[], index: number): T {
  const item = items[index];
  if (item === undefined) {
    throw new Error(`${String(index)}번째가 없다`);
  }
  return item;
}

function paragraphs(total: number): BlockRow[] {
  return Array.from({ length: total }, (_, ordinal) =>
    blockRow(ordinal, { text: `${String(ordinal)}번 블록의 문단이다.`, page: null }),
  );
}

function render(): void {
  renderPage(<DocumentPage id={DOCUMENT.id} />);
}

/** 조각 목록에서 그 조각 번호(1부터)의 줄. */
async function optionOf(number: number): Promise<HTMLElement> {
  const list = await screen.findByRole("listbox", { name: "조각" });
  const options = within(list).getAllByRole("option");
  const found = options.find((option) => within(option).queryByText(String(number)) !== null);
  if (found === undefined) {
    throw new Error(`조각 ${String(number)} 의 줄이 없다`);
  }
  return found;
}

/** 파싱 결과에서 칠해진 블록들. */
function painted(): HTMLElement[] {
  return Array.from(document.querySelectorAll<HTMLElement>('[aria-current="location"]'));
}

describe("화면의 틀", () => {
  test("탐색의 문서 줄이 현재 쪽이고 문서 목록으로 돌아가는 링크가 있다", async () => {
    serve();

    render();

    const nav = await screen.findByRole("navigation", { name: "관리자 페이지" });
    expect(within(nav).getByRole("link", { name: "문서" }).getAttribute("aria-current")).toBe(
      "page",
    );
    expect((await screen.findByRole("link", { name: "문서 목록" })).getAttribute("href")).toBe(
      "/documents",
    );
  });

  test("제목, 상태 배지, 원천과 키를 보인다", async () => {
    serve();

    render();

    expect(
      await screen.findByRole("heading", { level: 1, name: "장비 점검 매뉴얼 v4.pdf" }),
    ).toBeTruthy();
    expect(screen.getByText("성공")).toBeTruthy();
    const origin = screen.getByText(/^원천 /u);
    expect(within(origin).getByText("nas-manuals")).toBeTruthy();
    expect(within(origin).getByText("manuals/점검/장비 점검 매뉴얼 v4.pdf")).toBeTruthy();
  });

  test("사실 칸에 형식, 크기, 갱신 시각, 검색되는 지식베이스와 색인 버전을 보인다", async () => {
    // 문서의 그룹 이름이 지식베이스 이름과 같으면 글로 찾을 때 겹치므로 다른 이름의 그룹에 둔다.
    serve({ document: { ...DOCUMENT, group: "설비 매뉴얼", group_id: aGroupId("설비 매뉴얼") } });

    render();

    const facts = await screen.findByRole("region", { name: "문서 정보" });
    expect(within(facts).getByText("PDF")).toBeTruthy();
    expect(within(facts).getByText("2.4MB")).toBeTruthy();
    // 지식베이스 이름과 색인 버전은 문서와 다른 읽기로 오므로, 사실 칸이 선 뒤에 늦게 들어올 수 있다.
    expect(await within(facts).findByText("default")).toBeTruthy();
    expect(await within(facts).findByText(/색인 버전 3에서 검색됩니다/u)).toBeTruthy();
    expect(within(facts).getByText(/^\d\d-\d\d \d\d:\d\d$/u)).toBeTruthy();
  });

  test("그룹 칸은 맨 앞에 있고 그 그룹의 화면으로 가는 링크다", async () => {
    serve({
      document: { ...DOCUMENT, group: "설비 매뉴얼", group_id: aGroupId("설비 매뉴얼") },
    });

    render();

    const facts = await screen.findByRole("region", { name: "문서 정보" });
    const link = within(facts).getByRole("link", { name: "설비 매뉴얼" });
    expect(link.getAttribute("href")).toBe(`/groups/${aGroupId("설비 매뉴얼")}`);
    const labels = within(facts)
      .getAllByRole("term")
      .map((term) => term.textContent);
    expect(labels).toEqual(["그룹", "형식", "크기", "갱신", "지식베이스"]);
  });

  test("지식베이스가 없으면 어느 지식베이스에도 들지 않았다고 알린다", async () => {
    serve({ chunks: [], blocks: [], knowledgeBase: null, indexVersion: null });

    render();

    expect(
      await screen.findByText(/어느 지식베이스에도 들지 않아 검색되지 않습니다/u),
    ).toBeTruthy();
  });

  test("조각이 없는 문서는 그 색인 버전에 없어 검색되지 않는다고 알린다", async () => {
    // 조각이 하나도 없는 문서를 읽은 답이다. 서버는 볼 버전이 있으면 조각이 없어도 번호를 채운다.
    serve({
      document: documentRow({
        overall_status: "failed",
        overall_error_code: "parse_timeout",
        indexes: [],
      }),
      chunks: [],
      blocks: [],
    });

    render();

    expect(await screen.findByText(/색인 버전 3에 없어 검색되지 않습니다/u)).toBeTruthy();
    expect(screen.queryByText(/에서 검색됩니다/u)).toBeNull();
  });

  test("왼쪽 칸은 탭이고 처음에는 파싱 결과 탭이 골라져 있다", async () => {
    serve();

    render();

    const tabs = await screen.findByRole("tablist", { name: "문서 보기" });
    const tab = within(tabs).getByRole("tab", { name: "파싱 결과" });
    expect(tab.getAttribute("aria-selected")).toBe("true");
    expect(within(tabs).getAllByRole("tab")).toHaveLength(2);
    expect(within(tabs).getByRole("tab", { name: "원본" }).getAttribute("aria-selected")).toBe(
      "false",
    );
    expect(screen.getByRole("tabpanel", { name: "파싱 결과" })).toBeTruthy();
  });
});

describe("실패와 건너뜀", () => {
  test("실패한 문서는 머리에 실패 배지와 사유를 보인다", async () => {
    serve({
      document: documentRow({
        title: "신규 입사자 안내.hwpx",
        overall_status: "failed",
        overall_error_code: "parse_timeout",
        indexes: [],
      }),
      chunks: [],
      blocks: [],
    });

    render();

    const alert = await screen.findByRole("alert");
    expect(
      within(alert).getByText("문서를 읽는 데 시간이 너무 오래 걸려 멈췄습니다."),
    ).toBeTruthy();
    expect(screen.getByText("실패")).toBeTruthy();
  });

  test("실패했지만 옛 설정으로 검색되는 문서는 사유 아래에 그렇게 쓰고 지식베이스 칸도 옛 설정이라 쓴다", async () => {
    const [index] = documentRow().indexes;
    if (index === undefined) {
      throw new Error("견본 문서에 색인 상태가 없다");
    }
    serve({
      document: documentRow({
        overall_status: "failed",
        overall_error_code: "parse_timeout",
        notice: "old_settings",
        indexes: [{ ...index, status: "failed", old_settings: true }],
      }),
    });

    render();

    const alert = await screen.findByRole("alert");
    expect(
      within(alert).getByText(
        "옛 설정으로 만든 조각으로 계속 검색됩니다. 다시 수집이 성공하면 새 설정으로 만든 조각으로 바뀝니다.",
      ),
    ).toBeTruthy();
    expect(await screen.findByText(/에서 옛 설정으로 검색됩니다/u)).toBeTruthy();
  });

  test("성공한 문서가 옛 설정의 조각으로 검색되면 알림으로 알린다", async () => {
    serve({ document: documentRow({ notice: "old_settings" }) });

    render();

    expect(await screen.findByText("옛 설정으로 검색 중")).toBeTruthy();
    expect(
      screen.getByText(
        "옛 설정으로 만든 조각으로 계속 검색됩니다. 새 설정으로 조각을 만들면 바뀝니다.",
      ),
    ).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  test("건너뛴 문서는 건너뜀 배지와 사유를 보인다", async () => {
    serve({
      document: documentRow({
        overall_status: "skipped",
        skip_reason: "encrypted",
        indexes: [],
      }),
      chunks: [],
      blocks: [],
    });

    render();

    expect(await screen.findByText("암호가 걸려 있습니다")).toBeTruthy();
    expect(screen.getByText("건너뜀")).toBeTruthy();
  });
});

describe("다시 수집", () => {
  const FAILED = documentRow({
    id: DOCUMENT.id,
    title: "신규 입사자 안내.hwpx",
    overall_status: "failed",
    overall_error_code: "parse_timeout",
    indexes: [],
  });
  const WAITING = documentRow({
    id: DOCUMENT.id,
    title: "신규 입사자 안내.hwpx",
    overall_status: "waiting",
    indexes: [],
  });
  const REINGEST = api("/admin/documents/:id/reingest");

  /** 다시 수집 요청에 `answer` 로 답하고, 요청이 간 횟수를 센다. 문서를 읽는 요청의 횟수도 센다. */
  function serveReingest(
    row: DocumentRow,
    answer: () => Response | Promise<Response>,
  ): { readonly posts: () => number; readonly reads: () => number } {
    let posts = 0;
    let reads = 0;
    serve({ document: row, chunks: [], blocks: [] });
    network.use(
      http.get(api("/admin/documents/:id"), () => {
        reads += 1;
        return HttpResponse.json(row);
      }),
      http.post(REINGEST, () => {
        posts += 1;
        return answer();
      }),
    );
    return { posts: () => posts, reads: () => reads };
  }

  test("실패한 문서에는 다시 수집 단추가 보인다", async () => {
    serve({ document: FAILED, chunks: [], blocks: [] });
    render();
    expect(await screen.findByRole("button", { name: "다시 수집" })).toBeTruthy();
  });

  test("건너뛴 문서에도 다시 수집 단추가 보인다", async () => {
    serve({
      document: documentRow({ overall_status: "skipped", skip_reason: "encrypted", indexes: [] }),
      chunks: [],
      blocks: [],
    });
    render();
    expect(await screen.findByRole("button", { name: "다시 수집" })).toBeTruthy();
  });

  test.each([
    ["성공", documentRow({ overall_status: "indexed" })],
    ["대기", documentRow({ overall_status: "waiting", indexes: [] })],
    ["수집 중", documentRow({ overall_status: "ingesting", indexes: [] })],
    [
      "임시 삭제",
      documentRow({ overall_status: "deleted", deleted_at: "2026-11-30T00:00:00", indexes: [] }),
    ],
  ])("%s 문서에는 다시 수집 단추가 없다", async (_name, row) => {
    serve({ document: row, chunks: [], blocks: [] });
    render();
    await screen.findByRole("heading", { level: 1 });
    expect(screen.queryByRole("button", { name: "다시 수집" })).toBeNull();
  });

  test("누르면 요청을 보내고, 다음 읽기를 기다리지 않고 대기 상태를 보인다", async () => {
    const served = serveReingest(FAILED, () =>
      HttpResponse.json(
        { document: WAITING, job_id: "0190f2c1-0000-7000-8000-0000000000bb" },
        { status: 202 },
      ),
    );
    render();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "다시 수집" }));

    expect(await screen.findByText("대기")).toBeTruthy();
    expect(served.posts()).toBe(1);
    // 서버가 돌려준 문서를 바로 그렸으므로 문서를 다시 읽지 않았다(처음 읽은 한 번뿐이다).
    expect(served.reads()).toBe(1);
    // 대기로 바뀌어 실패 알림과 단추가 사라진다.
    expect(screen.queryByRole("button", { name: "다시 수집" })).toBeNull();
    expect(screen.queryByText("수집하지 못했습니다")).toBeNull();
  });

  test("요청이 가는 동안 단추가 막혀 있어 두 번 눌러도 요청은 하나만 간다", async () => {
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    const served = serveReingest(FAILED, async () => {
      await gate;
      return HttpResponse.json(
        { document: WAITING, job_id: "0190f2c1-0000-7000-8000-0000000000bb" },
        { status: 202 },
      );
    });
    render();
    const user = userEvent.setup();
    const button = await screen.findByRole("button", { name: "다시 수집" });
    await user.dblClick(button);
    release();

    expect(await screen.findByText("대기")).toBeTruthy();
    expect(served.posts()).toBe(1);
  });

  test("그사이 상태가 바뀌어 409 가 오면 까닭을 알리고 문서를 다시 읽는다", async () => {
    const served = serveReingest(FAILED, () =>
      HttpResponse.json(problem("document_not_retryable", "다시 수집할 수 없는 문서다", 409), {
        status: 409,
        headers: { "content-type": "application/problem+json" },
      }),
    );
    render();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "다시 수집" }));

    const alerts = await screen.findAllByRole("alert");
    const failure = alerts.find(
      (alert) => within(alert).queryByText("다시 수집하지 못했습니다") !== null,
    );
    if (failure === undefined) {
      throw new Error("다시 수집하지 못했다는 알림이 없다");
    }
    expect(
      within(failure).getByText(/실패하거나 건너뛴 문서만 다시 수집할 수 있습니다/u),
    ).toBeTruthy();
    // 지금의 상태를 보이려고 문서를 다시 읽는다.
    await waitFor(() => {
      expect(served.reads()).toBeGreaterThan(1);
    });
  });

  test("거절된 뒤 다시 읽은 문서가 이미 성공이면 닫을 길 없는 경고를 걷는다", async () => {
    serve({ document: FAILED, chunks: [], blocks: [] });
    let reads = 0;
    network.use(
      http.get(api("/admin/documents/:id"), () => {
        reads += 1;
        return HttpResponse.json(reads === 1 ? FAILED : documentRow({ id: DOCUMENT.id }));
      }),
      http.post(REINGEST, () =>
        HttpResponse.json(problem("document_not_retryable", "다시 수집할 수 없는 문서다", 409), {
          status: 409,
        }),
      ),
    );
    render();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "다시 수집" }));

    await waitFor(() => {
      expect(screen.queryByRole("button", { name: "다시 수집" })).toBeNull();
    });
    expect(screen.getByText("성공")).toBeTruthy();
    expect(screen.queryByText("다시 수집하지 못했습니다")).toBeNull();
  });

  test("서버에 닿지 못해도 다시 수집하지 못했다고 알리고 단추는 남는다", async () => {
    serveReingest(FAILED, () => HttpResponse.error());
    render();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "다시 수집" }));

    expect(await screen.findByText("다시 수집하지 못했습니다")).toBeTruthy();
    expect(screen.getByRole("button", { name: "다시 수집" })).toBeTruthy();
  });
});

describe("파싱 결과", () => {
  test("제목은 수준대로 제목으로, 문단은 문단으로, 목록 항목은 목록으로 그린다", async () => {
    serve();

    render();

    const panel = await screen.findByRole("tabpanel", { name: "파싱 결과" });
    expect(
      await within(panel).findByRole("heading", { level: 2, name: "3. 점검 주기" }),
    ).toBeTruthy();
    expect(within(panel).getByRole("heading", { level: 3, name: "3.1 일일 점검" })).toBeTruthy();
    expect(within(panel).getByText("일일 점검은 매일 작업 시작 전에 실시한다.")).toBeTruthy();
    expect(within(panel).getByRole("listitem")).toBeTruthy();
    expect(within(panel).getByText("점검 결과서는 5년 동안 보관한다.")).toBeTruthy();
  });

  test("제목 수준이 건너뛰어도 화면의 제목 단계는 앞 제목보다 하나씩만 깊어진다", async () => {
    serve({
      blocks: [
        blockRow(0, { kind: "heading", level: 3, text: "깊게 시작한 제목" }),
        blockRow(1, { kind: "heading", level: 5, text: "더 깊은 제목" }),
        blockRow(2, { kind: "heading", level: 1, text: "다시 올라온 제목" }),
      ],
      chunks: [],
    });

    render();

    // 문서 제목이 h1 이라 첫 제목은 h2 이고, 수준 5도 바로 아래인 h3 이며, 수준 1은 h2 로 돌아온다.
    expect(await screen.findByRole("heading", { level: 2, name: "깊게 시작한 제목" })).toBeTruthy();
    expect(screen.getByRole("heading", { level: 3, name: "더 깊은 제목" })).toBeTruthy();
    expect(screen.getByRole("heading", { level: 2, name: "다시 올라온 제목" })).toBeTruthy();
  });

  test("표는 첫 행을 머리로, 칸은 칸으로 그린다", async () => {
    serve();

    render();

    const table = await screen.findByRole("table", { name: "표" });
    expect(
      within(table)
        .getAllByRole("columnheader")
        .map((cell) => cell.textContent),
    ).toEqual(["항목", "기준", "조치"]);
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(3);
    expect(
      within(nth(rows, 1))
        .getAllByRole("cell")
        .map((cell) => cell.textContent),
    ).toEqual(["배전반 온도", "60℃ 이하", "넘으면 부하를 줄이고 보고"]);
  });

  test("쪽이 바뀌는 곳에 쪽 표지를 한 번씩 둔다", async () => {
    serve();

    render();

    const panel = await screen.findByRole("tabpanel", { name: "파싱 결과" });
    await within(panel).findByText("3. 점검 주기");
    expect(within(panel).getAllByText("12쪽")).toHaveLength(1);
    expect(within(panel).getAllByText("13쪽")).toHaveLength(1);
  });

  test("서버가 준 글은 글자로만 그린다", async () => {
    serve({
      blocks: [blockRow(0, { text: "<img src=x onerror=alert(1)>" })],
      chunks: [chunkRow(0, { text: "<img src=y onerror=alert(2)>" })],
    });

    render();

    expect(await screen.findAllByText("<img src=x onerror=alert(1)>")).toHaveLength(1);
    expect(await screen.findByText("<img src=y onerror=alert(2)>")).toBeTruthy();
    expect(document.querySelector("img")).toBeNull();
  });

  test("블록이 한 토막보다 많으면 100개씩 나눠 읽고 다음과 이전으로 넘긴다", async () => {
    const served = serve({ blocks: paragraphs(250), chunks: [] });
    const user = userEvent.setup();
    render();
    const nav = await screen.findByRole("navigation", { name: "파싱 결과 넘기기" });
    expect(within(nav).getByText("1–100")).toBeTruthy();
    expect(within(nav).getByText(/250/u)).toBeTruthy();
    expect(within(nav).getByRole("button", { name: "이전" }).hasAttribute("disabled")).toBe(true);
    expect(served.contentQueries()[0]?.get("start")).toBe("0");
    expect(served.contentQueries()[0]?.get("limit")).toBe("100");

    await user.click(within(nav).getByRole("button", { name: "다음" }));

    expect(await screen.findByText("100번 블록의 문단이다.")).toBeTruthy();
    expect(served.contentQueries().at(-1)?.get("start")).toBe("100");
    expect(screen.getByRole("navigation", { name: "파싱 결과 넘기기" }).textContent).toContain(
      "101–200",
    );

    await user.click(screen.getByRole("button", { name: "이전" }));

    expect(await screen.findByText("0번 블록의 문단이다.")).toBeTruthy();
  });
});

describe("조각 목록", () => {
  test("조각마다 번호, 근거 위치 한 줄, 글을 보이고 머리에 전체 수를 쓴다", async () => {
    serve();

    render();

    expect(await screen.findByRole("heading", { level: 2, name: "조각 3" })).toBeTruthy();
    const list = screen.getByRole("listbox", { name: "조각" });
    const options = within(list).getAllByRole("option");
    expect(options).toHaveLength(3);
    const second = nth(options, 1);
    expect(within(second).getByText("2")).toBeTruthy();
    expect(within(second).getByText("12쪽, 3. 점검 주기 > 3.2 월간 점검, 표")).toBeTruthy();
    expect(
      within(second).getByText("월간 점검에서는 배전반 온도를 확인한다. | 항목 | 기준 | 조치 |"),
    ).toBeTruthy();
    // 절이 없고 첫 블록이 문단이면 근거 위치는 쪽만 보인다.
    expect(within(nth(options, 2)).getByText("13쪽")).toBeTruthy();
  });

  test("처음에는 아무 조각도 고르지 않았고 파싱 결과에 칠한 자리가 없다", async () => {
    serve();

    render();

    const list = await screen.findByRole("listbox", { name: "조각" });
    for (const option of within(list).getAllByRole("option")) {
      expect(option.getAttribute("aria-selected")).toBe("false");
    }
    await screen.findByText("3. 점검 주기");
    expect(painted()).toHaveLength(0);
  });

  test("조각을 지식베이스를 비운 채 첫 쪽 20개로 읽는다", async () => {
    const served = serve();

    render();
    await screen.findByRole("listbox", { name: "조각" });

    const query = served.chunkQueries()[0];
    expect(query?.get("limit")).toBe("20");
    expect(query?.has("after")).toBe(false);
    expect(query?.has("knowledge_base")).toBe(false);
  });

  test("스무 개를 넘으면 마지막 조각 다음부터 읽어 다음 쪽을 보이고 이전으로 돌아온다", async () => {
    const many = Array.from({ length: 25 }, (_, ordinal) => chunkRow(ordinal));
    const served = serve({ chunks: many });
    const user = userEvent.setup();
    render();
    const nav = await screen.findByRole("navigation", { name: "조각 쪽 넘기기" });
    expect(within(nav).getByText("1–20")).toBeTruthy();
    expect(within(nav).getByText(/25/u)).toBeTruthy();
    expect(within(nav).getByRole("button", { name: "이전" }).hasAttribute("disabled")).toBe(true);

    await user.click(within(nav).getByRole("button", { name: "다음" }));

    await waitFor(() => {
      expect(served.chunkQueries().at(-1)?.get("after")).toBe("19");
    });
    expect(await screen.findByText("21–25")).toBeTruthy();
    expect(
      within(screen.getByRole("navigation", { name: "조각 쪽 넘기기" }))
        .getByRole("button", { name: "다음" })
        .hasAttribute("disabled"),
    ).toBe(true);

    await user.click(screen.getByRole("button", { name: "이전" }));

    expect(await screen.findByText("1–20")).toBeTruthy();
  });
});

describe("조각을 고르면", () => {
  test("그 조각이 덮는 블록을 칠하고 조각 번호 표지를 붙인다", async () => {
    const user = userEvent.setup();
    serve();
    render();
    await screen.findByText("3.2 월간 점검");

    await user.click(await optionOf(2));

    expect((await optionOf(2)).getAttribute("aria-selected")).toBe("true");
    expect((await optionOf(1)).getAttribute("aria-selected")).toBe("false");
    // 블록 3, 4, 5(제목, 문단, 표)가 칠해지고 다른 블록은 칠하지 않는다.
    expect(painted()).toHaveLength(3);
    expect(painted().map((block) => block.textContent)).toEqual([
      expect.stringContaining("3.2 월간 점검"),
      expect.stringContaining("월간 점검에서는 배전반 온도를 확인한다."),
      expect.stringContaining("배전반 온도"),
    ]);
    // 표지는 칠한 블록 가운데 첫 블록에만 붙는다.
    expect(within(nth(painted(), 0)).getByText("조각 2")).toBeTruthy();
    expect(within(nth(painted(), 1)).queryByText("조각 2")).toBeNull();
    expect(within(nth(painted(), 2)).queryByText("조각 2")).toBeNull();
  });

  test("칠한 자리로 파싱 결과를 옮긴다", async () => {
    const user = userEvent.setup();
    serve();
    render();
    await screen.findByText("3.2 월간 점검");
    scrollIntoView.mockClear();

    await user.click(await optionOf(2));

    await waitFor(() => {
      expect(scrollIntoView).toHaveBeenCalledTimes(1);
    });
    expect(scrollIntoView.mock.contexts[0]).toBe(nth(painted(), 0));
  });

  test("다른 조각을 고르면 칠이 옮겨 간다", async () => {
    const user = userEvent.setup();
    serve();
    render();
    await screen.findByText("3.2 월간 점검");

    await user.click(await optionOf(2));
    await user.click(await optionOf(3));

    expect(painted()).toHaveLength(2);
    expect(painted().map((block) => block.textContent)).toEqual([
      expect.stringContaining("연간 점검은 외부 공인 기관에 맡긴다."),
      expect.stringContaining("점검 결과서는 5년 동안 보관한다."),
    ]);
    expect(within(nth(painted(), 0)).getByText("조각 3")).toBeTruthy();
    expect(within(nth(painted(), 1)).queryByText("조각 3")).toBeNull();
  });

  test("키보드로도 고른다", async () => {
    const user = userEvent.setup();
    serve();
    render();
    await screen.findByText("3.2 월간 점검");
    (await optionOf(2)).focus();

    await user.keyboard("{Enter}");

    expect(painted()).toHaveLength(3);
  });

  test("지금 읽은 토막 밖의 조각을 고르면 그 블록이 든 토막으로 옮겨 칠한다", async () => {
    const far = chunkRow(0, {
      text: "멀리 있는 조각의 글이다.",
      location: { page: null, section: [], block_kind: "paragraph", block_range: [150, 152] },
    });
    const served = serve({ blocks: paragraphs(250), chunks: [far] });
    const user = userEvent.setup();
    render();
    await screen.findByText("0번 블록의 문단이다.");

    await user.click(await optionOf(1));

    // 그 블록 앞 열 개부터 읽어, 칠한 자리가 토막의 첫머리에 붙지 않는다.
    await waitFor(() => {
      expect(served.contentQueries().at(-1)?.get("start")).toBe("140");
    });
    expect(await screen.findByText("150번 블록의 문단이다.")).toBeTruthy();
    await waitFor(() => {
      expect(painted()).toHaveLength(3);
    });
    expect(nth(painted(), 0).textContent).toContain("150번 블록의 문단이다.");
  });

  test("토막을 옮겨도 고른 조각은 그대로고 칠한 자리가 있는 토막으로 돌아오면 다시 칠하고 그 자리로 옮긴다", async () => {
    const near = chunkRow(0, {
      text: "가까운 조각",
      location: { page: null, section: [], block_kind: "paragraph", block_range: [1, 1] },
    });
    serve({ blocks: paragraphs(250), chunks: [near] });
    const user = userEvent.setup();
    render();
    await screen.findByText("0번 블록의 문단이다.");
    await user.click(await optionOf(1));
    expect(painted()).toHaveLength(1);

    const blocksNav = screen.getByRole("navigation", { name: "파싱 결과 넘기기" });
    await user.click(within(blocksNav).getByRole("button", { name: "다음" }));
    await screen.findByText("100번 블록의 문단이다.");
    expect(painted()).toHaveLength(0);
    expect((await optionOf(1)).getAttribute("aria-selected")).toBe("true");
    scrollIntoView.mockClear();

    await user.click(
      within(screen.getByRole("navigation", { name: "파싱 결과 넘기기" })).getByRole("button", {
        name: "이전",
      }),
    );

    await screen.findByText("0번 블록의 문단이다.");
    expect(painted()).toHaveLength(1);
    // 칠한 자리가 화면에서 사라졌다가 돌아오면, 같은 조각이어도 그 자리로 다시 옮긴다.
    await waitFor(() => {
      expect(scrollIntoView).toHaveBeenCalledTimes(1);
    });
    expect(scrollIntoView.mock.contexts[0]).toBe(nth(painted(), 0));
  });
});

describe("읽는 중", () => {
  test("두 목록을 읽는 동안에는 읽는 중이라고 알린다", async () => {
    let release: () => void = () => undefined;
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    signedIn();
    network.use(
      http.get(api("/admin/documents/:id"), () => HttpResponse.json(DOCUMENT)),
      http.get(api("/admin/sources"), () => HttpResponse.json({ sources: [aSource()] })),
      http.get(api("/admin/documents/:id/chunks"), async () => {
        await held;
        return HttpResponse.json({
          knowledge_base: "default",
          index_version: 3,
          chunks: CHUNKS,
          total: 3,
        });
      }),
      http.get(api("/admin/documents/:id/content"), async () => {
        await held;
        return HttpResponse.json({ blocks: BLOCKS, total: BLOCKS.length });
      }),
    );

    render();

    expect(await screen.findByText("조각을 읽는 중입니다.")).toBeTruthy();
    expect(screen.getByText("파싱 결과를 읽는 중입니다.")).toBeTruthy();
    expect(screen.queryByRole("listbox", { name: "조각" })).toBeNull();

    release();
    expect(await screen.findByRole("listbox", { name: "조각" })).toBeTruthy();
    expect(screen.queryByText("조각을 읽는 중입니다.")).toBeNull();
    expect(screen.queryByText("파싱 결과를 읽는 중입니다.")).toBeNull();
  });

  test("조각의 다음 쪽을 처음 읽는 동안에도 머리의 검색 칸은 앞 쪽에서 읽은 값을 둔다", async () => {
    const many = Array.from({ length: 25 }, (_, ordinal) => chunkRow(ordinal));
    serve({ chunks: many });
    let release: () => void = () => undefined;
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    network.use(
      http.get(api("/admin/documents/:id/chunks"), async ({ request }) => {
        const second = new URL(request.url).searchParams.get("after") !== null;
        if (second) {
          await held;
        }
        return HttpResponse.json({
          knowledge_base: "default",
          index_version: 3,
          chunks: second ? many.slice(20) : many.slice(0, 20),
          total: many.length,
        });
      }),
    );
    const user = userEvent.setup();
    render();
    const nav = await screen.findByRole("navigation", { name: "조각 쪽 넘기기" });
    expect(screen.getByText(/에서 검색됩니다/u)).toBeTruthy();

    await user.click(within(nav).getByRole("button", { name: "다음" }));

    expect(await screen.findByText("조각을 읽는 중입니다.")).toBeTruthy();
    expect(screen.queryByText("읽는 중입니다")).toBeNull();
    expect(screen.getByText(/에서 검색됩니다/u)).toBeTruthy();

    release();
    expect(await screen.findByText("21–25")).toBeTruthy();
  });

  test("문서를 읽는 동안에는 문서를 읽는 중이라고 알린다", async () => {
    let release: () => void = () => undefined;
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    serve();
    network.use(
      http.get(api("/admin/documents/:id"), async () => {
        await held;
        return HttpResponse.json(DOCUMENT);
      }),
    );

    render();

    expect(await screen.findByText("문서를 읽는 중입니다.")).toBeTruthy();
    release();
    expect(
      await screen.findByRole("heading", { level: 1, name: "장비 점검 매뉴얼 v4.pdf" }),
    ).toBeTruthy();
  });
});

describe("조각 없음", () => {
  test("수집을 기다리거나 수집 중인 문서는 끝나면 나타난다고 알린다", async () => {
    serve({
      document: documentRow({ overall_status: "ingesting", indexes: [] }),
      chunks: [],
      blocks: [],
      knowledgeBase: "default",
      indexVersion: null,
    });

    render();

    expect(await screen.findByText(/수집이 끝나면 조각이 여기에 나타납니다/u)).toBeTruthy();
    expect(screen.getByText(/수집이 끝나면 파싱 결과가 여기에 나타납니다/u)).toBeTruthy();
    expect(screen.queryByRole("listbox", { name: "조각" })).toBeNull();
  });

  test("실패하거나 건너뛴 문서는 그래서 조각이 없다고 알린다", async () => {
    serve({
      document: documentRow({
        overall_status: "failed",
        overall_error_code: "parse_timeout",
        indexes: [],
      }),
      chunks: [],
      blocks: [],
    });

    render();

    expect(await screen.findByText("수집하지 못해 조각이 없습니다.")).toBeTruthy();
    expect(screen.getByText("수집하지 못해 파싱 결과가 없습니다.")).toBeTruthy();
  });

  test("임시 삭제한 문서는 조각을 보이지 않는다고 알린다", async () => {
    serve({
      document: documentRow({
        overall_status: "deleted",
        deleted_at: "2026-11-30T00:00:00Z",
        indexes: [],
      }),
      chunks: [],
      blocks: [],
    });

    render();

    expect(await screen.findByText("임시 삭제한 문서라 조각이 없습니다.")).toBeTruthy();
  });

  test("지식베이스 없음인 문서는 까닭과 지식베이스 목록으로 가는 단추를 보이고 다시 수집은 열지 않는다", async () => {
    serve({
      document: documentRow({
        overall_status: "no_knowledge_base",
        group: "신규 사업",
        indexes: [],
      }),
      chunks: [],
      knowledgeBase: null,
      indexVersion: null,
    });

    render();

    expect(await screen.findByRole("heading", { name: "조각이 없습니다" })).toBeTruthy();
    expect(
      screen.getByText(
        "이 문서의 그룹(신규 사업)이 어느 지식베이스에도 들어 있지 않습니다. 그룹을 지식베이스에 넣으면 조각을 만들어 검색됩니다.",
      ),
    ).toBeTruthy();
    const link = screen.getByRole("link", { name: "그룹을 지식베이스에 넣기" });
    expect(link.getAttribute("href")).toBe("/knowledge-bases");
    expect(screen.getAllByText("지식베이스 없음").length).toBeGreaterThan(0);
    expect(screen.queryByRole("button", { name: "다시 수집" })).toBeNull();
    // 왼쪽의 파싱 결과는 그대로 보인다.
    expect(await screen.findByText("3. 점검 주기")).toBeTruthy();
  });

  test("지식베이스 없음인 문서의 조각을 읽지 못하면 안내 패널과 함께 읽지 못했다고 알린다", async () => {
    serve({
      document: documentRow({
        overall_status: "no_knowledge_base",
        group: "신규 사업",
        indexes: [],
      }),
      chunks: [],
      knowledgeBase: null,
      indexVersion: null,
    });
    network.use(
      http.get(api("/admin/documents/:id/chunks"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );

    render();

    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText("조각을 읽지 못했습니다")).toBeTruthy();
    // 안내 패널은 조각을 읽지 못해도 그대로 서 있다.
    expect(screen.getByRole("heading", { name: "조각이 없습니다" })).toBeTruthy();
  });

  test("색인을 마쳤는데 조각이 없으면 지식베이스에 든 버전이 없다고 알린다", async () => {
    serve({ chunks: [], knowledgeBase: null, indexVersion: null });

    render();

    expect(
      await screen.findByText("이 문서의 그룹이 든 지식베이스가 없어 조각이 없습니다."),
    ).toBeTruthy();
  });
});

describe("읽지 못함", () => {
  test("없는 문서이면 문서를 읽지 못했다고 알리고 목록으로 돌아가는 링크는 남긴다", async () => {
    signedIn();
    network.use(
      http.get(api("/admin/documents/:id"), () =>
        HttpResponse.json(problem("document_not_found", "없음", 404), { status: 404 }),
      ),
    );

    // 문서를 읽지 못하면 조각과 파싱 결과는 요청하지 않는다(처리하지 않은 요청이 나가면 시험이 빨갛다).
    render();

    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText("문서를 읽지 못했습니다")).toBeTruthy();
    expect(within(alert).getByText("문서를 찾을 수 없습니다.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "문서 목록" }).getAttribute("href")).toBe("/documents");
    expect(screen.queryByRole("listbox", { name: "조각" })).toBeNull();
  });

  test("조각만 읽지 못하면 조각 자리에 알리고 파싱 결과는 그대로 보인다", async () => {
    serve();
    network.use(
      http.get(api("/admin/documents/:id/chunks"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );

    render();

    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText("조각을 읽지 못했습니다")).toBeTruthy();
    expect(await screen.findByText("3. 점검 주기")).toBeTruthy();
    expect(screen.queryByRole("listbox", { name: "조각" })).toBeNull();
  });

  test("블록 범위가 두 칸이 아닌 조각을 받으면 조각을 읽지 못했다고 알린다", async () => {
    serve();
    const broken = chunkRow(0);
    network.use(
      http.get(api("/admin/documents/:id/chunks"), () =>
        HttpResponse.json({
          knowledge_base: "default",
          index_version: 3,
          chunks: [{ ...broken, location: { ...broken.location, block_range: [1] } }],
          total: 1,
        }),
      ),
    );

    render();

    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText("조각을 읽지 못했습니다")).toBeTruthy();
    expect(screen.queryByRole("listbox", { name: "조각" })).toBeNull();
  });

  test("토막을 옮겨 읽지 못해도 범위 넘기기가 남아 이전으로 돌아갈 수 있다", async () => {
    const all = paragraphs(250);
    serve({ blocks: all });
    const user = userEvent.setup();
    render();
    await screen.findByText("0번 블록의 문단이다.");
    // 둘째 토막(start=100)만 서버가 실패로 답한다.
    network.use(
      http.get(api("/admin/documents/:id/content"), ({ request }) => {
        const start = Number(new URL(request.url).searchParams.get("start") ?? "0");
        if (start === 100) {
          return HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 });
        }
        return HttpResponse.json({ blocks: all.slice(start, start + 100), total: all.length });
      }),
    );

    await user.click(
      within(screen.getByRole("navigation", { name: "파싱 결과 넘기기" })).getByRole("button", {
        name: "다음",
      }),
    );
    expect(await screen.findByText("파싱 결과를 읽지 못했습니다")).toBeTruthy();
    await user.click(
      within(screen.getByRole("navigation", { name: "파싱 결과 넘기기" })).getByRole("button", {
        name: "이전",
      }),
    );

    expect(await screen.findByText("0번 블록의 문단이다.")).toBeTruthy();
  });

  test("파싱 결과만 읽지 못하면 그 자리에 알리고 조각은 그대로 보인다", async () => {
    serve();
    network.use(
      http.get(api("/admin/documents/:id/content"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );

    render();

    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText("파싱 결과를 읽지 못했습니다")).toBeTruthy();
    expect(await screen.findByRole("listbox", { name: "조각" })).toBeTruthy();
  });
});

describe("다시 읽기", () => {
  /** 가짜 시계로 `ms` 만큼 흘린 뒤 파싱 결과 요청이 몇 번 갔는지. */
  async function contentReadsAfter(row: DocumentRow, ms: number): Promise<number> {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const served = serve({ document: row });
      render();
      await screen.findByRole("heading", { level: 1 });
      await waitFor(() => {
        expect(served.contentQueries().length).toBeGreaterThan(0);
      });
      const before = served.contentQueries().length;
      await act(async () => {
        await vi.advanceTimersByTimeAsync(ms);
      });
      return served.contentQueries().length - before;
    } finally {
      vi.useRealTimers();
    }
  }

  test("수집 중이던 문서가 끝나면 5초 안에 조각과 파싱 결과가 나타난다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      let done = false;
      serve();
      network.use(
        http.get(api("/admin/documents/:id"), () =>
          HttpResponse.json(
            done
              ? DOCUMENT
              : documentRow({ id: DOCUMENT.id, overall_status: "ingesting", indexes: [] }),
          ),
        ),
        http.get(api("/admin/documents/:id/chunks"), () =>
          HttpResponse.json(
            done
              ? {
                  knowledge_base: "default",
                  index_version: 3,
                  chunks: CHUNKS,
                  total: CHUNKS.length,
                }
              : { knowledge_base: "default", index_version: null, chunks: [], total: 0 },
          ),
        ),
        http.get(api("/admin/documents/:id/content"), () =>
          HttpResponse.json(
            done ? { blocks: BLOCKS, total: BLOCKS.length } : { blocks: [], total: 0 },
          ),
        ),
      );
      render();
      expect(await screen.findByText(/수집이 끝나면 조각이 여기에 나타납니다/u)).toBeTruthy();

      done = true;
      await act(async () => {
        await vi.advanceTimersByTimeAsync(5_500);
      });

      expect(await screen.findByRole("listbox", { name: "조각" })).toBeTruthy();
      expect(await screen.findByText("3. 점검 주기")).toBeTruthy();
      expect(screen.queryByText(/수집이 끝나면 조각이 여기에 나타납니다/u)).toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });

  test("끝난 문서는 5초 안에는 다시 읽지 않는다", async () => {
    const reads = await contentReadsAfter(documentRow({ overall_status: "indexed" }), 5_500);

    expect(reads).toBe(0);
  });
});

describe("원본 탭", () => {
  const DOCX = documentRow({
    id: "0190f2c1-0000-7000-8000-0000000000bb",
    title: "2026 출장 규정.docx",
    key: "규정/2026 출장 규정.docx",
    source: "nas-manuals",
    mime: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  });

  /** 원본 요청에 답하고 부른 문서의 식별자를 쌓는다. 본문은 PDF 처럼 보이는 몇 바이트다. */
  function serveOriginal(
    reply: () => Response = () =>
      new HttpResponse(new Uint8Array([37, 80, 68, 70]), {
        headers: { "Content-Type": "application/pdf", "Content-Disposition": "attachment" },
      }),
  ): string[] {
    const asked: string[] = [];
    network.use(
      http.get(api("/admin/documents/:id/original"), ({ params }) => {
        asked.push(String(params["id"]));
        return reply();
      }),
    );
    return asked;
  }

  function fail(status: number, code: Parameters<typeof problem>[0]): () => Response {
    return () =>
      HttpResponse.json(problem(code, "원본", status), {
        status,
        headers: { "Content-Type": "application/problem+json" },
      });
  }

  async function openOriginalTab(): Promise<void> {
    await userEvent.click(await screen.findByRole("tab", { name: "원본" }));
  }

  function viewer(): HTMLIFrameElement {
    const frame = document.querySelector("iframe");
    if (frame === null) {
      throw new Error("뷰어 iframe 이 없다");
    }
    return frame;
  }

  test("탭은 파싱 결과와 원본 둘이고 처음에는 파싱 결과를 보며 원본을 부르지 않는다", async () => {
    serve();
    const asked = serveOriginal();

    render();

    const tabs = await screen.findAllByRole("tab");
    expect(tabs.map((tab) => tab.textContent)).toEqual(["파싱 결과", "원본"]);
    expect(tabs[0]?.getAttribute("aria-selected")).toBe("true");
    expect(asked).toEqual([]);
  });

  test("PDF 는 원본을 한 번 불러 본 뒤 같은 출처의 뷰어에 원본 경로를 넘겨 연다", async () => {
    serve();
    const asked = serveOriginal();
    render();

    await openOriginalTab();

    await waitFor(() => {
      expect(viewer().getAttribute("src")).toBe(
        `/pdfjs/web/viewer.html?file=${encodeURIComponent(`/api/v1/admin/documents/${DOCUMENT.id}/original`)}`,
      );
    });
    expect(asked).toEqual([DOCUMENT.id]);
    expect(screen.getByRole("tab", { name: "원본" }).getAttribute("aria-selected")).toBe("true");
  });

  test("탭을 닫았다 다시 열면 원본을 다시 불러 본다", async () => {
    serve();
    const asked = serveOriginal();
    render();
    await openOriginalTab();
    await waitFor(() => {
      expect(asked).toHaveLength(1);
    });

    await userEvent.click(screen.getByRole("tab", { name: "파싱 결과" }));
    await openOriginalTab();

    await waitFor(() => {
      expect(asked).toHaveLength(2);
    });
  });

  test("조각을 고른 뒤 원본 탭을 열면 그 조각의 쪽으로 열고, 원본 탭에서 다른 조각을 고르면 쪽이 바뀐다", async () => {
    serve();
    serveOriginal();
    render();
    await userEvent.click(await optionOf(2));
    await openOriginalTab();

    await waitFor(() => {
      expect(viewer().getAttribute("src")).toMatch(/#page=12&pick=1$/u);
    });
    await userEvent.click(await optionOf(3));

    await waitFor(() => {
      expect(viewer().getAttribute("src")).toMatch(/#page=13&pick=2$/u);
    });
  });

  test("같은 쪽의 조각을 다시 눌러도 주소가 달라져 뷰어가 다시 그 쪽으로 간다", async () => {
    serve();
    serveOriginal();
    render();
    await openOriginalTab();
    await waitFor(() => {
      expect(viewer()).toBeTruthy();
    });
    await userEvent.click(await optionOf(1));
    await waitFor(() => {
      expect(viewer().getAttribute("src")).toMatch(/#page=12&pick=1$/u);
    });

    await userEvent.click(await optionOf(2));

    await waitFor(() => {
      expect(viewer().getAttribute("src")).toMatch(/#page=12&pick=2$/u);
    });
  });

  test("쪽이 없는 조각은 쪽 번호 없이 뷰어를 연다", async () => {
    serve({
      chunks: [
        chunkRow(0, {
          location: { page: null, section: [], block_kind: "paragraph", block_range: [0, 0] },
        }),
      ],
    });
    serveOriginal();
    render();
    await userEvent.click(await optionOf(1));

    await openOriginalTab();

    await waitFor(() => {
      expect(viewer().getAttribute("src")).not.toContain("#");
    });
  });

  test("PDF 가 아닌 형식은 화면에서 볼 수 없다는 말과 내려받기를 보이고 뷰어를 열지 않는다", async () => {
    serve({ document: DOCX });
    serveOriginal(
      () =>
        new HttpResponse(new Uint8Array([1]), {
          headers: { "Content-Type": "application/octet-stream" },
        }),
    );
    render();

    await openOriginalTab();

    expect(await screen.findByText(/이 형식은 화면에서 볼 수 없습니다/u)).toBeTruthy();
    const download = screen.getByRole("link", { name: "원본 내려받기" });
    expect(download.getAttribute("href")).toBe(`/api/v1/admin/documents/${DOCX.id}/original`);
    expect(download.getAttribute("download")).toBe("2026 출장 규정.docx");
    expect(document.querySelector("iframe")).toBeNull();
  });

  test("PDF 의 뷰어 아래에도 내려받기가 있다", async () => {
    serve();
    serveOriginal();
    render();

    await openOriginalTab();

    const download = await screen.findByRole("link", { name: "원본 내려받기" });
    expect(download.getAttribute("href")).toBe(`/api/v1/admin/documents/${DOCUMENT.id}/original`);
  });

  test("409 original_changed 는 동기화 뒤에 바뀌었다는 말을 보이고 뷰어를 열지 않으며 파싱 결과는 그대로다", async () => {
    serve();
    serveOriginal(fail(409, "original_changed"));
    render();
    expect(await screen.findByText("3.1 일일 점검")).toBeTruthy();

    await openOriginalTab();

    expect(
      await screen.findByText(
        "원천의 파일이 마지막 동기화 뒤에 바뀌었거나 사라졌습니다. 다음 동기화가 반영합니다.",
      ),
    ).toBeTruthy();
    expect(document.querySelector("iframe")).toBeNull();
    await userEvent.click(screen.getByRole("tab", { name: "파싱 결과" }));
    expect(await screen.findByText("3.1 일일 점검")).toBeTruthy();
  });

  test("503 source_unreadable 은 그려 둔 경고를 폴더 이름과 함께 보인다", async () => {
    serve();
    serveOriginal(fail(503, "source_unreadable"));
    render();

    await openOriginalTab();

    const alert = await screen.findByRole("status");
    expect(within(alert).getByText("원본을 읽지 못했습니다")).toBeTruthy();
    expect(within(alert).getByText("manuals")).toBeTruthy();
    expect(within(alert).getByText(/파싱 결과와 조각은 색인에 있어 그대로 봅니다/u)).toBeTruthy();
    expect(within(alert).getByText(/다른 탭에 갔다가 이 탭을 다시 여세요/u)).toBeTruthy();
    expect(document.querySelector("iframe")).toBeNull();
  });

  test("그 밖의 실패(지운 원천)는 실패 알림으로 코드의 말과 요청 식별자를 보인다", async () => {
    serve();
    serveOriginal(fail(409, "source_deleted"));
    render();

    await openOriginalTab();

    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText("원본을 읽지 못했습니다")).toBeTruthy();
    expect(within(alert).getByText("지운 원천입니다.")).toBeTruthy();
    expect(within(alert).getByText("0190f2c1-0000-7000-8000-000000000001")).toBeTruthy();
  });

  test("서버에 닿지 못해도 알림을 보인다", async () => {
    serve();
    serveOriginal(() => HttpResponse.error());
    render();

    await openOriginalTab();

    expect(await screen.findByText("서버에 닿지 못했습니다. 잠시 뒤에 다시 하세요.")).toBeTruthy();
  });

  test("임시 삭제한 가져온 문서에는 원본 탭이 없고 원본을 부르지 않는다", async () => {
    const deleted = documentRow({
      id: DOCUMENT.id,
      source: "nas-manuals",
      overall_status: "deleted",
      status: "deleted",
      deleted_at: "2026-11-26T00:00:00Z",
      indexes: [],
    });
    serve({ document: deleted });
    const asked = serveOriginal();

    render();

    expect(await screen.findByRole("heading", { level: 1, name: deleted.title })).toBeTruthy();
    await screen.findByRole("tab", { name: "파싱 결과" });
    expect(screen.queryByRole("tab", { name: "원본" })).toBeNull();
    expect(asked).toEqual([]);
  });

  test("임시 삭제한 밀어 넣은 문서는 보관한 원본이 있어 원본 탭이 있다", async () => {
    const deleted = documentRow({
      id: DOCUMENT.id,
      source: "upload",
      overall_status: "deleted",
      status: "deleted",
      deleted_at: "2026-11-26T00:00:00Z",
      indexes: [],
    });
    serve({ document: deleted, sources: [aPushSource("upload")] });
    serveOriginal();

    render();

    expect(await screen.findByRole("tab", { name: "원본" })).toBeTruthy();
  });
});
