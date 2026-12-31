// 지식베이스 하나의 화면(`/knowledge-bases/<UUID>`, group-kb 티켓 06). 이름과 설명과 UUID, 색인(재색인 경고와 시작, 진행), 든 그룹,
// 설정, 설치가 정하는 것의 순서와 없는 UUID 의 안내를 본다. 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다.

import type { components } from "@rag-engine/api-client";
import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, test, vi } from "vitest";
import type { KnowledgeBaseDetail } from "../../api/knowledgeBases";
import { GROUP_DELETED } from "../../format/groups";
import { KNOWLEDGE_BASE_DELETED } from "../../format/knowledgeBases";
import { serveGroupsApi } from "../../testing/groupServer";
import { aGroupDetail } from "../../testing/groups";
import { aGroupId, aKnowledgeBaseId } from "../../testing/ids";
import { serveKnowledgeBasesApi } from "../../testing/knowledgeBaseServer";
import {
  aKnowledgeBaseDetail,
  aKnowledgeBaseGroup,
  anInstallation,
  anInstallationWithoutReranker,
} from "../../testing/knowledgeBases";
import { aLastReindex, anIndexVersion } from "../../testing/reindexHistory";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn, visited } from "../../testing/session";
import { KnowledgeBasePage } from "./KnowledgeBasePage";

const SETTINGS_CHUNKING = { strategy: "structure_first", max_tokens: 512, overlap_tokens: 64 };

const DEFAULT = aKnowledgeBaseDetail("default", {
  groups: [aKnowledgeBaseGroup("기본", { is_default: true, document_count: 12 })],
});
const FILLED = aKnowledgeBaseDetail("설비 지식베이스", {
  description: "설비 매뉴얼과 점검 기록",
  document_count: 312,
  chunk_count: 4710,
  groups: [
    aKnowledgeBaseGroup("설비 매뉴얼", { document_count: 300 }),
    aKnowledgeBaseGroup("점검 기록", { document_count: 12 }),
  ],
});
const EMPTY = aKnowledgeBaseDetail("보관", { groups: [], document_count: 0, chunk_count: 0 });
const NEEDS_REINDEX = aKnowledgeBaseDetail("재색인 필요", {
  reindex_needed: true,
  reindex_reasons: ["chunking_settings_changed"],
  settings: {
    ...aKnowledgeBaseDetail("재색인 필요").settings,
    chunking: { strategy: "heading", max_tokens: 768, overlap_tokens: 96 },
  },
});
const EMBEDDING_CHANGED = aKnowledgeBaseDetail("임베딩 바뀜", {
  reindex_needed: true,
  reindex_reasons: ["embedding_changed"],
});
const BUILDING = aKnowledgeBaseDetail("만드는 중", {
  reindex_needed: true,
  reindex_reasons: ["chunker_changed"],
  building: {
    index_version_id: "0190f2c1-0000-7000-8000-0000000000d4",
    number: 4,
    total: 10,
    pending: 5,
    indexed: 5,
    failed: 0,
  },
});

const ALL = [DEFAULT, FILLED, EMPTY, NEEDS_REINDEX, EMBEDDING_CHANGED, BUILDING];

function open(name: string, knowledgeBases = ALL) {
  signedIn();
  const server = serveKnowledgeBasesApi(knowledgeBases);
  renderPage(<KnowledgeBasePage id={aKnowledgeBaseId(name)} />);
  return server;
}

describe("지식베이스의 정보", () => {
  test("경로 줄, 제목, 설명, UUID 를 보인다. 경로의 지식베이스는 목록으로 가는 링크다", async () => {
    open("설비 지식베이스");

    expect(await screen.findByRole("heading", { level: 1, name: "설비 지식베이스" })).toBeTruthy();
    const path = screen.getByRole("navigation", { name: "경로" });
    expect(within(path).getByRole("link", { name: "지식베이스" }).getAttribute("href")).toBe(
      "/knowledge-bases",
    );
    expect(screen.getByText("설비 매뉴얼과 점검 기록")).toBeTruthy();
    expect(screen.getByText(aKnowledgeBaseId("설비 지식베이스"))).toBeTruthy();
  });

  test("기본 지식베이스에는 기본 표지가 붙는다", async () => {
    open("default");

    await screen.findByRole("heading", { level: 1, name: "default" });
    expect(screen.getAllByText("기본").length).toBeGreaterThan(0);
  });

  test("색인 절은 현재 색인 버전과 문서와 조각의 수를 보인다", async () => {
    open("설비 지식베이스");

    const section = (await screen.findByRole("heading", { name: "색인" })).closest("section");
    expect(section?.textContent).toContain("3");
    expect(section?.textContent).toContain("312");
    expect(section?.textContent).toContain("4,710");
  });

  test("든 그룹의 이름은 그 그룹 화면으로 가는 링크이고 문서 수가 붙는다", async () => {
    open("설비 지식베이스");

    const list = await screen.findByRole("list", { name: "든 그룹" });
    expect(
      within(list)
        .getAllByRole("link")
        .map((link) => [link.textContent, link.getAttribute("href")]),
    ).toEqual([
      ["설비 매뉴얼", `/groups/${aGroupId("설비 매뉴얼")}`],
      ["점검 기록", `/groups/${aGroupId("점검 기록")}`],
    ]);
    expect(within(list).getByText("300")).toBeTruthy();
  });

  test("든 그룹이 없으면 그 사실을 알린다", async () => {
    open("보관");

    expect(await screen.findByText("든 그룹이 없습니다.")).toBeTruthy();
  });

  test("설정 칸이 읽은 청킹과 리랭커와 최소 점수 기본값으로 서 있다(고치는 흐름은 설정 시험이 본다)", async () => {
    open("설비 지식베이스", [
      {
        ...FILLED,
        settings: { ...FILLED.settings, chunking: SETTINGS_CHUNKING, min_score: 0.3 },
      },
    ]);

    const settings = (await screen.findByRole("heading", { name: "설정" })).closest("section");
    const section = within(settings ?? document.body);
    expect(section.getByRole("combobox", { name: "청킹 전략" }).textContent).toContain("구조 우선");
    expect(
      section.getByRole("textbox", { name: "조각 최대 크기(토큰)" }).getAttribute("value"),
    ).toBe("512");
    expect(section.getByRole("textbox", { name: "겹침(토큰)" }).getAttribute("value")).toBe("64");
    expect(section.getByRole("switch", { name: "리랭커 사용" }).getAttribute("aria-checked")).toBe(
      null,
    );
    expect(section.getByRole("textbox", { name: /^최소 점수 기본값/u }).getAttribute("value")).toBe(
      "0.3",
    );
  });

  test("설치가 정하는 임베딩 모델과 리랭커 모델을 보인다", async () => {
    open("설비 지식베이스");

    const install = (await screen.findByRole("heading", { name: "설치가 정하는 것" })).closest(
      "section",
    );
    expect(install?.textContent).toContain("BAAI/bge-m3");
    expect(install?.textContent).toContain("1024");
    expect(install?.textContent).toContain("BAAI/bge-reranker-v2-m3");
  });

  test("설치에 리랭커 서버가 없으면 그 사실을 알린다", async () => {
    signedIn();
    serveKnowledgeBasesApi([FILLED], { installation: anInstallationWithoutReranker() });
    renderPage(<KnowledgeBasePage id={aKnowledgeBaseId("설비 지식베이스")} />);

    expect(await screen.findByText("설치에 리랭커 서버가 없습니다.")).toBeTruthy();
  });
});

