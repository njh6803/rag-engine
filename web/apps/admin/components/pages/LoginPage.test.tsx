// 로그인 화면(admin 명세 "화면"). 운영자가 이름과 비밀번호를 넣어 로그인하고 보던 화면으로 돌아간다. 계정이 하나도 없으면 첫 계정을
// 만드는 명령을 안내하고, https 가 아닌 주소에서는 로그인 단추를 막는다.
//
// 주 이음매다. 화면을 jsdom 에 그리고 HTTP 만 MSW 가 받는다. 화면 이동은 가짜(`goTo`)가 받아 어디로 보냈는지만 본다. 주소의 질의
// (`next`, `notice`)는 그리기 전에 jsdom 의 주소에 심는다. 로그인과 첫 계정 확인은 401 을 받아도 갱신하지 않는다. 갱신 경로에
// 핸들러를 두지 않았으므로, 그 경로를 부르면 처리하지 않은 요청으로 시험이 빨개진다(`testing/setup.ts`).

import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { signedIn, signedOut, visited } from "../../testing/session";
import { LoginPage } from "./LoginPage";

/** 브라우저가 이 주소를 안전한 자리(https 나 localhost)로 보는가를 정한다. jsdom 은 이 값을 주지 않는다. */
function setSecureContext(secure: boolean): void {
  Object.defineProperty(window, "isSecureContext", { value: secure, configurable: true });
}

beforeEach(() => {
  setSecureContext(true);
});

/** 이 서버에 계정이 있는가를 답한다. */
function serveSetup({ needsFirstAccount }: { readonly needsFirstAccount: boolean }): void {
  network.use(
    http.get(api("/auth/setup"), () =>
      HttpResponse.json({ needs_first_account: needsFirstAccount }),
    ),
  );
}

/** 로그인 요청에 답하고, 받은 본문을 쌓아 돌려준다. */
function serveLogin(reply: () => Response): unknown[] {
  const bodies: unknown[] = [];
  network.use(
    http.post(api("/auth/login"), async ({ request }) => {
      bodies.push(await request.json());
      return reply();
    }),
  );
  return bodies;
}

const loggedIn = (): Response => new Response(null, { status: 204 });
const rejected = (): Response =>
  HttpResponse.json(problem("unauthenticated", "맞지 않습니다", 401), { status: 401 });

/** 로그인하지 않은 운영자가 주소 `place` 로 로그인 화면을 연다. */
async function openLogin(place = "/login"): Promise<void> {
  history.replaceState(null, "", place);
  signedOut();
  serveSetup({ needsFirstAccount: false });
  renderPage(<LoginPage />);
  await screen.findByRole("heading", { level: 1, name: "로그인" });
}

async function signInAs(name: string, password: string): Promise<void> {
  const user = userEvent.setup();
  await user.type(screen.getByLabelText("계정 이름"), name);
  await user.type(screen.getByLabelText("비밀번호"), password);
  await user.click(screen.getByRole("button", { name: "로그인" }));
}

/** 이 주소 기준으로 푼 절대 주소. */
function absolute(path: string): string {
  return new URL(path, location.origin).href;
}

