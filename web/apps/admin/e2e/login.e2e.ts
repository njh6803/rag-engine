// 첫 장면(admin 10). 로그인하지 않은 브라우저가 대시보드 주소(`/`)를 열면 로그인 화면으로 가고, 로그인하면 그 주소로
// 돌아온다. 로그아웃하면 로그인 화면에 알림이 뜬다. 브라우저가 로그인하지 않은 채 받은 API 응답은 공개 경로의 것뿐이고,
// 화면의 응답에는 머리 셋이 있다. 실제 서버, 작업자, `next start` 로 띄운 관리자 페이지, 실제 중계(`rewrites`)를 지난다.
// 준비는 stack.ts 이고 계정은 준비가 `rag-engine create-system-admin` 으로 만든 것이다.

import { expect, type Page, type Response, test } from "@playwright/test";
import { RESPONSE_HEADERS } from "../next.config";
import { ADMIN_URL } from "./env";
import { accountButton, expectFrame, logIn } from "./screen";

/**
 * 로그인 없이 여는 경로 넷(로그인, 갱신, 링크로 비밀번호 정하기, 첫 계정 확인). 서버의 `PUBLIC_ENDPOINTS`
 * (`src/rag_engine/server/permissions.py`)와 같은 목록이다. 링크로 비밀번호 정하기의 경로는 서버가 더하는 중이어도
 * 목록에는 미리 둔다.
 */
const PUBLIC_API = new Set([
  "POST /api/v1/auth/login",
  "POST /api/v1/auth/refresh",
  "POST /api/v1/auth/set-password",
  "GET /api/v1/auth/setup",
]);
const LOGIN_API = "POST /api/v1/auth/login";

function apiKey(response: Response): string {
  return `${response.request().method()} ${new URL(response.url()).pathname}`;
}

/**
 * 로그인에 성공하기 전까지 브라우저가 받은 `/api/` 응답. 로그인이 성공한 응답을 받은 순간부터는 쌓지 않는다. 그 뒤의 요청은
 * 로그인한 채 보낸 것이다.
 */
function recordUnauthenticatedApi(page: Page): { readonly received: Response[] } {
  const received: Response[] = [];
  let loggedIn = false;
  page.on("response", (response) => {
    if (loggedIn || !new URL(response.url()).pathname.startsWith("/api/")) {
      return;
    }
    if (apiKey(response) === LOGIN_API && response.ok()) {
      loggedIn = true;
    }
    received.push(response);
  });
  return { received };
}

function expectResponseHeaders(response: Response | null): void {
  expect(response, "화면의 응답").not.toBeNull();
  const headers = response?.headers() ?? {};
  for (const { key, value } of RESPONSE_HEADERS) {
    expect(headers[key.toLowerCase()], key).toBe(value);
  }
}

test("로그인하지 않고 대시보드를 열면 로그인 화면으로 가고, 로그인하면 그 주소로 돌아오며, 로그인 전에 200으로 답한 API는 공개 넷뿐이고, 화면의 응답에 머리 셋이 있다", async ({
  page,
}) => {
  const api = recordUnauthenticatedApi(page);
  const crashes: string[] = [];
  page.on("pageerror", (error) => crashes.push(error.message));

  const opened = await page.goto("/");
  await expect(page).toHaveURL(
    (url) => url.pathname === "/login" && url.searchParams.get("next") === "/",
  );
  await expect(page.getByRole("heading", { level: 1, name: "로그인", exact: true })).toBeVisible();
  expectResponseHeaders(opened);

  // 틀린 비밀번호는 거절된다.
  await logIn(page, undefined, "E2e-Wrong-Password-9!");
  await expect(page.getByRole("alert").filter({ hasText: "로그인하지 못했습니다" })).toBeVisible();

  await logIn(page);
  await expect(page).toHaveURL(`${ADMIN_URL}/`);
  await expectFrame(page);

  // 로그인 전의 요청 기록. 200대 응답은 공개 경로의 것뿐이다. 로그인 화면이 첫 계정 확인을 읽었는지도 함께 본다(기록이
  // 비어서 조용히 초록이 되지 않게).
  const succeeded = api.received.filter((response) => response.ok()).map(apiKey);
  expect(succeeded).toContain("GET /api/v1/auth/setup");
  expect(succeeded.filter((key) => !PUBLIC_API.has(key))).toEqual([]);

  // 새로 고쳐도 로그인이 남고, 로그인한 채 로그인 화면을 열면 대시보드로 돌아온다.
  const reloaded = await page.reload();
  await expectFrame(page);
  expectResponseHeaders(reloaded);
  await page.goto("/login");
  await expect(page).toHaveURL(`${ADMIN_URL}/`);
  expect(crashes).toEqual([]);
});

test("로그아웃하면 로그인 화면에 로그아웃했다는 알림이 보이고, 그 뒤에는 화면을 열 때마다 로그인을 요구한다", async ({
  page,
}) => {
  await page.goto("/");
  await logIn(page);
  await expectFrame(page);

  await accountButton(page).click();
  await page.getByRole("menuitem", { name: "로그아웃", exact: true }).click();

  await expect(page).toHaveURL(
    (url) => url.pathname === "/login" && url.searchParams.get("notice") === "logged-out",
  );
  await expect(page.getByText("로그아웃했습니다", { exact: true })).toBeVisible();

  await page.goto("/");
  await expect(page).toHaveURL(
    (url) => url.pathname === "/login" && url.searchParams.get("next") === "/",
  );
});