describe("재색인", () => {
  test("재색인이 필요 없으면 경고가 없다", async () => {
    open("설비 지식베이스");

    await screen.findByRole("heading", { level: 1, name: "설비 지식베이스" });
    expect(screen.queryByText("다시 색인해야 합니다")).toBeNull();
    expect(screen.queryByRole("button", { name: "재색인 시작" })).toBeNull();
  });

  test("청킹을 바꿨으면 바뀐 값이 든 경고와 시작 단추를 보인다", async () => {
    open("재색인 필요");

    expect(await screen.findByText("다시 색인해야 합니다")).toBeTruthy();
    expect(
      screen.getByText(
        "청킹 설정을 바꿨습니다(조각 최대 크기 512 → 768, 겹침 64 → 96). 재색인하는 동안 검색은 지금의 색인 버전 3으로 답합니다.",
      ),
    ).toBeTruthy();
    expect(screen.getByRole("button", { name: "재색인 시작" })).toBeTruthy();
  });

  test("임베딩 모델이 바뀌었으면 검색이 오류로 답할 수 있다는 경고를 보인다", async () => {
    open("임베딩 바뀜");

    expect(
      await screen.findByText(
        "설치의 임베딩 모델이 바뀌었습니다. 재색인이 끝날 때까지 이 지식베이스의 검색이 오류로 답할 수 있습니다.",
      ),
    ).toBeTruthy();
    expect(screen.queryByText(/지금의 색인 버전/u)).toBeNull();
  });

  test("시작을 누르면 이 지식베이스의 UUID 로 요청하고 진행 줄로 바뀐다", async () => {
    const server = open("재색인 필요");
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "재색인 시작" }));

    expect(await screen.findByText("다시 색인하는 중입니다")).toBeTruthy();
    expect(server.calls).toEqual([
      {
        method: "POST",
        path: `/api/v1/admin/knowledge-bases/${aKnowledgeBaseId("재색인 필요")}/reindex`,
        body: null,
      },
    ]);
    expect(screen.queryByRole("button", { name: "재색인 시작" })).toBeNull();
  });

  test("다른 운영자가 먼저 시작해 거절되면 알림을 보이고 화면을 서버에서 다시 읽는다", async () => {
    const server = open("재색인 필요");
    const user = userEvent.setup();
    const start = await screen.findByRole("button", { name: "재색인 시작" });
    network.use(
      http.post(api("/admin/knowledge-bases/:id/reindex"), () =>
        HttpResponse.json(problem("reindex_in_progress", "재색인이 돌고 있습니다", 409), {
          status: 409,
        }),
      ),
    );

    await user.click(start);

    // 거절된 뒤 화면은 바로 다시 읽는다. 이 서버는 만드는 중인 버전을 두지 않았으므로 경고와 알림이 함께 선다.
    expect(await screen.findByText("재색인을 시작하지 못했습니다")).toBeTruthy();
    expect(server.detailReads()).toBeGreaterThanOrEqual(2);
  });

  test("거절된 뒤 다른 운영자의 재색인이 끝나도 옛 거절 알림이 다시 나타나지 않는다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      open("재색인 필요");
      const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
      const start = await screen.findByRole("button", { name: "재색인 시작" });
      // 거절된 뒤의 읽기는 다른 운영자가 시작한 재색인을 보이고, 5초 뒤의 읽기는 그 재색인이 끝난 지식베이스를 보인다.
      let finished = false;
      network.use(
        http.post(api("/admin/knowledge-bases/:id/reindex"), () =>
          HttpResponse.json(problem("reindex_in_progress", "재색인이 돌고 있습니다", 409), {
            status: 409,
          }),
        ),
        http.get(api("/admin/knowledge-bases/:id"), () =>
          HttpResponse.json({
            ...(finished
              ? { ...NEEDS_REINDEX, reindex_needed: false, reindex_reasons: [] }
              : { ...NEEDS_REINDEX, building: BUILDING.building }),
            installation: anInstallation(),
          }),
        ),
      );

      await user.click(start);
      expect(await screen.findByText("다시 색인하는 중입니다")).toBeTruthy();
      expect(screen.queryByText("재색인을 시작하지 못했습니다")).toBeNull();

      finished = true;
      await act(async () => {
        await vi.advanceTimersByTimeAsync(5_500);
      });

      await waitFor(() => {
        expect(screen.queryByText("다시 색인하는 중입니다")).toBeNull();
      });
      expect(screen.queryByText("재색인을 시작하지 못했습니다")).toBeNull();
    } finally {
      vi.useRealTimers();
    }
  });

  test("재색인이 도는 지식베이스는 경고 대신 진행 줄을 보이고 단추가 없다", async () => {
    open("만드는 중");

    expect(await screen.findByText("다시 색인하는 중입니다")).toBeTruthy();
    expect(screen.getByRole("progressbar", { name: "재색인 진행" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "재색인 시작" })).toBeNull();
    expect(screen.queryByText("다시 색인해야 합니다")).toBeNull();
  });
});

