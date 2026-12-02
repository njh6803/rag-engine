// 원천 장면(admin 19). 가져오는 원천에서 지금 동기화를 누르면 동기화 기록이 생기는 것을 본다. 실제 서버, 작업자, `next start` 로 띄운
// 관리자 페이지, 실제 중계를 지난다(준비는 stack.ts). 원천은 이 시험이 관리 API 로 만든다. 폴더를 골라 만드는 화면은 원천을 만드는
// 티켓의 일이라 여기서 쓰지 않는다. 서버 폴더의 부모 폴더 아래 빈 하위 폴더는 준비가 만들어 둔다(stack.ts).

import { expect, type Page, test } from "@playwright/test";
import { ADMIN_SOURCE_FOLDER } from "./env";
import { expectFrame, logIn } from "./screen";

const SOURCE = "e2e-manuals";

/** 로그인한 브라우저가 관리 API 로 가져오는 원천을 만든다. 브라우저가 보내므로 같은 출처의 요청이다. */
async function createSource(page: Page): Promise<number> {
  return page.evaluate(
    async ({ name, folder }) => {
      const response = await fetch("/api/v1/admin/sources", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name,
          kind: "pull",
          connector: "server_path",
          config: { folder },
        }),
      });
      return response.status;
    },
    { name: SOURCE, folder: ADMIN_SOURCE_FOLDER },
  );
}

test("가져오는 원천에서 지금 동기화를 눌러 동기화 기록이 생기는 것을 본다", async ({ page }) => {
  const crashes: string[] = [];
  page.on("pageerror", (error) => crashes.push(error.message));
  await page.goto("/");
  await logIn(page);
  await expectFrame(page);
  expect(await createSource(page)).toBe(201);

  // 탐색의 원천을 눌러 목록에서 그 원천을 찾는다. 종류는 서버 폴더다.
  await page
    .getByRole("navigation", { name: "관리자 페이지" })
    .getByRole("link", { name: "원천" })
    .click();
  await expect(page).toHaveURL(/\/sources$/);
  const row = page.getByRole("row").filter({ has: page.getByRole("link", { name: SOURCE }) });
  await expect(row).toContainText("서버 폴더");

  // 원천의 화면에서 아직 동기화한 적이 없다고 알린다.
  await page.getByRole("link", { name: SOURCE }).click();
  await expect(page.getByRole("heading", { level: 1, name: SOURCE })).toBeVisible();
  await expect(page.getByText("아직 동기화한 적이 없습니다.")).toBeVisible();

  // 지금 동기화를 눌러 창에서 시작하면 기록이 생기고 "손으로" 시작한 줄이 선다.
  await page.getByRole("button", { name: "지금 동기화" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "동기화 시작" }).click();
  const history = page.getByRole("table", { name: "동기화 기록" });
  await expect(history).toBeVisible();
  await expect(history.getByRole("row").filter({ hasText: "손으로" })).toHaveCount(1);
  expect(crashes).toEqual([]);
});
