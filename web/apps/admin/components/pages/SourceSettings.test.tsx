// 원천의 설정 탭(`/sources/<이름>/settings`, 티켓 20, 명세 "화면"). 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다. 서버가 가진 값으로
// 양식이 채워지는 것, 저장하면 바뀐 칸만 보내는 것, 서버가 거절한 까닭이 그 칸에 서는 것, 폴더 고르기가 자기 폴더를 막지 않도록
// `for_source` 와 함께 읽는 것, 연결 확인, 설정을 고칠 수 없는 원천을 본다.

import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, test } from "vitest";
import { monthDayTime } from "../../format/time";
import { aGate, serveEdits, serveFolders, settle } from "../../testing/folderServer";
import { aFolder, aFolderList } from "../../testing/folders";
import { aGroup, inKnowledgeBases } from "../../testing/groups";
import { aGroupId } from "../../testing/ids";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn } from "../../testing/session";
import { serveSources } from "../../testing/sourceServer";
import { aPushSource, aSource, at } from "../../testing/sources";
import { SourcePage } from "./SourcePage";

const TREE = {
  "": aFolderList("", [aFolder("manuals"), aFolder("faq")]),
};

function open(source = aSource(), name = source.name): void {
  signedIn();
  serveSources({ source: [source], records: [[]] });
  serveGroupList();
  renderPage(<SourcePage name={name} view="settings" />);
}

/** 지금 그룹(engineering)과 바꿔 갈 그룹들. 든 지식베이스가 확인 창과 경고의 글을 정한다. */
function serveGroupList(): void {
  const groups = [
    aGroup("engineering", { knowledge_bases: inKnowledgeBases("개발 문서", "옛 자료") }),
    aGroup("platform", { knowledge_bases: inKnowledgeBases("개발 문서", "전사 지식") }),
    aGroup("new-team"),
  ];
  network.use(http.get(api("/admin/groups"), () => HttpResponse.json({ groups })));
}

async function chooseGroup(name: string): Promise<void> {
  await ready();
  const select = screen.getByRole("combobox", { name: "그룹" });
  await screen.findByRole("option", { name });
  await userEvent.selectOptions(select, aGroupId(name));
}