const CANDIDATES = [
  aGroupDetail("설비 매뉴얼", { document_count: 300 }),
  aGroupDetail("점검 기록", { document_count: 12 }),
  aGroupDetail("안전 규정", { document_count: 7 }),
  aGroupDetail("교육 자료", { document_count: 5 }),
];

type Rejections = Readonly<
  Record<string, { readonly code: components["schemas"]["ErrorCode"]; readonly status: number }>
>;

/** 설비 지식베이스(든 그룹은 설비 매뉴얼과 점검 기록)를 열고 서버에 그룹 넷을 둔다. */
function openToAdd(rejected: Rejections = {}) {
  signedIn();
  serveGroupsApi(CANDIDATES);
  const server = serveKnowledgeBasesApi(ALL, { groups: CANDIDATES, rejected });
  renderPage(<KnowledgeBasePage id={aKnowledgeBaseId("설비 지식베이스")} />);
  return server;
}

async function openAddDialog(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole("button", { name: "그룹 넣기" }));
  return screen.findByRole("dialog", { name: "설비 지식베이스에 그룹 넣기" });
}

/** 그룹 목록을 읽는 동안은 "그룹 고르기" 단추가 비활성이라, 활성이 되기를 기다린 뒤 눌러 목록을 연다. */
async function openGroupList(user: ReturnType<typeof userEvent.setup>, dialog: HTMLElement) {
  const trigger = await waitFor(() => {
    const button = within(dialog).getByRole("button", { name: /그룹 고르기/u });
    expect(button.hasAttribute("disabled")).toBe(false);
    return button;
  });
  await user.click(trigger);
}

/** 목록을 열고 이름의 그룹을 고른다. 그룹 목록을 읽는 동안은 체크 상자가 서지 않아 기다린다. */
async function pick(
  user: ReturnType<typeof userEvent.setup>,
  dialog: HTMLElement,
  ...names: readonly string[]
) {
  await openGroupList(user, dialog);
  for (const name of names) {
    await user.click(await within(dialog).findByRole("checkbox", { name }));
  }
}

