// 문서 화면의 "원본" 탭의 장면 다섯(admin 18). 실제 서버, 작업자, 임베딩 서버 스텁, `next start` 로 띄운 관리자 페이지, 실제 중계를 지난다.
//
// 1. PDF 의 원본 탭에 뷰어가 뜨고, 조각을 고르면 그 조각이 나온 쪽으로 넘어간다(뷰어가 주소의 `#page=N` 을 따라간다).
// 2. 원본 내려받기를 누르면 올린 파일 그대로가 받아진다.
// 3. 열면 알림 창을 띄우는 스크립트가 든 PDF 를 올려 원본 탭을 열어도 알림 창이 뜨지 않는다.
// 4. 뷰어 주소의 `file=` 에 다른 출처의 주소나 원본 경로 밖의 주소를 넣어 열면 그 파일을 읽지 않는다.
// 5. 뷰어 파일의 응답에 정한 정책이 있고, 앱의 화면에는 뷰어의 정책이 붙지 않는다.
//
// 시험 파일 `three_articles.pdf` 는 조(제1조 휴가, 제2조 출장, 제3조 보안)마다 한 쪽씩인 3쪽짜리다. 만드는 코드는
// `tests/support/three_articles.py` 이고, 파일이 그 코드와 같은지는 `tests/adapters/test_three_articles_fixture.py` 가 본다.
// 쪽마다 10줄짜리 문단 넷이라 쪽 하나가 조각 한도(512 토큰)의 대부분을 채운다. 그래서 파서가 낸 조각이 쪽 경계에서 끊겨, 2쪽과 3쪽에서
// 시작하는 조각이 하나씩 서고 1쪽에서 시작하는 조각은 둘이다(조각이 몇 개인지는 세지 않고 "2쪽"과 "3쪽"이 적힌 줄을 찾아 누른다).

import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, type FrameLocator, type Locator, type Page, test } from "@playwright/test";
import { VIEWER_POLICY } from "../next.config.ts";
import { ADMIN_URL } from "./env";
import { logIn } from "./screen";

const FIXTURES = join(import.meta.dirname, "..", "..", "..", "..", "tests", "fixtures");
const ARTICLES = readFileSync(join(FIXTURES, "three_articles.pdf"));
const PDF = "application/pdf";
/** 어느 문서도 아닌 식별자. 가드는 경로의 꼴만 보므로 서버에 없는 문서여도 뷰어가 열린다. */
const NO_DOCUMENT = "0190f2c1-0000-7000-8000-0000000000aa";
const INGEST_MS = 45_000;
const VIEWER_MS = 30_000;

/** 열면 알림 창을 띄우는 스크립트가 든 한 쪽짜리 PDF. 목록 파일 없이도 pdf.js 가 읽는다(오프셋은 아래에서 센다). */
function scriptedPdf(script: string): Buffer {
  const objects = [
    "<< /Type /Catalog /Pages 2 0 R /OpenAction 6 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
    "<< /Length 40 >>\nstream\nBT /F1 18 Tf 40 90 Td (SCRIPT PDF) Tj ET\nendstream",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    `<< /S /JavaScript /JS (${script}) >>`,
  ];
  let body = "%PDF-1.7\n";
  const offsets: number[] = [];
  objects.forEach((object, index) => {
    offsets.push(Buffer.byteLength(body));
    body += `${String(index + 1)} 0 obj\n${object}\nendobj\n`;
  });
  const xref = Buffer.byteLength(body);
  body += `xref\n0 ${String(objects.length + 1)}\n0000000000 65535 f \n`;
  for (const offset of offsets) {
    body += `${String(offset).padStart(10, "0")} 00000 n \n`;
  }
  body += `trailer\n<< /Size ${String(objects.length + 1)} /Root 1 0 R >>\nstartxref\n${String(xref)}\n%%EOF\n`;
  return Buffer.from(body, "latin1");
}

function titleOf(file: string): string {
  return file.replace(/\.pdf$/u, "");
}

/** 로그인해서 문서 목록을 연다. */
async function openDocuments(page: Page): Promise<void> {
  await page.goto("/documents");
  await logIn(page);
  await expect(page).toHaveURL(`${ADMIN_URL}/documents`);
  await expect(page.getByRole("heading", { level: 1, name: "문서", exact: true })).toBeVisible();
}

