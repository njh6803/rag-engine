// 원천 만들기 화면(`/new-source`, 티켓 20, 명세 "화면"). 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다. 폴더를 눌러 내려가 고르고
// 만들면 서버가 받는 본문과 옮겨 가는 곳, 서버가 거절한 까닭이 그 칸에 사람의 말로 서는 것, 비운 칸은 요청 없이 알리는 것, 연결
// 확인, 폴더 목록과 그룹 목록을 읽지 못할 때를 본다.

import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, test } from "vitest";
import {
  aGate,
  failFolders,
  serveEdits,
  serveFolders,
  serveGroups,
  settle,
} from "../../testing/folderServer";
import { aFolder, aFolderList } from "../../testing/folders";
import { aGroupId } from "../../testing/ids";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn, visited } from "../../testing/session";
import { SourceCreatePage } from "./SourceCreatePage";

const TREE = {
  "": aFolderList("", [
    aFolder("manuals"),
    aFolder("handbook", { selectable: false, used_by: "nas-handbook" }),
  ]),
  manuals: aFolderList("manuals", [aFolder("2026", { path: "manuals/2026" })]),
};

function open(defaultGroup?: string): void {
  signedIn();
  serveGroups(["engineering", "sales"], defaultGroup);
  renderPage(<SourceCreatePage />);
}

async function name(value: string): Promise<void> {
  await userEvent.type(await screen.findByRole("textbox", { name: "이름" }), value);
}

async function pick(folder: string): Promise<void> {
  await userEvent.click(await screen.findByRole("button", { name: folder }));
}

function validation(type: string, field: string) {
  return HttpResponse.json(
    {
      ...problem("validation_error", "입력이 맞지 않습니다", 422),
      errors: [{ loc: ["body", field], type, msg: "서버가 준 글" }],
    },
    { status: 422 },
  );
}

describe("폴더를 골라 만든다", () => {
  test("폴더를 눌러 내려가 고르고 만들면 그 본문으로 요청하고 원천 화면으로 간다", async () => {
    const folders = serveFolders(TREE);
    const calls = serveEdits();
    open();

    await name("nas-new");
    await userEvent.click(await screen.findByRole("button", { name: "manuals 안으로 들어가기" }));
    await pick("2026");
    await userEvent.click(screen.getByRole("button", { name: "만들기" }));

    await screen.findByRole("button", { name: "만들기" });
    expect(calls).toEqual([
      {
        method: "POST",
        path: "/api/v1/admin/sources",
        body: {
          name: "nas-new",
          kind: "pull",
          connector: "server_path",
          config: { folder: "manuals/2026" },
          group: aGroupId("engineering"),
          exclude_patterns: [],
          schedule: "0 2 * * *",
        },
      },
    ]);
    expect(visited()).toEqual(["/sources/nas-new"]);
    expect(folders.reads).toEqual([
      { path: "", forSource: null },
      { path: "manuals", forSource: null },
    ]);
  });

  test("그룹을 고르지 않으면 이름순 첫 그룹이 아니라 기본 그룹을 보내고 칸에도 보인다", async () => {
    serveFolders(TREE);
    const calls = serveEdits();
    open("sales");

    await name("nas-default");
    await pick("manuals");
    const select = await screen.findByRole("combobox", { name: "그룹" });
    expect(select).toHaveProperty("value", aGroupId("sales"));
    await userEvent.click(screen.getByRole("button", { name: "만들기" }));

    await screen.findByRole("button", { name: "만들기" });
    expect(calls[0]?.body).toMatchObject({ group: aGroupId("sales") });
  });

  test("그룹, 일정, 제외 패턴을 고르고 적으면 본문에 그대로 실린다", async () => {
    serveFolders(TREE);
    const calls = serveEdits();
    open();

    await name("nas-weekly");
    await pick("manuals");
    await userEvent.selectOptions(await screen.findByRole("combobox", { name: "그룹" }), "sales");
    await userEvent.click(screen.getByRole("radio", { name: "매주" }));
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "요일" }), "5");
    await userEvent.type(screen.getByRole("textbox", { name: /^제외 패턴/ }), "**/~$*\n\n  *.tmp ");
    await userEvent.click(screen.getByRole("button", { name: "만들기" }));

    await screen.findByRole("button", { name: "만들기" });
    expect(calls[0]?.body).toEqual({
      name: "nas-weekly",
      kind: "pull",
      connector: "server_path",
      config: { folder: "manuals" },
      group: aGroupId("sales"),
      exclude_patterns: ["**/~$*", "*.tmp"],
      schedule: "0 3 * * 5",
    });
  });

  test("일정 없음을 고르면 일정을 보내지 않는다", async () => {
    serveFolders(TREE);
    const calls = serveEdits();
    open();

    await name("nas-manual-only");
    await pick("manuals");
    await userEvent.click(screen.getByRole("radio", { name: "일정 없음" }));
    await userEvent.click(screen.getByRole("button", { name: "만들기" }));

    await screen.findByRole("button", { name: "만들기" });
    expect(calls[0]?.body).toMatchObject({ schedule: null });
  });

  test("다른 원천이 쓰는 폴더는 고를 수 없다", async () => {
    serveFolders(TREE);
    open();

    expect(
      await screen.findByRole("button", { name: /handbook.*nas-handbook이 씁니다/ }),
    ).toHaveProperty("disabled", true);
  });

  test("취소는 원천 목록으로 돌아가는 링크다", async () => {
    serveFolders(TREE);
    open();

    const cancel = await screen.findByRole("link", { name: "취소" });

    expect(cancel.getAttribute("href")).toBe("/sources");
  });
});

