// 그룹 하나의 화면(`/groups/<UUID>`, group-kb 티켓 05). 이름과 설명과 UUID, 든 지식베이스, 문서와 원천, 설정 저장, 삭제의 순서,
// 없는 UUID 의 안내를 본다. 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다.

import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, test } from "vitest";
import { aGroupDetail, inKnowledgeBases } from "../../testing/groups";
import { serveGroupsApi } from "../../testing/groupServer";
import { aGroupId, aKnowledgeBaseId } from "../../testing/ids";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn, visited } from "../../testing/session";
import { GroupPage } from "./GroupPage";

const DEFAULT = aGroupDetail("기본", {
  is_default: true,
  knowledge_bases: inKnowledgeBases("전사 지식베이스"),
  document_count: 12,
  source_count: 2,
});
const EMPTY = aGroupDetail("빈 그룹", { description: "아직 비어 있다" });
const FILLED = aGroupDetail("설비 매뉴얼", {
  knowledge_bases: inKnowledgeBases("설비 지식베이스", "전사 지식베이스"),
  document_count: 3,
  deleted_document_count: 2,
  source_count: 1,
  deleted_source_count: 1,
  retention_ends_at: "2026-12-28T12:00:00Z",
});

function open(name: string, groups = [DEFAULT, EMPTY, FILLED]) {
  signedIn();
  const server = serveGroupsApi(groups);
  renderPage(<GroupPage id={aGroupId(name)} />);
  return server;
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

describe("그룹의 정보", () => {
  test("경로 줄, 제목, 설명, UUID 를 보인다. 경로의 그룹은 목록으로 가는 링크다", async () => {
    open("빈 그룹");

    expect(await screen.findByRole("heading", { level: 1, name: "빈 그룹" })).toBeTruthy();
    const path = screen.getByRole("navigation", { name: "경로" });
    expect(within(path).getByRole("link", { name: "그룹" }).getAttribute("href")).toBe("/groups");
    expect(screen.getByText("아직 비어 있다")).toBeTruthy();
    expect(screen.getByText(aGroupId("빈 그룹"))).toBeTruthy();
  });

  test("든 지식베이스의 이름은 그 지식베이스 하나 화면으로 가는 링크다", async () => {
    open("설비 매뉴얼");

    const list = await screen.findByRole("list", { name: "든 지식베이스" });
    expect(
      within(list)
        .getAllByRole("listitem")
        .map((item) => item.textContent),
    ).toEqual(["설비 지식베이스", "전사 지식베이스"]);
    expect(
      within(list)
        .getAllByRole("link")
        .map((link) => [link.textContent, link.getAttribute("href")]),
    ).toEqual([
      ["설비 지식베이스", `/knowledge-bases/${aKnowledgeBaseId("설비 지식베이스")}`],
      ["전사 지식베이스", `/knowledge-bases/${aKnowledgeBaseId("전사 지식베이스")}`],
    ]);
  });

  test("어느 지식베이스에도 들지 않았으면 그 사실을 알린다", async () => {
    open("빈 그룹");

    expect(await screen.findByText("어느 지식베이스에도 들어 있지 않습니다.")).toBeTruthy();
  });

  test("문서와 원천의 수를 보이고 문서 목록에서 보기는 이 그룹으로 거른 목록으로 간다", async () => {
    open("설비 매뉴얼");

    const link = await screen.findByRole("link", { name: "문서 목록에서 보기" });
    expect(link.getAttribute("href")).toBe(`/documents?group=${aGroupId("설비 매뉴얼")}`);
    const facts = screen.getByRole("heading", { name: "문서와 원천" }).closest("section");
    expect(facts?.textContent).toContain("3건");
    expect(facts?.textContent).toContain("1개");
  });

  test("기본 그룹에는 기본 표지가 붙고 삭제 단추가 꺼지며 까닭이 선다", async () => {
    open("기본");

    await screen.findByRole("heading", { level: 1, name: "기본" });
    const remove = screen.getByRole("button", { name: "그룹 삭제" });
    expect(remove.hasAttribute("disabled")).toBe(true);
    expect(screen.getByText("기본 그룹은 삭제할 수 없습니다.")).toBeTruthy();
  });
});

describe("없는 UUID", () => {
  test("그룹을 찾을 수 없다고 알리고 목록으로 가는 링크를 둔다", async () => {
    open("없는 그룹", [DEFAULT]);

    expect(await screen.findByRole("heading", { name: "그룹을 찾을 수 없습니다" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "그룹 목록으로" }).getAttribute("href")).toBe(
      "/groups",
    );
  });

  test("읽다가 서버가 오류를 내면 없는 그룹이 아니라 읽지 못했다고 알린다", async () => {
    signedIn();
    network.use(
      http.get(api("/admin/groups/:id"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );
    renderPage(<GroupPage id={aGroupId("빈 그룹")} />);

    expect(await screen.findByText("그룹을 읽지 못했습니다")).toBeTruthy();
    expect(screen.queryByText("그룹을 찾을 수 없습니다")).toBeNull();
  });

  test("UUID 모양이 아닌 주소는 서버에 묻지 않고 찾을 수 없다고 알린다", async () => {
    signedIn();
    const server = serveGroupsApi([DEFAULT]);
    renderPage(<GroupPage id="설비-매뉴얼" />);

    expect(await screen.findByRole("heading", { name: "그룹을 찾을 수 없습니다" })).toBeTruthy();
    expect(server.detailReads()).toBe(0);
  });

  test("화면을 연 사이 그룹이 삭제되면 다시 읽을 때 낡은 값 대신 찾을 수 없다고 알린다", async () => {
    open("빈 그룹", [DEFAULT, EMPTY]);
    expect(await screen.findByText("아직 비어 있다")).toBeTruthy();

    network.use(
      http.get(api("/admin/groups/:id"), () =>
        HttpResponse.json(problem("group_not_found", "그룹이 없습니다", 404), { status: 404 }),
      ),
    );
    // SWR 은 방금 읽은 2초 안의 포커스 읽기를 겹침으로 거른다. 그 간격이 지난 뒤 포커스를 준다.
    await new Promise((resolve) => setTimeout(resolve, 2_200));
    fireEvent.focus(window);

    expect(await screen.findByRole("heading", { name: "그룹을 찾을 수 없습니다" })).toBeTruthy();
    expect(screen.queryByText("아직 비어 있다")).toBeNull();
  }, 15_000);
});

describe("설정", () => {
  test("고치지 않았으면 저장과 되돌리기가 꺼져 있다", async () => {
    open("빈 그룹");

    await screen.findByRole("heading", { level: 1, name: "빈 그룹" });
    expect(screen.getByRole("button", { name: "저장" }).hasAttribute("disabled")).toBe(true);
    expect(screen.getByRole("button", { name: "되돌리기" }).hasAttribute("disabled")).toBe(true);
  });

  test("고친 칸만 보내고 저장하면 제목이 새 이름이 되며 주소는 그대로 UUID 다", async () => {
    const server = open("빈 그룹");
    const user = userEvent.setup();
    const name = await screen.findByLabelText<HTMLInputElement>(/이름/u);

    await user.clear(name);
    await user.type(name, "새 이름");
    await user.click(screen.getByRole("button", { name: "저장" }));

    expect(await screen.findByRole("heading", { level: 1, name: "새 이름" })).toBeTruthy();
    expect(server.calls).toEqual([
      {
        method: "PATCH",
        path: `/api/v1/admin/groups/${aGroupId("빈 그룹")}`,
        body: { name: "새 이름" },
      },
    ]);
    // UUID 는 그대로다.
    expect(screen.getByText(aGroupId("빈 그룹"))).toBeTruthy();
  });

  test("이름을 고치는 사이 다른 운영자가 설명을 바꿔도 저장은 이름만 보낸다", async () => {
    const server = open("빈 그룹");
    const user = userEvent.setup();
    const name = await screen.findByLabelText<HTMLInputElement>(/이름/u);
    await user.type(name, "추가");

    network.use(
      http.get(api("/admin/groups/:id"), () =>
        HttpResponse.json(aGroupDetail("빈 그룹", { description: "다른 운영자가 고친 설명" })),
      ),
    );
    // SWR 은 방금 읽은 2초 안의 포커스 읽기를 겹침으로 거른다. 그 간격이 지난 뒤 포커스를 준다.
    await new Promise((resolve) => setTimeout(resolve, 2_200));
    fireEvent.focus(window);
    await waitFor(() => {
      expect(screen.getByLabelText<HTMLTextAreaElement>(/설명/u).value).toBe(
        "다른 운영자가 고친 설명",
      );
    });
    expect(name.value).toBe("빈 그룹추가");

    await user.click(screen.getByRole("button", { name: "저장" }));

    await waitFor(() => {
      expect(server.calls).toHaveLength(1);
    });
    expect(server.calls[0]?.body).toEqual({ name: "빈 그룹추가" });
  }, 15_000);

  test("되돌리기는 읽은 값으로 칸을 되돌린다", async () => {
    open("빈 그룹");
    const user = userEvent.setup();
    const name = await screen.findByLabelText<HTMLInputElement>(/이름/u);

    await user.type(name, "추가");
    expect(name.value).toBe("빈 그룹추가");
    await user.click(screen.getByRole("button", { name: "되돌리기" }));

    expect(name.value).toBe("빈 그룹");
  });

  test("이름이 겹치면 이름 칸 아래에 알린다", async () => {
    open("빈 그룹");
    const user = userEvent.setup();
    const name = await screen.findByLabelText<HTMLInputElement>(/이름/u);

    await user.clear(name);
    await user.type(name, "설비 매뉴얼");
    await user.click(screen.getByRole("button", { name: "저장" }));

    expect(await screen.findByText("같은 이름의 그룹이 이미 있습니다.")).toBeTruthy();
    // 칸의 값은 고친 채로 남는다.
    expect(name.value).toBe("설비 매뉴얼");
  });

  test("서버의 422 는 화면의 문장으로 그 칸 아래에 보인다", async () => {
    open("빈 그룹");
    network.use(http.patch(api("/admin/groups/:id"), () => invalid("name")));
    const user = userEvent.setup();
    const name = await screen.findByLabelText<HTMLInputElement>(/이름/u);

    await user.type(name, "가");
    await user.click(screen.getByRole("button", { name: "저장" }));

    expect(
      await screen.findByText(
        "이름은 1자 이상 50자 이하로 적습니다. 줄 바꿈과 UUID 모양의 글자는 쓸 수 없습니다.",
      ),
    ).toBeTruthy();
    expect(screen.queryByText("서버가 준 영어 글")).toBeNull();
  });

  test("이름을 비우면 요청을 보내지 않고 규칙을 알린다", async () => {
    const server = open("빈 그룹");
    const user = userEvent.setup();
    const name = await screen.findByLabelText<HTMLInputElement>(/이름/u);

    await user.clear(name);
    await user.click(screen.getByRole("button", { name: "저장" }));

    expect(await screen.findByText(/이름은 1자 이상 50자 이하로 적습니다/u)).toBeTruthy();
    expect(server.calls).toEqual([]);
  });
});

describe("삭제", () => {
  test("비어 있는 그룹은 확인 창을 거쳐 지우고 그룹 목록으로 간다", async () => {
    const server = open("빈 그룹");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "그룹 삭제" }));

    const dialog = await screen.findByRole("dialog", { name: "빈 그룹 그룹을 삭제합니다" });
    await user.click(within(dialog).getByRole("button", { name: "그룹 삭제" }));

    await waitFor(() => {
      expect(visited()).toEqual(["/groups"]);
    });
    expect(server.calls).toEqual([
      { method: "DELETE", path: `/api/v1/admin/groups/${aGroupId("빈 그룹")}`, body: null },
    ]);
  });

  test("남은 것이 있으면 거부 창이 뜨고 삭제 요청은 가지 않는다", async () => {
    const server = open("설비 매뉴얼");
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "그룹 삭제" }));

    const dialog = await screen.findByRole("dialog", {
      name: "설비 매뉴얼 그룹을 삭제할 수 없습니다",
    });
    expect(within(dialog).getByRole("list", { name: "남은 것" })).toBeTruthy();
    expect(server.calls).toEqual([]);
    // 닫으면 화면으로 돌아온다.
    await user.click(within(dialog).getByRole("button", { name: "닫기" }));
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  test("확인 창을 연 뒤 문서가 들어와 409 를 받으면 거부 창으로 바뀐다", async () => {
    open("빈 그룹");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "그룹 삭제" }));
    const confirm = await screen.findByRole("dialog", { name: "빈 그룹 그룹을 삭제합니다" });
    network.use(
      http.delete(api("/admin/groups/:id"), () =>
        HttpResponse.json(
          {
            ...problem("group_not_empty", "그룹이 비어 있지 않습니다", 409),
            document_count: 4,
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
    expect(
      within(within(denied).getByRole("list", { name: "남은 것" })).getAllByRole("listitem")[0]
        ?.textContent,
    ).toBe("문서4건문서 목록에서 보기");
    expect(visited()).toEqual([]);
  });
});
