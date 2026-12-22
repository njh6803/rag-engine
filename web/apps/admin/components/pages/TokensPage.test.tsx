// 토큰 화면(`/tokens`, admin 명세 "토큰", 티켓 12). 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다. 목록(회수한 토큰은 없고 만료된
// 토큰은 표지와 함께 있다), 화면의 상태(읽는 중, 빈 목록, 읽지 못함), 발급(값은 한 번만 보이고 브라우저 저장소에 두지 않는다),
// 회수 확인을 본다.

import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn } from "../../testing/session";
import { serveTokens } from "../../testing/tokenServer";
import { aKnowledgeBaseId } from "../../testing/ids";
import { aDeletedScope, aScope, aToken, anIssued, RAW_TOKEN } from "../../testing/tokens";
import { TokensPage } from "./TokensPage";

// 만료됨 판정과 지난 시각 검사가 시계를 쓰므로 날짜를 고정한다. 타이머는 진짜다.
beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date(2026, 11, 2, 12, 0, 0));
});
afterEach(() => {
  vi.useRealTimers();
});

const CREATED = new Date(2026, 10, 6, 13, 20).toISOString();

const SCENE = [
  aToken({ name: "claude-desktop-team", created_at: CREATED }),
  aToken({
    name: "groupware-push",
    role: "admin",
    expires_at: new Date(2027, 4, 31, 0, 0).toISOString(),
    created_at: new Date(2026, 10, 4, 16, 5).toISOString(),
  }),
  aToken({
    name: "support-bot",
    knowledge_bases: [aScope("default")],
    expires_at: new Date(2026, 0, 1, 0, 0).toISOString(),
    created_at: new Date(2026, 10, 12, 9, 30).toISOString(),
  }),
  aToken({ name: "old-script", revoked_at: new Date(2026, 10, 20, 9, 0).toISOString() }),
];

function rowOf(name: string): HTMLElement {
  const table = screen.getByRole("table", { name: "토큰" });
  const row = within(table).getByText(name).closest("tr");
  if (row === null) {
    throw new Error(`${name} 의 줄이 없다`);
  }
  return row;
}