async function ready() {
  return screen.findByRole("textbox", { name: /^제외 패턴/ });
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

describe("서버가 가진 값으로 채운다", () => {
  test("폴더, 그룹, 제외 패턴, 일정이 지금 설정대로 선다", async () => {
    open(aSource({ exclude_patterns: ["**/~$*", "*.tmp"], schedule: "0 6 * * 1" }));

    const patterns = await ready();

    expect(patterns).toHaveProperty("value", "**/~$*\n*.tmp");
    expect(screen.getByText("manuals", { selector: "span" })).toBeTruthy();
    expect(screen.getByRole("combobox", { name: "그룹" })).toHaveProperty(
      "value",
      aGroupId("engineering"),
    );
    expect(screen.getByRole("radio", { name: "매주" })).toHaveProperty("checked", true);
    expect(screen.getByRole("combobox", { name: "요일" })).toHaveProperty("value", "1");
    expect(screen.getByRole("combobox", { name: "매주 시각" })).toHaveProperty("value", "6");
  });

  test("틀에 없는 표현식은 직접 쓰기 칸에 그대로 선다", async () => {
    open(aSource({ schedule: "*/30 8-18 * * 1-5" }));

    await ready();

    expect(screen.getByRole("radio", { name: "직접 쓰기(cron 표현식)" })).toHaveProperty(
      "checked",
      true,
    );
    expect(screen.getByRole("textbox", { name: "cron 표현식" })).toHaveProperty(
      "value",
      "*/30 8-18 * * 1-5",
    );
  });

  test("일정이 없는 원천은 일정 없음이 골라져 있고 다음 실행은 보이지 않는다", async () => {
    open(aSource({ schedule: null, next_run_at: null }));

    await ready();

    expect(screen.getByRole("radio", { name: "일정 없음" })).toHaveProperty("checked", true);
    expect(screen.queryByText(/다음 실행은/)).toBeNull();
  });

  test("서버가 준 다음 실행 시각을 일정 아래에 보인다", async () => {
    open(aSource({ schedule: "0 2 * * *", next_run_at: at(11, 27, 2, 0) }));

    await ready();

    const line = screen.getByText(/저장한 일정의 다음 실행은/, { selector: "p" });
    expect(line.textContent).toMatch(/다음 실행은 \d{2}-\d{2} \d{2}:\d{2}입니다\.$/);
  });

  test("동기화 기록 탭으로 돌아가는 링크가 있고 지금 탭이 표시된다", async () => {
    open();

    await ready();

    const tabs = screen.getByRole("navigation", { name: "원천 보기" });
    expect(within(tabs).getByRole("link", { name: "설정" }).getAttribute("aria-current")).toBe(
      "page",
    );
    expect(within(tabs).getByRole("link", { name: "동기화 기록" }).getAttribute("href")).toBe(
      "/sources/nas-manuals",
    );
  });
});

describe("저장", () => {
  test("고치지 않았으면 저장도 되돌리기도 누를 수 없다", async () => {
    open();

    await ready();

    expect(screen.getByRole("button", { name: "저장" })).toHaveProperty("disabled", true);
    expect(screen.getByRole("button", { name: "되돌리기" })).toHaveProperty("disabled", true);
  });

  test("제외 패턴만 고치면 제외 패턴만 보낸다", async () => {
    const calls = serveEdits({ updated: () => aSource({ exclude_patterns: ["*.tmp"] }) });
    open();

    await userEvent.type(await ready(), "*.tmp");
    await userEvent.click(screen.getByRole("button", { name: "저장" }));

    expect(await screen.findByText(/저장했습니다/)).toBeTruthy();
    expect(calls).toEqual([
      {
        method: "PATCH",
        path: "/api/v1/admin/sources/nas-manuals",
        body: { exclude_patterns: ["*.tmp"] },
      },
    ]);
  });

  test("저장이 끝나면 고친 것이 없는 상태로 돌아가 저장도 되돌리기도 누를 수 없다", async () => {
    serveEdits({ updated: () => aSource({ exclude_patterns: ["*.tmp"] }) });
    open();

    await userEvent.type(await ready(), "*.tmp");
    await userEvent.click(screen.getByRole("button", { name: "저장" }));

    await screen.findByText(/저장했습니다/);
    expect(screen.getByRole("button", { name: "저장" })).toHaveProperty("disabled", true);
    expect(screen.getByRole("button", { name: "되돌리기" })).toHaveProperty("disabled", true);
  });

  test("저장하면 다음 실행은 서버가 돌려준 새 일정의 것으로 바뀐다", async () => {
    serveEdits({
      updated: () => aSource({ schedule: "0 7 * * *", next_run_at: at(11, 27, 7, 0) }),
    });
    open(aSource({ schedule: "0 2 * * *", next_run_at: at(11, 27, 2, 0) }));

    await ready();
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "매일 시각" }), "7");
    await userEvent.click(screen.getByRole("button", { name: "저장" }));
    await screen.findByText(/저장했습니다/);

    const line = screen.getByText(/저장한 일정의 다음 실행은/, { selector: "p" });
    expect(line.textContent).toContain(monthDayTime(at(11, 27, 7, 0)));
  });

  test("저장한 뒤 또 고치면 앞서 저장한 값에서 바뀐 칸만 보낸다", async () => {
    const calls = serveEdits({ updated: () => aSource({ exclude_patterns: ["*.tmp"] }) });
    open();

    const patterns = await ready();
    await userEvent.type(patterns, "*.tmp");
    await userEvent.click(screen.getByRole("button", { name: "저장" }));
    await screen.findByText(/저장했습니다/);
    await userEvent.click(screen.getByRole("radio", { name: "일정 없음" }));
    await userEvent.click(screen.getByRole("button", { name: "저장" }));

    await screen.findByText(/저장했습니다/);
    expect(calls.map((call) => call.body)).toEqual([
      { exclude_patterns: ["*.tmp"] },
      { schedule: null },
    ]);
  });

  test("일정을 고르면 표현식만 보내고 일정 없음은 null 로 보낸다", async () => {
    const calls = serveEdits();
    open();

    await ready();
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "매일 시각" }), "7");
    await userEvent.click(screen.getByRole("button", { name: "저장" }));
    await screen.findByText(/저장했습니다/);
    await userEvent.click(screen.getByRole("radio", { name: "일정 없음" }));
    await userEvent.click(screen.getByRole("button", { name: "저장" }));

    await screen.findByText(/저장했습니다/);
    expect(calls.map((call) => call.body)).toEqual([{ schedule: "0 7 * * *" }, { schedule: null }]);
  });

  test("폴더를 바꾸면 설정의 다른 칸을 지키고 폴더만 바꿔 보낸다", async () => {
    serveFolders(TREE);
    const calls = serveEdits({ updated: () => aSource({ config: { folder: "faq" } }) });
    open(aSource({ config: { folder: "manuals", extra: 1 } }));

    await ready();
    await userEvent.click(screen.getByRole("button", { name: "폴더 고르기" }));
    await userEvent.click(await screen.findByRole("button", { name: "faq" }));
    await userEvent.click(screen.getByRole("button", { name: "저장" }));

    await screen.findByText(/저장했습니다/);
    expect(calls[0]?.body).toEqual({ config: { folder: "faq", extra: 1 } });
  });

  test("되돌리기는 서버가 가진 값으로 칸을 되돌린다", async () => {
    open(aSource({ exclude_patterns: ["*.tmp"] }));

    const patterns = await ready();
    await userEvent.type(patterns, "\n*.bak");
    await userEvent.click(screen.getByRole("button", { name: "되돌리기" }));

    expect(patterns).toHaveProperty("value", "*.tmp");
    expect(screen.getByRole("button", { name: "저장" })).toHaveProperty("disabled", true);
  });
});

