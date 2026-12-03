// 기능 admin 의 수락 장면 하나. 로그인하지 않은 브라우저가 관리자 페이지를 열어 로그인부터 문서를 지운 뒤 그 조각이 검색에 나오지
// 않는 것까지를 한 번에 이어 밟는다(admin 명세 "Testing Decisions" ④와 ⑤, 기능 계획의 수락).
//
// 이 파일은 시험이 아니라 시험이 부르는 걸음이다. 프로세스로 띄운 스택(④, `acceptance.e2e.ts`)과 단독 compose 의 관리 포트(⑤,
// `installed/acceptance.installed.ts`)가 같은 걸음을 밟고, 달라지는 것(주소, 계정, MCP 서버, 기다리는 시간)만 `AcceptanceTarget` 으로
// 받는다. 화면마다의 장면(문서, 원천, 검색 시험, 원본 탭, 계정)은 따로 시험이 있고, 여기서는 한 사람이 이어서 쓰는 길만 본다.
//
// 걸음은 여덟이다.
// 1. 로그인하지 않은 브라우저는 로그인 화면으로 가고, 링크로 비밀번호를 정하는 화면은 그대로 열리며, 공개 넷 밖의 API 는 거부된다.
// 2. 로그인하면 처음 열려던 주소로 돌아오고, 로그인 전에 200으로 답한 API 는 공개 넷뿐이다.
// 3. 표본 문서를 올리면 대기나 수집 중으로 나타났다가 성공으로 바뀐다.
// 4. 문서를 열면 조각 목록과 파싱 결과가 나란히 서고, 조각을 고르면 그 자리가 칠해진다.
// 5. 폴더를 골라 원천을 만들고 지금 동기화하면 동기화 기록이 생긴다.
// 6. 검색 시험의 결과가 같은 질문의 MCP 검색 결과와 같다.
// 7. 문서를 지운다.
// 8. 지운 문서의 조각은 MCP 검색에 나오지 않는다.

import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, type Locator, type Page, test } from "@playwright/test";
import { isRecord, type McpTarget, searchHits } from "./mcp";
import { expectFrame, logIn, PUBLIC_API, apiKey, recordUnauthenticatedApi } from "./screen";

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
const FILE = "수락 장면 문서.pdf";
const TITLE = "수락 장면 문서";

/** 걸음이 달라지는 값. */
export interface AcceptanceTarget {
  /** 브라우저가 여는 출처(끝에 빗금 없음). */
  readonly origin: string;
  readonly account: { readonly name: string; readonly password: string };
  /** 같은 질문을 MCP 로 묻는 길. */
  readonly mcp: McpTarget;
  /** 원천으로 고를 서버 폴더의 이름. 폴더 목록에 있고 안이 비어도 된다. */
  readonly sourceFolder: string;
  /** 만들 원천의 이름. 설치에 이미 있는 이름이면 안 된다. */
  readonly sourceName: string;
  /** 올린 문서가 성공이 되기를 기다리는 상한(밀리초). */
  readonly ingestMs: number;
}

function rowOf(page: Page): Locator {
  return page.getByRole("table", { name: "문서" }).getByRole("row").filter({ hasText: TITLE });
}

function statusIn(row: Locator, text: string): Locator {
  return row.getByText(text, { exact: true });
}

