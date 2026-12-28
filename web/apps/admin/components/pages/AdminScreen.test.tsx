// 관리자 페이지의 화면 문(admin 명세 "화면"). 로그인한 계정을 읽은 뒤에야 틀(탐색과 계정 자리)과 본문이 서고, 읽기가 실패하면
// 마지막 값을 둔 채 알림을 보이고, 계정 자리에서 로그아웃한다.
//
// 주 이음매다. 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다. 화면 이동은 가짜(`goTo`)가 받아 어디로 보냈는지만 본다. 서버가 준
// 글은 글자로만 그리는지도 여기서 본다.

import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, describe, expect, test, vi } from "vitest";
import { UNREACHABLE } from "../../api/failure";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { aBackupStatus, aBackupWarning } from "../../testing/dashboard";
import { ME, servingBackupStatus, signedIn, signedOut, visited } from "../../testing/session";
import { AdminScreen } from "./AdminScreen";

// 시스템 관리자의 틀은 뜨자마자 백업 상태를 읽는다. 시험이 그 요청이 처리기에 닿기 전에 끝나면 공용 정리(`testing/setup.ts`)가
// 처리기를 비운 뒤에야 요청이 닿아 다음 시험의 "처리하지 않은 요청"이 된다. 공용 정리보다 먼저 한 번 기다려 요청이 닿게 한다.
afterEach(async () => {
  vi.useRealTimers();
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 25));
  });
});

function renderScreen() {
  return renderPage(
    <AdminScreen current="dashboard">
      <p>화면의 본문</p>
    </AdminScreen>,
  );
}

/** `GET /auth/me` 가 `replies` 의 차례대로 답하게 한다. 끝을 넘으면 마지막 답을 되풀이한다. */
function serveMe(...replies: (() => Response)[]): { readonly calls: () => number } {
  let calls = 0;
  // 시스템 관리자의 틀은 옆 탐색의 세모를 정하려고 백업 상태를 읽는다. 이 시험들은 그 답을 보지 않으므로 경고 없이 답해 둔다.
  servingBackupStatus();
  network.use(
    http.get(api("/auth/me"), () => {
      const reply = replies[Math.min(calls, replies.length - 1)];
      calls += 1;
      return reply?.() ?? HttpResponse.json(ME);
    }),
  );
  return { calls: () => calls };
}

const meOk = (): Response => HttpResponse.json(ME);
const serverError = (): Response =>
  HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 });

describe("계정을 읽는 동안", () => {
  test("틀만 서고 본문과 계정 자리는 비어 있다", async () => {
    let release: () => void = () => undefined;
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    servingBackupStatus();
    network.use(
      http.get(api("/auth/me"), async () => {
        await held;
        return HttpResponse.json(ME);
      }),
    );

    renderScreen();

    const nav = screen.getByRole("navigation", { name: "관리자 페이지" });
    expect(within(nav).getByRole("link", { name: "대시보드" })).toBeTruthy();
    expect(screen.queryByText("화면의 본문")).toBeNull();
    expect(screen.queryByRole("button", { name: /^계정 메뉴 열기/ })).toBeNull();

    release();
    expect(await screen.findByText("화면의 본문")).toBeTruthy();
  });
});

describe("로그인한 계정을 읽으면", () => {
  test("본문과 계정 자리가 서고 계정 단추의 이름에 이름과 단계가 든다", async () => {
    signedIn({ name: "kim.dev", tier: "system_admin" });

    renderScreen();

    expect(await screen.findByText("화면의 본문")).toBeTruthy();
    expect(
      screen.getByRole("button", { name: "계정 메뉴 열기, kim.dev 시스템 관리자" }),
    ).toBeTruthy();
  });

  test("관리자 계정이면 단계가 관리자로 보인다", async () => {
    signedIn({ name: "park.ops", tier: "admin" });

    renderScreen();

    expect(
      await screen.findByRole("button", { name: "계정 메뉴 열기, park.ops 관리자" }),
    ).toBeTruthy();
  });

  test("탐색의 지금 화면 항목이 현재 쪽으로 표시된다", async () => {
    signedIn();

    renderScreen();
    await screen.findByText("화면의 본문");

    const nav = screen.getByRole("navigation", { name: "관리자 페이지" });
    expect(within(nav).getByRole("link", { name: "대시보드" }).getAttribute("aria-current")).toBe(
      "page",
    );
  });
});

