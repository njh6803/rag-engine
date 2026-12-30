// 문서 화면(`/documents`, admin 15). 목록과 거르기, 상태 배지와 사유, 쪽 넘기기, 지우기와 복구, 파일 올리기를 본다. 주 이음매다. 화면을
// jsdom 에 그리고 HTTP 만 MSW 가 받는다. 요청이 서버로 어떻게 나갔는지(질의 칸, 멀티파트 칸)는 받은 요청으로 본다.

import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, test, vi } from "vitest";
import type { DocumentRow, SourceRow } from "../../api/documents";
import type { Group } from "../../api/groups";
import { documentRow, sourceRow } from "../../testing/documents";
import { aGroup, inKnowledgeBases } from "../../testing/groups";
import { aGroupId, aKnowledgeBaseId } from "../../testing/ids";
import { useNodeMultipart } from "../../testing/multipart";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn } from "../../testing/session";
import { DocumentsPage } from "./DocumentsPage";

useNodeMultipart();

const SOURCES: readonly SourceRow[] = [
  sourceRow("upload", "push"),
  sourceRow("nas-manuals", "pull"),
  sourceRow("groupware-push", "push"),
];

/** 기본 그룹은 지식베이스에 들어 있고, "보관 문서"는 어느 지식베이스에도 들지 않았다. */
const GROUPS: readonly Group[] = [
  aGroup("기본", { is_default: true, knowledge_bases: inKnowledgeBases("전사 지식베이스") }),
  aGroup("설비 매뉴얼", { knowledge_bases: inKnowledgeBases("설비 지식베이스") }),
  aGroup("보관 문서"),
];

interface Served {
  /** 목록 요청의 질의 글자들. 보낸 차례다. */
  readonly listQueries: () => URLSearchParams[];
  /** 올리기 요청에서 읽은 칸들. 보낸 차례다. `group` 은 싣지 않았으면 빈 글이다. */
  readonly uploads: () => {
    readonly key: string;
    readonly source: string;
    readonly group: string;
    readonly file: string;
  }[];
  readonly deletes: () => URLSearchParams[];
  readonly restores: () => string[];
}

/** 문서 목록, 원천 목록, 그룹 목록에 답한다. `pages` 가 있으면 `after` 에 따라 쪽을 고른다. */
function serve(
  documents: readonly DocumentRow[],
  {
    total = documents.length,
    sources = SOURCES,
    groups = GROUPS,
  }: { total?: number; sources?: readonly SourceRow[]; groups?: readonly Group[] } = {},
): Served {
  const listQueries: URLSearchParams[] = [];
  const uploads: { key: string; source: string; group: string; file: string }[] = [];
  const deletes: URLSearchParams[] = [];
  const restores: string[] = [];
  signedIn();
  network.use(
    http.get(api("/admin/documents"), ({ request }) => {
      listQueries.push(new URL(request.url).searchParams);
      return HttpResponse.json({ documents, total });
    }),
    http.get(api("/admin/sources"), () => HttpResponse.json({ sources })),
    http.get(api("/admin/groups"), () => HttpResponse.json({ groups })),
    http.post(api("/ingest/documents"), async ({ request }) => {
      const form = await request.formData();
      const file = form.get("file");
      uploads.push({
        key: textOf(form, "key"),
        source: textOf(form, "source"),
        group: textOf(form, "group"),
        file: file instanceof File ? file.name : "",
      });
      return HttpResponse.json(
        { action: "created", document_id: "0190f2c1-0000-7000-8000-00000000ffff", job_id: null },
        { status: 202 },
      );
    }),
    http.delete(api("/ingest/documents"), ({ request }) => {
      deletes.push(new URL(request.url).searchParams);
      return new HttpResponse(null, { status: 204 });
    }),
    http.post(api("/admin/documents/:id/restore"), ({ params }) => {
      restores.push(String(params.id));
      return HttpResponse.json({ document: documents[0], job_id: null });
    }),
  );
  return {
    listQueries: () => listQueries,
    uploads: () => uploads,
    deletes: () => deletes,
    restores: () => restores,
  };
}

/** 멀티파트 폼의 글 칸. 파일 칸이거나 없으면 빈 글이다. */
function textOf(form: FormData, name: string): string {
  const value = form.get(name);
  return typeof value === "string" ? value : "";
}

function pdf(name: string, size = 1_000): File {
  return new File([new Uint8Array(size)], name, { type: "application/pdf" });
}

async function openUpload(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole("button", { name: "파일 올리기" }));
  return screen.getByRole("dialog", { name: "파일 올리기" });
}

describe("화면의 틀", () => {
  test("탐색에 문서 줄이 있고 이 화면이 현재 쪽이다", async () => {
    serve([documentRow()]);

    renderPage(<DocumentsPage />);

    const nav = await screen.findByRole("navigation", { name: "관리자 페이지" });
    const link = within(nav).getByRole("link", { name: "문서" });
    expect(link.getAttribute("href")).toBe("/documents");
    expect(link.getAttribute("aria-current")).toBe("page");
  });

  test("제목, 거른 전체 수, 설명, 파일 올리기 단추를 보인다", async () => {
    serve([documentRow()], { total: 1284 });

    renderPage(<DocumentsPage />);

    expect(await screen.findByRole("heading", { level: 1, name: "문서" })).toBeTruthy();
    // 제목 옆의 수와 쪽 넘기기의 수, 둘이다.
    expect(await screen.findAllByText("1,284")).toHaveLength(2);
    expect(screen.getByText(/원천에서 들어온 문서와 그 상태입니다/u)).toBeTruthy();
    expect(screen.getByRole("button", { name: "파일 올리기" })).toBeTruthy();
  });
});