describe("토큰 목록", () => {
  test("표의 머리 칸 여섯과 회수하지 않은 토큰마다 한 줄이 선다", async () => {
    signedIn();
    serveTokens({ tokens: SCENE });

    renderPage(<TokensPage />);

    const table = await screen.findByRole("table", { name: "토큰" });
    const heads = within(table)
      .getAllByRole("columnheader")
      .map((head) => head.textContent);
    expect(heads).toEqual(["이름", "역할", "지식베이스", "만료", "만든 시각", "동작"]);
    expect(within(table).getAllByRole("row")).toHaveLength(1 + 3);
  });

  test("회수한 토큰은 목록에 없다", async () => {
    signedIn();
    serveTokens({ tokens: SCENE });

    renderPage(<TokensPage />);
    await screen.findByRole("table", { name: "토큰" });

    expect(screen.queryByText("old-script")).toBeNull();
  });

  test("제목 옆에 회수하지 않은 토큰의 수가 선다", async () => {
    signedIn();
    serveTokens({ tokens: SCENE });

    renderPage(<TokensPage />);
    await screen.findByRole("table", { name: "토큰" });

    expect(screen.getByRole("heading", { level: 1, name: "토큰" })).toBeTruthy();
    expect(screen.getByText("3")).toBeTruthy();
  });

  test("토큰마다 역할, 지식베이스, 만료, 만든 시각을 보인다", async () => {
    signedIn();
    serveTokens({ tokens: SCENE });

    renderPage(<TokensPage />);
    await screen.findByRole("table", { name: "토큰" });

    const desktop = within(rowOf("claude-desktop-team"));
    expect(desktop.getByText("reader")).toBeTruthy();
    expect(desktop.getByText("전부")).toBeTruthy();
    expect(desktop.getByText("없음")).toBeTruthy();
    expect(desktop.getByText("2026-11-06 13:20")).toBeTruthy();
    const push = within(rowOf("groupware-push"));
    expect(push.getByText("admin")).toBeTruthy();
    expect(push.getByText("2027-05-31 00:00")).toBeTruthy();
    expect(within(rowOf("support-bot")).getByText("default")).toBeTruthy();
  });

  test("삭제된 지식베이스는 UUID 앞부분과 함께 삭제됨으로 보이고, 그것만 가리키면 안내가 선다", async () => {
    signedIn();
    serveTokens({
      tokens: [
        aToken({
          name: "old-sales-bot",
          knowledge_bases: [aDeletedScope("0193c4a3-5b24-7000-8000-000000000001")],
        }),
        aToken({
          name: "dev-assistant",
          knowledge_bases: [aScope("dev"), aDeletedScope("0193c4a3-5b24-7000-8000-000000000002")],
        }),
      ],
    });

    renderPage(<TokensPage />);
    await screen.findByRole("table", { name: "토큰" });

    const only = within(rowOf("old-sales-bot"));
    expect(only.getByText("삭제된 지식베이스")).toBeTruthy();
    expect(only.getByText("0193c4a3-5b24…")).toBeTruthy();
    const mixed = within(rowOf("dev-assistant"));
    expect(mixed.getByText("dev,")).toBeTruthy();
    expect(mixed.getByText("삭제된 지식베이스 1개")).toBeTruthy();
    expect(
      screen.getByText(
        "삭제된 지식베이스만 가리키는 토큰은 아무것도 찾지 못합니다. 회수하고 새로 발급하세요.",
      ),
    ).toBeTruthy();
  });

  test("삭제된 지식베이스만 가리키게 된 토큰은 전부로 보이지 않는다", async () => {
    signedIn();
    serveTokens({
      tokens: [
        aToken({
          name: "one-gone",
          knowledge_bases: [aDeletedScope("0193c4a3-5b24-7000-8000-000000000001")],
        }),
        aToken({
          name: "two-gone",
          knowledge_bases: [
            aDeletedScope("0193c4a3-5b24-7000-8000-000000000002"),
            aDeletedScope("0193c4a3-5b24-7000-8000-000000000003"),
          ],
        }),
      ],
    });

    renderPage(<TokensPage />);
    await screen.findByRole("table", { name: "토큰" });

    for (const name of ["one-gone", "two-gone"]) {
      expect(within(rowOf(name)).queryByText("전부")).toBeNull();
    }
    expect(within(rowOf("one-gone")).getByText("삭제된 지식베이스")).toBeTruthy();
    expect(within(rowOf("two-gone")).getByText("삭제된 지식베이스 2개")).toBeTruthy();
  });

  test("만료된 토큰은 목록에 남고 만료됨 표지가 붙는다", async () => {
    signedIn();
    serveTokens({ tokens: SCENE });

    renderPage(<TokensPage />);
    await screen.findByRole("table", { name: "토큰" });

    expect(within(rowOf("support-bot")).getByText("만료됨")).toBeTruthy();
    expect(within(rowOf("groupware-push")).queryByText("만료됨")).toBeNull();
    expect(within(rowOf("claude-desktop-team")).queryByText("만료됨")).toBeNull();
  });

  test("새로 고침을 누르면 목록을 다시 읽는다", async () => {
    signedIn();
    const server = serveTokens({ tokens: SCENE });
    const user = userEvent.setup();
    renderPage(<TokensPage />);
    await screen.findByRole("table", { name: "토큰" });
    const before = server.reads();

    await user.click(screen.getByRole("button", { name: "새로 고침" }));

    await waitFor(() => {
      expect(server.reads()).toBeGreaterThan(before);
    });
  });
});

