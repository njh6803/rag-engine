// 원천 장면(admin 19, 20). 원천 화면에서 폴더를 눌러 골라 가져오는 원천을 만들고, 지금 동기화를 누르면 동기화 기록이 생기는 것을
// 본다. 실제 서버, 작업자, `next start` 로 띄운 관리자 페이지, 실제 중계를 지난다(준비는 stack.ts). 서버 폴더의 부모 폴더 아래 빈
// 하위 폴더는 준비가 만들어 둔다(stack.ts). 고를 폴더 목록에는 그 하위 폴더가 여럿 있고, 이 장면은 이름으로 하나를 고른다.

import { expect, test } from "@playwright/test";
import { ADMIN_SOURCE_FOLDER } from "./env";
import { expectFrame, logIn } from "./screen";

const SOURCE = "e2e-manuals";

test("원천을 폴더를 골라 만들고 지금 동기화를 눌러 동기화 기록이 생기는 것을 본다", async ({
  page,
}) => {
  const crashes: string[] = [];
  page.on("pageerror", (error) => crashes.push(error.message));
  await page.goto("/");
  await logIn(page);
  await expectFrame(page);

  // 탐색의 원천을 눌러 원천 만들기로 간다.
  await page
    .getByRole("navigation", { name: "관리자 페이지" })
    .getByRole("link", { name: "원천" })
    .click();
  await expect(page).toHaveURL(/\/sources$/);
  await page.getByRole("link", { name: "원천 만들기" }).click();
  await expect(page).toHaveURL(/\/new-source$/);

  // 이름을 적고 서버의 폴더 목록에서 폴더를 눌러 고른 뒤 만든다.
  await page.getByRole("textbox", { name: "이름" }).fill(SOURCE);
  await page.getByRole("button", { name: ADMIN_SOURCE_FOLDER, exact: true }).click();
  await expect(page.getByText(`고른 폴더 ${ADMIN_SOURCE_FOLDER}`)).toBeVisible();
  await page.getByRole("button", { name: "만들기" }).click();

  // 만든 원천의 화면으로 가고 아직 동기화한 적이 없다고 알린다.
  await expect(page).toHaveURL(new RegExp(`/sources/${SOURCE}$`));
  await expect(page.getByRole("heading", { level: 1, name: SOURCE })).toBeVisible();
  await expect(page.getByText("아직 동기화한 적이 없습니다.")).toBeVisible();

  // 지금 동기화를 눌러 창에서 시작하면 기록이 생기고 "손으로" 시작한 줄이 선다.
  await page.getByRole("button", { name: "지금 동기화" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "동기화 시작" }).click();
  const history = page.getByRole("table", { name: "동기화 기록" });
  await expect(history).toBeVisible();
  await expect(history.getByRole("row").filter({ hasText: "손으로" })).toHaveCount(1);

  // 원천 목록에도 서버 폴더 원천으로 올라 있다.
  await page.goto("/sources");
  const row = page.getByRole("row").filter({ has: page.getByRole("link", { name: SOURCE }) });
  await expect(row).toContainText("서버 폴더");
  expect(crashes).toEqual([]);
});