describe("로그인", () => {
  test("이름과 비밀번호를 서버에 보내고 돌아갈 곳이 없으면 첫 화면으로 보낸다", async () => {
    await openLogin();
    const bodies = serveLogin(loggedIn);

    await signInAs("kim.dev", "test-password-1");

    await expect.poll(visited).toEqual([absolute("/")]);
    expect(bodies).toEqual([{ name: "kim.dev", password: "test-password-1" }]);
  });

  test("로그인이 되면 화면이 옮겨 가는 동안 로그인 단추를 다시 풀지 않는다", async () => {
    await openLogin();
    serveLogin(loggedIn);

    await signInAs("kim.dev", "test-password-1");

    await expect.poll(visited).toEqual([absolute("/")]);
    expect(screen.getByRole("button", { name: "로그인" }).getAttribute("aria-busy")).toBe("true");
  });

  test("쫓겨난 화면(next)으로 돌아간다", async () => {
    await openLogin("/login?next=%2Fdocuments%3Fstatus%3Dfailed");
    serveLogin(loggedIn);

    await signInAs("kim.dev", "test-password-1");

    await expect.poll(visited).toEqual([absolute("/documents?status=failed")]);
  });

  test.each([
    ["다른 사이트의 주소", "https://evil.test/"],
    ["빗금 둘로 시작해 다른 사이트로 읽히는 주소", "//evil.test"],
    ["탭이 끼어 다른 사이트로 읽히는 주소", "/\t/evil.test"],
    ["줄바꿈이 끼어 다른 사이트로 읽히는 주소", "/\n/evil.test"],
    ["로그인 화면 자신", "/login"],
    ["비밀번호 정하기 화면", "/set-password"],
  ])("돌아갈 곳이 %s 면 받지 않고 첫 화면으로 보낸다", async (_name, next) => {
    await openLogin(`/login?next=${encodeURIComponent(next)}`);
    serveLogin(loggedIn);

    await signInAs("kim.dev", "test-password-1");

    await expect.poll(visited).toEqual([absolute("/")]);
  });

  test("같은 출처의 절대 주소가 빗금 둘로 시작하는 경로를 들면 이동은 그 절대 주소 그대로라 다른 사이트로 나가지 않는다", async () => {
    const target = `${location.origin}//evil.test/x`;
    await openLogin(`/login?next=${encodeURIComponent(target)}`);
    serveLogin(loggedIn);

    await signInAs("kim.dev", "test-password-1");

    await expect.poll(visited).toEqual([target]);
  });

  test("이름이나 비밀번호가 맞지 않으면 입력 칸 위에 알림을 남기고 비밀번호 칸만 비운다", async () => {
    await openLogin();
    serveLogin(rejected);

    await signInAs("kim.dev", "wrong-password");

    expect((await screen.findByRole("alert")).textContent).toContain("로그인하지 못했습니다");
    expect(screen.getByLabelText("비밀번호")).toHaveProperty("value", "");
    expect(screen.getByLabelText("계정 이름")).toHaveProperty("value", "kim.dev");
    expect(visited()).toEqual([]);
  });

  test("거절 문구는 이름과 비밀번호 가운데 무엇이 틀렸는지 말하지 않는다", async () => {
    await openLogin();
    serveLogin(rejected);

    await signInAs("kim.dev", "wrong-password");

    const text = (await screen.findByRole("alert")).textContent;
    expect(text).toContain(
      "계정 이름이나 비밀번호가 맞지 않거나, 지금은 이 계정으로 로그인할 수 없습니다.",
    );
    expect(text).toContain("시스템 관리자에게 비밀번호 링크를 받으세요.");
  });

  test("다시 시도하면 앞의 거절 알림이 걷힌다", async () => {
    await openLogin();
    serveLogin(rejected);
    await signInAs("kim.dev", "wrong-password");
    await screen.findByRole("alert");
    serveLogin(loggedIn);

    const user = userEvent.setup();
    await user.type(screen.getByLabelText("비밀번호"), "test-password-1");
    await user.click(screen.getByRole("button", { name: "로그인" }));

    await expect.poll(visited).toEqual([absolute("/")]);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  test("서버가 오류를 내면 그 코드의 말과 요청 식별자를 알리고 화면을 옮기지 않는다", async () => {
    await openLogin();
    serveLogin(() =>
      HttpResponse.json(
        problem("internal_error", "서버 오류", 500, "0190f2c1-aaaa-7000-8000-00000000007a"),
        {
          status: 500,
        },
      ),
    );

    await signInAs("kim.dev", "test-password-1");

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("로그인하지 못했습니다");
    expect(alert.textContent).toContain("서버에 문제가 생겼습니다. 잠시 뒤에 다시 하세요.");
    expect(alert.textContent).toContain("0190f2c1-aaaa-7000-8000-00000000007a");
    expect(visited()).toEqual([]);
  });

  test("서버에 닿지 못하면 서버에 닿지 못했다고 알린다", async () => {
    await openLogin();
    network.use(http.post(api("/auth/login"), () => HttpResponse.error()));

    await signInAs("kim.dev", "test-password-1");

    expect((await screen.findByRole("alert")).textContent).toContain(
      "서버에 닿지 못했습니다. 잠시 뒤에 다시 하세요.",
    );
    expect(visited()).toEqual([]);
  });

  test("Problem Details 가 아닌 오류 응답도 서버에 닿지 못했다고 알린다", async () => {
    await openLogin();
    network.use(
      http.post(api("/auth/login"), () => new Response("Internal Server Error", { status: 500 })),
    );

    await signInAs("kim.dev", "test-password-1");

    expect((await screen.findByRole("alert")).textContent).toContain(
      "서버에 닿지 못했습니다. 잠시 뒤에 다시 하세요.",
    );
  });
});

describe("이미 로그인한 채 연 로그인 화면", () => {
  test("쫓겨난 화면으로 보내고 입력 칸을 세우지 않는다", async () => {
    history.replaceState(null, "", "/login?next=%2Fdocuments");
    signedIn();
    serveSetup({ needsFirstAccount: false });

    renderPage(<LoginPage />);

    await expect.poll(visited).toEqual([absolute("/documents")]);
    expect(screen.queryByLabelText("계정 이름")).toBeNull();
  });

  test("돌아갈 곳이 없으면 첫 화면으로 보낸다", async () => {
    history.replaceState(null, "", "/login");
    signedIn();
    serveSetup({ needsFirstAccount: false });

    renderPage(<LoginPage />);

    await expect.poll(visited).toEqual([absolute("/")]);
  });

  test("알림이 달린 주소여도 로그인한 채면 보낸다", async () => {
    history.replaceState(null, "", "/login?notice=password-set");
    signedIn();
    serveSetup({ needsFirstAccount: false });

    renderPage(<LoginPage />);

    await expect.poll(visited).toEqual([absolute("/")]);
    expect(screen.queryByLabelText("계정 이름")).toBeNull();
  });
});

describe("읽는 동안", () => {
  test("두 읽기가 끝나기 전에는 입력 칸을 세우지 않는다", async () => {
    history.replaceState(null, "", "/login");
    signedOut();
    let release: () => void = () => undefined;
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    network.use(
      http.get(api("/auth/setup"), async () => {
        await held;
        return HttpResponse.json({ needs_first_account: false });
      }),
    );

    renderPage(<LoginPage />);

    expect(screen.getByText("rag-engine")).toBeTruthy();
    expect(screen.queryByLabelText("계정 이름")).toBeNull();
    expect(screen.queryByRole("heading", { level: 1 })).toBeNull();

    release();
    expect(await screen.findByLabelText("계정 이름")).toBeTruthy();
  });
});

describe("이전 화면이 남긴 알림", () => {
  test.each([
    ["logged-out", "로그아웃했습니다"],
    ["expired", "로그인이 끝났습니다"],
    ["password-set", "비밀번호를 정했습니다"],
  ])('notice=%s 면 "%s" 를 보인다', async (notice, title) => {
    await openLogin(`/login?notice=${notice}`);

    expect(screen.getByRole("status").textContent).toContain(title);
  });

  test("로그인이 끝났다는 알림은 까닭과 할 일을 함께 적는다", async () => {
    await openLogin("/login?notice=expired");

    expect(screen.getByRole("status").textContent).toContain(
      "오래 쓰지 않았거나 서버가 로그인을 끊었습니다. 다시 로그인하세요.",
    );
  });

  test("모르는 값은 알림 없이 로그인 화면만 보인다", async () => {
    await openLogin("/login?notice=hacked");

    expect(screen.queryByRole("status")).toBeNull();
    expect(screen.getByLabelText("계정 이름")).toBeTruthy();
  });
});

describe("계정이 하나도 없는 서버", () => {
  test("입력 칸 대신 첫 계정을 만드는 명령을 보인다", async () => {
    history.replaceState(null, "", "/login");
    signedOut();
    serveSetup({ needsFirstAccount: true });

    renderPage(<LoginPage />);

    expect(
      await screen.findByRole("heading", { level: 1, name: "첫 계정을 만듭니다" }),
    ).toBeTruthy();
    expect(
      screen.getByText("docker compose exec server rag-engine create-system-admin <계정 이름>"),
    ).toBeTruthy();
    expect(screen.queryByLabelText("계정 이름")).toBeNull();
    expect(screen.queryByLabelText("비밀번호")).toBeNull();
    expect(screen.getByRole("button", { name: "새로 고침" })).toBeTruthy();
  });

  test("명령 복사 단추가 명령을 클립보드에 넣고 이름이 바뀐다", async () => {
    const writeText = vi.fn(() => Promise.resolve());
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    history.replaceState(null, "", "/login");
    signedOut();
    serveSetup({ needsFirstAccount: true });
    renderPage(<LoginPage />);
    const user = userEvent.setup();
    // userEvent.setup() 이 클립보드를 가짜로 덮는다. 시험이 둔 것을 되돌린다.
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });

    await user.click(await screen.findByRole("button", { name: "명령 복사" }));

    expect(writeText).toHaveBeenCalledWith(
      "docker compose exec server rag-engine create-system-admin <계정 이름>",
    );
    expect(await screen.findByRole("button", { name: "복사했습니다" })).toBeTruthy();
  });

  test("복사가 막혀도 명령은 그대로 보인다", async () => {
    history.replaceState(null, "", "/login");
    signedOut();
    serveSetup({ needsFirstAccount: true });
    renderPage(<LoginPage />);
    const user = userEvent.setup();
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText: () => Promise.reject(new Error("허락 안 됨")) },
      configurable: true,
    });

    await user.click(await screen.findByRole("button", { name: "명령 복사" }));

    expect(screen.getByRole("button", { name: "명령 복사" })).toBeTruthy();
    expect(screen.getByText(/create-system-admin/)).toBeTruthy();
  });

  test("첫 계정 확인이 401 이어도 갱신하지 않고 입력 칸을 보인다", async () => {
    // 지금 누구인지는 서버에 닿지 못한 실패로 둔다(401 이 아니라 갱신을 부르지 않는다). 그래서 갱신을 부를 수 있는 요청은 첫
    // 계정 확인 하나다.
    history.replaceState(null, "", "/login");
    let refreshCalls = 0;
    network.use(
      http.get(api("/auth/me"), () => HttpResponse.error()),
      http.get(api("/auth/setup"), () =>
        HttpResponse.json(problem("unauthenticated", "로그인이 필요합니다", 401), { status: 401 }),
      ),
      http.post(api("/auth/refresh"), () => {
        refreshCalls += 1;
        return new Response(null, { status: 204 });
      }),
    );

    renderPage(<LoginPage />);

    expect(await screen.findByLabelText("계정 이름")).toBeTruthy();
    expect(refreshCalls).toBe(0);
  });
});

