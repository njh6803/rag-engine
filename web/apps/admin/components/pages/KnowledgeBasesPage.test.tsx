// 지식베이스 목록 화면(`/knowledge-bases`, group-kb 티켓 06). 탐색 줄, 표, 생성 창(처음 값, 리랭커 서버가 없는 설치, 생성이 성공하면
// 새 지식베이스의 화면으로 감, 칸마다의 거절과 규칙 문장)의 순서를 본다. 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다.

import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, test, vi } from "vitest";
import type { Installation } from "../../api/knowledgeBases";
import { KNOWLEDGE_BASE_DELETED } from "../../format/knowledgeBases";
import { serveGroupsApi } from "../../testing/groupServer";
import { aDropItem } from "../../testing/evaluationSchedules";
import { aGroupDetail } from "../../testing/groups";
import { aGroupId, aKnowledgeBaseId } from "../../testing/ids";
import { serveKnowledgeBasesApi } from "../../testing/knowledgeBaseServer";
import {
  aKnowledgeBaseDetail,
  aKnowledgeBaseGroup,
  anInstallation,
  anInstallationWithoutReranker,
  summaryOf,
} from "../../testing/knowledgeBases";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn, visited } from "../../testing/session";
import { KnowledgeBasesPage } from "./KnowledgeBasesPage";

const DEFAULT = aKnowledgeBaseDetail("default", {
  groups: [aKnowledgeBaseGroup("기본", { is_default: true })],
});
const FILLED = aKnowledgeBaseDetail("설비 지식베이스", {
  description: "설비 매뉴얼과 점검 기록",
  document_count: 312,
  chunk_count: 4710,
  groups: [
    aKnowledgeBaseGroup("설비 매뉴얼"),
    aKnowledgeBaseGroup("점검 기록"),
    aKnowledgeBaseGroup("복지"),
  ],
  reindex_needed: true,
  reindex_reasons: ["chunker_changed"],
});
const REINDEXING = aKnowledgeBaseDetail("재색인 중", {
  building: {
    index_version_id: "0190f2c1-0000-7000-8000-0000000000d4",
    number: 4,
    total: 10,
    pending: 5,
    indexed: 5,
    failed: 0,
  },
});

const GROUPS = [
  aGroupDetail("기본", { is_default: true, document_count: 12 }),
  aGroupDetail("설비 매뉴얼", { document_count: 3 }),
];

function open(knowledgeBases = [DEFAULT, FILLED, REINDEXING], installation?: Installation) {
  signedIn();
  serveGroupsApi(GROUPS);
  const server = serveKnowledgeBasesApi(
    knowledgeBases,
    installation === undefined ? {} : { installation },
  );
  renderPage(<KnowledgeBasesPage />);
  return server;
}

/** 서버가 422 로 거절한 칸 하나. */
function invalid(...field: string[]) {
  return HttpResponse.json(
    {
      ...problem("validation_error", "입력이 맞지 않습니다", 422),
      errors: [{ loc: ["body", ...field], type: "int_parsing", msg: "서버가 준 영어 글" }],
    },
    { status: 422 },
  );
}

/** 생성 창을 연다. 생성 단추는 설치의 값을 실은 목록을 읽은 뒤에 눌린다. */
async function openDialog(user: ReturnType<typeof userEvent.setup>) {
  const button = await screen.findByRole("button", { name: "지식베이스 생성" });
  await waitFor(() => {
    expect(button.hasAttribute("disabled")).toBe(false);
  });
  await user.click(button);
  return screen.getByRole("dialog", { name: "지식베이스 생성" });
}

describe("화면의 틀", () => {
  test("탐색에서 지식베이스 줄은 그룹 다음에 있고 이 화면이 현재 쪽이다", async () => {
    open();

    const nav = await screen.findByRole("navigation", { name: "관리자 페이지" });
    const links = within(nav)
      .getAllByRole("link")
      .map((link) => link.textContent);
    expect(links.indexOf("지식베이스")).toBe(links.indexOf("그룹") + 1);
    const link = within(nav).getByRole("link", { name: "지식베이스" });
    expect(link.getAttribute("href")).toBe("/knowledge-bases");
    expect(link.getAttribute("aria-current")).toBe("page");
  });

  test("제목과 지식베이스 생성 단추를 보인다", async () => {
    open();

    expect(await screen.findByRole("heading", { level: 1, name: "지식베이스" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "지식베이스 생성" })).toBeTruthy();
  });
});