describe("탐색의 백업 항목", () => {
  /** 백업 상태 경로를 부른 횟수를 세는 가짜. 주어진 상태로 답한다. */
  function countBackupStatus(status = aBackupStatus()): { readonly calls: () => number } {
    let calls = 0;
    network.use(
      http.get(api("/admin/backup-status"), () => {
        calls += 1;
        return HttpResponse.json(status);
      }),
    );
    return { calls: () => calls };
  }

  test("시스템 관리자의 탐색에는 토큰과 계정 사이에 백업 항목이 있고 맨 끝에 시스템이 있다", async () => {
    signedIn({ tier: "system_admin" });
    renderScreen();
    await screen.findByText("화면의 본문");

    const nav = screen.getByRole("navigation", { name: "관리자 페이지" });
    const names = within(nav)
      .getAllByRole("link")
      .map((link) => link.textContent);
    expect(names).toEqual([
      "대시보드",
      "원천",
      "문서",
      "그룹",
      "지식베이스",
      "검색 시험",
      "검색 평가",
      "토큰",
      "백업",
      "계정",
      "시스템",
    ]);
    expect(within(nav).getByRole("link", { name: "백업" }).getAttribute("href")).toBe("/backups");
    expect(within(nav).getByRole("link", { name: "시스템" }).getAttribute("href")).toBe("/system");
  });

  test("관리자의 탐색에는 시스템 항목이 없다", async () => {
    signedIn({ tier: "admin" });
    renderScreen();
    await screen.findByText("화면의 본문");

    const nav = screen.getByRole("navigation", { name: "관리자 페이지" });
    expect(within(nav).queryByRole("link", { name: "시스템" })).toBeNull();
  });

  test("경고가 없으면 항목의 이름은 백업 그대로이고 세모가 없다", async () => {
    signedIn({ tier: "system_admin" });
    const status = countBackupStatus();
    renderScreen();
    await screen.findByText("화면의 본문");

    await waitFor(() => {
      expect(status.calls()).toBe(1);
    });
    const link = screen.getByRole("link", { name: "백업" });
    expect(link.querySelector(".text-warning")).toBeNull();
    expect(screen.queryByRole("link", { name: "백업, 확인 필요" })).toBeNull();
  });

  test("경고가 있으면 항목에 세모가 붙고 화면 읽기 이름이 백업, 확인 필요가 된다", async () => {
    signedIn({ tier: "system_admin" });
    countBackupStatus(aBackupStatus([aBackupWarning()]));
    renderScreen();
    await screen.findByText("화면의 본문");

    const link = await screen.findByRole("link", { name: "백업, 확인 필요" });
    expect(link.textContent).toBe("백업");
    expect(link.querySelector(".text-warning svg")).not.toBeNull();
  });

  test("백업 상태는 틀이 뜰 때 한 번만 읽는다", async () => {
    signedIn({ tier: "system_admin" });
    const status = countBackupStatus(aBackupStatus([aBackupWarning()]));
    renderScreen();
    await screen.findByRole("link", { name: "백업, 확인 필요" });

    // 사람이 화면을 만져도(탭이 가렸다 돌아와도) 다시 읽지 않는다.
    window.dispatchEvent(new Event("focus"));
    document.dispatchEvent(new Event("visibilitychange"));
    await new Promise((resolve) => setTimeout(resolve, 50));

    expect(status.calls()).toBe(1);
  });

  test("백업 상태를 읽지 못하면 세모 없이 항목만 있다", async () => {
    signedIn({ tier: "system_admin" });
    network.use(
      http.get(api("/admin/backup-status"), () =>
        HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
      ),
    );
    renderScreen();
    await screen.findByText("화면의 본문");

    expect(screen.getByRole("link", { name: "백업" })).toBeTruthy();
  });

  test("관리자의 탐색에는 백업 항목이 없고 백업 상태를 읽지 않는다", async () => {
    signedIn({ tier: "admin", name: "kim.dev" });
    const status = countBackupStatus();
    renderScreen();
    await screen.findByText("화면의 본문");
    await new Promise((resolve) => setTimeout(resolve, 50));

    expect(screen.queryByRole("link", { name: /^백업/ })).toBeNull();
    expect(status.calls()).toBe(0);
  });
});