describe("https 가 아닌 주소", () => {
  afterEach(() => {
    setSecureContext(true);
  });

  test("까닭을 알리고 로그인 단추만 막는다", async () => {
    setSecureContext(false);

    await openLogin();

    expect(screen.getByRole("status").textContent).toContain("이 주소에서는 로그인할 수 없습니다");
    expect(screen.getByRole("status").textContent).toContain(
      "로그인은 https 주소나 이 서버 자신(localhost)에서만 됩니다.",
    );
    expect(screen.getByRole("button", { name: "로그인" })).toHaveProperty("disabled", true);
    // 입력 칸은 열려 있어 알림을 읽고 값을 옮겨 적을 수 있다.
    expect(screen.getByLabelText("계정 이름")).toHaveProperty("disabled", false);
  });

  test("단추가 막혀 있어 로그인 요청이 나가지 않는다", async () => {
    setSecureContext(false);
    await openLogin();
    const bodies = serveLogin(loggedIn);
    const user = userEvent.setup();

    await user.type(screen.getByLabelText("계정 이름"), "kim.dev");
    await user.type(screen.getByLabelText("비밀번호"), "test-password-1{Enter}");

    expect(bodies).toEqual([]);
    expect(visited()).toEqual([]);
  });

  test("안전한 자리에서는 경고도 막힌 단추도 없다", async () => {
    await openLogin();

    expect(screen.queryByRole("status")).toBeNull();
    expect(screen.getByRole("button", { name: "로그인" })).toHaveProperty("disabled", false);
  });
});
