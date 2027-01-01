// 기능 group-kb 의 수락 장면 하나(group-kb 명세 "브라우저 장면", 기능 계획의 수락 문장). 그룹과 지식베이스를 화면에서 생성해 그
// 그룹으로 올린 문서를 새 지식베이스에서 검색하고, 이름을 수정해도 같은 UUID 로 검색되며, 화면에서 고친 설정이 준비 명령을 다시
// 돌린 뒤에도 남고, 어긋나는 변경과 지울 수 없는 것의 삭제가 거부되는 것까지를 한 번에 밟는다. 실제 서버와 작업자와 데이터베이스,
// 임베딩과 리랭커 서버 스텁, `next start` 로 띄운 관리자 페이지, 실제 중계를 지난다(준비는 stack.ts). 화면마다의 상태는 사진
// 비교와 화면 단위 시험이 본다.
//
// 걸음은 여섯이다.
// 1. 그룹과 지식베이스를 화면에서 생성하고, 그 지식베이스에 그 그룹을 넣는다.
// 2. 그 그룹을 골라 문서를 올리고, 새 지식베이스의 UUID 로 MCP 검색에서 조각을 받는다. 기본 지식베이스의 검색에는 없다.
// 3. 지식베이스 이름을 수정해도 같은 UUID 로 같은 조각을 받고, 화면의 주소는 그대로다.
// 4. 기본 지식베이스의 청킹과 최소 점수를 화면에서 고치고, 준비 명령을 다시 돌려도 그 값이 남는다.
// 5. 최소 점수가 있는 채 리랭커 사용을 끄는 저장은 화면이 거부하고, 직접 보낸 요청도 422 다.
// 6. 문서가 든 그룹, 기본 그룹, 기본 지식베이스는 삭제할 수 없고, 직접 보낸 요청도 409 다. 그룹 화면과 거부 창의 "문서
//    목록에서 보기"를 눌러 넘어가면 그 그룹으로 거른 문서 목록이다. 화면 단위 시험은 주소를 먼저 바꾸고 화면을 그려, 링크를
//    눌러 넘어가는 이 길을 지나지 않는다.
//
// 뒤의 장면이 같은 서버를 쓰므로 끝에(실패해도) 기본 지식베이스의 설정을 되돌리고 이 장면이 만든 지식베이스를 삭제한다.

import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, type Locator, type Page, test } from "@playwright/test";
import { ADMIN_URL } from "./env";
import { isRecord, LOCAL_MCP, type SearchHit, searchHits } from "./mcp";
import { expectFrame, logIn } from "./screen";
import { rerunMigrate } from "./stack";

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
const GROUP = "장면 설비팀";
const KNOWLEDGE_BASE = "장면 설비 지식";
const RENAMED = "장면 설비 지식 새 이름";
const FILE = "그룹 장면 문서.pdf";
const TITLE = "그룹 장면 문서";
const INGEST_MS = 45_000;
const UUID = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/u;
/** 화면에서 고치는 값. 설정 파일 자리의 값(stack.ts `serverEnv`: 512, 64, 0)과 모두 다르다. */
const CHANGED = { maxTokens: "400", overlapTokens: "40", minScore: "0.05" } as const;
const MIN_SCORE_NEEDS_RERANKER =
  "최소 점수 기본값이 있는 지식베이스는 리랭커를 끌 수 없습니다. 최소 점수 기본값을 비우거나 리랭커를 켜 두세요.";

/** 되돌릴 것. 걸음이 중간에 실패해도 `afterEach` 가 읽어 뒤의 장면을 지킨다. */
interface Leftover {
  knowledgeBaseId: string | null;
  defaultSettings: { readonly id: string; readonly body: object } | null;
}

const leftover: Leftover = { knowledgeBaseId: null, defaultSettings: null };

/** 화면 머리의 UUID 복사 단추가 보이는 값. */
async function shownUuid(page: Page, heading: string): Promise<string> {
  const header = page
    .locator("header")
    .filter({ has: page.getByRole("heading", { level: 1, name: heading, exact: true }) });
  await expect(header.getByRole("button", { name: "UUID 복사" })).toBeVisible();
  const uuid = await header.locator("span[title]").innerText();
  expect(uuid).toMatch(UUID);
  return uuid;
}

