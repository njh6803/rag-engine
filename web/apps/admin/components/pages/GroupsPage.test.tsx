// 그룹 목록 화면(`/groups`, group-kb 티켓 05). 표, 탐색 줄, 생성 창, 수정 창, 삭제의 순서(조회 → 거부 창이나 확인 창, 확인 창을 연
// 뒤 409 가 오면 거부 창으로 바뀜, 창을 연 사이 그룹이 삭제된 때의 문장)를 본다. 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다.

import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, test } from "vitest";
import { aGroupDetail, inKnowledgeBases } from "../../testing/groups";
import { serveGroupsApi } from "../../testing/groupServer";
import { aGroupId } from "../../testing/ids";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn, visited } from "../../testing/session";
import { GroupsPage } from "./GroupsPage";

const DEFAULT = aGroupDetail("기본", {
  is_default: true,
  description: "처음부터 있는 그룹",
  knowledge_bases: inKnowledgeBases("전사 지식베이스", "설비 지식베이스"),
  document_count: 12,
  source_count: 2,
});
const EMPTY = aGroupDetail("빈 그룹");
const FILLED = aGroupDetail("설비 매뉴얼", {
  description: "점검과 교체",
  knowledge_bases: inKnowledgeBases("설비 지식베이스"),
  document_count: 3,
  deleted_document_count: 2,
  source_count: 1,
  deleted_source_count: 1,
  retention_ends_at: "2026-12-28T12:00:00Z",
});

function open(groups = [DEFAULT, EMPTY, FILLED]) {
  signedIn();
  const server = serveGroupsApi(groups);
  renderPage(<GroupsPage />);
  return server;
}

/** 이름이 `name` 인 그룹 줄의 ⋯ 메뉴에서 항목을 고른다. */
async function pick(user: ReturnType<typeof userEvent.setup>, name: string, item: "수정" | "삭제") {
  await user.click(await screen.findByRole("button", { name: `${name} 메뉴` }));
  await user.click(screen.getByRole("menuitem", { name: item }));
}

/** 서버가 422 로 거절한 칸 하나. */
function invalid(field: string) {
  return HttpResponse.json(
    {
      ...problem("validation_error", "입력이 맞지 않습니다", 422),
      errors: [{ loc: ["body", field], type: "string_too_long", msg: "서버가 준 영어 글" }],
    },
    { status: 422 },
  );
}

describe("화면의 틀", () => {
  test("탐색에서 그룹 줄은 문서 다음, 검색 시험 앞에 있고 이 화면이 현재 쪽이다", async () => {
    open();

    const nav = await screen.findByRole("navigation", { name: "관리자 페이지" });
    const links = within(nav)
      .getAllByRole("link")
      .map((link) => link.textContent);
    expect(links.indexOf("그룹")).toBe(links.indexOf("문서") + 1);
    expect(links.indexOf("그룹")).toBeLessThan(links.indexOf("검색 시험"));
    const link = within(nav).getByRole("link", { name: "그룹" });
    expect(link.getAttribute("href")).toBe("/groups");
    expect(link.getAttribute("aria-current")).toBe("page");
  });

  test("제목과 설명과 그룹 생성 단추를 보인다", async () => {
    open();

    expect(await screen.findByRole("heading", { level: 1, name: "그룹" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "그룹 생성" })).toBeTruthy();
  });
});