describe("서버가 거절하면", () => {
  test("폴더가 다른 원천과 겹치면 폴더 칸에 알리고 고친 값은 남는다", async () => {
    serveEdits();
    network.use(
      http.patch(api("/admin/sources/:name"), () =>
        HttpResponse.json(problem("source_folder_overlap", "겹칩니다", 409), { status: 409 }),
      ),
    );
    serveFolders(TREE);
    open();

    await ready();
    await userEvent.click(screen.getByRole("button", { name: "폴더 고르기" }));
    await userEvent.click(await screen.findByRole("button", { name: "faq" }));
    await userEvent.click(screen.getByRole("button", { name: "저장" }));

    expect(
      await screen.findByText("다른 원천이 쓰는 폴더와 겹칩니다. 다른 폴더를 고르세요."),
    ).toBeTruthy();
    expect(screen.getByText(/고른 폴더/).textContent).toContain("faq");
    expect(screen.getByRole("button", { name: "저장" })).toHaveProperty("disabled", false);
  });

  test("일정을 거절하면 직접 쓰기 칸 아래에 알린다", async () => {
    serveEdits();
    network.use(
      http.patch(api("/admin/sources/:name"), () => validation("invalid_schedule", "schedule")),
    );
    open();

    await ready();
    await userEvent.click(screen.getByRole("radio", { name: "직접 쓰기(cron 표현식)" }));
    await userEvent.type(screen.getByRole("textbox", { name: "cron 표현식" }), "99 * * * *");
    await userEvent.click(screen.getByRole("button", { name: "저장" }));

    expect(
      await screen.findByText(
        "일정 표현식이 맞지 않습니다. 분, 시, 일, 월, 요일 다섯 칸을 띄어 쓰세요.",
      ),
    ).toBeTruthy();
  });

  test("칸을 고치면 앞서 알린 말이 걷힌다", async () => {
    serveEdits();
    network.use(
      http.patch(api("/admin/sources/:name"), () =>
        HttpResponse.json(problem("source_folder_overlap", "겹칩니다", 409), { status: 409 }),
      ),
    );
    serveFolders(TREE);
    open();

    await ready();
    await userEvent.click(screen.getByRole("button", { name: "폴더 고르기" }));
    await userEvent.click(await screen.findByRole("button", { name: "faq" }));
    await userEvent.click(screen.getByRole("button", { name: "저장" }));
    const message = "다른 원천이 쓰는 폴더와 겹칩니다. 다른 폴더를 고르세요.";
    await screen.findByText(message);
    await userEvent.type(screen.getByRole("textbox", { name: /^제외 패턴/ }), "*.tmp");

    expect(screen.queryByText(message)).toBeNull();
  });

  test("지운 원천이라는 409 는 양식 위의 알림으로 남는다", async () => {
    serveEdits();
    network.use(
      http.patch(api("/admin/sources/:name"), () =>
        HttpResponse.json(problem("source_deleted", "지웠습니다", 409), { status: 409 }),
      ),
    );
    open();

    await userEvent.type(await ready(), "*.tmp");
    await userEvent.click(screen.getByRole("button", { name: "저장" }));

    expect(await screen.findByText("설정을 저장하지 못했습니다")).toBeTruthy();
    expect(screen.getByText("지운 원천입니다.")).toBeTruthy();
  });
});

