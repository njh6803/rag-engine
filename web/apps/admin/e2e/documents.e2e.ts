// 문서 화면의 장면 셋(admin 15, 16). 실제 서버, 작업자, 임베딩 서버 스텁, `next start` 로 띄운 관리자 페이지, 실제 중계를 지난다.
// 준비는 stack.ts 이고 임베딩 스텁은 요청마다 잠깐 기다려 올린 문서가 "대기"나 "수집 중"으로 머무는 시간을 만든다.
//
// 1. 표본 PDF 를 올리면 목록에 대기나 수집 중으로 나타나고 성공으로 바뀐다.
// 2. 올린 문서를 지우면 그 문서의 조각이 MCP 검색 도구의 결과에서 사라지고, 지우지 않은 문서의 조각은 남는다.
// 3. 성공한 문서의 제목을 눌러 문서 화면을 열면 조각 목록과 파싱 결과가 나란히 서고, 조각을 고르면 그 자리가 칠해진다.

import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, type Locator, type Page, test } from "@playwright/test";
import { ADMIN_URL } from "./env";
import { isRecord, searchHits } from "./mcp";
import { logIn } from "./screen";

// e2e 폴더에서 저장소 뿌리까지 네 칸 위다(e2e, admin, apps, web).
const SAMPLE_PDF = join(
  import.meta.dirname,
  "..",
  "..",
  "..",
  "..",
  "tests",
  "fixtures",
  "small_text.pdf",
);
const SAMPLE_QUERY = "연차휴가";
const PDF = "application/pdf";

// 수집이 끝나기를 기다리는 상한. 스텁의 기다림(2초)과 작업자가 일을 집어 가는 간격, 다시 읽는 간격(5초)이 겹친다.
const INGEST_MS = 45_000;

function samplePdf(name: string): { name: string; mimeType: string; buffer: Buffer } {
  return { name, mimeType: PDF, buffer: readFileSync(SAMPLE_PDF) };
}

/** 로그인해서 문서 화면을 연다. 로그인하지 않았으면 로그인 화면을 지나 그 주소로 돌아온다. */
async function openDocuments(page: Page): Promise<void> {
  await page.goto("/documents");
  await logIn(page);
  await expect(page).toHaveURL(`${ADMIN_URL}/documents`);
  await expect(page.getByRole("heading", { level: 1, name: "문서", exact: true })).toBeVisible();
}

/** 올리기 창을 열어 파일을 골라 보내고, 파일마다 "올렸습니다"가 보이면 창을 닫는다. */
async function uploadFiles(
  page: Page,
  files: readonly { name: string; mimeType: string; buffer: Buffer }[],
): Promise<void> {
  await page.getByRole("button", { name: "파일 올리기", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "파일 올리기" });
  await dialog.getByLabel("올릴 파일").setInputFiles([...files]);
  await expect(dialog.getByText("올렸습니다. 차례가 오면 수집합니다.")).toHaveCount(files.length);
  await dialog.getByRole("button", { name: "닫기", exact: true }).click();
  await expect(dialog).toBeHidden();
}

/**
 * 문서의 제목. 서버는 올린 파일 이름(문서 키)에서 확장자를 뺀 것을 제목으로 정한다. 목록의 글과 지우기 단추의 이름은 이 제목이고,
 * 검색 결과의 `key` 는 파일 이름 그대로다.
 */
function titleOf(file: string): string {
  return file.replace(/\.pdf$/u, "");
}

/** 목록에서 그 파일의 줄. */
function rowOf(page: Page, file: string): Locator {
  return page
    .getByRole("table", { name: "문서" })
    .getByRole("row")
    .filter({ hasText: titleOf(file) });
}

/** 줄의 상태 배지. 정확히 그 글자인 것만 잡는다. */
function statusIn(row: Locator, text: string): Locator {
  return row.getByText(text, { exact: true });
}

test("표본 PDF 를 올리면 목록에 대기나 수집 중으로 나타나고 성공으로 바뀐다", async ({ page }) => {
  const crashes: string[] = [];
  page.on("pageerror", (error) => crashes.push(error.message));
  const file = "점검 일지.pdf";

  await openDocuments(page);
  await uploadFiles(page, [samplePdf(file)]);

  // 올린 직후에는 아직 끝나지 않았다. 대기이거나 작업자가 집어 간 뒤의 수집 중이다.
  const row = rowOf(page, file);
  await expect(statusIn(row, "대기").or(statusIn(row, "수집 중"))).toBeVisible();
  // 끝나면 성공이다. 화면이 5초마다 다시 읽어 바뀐 상태를 가져온다.
  await expect(statusIn(row, "성공")).toBeVisible({ timeout: INGEST_MS });
  expect(crashes).toEqual([]);
});