async function upload(page: Page, name: string, buffer: Buffer): Promise<Locator> {
  await page.getByRole("button", { name: "파일 올리기", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "파일 올리기" });
  await dialog.getByLabel("올릴 파일").setInputFiles([{ name, mimeType: PDF, buffer }]);
  await expect(dialog.getByText("올렸습니다. 차례가 오면 수집합니다.")).toHaveCount(1);
  await dialog.getByRole("button", { name: "닫기", exact: true }).click();
  await expect(dialog).toBeHidden();
  return page
    .getByRole("table", { name: "문서" })
    .getByRole("row")
    .filter({ hasText: titleOf(name) });
}

/** 올린 문서의 줄에서 문서 화면을 연다. */
async function openDocument(page: Page, row: Locator, name: string): Promise<void> {
  await row.getByRole("link", { name: titleOf(name), exact: true }).click();
  await expect(page).toHaveURL(/\/documents\/[0-9a-f-]{36}$/u);
  await expect(
    page.getByRole("heading", { level: 1, name: titleOf(name), exact: true }),
  ).toBeVisible();
}

async function openOriginalTab(page: Page): Promise<FrameLocator> {
  await page.getByRole("tab", { name: "원본", exact: true }).click();
  return page.frameLocator('iframe[title="원본 PDF"]');
}

/**
 * 뷰어가 문서를 읽었는지. 뷰어는 쪽 수를 "/ 3" 으로 쓰되 숫자 앞뒤에 보이지 않는 방향 표시 문자(U+2068, U+2069)를
 * 끼우므로, 그 문자를 허용하는 식으로 맞춘다.
 */
async function expectViewerLoaded(viewer: FrameLocator, pages: number): Promise<void> {
  await expect(viewer.locator("#numPages")).toHaveText(
    new RegExp(`^/\\s*\\u2068?${String(pages)}\\u2069?$`, "u"),
    { timeout: VIEWER_MS },
  );
}

test("PDF 의 원본 탭에 뷰어가 뜨고, 조각을 고르면 그 조각이 나온 쪽으로 넘어간다", async ({
  page,
}) => {
  const crashes: string[] = [];
  page.on("pageerror", (error) => crashes.push(error.message));
  const file = "조항 보기.pdf";
  await openDocuments(page);
  const row = await upload(page, file, ARTICLES);
  await expect(row.getByText("성공", { exact: true })).toBeVisible({ timeout: INGEST_MS });
  await openDocument(page, row, file);

  const options = page.getByRole("listbox", { name: "조각" }).getByRole("option");
  // 조각 목록의 줄마다 그 조각이 나온 쪽("2쪽")이 적힌다. 쪽 번호로 줄을 찾는다.
  const onPage2 = options.filter({ hasText: "2쪽" });
  const onPage3 = options.filter({ hasText: "3쪽" });
  await expect(onPage2).toHaveCount(1);
  await expect(onPage3).toHaveCount(1);
  const viewer = await openOriginalTab(page);
  await expectViewerLoaded(viewer, 3);
  await expect(viewer.locator("#pageNumber")).toHaveValue("1");

  await onPage3.click();
  await expect(viewer.locator("#pageNumber")).toHaveValue("3");
  await onPage2.click();
  await expect(viewer.locator("#pageNumber")).toHaveValue("2");
  // 같은 조각을, 뷰어에서 쪽을 직접 넘긴 뒤에 다시 눌러도 그 쪽으로 돌아간다.
  await viewer.locator("#pageNumber").fill("3");
  await viewer.locator("#pageNumber").press("Enter");
  await expect(viewer.locator("#pageNumber")).toHaveValue("3");
  await onPage2.click();
  await expect(viewer.locator("#pageNumber")).toHaveValue("2");
  expect(crashes).toEqual([]);
});

test("원본 내려받기를 누르면 올린 파일 그대로가 받아진다", async ({ page }) => {
  const file = "내려받기.pdf";
  await openDocuments(page);
  const row = await upload(page, file, ARTICLES);
  await expect(row.getByText("성공", { exact: true })).toBeVisible({ timeout: INGEST_MS });
  await openDocument(page, row, file);
  const viewer = await openOriginalTab(page);
  await expectViewerLoaded(viewer, 3);

  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("link", { name: "원본 내려받기", exact: true }).click(),
  ]);

  expect(download.suggestedFilename()).toBe(file);
  const path = await download.path();
  expect(readFileSync(path).equals(ARTICLES)).toBe(true);
});

