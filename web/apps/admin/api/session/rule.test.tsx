// 화면이 갱신을 부르는 규칙(admin 명세 "화면"). 짧은 로그인(JWT)이 끝나 401 을 받으면 갱신을 한 번 부르고 처음 요청을 한 번 다시
// 보낸다. 운영자는 알아채지 못한다. 규칙은 요청 함수 아래의 한 층이라 어느 화면의 요청으로든 같다. 그래서 화면 없이 요청 함수를
// 바로 불러 본다. 파일 이름이 `.test.tsx` 인 것은 jsdom 과 MSW 를 세우는 시험 묶음(`admin-pages`)에 들기 위해서다.
//
// HTTP 만 MSW 가 받고 그 안(생성 클라이언트, 규칙)은 진짜다. 화면 이동은 가짜(`goTo`)가 받는다.
// 갱신하지 않는 요청(로그인, 첫 계정 확인)의 시험은 갱신 경로에 핸들러를 두지 않는다. 그 경로를 부르면 처리하지 않은 요청이라
// 시험이 빨개진다(`testing/setup.ts`).

import { http, HttpResponse } from "msw";
import { describe, expect, test } from "vitest";
import { RequestFailure } from "../failure";
import { api, network, problem } from "../../testing/network";
import { ME, signedIn, visited } from "../../testing/session";
import { logIn, logOut, readMe, readNeedsFirstAccount } from "./index";

const unauthorized = (): Response =>
  HttpResponse.json(problem("unauthenticated", "로그인이 끝났습니다", 401), { status: 401 });
const renewed = (): Response => new Response(null, { status: 204 });
const meOk = (): Response => HttpResponse.json(ME);

/** `GET /auth/me` 가 `replies` 의 차례대로 답하게 하고 받은 횟수를 세는 함수를 돌려준다. 끝을 넘으면 마지막 답을 되풀이한다. */
function serveMe(...replies: (() => Response)[]): () => number {
  let calls = 0;
  network.use(
    http.get(api("/auth/me"), () => {
      const reply = replies[Math.min(calls, replies.length - 1)];
      calls += 1;
      return reply?.() ?? meOk();
    }),
  );
  return () => calls;
}

/** 갱신 요청에 답하고 받은 횟수를 세는 함수를 돌려준다. */
function serveRefresh(reply: () => Response | Promise<Response>): () => number {
  let calls = 0;
  network.use(
    http.post(api("/auth/refresh"), () => {
      calls += 1;
      return reply();
    }),
  );
  return () => calls;
}

describe("401 을 받으면", () => {
  test("갱신을 한 번 부르고 처음 요청을 한 번 다시 보내 값을 돌려준다", async () => {
    const meCalls = serveMe(unauthorized, meOk);
    const refreshCalls = serveRefresh(renewed);

    expect(await readMe()).toEqual(ME);

    expect(meCalls()).toBe(2);
    expect(refreshCalls()).toBe(1);
    expect(visited()).toEqual([]);
  });

  test("겹쳐 온 401 들은 갱신 하나를 함께 기다리고 각자 한 번씩 다시 보낸다", async () => {
    let release: () => void = () => undefined;
    const held = new Promise<void>((resolve) => {
      release = resolve;
    });
    const refreshCalls = serveRefresh(async () => {
      await held;
      return renewed();
    });
    const meCalls = serveMe(unauthorized, unauthorized, meOk);

    const reads = Promise.all([readMe(), readMe()]);
    await expect.poll(meCalls).toBe(2);
    release();

    expect(await reads).toEqual([ME, ME]);
    expect(refreshCalls()).toBe(1);
    expect(meCalls()).toBe(4);
  });

  test("갱신이 끝난 뒤에 받은 새 401 은 새 갱신을 부른다", async () => {
    serveMe(unauthorized, meOk, unauthorized, meOk);
    const refreshCalls = serveRefresh(renewed);

    await readMe();
    await readMe();

    expect(refreshCalls()).toBe(2);
  });
});

describe("갱신이 거절되면", () => {
  test("로그인한 화면이었으면 로그인이 끝났다는 알림과 지금 주소를 달아 로그인 화면으로 보낸다", async () => {
    history.replaceState(null, "", "/documents?status=failed");
    signedIn();
    await readMe();
    serveMe(unauthorized);
    const refreshCalls = serveRefresh(unauthorized);

    await expect(readMe()).rejects.toBeInstanceOf(RequestFailure);

    expect(visited()).toEqual(["/login?next=%2Fdocuments%3Fstatus%3Dfailed&notice=expired"]);
    expect(refreshCalls()).toBe(1);
  });

  test("갱신을 거쳐 처음 로그인한 상태를 본 화면도 나중에 쫓겨나면 로그인이 끝났다는 알림을 단다", async () => {
    history.replaceState(null, "", "/documents");
    serveMe(unauthorized, meOk);
    serveRefresh(renewed);
    await readMe();
    serveMe(unauthorized);
    serveRefresh(unauthorized);

    await expect(readMe()).rejects.toBeInstanceOf(RequestFailure);

    expect(visited()).toEqual(["/login?next=%2Fdocuments&notice=expired"]);
  });

  test("로그인한 적이 없는 화면이 처음 읽다 쫓겨나면 알림 없이 지금 주소만 달아 보낸다", async () => {
    history.replaceState(null, "", "/documents");
    serveMe(unauthorized);
    serveRefresh(unauthorized);

    await expect(readMe()).rejects.toBeInstanceOf(RequestFailure);

    expect(visited()).toEqual(["/login?next=%2Fdocuments"]);
  });

  test("로그인 화면에서는 보내지 않는다. 이미 그 자리다", async () => {
    history.replaceState(null, "", "/login");
    serveMe(unauthorized);
    serveRefresh(unauthorized);

    await expect(readMe()).rejects.toBeInstanceOf(RequestFailure);

    expect(visited()).toEqual([]);
  });
});