describe("목록의 상태", () => {
  test("읽는 동안에는 읽는 중이라고 알리고 표를 세우지 않는다", async () => {
    let release: () => void = () => undefined;
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    signedIn();
    network.use(
      http.get(api("/admin/sources"), () => HttpResponse.json({ sources: SOURCES })),
      http.get(api("/admin/groups"), () => HttpResponse.json({ groups: GROUPS })),
      http.get(api("/admin/documents"), async () => {
        await held;
        return HttpResponse.json({
          documents: [documentRow({ title: "점검 일지.pdf" })],
          total: 1,
        });
      }),
    );

    renderPage(<DocumentsPage />);

    expect(await screen.findByText("문서를 읽는 중입니다.")).toBeTruthy();
    expect(screen.queryByRole("table", { name: "문서" })).toBeNull();

    release();
    expect(await screen.findByRole("link", { name: "점검 일지.pdf" })).toBeTruthy();
    expect(screen.queryByText("문서를 읽는 중입니다.")).toBeNull();
  });

  test("문서가 하나도 없으면 올리거나 원천을 연결하라고 알린다", async () => {
    serve([]);

    renderPage(<DocumentsPage />);

    expect(await screen.findByText(/아직 문서가 없습니다/u)).toBeTruthy();
    expect(screen.queryByRole("table", { name: "문서" })).toBeNull();
  });

  test("거른 결과가 비면 조건에 맞는 문서가 없다고 알린다", async () => {
    serve([]);
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    await screen.findByText(/아직 문서가 없습니다/u);

    await user.selectOptions(screen.getByLabelText("상태"), "failed");

    expect(await screen.findByText("조건에 맞는 문서가 없습니다.")).toBeTruthy();
  });

  test("한 번도 읽지 못한 채 서버가 오류를 내면 실패 알림을 보인다", async () => {
    signedIn();
    network.use(
      http.get(api("/admin/sources"), () => HttpResponse.json({ sources: SOURCES })),
      http.get(api("/admin/groups"), () => HttpResponse.json({ groups: GROUPS })),
      http.get(api("/admin/documents"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );

    renderPage(<DocumentsPage />);

    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText("문서를 읽지 못했습니다")).toBeTruthy();
    expect(within(alert).getByText(/서버에 문제가 생겼습니다/u)).toBeTruthy();
    expect(screen.queryByRole("table", { name: "문서" })).toBeNull();
  });
});

describe("문서 줄", () => {
  test("제목은 문서 화면으로 가는 링크이고 원천과 조각 수, 갱신 시각이 보인다", async () => {
    const document = documentRow({
      title: "장비 점검 매뉴얼 v4.pdf",
      source: "nas-manuals",
      indexes: [
        {
          knowledge_base_id: aKnowledgeBaseId("a"),
          knowledge_base: "a",
          index_version: "current",
          status: "indexed",
          chunk_count: 80,
          error_code: null,
          old_settings: false,
          missing_by_model: false,
          model_changed: false,
          copy_waiting: null,
        },
        {
          knowledge_base_id: aKnowledgeBaseId("b"),
          knowledge_base: "b",
          index_version: "current",
          status: "indexed",
          chunk_count: 6,
          error_code: null,
          old_settings: false,
          missing_by_model: false,
          model_changed: false,
          copy_waiting: null,
        },
      ],
    });
    serve([document]);

    renderPage(<DocumentsPage />);

    const link = await screen.findByRole("link", { name: "장비 점검 매뉴얼 v4.pdf" });
    expect(link.getAttribute("href")).toBe(`/documents/${document.id}`);
    const row = link.closest("tr");
    expect(row).not.toBeNull();
    if (row === null) {
      return;
    }
    expect(within(row).getByText("nas-manuals")).toBeTruthy();
    expect(within(row).getByText("86")).toBeTruthy();
    expect(within(row).getByText("성공")).toBeTruthy();
  });

  test("상태 아래에 검색 여부를 한 줄로 쓰고 좁은 폭의 짧은 글도 담는다", async () => {
    serve([
      documentRow({ title: "옛 설정.pdf", notice: "old_settings" }),
      documentRow({
        title: "남은 조각.pdf",
        overall_status: "failed",
        overall_error_code: "parse_timeout",
        notice: "still_searchable",
      }),
      documentRow({
        title: "빠진 문서.pdf",
        overall_status: "failed",
        overall_error_code: "parse_timeout",
        notice: "not_searchable",
        indexes: [],
      }),
      documentRow({ title: "멀쩡한 문서.pdf" }),
    ]);

    renderPage(<DocumentsPage />);

    const rowOf = async (title: string) => {
      const row = (await screen.findByRole("link", { name: title })).closest("tr");
      if (row === null) {
        throw new Error("문서 줄이 없다");
      }
      return within(row);
    };
    const old = await rowOf("옛 설정.pdf");
    expect(old.getByText("성공")).toBeTruthy();
    expect(old.getByText("옛 설정으로 검색 중")).toBeTruthy();
    expect(old.getByText("옛 설정")).toBeTruthy();
    const kept = await rowOf("남은 조각.pdf");
    expect(kept.getByText("검색은 그대로 됩니다")).toBeTruthy();
    expect(kept.getByText("그대로 검색됨")).toBeTruthy();
    const dropped = await rowOf("빠진 문서.pdf");
    expect(dropped.getByText("검색되지 않습니다")).toBeTruthy();
    expect(dropped.getByText("검색되지 않음")).toBeTruthy();
    const fine = await rowOf("멀쩡한 문서.pdf");
    expect(fine.queryByText(/검색/u)).toBeNull();
  });

  test("상태마다 배지 글자가 다르고 실패와 건너뜀에는 사유가 붙는다", async () => {
    serve([
      documentRow({ title: "대기 문서.pdf", overall_status: "waiting", indexes: [] }),
      documentRow({ title: "수집 문서.pdf", overall_status: "ingesting", indexes: [] }),
      documentRow({
        title: "실패 문서.hwpx",
        overall_status: "failed",
        overall_error_code: "parse_timeout",
        indexes: [],
      }),
      documentRow({
        title: "빈 스캔.pdf",
        overall_status: "skipped",
        skip_reason: "no_text",
        indexes: [],
      }),
      documentRow({
        title: "잠긴 문서.pdf",
        overall_status: "skipped",
        skip_reason: "encrypted",
        indexes: [],
      }),
    ]);

    renderPage(<DocumentsPage />);

    const table = await screen.findByRole("table", { name: "문서" });
    const rowOf = (title: string): HTMLElement => {
      const row = within(table).getByRole("link", { name: title }).closest("tr");
      if (row === null) {
        throw new Error(`${title} 의 줄이 없다`);
      }
      return row;
    };
    expect(within(rowOf("대기 문서.pdf")).getByText("대기")).toBeTruthy();
    expect(within(rowOf("수집 문서.pdf")).getByText("수집 중")).toBeTruthy();
    expect(within(rowOf("실패 문서.hwpx")).getByText("실패")).toBeTruthy();
    expect(
      within(rowOf("실패 문서.hwpx")).getByText("문서를 읽는 데 시간이 너무 오래 걸려 멈췄습니다."),
    ).toBeTruthy();
    expect(within(rowOf("빈 스캔.pdf")).getByText("건너뜀")).toBeTruthy();
    expect(within(rowOf("빈 스캔.pdf")).getByText("글자가 없습니다")).toBeTruthy();
    expect(within(rowOf("잠긴 문서.pdf")).getByText("암호가 걸려 있습니다")).toBeTruthy();
    // 조각이 없는 문서는 "없음"이다.
    expect(within(rowOf("실패 문서.hwpx")).getByText("없음")).toBeTruthy();
  });

  test("지식베이스 없음인 문서는 지식베이스 없음 배지와 조각 없음으로 보인다", async () => {
    serve([
      documentRow({
        title: "신사업 검토 보고서.pdf",
        overall_status: "no_knowledge_base",
        indexes: [],
      }),
    ]);

    renderPage(<DocumentsPage />);

    const table = await screen.findByRole("table", { name: "문서" });
    const row = within(table).getByRole("link", { name: "신사업 검토 보고서.pdf" }).closest("tr");
    if (row === null) {
      throw new Error("신사업 검토 보고서.pdf 의 줄이 없다");
    }
    expect(within(row).getByText("지식베이스 없음")).toBeTruthy();
    expect(within(row).getByText("없음")).toBeTruthy();
  });

  test("서버가 준 제목은 글자로만 그린다", async () => {
    serve([documentRow({ title: "<img src=x onerror=alert(1)>.pdf" })]);

    renderPage(<DocumentsPage />);

    expect(await screen.findByText("<img src=x onerror=alert(1)>.pdf")).toBeTruthy();
    expect(document.querySelector("img")).toBeNull();
  });
});

describe("다시 읽기", () => {
  /** 가짜 시계로 `ms` 만큼 흘린 뒤 목록 요청이 몇 번 갔는지. */
  async function readsAfter(documents: readonly DocumentRow[], ms: number): Promise<number> {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const served = serve(documents);
      renderPage(<DocumentsPage />);
      await screen.findByRole("table", { name: "문서" });
      const before = served.listQueries().length;
      await act(async () => {
        await vi.advanceTimersByTimeAsync(ms);
      });
      return served.listQueries().length - before;
    } finally {
      vi.useRealTimers();
    }
  }

  test("대기나 수집 중인 문서가 보이면 5초마다 다시 읽는다", async () => {
    const reads = await readsAfter(
      [documentRow({ overall_status: "waiting", indexes: [] })],
      5_500,
    );

    expect(reads).toBeGreaterThanOrEqual(1);
  });

  test("끝난 문서만 보이면 5초 안에는 다시 읽지 않는다", async () => {
    const reads = await readsAfter([documentRow({ overall_status: "indexed" })], 5_500);

    expect(reads).toBe(0);
  });
});