describe("로그아웃", () => {
  async function openMenu() {
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /^계정 메뉴 열기/ }));
    return user;
  }

  test("계정 메뉴의 로그아웃을 누르면 쿠키를 지우는 응답을 받고 로그인 화면으로 보낸다", async () => {
    signedIn();
    let calls = 0;
    network.use(
      http.post(api("/auth/logout"), () => {
        calls += 1;
        return new Response(null, { status: 204 });
      }),
    );
    renderScreen();
    const user = await openMenu();

    await user.click(screen.getByRole("menuitem", { name: "로그아웃" }));

    await expect.poll(visited).toEqual(["/login?notice=logged-out"]);
    expect(calls).toBe(1);
  });

  test("짧은 로그인이 끝나 갱신까지 거절돼도 로그아웃으로 보고 로그인 화면으로 보낸다", async () => {
    signedIn();
    network.use(
      http.post(api("/auth/logout"), () =>
        HttpResponse.json(problem("unauthenticated", "로그인이 끝났습니다", 401), { status: 401 }),
      ),
      http.post(api("/auth/refresh"), () =>
        HttpResponse.json(problem("unauthenticated", "로그인이 끝났습니다", 401), { status: 401 }),
      ),
    );
    renderScreen();
    const user = await openMenu();

    await user.click(screen.getByRole("menuitem", { name: "로그아웃" }));

    await expect.poll(visited).toEqual(["/login?notice=logged-out"]);
  });

  test("쿠키를 지우는 응답을 받지 못하면 화면을 옮기지 않고 알린다", async () => {
    signedIn();
    network.use(http.post(api("/auth/logout"), () => serverError()));
    renderScreen();
    const user = await openMenu();

    await user.click(screen.getByRole("menuitem", { name: "로그아웃" }));

    expect((await screen.findByRole("alert")).textContent).toBe(
      "로그아웃하지 못했습니다. 다시 누르세요.",
    );
    expect(visited()).toEqual([]);
  });

  test("서버에 닿지 못해도 화면을 옮기지 않고 알린다", async () => {
    signedIn();
    network.use(http.post(api("/auth/logout"), () => HttpResponse.error()));
    renderScreen();
    const user = await openMenu();

    await user.click(screen.getByRole("menuitem", { name: "로그아웃" }));

    expect((await screen.findByRole("alert")).textContent).toContain("로그아웃하지 못했습니다");
    expect(visited()).toEqual([]);
  });

  test("다시 누르면 앞의 알림이 걷히고 이번에 끝나면 로그인 화면으로 간다", async () => {
    signedIn();
    let calls = 0;
    network.use(
      http.post(api("/auth/logout"), () => {
        calls += 1;
        return calls === 1 ? serverError() : new Response(null, { status: 204 });
      }),
    );
    renderScreen();
    const user = await openMenu();
    await user.click(screen.getByRole("menuitem", { name: "로그아웃" }));
    await screen.findByRole("alert");

    await user.click(screen.getByRole("menuitem", { name: "로그아웃" }));

    await expect.poll(visited).toEqual(["/login?notice=logged-out"]);
    expect(screen.queryByRole("alert")).toBeNull();
  });
});

describe("로그인하지 않은 채 연 화면", () => {
  test("알림 없이 지금 주소를 달아 로그인 화면으로 보낸다", async () => {
    history.replaceState(null, "", "/?tab=1");
    signedOut();

    renderScreen();

    await expect.poll(visited).toEqual(["/login?next=%2F%3Ftab%3D1"]);
  });
});

