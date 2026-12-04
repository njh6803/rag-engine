// 시험들이 함께 쓰는 화면의 자리. 운영자가 보는 이름(역할과 글자)으로 찾는다.

import { expect, type Locator, type Page, type Response } from "@playwright/test";
import { ACCOUNT_NAME, ACCOUNT_PASSWORD } from "./env";

/**
 * 로그인 없이 여는 경로 넷(로그인, 갱신, 링크로 비밀번호 정하기, 첫 계정 확인). 서버의 `PUBLIC_ENDPOINTS`
 * (`src/rag_engine/server/permissions.py`)와 같은 목록이다.
 */
export const PUBLIC_API = new Set([
  "POST /api/v1/auth/login",
  "POST /api/v1/auth/refresh",
  "POST /api/v1/auth/set-password",
  "GET /api/v1/auth/setup",
]);
const LOGIN_API = "POST /api/v1/auth/login";

/** 응답 하나를 "메서드 경로" 한 줄로 줄인다. */
export function apiKey(response: Response): string {
  return `${response.request().method()} ${new URL(response.url()).pathname}`;
}

/**
 * 로그인에 성공하기 전까지 브라우저가 받은 `/api/` 응답. 로그인이 성공한 응답을 받은 순간부터는 쌓지 않는다. 그 뒤의 요청은
 * 로그인한 채 보낸 것이다.
 */
export function recordUnauthenticatedApi(page: Page): { readonly received: Response[] } {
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

/** 로그인 화면의 입력칸에 계정 이름과 비밀번호를 넣고 로그인 단추를 누른다. 로그인 화면이 선 뒤에 부른다. */
export async function logIn(page: Page, name = ACCOUNT_NAME, password = ACCOUNT_PASSWORD) {
  await page.getByLabel("계정 이름", { exact: true }).fill(name);
  await page.getByLabel("비밀번호", { exact: true }).fill(password);
  await page.getByRole("button", { name: "로그인", exact: true }).click();
}

/** 로그인한 틀의 계정 자리. 접근 가능한 이름은 "계정 메뉴 열기, <계정 이름> <단계>"다. */
export function accountButton(page: Page): Locator {
  return page.getByRole("button", { name: /계정 메뉴 열기/ });
}

/** 로그인한 틀의 탐색에 있는 대시보드 링크. */
export function dashboardLink(page: Page): Locator {
  return page.getByRole("navigation", { name: "관리자 페이지" }).getByRole("link", {
    name: "대시보드",
  });
}

/** 로그인한 틀이 섰는지 본다. 첫 화면에 보이는 것은 틀뿐이라 탐색의 대시보드 링크와 계정 자리로 판정한다. */
export async function expectFrame(page: Page): Promise<void> {
  await expect(dashboardLink(page)).toBeVisible();
  await expect(accountButton(page)).toBeVisible();
}