/** 왼쪽 탐색에서 화면을 연다. */
async function openScreen(page: Page, name: string): Promise<void> {
  await page
    .getByRole("navigation", { name: "관리자 페이지" })
    .getByRole("link", { name, exact: true })
    .click();
  await expect(page.getByRole("heading", { level: 1, name, exact: true })).toBeVisible();
}

/** 목록 표에서 "기본" 표지가 붙은 줄의 이름 링크를 눌러 그 화면으로 간다. */
async function openDefaultOf(page: Page, table: string): Promise<void> {
  const row = page
    .getByRole("table", { name: table, exact: true })
    .getByRole("row")
    .filter({ has: page.getByText("기본", { exact: true }) });
  await expect(row).toHaveCount(1);
  await row.getByRole("link").first().click();
  await expect(page).toHaveURL(/\/(?:groups|knowledge-bases)\/[0-9a-f-]{36}$/u);
  await expect(page.getByRole("button", { name: "UUID 복사" })).toBeVisible();
}

/** 로그인한 화면이 읽기 전용 인증 토큰을 발급해 그 원문을 낸다. 원문은 발급 응답에만 있다. */
async function issueReaderToken(page: Page): Promise<string> {
  const issued = await page.evaluate(async () => {
    const response = await fetch("/api/v1/admin/tokens", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ name: "e2e-group-kb-reader", role: "reader" }),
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

/** 화면의 단추를 거치지 않고, 이 화면에 로그인한 브라우저가 요청을 직접 보낸다. 상태와 Problem 의 `code` 를 낸다. */
async function sendAsOperator(
  page: Page,
  method: "PATCH" | "DELETE",
  path: string,
  body: object | null = null,
): Promise<{ readonly status: number; readonly code: unknown }> {
  const answered = await page.evaluate(
    async (sent) => {
      const response = await fetch(sent.path, {
        method: sent.method,
        ...(sent.body === null
          ? {}
          : { headers: { "content-type": "application/json" }, body: sent.body }),
      });
      return { status: response.status, text: await response.text() };
    },
    { method, path, body: body === null ? null : JSON.stringify(body) },
  );
  const parsed: unknown = answered.text === "" ? null : JSON.parse(answered.text);
  return { status: answered.status, code: isRecord(parsed) ? parsed.code : undefined };
}

/** 문서 화면이 그 그룹으로 걸러졌는지 본다. 거르기 칸이 그 그룹을 고른 채이고, 표에는 그 그룹에 올린 문서 하나만 있다. */
async function expectDocumentsOf(page: Page, groupId: string): Promise<void> {
  await expect(page).toHaveURL(`${ADMIN_URL}/documents?group=${groupId}`);
  await expect(page.getByRole("combobox", { name: "그룹", exact: true })).toHaveValue(groupId);
  const rows = page.getByRole("table", { name: "문서" }).locator("tbody").getByRole("row");
  await expect(rows).toHaveCount(1);
  await expect(rows).toContainText(TITLE);
}

/** 지식베이스 하나 화면의 설정 절. */
function settingsOf(page: Page): Locator {
  return page.getByRole("region", { name: "설정", exact: true });
}

/**
 * 설정 절에서 저장을 누르고 서버가 200 으로 답할 때까지 기다린다. 요청이 가는 동안에도 단추는 `aria-disabled` 라
 * 꺼짐으로 세어지므로, 단추의 상태로 기다리면 저장이 커밋되기 전에 다음 걸음(준비 명령)이 돌 수 있다.
 */
async function save(page: Page, settings: Locator): Promise<void> {
  const saved = page.waitForResponse(
    (response) =>
      response.request().method() === "PATCH" &&
      response.url().includes("/api/v1/admin/knowledge-bases/"),
  );
  await settings.getByRole("button", { name: "저장", exact: true }).click();
  expect((await saved).status()).toBe(200);
}

test.afterEach(async ({ page }) => {
  // 되돌리기가 실패해도(상태가 다르거나 요청이 던져도) 삭제는 한다.
  try {
    if (leftover.defaultSettings !== null) {
      const { id, body } = leftover.defaultSettings;
      const restored = await sendAsOperator(
        page,
        "PATCH",
        `/api/v1/admin/knowledge-bases/${id}`,
        body,
      );
      expect(restored.status).toBe(200);
    }
  } finally {
    if (leftover.knowledgeBaseId !== null) {
      const deleted = await sendAsOperator(
        page,
        "DELETE",
        `/api/v1/admin/knowledge-bases/${leftover.knowledgeBaseId}`,
      );
      expect(deleted.status).toBe(204);
    }
  }
});

test("그룹과 지식베이스를 화면에서 생성해 검색하고, 고친 설정은 남고, 지울 수 없는 것은 거부된다", async ({
  page,
}) => {
  // 수집 두 번의 기다림과 준비 명령 한 번이 든다.
  test.setTimeout(INGEST_MS * 3);
  const crashes: string[] = [];
  page.on("pageerror", (error) => crashes.push(error.message));

  await page.goto("/groups");
  await logIn(page);
  await expect(page).toHaveURL(`${ADMIN_URL}/groups`);
  await expectFrame(page);

  let groupId = "";
  let knowledgeBaseId = "";

  await test.step("그룹과 지식베이스를 화면에서 생성하고, 그 지식베이스에 그 그룹을 넣는다", async () => {
    await page.getByRole("button", { name: "그룹 생성", exact: true }).click();
    const groupDialog = page.getByRole("dialog", { name: "그룹 생성" });
    await groupDialog.getByLabel("이름", { exact: true }).fill(GROUP);
    await groupDialog.getByRole("button", { name: "생성", exact: true }).click();
    await expect(page).toHaveURL(/\/groups\/[0-9a-f-]{36}$/u);
    groupId = await shownUuid(page, GROUP);

    await openScreen(page, "지식베이스");
    await page.getByRole("button", { name: "지식베이스 생성", exact: true }).click();
    const createDialog = page.getByRole("dialog", { name: "지식베이스 생성" });
    await createDialog.getByLabel("이름", { exact: true }).fill(KNOWLEDGE_BASE);
    await createDialog.getByRole("button", { name: "생성", exact: true }).click();
    await expect(page).toHaveURL(/\/knowledge-bases\/[0-9a-f-]{36}$/u);
    // 뒷정리가 볼 값은 화면을 읽기 전에 주소에서 먼저 적는다(뒤의 판정이 실패해도 남지 않게).
    leftover.knowledgeBaseId = new URL(page.url()).pathname.replace("/knowledge-bases/", "");
    knowledgeBaseId = await shownUuid(page, KNOWLEDGE_BASE);
    expect(knowledgeBaseId).toBe(leftover.knowledgeBaseId);

    await page.getByRole("button", { name: "그룹 넣기", exact: true }).click();
    const addDialog = page.getByRole("dialog", { name: `${KNOWLEDGE_BASE}에 그룹 넣기` });
    await addDialog.getByRole("button", { name: /그룹 고르기/u }).click();
    await addDialog.getByRole("checkbox", { name: GROUP, exact: true }).check();
    // 열린 목록이 창의 아래 단추를 가릴 수 있어 목록만 닫는다(Esc 는 창이 아니라 목록을 닫는다).
    await page.keyboard.press("Escape");
    await addDialog.getByRole("button", { name: "그룹 넣기", exact: true }).click();
    await expect(addDialog).toBeHidden();
    await expect(
      page.getByRole("region", { name: "든 그룹" }).getByRole("link", { name: GROUP, exact: true }),
    ).toBeVisible();
  });

  const token = await issueReaderToken(page);
  let found: readonly SearchHit[] = [];

  await test.step("그 그룹으로 올린 문서가 새 지식베이스의 MCP 검색에 나오고 기본 지식베이스에는 없다", async () => {
    await openScreen(page, "문서");
    await page.getByRole("button", { name: "파일 올리기", exact: true }).click();
    const dialog = page.getByRole("dialog", { name: "파일 올리기" });
    await dialog.getByLabel("그룹", { exact: true }).selectOption({ label: GROUP });
    await dialog
      .getByLabel("올릴 파일")
      .setInputFiles([
        { name: FILE, mimeType: "application/pdf", buffer: readFileSync(SAMPLE_PDF) },
      ]);
    await expect(dialog.getByText("올렸습니다. 차례가 오면 수집합니다.")).toHaveCount(1);
    await dialog.getByRole("button", { name: "닫기", exact: true }).click();
    await expect(dialog).toBeHidden();
    const row = page
      .getByRole("table", { name: "문서" })
      .getByRole("row")
      .filter({ hasText: TITLE });
    await expect(row.getByText("성공", { exact: true })).toBeVisible({ timeout: INGEST_MS });

    // 새 지식베이스의 검색은 첫 문서의 조각이 표에 든 뒤 검색 사본을 다 채우기 전에는 `search_unavailable` 로 답한다
    // (ADR 0046). `expect.poll` 은 던진 예외를 다시 시도하지 않으므로 `toPass` 로 기다린다(Playwright 1.63.0 의
    // `lib/matchers/expect.js`). 한도까지 오류가 이어지면 마지막 오류를 보이며 실패한다.
    await expect(async () => {
      found = await searchHits(token, SAMPLE_QUERY, LOCAL_MCP, knowledgeBaseId);
      expect(found.length).toBeGreaterThan(0);
    }).toPass({ timeout: INGEST_MS });
    // 새 지식베이스에는 새 그룹만 들었고 새 그룹에는 이 문서만 있다.
    expect(new Set(found.map((hit) => hit.key))).toEqual(new Set([FILE]));
    const elsewhere = await searchHits(token, SAMPLE_QUERY);
    expect(elsewhere.map((hit) => hit.key)).not.toContain(FILE);
  });

  await test.step("지식베이스의 이름을 수정해도 같은 UUID 로 같은 조각을 받고 화면의 주소는 그대로다", async () => {
    const address = `${ADMIN_URL}/knowledge-bases/${knowledgeBaseId}`;
    await page.goto(`/knowledge-bases/${knowledgeBaseId}`);
    const settings = settingsOf(page);
    await settings.getByLabel("이름", { exact: true }).fill(RENAMED);
    await save(page, settings);
    await expect(page.getByRole("heading", { level: 1, name: RENAMED, exact: true })).toBeVisible();
    await expect(page).toHaveURL(address);
    expect(await shownUuid(page, RENAMED)).toBe(knowledgeBaseId);
    expect(await searchHits(token, SAMPLE_QUERY, LOCAL_MCP, knowledgeBaseId)).toEqual(found);
  });

  let defaultKnowledgeBaseId = "";

  await test.step("기본 지식베이스의 청킹과 최소 점수를 고치면 준비 명령을 다시 돌려도 남는다", async () => {
    await openScreen(page, "지식베이스");
    await openDefaultOf(page, "지식베이스");
    defaultKnowledgeBaseId = new URL(page.url()).pathname.replace("/knowledge-bases/", "");
    expect(defaultKnowledgeBaseId).toMatch(UUID);

    const settings = settingsOf(page);
    const maxTokens = settings.getByLabel("조각 최대 크기(토큰)", { exact: true });
    const overlapTokens = settings.getByLabel("겹침(토큰)", { exact: true });
    const minScore = settings.getByRole("textbox", { name: "최소 점수 기본값" });
    // 설정 파일의 값이 그대로 화면에 선다(이 값과 다르게 고쳐야 덮어쓰기를 알아챈다).
    await expect(maxTokens).toHaveValue("512");
    await expect(overlapTokens).toHaveValue("64");
    await expect(minScore).toHaveValue("0");
    leftover.defaultSettings = {
      id: defaultKnowledgeBaseId,
      body: {
        chunking: {
          strategy: await settings.getByLabel("청킹 전략", { exact: true }).inputValue(),
          max_tokens: 512,
          overlap_tokens: 64,
        },
        min_score: 0,
      },
    };

    await maxTokens.fill(CHANGED.maxTokens);
    await overlapTokens.fill(CHANGED.overlapTokens);
    await minScore.fill(CHANGED.minScore);
    await save(page, settings);

    rerunMigrate();
    await page.reload();
    await expect(maxTokens).toHaveValue(CHANGED.maxTokens);
    await expect(overlapTokens).toHaveValue(CHANGED.overlapTokens);
    await expect(minScore).toHaveValue(CHANGED.minScore);
  });

  await test.step("최소 점수가 있는 채 리랭커 사용을 끄는 것은 화면도 직접 보낸 요청도 거부된다", async () => {
    const settings = settingsOf(page);
    const reranker = settings.getByRole("switch", { name: "리랭커 사용" });
    await expect(reranker).toBeChecked();
    await reranker.click();
    await expect(reranker).not.toBeChecked();
    await settings.getByRole("button", { name: "저장", exact: true }).click();
    await expect(settings.getByText(MIN_SCORE_NEEDS_RERANKER)).toBeVisible();

    const refused = await sendAsOperator(
      page,
      "PATCH",
      `/api/v1/admin/knowledge-bases/${defaultKnowledgeBaseId}`,
      { reranker_enabled: false },
    );
    expect(refused).toEqual({ status: 422, code: "min_score_requires_reranker" });
  });

  await test.step("문서가 든 그룹, 기본 그룹, 기본 지식베이스는 삭제할 수 없고, 남은 문서는 링크로 찾아간다", async () => {
    await page.goto(`/groups/${groupId}`);
    await page.getByRole("button", { name: "그룹 삭제", exact: true }).click();
    const denied = page.getByRole("dialog", { name: `${GROUP} 그룹을 삭제할 수 없습니다` });
    await expect(denied.getByRole("button", { name: "그룹 삭제", exact: true })).toBeDisabled();
    await denied.getByRole("button", { name: "닫기", exact: true }).click();
    await expect(denied).toBeHidden();

    await openScreen(page, "그룹");
    await openDefaultOf(page, "그룹");
    const defaultGroupId = new URL(page.url()).pathname.replace("/groups/", "");
    expect(defaultGroupId).toMatch(UUID);
    await expect(page.getByRole("button", { name: "그룹 삭제", exact: true })).toBeDisabled();
    await openScreen(page, "지식베이스");
    await openDefaultOf(page, "지식베이스");
    await expect(page.getByRole("button", { name: "지식베이스 삭제", exact: true })).toBeDisabled();

    expect(await sendAsOperator(page, "DELETE", `/api/v1/admin/groups/${groupId}`)).toEqual({
      status: 409,
      code: "group_not_empty",
    });
    expect(await sendAsOperator(page, "DELETE", `/api/v1/admin/groups/${defaultGroupId}`)).toEqual({
      status: 409,
      code: "group_protected",
    });
    expect(
      await sendAsOperator(
        page,
        "DELETE",
        `/api/v1/admin/knowledge-bases/${defaultKnowledgeBaseId}`,
      ),
    ).toEqual({ status: 409, code: "knowledge_base_protected" });

    // 삭제할 수 없는 그룹에 남은 문서는 그룹 화면과 거부 창의 링크로 찾아간다. 링크를 눌러 넘어가야 하므로 주소로 바로 열지 않는다.
    await page.goto(`/groups/${groupId}`);
    await page.getByRole("link", { name: "문서 목록에서 보기", exact: true }).click();
    await expectDocumentsOf(page, groupId);
    await page.goto(`/groups/${groupId}`);
    await page.getByRole("button", { name: "그룹 삭제", exact: true }).click();
    await denied.getByRole("link", { name: "문서 목록에서 보기", exact: true }).click();
    await expectDocumentsOf(page, groupId);
  });

  expect(crashes).toEqual([]);
});