describe("폴더 고르기", () => {
  test("자기 폴더가 막히지 않도록 이 원천의 이름과 함께 읽는다", async () => {
    const folders = serveFolders(TREE);
    open();

    await ready();
    await userEvent.click(screen.getByRole("button", { name: "폴더 고르기" }));
    await screen.findByRole("button", { name: "faq" });

    expect(folders.reads).toEqual([{ path: "", forSource: "nas-manuals" }]);
  });

  test("누르기 전에는 폴더 목록을 읽지 않는다", async () => {
    const folders = serveFolders(TREE);
    open();

    await ready();

    expect(folders.reads).toEqual([]);
  });
});

describe("연결 확인", () => {
  test("읽을 수 있으면 읽었다고 알린다", async () => {
    const calls = serveEdits({ check: { ok: true, code: null } });
    open();

    await ready();
    await userEvent.click(screen.getByRole("button", { name: "연결 확인" }));

    expect(await screen.findByText("폴더를 읽었습니다")).toBeTruthy();
    expect(calls).toEqual([
      { method: "POST", path: "/api/v1/admin/sources/nas-manuals/check", body: null },
    ]);
  });

  test("설정을 저장하면 저장 전 설정으로 읽은 결과는 걷힌다", async () => {
    serveEdits({
      check: { ok: true, code: null },
      updated: () => aSource({ exclude_patterns: ["*.tmp"] }),
    });
    open();

    await userEvent.type(await ready(), "*.tmp");
    await userEvent.click(screen.getByRole("button", { name: "연결 확인" }));
    await screen.findByText("폴더를 읽었습니다");
    await userEvent.click(screen.getByRole("button", { name: "저장" }));

    await screen.findByText(/저장했습니다/);
    expect(screen.queryByText("폴더를 읽었습니다")).toBeNull();
  });

  test("확인하는 도중에 저장하면 늦게 온 저장 전 설정의 결과는 버린다", async () => {
    serveEdits({ updated: () => aSource({ exclude_patterns: ["*.tmp"] }) });
    const gate = aGate();
    network.use(
      http.post(api("/admin/sources/:name/check"), async () => {
        await gate.wait;
        return HttpResponse.json({ ok: true, code: null });
      }),
    );
    open();

    await userEvent.type(await ready(), "*.tmp");
    await userEvent.click(screen.getByRole("button", { name: "연결 확인" }));
    await userEvent.click(screen.getByRole("button", { name: "저장" }));
    await screen.findByText(/저장했습니다/);
    gate.release();
    await settle();

    expect(screen.queryByText("폴더를 읽었습니다")).toBeNull();
    expect(screen.getByRole("button", { name: "연결 확인" })).toHaveProperty("disabled", false);
  });

  test("읽지 못하면 서버가 준 코드를 사람의 말로 알린다", async () => {
    serveEdits({ check: { ok: false, code: "source_unreadable" } });
    open();

    await ready();
    await userEvent.click(screen.getByRole("button", { name: "연결 확인" }));

    expect(await screen.findByText("폴더를 읽을 수 없습니다")).toBeTruthy();
    expect(screen.getByText(/원천의 폴더를 읽을 수 없습니다/)).toBeTruthy();
  });
});

describe("설정을 고칠 수 없는 원천", () => {
  test("밀어 넣는 원천은 탭이 없고 까닭을 알린다", async () => {
    open(aPushSource("groupware-push"));

    expect(
      await screen.findByText(
        "이 원천은 설정을 고칠 수 없습니다. 밀어 넣는 원천이거나 지운 원천입니다.",
      ),
    ).toBeTruthy();
    expect(screen.queryByRole("navigation", { name: "원천 보기" })).toBeNull();
    expect(screen.queryByRole("button", { name: "저장" })).toBeNull();
  });

  test("지운 원천도 설정 양식이 서지 않는다", async () => {
    open(aSource({ deleted_at: "2026-11-26T08:00:00Z" }));

    expect(await screen.findByText(/설정을 고칠 수 없습니다/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "저장" })).toBeNull();
  });
});