describe("지식베이스 표", () => {
  test("이름은 그 지식베이스 화면으로 가는 링크이고 설명, 든 그룹, 문서와 조각의 수, 현재 색인 버전을 보인다", async () => {
    open();

    const table = await screen.findByRole("table", { name: "지식베이스" });
    const row = within(table).getByRole("row", { name: /설비 매뉴얼과 점검 기록/u });
    const link = within(row).getByRole("link", { name: "설비 지식베이스" });
    expect(link.getAttribute("href")).toBe(
      `/knowledge-bases/${aKnowledgeBaseId("설비 지식베이스")}`,
    );
    expect(within(row).getByText("설비 매뉴얼, 점검 기록 외 1")).toBeTruthy();
    expect(within(row).getByText("312")).toBeTruthy();
    expect(within(row).getByText("4,710")).toBeTruthy();
    expect(within(row).getByText("3")).toBeTruthy();
  });

  test("기본 지식베이스에만 기본 표지가 붙는다", async () => {
    open();

    const table = await screen.findByRole("table", { name: "지식베이스" });
    // 기본 지식베이스의 줄에는 이름 링크와 표지, 둘이 "기본" 글자로 선다. 든 그룹 칸의 "기본" 그룹까지 셋이다.
    const defaultRow = within(table).getByRole("row", { name: /default/u });
    expect(within(defaultRow).getAllByText("기본").length).toBeGreaterThanOrEqual(2);
    expect(
      within(within(table).getByRole("row", { name: /설비 지식베이스/u })).queryByText("기본"),
    ).toBeNull();
  });

  test("재색인이 필요한 줄과 도는 줄에는 그 사실이 선다", async () => {
    open();

    const table = await screen.findByRole("table", { name: "지식베이스" });
    expect(
      within(within(table).getByRole("row", { name: /설비 지식베이스/u })).getByText("재색인 필요"),
    ).toBeTruthy();
    expect(
      within(within(table).getByRole("row", { name: /재색인 중/u })).getByText("재색인 중", {
        selector: "span",
        exact: true,
      }),
    ).toBeTruthy();
  });

  test("지식베이스가 없으면 생성을 안내한다", async () => {
    open([]);

    expect(await screen.findByText("지식베이스가 없습니다. 지식베이스를 생성하세요.")).toBeTruthy();
  });

  test("읽지 못하면 알림을 보이고 생성 단추는 눌리지 않는다", async () => {
    signedIn();
    network.use(
      http.get(api("/admin/knowledge-bases"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );
    renderPage(<KnowledgeBasesPage />);

    expect(await screen.findByText("값을 새로 읽지 못했습니다")).toBeTruthy();
    expect(screen.queryByRole("table", { name: "지식베이스" })).toBeNull();
    expect(screen.getByRole("button", { name: "지식베이스 생성" }).hasAttribute("disabled")).toBe(
      true,
    );
  });
});

/** 그 지식베이스 줄의 ⋯ 메뉴를 연다. */
async function openRowMenu(user: ReturnType<typeof userEvent.setup>, name: string) {
  await user.click(await screen.findByRole("button", { name: `${name} 메뉴` }));
  return screen.getByRole("menu", { name: `${name} 메뉴` });
}

async function openDeleteFromMenu(user: ReturnType<typeof userEvent.setup>) {
  const menu = await openRowMenu(user, "설비 지식베이스");
  await user.click(within(menu).getByRole("menuitem", { name: "삭제" }));
  return screen.findByRole("dialog", { name: "설비 지식베이스 지식베이스를 삭제합니다" });
}

describe("지식베이스 줄의 메뉴", () => {
  test("수정은 그 지식베이스 화면으로 가는 링크다", async () => {
    open();
    const user = userEvent.setup();

    const menu = await openRowMenu(user, "설비 지식베이스");

    expect(within(menu).getByRole("menuitem", { name: "수정" }).getAttribute("href")).toBe(
      `/knowledge-bases/${aKnowledgeBaseId("설비 지식베이스")}`,
    );
  });

  test("기본 지식베이스의 삭제는 눌리지 않고 까닭을 보인다", async () => {
    open();
    const user = userEvent.setup();

    const menu = await openRowMenu(user, "default");

    const remove = within(menu).getByRole("menuitem", { name: "삭제" });
    expect(remove.hasAttribute("disabled")).toBe(true);
    expect(within(menu).getByText("기본 지식베이스는 삭제할 수 없습니다")).toBeTruthy();
  });

  test("삭제를 고르면 확인 창이 열리고, 삭제하면 창이 닫히며 목록에서 사라진다", async () => {
    const server = open();
    const user = userEvent.setup();
    const dialog = await openDeleteFromMenu(user);
    await within(dialog).findAllByRole("term");

    await user.click(within(dialog).getByRole("button", { name: "지식베이스 삭제" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    await waitFor(() => {
      expect(screen.queryByRole("link", { name: "설비 지식베이스" })).toBeNull();
    });
    expect(server.calls).toEqual([
      {
        method: "DELETE",
        path: `/api/v1/admin/knowledge-bases/${aKnowledgeBaseId("설비 지식베이스")}`,
        body: null,
      },
    ]);
  });

  test("삭제하면 함께 지워진 평가 일정의 경고 세모가 메뉴에서 사라진다", async () => {
    open();
    let items = [aDropItem()];
    network.use(
      http.get(api("/admin/evaluation-attention"), () =>
        HttpResponse.json({ evaluation_attention: items }),
      ),
    );
    const user = userEvent.setup();
    expect(await screen.findByRole("link", { name: "검색 평가, 확인 필요" })).toBeTruthy();
    const dialog = await openDeleteFromMenu(user);
    await within(dialog).findAllByRole("term");
    items = [];

    await user.click(within(dialog).getByRole("button", { name: "지식베이스 삭제" }));

    await waitFor(() => {
      expect(screen.queryByRole("link", { name: "검색 평가, 확인 필요" })).toBeNull();
    });
  });

  test("창을 연 사이 지식베이스가 삭제됐으면 삭제됐다고 알리고 목록을 다시 읽는다", async () => {
    open();
    let items = [aDropItem()];
    network.use(
      http.get(api("/admin/evaluation-attention"), () =>
        HttpResponse.json({ evaluation_attention: items }),
      ),
    );
    const user = userEvent.setup();
    expect(await screen.findByRole("link", { name: "검색 평가, 확인 필요" })).toBeTruthy();
    const dialog = await openDeleteFromMenu(user);
    await within(dialog).findAllByRole("term");
    // 다른 운영자가 먼저 삭제했다. 뒤 화면이 다시 읽는 목록에는 그 지식베이스가 없다.
    network.use(
      http.delete(api("/admin/knowledge-bases/:id"), () =>
        HttpResponse.json(problem("knowledge_base_not_found", "지식베이스가 없습니다", 404), {
          status: 404,
        }),
      ),
      http.get(api("/admin/knowledge-bases"), () =>
        HttpResponse.json({
          knowledge_bases: [summaryOf(DEFAULT)],
          installation: anInstallation(),
        }),
      ),
    );

    items = [];

    await user.click(within(dialog).getByRole("button", { name: "지식베이스 삭제" }));

    expect(await within(dialog).findByText(KNOWLEDGE_BASE_DELETED)).toBeTruthy();
    await waitFor(() => {
      expect(screen.queryByRole("link", { name: "설비 지식베이스" })).toBeNull();
    });
    // 그 지식베이스의 평가 일정이 함께 지워졌다. 이 화면은 "확인 필요"를 한 번만 읽으므로 다시 읽어야 세모가 걷힌다.
    await waitFor(() => {
      expect(screen.queryByRole("link", { name: "검색 평가, 확인 필요" })).toBeNull();
    });
  });
});

describe("지식베이스 생성 창의 처음 값", () => {
  test("청킹은 설치가 정한 처음 값이고 리랭커 스위치는 켜져 있다", async () => {
    open();
    const user = userEvent.setup();

    const dialog = await openDialog(user);

    expect(within(dialog).getByLabelText<HTMLInputElement>(/조각 최대 크기/u).value).toBe("512");
    expect(within(dialog).getByLabelText<HTMLInputElement>(/겹침/u).value).toBe("64");
    expect(within(dialog).getByRole("switch", { name: "리랭커 사용" })).toHaveProperty(
      "checked",
      true,
    );
    expect(within(dialog).getByLabelText<HTMLInputElement>(/최소 점수 기본값/u).value).toBe("");
  });

  test("리랭커 서버가 없는 설치에서는 스위치가 꺼진 채 눌리지 않고 까닭이 선다", async () => {
    open([DEFAULT], anInstallationWithoutReranker());
    const user = userEvent.setup();

    const dialog = await openDialog(user);

    const reranker = within(dialog).getByRole("switch", { name: "리랭커 사용" });
    expect(reranker.hasAttribute("disabled")).toBe(true);
    expect(reranker).toHaveProperty("checked", false);
    expect(within(dialog).getByText("설치에 리랭커 서버가 없습니다.")).toBeTruthy();
  });

  test("취소하면 요청 없이 창이 닫힌다", async () => {
    const server = open();
    const user = userEvent.setup();
    const dialog = await openDialog(user);

    await user.click(within(dialog).getByRole("button", { name: "취소" }));

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(server.calls).toEqual([]);
  });
});

describe("지식베이스 생성", () => {
  test("이름과 그룹을 고르면 UUID 로 요청하고 새 지식베이스의 화면으로 간다", async () => {
    const server = open();
    const user = userEvent.setup();
    const dialog = await openDialog(user);

    await user.type(within(dialog).getByLabelText(/이름/u), "  현장 점검  ");
    await user.type(within(dialog).getByLabelText(/설명/u), "현장에서 쓰는 문서");
    await user.click(within(dialog).getByRole("button", { name: /그룹 고르기/u }));
    await user.click(await within(dialog).findByRole("checkbox", { name: "설비 매뉴얼" }));
    await user.click(within(dialog).getByRole("button", { name: "생성" }));

    await waitFor(() => {
      expect(visited()).toEqual([`/knowledge-bases/${aKnowledgeBaseId("현장 점검")}`]);
    });
    // 앞뒤 공백은 다듬어 보내고 그룹은 이름이 아니라 UUID 다.
    expect(server.calls).toEqual([
      {
        method: "POST",
        path: "/api/v1/admin/knowledge-bases",
        body: {
          name: "현장 점검",
          description: "현장에서 쓰는 문서",
          groups: [aGroupId("설비 매뉴얼")],
          chunking: { strategy: "structure_first", max_tokens: 512, overlap_tokens: 64 },
          reranker_enabled: true,
          min_score: null,
        },
      },
    ]);
  });

  test("그룹 목록을 읽지 못하면 그룹이 없다고 하지 않고 읽지 못했다고 알리며 그룹 없이도 생성할 수 있다", async () => {
    const server = open();
    network.use(
      http.get(api("/admin/groups"), () =>
        HttpResponse.json(problem("internal_error", "서버에 문제가 있습니다", 500), {
          status: 500,
        }),
      ),
    );
    const user = userEvent.setup();
    const dialog = await openDialog(user);

    expect(await within(dialog).findByText(/그룹을 읽지 못했습니다/u)).toBeTruthy();
    expect(
      within(dialog)
        .getByRole("button", { name: /그룹 고르기/u })
        .hasAttribute("disabled"),
    ).toBe(true);
    await user.type(within(dialog).getByLabelText(/이름/u), "그룹 없이");
    await user.click(within(dialog).getByRole("button", { name: "생성" }));

    await waitFor(() => {
      expect(server.calls).toHaveLength(1);
    });
    expect(server.calls[0]?.body).toMatchObject({ name: "그룹 없이", groups: [] });
  });

  test("고른 그룹을 다른 운영자가 지워 목록에서 사라지면 그 그룹은 요청에 싣지 않는다", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    try {
      const server = open();
      const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
      const dialog = await openDialog(user);
      await user.click(within(dialog).getByRole("button", { name: /그룹 고르기/u }));
      await user.click(await within(dialog).findByRole("checkbox", { name: "설비 매뉴얼" }));
      expect(within(dialog).getByRole("button", { name: "설비 매뉴얼 빼기" })).toBeTruthy();

      // 다른 운영자가 그 그룹을 지웠다. 그룹 목록은 30초마다 다시 읽힌다.
      let rereads = 0;
      network.use(
        http.get(api("/admin/groups"), () => {
          rereads += 1;
          return HttpResponse.json({
            groups: GROUPS.filter((group) => group.name !== "설비 매뉴얼").map((group) => ({
              ...group,
            })),
          });
        }),
      );
      // 지식베이스 목록은 5초마다 다시 읽혀 창을 다시 그리고, 그릴 때마다 SWR 이 그룹 목록의 주기 타이머를 처음부터 다시 건다.
      // 그래서 주기로는 읽히지 않는다. 운영자가 다른 탭에 갔다 돌아오면(포커스) 바로 읽는 길로 시험한다. 방금 읽은 2초 안은
      // SWR 이 겹침으로 거르므로 그 시간을 흘린 뒤에 돌아온다.
      await act(async () => {
        await vi.advanceTimersByTimeAsync(2_500);
        window.dispatchEvent(new Event("focus"));
      });
      await waitFor(() => {
        expect(rereads).toBeGreaterThan(0);
      });
      await waitFor(() => {
        expect(within(dialog).queryByRole("button", { name: "설비 매뉴얼 빼기" })).toBeNull();
      });
      // 그룹 목록이 열려 있어 그 안의 검색 칸 이름에도 "이름" 이 들므로 칸을 역할과 이름으로 가린다.
      await user.type(within(dialog).getByRole("textbox", { name: /^이름/u }), "현장 점검");
      await user.click(within(dialog).getByRole("button", { name: "생성" }));

      await waitFor(() => {
        expect(server.calls).toHaveLength(1);
      });
      expect(server.calls[0]?.body).toMatchObject({ name: "현장 점검", groups: [] });
    } finally {
      vi.useRealTimers();
    }
  });

  test("청킹과 최소 점수를 고쳐 적으면 그 값으로 요청한다", async () => {
    const server = open();
    const user = userEvent.setup();
    const dialog = await openDialog(user);

    await user.type(within(dialog).getByLabelText(/이름/u), "정밀");
    await user.clear(within(dialog).getByLabelText(/조각 최대 크기/u));
    await user.type(within(dialog).getByLabelText(/조각 최대 크기/u), "768");
    await user.clear(within(dialog).getByLabelText(/겹침/u));
    await user.type(within(dialog).getByLabelText(/겹침/u), "96");
    await user.type(within(dialog).getByLabelText(/최소 점수 기본값/u), "0.3");
    await user.click(within(dialog).getByRole("button", { name: "생성" }));

    await waitFor(() => {
      expect(visited()).toEqual([`/knowledge-bases/${aKnowledgeBaseId("정밀")}`]);
    });
    expect(server.calls[0]?.body).toMatchObject({
      chunking: { strategy: "structure_first", max_tokens: 768, overlap_tokens: 96 },
      min_score: 0.3,
    });
  });

  test("이름이 비었으면 요청을 보내지 않고 이름 칸 아래에 규칙을 알린다", async () => {
    const server = open();
    const user = userEvent.setup();
    const dialog = await openDialog(user);

    await user.click(within(dialog).getByRole("button", { name: "생성" }));

    expect(
      within(dialog).getByText(
        "이름은 1자 이상 50자 이하로 적습니다. 줄 바꿈과 UUID 모양의 글자는 쓸 수 없습니다.",
      ),
    ).toBeTruthy();
    expect(server.calls).toEqual([]);
  });

  test("조각 최대 크기가 범위 밖이면 요청을 보내지 않고 그 칸 아래에 규칙을 알린다", async () => {
    const server = open();
    const user = userEvent.setup();
    const dialog = await openDialog(user);

    await user.type(within(dialog).getByLabelText(/이름/u), "작은 조각");
    await user.clear(within(dialog).getByLabelText(/조각 최대 크기/u));
    await user.type(within(dialog).getByLabelText(/조각 최대 크기/u), "63");
    await user.click(within(dialog).getByRole("button", { name: "생성" }));

    expect(within(dialog).getByText("64 이상 8192 이하의 숫자로 적습니다.")).toBeTruthy();
    expect(server.calls).toEqual([]);
  });

  test("겹침이 조각 최대 크기의 절반을 넘으면 요청을 보내지 않는다", async () => {
    const server = open();
    const user = userEvent.setup();
    const dialog = await openDialog(user);

    await user.type(within(dialog).getByLabelText(/이름/u), "겹침");
    await user.clear(within(dialog).getByLabelText(/겹침/u));
    await user.type(within(dialog).getByLabelText(/겹침/u), "257");
    await user.click(within(dialog).getByRole("button", { name: "생성" }));

    expect(
      within(dialog).getByText("0 이상이고 조각 최대 크기의 절반 이하인 숫자로 적습니다."),
    ).toBeTruthy();
    expect(server.calls).toEqual([]);
  });

  test("최소 점수가 범위 밖이면 요청을 보내지 않는다", async () => {
    const server = open();
    const user = userEvent.setup();
    const dialog = await openDialog(user);

    await user.type(within(dialog).getByLabelText(/이름/u), "점수");
    await user.type(within(dialog).getByLabelText(/최소 점수 기본값/u), "1.5");
    await user.click(within(dialog).getByRole("button", { name: "생성" }));

    expect(within(dialog).getByText("0 이상 1 이하의 숫자로 적거나 비워 둡니다.")).toBeTruthy();
    expect(server.calls).toEqual([]);
  });

  test("같은 이름이 있으면 이름 칸 아래에 알리고 창은 열린 채 남는다", async () => {
    open();
    const user = userEvent.setup();
    const dialog = await openDialog(user);

    await user.type(within(dialog).getByLabelText(/이름/u), "설비 지식베이스");
    await user.click(within(dialog).getByRole("button", { name: "생성" }));

    expect(await within(dialog).findByText("같은 이름의 지식베이스가 이미 있습니다.")).toBeTruthy();
    expect(screen.getByRole("dialog", { name: "지식베이스 생성" })).toBeTruthy();
    expect(visited()).toEqual([]);
  });

  test("리랭커를 끄고 최소 점수를 적으면 서버의 거절이 스위치 아래에 서고 최소 점수 칸에 위험 표시가 선다", async () => {
    open();
    const user = userEvent.setup();
    const dialog = await openDialog(user);

    await user.type(within(dialog).getByLabelText(/이름/u), "점수");
    await user.click(within(dialog).getByRole("switch", { name: "리랭커 사용" }));
    await user.type(within(dialog).getByLabelText(/최소 점수 기본값/u), "0.3");
    await user.click(within(dialog).getByRole("button", { name: "생성" }));

    expect(
      await within(dialog).findByText(
        "최소 점수 기본값이 있는 지식베이스는 리랭커를 끌 수 없습니다. 최소 점수 기본값을 비우거나 리랭커를 켜 두세요.",
      ),
    ).toBeTruthy();
    expect(
      within(dialog)
        .getByLabelText(/최소 점수 기본값/u)
        .getAttribute("aria-invalid"),
    ).toBe("true");
    expect(visited()).toEqual([]);
  });

  test("서버의 422 는 서버의 글이 아니라 화면의 문장으로 칸 아래에 보인다", async () => {
    open();
    network.use(http.post(api("/admin/knowledge-bases"), () => invalid("chunking", "max_tokens")));
    const user = userEvent.setup();
    const dialog = await openDialog(user);

    await user.type(within(dialog).getByLabelText(/이름/u), "새 지식베이스");
    await user.click(within(dialog).getByRole("button", { name: "생성" }));

    expect(await within(dialog).findByText("64 이상 8192 이하의 숫자로 적습니다.")).toBeTruthy();
    expect(within(dialog).queryByText("서버가 준 영어 글")).toBeNull();
  });

  test("칸을 가리지 못한 실패는 창 위의 위험 알림으로 보인다", async () => {
    open();
    network.use(
      http.post(api("/admin/knowledge-bases"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );
    const user = userEvent.setup();
    const dialog = await openDialog(user);

    await user.type(within(dialog).getByLabelText(/이름/u), "새 지식베이스");
    await user.click(within(dialog).getByRole("button", { name: "생성" }));

    const alert = await within(dialog).findByRole("alert");
    expect(within(alert).getByText("지식베이스를 생성하지 못했습니다")).toBeTruthy();
  });
});