/** 로그인한 화면이 읽기 전용 인증 토큰을 발급해 그 원문을 낸다. 원문은 발급 응답에만 있다. */
async function issueReaderToken(page: Page): Promise<string> {
  const issued = await page.evaluate(async () => {
    const response = await fetch("/api/v1/admin/tokens", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ name: "e2e-acceptance-reader", role: "reader" }),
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

export async function walkAcceptance(page: Page, target: AcceptanceTarget): Promise<void> {
  const crashes: string[] = [];
  page.on("pageerror", (error) => crashes.push(error.message));
  const api = recordUnauthenticatedApi(page);

  await test.step("로그인하지 않은 브라우저는 로그인 화면과 링크로 비밀번호를 정하는 화면만 본다", async () => {
    await page.goto("/documents");
    await expect(page).toHaveURL(
      (url) => url.pathname === "/login" && url.searchParams.get("next") === "/documents",
    );
    await expect(
      page.getByRole("heading", { level: 1, name: "로그인", exact: true }),
    ).toBeVisible();

    // 링크로 비밀번호를 정하는 화면은 로그인 없이 열린다.
    await page.goto("/set-password");
    await expect(page).toHaveURL(`${target.origin}/set-password`);
    await expect(
      page.getByRole("heading", { level: 1, name: "비밀번호 정하기", exact: true }),
    ).toBeVisible();

    // 공개 넷 밖의 API 는 로그인 없이는 거부된다. 브라우저 안에서 부른다. `page.request` 는 브라우저의 이름 풀이(설치본 시험이
    // 주는 `--host-resolver-rules`)를 따르지 않는다.
    const guarded = await page.evaluate(async () => {
      const response = await fetch("/api/v1/admin/documents?limit=1");
      return response.status;
    });
    expect(guarded).toBe(401);
  });

  await test.step("로그인하면 처음 열려던 주소로 돌아온다", async () => {
    await page.goto("/documents");
    await logIn(page, target.account.name, target.account.password);
    await expect(page).toHaveURL(`${target.origin}/documents`);
    await expect(page.getByRole("heading", { level: 1, name: "문서", exact: true })).toBeVisible();
    await expectFrame(page);

    // 로그인 전의 요청 기록. 200대 응답은 공개 경로의 것뿐이다. 비어서 조용히 초록이 되지 않게 첫 계정 확인을 읽었는지도 본다.
    const succeeded = api.received.filter((response) => response.ok()).map(apiKey);
    expect(succeeded).toContain("GET /api/v1/auth/setup");
    expect(succeeded.filter((key) => !PUBLIC_API.has(key))).toEqual([]);
  });

  await test.step("표본 문서를 올리면 대기나 수집 중으로 나타났다가 성공으로 바뀐다", async () => {
    await page.getByRole("button", { name: "파일 올리기", exact: true }).click();
    const dialog = page.getByRole("dialog", { name: "파일 올리기" });
    await dialog
      .getByLabel("올릴 파일")
      .setInputFiles([
        { name: FILE, mimeType: "application/pdf", buffer: readFileSync(SAMPLE_PDF) },
      ]);
    await expect(dialog.getByText("올렸습니다. 차례가 오면 수집합니다.")).toHaveCount(1);
    await dialog.getByRole("button", { name: "닫기", exact: true }).click();
    await expect(dialog).toBeHidden();

    // 올린 직후에는 아직 끝나지 않았다. 느린 임베딩 서버에서만 이 단언이 잡히므로, 이미 성공이어도 지나간다.
    const row = rowOf(page);
    await expect(
      statusIn(row, "대기").or(statusIn(row, "수집 중")).or(statusIn(row, "성공")),
    ).toBeVisible();
    await expect(statusIn(row, "성공")).toBeVisible({ timeout: target.ingestMs });
  });

  await test.step("문서를 열면 조각 목록과 파싱 결과가 나란히 서고, 조각을 고르면 그 자리가 칠해진다", async () => {
    await rowOf(page).getByRole("link", { name: TITLE, exact: true }).click();
    await expect(page).toHaveURL(/\/documents\/[0-9a-f-]{36}$/u);
    await expect(page.getByRole("heading", { level: 1, name: TITLE, exact: true })).toBeVisible();

    const options = page.getByRole("listbox", { name: "조각" }).getByRole("option");
    await expect(options.first()).toBeVisible();
    const panel = page.getByRole("tabpanel", { name: "파싱 결과" });
    await expect(panel.locator("p").first()).toBeVisible();
    await options.first().click();
    await expect(options.first()).toHaveAttribute("aria-selected", "true");
    await expect(panel.locator('[aria-current="location"]').first()).toBeVisible();
  });

  await test.step("폴더를 골라 원천을 만들고 지금 동기화하면 동기화 기록이 생긴다", async () => {
    await page
      .getByRole("navigation", { name: "관리자 페이지" })
      .getByRole("link", { name: "원천" })
      .click();
    await expect(page).toHaveURL(/\/sources$/);
    await page.getByRole("link", { name: "원천 만들기" }).click();
    await expect(page).toHaveURL(/\/new-source$/);
    await page.getByRole("textbox", { name: "이름" }).fill(target.sourceName);
    await page.getByRole("button", { name: target.sourceFolder, exact: true }).click();
    await expect(page.getByText(`고른 폴더 ${target.sourceFolder}`)).toBeVisible();
    await page.getByRole("button", { name: "만들기" }).click();

    await expect(page).toHaveURL(new RegExp(`/sources/${target.sourceName}$`));
    await expect(page.getByText("아직 동기화한 적이 없습니다.")).toBeVisible();
    await page.getByRole("button", { name: "지금 동기화" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "동기화 시작" }).click();
    const history = page.getByRole("table", { name: "동기화 기록" });
    await expect(history).toBeVisible();
    await expect(history.getByRole("row").filter({ hasText: "손으로" })).toHaveCount(1);
  });

  const token = await issueReaderToken(page);

  await test.step("검색 시험의 결과가 같은 질문의 MCP 검색 결과와 같다", async () => {
    // 비어서 조용히 초록이 되지 않게, MCP 쪽에 견줄 결과가 있고 우리 문서가 들어 있는지 먼저 본다.
    const expected = await searchHits(token, SAMPLE_QUERY, target.mcp);
    expect(expected.map((hit) => hit.key)).toContain(FILE);

    await page
      .getByRole("navigation", { name: "관리자 페이지" })
      .getByRole("link", { name: "검색 시험", exact: true })
      .click();
    await expect(page).toHaveURL(`${target.origin}/search`);
    await page.getByRole("textbox", { name: "질문", exact: true }).fill(SAMPLE_QUERY);
    const submit = page.getByRole("button", { name: "검색", exact: true });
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
  });

  await test.step("문서를 지운다", async () => {
    await page.goto("/documents");
    await expect(rowOf(page)).toHaveCount(1);
    await page.getByRole("button", { name: `지우기 ${TITLE}`, exact: true }).click();
    const confirm = page.getByRole("dialog", { name: `${TITLE} 문서를 지웁니다` });
    await confirm.getByRole("button", { name: "지우기", exact: true }).click();
    await expect(confirm).toBeHidden();
    await expect(rowOf(page)).toHaveCount(0);
  });

  await test.step("지운 문서의 조각은 검색에 나오지 않는다", async () => {
    await expect
      .poll(
        async () => {
          // 한 번의 호출 실패(5xx, 시간 초과)가 걸음을 끝내지 않고 다음 시도로 넘어가게 하되, 실패를 지워졌다는 뜻으로
          // 읽지 않는다. 호출이 성공해서 그 결과에 문서가 없을 때만 "지워짐"이고, 시간 안에 그렇게 되지 않으면 걸음이 실패한다.
          try {
            const keys = (await searchHits(token, SAMPLE_QUERY, target.mcp)).map((hit) => hit.key);
            return keys.includes(FILE) ? "아직 검색에 나온다" : "지워짐";
          } catch {
            return "검색 호출 실패";
          }
        },
        { timeout: 15_000 },
      )
      .toBe("지워짐");
  });

  expect(crashes).toEqual([]);
}