describe("읽는 동안과 읽은 뒤의 갈래", () => {
  test("읽는 동안에는 읽는 중을 보이고 표는 없다", async () => {
    signedIn();
    let release: () => void = () => undefined;
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    network.use(
      http.get(api("/admin/tokens"), async () => {
        await held;
        return HttpResponse.json({ tokens: SCENE });
      }),
    );

    renderPage(<TokensPage />);

    expect(await screen.findByRole("progressbar", { name: "토큰을 읽는 중" })).toBeTruthy();
    expect(screen.queryByRole("table", { name: "토큰" })).toBeNull();
    release();
    expect(await screen.findByRole("table", { name: "토큰" })).toBeTruthy();
  });

  test("토큰이 하나도 없으면 빈 목록의 말을 보인다", async () => {
    signedIn();
    serveTokens({ tokens: [] });

    renderPage(<TokensPage />);

    expect(await screen.findByText("발급한 토큰이 없습니다.")).toBeTruthy();
    expect(screen.queryByRole("table", { name: "토큰" })).toBeNull();
  });

  test("회수한 토큰뿐이면 빈 목록의 말을 보인다", async () => {
    signedIn();
    serveTokens({ tokens: [SCENE[3] ?? aToken()] });

    renderPage(<TokensPage />);

    expect(await screen.findByText("발급한 토큰이 없습니다.")).toBeTruthy();
  });

  test("한 번도 읽지 못한 채 실패하면 까닭을 알리고 표는 없다", async () => {
    signedIn();
    network.use(
      http.get(api("/admin/tokens"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );

    renderPage(<TokensPage />);

    const alert = await screen.findByRole("status");
    expect(alert.textContent).toContain("값을 새로 읽지 못했습니다");
    expect(alert.textContent).toContain("서버에 문제가 생겼습니다.");
    expect(screen.queryByRole("table", { name: "토큰" })).toBeNull();
    expect(screen.queryByRole("progressbar")).toBeNull();
  });

  test("읽은 뒤에 다시 읽기가 실패하면 마지막 값을 둔 채 알린다", async () => {
    signedIn();
    serveTokens({ tokens: SCENE });
    const user = userEvent.setup();
    renderPage(<TokensPage />);
    await screen.findByRole("table", { name: "토큰" });

    network.use(
      http.get(api("/admin/tokens"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );
    await user.click(screen.getByRole("button", { name: "새로 고침" }));

    const alert = await screen.findByRole("status");
    expect(alert.textContent).toContain("값을 새로 읽지 못했습니다");
    expect(screen.getByRole("table", { name: "토큰" })).toBeTruthy();
    expect(screen.getByText("claude-desktop-team")).toBeTruthy();
  });
});

describe("토큰 발급", () => {
  async function openIssue() {
    const user = userEvent.setup();
    await screen.findByRole("table", { name: "토큰" });
    await user.click(screen.getByRole("button", { name: "토큰 발급" }));
    const dialog = await screen.findByRole("dialog", { name: "토큰 발급" });
    return { user, dialog: within(dialog) };
  }

  test("창에는 이름, 역할 둘(reader 가 처음 골라져 있다), 지식베이스, 만료 시각이 있다", async () => {
    signedIn();
    serveTokens({ tokens: SCENE });
    renderPage(<TokensPage />);

    const { dialog } = await openIssue();

    expect(dialog.getByRole("textbox", { name: "이름" })).toBeTruthy();
    const reader = dialog.getByRole("radio", { name: /reader/ });
    expect(reader).toHaveProperty("checked", true);
    expect(dialog.getByRole("radio", { name: /admin/ })).toHaveProperty("checked", false);
    expect(dialog.getByRole("button", { name: /지식베이스 고르기/ })).toBeTruthy();
    expect(dialog.getByRole("textbox", { name: /만료 시각/ })).toBeTruthy();
  });

  test("이름만 적고 발급하면 reader 에 범위와 만료 없이 요청을 보낸다", async () => {
    signedIn();
    const server = serveTokens({ tokens: SCENE });
    renderPage(<TokensPage />);
    const { user, dialog } = await openIssue();

    await user.type(dialog.getByRole("textbox", { name: "이름" }), "ops-script");
    await user.click(dialog.getByRole("button", { name: "발급" }));

    await waitFor(() => {
      expect(server.calls).toEqual([
        {
          method: "POST",
          path: "/api/v1/admin/tokens",
          body: { name: "ops-script", role: "reader", knowledge_bases: [], expires_at: null },
        },
      ]);
    });
  });

  test("이름 칸에서 Enter 를 눌러도 발급한다", async () => {
    signedIn();
    const server = serveTokens({ tokens: SCENE });
    renderPage(<TokensPage />);
    const { user, dialog } = await openIssue();

    await user.type(dialog.getByRole("textbox", { name: "이름" }), "ops-script{Enter}");

    await waitFor(() => {
      expect(server.calls).toHaveLength(1);
    });
  });

  test("지식베이스를 여럿 고르고 만료 시각을 적으면 이름이 아니라 UUID 로 보낸다", async () => {
    signedIn();
    const server = serveTokens({ tokens: SCENE, knowledgeBases: ["default", "wiki", "legal"] });
    renderPage(<TokensPage />);
    const { user, dialog } = await openIssue();

    await user.type(dialog.getByRole("textbox", { name: "이름" }), "support-bot-2");
    await user.click(dialog.getByRole("button", { name: /지식베이스 고르기/ }));
    await user.click(await dialog.findByRole("checkbox", { name: "wiki" }));
    await user.click(dialog.getByRole("checkbox", { name: "legal" }));
    await user.type(dialog.getByRole("textbox", { name: /만료 시각/ }), "2027-05-31 09:30");
    await user.click(dialog.getByRole("button", { name: "발급" }));

    await waitFor(() => {
      expect(server.calls).toEqual([
        {
          method: "POST",
          path: "/api/v1/admin/tokens",
          body: {
            name: "support-bot-2",
            role: "reader",
            knowledge_bases: [aKnowledgeBaseId("wiki"), aKnowledgeBaseId("legal")],
            expires_at: new Date(2027, 4, 31, 9, 30).toISOString(),
          },
        },
      ]);
    });
  });

  test("admin 을 고르면 지식베이스 칸이 꺼지고 범위 없이 보낸다", async () => {
    signedIn();
    const server = serveTokens({ tokens: SCENE, knowledgeBases: ["default"] });
    renderPage(<TokensPage />);
    const { user, dialog } = await openIssue();
    await user.click(dialog.getByRole("button", { name: /지식베이스 고르기/ }));
    await user.click(await dialog.findByRole("checkbox", { name: "default" }));

    await user.click(dialog.getByRole("radio", { name: /admin/ }));

    const trigger = dialog.getByRole("button", { name: /지식베이스 고르기/ });
    expect(trigger).toHaveProperty("disabled", true);
    await user.type(dialog.getByRole("textbox", { name: "이름" }), "ops-script");
    await user.click(dialog.getByRole("button", { name: "발급" }));
    await waitFor(() => {
      expect(server.calls).toHaveLength(1);
    });
    expect(server.calls[0]?.body).toMatchObject({ role: "admin", knowledge_bases: [] });
  });

  test("이름을 비우면 요청을 보내지 않고 이름 칸에 알린다", async () => {
    signedIn();
    const server = serveTokens({ tokens: SCENE });
    renderPage(<TokensPage />);
    const { user, dialog } = await openIssue();

    await user.click(dialog.getByRole("button", { name: "발급" }));

    expect(dialog.getByText("이름을 적으세요.")).toBeTruthy();
    expect(server.calls).toEqual([]);
  });

  test("만료 시각의 꼴이 틀리거나 지난 시각이면 요청을 보내지 않고 그 칸에 알린다", async () => {
    signedIn();
    const server = serveTokens({ tokens: SCENE });
    renderPage(<TokensPage />);
    const { user, dialog } = await openIssue();
    await user.type(dialog.getByRole("textbox", { name: "이름" }), "ops-script");
    const expiry = dialog.getByRole("textbox", { name: /만료 시각/ });

    await user.type(expiry, "내일");
    await user.click(dialog.getByRole("button", { name: "발급" }));
    expect(dialog.getByText("만료 시각을 2027-05-31 00:00 꼴로 적으세요.")).toBeTruthy();

    await user.clear(expiry);
    await user.type(expiry, "2026-12-01 00:00");
    await user.click(dialog.getByRole("button", { name: "발급" }));
    expect(dialog.getByText("이미 지난 시각입니다. 앞날의 시각을 적으세요.")).toBeTruthy();
    expect(server.calls).toEqual([]);
  });

  test("서버가 거절하면 그 칸에 사람의 말로 알리고 창은 그대로다", async () => {
    signedIn();
    serveTokens({ tokens: SCENE });
    network.use(
      http.post(api("/admin/tokens"), () =>
        HttpResponse.json(
          {
            ...problem("validation_error", "검증 실패", 422),
            errors: [{ loc: ["body", "name"], type: "string_too_long", msg: "english" }],
          },
          { status: 422 },
        ),
      ),
    );
    renderPage(<TokensPage />);
    const { user, dialog } = await openIssue();

    await user.type(dialog.getByRole("textbox", { name: "이름" }), "ops-script");
    await user.click(dialog.getByRole("button", { name: "발급" }));

    expect(await dialog.findByText("이름은 1자 이상 200자 이하로 적으세요.")).toBeTruthy();
    expect(screen.queryByText(RAW_TOKEN)).toBeNull();
  });

  test("요청이 가는 동안 제출이 다시 와도 두 번째 요청을 보내지 않는다", async () => {
    signedIn();
    serveTokens({ tokens: SCENE });
    let posts = 0;
    network.use(
      http.post(api("/admin/tokens"), async () => {
        posts += 1;
        await new Promise((resolve) => setTimeout(resolve, 200));
        return HttpResponse.json(anIssued(), { status: 201 });
      }),
    );
    renderPage(<TokensPage />);
    const { user, dialog } = await openIssue();

    await user.type(dialog.getByRole("textbox", { name: "이름" }), "ops-script");
    const form = screen.getByRole("dialog").querySelector("form");
    if (form === null) {
      throw new Error("발급 창에 폼이 없다");
    }
    // 단추와 칸은 요청 중에 막히지만, 제출 이벤트 자체(예: 다른 경로의 Enter)가 겹쳐 와도 요청은 하나다.
    fireEvent.submit(form);
    fireEvent.submit(form);

    await screen.findByText("이 값은 지금 한 번만 보입니다");
    expect(posts).toBe(1);
  });

  test("지식베이스 이름을 읽지 못하면 전부를 가리키는 토큰이 나온다고 미리 알린다", async () => {
    signedIn();
    serveTokens({ tokens: SCENE });
    network.use(
      http.get(api("/admin/knowledge-bases"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );
    renderPage(<TokensPage />);
    const { dialog } = await openIssue();

    expect(
      await dialog.findByText(/읽지 못했습니다\. 그동안 발급하면 모든 지식베이스를 검색하는 토큰/),
    ).toBeTruthy();
  });

  test("서버가 모르는 키를 거절하면 가리킬 칸이 없다고 창 안에서 알린다", async () => {
    signedIn();
    serveTokens({ tokens: SCENE });
    network.use(
      http.post(api("/admin/tokens"), () =>
        HttpResponse.json(
          {
            ...problem("validation_error", "검증 실패", 422),
            errors: [{ loc: ["body", "knowledge_base"], type: "extra_forbidden", msg: "english" }],
          },
          { status: 422 },
        ),
      ),
    );
    renderPage(<TokensPage />);
    const { user, dialog } = await openIssue();

    await user.type(dialog.getByRole("textbox", { name: "이름" }), "ops-script");
    await user.click(dialog.getByRole("button", { name: "발급" }));

    const alert = await dialog.findByRole("alert");
    expect(alert.textContent).toContain("입력한 값이 맞지 않습니다. 고쳐서 다시 하세요.");
    expect(alert.textContent).not.toContain("표시된 칸");
  });

  test("칸을 가리지 못한 실패는 창 안의 알림으로 보인다", async () => {
    signedIn();
    serveTokens({ tokens: SCENE });
    network.use(
      http.post(api("/admin/tokens"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );
    renderPage(<TokensPage />);
    const { user, dialog } = await openIssue();

    await user.type(dialog.getByRole("textbox", { name: "이름" }), "ops-script");
    await user.click(dialog.getByRole("button", { name: "발급" }));

    const alert = await dialog.findByRole("alert");
    expect(alert.textContent).toContain("토큰을 발급하지 못했습니다");
    expect(alert.textContent).toContain("서버에 문제가 생겼습니다.");
  });

  test("취소하면 요청 없이 창이 닫힌다", async () => {
    signedIn();
    const server = serveTokens({ tokens: SCENE });
    renderPage(<TokensPage />);
    const { user, dialog } = await openIssue();

    await user.click(dialog.getByRole("button", { name: "취소" }));

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(server.calls).toEqual([]);
  });
});

describe("발급한 토큰의 값", () => {
  async function issue(user: ReturnType<typeof userEvent.setup>, name = "ops-script") {
    await screen.findByRole("table", { name: "토큰" });
    await user.click(screen.getByRole("button", { name: "토큰 발급" }));
    const form = within(await screen.findByRole("dialog", { name: "토큰 발급" }));
    await user.type(form.getByRole("textbox", { name: "이름" }), name);
    await user.click(form.getByRole("button", { name: "발급" }));
    return within(await screen.findByRole("dialog", { name: `${name} 토큰을 발급했습니다` }));
  }

  test("발급하면 값이 창에 한 번 보이고 한 번만 보인다는 경고가 붙는다", async () => {
    signedIn();
    serveTokens({ tokens: SCENE });
    const user = userEvent.setup();
    renderPage(<TokensPage />);

    const dialog = await issue(user);

    expect(dialog.getByText(RAW_TOKEN)).toBeTruthy();
    expect(dialog.getByText("이 값은 지금 한 번만 보입니다")).toBeTruthy();
    expect(dialog.getByText("reader", { exact: false })).toBeTruthy();
    // 발급 창은 값 창으로 바뀌었다.
    expect(screen.queryByRole("dialog", { name: "토큰 발급" })).toBeNull();
  });

  test("복사를 누르면 값을 클립보드에 쓴다", async () => {
    signedIn();
    serveTokens({ tokens: SCENE });
    const user = userEvent.setup();
    renderPage(<TokensPage />);
    const dialog = await issue(user);

    await user.click(dialog.getByRole("button", { name: "복사" }));

    expect(await navigator.clipboard.readText()).toBe(RAW_TOKEN);
    expect(await dialog.findByText("복사했습니다.")).toBeTruthy();
  });

  test("클립보드에 쓰지 못하면 직접 복사하라고 알린다", async () => {
    signedIn();
    serveTokens({ tokens: SCENE });
    const user = userEvent.setup();
    renderPage(<TokensPage />);
    const dialog = await issue(user);
    vi.spyOn(navigator.clipboard, "writeText").mockRejectedValue(new Error("denied"));

    await user.click(dialog.getByRole("button", { name: "복사" }));

    expect(
      await dialog.findByText("복사하지 못했습니다. 값을 눌러 전부 고른 뒤 직접 복사하세요."),
    ).toBeTruthy();
  });

  test("닫으면 값이 화면에서 사라지고 목록에는 새 토큰이 있다", async () => {
    signedIn();
    serveTokens({ tokens: SCENE });
    const user = userEvent.setup();
    renderPage(<TokensPage />);
    const dialog = await issue(user);

    await user.click(dialog.getByRole("button", { name: "닫기" }));

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.queryByText(RAW_TOKEN)).toBeNull();
    expect(
      await within(await screen.findByRole("table", { name: "토큰" })).findByText("ops-script"),
    ).toBeTruthy();
  });

  test("Esc 로도 닫고, 닫으면 같은 값을 다시 볼 길이 없다", async () => {
    signedIn();
    serveTokens({ tokens: SCENE });
    const user = userEvent.setup();
    renderPage(<TokensPage />);
    await issue(user);

    // jsdom 은 Esc 를 눌러도 `<dialog>` 의 `cancel` 을 내지 않는다. 브라우저가 Esc 에 내는 그 이벤트를 직접 보낸다.
    fireEvent(screen.getByRole("dialog"), new Event("cancel", { cancelable: true }));

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.body.textContent).not.toContain(RAW_TOKEN);
  });

  test("값을 브라우저 저장소에 두지 않는다", async () => {
    signedIn();
    serveTokens({ tokens: SCENE });
    const user = userEvent.setup();
    renderPage(<TokensPage />);
    await issue(user);

    for (const storage of [localStorage, sessionStorage]) {
      const kept = Object.keys(storage).map((key) => `${key}=${storage.getItem(key) ?? ""}`);
      expect(kept.join("\n")).not.toContain(RAW_TOKEN);
    }
    expect(document.cookie).not.toContain(RAW_TOKEN);
  });
});

describe("토큰 회수", () => {
  async function openRevoke(user: ReturnType<typeof userEvent.setup>, name: string) {
    await screen.findByRole("table", { name: "토큰" });
    await user.click(screen.getByRole("button", { name: `${name}의 동작` }));
    await user.click(screen.getByRole("menuitem", { name: "회수" }));
    return within(await screen.findByRole("dialog", { name: `${name} 토큰을 회수합니다` }));
  }

  test("확인 창은 곧바로 거부되고 되돌릴 수 없다고 알린다", async () => {
    signedIn();
    serveTokens({ tokens: SCENE });
    const user = userEvent.setup();
    renderPage(<TokensPage />);

    const dialog = await openRevoke(user, "groupware-push");

    expect(dialog.getByText("이 토큰으로 오는 요청은 곧바로 거부됩니다.")).toBeTruthy();
    expect(dialog.getByText(/되돌릴 수 없습니다/)).toBeTruthy();
  });

  test("회수하면 요청을 보내고 그 토큰이 목록에서 빠진다", async () => {
    signedIn();
    const server = serveTokens({ tokens: SCENE });
    const user = userEvent.setup();
    renderPage(<TokensPage />);
    const dialog = await openRevoke(user, "groupware-push");
    const id = SCENE[1]?.id ?? "";

    await user.click(dialog.getByRole("button", { name: "회수" }));

    await waitFor(() => {
      expect(server.calls).toEqual([
        { method: "DELETE", path: `/api/v1/admin/tokens/${id}`, body: null },
      ]);
    });
    await waitFor(() => {
      expect(screen.queryByText("groupware-push")).toBeNull();
    });
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(screen.getByText("claude-desktop-team")).toBeTruthy();
  });

  test("취소하면 요청 없이 창이 닫히고 토큰은 그대로다", async () => {
    signedIn();
    const server = serveTokens({ tokens: SCENE });
    const user = userEvent.setup();
    renderPage(<TokensPage />);
    const dialog = await openRevoke(user, "groupware-push");

    await user.click(dialog.getByRole("button", { name: "취소" }));

    expect(screen.queryByRole("dialog")).toBeNull();
    expect(server.calls).toEqual([]);
    expect(screen.getByText("groupware-push")).toBeTruthy();
  });

  test("서버가 거절하면 창 안에 사람의 말로 알리고 창은 그대로다", async () => {
    signedIn();
    serveTokens({ tokens: SCENE });
    network.use(
      http.delete(api("/admin/tokens/:id"), () =>
        HttpResponse.json(problem("token_not_found", "없음", 404), { status: 404 }),
      ),
    );
    const user = userEvent.setup();
    renderPage(<TokensPage />);
    const dialog = await openRevoke(user, "groupware-push");

    await user.click(dialog.getByRole("button", { name: "회수" }));

    const alert = await dialog.findByRole("alert");
    expect(alert.textContent).toContain("토큰을 회수하지 못했습니다");
    expect(alert.textContent).toContain("토큰을 찾을 수 없습니다.");
  });
});
