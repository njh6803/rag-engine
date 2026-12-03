// 검색 시험 화면의 장면(admin 14). 실제 서버, 작업자, 임베딩 서버 스텁, `next start` 로 띄운 관리자 페이지, 실제 중계를 지난다.
// 준비는 stack.ts 이다.
//
// 1. 검색 시험의 결과가 같은 질문의 MCP 검색 결과와 같다. 문서 식별자의 차례, 순위, 점수가 같고 질문은 주소에 남지 않는다.

import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, type Page, test } from "@playwright/test";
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
const FILE = "검색 시험용 문서.pdf";

// 수집이 끝나기를 기다리는 상한. documents.e2e.ts 와 같다.
const INGEST_MS = 45_000;

/** 문서 화면에서 표본 PDF 를 올리고 성공이 되기를 기다린다. 검색할 거리가 있어야 두 길을 견줄 수 있다. */
async function ingestSample(page: Page): Promise<void> {
  await page.goto("/documents");
  await logIn(page);
  await expect(page).toHaveURL(`${ADMIN_URL}/documents`);
  await page.getByRole("button", { name: "파일 올리기", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "파일 올리기" });
  await dialog
    .getByLabel("올릴 파일")
    .setInputFiles([{ name: FILE, mimeType: "application/pdf", buffer: readFileSync(SAMPLE_PDF) }]);
  await expect(dialog.getByText("올렸습니다. 차례가 오면 수집합니다.")).toHaveCount(1);
  await dialog.getByRole("button", { name: "닫기", exact: true }).click();
  await expect(dialog).toBeHidden();
  const row = page
    .getByRole("table", { name: "문서" })
    .getByRole("row")
    .filter({ hasText: FILE.replace(/\.pdf$/u, "") });
  await expect(row.getByText("성공", { exact: true })).toBeVisible({ timeout: INGEST_MS });
}

/** 로그인한 화면이 읽기 전용 인증 토큰을 발급해 그 원문을 낸다. 원문은 발급 응답에만 있다. */
async function issueReaderToken(page: Page): Promise<string> {
  const issued = await page.evaluate(async () => {
    const response = await fetch("/api/v1/admin/tokens", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ name: "e2e-search-reader", role: "reader" }),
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

test("검색 시험의 결과가 같은 질문의 MCP 검색 결과와 같다", async ({ page }) => {
  const crashes: string[] = [];
  page.on("pageerror", (error) => crashes.push(error.message));

  await ingestSample(page);
  const token = await issueReaderToken(page);
  // 비어서 조용히 초록이 되지 않게, MCP 쪽에 견줄 결과가 있는지 먼저 본다.
  const expected = await searchHits(token, SAMPLE_QUERY);
  expect(expected.length).toBeGreaterThan(0);

  await page
    .getByRole("navigation", { name: "관리자 페이지" })
    .getByRole("link", { name: "검색 시험", exact: true })
    .click();
  await expect(page).toHaveURL(`${ADMIN_URL}/search`);
  await expect(
    page.getByRole("heading", { level: 1, name: "검색 시험", exact: true }),
  ).toBeVisible();

  await page.getByRole("textbox", { name: "질문", exact: true }).fill(SAMPLE_QUERY);
  const submit = page.getByRole("button", { name: "검색", exact: true });
  // 지식베이스 목록을 읽어야 단추가 켜진다.
  await expect(submit).toBeEnabled();
  await submit.click();

  await expect(
    page.getByRole("heading", {
      name: new RegExp(`^결과 ${String(expected.length)}건, \\d+ms 걸림$`, "u"),
    }),
  ).toBeVisible();

  const cards = page.getByRole("article");
  await expect(cards).toHaveCount(expected.length);
  for (const [index, hit] of expected.entries()) {
    const card = cards.nth(index);
    // 같은 순서, 같은 순위, 같은 문서.
    await expect(card.getByText(`${String(hit.rank)}위`, { exact: true })).toBeVisible();
    await expect(card.getByRole("link").first()).toHaveAttribute(
      "href",
      `/documents/${hit.documentId}`,
    );
    await expect(card.getByText(hit.key, { exact: true })).toBeVisible();
    // 점수는 화면이 소수 둘째 자리(0.1 미만은 셋째 자리)로 줄여 보이므로 줄인 만큼의 오차 안에서 같다.
    const shown = (await card.getByText(/^점수 /u).innerText()).replace("점수 ", "");
    expect(Math.abs(Number(shown) - hit.score)).toBeLessThanOrEqual(0.0051);
  }

  // 질문은 주소에 남지 않는다.
  expect(new URL(page.url()).search).toBe("");
  expect(page.url()).not.toContain(encodeURIComponent(SAMPLE_QUERY));
  expect(crashes).toEqual([]);
});