test("올린 문서를 지우면 그 문서의 조각이 MCP 검색 결과에서 사라지고, 지우지 않은 문서의 조각은 남는다", async ({
  page,
}) => {
  const kept = "남길 문서.pdf";
  const removed = "지울 문서.pdf";

  await openDocuments(page);
  await uploadFiles(page, [samplePdf(kept), samplePdf(removed)]);
  await expect(statusIn(rowOf(page, kept), "성공")).toBeVisible({ timeout: INGEST_MS });
  await expect(statusIn(rowOf(page, removed), "성공")).toBeVisible({ timeout: INGEST_MS });

  // 검색 도구는 인증 토큰만 받는다. 로그인한 화면에서 읽기 전용 토큰을 하나 발급한다(같은 출처 요청이라 요청 출처 검사를 지난다).
  const token = await issueReaderToken(page);

  // 지우기 전에는 두 문서의 조각이 모두 나온다. 비어서 조용히 초록이 되지 않게 먼저 본다.
  const before = (await searchHits(token, SAMPLE_QUERY)).map((hit) => hit.key);
  expect(before).toContain(kept);
  expect(before).toContain(removed);

  await page.getByRole("button", { name: `지우기 ${titleOf(removed)}`, exact: true }).click();
  const confirm = page.getByRole("dialog", { name: `${titleOf(removed)} 문서를 지웁니다` });
  await confirm.getByRole("button", { name: "지우기", exact: true }).click();
  await expect(confirm).toBeHidden();
  await expect(rowOf(page, removed)).toHaveCount(0);
  await expect(rowOf(page, kept)).toHaveCount(1);

  // 지운 문서의 조각은 검색에 나오지 않고, 지우지 않은 문서의 조각은 그대로 나온다.
  await expect
    .poll(async () => (await searchHits(token, SAMPLE_QUERY)).some((hit) => hit.key === removed), {
      timeout: 15_000,
    })
    .toBe(false);
  const after = (await searchHits(token, SAMPLE_QUERY)).map((hit) => hit.key);
  expect(after).toContain(kept);
});

test("문서의 조각 목록과 파싱 결과를 열고, 조각을 고르면 파싱 결과에서 그 자리가 칠해진다", async ({
  page,
}) => {
  const crashes: string[] = [];
  page.on("pageerror", (error) => crashes.push(error.message));
  const file = "조각 보기.pdf";

  await openDocuments(page);
  await uploadFiles(page, [samplePdf(file)]);
  const row = rowOf(page, file);
  await expect(statusIn(row, "성공")).toBeVisible({ timeout: INGEST_MS });

  // 목록의 제목 링크로 문서 화면을 연다. 주소는 문서 식별자다.
  await row.getByRole("link", { name: titleOf(file), exact: true }).click();
  await expect(page).toHaveURL(/\/documents\/[0-9a-f-]{36}$/u);
  await expect(
    page.getByRole("heading", { level: 1, name: titleOf(file), exact: true }),
  ).toBeVisible();
  await expect(page.getByText("성공", { exact: true })).toBeVisible();

  // 오른쪽에 조각 목록이, 왼쪽에 파서가 낸 파싱 결과가 나란히 선다. 비어서 조용히 초록이 되지 않게 둘 다 본다.
  const options = page.getByRole("listbox", { name: "조각" }).getByRole("option");
  await expect(options.first()).toBeVisible();
  const panel = page.getByRole("tabpanel", { name: "파싱 결과" });
  await expect(panel.locator("p").first()).toBeVisible();
  await expect(panel.locator('[aria-current="location"]')).toHaveCount(0);

  // 조각을 고르면 그 조각이 덮는 블록이 칠해지고 조각 번호 표지가 붙는다.
  await options.first().click();
  await expect(options.first()).toHaveAttribute("aria-selected", "true");
  await expect(panel.locator('[aria-current="location"]').first()).toBeVisible();
  await expect(panel.getByText("조각 1", { exact: true })).toBeVisible();
  expect(crashes).toEqual([]);
});

/** 로그인한 화면이 읽기 전용 인증 토큰을 발급해 그 원문을 낸다. 원문은 발급 응답에만 있다. */
async function issueReaderToken(page: Page): Promise<string> {
  const issued = await page.evaluate(async () => {
    const response = await fetch("/api/v1/admin/tokens", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ name: "e2e-reader", role: "reader" }),
    });
    const body: unknown = await response.json();
    return { status: response.status, body };
  });
  expect(issued.status).toBe(201);
  if (!isRecord(issued.body) || typeof issued.body.token !== "string") {
    throw new Error("토큰 발급 응답에 token 이 없다");
  }
  return issued.body.token;
}
