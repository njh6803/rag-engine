// 시스템 화면 장면 둘(diag-bundle 13). 하나는 시스템 관리자가 "시스템"을 열어 릴리스 번호를 보고, 준비가 명령으로 미리 만든 진단 묶음을
// 목록에서 보고 내려받아 JSON 으로 읽히는지 본 뒤 삭제하는 흐름이다. 다른 하나는 관리자 계정의 화면이다. 탐색에 "시스템"이 없고 주소를
// 열면 거절 화면이 뜬다. 실제 서버, 작업자, `next start` 로 띄운 관리자 페이지, 실제 중계(`rewrites`)를 지난다. 진단 묶음 폴더와 미리 만든
// 묶음은 준비(stack.ts)가 `RAG_DIAG_DIR` 과 `rag-engine diag create` 로 둔 것이다. 묶음을 만드는 단추는 티켓 14가 더하므로 여기서 누르지
// 않는다.

import { readFile } from "node:fs/promises";
import { expect, type Page, test } from "@playwright/test";
import { ADMIN_URL } from "./env";
import { accountButton, logIn } from "./screen";

const ADMIN_PASSWORD = "E2e-First1!pass";

/** 이 장면에서만 쓰는 관리자 계정 이름. 규칙(소문자와 숫자로 시작, 3~32자)에 맞고 다른 장면의 이름과 다르다. */
function newAccountName(): string {
  return `e2e-sys-${Date.now().toString(36)}`;
}

/** 시스템 관리자로 계정을 만들고 링크 창이 보인 주소를 읽어 창을 닫는다. */
async function createAdminAccount(page: Page, name: string): Promise<string> {
  await page.goto("/accounts");
  await logIn(page);
  await expect(page.getByRole("heading", { level: 1, name: "운영자 계정" })).toBeVisible();
  await page.getByRole("button", { name: "계정 만들기", exact: true }).click();
  const create = page.getByRole("dialog", { name: "계정 만들기" });
  await create.getByLabel("계정 이름", { exact: true }).fill(name);
  await create.getByRole("button", { name: "만들기", exact: true }).click();
  const linkDialog = page.getByRole("dialog", { name: `${name}의 비밀번호 링크` });
  await expect(linkDialog).toBeVisible();
  const address = (await linkDialog.locator("code").innerText()).trim();
  await linkDialog.getByRole("button", { name: "닫기" }).last().click();
  await expect(linkDialog).toHaveCount(0);
  return address;
}

test("시스템 관리자가 릴리스 번호를 보고 명령으로 만든 진단 묶음을 내려받아 JSON 으로 읽은 뒤 삭제한다", async ({
  page,
}) => {
  await page.goto("/system");
  await logIn(page);
  await expect(page.getByRole("heading", { level: 1, name: "시스템" })).toBeVisible();
  const nav = page.getByRole("navigation", { name: "관리자 페이지" });
  await expect(nav.getByRole("link", { name: "시스템" })).toHaveAttribute("aria-current", "page");

  // 릴리스 절은 첫 줄이 릴리스 번호이고 값이 비어 있지 않다.
  const release = page.getByRole("region", { name: "릴리스" });
  await expect(release.getByRole("term").first()).toHaveText("릴리스 번호");
  await expect(release.getByRole("definition").first()).not.toHaveText("");
  await expect(release.getByText("rag-engine --version")).toBeVisible();

  // 준비가 명령으로 만든 묶음 하나가 목록에 있고, 점검 결과 상자가 함께 선다.
  const table = page.getByRole("table", { name: "진단 묶음, 최근 것부터" });
  const row = table.getByRole("row").filter({ hasText: "명령" });
  await expect(row).toHaveCount(1);
  await expect(row).toContainText(/rag-engine-diag-\d{8}T\d{6}Z-command\.json/);
  await expect(
    page.getByText("가장 최근 묶음의 점검 결과").or(page.getByText(/점검이 모두 정상입니다/)),
  ).toBeVisible();

  // 내려받기는 파일 하나를 저장하고 그 내용은 JSON 이며 맨 위에 점검 결과가 있다.
  const downloading = page.waitForEvent("download");
  await row.getByRole("link", { name: /진단 묶음 내려받기$/ }).click();
  const download = await downloading;
  expect(download.suggestedFilename()).toMatch(/^rag-engine-diag-\d{8}T\d{6}Z-command\.json$/);
  const saved = await download.path();
  const document: unknown = JSON.parse(await readFile(saved, "utf-8"));
  expect(document).toMatchObject({ checks: expect.any(Array) });

  // 삭제한다. 확인 창이 어느 묶음인지 보이고, 지운 뒤 목록이 비어 처음 모양으로 돌아온다.
  await row.getByRole("button", { name: /진단 묶음의 동작$/ }).click();
  await page.getByRole("menuitem", { name: "삭제" }).click();
  const dialog = page.getByRole("dialog", { name: "진단 묶음을 삭제합니다" });
  await expect(dialog).toContainText(download.suggestedFilename());
  await dialog.getByRole("button", { name: "진단 묶음 삭제", exact: true }).click();
  await expect(dialog).toHaveCount(0);
  await expect(page.getByText("아직 진단 묶음이 없습니다")).toBeVisible();
  await expect(table).toHaveCount(0);
});

test("관리자로 로그인한 계정의 탐색에는 시스템이 없고 시스템 주소를 열어도 볼 수 없다는 안내뿐이다", async ({
  page,
  browser,
}) => {
  const name = newAccountName();
  const address = await createAdminAccount(page, name);

  const guest = await browser.newContext({ timezoneId: "Asia/Seoul", locale: "ko-KR" });
  try {
    const admin = await guest.newPage();
    await admin.goto(address);
    await admin.getByLabel("새 비밀번호", { exact: true }).fill(ADMIN_PASSWORD);
    await admin.getByLabel("새 비밀번호 다시", { exact: true }).fill(ADMIN_PASSWORD);
    await admin.getByRole("button", { name: "비밀번호 정하기", exact: true }).click();
    await expect(admin).toHaveURL(`${ADMIN_URL}/login?notice=password-set`);
    await logIn(admin, name, ADMIN_PASSWORD);
    await expect(accountButton(admin)).toContainText(name);

    const nav = admin.getByRole("navigation", { name: "관리자 페이지" });
    await expect(nav.getByRole("link", { name: "대시보드" })).toBeVisible();
    await expect(nav.getByRole("link", { name: "시스템", exact: true })).toHaveCount(0);

    await admin.goto("/system");
    await expect(admin.getByText("이 계정으로는 볼 수 없습니다")).toBeVisible();
    await expect(admin.getByRole("table", { name: "진단 묶음, 최근 것부터" })).toHaveCount(0);
    await expect(admin.getByRole("region", { name: "릴리스" })).toHaveCount(0);
  } finally {
    await guest.close();
  }
});