describe("거르기", () => {
  test("처음에는 지운 문서를 뺀 여섯 상태를 한 쪽 50건으로 읽는다", async () => {
    const served = serve([documentRow()]);

    renderPage(<DocumentsPage />);
    await screen.findByRole("table", { name: "문서" });

    const query = served.listQueries()[0];
    expect(query?.getAll("overall_status")).toEqual([
      "waiting",
      "ingesting",
      "indexed",
      "no_knowledge_base",
      "skipped",
      "failed",
    ]);
    expect(query?.get("limit")).toBe("50");
    expect(query?.has("source")).toBe(false);
    expect(query?.has("q")).toBe(false);
  });

  test("원천을 고르면 그 원천만, 상태를 고르면 그 상태만 읽는다", async () => {
    const served = serve([documentRow()]);
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    await screen.findByRole("table", { name: "문서" });
    // 원천 목록은 문서 목록과 따로 읽으므로 표가 먼저 그려져도 선택지가 아직 없을 수 있다.
    await within(screen.getByLabelText("원천")).findByRole("option", { name: "nas-manuals" });

    await user.selectOptions(screen.getByLabelText("원천"), "nas-manuals");
    await user.selectOptions(screen.getByLabelText("상태"), "waiting");

    await waitFor(() => {
      const last = served.listQueries().at(-1);
      expect(last?.get("source")).toBe("nas-manuals");
      expect(last?.getAll("overall_status")).toEqual(["waiting"]);
    });
  });

  test("원천 선택지는 원천 목록의 이름이고 첫째는 모든 원천이다", async () => {
    serve([documentRow()]);
    renderPage(<DocumentsPage />);
    await screen.findByRole("table", { name: "문서" });

    await waitFor(() => {
      const options = within(screen.getByLabelText("원천"))
        .getAllByRole("option")
        .map((option) => option.textContent);
      expect(options).toEqual(["모든 원천", "upload", "nas-manuals", "groupware-push"]);
    });
  });

  test("상태 선택지는 여섯 상태이고 임시 삭제는 들지 않는다", async () => {
    serve([documentRow()]);
    renderPage(<DocumentsPage />);
    await screen.findByRole("table", { name: "문서" });

    const options = within(screen.getByLabelText("상태"))
      .getAllByRole("option")
      .map((option) => option.textContent);

    expect(options).toEqual([
      "모든 상태",
      "대기",
      "수집 중",
      "성공",
      "지식베이스 없음",
      "건너뜀",
      "실패",
    ]);
  });

  test("지식베이스 없음을 고르면 그 상태만 읽는다", async () => {
    const served = serve([documentRow()]);
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    await screen.findByRole("table", { name: "문서" });

    await user.selectOptions(screen.getByLabelText("상태"), "지식베이스 없음");

    await waitFor(() => {
      expect(served.listQueries().at(-1)?.getAll("overall_status")).toEqual(["no_knowledge_base"]);
    });
  });

  test("지운 문서도 보기를 켜면 상태로 거르지 않고 지운 문서가 임시 삭제로 보인다", async () => {
    const served = serve([
      documentRow({
        title: "지운 문서.pdf",
        overall_status: "deleted",
        deleted_at: "2026-11-30T00:00:00Z",
      }),
    ]);
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    await screen.findByRole("table", { name: "문서" });

    await user.click(screen.getByRole("switch", { name: "지운 문서도 보기" }));

    await waitFor(() => {
      expect(served.listQueries().at(-1)?.has("overall_status")).toBe(false);
    });
    expect(await screen.findByText("임시 삭제")).toBeTruthy();
  });

  test("찾는 글은 입력이 멈춘 뒤 한 번만 보낸다", async () => {
    const served = serve([documentRow()]);
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    await screen.findByRole("table", { name: "문서" });
    const before = served.listQueries().length;

    await user.type(screen.getByLabelText("제목이나 키"), "점검");

    await waitFor(() => {
      expect(served.listQueries().at(-1)?.get("q")).toBe("점검");
    });
    const withSearch = served.listQueries().slice(before);
    // 한 글자마다 읽지 않는다. 처음 읽은 뒤 찾는 글이 든 읽기는 한 번이다.
    expect(withSearch.filter((query) => query.has("q"))).toHaveLength(1);
  });
});

