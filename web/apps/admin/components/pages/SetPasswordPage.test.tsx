// 링크로 비밀번호 정하기 화면(`/set-password#<토큰>`, admin 명세 "비밀번호 링크와 내 비밀번호 바꾸기", 티켓 11). 로그인 없이
// 열리고 갱신 규칙을 지나지 않는다. 주소의 `#` 뒤를 읽은 즉시 주소창에서 지우고, 토큰으로 서버에서 읽어 오는 것이 없다. 화면을
// jsdom 에 그리고 HTTP 만 MSW 가 받는다. 401 을 받아도 갱신하지 않는 것(`OUTSIDE_RULE`)을 여기서 본다.

import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, test } from "vitest";
import { api, network, problem } from "../../testing/network";
import { renderPage } from "../../testing/render";
import { visited } from "../../testing/session";
import { SetPasswordPage } from "./SetPasswordPage";

type User = ReturnType<typeof userEvent.setup>;

/** 브라우저가 이 주소를 안전한 자리(https 나 localhost)로 보는가를 정한다. jsdom 은 이 값을 주지 않는다. */
function setSecureContext(secure: boolean): void {
  Object.defineProperty(window, "isSecureContext", { value: secure, configurable: true });
}

beforeEach(() => {
  setSecureContext(true);
});

/** 주소를 `hash` 로 연 채 그린다. 토큰을 읽어 가는 일은 첫 그림에서 끝난다. */
async function openAt(hash: string): Promise<void> {
  history.replaceState(null, "", `/set-password${hash}`);
  renderPage(<SetPasswordPage />);
  await screen.findByRole("heading", { level: 1, name: "비밀번호 정하기" });
}

async function fill(user: User, label: string, text: string): Promise<void> {
  await user.click(screen.getByLabelText(label));
  await user.paste(text);
}

/** 맞게 적고 "비밀번호 정하기"를 누른다. */
async function fillAndSubmit(user: User, password = "New-Pass1!x"): Promise<void> {
  await fill(user, "새 비밀번호", password);
  await fill(user, "새 비밀번호 다시", password);
  await user.click(screen.getByRole("button", { name: "비밀번호 정하기" }));
}

/** 서버가 받은 요청을 적는다. 로그인 여부를 묻거나 갱신을 부르면 이 수가 는다. */
function watchSession(): { me: () => number; refresh: () => number } {
  let me = 0;
  let refresh = 0;
  network.use(
    http.get(api("/auth/me"), () => {
      me += 1;
      return HttpResponse.json(problem("unauthenticated", "로그인이 필요합니다", 401), {
        status: 401,
      });
    }),
    http.post(api("/auth/refresh"), () => {
      refresh += 1;
      return HttpResponse.json(problem("unauthenticated", "로그인이 끝났습니다", 401), {
        status: 401,
      });
    }),
  );
  return { me: () => me, refresh: () => refresh };
}

describe("주소의 토큰", () => {
  test("읽은 즉시 주소창에서 # 뒤를 지우고 방문 기록의 항목은 그대로 둔다", async () => {
    const before = history.length;

    await openAt("#tok-secret_1");

    await waitFor(() => {
      expect(location.hash).toBe("");
    });
    expect(location.pathname).toBe("/set-password");
    expect(history.length).toBe(before);
  });

  test("지운 뒤에도 그 토큰으로 보내고, 정하면 로그인 화면으로 가며 로그인하지 않는다", async () => {
    let sent: unknown = null;
    const calls = watchSession();
    network.use(
      http.post(api("/auth/set-password"), async ({ request }) => {
        sent = await request.json();
        return new Response(null, { status: 204 });
      }),
    );
    const user = userEvent.setup();
    await openAt("#tok-secret_1");
    await waitFor(() => {
      expect(location.hash).toBe("");
    });

    await fillAndSubmit(user);

    await waitFor(() => {
      expect(visited()).toEqual(["/login?notice=password-set"]);
    });
    expect(sent).toEqual({ token: "tok-secret_1", password: "New-Pass1!x" });
    expect(calls.me()).toBe(0);
    expect(calls.refresh()).toBe(0);
  });

  test("토큰은 요청 본문에만 있고 요청 주소에는 없다", async () => {
    const urls: string[] = [];
    network.use(
      http.post(api("/auth/set-password"), ({ request }) => {
        urls.push(request.url);
        return new Response(null, { status: 204 });
      }),
    );
    const user = userEvent.setup();
    await openAt("#tok-secret_1");

    await fillAndSubmit(user);

    await waitFor(() => {
      expect(urls).toHaveLength(1);
    });
    expect(urls[0]).not.toContain("tok-secret_1");
  });

  test("로그인 여부를 묻지 않고 계정 이름도 보이지 않으며 401 을 받아도 갱신하지 않는다", async () => {
    const calls = watchSession();
    network.use(
      http.post(api("/auth/set-password"), () =>
        HttpResponse.json(problem("unauthenticated", "로그인이 필요합니다", 401), {
          status: 401,
        }),
      ),
    );
    const user = userEvent.setup();
    await openAt("#tok-secret_1");

    await fillAndSubmit(user);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("비밀번호를 정하지 못했습니다");
    expect(calls.me()).toBe(0);
    expect(calls.refresh()).toBe(0);
    expect(visited()).toEqual([]);
  });
});