describe("그룹 넣기", () => {
  test("든 그룹 절에 단추가 있고 누르면 창이 열린다. 이미 든 그룹은 고를 수 없다", async () => {
    openToAdd();
    const user = userEvent.setup();

    const dialog = await openAddDialog(user);
    await openGroupList(user, dialog);

    const member = await within(dialog).findByRole("checkbox", { name: "설비 매뉴얼" });
    if (!(member instanceof HTMLInputElement)) {
      throw new Error("체크 상자가 아니다");
    }
    expect(member.checked).toBe(true);
    expect(member.disabled).toBe(true);
    expect(within(dialog).getAllByText("이미 들어 있음")).toHaveLength(2);
    expect(within(dialog).getByText("문서 7건")).toBeTruthy();
    const candidate = within(dialog).getByRole("checkbox", { name: "안전 규정" });
    if (!(candidate instanceof HTMLInputElement)) {
      throw new Error("체크 상자가 아니다");
    }
    expect(candidate.checked).toBe(false);
    expect(candidate.disabled).toBe(false);
  });

  test("고른 그룹이 없으면 창의 그룹 넣기 단추를 누를 수 없다", async () => {
    openToAdd();
    const user = userEvent.setup();

    const dialog = await openAddDialog(user);

    expect(within(dialog).getByRole("button", { name: "그룹 넣기" }).hasAttribute("disabled")).toBe(
      true,
    );
  });

  test("여러 그룹을 고르면 고른 순서대로 하나씩 요청하고 창을 닫고 든 그룹을 다시 읽는다", async () => {
    const server = openToAdd();
    const user = userEvent.setup();
    const dialog = await openAddDialog(user);

    await pick(user, dialog, "교육 자료", "안전 규정");
    await user.click(within(dialog).getByRole("button", { name: "그룹 넣기" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    const base = `/api/v1/admin/knowledge-bases/${aKnowledgeBaseId("설비 지식베이스")}/groups`;
    expect(server.calls).toEqual([
      { method: "PUT", path: `${base}/${aGroupId("교육 자료")}`, body: null },
      { method: "PUT", path: `${base}/${aGroupId("안전 규정")}`, body: null },
    ]);
    const list = await screen.findByRole("list", { name: "든 그룹" });
    await waitFor(() => {
      expect(
        within(list)
          .getAllByRole("link")
          .map((link) => link.textContent),
      ).toEqual(["설비 매뉴얼", "점검 기록", "교육 자료", "안전 규정"]);
    });
  });

  test("일부만 넣으면 창이 열린 채 실패한 그룹의 이름과 까닭을 보이고 넣은 그룹은 이미 든 그룹이 된다", async () => {
    const server = openToAdd({
      [aGroupId("교육 자료")]: { code: "group_not_found", status: 404 },
    });
    const user = userEvent.setup();
    const dialog = await openAddDialog(user);

    await pick(user, dialog, "안전 규정", "교육 자료");
    await user.click(within(dialog).getByRole("button", { name: "그룹 넣기" }));

    expect(await within(dialog).findByText("일부 그룹을 넣지 못했습니다")).toBeTruthy();
    expect(within(dialog).getByText(GROUP_DELETED, { exact: false })).toBeTruthy();
    expect(server.calls).toHaveLength(2);
    // 넣은 그룹은 이미 든 그룹이 되어 빼기 칩이 사라지고, 넣지 못한 그룹은 고른 채 남아 다시 시도할 수 있다.
    expect(within(dialog).queryByRole("button", { name: "안전 규정 빼기" })).toBeNull();
    expect(within(dialog).getByRole("button", { name: "교육 자료 빼기" })).toBeTruthy();
    await openGroupList(user, dialog);
    const added = await within(dialog).findByRole("checkbox", { name: "안전 규정" });
    expect(added.hasAttribute("disabled")).toBe(true);
    await waitFor(() => {
      expect(server.knowledgeBases()[1]?.groups.map((group) => group.name)).toContain("안전 규정");
    });
    await waitFor(() => {
      expect(server.detailReads()).toBeGreaterThanOrEqual(2);
    });
  });

  test("그 사이 지식베이스가 삭제됐으면 남은 그룹을 보내지 않고 삭제됐다고 알린다", async () => {
    const server = openToAdd({
      [aGroupId("안전 규정")]: { code: "knowledge_base_not_found", status: 404 },
    });
    const user = userEvent.setup();
    const dialog = await openAddDialog(user);

    await pick(user, dialog, "안전 규정", "교육 자료");
    await user.click(within(dialog).getByRole("button", { name: "그룹 넣기" }));

    expect(await within(dialog).findByText("그룹을 넣지 못했습니다")).toBeTruthy();
    expect(within(dialog).getByText(KNOWLEDGE_BASE_DELETED)).toBeTruthy();
    expect(server.calls).toHaveLength(1);
    // 삭제됐다는 알림만 두지 않고 뒤 화면도 서버에서 다시 읽어, 삭제된 지식베이스를 옛 모습으로 남기지 않는다.
    await waitFor(() => {
      expect(server.detailReads()).toBeGreaterThanOrEqual(2);
    });
  });

  test("하나도 넣지 못하고 끝나도 뒤 화면과 그룹 목록을 다시 읽어 지워진 그룹을 고를 수 없게 한다", async () => {
    const server = openToAdd({
      [aGroupId("안전 규정")]: { code: "group_not_found", status: 404 },
    });
    let listReads = 0;
    // 값을 돌려주지 않으면 MSW 가 다음 처리기(그룹 서버)로 넘기므로 읽은 횟수만 센다.
    network.use(
      http.get(api("/admin/groups"), () => {
        listReads += 1;
      }),
    );
    const user = userEvent.setup();
    const dialog = await openAddDialog(user);

    await pick(user, dialog, "안전 규정");
    await user.click(within(dialog).getByRole("button", { name: "그룹 넣기" }));

    expect(await within(dialog).findByText("일부 그룹을 넣지 못했습니다")).toBeTruthy();
    expect(server.calls).toHaveLength(1);
    await waitFor(() => {
      expect(server.detailReads()).toBeGreaterThanOrEqual(2);
    });
    await waitFor(() => {
      expect(listReads).toBeGreaterThanOrEqual(2);
    });
  });

  test("취소하면 요청 없이 창이 닫힌다", async () => {
    const server = openToAdd();
    const user = userEvent.setup();
    const dialog = await openAddDialog(user);

    await user.click(within(dialog).getByRole("button", { name: "취소" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(server.calls).toEqual([]);
  });
});

const LEGAL = aKnowledgeBaseGroup("법무", { document_count: 86, chunk_count: 1020 });
const SALES_DOCS = aKnowledgeBaseGroup("영업 자료", { document_count: 12, chunk_count: 150 });
const SALES = aKnowledgeBaseDetail("영업 지원", {
  document_count: 98,
  chunk_count: 1170,
  groups: [LEGAL, SALES_DOCS],
});

/** 영업 지원 지식베이스(든 그룹은 법무와 영업 자료)의 화면을 연다. */
function openToRemove() {
  signedIn();
  const server = serveKnowledgeBasesApi([DEFAULT, SALES]);
  renderPage(<KnowledgeBasePage id={aKnowledgeBaseId("영업 지원")} />);
  return server;
}

/** 서버가 지식베이스 하나를 이 값으로 답하게 한다. 화면이 이미 읽은 값과 다른 값을 내려 창이 다시 읽는지 보는 데 쓴다. */
function readAs(detail: KnowledgeBaseDetail): void {
  network.use(
    http.get(api("/admin/knowledge-bases/:id"), () =>
      HttpResponse.json({ ...detail, installation: anInstallation() }),
    ),
  );
}

/** 서버가 지식베이스 하나의 읽기와 그룹 빼기를 모두 "삭제됨"으로 답하게 한다. 읽기는 `gate` 가 풀릴 때까지 붙잡는다. */
function deleteBehindGate(gate: Promise<void>): void {
  const gone = problem("knowledge_base_not_found", "지식베이스가 없습니다", 404);
  network.use(
    http.get(api("/admin/knowledge-bases/:id"), async () => {
      await gate;
      return HttpResponse.json(gone, { status: 404 });
    }),
    http.delete(api("/admin/knowledge-bases/:id/groups/:groupId"), () =>
      HttpResponse.json(gone, { status: 404 }),
    ),
  );
}

async function openRemoveDialog(user: ReturnType<typeof userEvent.setup>, group = "법무") {
  await user.click(await screen.findByRole("button", { name: `${group} 그룹 빼기` }));
  return screen.findByRole("dialog", { name: `영업 지원에서 ${group} 그룹을 뺍니다` });
}

/** 지식베이스 정보의 수치 칸(용어 `dt` 다음의 값). 같은 글자가 사이드바 링크에도 있어 `dt` 만 고른다. */
function factOf(term: string): string | null | undefined {
  return screen.getAllByText(term).find((element) => element.tagName === "DT")?.nextElementSibling
    ?.textContent;
}

/** 창 본문 목록의 줄들. 수를 읽기 전에는 목록이 서지 않아 읽을 때까지 기다린다. */
async function bodyLines(dialog: HTMLElement): Promise<readonly (string | null)[]> {
  const list = await within(dialog).findByRole("list");
  return within(list)
    .getAllByRole("listitem")
    .map((item) => item.textContent);
}

describe("그룹 빼기", () => {
  test("든 그룹마다 빼기 단추가 있다", async () => {
    openToRemove();

    const list = await screen.findByRole("list", { name: "든 그룹" });
    expect(
      within(list)
        .getAllByRole("button")
        .map((button) => button.textContent),
    ).toEqual(["빼기", "빼기"]);
    expect(screen.getByRole("button", { name: "법무 그룹 빼기" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "영업 자료 그룹 빼기" })).toBeTruthy();
  });

  test("누르면 확인 창이 열리고 문서 수와 조각 수가 지식베이스 응답의 값과 같다", async () => {
    const server = openToRemove();
    const user = userEvent.setup();

    const dialog = await openRemoveDialog(user);

    expect(await bodyLines(dialog)).toEqual([
      "법무 그룹의 문서 86건의 조각 1,020개를 이 지식베이스에서 바로 지웁니다.",
      "문서와 원본, 다른 지식베이스의 조각은 그대로입니다.",
      "다시 넣으면 조각을 새로 만듭니다.",
    ]);
    expect(within(dialog).getByRole("button", { name: "취소" })).toBeTruthy();
    const confirm = within(dialog).getByRole("button", { name: "그룹 빼기" });
    expect(confirm.hasAttribute("disabled")).toBe(false);
    // 열기만 해서는 아무것도 지우지 않는다.
    expect(server.calls).toEqual([]);
  });

  test("창을 열 때 지식베이스 하나의 응답을 다시 읽어 그 사이 바뀐 수를 보인다", async () => {
    openToRemove();
    const user = userEvent.setup();
    await screen.findByRole("button", { name: "법무 그룹 빼기" });
    readAs({
      ...SALES,
      groups: [aKnowledgeBaseGroup("법무", { document_count: 90, chunk_count: 12345 }), SALES_DOCS],
    });

    const dialog = await openRemoveDialog(user);

    expect((await bodyLines(dialog))[0]).toBe(
      "법무 그룹의 문서 90건의 조각 12,345개를 이 지식베이스에서 바로 지웁니다.",
    );
  });

  test("수를 읽는 동안은 읽는 중이라고 알리고 그룹 빼기를 누를 수 없다", async () => {
    openToRemove();
    const user = userEvent.setup();
    await screen.findByRole("button", { name: "법무 그룹 빼기" });
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    network.use(
      http.get(api("/admin/knowledge-bases/:id"), async () => {
        await gate;
        return HttpResponse.json({ ...SALES, installation: anInstallation() });
      }),
    );

    const dialog = await openRemoveDialog(user);

    expect(within(dialog).getByText("문서와 조각 수를 읽는 중입니다.")).toBeTruthy();
    expect(within(dialog).queryByRole("list")).toBeNull();
    expect(within(dialog).getByRole("button", { name: "그룹 빼기" }).hasAttribute("disabled")).toBe(
      true,
    );
    release();
    expect((await bodyLines(dialog))[0]).toContain("문서 86건의 조각 1,020개");
    expect(within(dialog).getByRole("button", { name: "그룹 빼기" }).hasAttribute("disabled")).toBe(
      false,
    );
  });

  test("수를 읽지 못하면 창을 닫고 다시 열라고 알리고 그룹 빼기를 누를 수 없다", async () => {
    openToRemove();
    const user = userEvent.setup();
    await screen.findByRole("button", { name: "법무 그룹 빼기" });
    network.use(
      http.get(api("/admin/knowledge-bases/:id"), () =>
        HttpResponse.json(problem("internal_error", "문제", 500), { status: 500 }),
      ),
    );

    const dialog = await openRemoveDialog(user);

    expect(
      await within(dialog).findByText("문서와 조각 수를 읽지 못했습니다. 창을 닫고 다시 여세요."),
    ).toBeTruthy();
    expect(within(dialog).getByRole("button", { name: "그룹 빼기" }).hasAttribute("disabled")).toBe(
      true,
    );
  });

  test("그 사이 다른 운영자가 이미 뺀 그룹이면 그렇게 알리고 그룹 빼기를 누를 수 없다", async () => {
    openToRemove();
    const user = userEvent.setup();
    await screen.findByRole("button", { name: "법무 그룹 빼기" });
    readAs({ ...SALES, groups: [SALES_DOCS] });

    const dialog = await openRemoveDialog(user);

    expect(
      await within(dialog).findByText("이 그룹은 이미 이 지식베이스에서 빠져 있습니다."),
    ).toBeTruthy();
    expect(within(dialog).getByRole("button", { name: "그룹 빼기" }).hasAttribute("disabled")).toBe(
      true,
    );
  });

  test("취소하면 요청 없이 창이 닫힌다", async () => {
    const server = openToRemove();
    const user = userEvent.setup();
    const dialog = await openRemoveDialog(user);
    await bodyLines(dialog);

    await user.click(within(dialog).getByRole("button", { name: "취소" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(server.calls).toEqual([]);
    expect(screen.getByRole("button", { name: "법무 그룹 빼기" })).toBeTruthy();
  });

  test("빼기에 성공하면 창이 닫히고 그 그룹이 든 그룹 목록에서 사라진다", async () => {
    const server = openToRemove();
    const user = userEvent.setup();
    const dialog = await openRemoveDialog(user);
    await bodyLines(dialog);

    await user.click(within(dialog).getByRole("button", { name: "그룹 빼기" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(server.calls).toEqual([
      {
        method: "DELETE",
        path: `/api/v1/admin/knowledge-bases/${aKnowledgeBaseId("영업 지원")}/groups/${aGroupId("법무")}`,
        body: null,
      },
    ]);
    const list = await screen.findByRole("list", { name: "든 그룹" });
    await waitFor(() => {
      expect(
        within(list)
          .getAllByRole("link")
          .map((link) => link.textContent),
      ).toEqual(["영업 자료"]);
    });
    // 문서 수와 조각 수도 남은 그룹(영업 자료)의 값으로 다시 읽힌다.
    await waitFor(() => {
      expect(factOf("문서")).toBe("12");
    });
    expect(factOf("조각")).toBe("150");
  });

  test("빼기에 실패하면 창이 열린 채 남고 위쪽 알림에 까닭이 선다", async () => {
    const server = openToRemove();
    const user = userEvent.setup();
    const dialog = await openRemoveDialog(user);
    await bodyLines(dialog);
    network.use(
      http.delete(api("/admin/knowledge-bases/:id/groups/:groupId"), () =>
        HttpResponse.json(problem("internal_error", "문제", 500), { status: 500 }),
      ),
    );

    await user.click(within(dialog).getByRole("button", { name: "그룹 빼기" }));

    expect(await within(dialog).findByText("그룹을 빼지 못했습니다")).toBeTruthy();
    expect(
      within(dialog).getByText("서버에 문제가 생겼습니다. 잠시 뒤에 다시 하세요."),
    ).toBeTruthy();
    expect(screen.getByRole("dialog")).toBe(dialog);
    // 실패한 뒤에도 다시 시도할 수 있다.
    expect(within(dialog).getByRole("button", { name: "그룹 빼기" }).hasAttribute("disabled")).toBe(
      false,
    );
    expect(server.calls).toEqual([]);
    expect(screen.getByRole("list", { name: "든 그룹" })).toBeTruthy();
  });

  test("창을 연 사이 지식베이스가 삭제됐으면 삭제됐다고 알리고 찾을 수 없습니다 화면이 선다", async () => {
    openToRemove();
    const user = userEvent.setup();
    const dialog = await openRemoveDialog(user);
    await bodyLines(dialog);
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    deleteBehindGate(gate);

    await user.click(within(dialog).getByRole("button", { name: "그룹 빼기" }));

    // 뒤 화면을 다시 읽는 응답이 오기 전에는 창이 삭제됐다는 알림을 보인다.
    expect(await within(dialog).findByText(KNOWLEDGE_BASE_DELETED)).toBeTruthy();
    release();
    expect(
      await screen.findByRole("heading", { level: 1, name: "지식베이스를 찾을 수 없습니다" }),
    ).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  test("창을 열 때 이미 삭제된 지식베이스이면 찾을 수 없습니다 화면이 선다", async () => {
    openToRemove();
    const user = userEvent.setup();
    await screen.findByRole("button", { name: "법무 그룹 빼기" });
    deleteBehindGate(Promise.resolve());

    await user.click(screen.getByRole("button", { name: "법무 그룹 빼기" }));

    expect(
      await screen.findByRole("heading", { level: 1, name: "지식베이스를 찾을 수 없습니다" }),
    ).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});

/** 삭제 확인 창의 이름과 값. 용어(`dt`)마다 바로 뒤의 값(`dd`)을 짝짓는다. 수를 읽기 전에는 없어 읽을 때까지 기다린다. */
async function facts(dialog: HTMLElement): Promise<readonly (readonly (string | null)[])[]> {
  const terms = await within(dialog).findAllByRole("term");
  return terms.map((term) => [term.textContent, term.nextElementSibling?.textContent ?? null]);
}

const SALES_TO_DELETE = { ...SALES, chunk_count: 6210, reader_token_count: 1 };
const BOUND_GROUPS_TEXT =
  "문서와 원본 파일, 그룹(법무, 영업 자료), 평가 세트는 남습니다. 같은 설정으로 다시 생성하고 그룹을 넣으면 색인을 다시 만듭니다.";

/** 영업 지원 지식베이스(조각 6,210개, reader 토큰 1개)의 화면을 연다. */
function openToDelete(target: KnowledgeBaseDetail = SALES_TO_DELETE) {
  signedIn();
  const server = serveKnowledgeBasesApi([DEFAULT, target]);
  renderPage(<KnowledgeBasePage id={aKnowledgeBaseId("영업 지원")} />);
  return server;
}

async function openDeleteDialog(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole("button", { name: "지식베이스 삭제" }));
  return screen.findByRole("dialog", { name: "영업 지원 지식베이스를 삭제합니다" });
}

function confirmButton(dialog: HTMLElement): HTMLElement {
  return within(dialog).getByRole("button", { name: "지식베이스 삭제" });
}

const DELETE_PATH = `/api/v1/admin/knowledge-bases/${aKnowledgeBaseId("영업 지원")}`;

describe("지식베이스 삭제", () => {
  test("삭제 절은 무엇이 지워지고 무엇이 남는지 보인다", async () => {
    openToDelete();

    const section = (await screen.findByRole("heading", { name: "삭제" })).closest("section");
    expect(
      within(section ?? document.body)
        .getByRole("button", { name: "지식베이스 삭제" })
        .hasAttribute("disabled"),
    ).toBe(false);
    expect(section?.textContent).toContain(
      "지식베이스와 그 조각을 지웁니다. 문서, 원본 파일, 그룹은 남습니다.",
    );
  });

  test("기본 지식베이스의 삭제 단추는 눌리지 않고 까닭을 보인다", async () => {
    open("default");
    const user = userEvent.setup();

    const button = await screen.findByRole("button", { name: "지식베이스 삭제" });

    expect(button.hasAttribute("disabled")).toBe(true);
    expect(
      screen.getByText(
        "기본 지식베이스는 삭제할 수 없습니다. 지식베이스를 적지 않은 검색이 이 지식베이스를 씁니다.",
      ),
    ).toBeTruthy();
    await user.click(button);
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  test("누르면 확인 창이 조각 수, 토큰 수, 현재 색인 버전과 남는 것을 보인다", async () => {
    const server = openToDelete();
    const user = userEvent.setup();

    const dialog = await openDeleteDialog(user);

    expect(await facts(dialog)).toEqual([
      ["지워지는 조각", "6,210개"],
      ["이 지식베이스를 가리키는 reader 토큰", "1개"],
      ["함께 삭제되는 평가 실행", "0건"],
      ["함께 삭제되는 평가 일정", "0건"],
      ["현재 색인 버전", "3"],
    ]);
    expect(
      within(dialog).getByText(
        "지식베이스와 그 조각, 이 지식베이스로 돌린 평가 실행과 일정을 바로 삭제합니다. 되돌릴 수 없습니다.",
      ),
    ).toBeTruthy();
    expect(
      within(dialog)
        .getAllByRole("listitem")
        .map((item) => item.textContent),
    ).toEqual([
      BOUND_GROUPS_TEXT,
      "이 지식베이스를 가리키던 토큰은 남지만 이 지식베이스를 더는 찾지 못합니다. 토큰 화면에서 회수하거나 새로 발급하세요.",
    ]);
    expect(within(dialog).getByRole("button", { name: "취소" })).toBeTruthy();
    expect(confirmButton(dialog).hasAttribute("disabled")).toBe(false);
    // 열기만 해서는 아무것도 지우지 않는다.
    expect(server.calls).toEqual([]);
  });

  test("창을 열 때 지식베이스 하나의 응답을 다시 읽어 그 사이 바뀐 수를 보인다", async () => {
    openToDelete();
    const user = userEvent.setup();
    await screen.findByRole("button", { name: "지식베이스 삭제" });
    readAs({
      ...SALES_TO_DELETE,
      chunk_count: 7001,
      reader_token_count: 4,
      current_index_version: null,
      groups: [],
      evaluation_schedules_to_delete: { count: 1, schedule: "0 4 * * *" },
    });

    const dialog = await openDeleteDialog(user);

    expect(await facts(dialog)).toEqual([
      ["지워지는 조각", "7,001개"],
      ["이 지식베이스를 가리키는 reader 토큰", "4개"],
      ["함께 삭제되는 평가 실행", "0건"],
      ["함께 삭제되는 평가 일정", "1건, 매일 04:00"],
      ["현재 색인 버전", "아직 없음"],
    ]);
    // 든 그룹이 없으면 괄호 없이 적는다.
    expect(within(dialog).getAllByRole("listitem")[0]?.textContent).toBe(
      "문서와 원본 파일, 그룹, 평가 세트는 남습니다. 같은 설정으로 다시 생성하고 그룹을 넣으면 색인을 다시 만듭니다.",
    );
  });

  test("수를 읽는 동안은 읽는 중이라고 알리고 삭제를 누를 수 없다", async () => {
    openToDelete();
    const user = userEvent.setup();
    await screen.findByRole("button", { name: "지식베이스 삭제" });
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    network.use(
      http.get(api("/admin/knowledge-bases/:id"), async () => {
        await gate;
        return HttpResponse.json({ ...SALES_TO_DELETE, installation: anInstallation() });
      }),
    );

    const dialog = await openDeleteDialog(user);

    expect(within(dialog).getByText("지워지는 것의 수를 읽는 중입니다.")).toBeTruthy();
    expect(confirmButton(dialog).hasAttribute("disabled")).toBe(true);
    release();
    expect((await facts(dialog))[0]).toEqual(["지워지는 조각", "6,210개"]);
    expect(confirmButton(dialog).hasAttribute("disabled")).toBe(false);
  });

  test("수를 읽지 못하면 창을 닫고 다시 열라고 알리고 삭제를 누를 수 없다", async () => {
    openToDelete();
    const user = userEvent.setup();
    await screen.findByRole("button", { name: "지식베이스 삭제" });
    network.use(
      http.get(api("/admin/knowledge-bases/:id"), () =>
        HttpResponse.json(problem("internal_error", "문제", 500), { status: 500 }),
      ),
    );

    const dialog = await openDeleteDialog(user);

    expect(
      await within(dialog).findByText("지워지는 것의 수를 읽지 못했습니다. 창을 닫고 다시 여세요."),
    ).toBeTruthy();
    expect(confirmButton(dialog).hasAttribute("disabled")).toBe(true);
  });

  test("취소하면 요청 없이 창이 닫힌다", async () => {
    const server = openToDelete();
    const user = userEvent.setup();
    const dialog = await openDeleteDialog(user);
    await facts(dialog);

    await user.click(within(dialog).getByRole("button", { name: "취소" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(server.calls).toEqual([]);
  });

  test("삭제에 성공하면 지식베이스 목록으로 간다", async () => {
    const server = openToDelete();
    const user = userEvent.setup();
    const dialog = await openDeleteDialog(user);
    await facts(dialog);

    await user.click(confirmButton(dialog));

    await waitFor(() => {
      expect(visited()).toEqual(["/knowledge-bases"]);
    });
    expect(server.calls).toEqual([{ method: "DELETE", path: DELETE_PATH, body: null }]);
  });

  test("삭제에 실패하면 창이 열린 채 남고 위쪽 알림에 까닭이 선다", async () => {
    openToDelete();
    const user = userEvent.setup();
    const dialog = await openDeleteDialog(user);
    await facts(dialog);
    network.use(
      http.delete(api("/admin/knowledge-bases/:id"), () =>
        HttpResponse.json(problem("internal_error", "문제", 500), { status: 500 }),
      ),
    );

    await user.click(confirmButton(dialog));

    expect(await within(dialog).findByText("지식베이스를 삭제하지 못했습니다")).toBeTruthy();
    expect(
      within(dialog).getByText("서버에 문제가 생겼습니다. 잠시 뒤에 다시 하세요."),
    ).toBeTruthy();
    expect(confirmButton(dialog).hasAttribute("disabled")).toBe(false);
    expect(visited()).toEqual([]);
  });

  test("창을 연 사이 지식베이스가 삭제됐으면 삭제됐다고 알리고 찾을 수 없습니다 화면이 선다", async () => {
    openToDelete();
    const user = userEvent.setup();
    const dialog = await openDeleteDialog(user);
    await facts(dialog);
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    const gone = problem("knowledge_base_not_found", "지식베이스가 없습니다", 404);
    network.use(
      http.get(api("/admin/knowledge-bases/:id"), async () => {
        await gate;
        return HttpResponse.json(gone, { status: 404 });
      }),
      http.delete(api("/admin/knowledge-bases/:id"), () =>
        HttpResponse.json(gone, { status: 404 }),
      ),
    );

    await user.click(confirmButton(dialog));

    expect(await within(dialog).findByText(KNOWLEDGE_BASE_DELETED)).toBeTruthy();
    release();
    expect(
      await screen.findByRole("heading", { level: 1, name: "지식베이스를 찾을 수 없습니다" }),
    ).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(visited()).toEqual([]);
  });

  test("창을 열 때 이미 삭제된 지식베이스이면 찾을 수 없습니다 화면이 선다", async () => {
    openToDelete();
    const user = userEvent.setup();
    await screen.findByRole("button", { name: "지식베이스 삭제" });
    deleteBehindGate(Promise.resolve());

    await user.click(screen.getByRole("button", { name: "지식베이스 삭제" }));

    expect(
      await screen.findByRole("heading", { level: 1, name: "지식베이스를 찾을 수 없습니다" }),
    ).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
  });
});

describe("없는 UUID", () => {
  test("지식베이스를 찾을 수 없다고 알리고 목록으로 가는 링크를 둔다", async () => {
    open("없는 지식베이스", [DEFAULT]);

    expect(
      await screen.findByRole("heading", { name: "지식베이스를 찾을 수 없습니다" }),
    ).toBeTruthy();
    expect(screen.getByRole("link", { name: "지식베이스 목록으로" }).getAttribute("href")).toBe(
      "/knowledge-bases",
    );
  });

  test("UUID 모양이 아닌 주소는 서버에 묻지 않고 찾을 수 없다고 알린다", async () => {
    signedIn();
    const server = serveKnowledgeBasesApi([DEFAULT]);
    renderPage(<KnowledgeBasePage id="설비-지식베이스" />);

    expect(
      await screen.findByRole("heading", { name: "지식베이스를 찾을 수 없습니다" }),
    ).toBeTruthy();
    expect(server.detailReads()).toBe(0);
  });

  test("읽다가 서버가 오류를 내면 없는 지식베이스가 아니라 읽지 못했다고 알린다", async () => {
    signedIn();
    network.use(
      http.get(api("/admin/knowledge-bases/:id"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );
    renderPage(<KnowledgeBasePage id={aKnowledgeBaseId("설비 지식베이스")} />);

    expect(await screen.findByText("지식베이스를 읽지 못했습니다")).toBeTruthy();
    await waitFor(() => {
      expect(screen.queryByText("지식베이스를 찾을 수 없습니다")).toBeNull();
    });
  });
});

describe("재색인 기록", () => {
  const REINDEXED = aKnowledgeBaseDetail("재색인한 곳", {
    last_reindex: aLastReindex({ number: 2 }),
    index_versions: [anIndexVersion(2, { status: "current" }), anIndexVersion(1)],
  });

  test("기록 상자는 접힌 채 서고 눌러 펼치고 다시 접는다", async () => {
    open("재색인한 곳", [REINDEXED]);
    const user = userEvent.setup();
    const toggle = await screen.findByRole("button", { name: /^재색인 기록/u });
    expect(screen.queryByRole("table", { name: "재색인 기록" })).toBeNull();

    await user.click(toggle);

    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    const table = screen.getByRole("table", { name: "재색인 기록" });
    // 첫 색인(번호 1)은 넣지 않아 머리 줄과 번호 2의 줄만 있다.
    expect(within(table).getAllByRole("row")).toHaveLength(2);

    await user.click(toggle);

    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryByRole("table", { name: "재색인 기록" })).toBeNull();
  });
});