describe("쪽 넘기기", () => {
  function fifty(): DocumentRow[] {
    return Array.from({ length: 50 }, (_, index) =>
      documentRow({ title: `문서 ${String(index + 1)}.pdf` }),
    );
  }

  test("걸러진 전체 수와 지금 범위, 쪽 번호를 보인다", async () => {
    serve(fifty(), { total: 120 });

    renderPage(<DocumentsPage />);

    const pager = await screen.findByRole("navigation", { name: "쪽 넘기기" });
    expect(within(pager).getByText("120")).toBeTruthy();
    expect(within(pager).getByText("1–50")).toBeTruthy();
    expect(within(pager).getByText("1 / 3")).toBeTruthy();
    expect(within(pager).getByRole("button", { name: "이전" }).hasAttribute("disabled")).toBe(true);
  });

  test("다음은 지금 쪽의 마지막 문서 다음부터 읽고 이전은 앞 쪽으로 돌아온다", async () => {
    const page = fifty();
    const served = serve(page, { total: 120 });
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    const pager = await screen.findByRole("navigation", { name: "쪽 넘기기" });

    await user.click(within(pager).getByRole("button", { name: "다음" }));

    await waitFor(() => {
      expect(served.listQueries().at(-1)?.get("after")).toBe(page[49]?.id);
    });
    expect(await screen.findByText("2 / 3")).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "이전" }));

    await waitFor(() => {
      expect(screen.getByText("1 / 3")).toBeTruthy();
    });
    // 첫 쪽은 방금 읽어 둔 값이라(SWR 이 2초 안의 겹친 읽기를 묶는다) 새 요청 없이 돌아온다.
    expect(screen.getByRole("button", { name: "이전" }).hasAttribute("disabled")).toBe(true);
    expect(await screen.findByRole("link", { name: "문서 1.pdf" })).toBeTruthy();
  });

  test("찾는 글을 바꾼 직후(확정되기 전)에 다음을 눌러도 앞 검색의 마지막 문서를 시작점으로 쓰지 않는다", async () => {
    const served = serve(fifty(), { total: 120 });
    renderPage(<DocumentsPage />);
    const pager = await screen.findByRole("navigation", { name: "쪽 넘기기" });

    // 입력과 클릭을 같은 틱에 보내, 300ms 의 확정 시간 안에서 누른 것을 시간에 기대지 않고 만든다.
    fireEvent.change(screen.getByLabelText("제목이나 키"), { target: { value: "점검" } });
    fireEvent.click(within(pager).getByRole("button", { name: "다음" }));

    await waitFor(() => {
      expect(served.listQueries().at(-1)?.get("q")).toBe("점검");
    });
    expect(served.listQueries().at(-1)?.has("after")).toBe(false);
    expect(await screen.findByText("1 / 3")).toBeTruthy();
  });

  test("거르기를 바꾸면 첫 쪽으로 돌아간다", async () => {
    const served = serve(fifty(), { total: 120 });
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    const pager = await screen.findByRole("navigation", { name: "쪽 넘기기" });
    await user.click(within(pager).getByRole("button", { name: "다음" }));
    await screen.findByText("2 / 3");

    await user.selectOptions(screen.getByLabelText("상태"), "indexed");

    await waitFor(() => {
      expect(screen.getByText("1 / 3")).toBeTruthy();
    });
    expect(served.listQueries().at(-1)?.has("after")).toBe(false);
  });
});