describe("그룹 바꾸기", () => {
  test("그룹을 바꾸면 저장할 때 옮길 문서 수를 칸 아래에 알린다", async () => {
    open();

    await chooseGroup("platform");

    expect(
      screen.getByText(/^저장하면 이 원천의 문서 1,104건을 platform 그룹으로 옮깁니다\./),
    ).toBeTruthy();
    expect(screen.queryByText(/검색되지 않습니다/u)).toBeNull();
    expect(screen.getByRole("button", { name: "저장" })).toHaveProperty("disabled", false);
  });

  test("어느 지식베이스에도 들지 않은 그룹을 고르면 검색되지 않는다고 경고한다", async () => {
    open();

    await chooseGroup("new-team");

    expect(
      screen.getByText(
        "new-team 그룹은 어느 지식베이스에도 들어 있지 않아 이 원천의 문서가 검색되지 않습니다.",
      ),
    ).toBeTruthy();
  });

  test("저장하면 확인 창이 옮길 문서 수와 지식베이스마다의 일을 알리고 취소하면 보내지 않는다", async () => {
    const calls = serveEdits();
    open();

    await chooseGroup("platform");
    await userEvent.click(screen.getByRole("button", { name: "저장" }));

    const dialog = screen.getByRole("dialog", { name: "nas-manuals의 그룹을 바꿉니다" });
    const lines = within(dialog)
      .getAllByRole("listitem")
      .map((item) => item.textContent);
    expect(lines).toEqual([
      "문서 1,104건이 engineering에서 platform 그룹으로 옮겨집니다.",
      [
        "개발 문서 지식베이스에는 두 그룹이 모두 들어 있어 이 문서들이 그대로 검색됩니다.",
        "옛 자료 지식베이스에서는 이 문서들의 조각이 빠집니다.",
        "전사 지식 지식베이스에는 이 문서들의 조각을 새로 만듭니다.",
      ].join(" "),
      "옮기는 동안 이 문서들이 수집 중으로 보이고, 전사 지식에서는 새 조각이 다 생길 때까지 일부가 검색에 나오지 않습니다.",
    ]);

    await userEvent.click(within(dialog).getByRole("button", { name: "취소" }));

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(calls).toEqual([]);
  });

  test("확인 창에서 그룹 바꾸기를 누르면 바뀐 칸만 보낸다", async () => {
    const calls = serveEdits({
      updated: () => aSource({ group_id: aGroupId("platform"), group: "platform" }),
    });
    open();

    await chooseGroup("platform");
    await userEvent.click(screen.getByRole("button", { name: "저장" }));
    await userEvent.click(screen.getByRole("button", { name: "그룹 바꾸기" }));

    expect(await screen.findByText(/저장했습니다/)).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(calls).toEqual([
      {
        method: "PATCH",
        path: "/api/v1/admin/sources/nas-manuals",
        body: { group: aGroupId("platform") },
      },
    ]);
  });

  test("고른 그룹이 그사이 삭제되면 그룹 칸에 까닭을 보인다", async () => {
    serveEdits();
    network.use(
      http.patch(api("/admin/sources/:name"), () =>
        HttpResponse.json(problem("group_not_found", "그룹이 없습니다", 404), { status: 404 }),
      ),
    );
    open();

    await chooseGroup("platform");
    await userEvent.click(screen.getByRole("button", { name: "저장" }));
    await userEvent.click(screen.getByRole("button", { name: "그룹 바꾸기" }));

    expect(await screen.findByText("그 그룹이 없습니다. 목록에서 다시 고르세요.")).toBeTruthy();
  });

  test("그룹을 바꾸지 않은 저장은 확인 창 없이 보낸다", async () => {
    const calls = serveEdits({ updated: () => aSource({ exclude_patterns: ["*.tmp"] }) });
    open();

    await userEvent.type(await ready(), "*.tmp");
    await userEvent.click(screen.getByRole("button", { name: "저장" }));

    expect(await screen.findByText(/저장했습니다/)).toBeTruthy();
    expect(calls).toHaveLength(1);
  });
});