describe("요청을 보내지 않는 경우", () => {
  test("이름을 비우거나 폴더를 고르지 않으면 그 칸에 알리고 요청하지 않는다", async () => {
    serveFolders(TREE);
    const calls = serveEdits();
    open();

    await userEvent.click(await screen.findByRole("button", { name: "만들기" }));

    expect(await screen.findByText("이름을 적으세요.")).toBeTruthy();
    expect(screen.getByText("폴더를 고르세요.")).toBeTruthy();
    expect(calls).toEqual([]);
    expect(visited()).toEqual([]);
  });
});

describe("만든 뒤", () => {
  test("원천 화면으로 옮겨 가는 동안 양식은 잠겨 있어 다시 만들 수 없다", async () => {
    serveFolders(TREE);
    serveEdits();
    open();

    await name("nas-new");
    await pick("manuals");
    await userEvent.click(screen.getByRole("button", { name: "만들기" }));

    await waitFor(() => {
      expect(visited()).toEqual(["/sources/nas-new"]);
    });
    expect(screen.getByRole("button", { name: "만들기" }).getAttribute("aria-busy")).toBe("true");
  });
});

describe("고치면 앞서 알린 말이 걷힌다", () => {
  test("이름을 적으면 이름을 적으라는 말이 걷힌다", async () => {
    serveFolders(TREE);
    open();

    await userEvent.click(await screen.findByRole("button", { name: "만들기" }));
    await screen.findByText("이름을 적으세요.");
    await name("n");

    expect(screen.queryByText("이름을 적으세요.")).toBeNull();
  });
});

describe("서버가 거절하면", () => {
  test("폴더가 다른 원천과 겹치면 폴더 칸에 알리고 양식은 그대로 남는다", async () => {
    serveFolders(TREE);
    serveEdits();
    network.use(
      http.post(api("/admin/sources"), () =>
        HttpResponse.json(problem("source_folder_overlap", "겹칩니다", 409), { status: 409 }),
      ),
    );
    open();

    await name("nas-new");
    await pick("manuals");
    await userEvent.click(screen.getByRole("button", { name: "만들기" }));

    expect(
      await screen.findByText("다른 원천이 쓰는 폴더와 겹칩니다. 다른 폴더를 고르세요."),
    ).toBeTruthy();
    expect(screen.getByRole("textbox", { name: "이름" })).toHaveProperty("value", "nas-new");
    expect(screen.getByText(/고른 폴더/).textContent).toContain("manuals");
    expect(visited()).toEqual([]);
  });

  test("서버가 폴더를 읽지 못했다는 422 는 폴더 칸에 사람의 말로 선다", async () => {
    serveFolders(TREE);
    serveEdits();
    network.use(http.post(api("/admin/sources"), () => validation("unreadable", "config")));
    open();

    await name("nas-new");
    await pick("manuals");
    await userEvent.click(screen.getByRole("button", { name: "만들기" }));

    expect(
      await screen.findByText(
        "서버가 그 폴더를 읽지 못했습니다. 폴더가 서버에 붙어 있는지 확인하세요.",
      ),
    ).toBeTruthy();
  });

  test("같은 이름의 원천이 있으면 이름 칸에 알린다", async () => {
    serveFolders(TREE);
    serveEdits();
    network.use(
      http.post(api("/admin/sources"), () =>
        HttpResponse.json(problem("source_already_exists", "있습니다", 409), { status: 409 }),
      ),
    );
    open();

    await name("nas-new");
    await pick("manuals");
    await userEvent.click(screen.getByRole("button", { name: "만들기" }));

    expect(
      await screen.findByText("같은 이름의 원천이 이미 있습니다. 다른 이름을 적으세요."),
    ).toBeTruthy();
  });

  test("일정 표현식을 거절하면 직접 쓰기 칸 아래에 알린다", async () => {
    serveFolders(TREE);
    serveEdits();
    network.use(http.post(api("/admin/sources"), () => validation("invalid_schedule", "schedule")));
    open();

    await name("nas-new");
    await pick("manuals");
    await userEvent.click(screen.getByRole("radio", { name: "직접 쓰기(cron 표현식)" }));
    await userEvent.type(screen.getByRole("textbox", { name: "cron 표현식" }), "99 * * * *");
    await userEvent.click(screen.getByRole("button", { name: "만들기" }));

    expect(
      await screen.findByText(
        "일정 표현식이 맞지 않습니다. 분, 시, 일, 월, 요일 다섯 칸을 띄어 쓰세요.",
      ),
    ).toBeTruthy();
  });
});