describe("지우기와 복구", () => {
  test("밀어 넣는 원천의 문서에는 지우기 단추가 있고 가져오는 원천의 문서에는 지우는 법의 안내가 바로 보인다", async () => {
    serve([
      documentRow({ title: "올린 문서.pdf", source: "upload" }),
      documentRow({ title: "폴더 문서.pdf", source: "nas-manuals" }),
    ]);

    renderPage(<DocumentsPage />);

    expect(await screen.findByRole("button", { name: "지우기 올린 문서.pdf" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "지우기 폴더 문서.pdf" })).toBeNull();
    const guide = screen.getByText(
      "서버 폴더의 문서는 폴더에서 파일을 지우면 다음 동기화가 지웁니다.",
    );
    expect(guide.closest("tr")?.textContent).toContain("폴더 문서.pdf");
    // 눌러서 펼치는 접힌 칸에 넣지 않는다(명세: 단추 자리에 그 말을 보인다).
    expect(guide.closest("details")).toBeNull();
  });

  test("복구 단추는 밀어 넣는 원천의 문서에만 있다(가져오는 원천과 지운 원천의 문서는 서버가 거절한다)", async () => {
    const deletedAt = "2026-11-30T00:00:00Z";
    serve([
      documentRow({
        title: "밀어 넣은 지운 문서.pdf",
        source: "upload",
        overall_status: "deleted",
        deleted_at: deletedAt,
      }),
      documentRow({
        title: "폴더의 지운 문서.pdf",
        source: "nas-manuals",
        overall_status: "deleted",
        deleted_at: deletedAt,
      }),
      documentRow({
        title: "없어진 원천의 지운 문서.pdf",
        source: "gone-source",
        overall_status: "deleted",
        deleted_at: deletedAt,
      }),
    ]);
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    await user.click(await screen.findByRole("switch", { name: "지운 문서도 보기" }));

    // 단추는 원천 목록을 읽은 뒤에야 서므로, 첫 단추가 선 뒤에 나머지가 없는지 본다.
    expect(
      await screen.findByRole("button", { name: "복구 밀어 넣은 지운 문서.pdf" }),
    ).toBeTruthy();
    expect(screen.queryByRole("button", { name: "복구 폴더의 지운 문서.pdf" })).toBeNull();
    expect(screen.queryByRole("button", { name: "복구 없어진 원천의 지운 문서.pdf" })).toBeNull();
  });

  test("복구하는 동안 다른 문서의 복구는 막고, 목록을 다시 읽어 올 때까지 진행 표시를 둔다", async () => {
    const deletedAt = "2026-11-30T00:00:00Z";
    const first = documentRow({
      title: "지운 문서 가.pdf",
      overall_status: "deleted",
      deleted_at: deletedAt,
    });
    const second = documentRow({
      title: "지운 문서 나.pdf",
      overall_status: "deleted",
      deleted_at: deletedAt,
    });
    const served = serve([first, second]);
    let holdReads = false;
    let readIsHeld = false;
    let releaseRead: () => void = () => undefined;
    const heldRead = new Promise<void>((resolve) => {
      releaseRead = resolve;
    });
    network.use(
      http.get(api("/admin/documents"), async () => {
        if (holdReads) {
          readIsHeld = true;
          await heldRead;
        }
        return HttpResponse.json({ documents: [first, second], total: 2 });
      }),
    );
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    await user.click(await screen.findByRole("switch", { name: "지운 문서도 보기" }));
    const firstButton = await screen.findByRole("button", { name: "복구 지운 문서 가.pdf" });
    const secondButton = screen.getByRole("button", { name: "복구 지운 문서 나.pdf" });
    holdReads = true;

    await user.click(firstButton);

    await waitFor(() => {
      expect(served.restores()).toEqual([first.id]);
    });
    // 복구 요청은 끝났지만 목록을 다시 읽는 중이다. 다시 읽는 요청이 서버에 닿아 멈춘 것을 본 뒤에 단추를 본다. 요청이 가는 동안의
    // 비활성과 다시 읽는 동안의 비활성을 가르려는 것이다. 그 사이에는 같은 문서도, 다른 문서도 복구할 수 없다.
    await waitFor(() => {
      expect(readIsHeld).toBe(true);
    });
    expect(secondButton.hasAttribute("disabled")).toBe(true);
    expect(firstButton.getAttribute("aria-busy")).toBe("true");

    releaseRead();
    await waitFor(() => {
      expect(firstButton.getAttribute("aria-busy")).toBeNull();
    });
    expect(secondButton.hasAttribute("disabled")).toBe(false);
  });

  test("지우는 요청이 가는 동안에는 취소나 Esc 로 창을 닫지 못한다", async () => {
    serve([documentRow({ title: "올린 문서.pdf", source: "upload" })]);
    let release: () => void = () => undefined;
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    network.use(
      http.delete(api("/ingest/documents"), async () => {
        await held;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    await user.click(await screen.findByRole("button", { name: "지우기 올린 문서.pdf" }));
    const dialog = screen.getByRole("dialog");

    await user.click(within(dialog).getByRole("button", { name: "지우기" }));
    await user.click(within(dialog).getByRole("button", { name: "취소" }));
    await user.keyboard("{Escape}");

    expect(screen.getByRole("dialog")).toBeTruthy();
    release();
    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
  });

  test("뒤쪽의 마지막 문서를 지우면 빈 쪽을 남기지 않고 앞 쪽으로 돌아간다", async () => {
    const page = Array.from({ length: 50 }, (_, index) =>
      documentRow({ title: `문서 ${String(index + 1)}.pdf` }),
    );
    const last = documentRow({ title: "마지막 문서.pdf", source: "upload" });
    let gone = false;
    serve(page, { total: 51 });
    network.use(
      http.get(api("/admin/documents"), ({ request }) => {
        const after = new URL(request.url).searchParams.get("after");
        const total = gone ? 50 : 51;
        if (after === null) {
          return HttpResponse.json({ documents: page, total });
        }
        return HttpResponse.json({ documents: gone ? [] : [last], total });
      }),
      http.delete(api("/ingest/documents"), () => {
        gone = true;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    const pager = await screen.findByRole("navigation", { name: "쪽 넘기기" });
    await user.click(within(pager).getByRole("button", { name: "다음" }));
    await user.click(await screen.findByRole("button", { name: "지우기 마지막 문서.pdf" }));

    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "지우기" }));

    expect(await screen.findByText("1 / 1")).toBeTruthy();
    expect(screen.getByRole("link", { name: "문서 1.pdf" })).toBeTruthy();
    expect(screen.queryByText(/아직 문서가 없습니다/u)).toBeNull();
    expect(screen.queryByText("0–-1")).toBeNull();
  });

  test("원천 목록을 읽지 못하면 알리고 문서 표는 그대로 보인다", async () => {
    serve([documentRow({ title: "올린 문서.pdf" })]);
    network.use(
      http.get(api("/admin/sources"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );

    renderPage(<DocumentsPage />);

    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText("원천 목록을 읽지 못했습니다")).toBeTruthy();
    // 읽은 원천이 없으면 단추가 보이지 않는다고 알린다(마지막으로 읽은 목록이 있을 때의 안내와 다르다).
    expect(
      within(alert).getByText(/읽을 때까지 지우기와 복구 단추가 보이지 않습니다/u),
    ).toBeTruthy();
    // 두 읽기의 끝나는 순서는 정해져 있지 않으므로 문서 줄도 기다린다.
    expect(await screen.findByRole("link", { name: "올린 문서.pdf" })).toBeTruthy();
  });

  test("지우기는 확인 창을 거쳐 수집 API 의 삭제 요청으로 가고 목록을 다시 읽는다", async () => {
    const served = serve([
      documentRow({ title: "올린 문서.pdf", key: "올린 문서.pdf", source: "upload" }),
    ]);
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    await user.click(await screen.findByRole("button", { name: "지우기 올린 문서.pdf" }));

    const dialog = screen.getByRole("dialog", { name: "올린 문서.pdf 문서를 지웁니다" });
    expect(within(dialog).getByText(/30일 안에는/u)).toBeTruthy();
    expect(served.deletes()).toHaveLength(0);
    const readsBefore = served.listQueries().length;

    await user.click(within(dialog).getByRole("button", { name: "지우기" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(served.deletes()).toHaveLength(1);
    expect(served.deletes()[0]?.get("source")).toBe("upload");
    expect(served.deletes()[0]?.get("key")).toBe("올린 문서.pdf");
    await waitFor(() => {
      expect(served.listQueries().length).toBeGreaterThan(readsBefore);
    });
  });

  test("취소하면 요청을 보내지 않고 창이 닫힌다", async () => {
    const served = serve([documentRow({ title: "올린 문서.pdf", source: "upload" })]);
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    await user.click(await screen.findByRole("button", { name: "지우기 올린 문서.pdf" }));

    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "취소" }));

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(served.deletes()).toHaveLength(0);
  });

  test("서버가 지우지 못하면 창 안에 까닭을 보이고 창은 닫히지 않는다", async () => {
    serve([documentRow({ title: "올린 문서.pdf", source: "upload" })]);
    network.use(
      http.delete(api("/ingest/documents"), () =>
        HttpResponse.json(problem("source_change_in_progress", "진행 중", 409), { status: 409 }),
      ),
    );
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    await user.click(await screen.findByRole("button", { name: "지우기 올린 문서.pdf" }));

    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "지우기" }));

    const dialog = await screen.findByRole("dialog");
    expect(
      await within(dialog).findByText(/앞선 지우기, 복구, 그룹 옮기기가 아직 끝나지 않았습니다/u),
    ).toBeTruthy();
  });

  test("임시 삭제한 문서에는 복구 단추가 있고 누르면 관리 API 로 복구한다", async () => {
    const deleted = documentRow({
      title: "지운 문서.pdf",
      overall_status: "deleted",
      deleted_at: "2026-11-30T00:00:00Z",
    });
    const served = serve([deleted]);
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    await user.click(await screen.findByRole("switch", { name: "지운 문서도 보기" }));

    await user.click(await screen.findByRole("button", { name: "복구 지운 문서.pdf" }));

    await waitFor(() => {
      expect(served.restores()).toEqual([deleted.id]);
    });
  });
});

describe("파일 올리기의 그룹 칸", () => {
  test("첫 선택은 기본 그룹이고 기본 그룹 옆에 (기본)이 붙는다", async () => {
    serve([documentRow()]);
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    const dialog = await openUpload(user);

    await within(dialog).findByRole("option", { name: "기본 (기본)" });

    const field = within(dialog).getByLabelText<HTMLSelectElement>("그룹");
    expect(field.value).toBe(aGroupId("기본"));
    expect(
      within(field)
        .getAllByRole("option")
        .map((option) => option.textContent),
    ).toEqual(["기본 (기본)", "설비 매뉴얼", "보관 문서"]);
    expect(
      within(dialog).getByText(
        "올린 문서가 들어갈 그룹입니다. 이 그룹이 든 지식베이스에서 검색됩니다.",
      ),
    ).toBeTruthy();
    expect(within(dialog).queryByText(/검색되지 않습니다/u)).toBeNull();
  });

  test("어느 지식베이스에도 들지 않은 그룹을 고르면 칸 아래에 검색되지 않는다는 경고가 뜬다", async () => {
    serve([documentRow()]);
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    const dialog = await openUpload(user);
    await within(dialog).findByRole("option", { name: "보관 문서" });

    await user.selectOptions(within(dialog).getByLabelText("그룹"), "보관 문서");

    expect(
      within(dialog).getByText(
        "보관 문서 그룹은 어느 지식베이스에도 들어 있지 않아 올린 문서가 검색되지 않습니다.",
      ),
    ).toBeTruthy();
    // 지식베이스에 든 그룹으로 되돌리면 경고가 걷힌다.
    await user.selectOptions(within(dialog).getByLabelText("그룹"), "설비 매뉴얼");
    expect(within(dialog).queryByText(/검색되지 않습니다/u)).toBeNull();
  });

  test("고른 그룹의 UUID 가 수집 API 의 group 칸에 실린다", async () => {
    const served = serve([documentRow()]);
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    const dialog = await openUpload(user);
    await within(dialog).findByRole("option", { name: "설비 매뉴얼" });

    await user.selectOptions(within(dialog).getByLabelText("그룹"), "설비 매뉴얼");
    await user.upload(within(dialog).getByLabelText("올릴 파일"), pdf("점검 일지.pdf"));

    await within(dialog).findByText("올렸습니다. 차례가 오면 수집합니다.");
    expect(served.uploads().map((upload) => upload.group)).toEqual([aGroupId("설비 매뉴얼")]);
  });

  test("고른 그룹이 그사이 삭제되면 목록을 다시 읽은 뒤 기본 그룹으로 올린다", async () => {
    const served = serve([documentRow()]);
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    const dialog = await openUpload(user);
    await within(dialog).findByRole("option", { name: "설비 매뉴얼" });
    await user.selectOptions(within(dialog).getByLabelText("그룹"), "설비 매뉴얼");

    network.use(
      http.get(api("/admin/groups"), () =>
        HttpResponse.json({ groups: GROUPS.filter((entry) => entry.name !== "설비 매뉴얼") }),
      ),
    );
    // SWR 은 방금 읽은 2초 안의 포커스 읽기를 겹침으로 거른다. 그 간격이 지난 뒤 포커스를 준다.
    await new Promise((resolve) => setTimeout(resolve, 2_200));
    fireEvent.focus(window);
    await waitFor(() => {
      expect(within(dialog).queryByRole("option", { name: "설비 매뉴얼" })).toBeNull();
    });
    await user.upload(within(dialog).getByLabelText("올릴 파일"), pdf("점검 일지.pdf"));

    await within(dialog).findByText("올렸습니다. 차례가 오면 수집합니다.");
    expect(served.uploads().map((upload) => upload.group)).toEqual([aGroupId("기본")]);
  }, 15_000);

  test("올리는 동안에는 그룹을 바꾸지 못한다", async () => {
    serve([documentRow()]);
    // 고정한 지연 대신 응답을 직접 풀어, 부하가 있는 실행에서도 올리는 도중의 모습을 놓치지 않는다.
    let release: () => void = () => undefined;
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    network.use(
      http.post(api("/ingest/documents"), async () => {
        await held;
        return HttpResponse.json(
          { action: "created", document_id: "0190f2c1-0000-7000-8000-00000000ffff", job_id: null },
          { status: 202 },
        );
      }),
    );
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    const dialog = await openUpload(user);
    await within(dialog).findByRole("option", { name: "기본 (기본)" });

    await user.upload(within(dialog).getByLabelText("올릴 파일"), pdf("가.pdf"));

    expect(within(dialog).getByLabelText<HTMLSelectElement>("그룹").disabled).toBe(true);
    release();
    await within(dialog).findByText("올렸습니다. 차례가 오면 수집합니다.");
    expect(within(dialog).getByLabelText<HTMLSelectElement>("그룹").disabled).toBe(false);
  });
});

describe("그룹 열과 그룹 거르기", () => {
  test("표에 그룹 열이 있고 문서의 그룹 이름이 보인다", async () => {
    serve([
      documentRow({
        title: "점검 일지.pdf",
        group: "설비 매뉴얼",
        group_id: aGroupId("설비 매뉴얼"),
      }),
    ]);
    renderPage(<DocumentsPage />);

    const table = await screen.findByRole("table", { name: "문서" });

    const headers = within(table)
      .getAllByRole("columnheader")
      .map((header) => header.textContent);
    expect(headers).toEqual(["제목", "원천", "그룹", "상태", "조각", "갱신", "동작"]);
    expect(within(table).getByText("설비 매뉴얼")).toBeTruthy();
  });

  test("그룹 선택지는 그룹 목록의 이름이고 첫째는 모든 그룹이다", async () => {
    serve([documentRow()]);
    renderPage(<DocumentsPage />);
    await screen.findByRole("table", { name: "문서" });

    await waitFor(() => {
      const options = within(screen.getByLabelText("그룹"))
        .getAllByRole("option")
        .map((option) => option.textContent);
      expect(options).toEqual(["모든 그룹", "기본", "설비 매뉴얼", "보관 문서"]);
    });
  });

  test("그룹을 고르면 그 UUID 로 읽고 주소의 질의도 바뀐다", async () => {
    const served = serve([documentRow()]);
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    await screen.findByRole("table", { name: "문서" });
    await within(screen.getByLabelText("그룹")).findByRole("option", { name: "설비 매뉴얼" });

    await user.selectOptions(screen.getByLabelText("그룹"), "설비 매뉴얼");

    await waitFor(() => {
      expect(served.listQueries().at(-1)?.get("group")).toBe(aGroupId("설비 매뉴얼"));
    });
    expect(location.search).toBe(`?group=${aGroupId("설비 매뉴얼")}`);
    // 모든 그룹으로 되돌리면 주소의 질의도 지운다. 같은 거르기는 앞서 읽은 결과를 다시 쓰므로 요청 수가 아니라 선택값으로 본다.
    await user.selectOptions(screen.getByLabelText("그룹"), "모든 그룹");
    expect(location.search).toBe("");
    expect(screen.getByLabelText<HTMLSelectElement>("그룹").value).toBe("");
  });

  test("주소의 group 질의로 열면 그 그룹으로 걸러 읽고 선택지에도 보인다", async () => {
    history.replaceState(null, "", `/documents?group=${aGroupId("설비 매뉴얼")}`);
    const served = serve([documentRow()]);
    renderPage(<DocumentsPage />);
    await screen.findByRole("table", { name: "문서" });

    expect(served.listQueries()[0]?.get("group")).toBe(aGroupId("설비 매뉴얼"));
    await waitFor(() => {
      expect(screen.getByLabelText<HTMLSelectElement>("그룹").value).toBe(aGroupId("설비 매뉴얼"));
    });
  });

  test("어느 지식베이스에도 들지 않은 그룹으로 거르면 까닭과 지식베이스 목록으로 가는 링크를 보인다", async () => {
    history.replaceState(null, "", `/documents?group=${aGroupId("보관 문서")}`);
    serve([
      documentRow({
        title: "신사업 검토 보고서.pdf",
        group: "보관 문서",
        overall_status: "no_knowledge_base",
        indexes: [],
      }),
    ]);

    renderPage(<DocumentsPage />);

    await screen.findByRole("table", { name: "문서" });
    expect(
      await screen.findByText(
        "보관 문서 그룹은 어느 지식베이스에도 들어 있지 않아 이 문서들이 검색되지 않습니다.",
      ),
    ).toBeTruthy();
    const link = screen.getByRole("link", { name: "그룹을 지식베이스에 넣기" });
    expect(link.getAttribute("href")).toBe("/knowledge-bases");
  });

  test("상태까지 걸러 목록이 비어도 지식베이스에 들지 않은 그룹의 안내는 남는다", async () => {
    history.replaceState(null, "", `/documents?group=${aGroupId("보관 문서")}`);
    serve([]);

    renderPage(<DocumentsPage />);

    expect(await screen.findByText("조건에 맞는 문서가 없습니다.")).toBeTruthy();
    expect(
      await screen.findByText(
        "보관 문서 그룹은 어느 지식베이스에도 들어 있지 않아 이 문서들이 검색되지 않습니다.",
      ),
    ).toBeTruthy();
  });

  test("지식베이스에 든 그룹으로 거르거나 그룹으로 거르지 않으면 그 안내가 없다", async () => {
    history.replaceState(null, "", `/documents?group=${aGroupId("설비 매뉴얼")}`);
    serve([documentRow({ group: "설비 매뉴얼" })]);
    renderPage(<DocumentsPage />);
    await screen.findByRole("table", { name: "문서" });
    await waitFor(() => {
      expect(screen.getByLabelText<HTMLSelectElement>("그룹").value).toBe(aGroupId("설비 매뉴얼"));
    });
    expect(screen.queryByRole("link", { name: "그룹을 지식베이스에 넣기" })).toBeNull();
  });

  test("그룹으로 거르지 않으면 지식베이스 없음인 문서가 있어도 그 안내가 없다", async () => {
    serve([documentRow({ overall_status: "no_knowledge_base", indexes: [] })]);
    renderPage(<DocumentsPage />);
    await screen.findByRole("table", { name: "문서" });
    expect(screen.queryByRole("link", { name: "그룹을 지식베이스에 넣기" })).toBeNull();
  });

  test("UUID 모양이 아닌 group 질의는 무시하고 모든 그룹으로 읽는다", async () => {
    history.replaceState(null, "", "/documents?group=설비");
    const served = serve([documentRow()]);
    renderPage(<DocumentsPage />);
    await screen.findByRole("table", { name: "문서" });

    expect(served.listQueries()[0]?.has("group")).toBe(false);
  });
});

describe("파일 올리기", () => {
  test("창을 열면 끌어 놓는 자리와 파일 고르기, 상한과 원천 안내가 보인다", async () => {
    serve([documentRow()]);
    signedIn({ max_upload_mb: 100 });
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);

    const dialog = await openUpload(user);

    expect(within(dialog).getByText("파일을 여기에 끌어 놓으세요")).toBeTruthy();
    expect(within(dialog).getByRole("button", { name: "파일 고르기" })).toBeTruthy();
    expect(within(dialog).getByText(/하나에 100MB까지 받습니다/u)).toBeTruthy();
  });

  test("고른 파일은 원천 upload, 키는 파일 이름으로 올라가고 받았다고 보이며 목록을 다시 읽는다", async () => {
    const served = serve([documentRow()]);
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    const dialog = await openUpload(user);
    // 그룹 목록은 따로 읽으므로 기본 그룹이 선택지에 설 때까지 기다린다.
    await within(dialog).findByRole("option", { name: "기본 (기본)" });
    const readsBefore = served.listQueries().length;

    await user.upload(within(dialog).getByLabelText("올릴 파일"), pdf("점검 일지 2026-11.pdf"));

    expect(await within(dialog).findByText("올렸습니다. 차례가 오면 수집합니다.")).toBeTruthy();
    // 그룹을 고르지 않았으면 첫 선택인 기본 그룹의 UUID 가 간다.
    expect(served.uploads()).toEqual([
      {
        key: "점검 일지 2026-11.pdf",
        source: "upload",
        group: aGroupId("기본"),
        file: "점검 일지 2026-11.pdf",
      },
    ]);
    await waitFor(() => {
      expect(served.listQueries().length).toBeGreaterThan(readsBefore);
    });
  });

  test("끌어다 놓아도 같은 요청이 간다", async () => {
    const served = serve([documentRow()]);
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    const dialog = await openUpload(user);
    const zone = within(dialog).getByTestId("drop-zone");

    const file = pdf("끌어온 문서.pdf");
    await act(async () => {
      zone.dispatchEvent(
        Object.assign(new Event("drop", { bubbles: true, cancelable: true }), {
          dataTransfer: { files: [file] },
        }),
      );
      await Promise.resolve();
    });

    await within(dialog).findByText("올렸습니다. 차례가 오면 수집합니다.");
    expect(served.uploads().map((upload) => upload.key)).toEqual(["끌어온 문서.pdf"]);
  });

  test("파일이 여럿이면 한 번에 하나씩 차례로 보낸다", async () => {
    const order: string[] = [];
    let running = 0;
    let overlapped = false;
    serve([documentRow()]);
    network.use(
      http.post(api("/ingest/documents"), async ({ request }) => {
        running += 1;
        overlapped ||= running > 1;
        const form = await request.formData();
        order.push(textOf(form, "key"));
        await new Promise((resolve) => setTimeout(resolve, 30));
        running -= 1;
        return HttpResponse.json(
          { action: "created", document_id: "0190f2c1-0000-7000-8000-00000000ffff", job_id: null },
          { status: 202 },
        );
      }),
    );
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    const dialog = await openUpload(user);

    await user.upload(within(dialog).getByLabelText("올릴 파일"), [
      pdf("가.pdf"),
      pdf("나.pdf"),
      pdf("다.pdf"),
    ]);

    await waitFor(() => {
      expect(within(dialog).getAllByText("올렸습니다. 차례가 오면 수집합니다.")).toHaveLength(3);
    });
    expect(order).toEqual(["가.pdf", "나.pdf", "다.pdf"]);
    expect(overlapped).toBe(false);
  });

  test("지원하지 않는 형식은 보내기 전에 거절하고 요청을 보내지 않는다", async () => {
    const served = serve([documentRow()]);
    const user = userEvent.setup({ applyAccept: false });
    renderPage(<DocumentsPage />);
    const dialog = await openUpload(user);

    await user.upload(
      within(dialog).getByLabelText("올릴 파일"),
      new File(["x"], "회의록.pptx", { type: "application/vnd.ms-powerpoint" }),
    );

    expect(
      await within(dialog).findByText("이 형식은 받지 않습니다. PDF, DOCX, HWPX만 받습니다."),
    ).toBeTruthy();
    expect(within(dialog).getByText("회의록.pptx")).toBeTruthy();
    expect(served.uploads()).toHaveLength(0);
  });

  test("상한을 넘는 파일은 MB 로 적어 거절하고 요청을 보내지 않는다", async () => {
    const served = serve([documentRow()]);
    signedIn({ max_upload_mb: 1 });
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    const dialog = await openUpload(user);

    await user.upload(within(dialog).getByLabelText("올릴 파일"), pdf("도면 묶음.pdf", 1_048_577));

    expect(
      await within(dialog).findByText("1MB를 넘어 올릴 수 없습니다. 파일을 나눠 올리세요."),
    ).toBeTruthy();
    expect(served.uploads()).toHaveLength(0);
  });

  test("한 묶음에서 거절된 파일이 있어도 받을 수 있는 파일은 올린다", async () => {
    const served = serve([documentRow()]);
    const user = userEvent.setup({ applyAccept: false });
    renderPage(<DocumentsPage />);
    const dialog = await openUpload(user);

    await user.upload(within(dialog).getByLabelText("올릴 파일"), [
      new File(["x"], "회의록.pptx"),
      pdf("점검 일지.pdf"),
    ]);

    await within(dialog).findByText("올렸습니다. 차례가 오면 수집합니다.");
    expect(within(dialog).getByText(/이 형식은 받지 않습니다/u)).toBeTruthy();
    expect(served.uploads().map((upload) => upload.key)).toEqual(["점검 일지.pdf"]);
  });

  test("서버의 413은 그 파일의 자리에 크기 상한으로 보이고 다음 파일은 이어서 올린다", async () => {
    serve([documentRow()]);
    let calls = 0;
    network.use(
      http.post(api("/ingest/documents"), () => {
        calls += 1;
        return calls === 1
          ? HttpResponse.json(problem("upload_too_large", "너무 큼", 413), { status: 413 })
          : HttpResponse.json(
              {
                action: "created",
                document_id: "0190f2c1-0000-7000-8000-00000000ffff",
                job_id: null,
              },
              { status: 202 },
            );
      }),
    );
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    const dialog = await openUpload(user);

    await user.upload(within(dialog).getByLabelText("올릴 파일"), [pdf("큰.pdf"), pdf("작은.pdf")]);

    expect(
      await within(dialog).findByText("100MB를 넘어 올릴 수 없습니다. 파일을 나눠 올리세요."),
    ).toBeTruthy();
    expect(await within(dialog).findByText("올렸습니다. 차례가 오면 수집합니다.")).toBeTruthy();
  });

  test("서버의 415는 그 파일의 자리에 형식 안내로 보인다", async () => {
    serve([documentRow()]);
    network.use(
      http.post(api("/ingest/documents"), () =>
        HttpResponse.json(problem("unsupported_media_type", "형식", 415), { status: 415 }),
      ),
    );
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    const dialog = await openUpload(user);

    await user.upload(within(dialog).getByLabelText("올릴 파일"), pdf("깨진.pdf"));

    expect(
      await within(dialog).findByText("이 형식은 받지 않습니다. PDF, DOCX, HWPX만 받습니다."),
    ).toBeTruthy();
  });

  test("서버에 닿지 못한 파일은 그 까닭을 적고 받았다고 하지 않는다", async () => {
    serve([documentRow()]);
    network.use(http.post(api("/ingest/documents"), () => HttpResponse.error()));
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    const dialog = await openUpload(user);

    await user.upload(within(dialog).getByLabelText("올릴 파일"), pdf("점검 일지.pdf"));

    expect(
      await within(dialog).findByText("서버에 닿지 못했습니다. 잠시 뒤에 다시 하세요."),
    ).toBeTruthy();
    expect(within(dialog).queryByText("올렸습니다. 차례가 오면 수집합니다.")).toBeNull();
  });

  test("올리는 동안은 진행을 알리고 파일을 더 고르지 못한다", async () => {
    serve([documentRow()]);
    let release: () => void = () => undefined;
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    network.use(
      http.post(api("/ingest/documents"), async () => {
        await held;
        return HttpResponse.json(
          { action: "created", document_id: "0190f2c1-0000-7000-8000-00000000ffff", job_id: null },
          { status: 202 },
        );
      }),
    );
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    const dialog = await openUpload(user);

    await user.upload(within(dialog).getByLabelText("올릴 파일"), pdf("점검 일지.pdf"));

    expect(
      await within(dialog).findByRole("progressbar", { name: "점검 일지.pdf 올리는 중" }),
    ).toBeTruthy();
    expect(
      within(dialog).getByRole("button", { name: "다른 파일 고르기" }).hasAttribute("disabled"),
    ).toBe(true);

    release();
    await within(dialog).findByText("올렸습니다. 차례가 오면 수집합니다.");
    expect(
      within(dialog).getByRole("button", { name: "다른 파일 고르기" }).hasAttribute("disabled"),
    ).toBe(false);
  });

  test("올리는 도중 창을 닫으면 보내던 요청을 끊고 남은 파일은 보내지 않는다", async () => {
    const started: string[] = [];
    serve([documentRow()]);
    network.use(
      http.post(api("/ingest/documents"), async ({ request }) => {
        const form = await request.formData();
        started.push(textOf(form, "key"));
        await new Promise((resolve) => setTimeout(resolve, 5_000));
        return HttpResponse.json({}, { status: 202 });
      }),
    );
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    let dialog = await openUpload(user);
    await user.upload(within(dialog).getByLabelText("올릴 파일"), [pdf("가.pdf"), pdf("나.pdf")]);
    await within(dialog).findByRole("progressbar", { name: "가.pdf 올리는 중" });
    await waitFor(() => {
      expect(started).toEqual(["가.pdf"]);
    });

    await user.click(within(dialog).getByRole("button", { name: "닫기" }));

    expect(screen.queryByRole("dialog")).toBeNull();
    // 남은 파일은 보내지 않는다.
    await new Promise((resolve) => setTimeout(resolve, 200));
    expect(started).toEqual(["가.pdf"]);

    // 다시 열면 보내던 파일과 올리지 못한 파일이 모두 끊긴 채로 보인다. 보내던 요청이 5초 기다리는 대신 끊겼다는 증거다.
    // 보내던 파일은 서버가 받았는지 알 수 없어 문서 목록을 확인하게 하고, 보낸 적 없는 파일만 올리지 못했다고 쓴다.
    dialog = await openUpload(user);
    expect(await within(dialog).findAllByText(/서버가 이미 받았을 수 있으니/u)).toHaveLength(1);
    expect(within(dialog).getAllByText(/창을 닫아 올리지 못했습니다/u)).toHaveLength(1);
    expect(within(dialog).queryByRole("progressbar")).toBeNull();
  });

  test("Esc 로도 창이 닫힌다", async () => {
    serve([documentRow()]);
    const user = userEvent.setup();
    renderPage(<DocumentsPage />);
    await openUpload(user);

    await user.keyboard("{Escape}");

    expect(screen.queryByRole("dialog")).toBeNull();
  });
});