describe("읽기가 실패하면", () => {
  /** 화면이 서고 다시 읽을 때가 올 때까지 가짜 시계를 흘린다. 서버는 `replies` 로 답한다. */
  async function readAgain(...replies: (() => Response)[]) {
    vi.useFakeTimers({
      toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval", "Date"],
    });
    vi.setSystemTime(new Date(2026, 11, 2, 19, 38, 0));
    const served = serveMe(...replies);
    renderScreen();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(100);
    });
    return served;
  }

  async function elapse(ms: number): Promise<void> {
    await act(async () => {
      await vi.advanceTimersByTimeAsync(ms);
    });
  }

  afterEach(() => {
    vi.useRealTimers();
  });

  test("서버에 닿지 못하면 마지막 값을 둔 채 언제부터인지와 언제 읽은 값인지 알린다", async () => {
    await readAgain(meOk, () => HttpResponse.error());

    vi.setSystemTime(new Date(2026, 11, 2, 19, 39, 0));
    await elapse(30_000);

    const alert = screen.getByRole("status");
    expect(alert.textContent).toContain("값을 새로 읽지 못했습니다");
    expect(alert.textContent).toContain("19:39부터 서버에 닿지 않습니다.");
    expect(alert.textContent).toContain("아래는 19:38에 읽은 값입니다.");
    expect(alert.textContent).toContain("서버가 돌고 있는지 확인하세요.");
    expect(screen.getByText("화면의 본문")).toBeTruthy();
    expect(screen.getByRole("button", { name: /^계정 메뉴 열기, kim.dev/ })).toBeTruthy();
    expect(visited()).toEqual([]);
  });

  test("서버가 오류를 내면 그 코드의 말과 요청 식별자를 알린다", async () => {
    await readAgain(meOk, serverError);

    await elapse(30_000);

    const alert = screen.getByRole("status");
    expect(alert.textContent).toContain("서버에 문제가 생겼습니다. 잠시 뒤에 다시 하세요.");
    expect(alert.textContent).toContain("0190f2c1-0000-7000-8000-000000000001");
  });

  test("서버가 돌아오면 저절로 알림이 걷힌다", async () => {
    await readAgain(meOk, () => HttpResponse.error(), meOk);
    await elapse(30_000);
    expect(screen.getByRole("status")).toBeTruthy();

    await elapse(30_000);

    expect(screen.queryByRole("status")).toBeNull();
    expect(screen.getByText("화면의 본문")).toBeTruthy();
  });

  test("한 번도 읽지 못한 채 서버에 닿지 못하면 틀과 알림만 선다", async () => {
    await readAgain(() => HttpResponse.error());

    const alert = screen.getByRole("alert");
    expect(alert.textContent).toContain("로그인한 계정을 읽지 못했습니다");
    expect(alert.textContent).toContain(UNREACHABLE);
    expect(screen.queryByText("화면의 본문")).toBeNull();
    expect(screen.getByRole("navigation", { name: "관리자 페이지" })).toBeTruthy();
  });

  test("서버가 준 글은 글자로만 그리고 HTML 로 넣지 않는다", async () => {
    const hostile = "<img src=x onerror=alert(1)>";
    await readAgain(meOk, () =>
      HttpResponse.json(
        {
          type: "about:blank",
          title: hostile,
          status: 500,
          // 화면이 모르는 코드라 서버가 준 제목과 문구를 그대로 보인다.
          code: "brand_new_code",
          request_id: "0190f2c1-0000-7000-8000-000000000001",
          detail: "<b>굵게</b>",
        },
        { status: 500, headers: { "Content-Type": "application/problem+json" } },
      ),
    );

    await elapse(30_000);

    const alert = screen.getByRole("status");
    expect(alert.textContent).toContain(hostile);
    expect(alert.textContent).toContain("<b>굵게</b>");
    expect(alert.querySelector("img")).toBeNull();
    expect(alert.querySelector("b")).toBeNull();
  });
});

describe("화면을 열어 둔 동안", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  test("로그인이 끝나 갱신까지 거절되면 로그인이 끝났다는 알림과 지금 주소를 달아 로그인 화면으로 보낸다", async () => {
    vi.useFakeTimers({
      toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval", "Date"],
    });
    history.replaceState(null, "", "/");
    serveMe(meOk, () =>
      HttpResponse.json(problem("unauthenticated", "로그인이 끝났습니다", 401), { status: 401 }),
    );
    network.use(
      http.post(api("/auth/refresh"), () =>
        HttpResponse.json(problem("unauthenticated", "로그인이 끝났습니다", 401), { status: 401 }),
      ),
    );
    renderScreen();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(100);
    });
    expect(visited()).toEqual([]);

    // 가짜 시계 아래에서는 `waitFor` 가 시간을 흘리지 못해 멈춘다. 다시 읽고 갱신이 거절되는 길이 끝날 만큼 흘린다.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(30_000);
    });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(500);
    });

    expect(visited()).toEqual(["/login?next=%2F&notice=expired"]);
  });

  test("탭이 가려진 동안에는 계정을 다시 읽지 않는다", async () => {
    vi.useFakeTimers({
      toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval", "Date"],
    });
    const served = serveMe(meOk);
    renderScreen();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(100);
    });
    expect(served.calls()).toBe(1);

    Object.defineProperty(document, "visibilityState", { value: "hidden", configurable: true });
    document.dispatchEvent(new Event("visibilitychange"));
    await act(async () => {
      await vi.advanceTimersByTimeAsync(120_000);
    });
    Object.defineProperty(document, "visibilityState", { value: "visible", configurable: true });

    expect(served.calls()).toBe(1);
  });
});