describe("정하기", () => {
  test("두 칸이 다르면 보내지 않고 둘째 칸 아래에 알린다", async () => {
    const user = userEvent.setup();
    await openAt("#tok-1");
    await fill(user, "새 비밀번호", "New-Pass1!x");
    await fill(user, "새 비밀번호 다시", "New-Pass1!y");

    await user.click(screen.getByRole("button", { name: "비밀번호 정하기" }));

    expect(screen.getByText("위 칸과 같지 않습니다.")).toBeTruthy();
    expect(screen.getByLabelText("새 비밀번호 다시").getAttribute("aria-invalid")).toBe("true");
    expect(visited()).toEqual([]);
  });

  test("규칙을 다 맞추지 않으면 보내지 않고 규칙 목록이 못 맞춤으로 알린다", async () => {
    const user = userEvent.setup();
    await openAt("#tok-1");
    await fill(user, "새 비밀번호", "short");
    await fill(user, "새 비밀번호 다시", "short");

    await user.click(screen.getByRole("button", { name: "비밀번호 정하기" }));

    const list = screen.getByRole("list", { name: "비밀번호 규칙" });
    expect(list.textContent).toContain("못 맞춤");
    expect(visited()).toEqual([]);
  });

  test("128자를 넘으면 첫째 칸 아래에 줄이라고 알린다", async () => {
    const user = userEvent.setup();
    await openAt("#tok-1");

    await fill(user, "새 비밀번호", "😀".repeat(129));

    expect(screen.getByText("128자 이하로 줄이세요.")).toBeTruthy();
  });

  test("서버가 비밀번호 규칙 위반으로 보면 그 문구를 첫째 칸 아래에 보인다", async () => {
    network.use(
      http.post(api("/auth/set-password"), () =>
        HttpResponse.json(
          {
            ...problem("validation_error", "검증 실패", 422),
            errors: [
              { loc: ["body", "password"], type: "value_error", msg: "제어 문자는 쓸 수 없습니다" },
            ],
          },
          { status: 422 },
        ),
      ),
    );
    const user = userEvent.setup();
    await openAt("#tok-1");

    await fillAndSubmit(user);

    expect(await screen.findByText("제어 문자는 쓸 수 없습니다")).toBeTruthy();
    expect(visited()).toEqual([]);
  });

  test("서버가 첫째 칸에 단 문구는 그 칸을 고치면 걷힌다", async () => {
    network.use(
      http.post(api("/auth/set-password"), () =>
        HttpResponse.json(
          {
            ...problem("validation_error", "검증 실패", 422),
            errors: [
              { loc: ["body", "password"], type: "value_error", msg: "제어 문자는 쓸 수 없습니다" },
            ],
          },
          { status: 422 },
        ),
      ),
    );
    const user = userEvent.setup();
    await openAt("#tok-1");
    await fillAndSubmit(user);
    expect(await screen.findByText("제어 문자는 쓸 수 없습니다")).toBeTruthy();

    await user.type(screen.getByLabelText("새 비밀번호", { exact: true }), "x");

    expect(screen.queryByText("제어 문자는 쓸 수 없습니다")).toBeNull();
  });
});

describe("쓸 수 없는 링크", () => {
  test("404 면 더 쓸 수 없다고 알리고 입력 칸을 걷고 로그인 화면으로 가는 링크를 둔다", async () => {
    network.use(
      http.post(api("/auth/set-password"), () =>
        HttpResponse.json(problem("link_unusable", "쓸 수 없는 링크", 404), { status: 404 }),
      ),
    );
    const user = userEvent.setup();
    await openAt("#tok-old");

    await fillAndSubmit(user);

    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("이 링크는 더 쓸 수 없습니다");
    expect(alert.textContent).toContain("시스템 관리자에게 새 링크를 받으세요");
    expect(screen.queryByLabelText("새 비밀번호")).toBeNull();
    expect(screen.queryByRole("button", { name: "비밀번호 정하기" })).toBeNull();
    expect(screen.getByRole("link", { name: "로그인 화면으로" }).getAttribute("href")).toBe(
      "/login",
    );
  });

  test("주소에 # 뒤가 없으면 서버에 묻지 않고 처음부터 쓸 수 없는 링크로 보인다", async () => {
    await openAt("");

    expect((await screen.findByRole("alert")).textContent).toContain("이 링크는 더 쓸 수 없습니다");
    expect(screen.queryByLabelText("새 비밀번호")).toBeNull();
  });
});

describe("https 가 아닌 주소", () => {
  test("알리고 정하기 단추만 막으며 서버로 보내지 않는다", async () => {
    setSecureContext(false);
    let sent = 0;
    network.use(
      http.post(api("/auth/set-password"), () => {
        sent += 1;
        return new Response(null, { status: 204 });
      }),
    );
    const user = userEvent.setup();
    await openAt("#tok-1");

    expect(screen.getByText("이 주소에서는 비밀번호를 정할 수 없습니다")).toBeTruthy();
    expect(screen.getByLabelText("새 비밀번호")).toHaveProperty("disabled", false);
    const button = screen.getByRole("button", { name: "비밀번호 정하기" });
    expect(button).toHaveProperty("disabled", true);
    await user.click(button);
    expect(sent).toBe(0);
  });

  test("안전한 주소에서는 알림 없이 단추가 열려 있다", async () => {
    await openAt("#tok-1");

    expect(screen.queryByText("이 주소에서는 비밀번호를 정할 수 없습니다")).toBeNull();
    expect(screen.getByRole("button", { name: "비밀번호 정하기" })).toHaveProperty(
      "disabled",
      false,
    );
  });
});
