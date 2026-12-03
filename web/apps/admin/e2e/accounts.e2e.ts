// 계정 장면 둘(admin 11). 하나는 시스템 관리자가 계정을 만들어 비밀번호 링크를 받고, 당사자가 그 링크로 비밀번호를 정해 로그인하는
// 흐름이다. 다른 하나는 그렇게 로그인한 관리자의 화면이다. 탐색에 계정이 없고 계정 주소를 열어도 "이 계정으로는 볼 수 없습니다"
// 한 줄뿐이며, 링크의 토큰이 정한 뒤의 주소창과 서버로 간 요청의 주소에 없다. 실제 서버, 작업자, `next start` 로 띄운 관리자
// 페이지, 실제 중계(`rewrites`)를 지난다. 준비는 stack.ts 이고 시스템 관리자 계정은 준비가 `rag-engine create-system-admin`
// 으로 만든 것이다. 새 계정은 장면마다 이름이 다르다(같은 서버를 다른 장면과 함께 쓴다).

import { expect, type Locator, type Page, test } from "@playwright/test";
import { ADMIN_URL } from "./env";
import { accountButton, logIn } from "./screen";

const FIRST_PASSWORD = "E2e-First1!pass";

/** 이 장면에서만 쓰는 계정 이름. 규칙(소문자와 숫자로 시작, 3~32자)에 맞는다. */
function newAccountName(): string {
  return `e2e-${Date.now().toString(36)}`;
}

/** 계정 목록에서 이름이 든 줄. */
function accountRow(page: Page, name: string): Locator {
  return page
    .getByRole("table", { name: "운영자 계정" })
    .getByRole("row")
    .filter({ hasText: name });
}

/** 비밀번호 정하기 화면의 두 칸을 채우고 보낸다. */
async function setPassword(page: Page, password: string): Promise<void> {
  await page.getByLabel("새 비밀번호", { exact: true }).fill(password);
  await page.getByLabel("새 비밀번호 다시", { exact: true }).fill(password);
  await page.getByRole("button", { name: "비밀번호 정하기", exact: true }).click();
}

/**
 * 시스템 관리자로 계정 화면을 열어 계정을 만들고, 링크 창이 보인 주소(`<출처>/set-password#<토큰>`)를 읽어 창을 닫는다.
 * 창은 머리의 닫기 아이콘과 아래의 닫기 단추가 있어 아래의 것을 누른다.
 */
async function createAccount(page: Page, name: string): Promise<string> {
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
  await expect(accountRow(page, name).first()).toContainText("비밀번호 미설정");
  return address;
}

test("시스템 관리자가 만든 계정은 링크로 비밀번호를 정해 로그인한다. 링크는 한 번만 쓰이고 토큰은 정한 뒤 주소창과 요청의 주소에 없다", async ({
  page,
  browser,
}) => {
  const name = newAccountName();
  const address = await createAccount(page, name);
  expect(address).toContain(`${ADMIN_URL}/set-password#`);
  const token = new URL(address).hash.slice(1);
  expect(token).not.toBe("");

  // 링크는 로그인 없이 열린다. 쿠키가 따로 서는 다른 브라우저 창에서 연다.
  const guest = await browser.newContext({ timezoneId: "Asia/Seoul", locale: "ko-KR" });
  try {
    const link = await guest.newPage();
    const requested: string[] = [];
    link.on("request", (request) => requested.push(request.url()));

    await link.goto(address);
    await expect(link.getByRole("heading", { level: 1, name: "비밀번호 정하기" })).toBeVisible();
    // 주소의 # 뒤(토큰)는 읽은 즉시 주소창에서 지워진다.
    await expect.poll(() => new URL(link.url()).hash).toBe("");
    // 화면은 토큰으로 서버에서 읽어 오지 않는다. 계정 이름도 보이지 않는다.
    await expect(link.getByText(name)).toHaveCount(0);

    await setPassword(link, FIRST_PASSWORD);
    await expect(link).toHaveURL(`${ADMIN_URL}/login?notice=password-set`);
    // 정해도 로그인되지 않는다. 로그인 화면이 입력 칸과 함께 선다.
    await expect(link.getByLabel("계정 이름", { exact: true })).toBeVisible();

    // 토큰은 주소창에도, 서버로 간 어떤 요청의 주소에도 없다(본문에만 실려 갔다). 브라우저의 요청 주소에는 `#` 뒤가 실리지
    // 않으므로 첫 열기의 요청은 늘 지나고, 실제로 지키는 것은 비밀번호를 정하는 요청의 주소다. 그 요청이 목록에 든 것을 먼저 본다.
    expect(link.url()).not.toContain(token);
    expect(requested.filter((url) => url.endsWith("/api/v1/auth/set-password"))).toHaveLength(1);
    expect(requested.filter((url) => url.includes(token))).toEqual([]);

    // 같은 링크는 한 번만 쓰인다.
    await link.goto(address);
    await setPassword(link, "E2e-Second2!pass");
    await expect(
      link.getByRole("alert").filter({ hasText: "이 링크는 더 쓸 수 없습니다" }),
    ).toBeVisible();
    expect(requested.filter((url) => url.includes(token))).toEqual([]);

    // 정한 비밀번호로 로그인한다. 계정 자리에 이름과 단계가 보인다.
    await link.goto(`${ADMIN_URL}/login`);
    await logIn(link, name, FIRST_PASSWORD);
    await expect(link.getByLabel("계정 이름", { exact: true })).toHaveCount(0);
    await expect(accountButton(link)).toContainText(name);
    await expect(accountButton(link)).toContainText("관리자");
  } finally {
    await guest.close();
  }
});

test("관리자로 로그인한 계정의 탐색에는 계정이 없고 계정 주소를 열어도 볼 수 없다는 한 줄뿐이다", async ({
  page,
  browser,
}) => {
  const name = newAccountName();
  const address = await createAccount(page, name);

  const guest = await browser.newContext({ timezoneId: "Asia/Seoul", locale: "ko-KR" });
  try {
    const admin = await guest.newPage();
    await admin.goto(address);
    await setPassword(admin, FIRST_PASSWORD);
    await expect(admin).toHaveURL(`${ADMIN_URL}/login?notice=password-set`);
    await logIn(admin, name, FIRST_PASSWORD);
    await expect(accountButton(admin)).toContainText(name);

    // 탐색에는 대시보드가 있고 계정은 없다.
    const nav = admin.getByRole("navigation", { name: "관리자 페이지" });
    await expect(nav.getByRole("link", { name: "대시보드" })).toBeVisible();
    await expect(nav.getByRole("link", { name: "계정", exact: true })).toHaveCount(0);

    // 주소로 열어도 계정 목록은 없고 한 줄뿐이다.
    await admin.goto("/accounts");
    await expect(admin.getByText("이 계정으로는 볼 수 없습니다")).toBeVisible();
    await expect(admin.getByRole("table", { name: "운영자 계정" })).toHaveCount(0);

    // 계정 자리의 메뉴로 내 비밀번호 화면을 연다.
    await accountButton(admin).click();
    await admin.getByRole("menuitem", { name: "비밀번호 바꾸기" }).click();
    await expect(admin.getByRole("heading", { level: 1, name: "비밀번호 바꾸기" })).toBeVisible();
  } finally {
    await guest.close();
  }
});