describe("그룹 표", () => {
  test("그룹마다 이름과 설명, 든 지식베이스, 문서와 원천의 수를 보이고 이름은 그 그룹의 화면으로 가는 링크다", async () => {
    open();

    const table = await screen.findByRole("table", { name: "그룹" });
    const row = within(table).getByRole("row", { name: /처음부터 있는 그룹/u });
    const link = within(row).getByRole("link", { name: "기본" });
    expect(link.getAttribute("href")).toBe(`/groups/${aGroupId("기본")}`);
    expect(within(row).getByText("처음부터 있는 그룹")).toBeTruthy();
    expect(within(row).getByText("전사 지식베이스, 설비 지식베이스")).toBeTruthy();
    expect(within(row).getByText("12")).toBeTruthy();
    expect(within(row).getByText("2")).toBeTruthy();
  });

  test("기본 그룹에만 기본 표지가 붙는다", async () => {
    open();

    const table = await screen.findByRole("table", { name: "그룹" });
    // 기본 그룹의 줄에는 이름 링크와 표지, 둘이 "기본" 글자로 선다.
    const defaultRow = within(table).getByRole("row", { name: /처음부터 있는 그룹/u });
    expect(within(defaultRow).getAllByText("기본")).toHaveLength(2);
    expect(
      within(within(table).getByRole("row", { name: /빈 그룹/u })).queryByText("기본"),
    ).toBeNull();
  });

  test("어느 지식베이스에도 들지 않은 그룹은 그 사실을 흐린 글로 보인다", async () => {
    open();

    const table = await screen.findByRole("table", { name: "그룹" });
    const row = within(table).getByRole("row", { name: /빈 그룹/u });
    expect(within(row).getByText("어느 지식베이스에도 들어 있지 않습니다")).toBeTruthy();
  });

  test("그룹이 없으면 생성을 안내한다", async () => {
    open([]);

    expect(await screen.findByText("그룹이 없습니다. 그룹을 생성하세요.")).toBeTruthy();
  });

  test("기본 그룹의 메뉴에서 삭제는 눌리지 않고 까닭이 선다", async () => {
    open();
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "기본 메뉴" }));

    const remove = screen.getByRole("menuitem", { name: "삭제" });
    expect(remove.hasAttribute("disabled")).toBe(true);
    expect(screen.getByText("기본 그룹은 삭제할 수 없습니다")).toBeTruthy();
  });

  test("읽지 못하면 알림을 보인다", async () => {
    signedIn();
    network.use(
      http.get(api("/admin/groups"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );
    renderPage(<GroupsPage />);

    // 읽은 값이 없으면 "아래는 … 읽은 값입니다" 없이 까닭만 적는다.
    expect(await screen.findByText("값을 새로 읽지 못했습니다")).toBeTruthy();
    expect(screen.queryByRole("table", { name: "그룹" })).toBeNull();
  });
});

describe("그룹 생성", () => {
  test("이름과 설명을 적어 생성하면 그 본문으로 요청하고 새 그룹의 화면으로 간다", async () => {
    const server = open();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "그룹 생성" }));
    const dialog = screen.getByRole("dialog", { name: "그룹 생성" });

    await user.type(within(dialog).getByLabelText(/이름/u), "  현장 점검  ");
    await user.type(within(dialog).getByLabelText(/설명/u), "현장에서 쓰는 문서");
    await user.click(within(dialog).getByRole("button", { name: "생성" }));

    await waitFor(() => {
      expect(visited()).toEqual([`/groups/${aGroupId("현장 점검")}`]);
    });
    // 앞뒤 공백은 다듬어 보낸다.
    expect(server.calls).toEqual([
      {
        method: "POST",
        path: "/api/v1/admin/groups",
        body: { name: "현장 점검", description: "현장에서 쓰는 문서" },
      },
    ]);
  });

  test("이름이 비었으면 요청을 보내지 않고 이름 칸 아래에 규칙을 알린다", async () => {
    const server = open();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "그룹 생성" }));
    const dialog = screen.getByRole("dialog", { name: "그룹 생성" });

    await user.click(within(dialog).getByRole("button", { name: "생성" }));

    expect(
      within(dialog).getByText(
        "이름은 1자 이상 50자 이하로 적습니다. 줄 바꿈과 UUID 모양의 글자는 쓸 수 없습니다.",
      ),
    ).toBeTruthy();
    expect(server.calls).toEqual([]);
  });

  test("같은 이름이 있으면 이름 칸 아래에 알리고 창은 열린 채 남는다", async () => {
    open();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "그룹 생성" }));
    const dialog = screen.getByRole("dialog", { name: "그룹 생성" });

    await user.type(within(dialog).getByLabelText(/이름/u), "빈 그룹");
    await user.click(within(dialog).getByRole("button", { name: "생성" }));

    expect(await within(dialog).findByText("같은 이름의 그룹이 이미 있습니다.")).toBeTruthy();
    expect(screen.getByRole("dialog", { name: "그룹 생성" })).toBeTruthy();
    expect(visited()).toEqual([]);
  });

  test("서버의 422 는 서버의 글이 아니라 화면의 문장으로 칸 아래에 보인다", async () => {
    open();
    network.use(http.post(api("/admin/groups"), () => invalid("description")));
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "그룹 생성" }));
    const dialog = screen.getByRole("dialog", { name: "그룹 생성" });

    await user.type(within(dialog).getByLabelText(/이름/u), "새 그룹");
    await user.click(within(dialog).getByRole("button", { name: "생성" }));

    expect(await within(dialog).findByText("설명은 500자 이하로 적습니다.")).toBeTruthy();
    expect(within(dialog).queryByText("서버가 준 영어 글")).toBeNull();
  });

  test("칸을 가리지 못한 실패는 창 위의 위험 알림으로 보인다", async () => {
    open();
    network.use(
      http.post(api("/admin/groups"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "그룹 생성" }));
    const dialog = screen.getByRole("dialog", { name: "그룹 생성" });

    await user.type(within(dialog).getByLabelText(/이름/u), "새 그룹");
    await user.click(within(dialog).getByRole("button", { name: "생성" }));

    const alert = await within(dialog).findByRole("alert");
    expect(within(alert).getByText("그룹을 생성하지 못했습니다")).toBeTruthy();
  });

  test("취소하면 요청 없이 창이 닫힌다", async () => {
    const server = open();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "그룹 생성" }));

    await user.click(
      within(screen.getByRole("dialog", { name: "그룹 생성" })).getByRole("button", {
        name: "취소",
      }),
    );

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(server.calls).toEqual([]);
  });
});