describe("연결 확인", () => {
  test("폴더를 고르지 않았으면 먼저 고르라고 알린다", async () => {
    serveFolders(TREE);
    open();

    await userEvent.click(await screen.findByRole("button", { name: "연결 확인" }));

    expect(await screen.findByText("먼저 폴더를 고르세요.")).toBeTruthy();
  });

  test("고른 폴더를 서버가 읽으면 읽었다고 알린다", async () => {
    const folders = serveFolders(TREE);
    open();

    await pick("manuals");
    await userEvent.click(screen.getByRole("button", { name: "연결 확인" }));

    expect(await screen.findByText("폴더를 읽었습니다")).toBeTruthy();
    expect(folders.reads.at(-1)).toEqual({ path: "manuals", forSource: null });
  });

  test("다른 폴더를 고르면 앞 폴더로 읽은 결과는 걷힌다", async () => {
    serveFolders(TREE);
    open();

    await pick("manuals");
    await userEvent.click(screen.getByRole("button", { name: "연결 확인" }));
    await screen.findByText("폴더를 읽었습니다");
    await userEvent.click(screen.getByRole("button", { name: "manuals 안으로 들어가기" }));
    await pick("2026");

    expect(screen.queryByText("폴더를 읽었습니다")).toBeNull();
  });

  test("확인하는 도중에 다른 폴더를 고르면 늦게 온 앞 폴더의 결과는 버린다", async () => {
    serveFolders({
      "": aFolderList("", [aFolder("manuals"), aFolder("faq")]),
      manuals: aFolderList("manuals", []),
    });
    const gate = aGate();
    network.use(
      http.get(api("/admin/source-folders"), async ({ request }) => {
        if (new URL(request.url).searchParams.get("path") !== "manuals") {
          return undefined;
        }
        await gate.wait;
        return HttpResponse.json(aFolderList("manuals", []));
      }),
    );
    open();

    await pick("manuals");
    await userEvent.click(screen.getByRole("button", { name: "연결 확인" }));
    await pick("faq");
    gate.release();
    await settle();

    expect(screen.queryByText("폴더를 읽었습니다")).toBeNull();
    expect(screen.getByRole("button", { name: "연결 확인" })).toHaveProperty("disabled", false);
  });

  test("서버가 그 폴더를 읽지 못하면 까닭과 함께 알린다", async () => {
    serveFolders({ ...TREE, manuals: aFolderList("manuals", []) });
    open();

    await pick("manuals");
    network.use(
      http.get(api("/admin/source-folders"), () =>
        HttpResponse.json(problem("folder_not_found", "없습니다", 404), { status: 404 }),
      ),
    );
    await userEvent.click(screen.getByRole("button", { name: "연결 확인" }));

    expect(await screen.findByText("폴더를 읽을 수 없습니다")).toBeTruthy();
  });
});

describe("읽지 못할 때", () => {
  test("폴더 목록을 읽지 못하면 알리고 다시 읽을 수 있다", async () => {
    failFolders();
    open();

    expect(await screen.findByText("폴더 목록을 읽지 못했습니다")).toBeTruthy();

    serveFolders(TREE);
    await userEvent.click(screen.getByRole("button", { name: "다시 읽기" }));

    expect(await screen.findByRole("button", { name: "manuals" })).toBeTruthy();
  });

  test("그룹 목록을 읽지 못하면 기본 그룹으로 두고 그룹을 보내지 않는다", async () => {
    serveFolders(TREE);
    const calls = serveEdits();
    signedIn();
    network.use(
      http.get(api("/admin/groups"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );
    renderPage(<SourceCreatePage />);

    await name("nas-new");
    await pick("manuals");
    await userEvent.click(screen.getByRole("button", { name: "만들기" }));

    await screen.findByRole("button", { name: "만들기" });
    expect(calls[0]?.body).toMatchObject({ group: null });
  });
});