test("열면 알림 창을 띄우는 스크립트가 든 PDF 의 원본 탭을 열어도 알림 창이 뜨지 않는다", async ({
  page,
}) => {
  const dialogs: string[] = [];
  page.on("dialog", (dialog) => {
    dialogs.push(dialog.message());
    void dialog.dismiss();
  });
  const file = "스크립트가 든 문서.pdf";
  await openDocuments(page);
  const row = await upload(page, file, scriptedPdf("app.alert('XSS-RAN');"));
  await expect(
    row
      .getByText("성공", { exact: true })
      .or(row.getByText("건너뜀", { exact: true }))
      .or(row.getByText("실패", { exact: true })),
  ).toBeVisible({ timeout: INGEST_MS });
  await openDocument(page, row, file);

  const viewer = await openOriginalTab(page);
  await expectViewerLoaded(viewer, 1);
  // 뷰어가 문서를 열고 문서의 열기 동작을 돌렸을 시간을 준다. 알림 창이 뜬다면 이 안에 뜬다.
  await page.waitForTimeout(3_000);

  expect(dialogs).toEqual([]);
});

test("뷰어 주소의 file 에 다른 출처의 주소나 원본 경로 밖의 주소를 넣어 열면 그 파일을 읽지 않는다", async ({
  page,
}) => {
  const asked: string[] = [];
  page.on("request", (request) => asked.push(request.url()));
  await openDocuments(page);
  // 앱 화면이 로그인하며 부른 요청은 빼고, 이 아래에서 뷰어 주소를 연 뒤의 요청만 본다.
  asked.length = 0;

  const original = encodeURIComponent(`/api/v1/admin/documents/${NO_DOCUMENT}/original`);
  const queries = [
    "https://other-origin.invalid/secret.pdf",
    "/api/v1/auth/me",
    "/api/v1/admin/tokens",
    "viewer.html",
  ].map((target) => `file=${encodeURIComponent(target)}`);
  // pdf.js 는 질의의 키를 소문자로 접고 마지막 값을 쓰므로, 원본 경로 뒤에 대문자 키로 다른 경로를 더한 주소도 막혀야 한다.
  queries.push(`file=${original}&FILE=${encodeURIComponent("/api/v1/auth/me")}`);
  for (const query of queries) {
    // 가드가 읽기를 멈추면(`window.stop()`) load 이벤트가 오지 않으므로 응답을 받은 시점까지만 기다린다.
    await page.goto(`/pdfjs/web/viewer.html?${query}`, { waitUntil: "commit" });
    // 뷰어가 열렸다면 `#viewerContainer` 가 서고 문서를 읽는다. 가드가 막았으면 문서 본문이 비어 있다.
    await page.waitForTimeout(1_500);
    await expect(page.locator("body *")).toHaveCount(0);
    await expect(page.locator("#viewerContainer")).toHaveCount(0);
  }
  await page.goto("/pdfjs/web/viewer.html", { waitUntil: "commit" });
  await page.waitForTimeout(1_500);
  await expect(page.locator("#viewerContainer")).toHaveCount(0);

  // 뷰어 주소 자체에 그 글이 들어 있으므로, 요청이 간 곳(호스트)으로 판정한다.
  expect(asked.filter((url) => new URL(url).hostname === "other-origin.invalid")).toEqual([]);
  expect(asked.filter((url) => /\/api\/v1\/(auth\/me|admin\/tokens)(\?|$)/u.test(url))).toEqual([]);
});

test("뷰어 파일의 응답에 정한 정책이 있고 앱의 화면에는 뷰어의 정책이 붙지 않는다", async ({
  page,
}) => {
  await openDocuments(page);

  for (const path of ["/pdfjs/web/viewer.html", "/pdfjs/build/pdf.mjs", "/pdfjs/web/guard.js"]) {
    const response = await page.request.get(path);
    expect(response.status(), path).toBe(200);
    expect(response.headers()["content-security-policy"], path).toBe(VIEWER_POLICY);
    expect(response.headers()["x-content-type-options"], path).toBe("nosniff");
  }
  const viewerPage = await (await page.request.get("/pdfjs/web/viewer.html")).text();
  expect(viewerPage).toContain('<script src="guard.js"></script>');
  const app = await page.request.get("/documents");
  expect(app.headers()["content-security-policy"]).toBe("frame-ancestors 'self'");
});