describe("다시 보낸 요청이 또 401 이면", () => {
  test("갱신을 다시 부르지 않고 로그인 화면으로 보낸다", async () => {
    history.replaceState(null, "", "/");
    signedIn();
    await readMe();
    const meCalls = serveMe(unauthorized);
    const refreshCalls = serveRefresh(renewed);

    await expect(readMe()).rejects.toBeInstanceOf(RequestFailure);

    expect(visited()).toEqual(["/login?next=%2F&notice=expired"]);
    expect(meCalls()).toBe(2);
    expect(refreshCalls()).toBe(1);
  });
});

describe("갱신이 거절이 아닌 이유로 실패하면", () => {
  test.each([
    [
      "서버가 오류를 내면",
      () => HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }),
    ],
    ["서버에 닿지 못하면", () => HttpResponse.error()],
  ])(
    "%s 로그인이 끝났는지 모르므로 로그인 화면으로 보내지 않고 처음 401 을 알린다",
    async (_name, reply) => {
      serveMe(unauthorized);
      serveRefresh(reply);

      const failure = await readMe().catch((error: unknown) => error);

      expect(failure).toBeInstanceOf(RequestFailure);
      expect(failure instanceof RequestFailure && failure.status).toBe(401);
      expect(visited()).toEqual([]);
    },
  );
});

describe("401 이 아닌 실패는", () => {
  test("갱신을 부르지 않는다", async () => {
    serveMe(() => HttpResponse.json(problem("internal_error", "서버 오류", 500), { status: 500 }));
    const refreshCalls = serveRefresh(renewed);

    await expect(readMe()).rejects.toBeInstanceOf(RequestFailure);

    expect(refreshCalls()).toBe(0);
  });
});

describe("갱신하지 않는 요청", () => {
  test("로그인이 401 이어도 갱신하지 않고 거절로 돌려준다", async () => {
    network.use(
      http.post(api("/auth/login"), () =>
        HttpResponse.json(problem("unauthenticated", "맞지 않습니다", 401), { status: 401 }),
      ),
    );

    expect(await logIn("kim.dev", "wrong-password")).toBe("rejected");
    expect(visited()).toEqual([]);
  });

  test("첫 계정 확인이 401 이어도 갱신하지 않고 실패로 던진다", async () => {
    network.use(
      http.get(api("/auth/setup"), () =>
        HttpResponse.json(problem("unauthenticated", "로그인이 필요합니다", 401), { status: 401 }),
      ),
    );

    await expect(readNeedsFirstAccount()).rejects.toBeInstanceOf(RequestFailure);
    expect(visited()).toEqual([]);
  });

  test("갱신 요청 자신이 401 이어도 갱신을 되풀이하지 않는다", async () => {
    serveMe(unauthorized);
    const refreshCalls = serveRefresh(unauthorized);
    history.replaceState(null, "", "/login");

    await expect(readMe()).rejects.toBeInstanceOf(RequestFailure);

    expect(refreshCalls()).toBe(1);
  });
});

describe("로그아웃", () => {
  test("짧은 로그인이 끝났으면 갱신한 뒤 한 번 다시 보내 끝낸다", async () => {
    let calls = 0;
    network.use(
      http.post(api("/auth/logout"), () => {
        calls += 1;
        return calls === 1 ? unauthorized() : renewed();
      }),
    );
    const refreshCalls = serveRefresh(renewed);

    await logOut();

    expect(calls).toBe(2);
    expect(refreshCalls()).toBe(1);
    expect(visited()).toEqual([]);
  });

  test("갱신이 거절돼도 쿠키를 지우는 줄이 왔으므로 끝난 것으로 본다", async () => {
    network.use(http.post(api("/auth/logout"), unauthorized));
    serveRefresh(unauthorized);

    await logOut();

    expect(visited()).toEqual([]);
  });

  test("다시 보낸 로그아웃이 또 401 이면 끝나지 않은 것이라 던지고 화면을 옮기지 않는다", async () => {
    network.use(http.post(api("/auth/logout"), unauthorized));
    serveRefresh(renewed);

    await expect(logOut()).rejects.toBeInstanceOf(RequestFailure);

    expect(visited()).toEqual([]);
  });

  test("서버에 닿지 못하면 던진다", async () => {
    network.use(http.post(api("/auth/logout"), () => HttpResponse.error()));

    await expect(logOut()).rejects.toBeInstanceOf(RequestFailure);
  });

  test("로그아웃이 204 로 끝난 뒤에 늦게 온 401 은 로그인 화면으로 보내지 않는다", async () => {
    history.replaceState(null, "", "/");
    signedIn();
    await readMe();
    network.use(http.post(api("/auth/logout"), renewed));
    await logOut();
    serveMe(unauthorized);
    serveRefresh(unauthorized);

    await expect(readMe()).rejects.toBeInstanceOf(RequestFailure);

    expect(visited()).toEqual([]);
  });

  test("갱신이 거절돼 로그아웃이 끝난 뒤에 늦게 온 401 도 로그인 화면으로 보내지 않는다", async () => {
    history.replaceState(null, "", "/");
    signedIn();
    await readMe();
    network.use(http.post(api("/auth/logout"), unauthorized));
    serveRefresh(unauthorized);
    await logOut();
    serveMe(unauthorized);

    await expect(readMe()).rejects.toBeInstanceOf(RequestFailure);

    expect(visited()).toEqual([]);
  });
});