describe("그룹 수정", () => {
  test("지금 이름과 설명이 채워져 있고 UUID 를 함께 보인다", async () => {
    open();
    const user = userEvent.setup();

    await pick(user, "설비 매뉴얼", "수정");

    const dialog = screen.getByRole("dialog", { name: "그룹 수정" });
    expect(within(dialog).getByLabelText<HTMLInputElement>(/이름/u).value).toBe("설비 매뉴얼");
    expect(within(dialog).getByLabelText<HTMLInputElement>(/설명/u).value).toBe("점검과 교체");
    expect(within(dialog).getByText(aGroupId("설비 매뉴얼"))).toBeTruthy();
  });

  test("고친 칸만 보내고 저장하면 창이 닫히며 목록에 새 이름이 보인다", async () => {
    const server = open();
    const user = userEvent.setup();
    await pick(user, "설비 매뉴얼", "수정");
    const dialog = screen.getByRole("dialog", { name: "그룹 수정" });

    const name = within(dialog).getByLabelText(/이름/u);
    await user.clear(name);
    await user.type(name, "설비 점검");
    await user.click(within(dialog).getByRole("button", { name: "저장" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(server.calls).toEqual([
      {
        method: "PATCH",
        path: `/api/v1/admin/groups/${aGroupId("설비 매뉴얼")}`,
        body: { name: "설비 점검" },
      },
    ]);
    expect(await screen.findByRole("link", { name: "설비 점검" })).toBeTruthy();
  });

  test("아무것도 고치지 않고 저장하면 요청 없이 닫힌다", async () => {
    const server = open();
    const user = userEvent.setup();
    await pick(user, "설비 매뉴얼", "수정");

    await user.click(
      within(screen.getByRole("dialog", { name: "그룹 수정" })).getByRole("button", {
        name: "저장",
      }),
    );

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(server.calls).toEqual([]);
  });

  test("다른 그룹과 이름이 겹치면 이름 칸 아래에 알린다", async () => {
    open();
    const user = userEvent.setup();
    await pick(user, "설비 매뉴얼", "수정");
    const dialog = screen.getByRole("dialog", { name: "그룹 수정" });

    const name = within(dialog).getByLabelText(/이름/u);
    await user.clear(name);
    await user.type(name, "빈 그룹");
    await user.click(within(dialog).getByRole("button", { name: "저장" }));

    expect(await within(dialog).findByText("같은 이름의 그룹이 이미 있습니다.")).toBeTruthy();
  });
});

describe("그룹 삭제", () => {
  test("비어 있는 그룹은 먼저 그룹 하나를 읽고 확인 창을 띄운다. 확인하면 삭제하고 목록에서 빠진다", async () => {
    const server = open();
    const user = userEvent.setup();

    await pick(user, "빈 그룹", "삭제");

    const dialog = await screen.findByRole("dialog", { name: "빈 그룹 그룹을 삭제합니다" });
    expect(server.detailReads()).toBe(1);
    expect(
      within(dialog).getByText("이 그룹에는 문서와 원천이 없습니다. 삭제하면 되돌릴 수 없습니다."),
    ).toBeTruthy();
    await user.click(within(dialog).getByRole("button", { name: "그룹 삭제" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog")).toBeNull();
    });
    expect(server.calls).toEqual([
      { method: "DELETE", path: `/api/v1/admin/groups/${aGroupId("빈 그룹")}`, body: null },
    ]);
    await waitFor(() => {
      expect(screen.queryByRole("link", { name: "빈 그룹" })).toBeNull();
    });
  });

  test("문서와 원천이 남은 그룹은 거부 창이 뜨고 남은 수 넷과 보관 기간이 끝나는 날을 보인다. 삭제 요청은 가지 않는다", async () => {
    const server = open();
    const user = userEvent.setup();

    await pick(user, "설비 매뉴얼", "삭제");

    const dialog = await screen.findByRole("dialog", {
      name: "설비 매뉴얼 그룹을 삭제할 수 없습니다",
    });
    const list = within(dialog).getByRole("list", { name: "남은 것" });
    const rows = within(list).getAllByRole("listitem");
    expect(rows.map((row) => row.textContent)).toEqual([
      "문서3건문서 목록에서 보기",
      "임시 삭제한 문서2건보관 기간이 끝나는 12-28 뒤에 사라집니다",
      "원천1개",
      "보관 중인 원천1개보관 기간이 끝나는 12-28 뒤에 사라집니다",
    ]);
    expect(within(dialog).getByRole("button", { name: "그룹 삭제" }).hasAttribute("disabled")).toBe(
      true,
    );
    expect(
      within(dialog).getByRole("link", { name: "문서 목록에서 보기" }).getAttribute("href"),
    ).toBe(`/documents?group=${aGroupId("설비 매뉴얼")}`);
    expect(server.calls).toEqual([]);
  });

  test("확인 창을 연 뒤 문서가 들어와 서버가 409 로 거부하면 확인 창이 거부 창으로 바뀌고 그 응답의 수를 보인다", async () => {
    open();
    const user = userEvent.setup();
    await pick(user, "빈 그룹", "삭제");
    const confirm = await screen.findByRole("dialog", { name: "빈 그룹 그룹을 삭제합니다" });
    // 창을 연 사이 문서 하나가 들어왔다. 서버는 그 수로 거부한다.
    network.use(
      http.delete(api("/admin/groups/:id"), () =>
        HttpResponse.json(
          {
            ...problem("group_not_empty", "그룹이 비어 있지 않습니다", 409),
            document_count: 1,
            deleted_document_count: 0,
            source_count: 0,
            deleted_source_count: 0,
            retention_ends_at: null,
          },
          { status: 409 },
        ),
      ),
    );

    await user.click(within(confirm).getByRole("button", { name: "그룹 삭제" }));

    const denied = await screen.findByRole("dialog", { name: "빈 그룹 그룹을 삭제할 수 없습니다" });
    expect(screen.queryByRole("dialog", { name: "빈 그룹 그룹을 삭제합니다" })).toBeNull();
    expect(
      within(within(denied).getByRole("list", { name: "남은 것" })).getAllByRole("listitem")[0]
        ?.textContent,
    ).toBe("문서1건문서 목록에서 보기");
  });

  test("확인 창을 연 사이 그룹이 삭제되었으면 그 문장을 창 안에 보인다", async () => {
    open();
    const user = userEvent.setup();
    await pick(user, "빈 그룹", "삭제");
    const confirm = await screen.findByRole("dialog", { name: "빈 그룹 그룹을 삭제합니다" });
    network.use(
      http.delete(api("/admin/groups/:id"), () =>
        HttpResponse.json(problem("group_not_found", "그룹이 없습니다", 404), { status: 404 }),
      ),
    );

    await user.click(within(confirm).getByRole("button", { name: "그룹 삭제" }));

    const alert = await within(confirm).findByRole("alert");
    expect(
      within(alert).getByText("이 그룹이 삭제되었습니다. 목록을 다시 확인하세요."),
    ).toBeTruthy();
    // 창은 열린 채 남는다.
    expect(screen.getByRole("dialog", { name: "빈 그룹 그룹을 삭제합니다" })).toBeTruthy();
  });

  test("삭제를 누른 사이 그룹이 이미 없어졌으면 그룹을 읽지 못했다는 알림에 같은 문장을 보인다", async () => {
    open();
    const user = userEvent.setup();
    network.use(
      http.get(api("/admin/groups/:id"), () =>
        HttpResponse.json(problem("group_not_found", "그룹이 없습니다", 404), { status: 404 }),
      ),
    );

    await pick(user, "빈 그룹", "삭제");

    const dialog = await screen.findByRole("dialog", { name: "빈 그룹 그룹을 삭제합니다" });
    const alert = await within(dialog).findByRole("alert");
    expect(within(alert).getByText("그룹을 읽지 못했습니다")).toBeTruthy();
    expect(
      within(alert).getByText("이 그룹이 삭제되었습니다. 목록을 다시 확인하세요."),
    ).toBeTruthy();
  });

  test("서버가 기본 그룹을 막으면 그 문장을 창 안에 보인다", async () => {
    open([EMPTY]);
    const user = userEvent.setup();
    await pick(user, "빈 그룹", "삭제");
    const confirm = await screen.findByRole("dialog", { name: "빈 그룹 그룹을 삭제합니다" });
    network.use(
      http.delete(api("/admin/groups/:id"), () =>
        HttpResponse.json(problem("group_protected", "기본 그룹입니다", 409), { status: 409 }),
      ),
    );

    await user.click(within(confirm).getByRole("button", { name: "그룹 삭제" }));

    expect(await within(confirm).findByText("기본 그룹은 삭제할 수 없습니다.")).toBeTruthy();
  });
});
