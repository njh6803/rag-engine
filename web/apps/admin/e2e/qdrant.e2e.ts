// 기능 qdrant-search 의 브라우저 장면 둘(qdrant-search 명세 "⑷ 브라우저 장면 둘"). 실제 서버와 작업자와 데이터베이스와 Qdrant,
// 임베딩 서버 스텁, `next start` 로 띄운 관리자 페이지, 실제 중계를 지난다(준비는 stack.ts). 화면마다의 상태는 사진 비교와 화면 단위
// 시험이 본다.
//
// 1. Qdrant 에 닿지 못하게 하고 문서를 올리면 대시보드가 알리고 문서는 '수집 중'이다. 다시 닿게 하면 아무것도 누르지 않아도
//    알림이 사라지고 그 문서가 검색 시험에 나온다. 함께 쓰는 Qdrant 를 멈추지 않고 앞의 중계(qdrant-relay.ts)를 끈다.
// 2. 조각의 크기를 바꾼 재색인에서 문서 하나가 실패하면 문서 목록에 "옛 설정으로 검색 중"이 보이고 그 문서가 검색 시험에 나온다.
//    '모두 다시 수집'을 누르면 알림과 한 줄이 사라진다. 실패는 임베딩 스텁이 정한 글이 든 요청을 거절하는 것으로 만든다.

import { expect, type Locator, type Page, test } from "@playwright/test";
import { ADMIN_URL, EMBEDDING_URL, QDRANT_RELAY_CONTROL_URL, SERVER_URL } from "./env";
import { isRecord } from "./mcp";
import { logIn } from "./screen";
import { docxBytes } from "./stack";

const DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
// 수집과 반영을 기다리는 상한. 스텁의 기다림(2초), 작업자가 일을 집는 간격, 반영 반복(5초), 화면이 다시 읽는 간격(5초)이 겹친다.
const INGEST_MS = 60_000;
// 대시보드는 30초마다 새로 읽는다. 두 번 읽을 시간을 준다.
const DASHBOARD_MS = 75_000;

const UNREACHABLE_TITLE = "Qdrant에 닿지 못해 검색이 멈췄습니다";
const WAITING_LINE = "Qdrant가 돌아오기를 기다립니다";
const OLD_SETTINGS_LINE = "옛 설정으로 검색 중";

const STOPPED_FILE = "중계 장면 문서.docx";
const STOPPED_QUERY = "무재해 깃발 게양";
const STOPPED_TEXT = "무재해 깃발 게양은 매달 첫 조회에서 안전 담당이 맡는다";

const GROUP = "장면 재색인팀";
const KNOWLEDGE_BASE = "장면 재색인 지식";
const KEPT_FILE = "재색인 장면 옛 조각.docx";
const OTHER_FILE = "재색인 장면 새 조각.docx";
// 임베딩 스텁이 거절하는 글. 이 글이 든 문서 하나만 재색인에서 실패한다.
const REJECTED_MARK = "금고열쇠인수인계표식";
const KEPT_QUERY = `${REJECTED_MARK} 인수인계`;
const KEPT_TEXT = `${REJECTED_MARK} 인수인계는 퇴근 전에 두 사람이 함께 확인한다`;
const OTHER_TEXT = "탕비실 냉장고는 금요일 오후에 비우고 남은 음식은 버린다";

/** 뒤의 장면이 같은 서버를 쓰므로 올린 문서와 만든 지식베이스를 지운다. 그룹과 인증 토큰은 남는다. */
interface Leftover {
  readonly keys: string[];
  token: string | null;
  knowledgeBaseId: string | null;
}

const leftover: Leftover = { keys: [], token: null, knowledgeBaseId: null };

async function setRelay(page: Page, up: boolean): Promise<void> {
  const answered = await page.request.put(`${QDRANT_RELAY_CONTROL_URL}/state?up=${String(up)}`);
  expect(answered.status()).toBe(200);
}

async function setRejectedText(page: Page, text: string): Promise<void> {
  const answered = await page.request.put(
    `${EMBEDDING_URL}/control/reject-text?text=${encodeURIComponent(text)}`,
  );
  expect(answered.status()).toBe(200);
}

/** 로그인한 화면의 브라우저가 요청을 직접 보내고, 201 응답의 글자 칸 하나를 낸다. */
async function createAsOperator(
  page: Page,
  path: string,
  body: object,
  field: "id" | "token",
): Promise<string> {
  const created = await page.evaluate(
    async (sent) => {
      const response = await fetch(sent.path, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: sent.body,
      });
      const answered: unknown = await response.json();
      return { status: response.status, body: answered };
    },
    { path, body: JSON.stringify(body) },
  );
  expect(created.status).toBe(201);
  const value = isRecord(created.body) ? created.body[field] : undefined;
  if (typeof value !== "string") {
    throw new Error(`${path} 의 응답에 ${field} 가 없다`);
  }
  return value;
}

/** 수집 API 로 DOCX 하나를 올린다. */
async function ingest(
  page: Page,
  token: string,
  file: string,
  text: string,
  group: string | null,
): Promise<void> {
  const answered = await page.request.post(`${SERVER_URL}/api/v1/ingest/documents`, {
    headers: { authorization: `Bearer ${token}` },
    multipart: {
      ...(group === null ? {} : { group }),
      file: { name: file, mimeType: DOCX, buffer: docxBytes([text]) },
    },
  });
  expect(answered.status()).toBe(202);
  leftover.keys.push(file);
}

/** 목록에서 그 파일의 줄. 제목은 파일 이름에서 확장자를 뺀 것이다. */
function rowOf(page: Page, file: string): Locator {
  return page
    .getByRole("table", { name: "문서" })
    .getByRole("row")
    .filter({ hasText: file.replace(/\.docx$/u, "") });
}

/** 검색 시험에서 질문 하나를 검색해, 결과 가운데 그 파일의 카드를 본다. */
async function expectFoundInSearch(
  page: Page,
  knowledgeBase: string | null,
  query: string,
  file: string,
): Promise<void> {
  await page.goto("/search");
  if (knowledgeBase !== null) {
    await page.getByLabel("지식베이스", { exact: true }).selectOption({ label: knowledgeBase });
  }
  await page.getByRole("textbox", { name: "질문", exact: true }).fill(query);
  const submit = page.getByRole("button", { name: "검색", exact: true });
  await expect(submit).toBeEnabled();
  await submit.click();
  await expect(
    page.getByRole("article").filter({ has: page.getByText(file, { exact: true }) }),
  ).toBeVisible();
}

test.afterEach(async ({ page }) => {
  await setRelay(page, true);
  await setRejectedText(page, "");
  if (leftover.token !== null) {
    for (const key of leftover.keys.splice(0)) {
      await page.request.delete(`${SERVER_URL}/api/v1/ingest/documents`, {
        headers: { authorization: `Bearer ${leftover.token}` },
        params: { key },
      });
    }
  }
  if (leftover.knowledgeBaseId !== null) {
    const status = await page.evaluate(
      async (path) => (await fetch(path, { method: "DELETE" })).status,
      `/api/v1/admin/knowledge-bases/${leftover.knowledgeBaseId}`,
    );
    expect.soft(status).toBe(204);
    leftover.knowledgeBaseId = null;
  }
});

test("Qdrant 에 닿지 못하면 대시보드가 알리고, 다시 닿으면 아무것도 누르지 않아도 올린 문서가 검색 시험에 나온다", async ({
  page,
}) => {
  test.setTimeout(INGEST_MS * 2 + DASHBOARD_MS * 2);
  const crashes: string[] = [];
  page.on("pageerror", (error) => crashes.push(error.message));

  await page.goto("/documents");
  await logIn(page);
  await expect(page).toHaveURL(`${ADMIN_URL}/documents`);
  leftover.token = await createAsOperator(
    page,
    "/api/v1/admin/tokens",
    { name: "e2e-qdrant-stop", role: "admin" },
    "token",
  );

  await test.step("닿지 못하는 동안 올린 문서는 '수집 중'이고 대시보드가 검색이 멈췄다고 알린다", async () => {
    await setRelay(page, false);
    await ingest(page, leftover.token ?? "", STOPPED_FILE, STOPPED_TEXT, null);
    await page.reload();
    const row = rowOf(page, STOPPED_FILE);
    await expect(row.getByText(WAITING_LINE, { exact: true })).toBeVisible({ timeout: INGEST_MS });
    await expect(row.getByText("수집 중", { exact: true })).toBeVisible();

    await page.goto("/");
    await expect(
      page.getByRole("region", { name: "확인 필요" }).getByText(UNREACHABLE_TITLE),
    ).toBeVisible();
  });

  await test.step("다시 닿으면 아무것도 누르지 않아도 알림이 사라지고 문서가 검색 시험에 나온다", async () => {
    await setRelay(page, true);
    // 화면을 새로 열지 않는다. 대시보드가 30초마다 스스로 새로 읽는다.
    await expect(page.getByText(UNREACHABLE_TITLE)).toBeHidden({ timeout: DASHBOARD_MS });

    await page.goto("/documents");
    await expect(rowOf(page, STOPPED_FILE).getByText("성공", { exact: true })).toBeVisible({
      timeout: INGEST_MS,
    });
    await expectFoundInSearch(page, null, STOPPED_QUERY, STOPPED_FILE);
  });

  expect(crashes).toEqual([]);
});

test("재색인에서 문서 하나가 실패하면 옛 설정의 조각으로 검색되고, '모두 다시 수집'을 누르면 알림과 한 줄이 사라진다", async ({
  page,
}) => {
  test.setTimeout(INGEST_MS * 4 + DASHBOARD_MS * 2);
  const crashes: string[] = [];
  page.on("pageerror", (error) => crashes.push(error.message));

  await page.goto("/documents");
  await logIn(page);
  await expect(page).toHaveURL(`${ADMIN_URL}/documents`);
  const token = await createAsOperator(
    page,
    "/api/v1/admin/tokens",
    { name: "e2e-qdrant-reindex", role: "admin" },
    "token",
  );
  leftover.token = token;
  const groupId = await createAsOperator(page, "/api/v1/admin/groups", { name: GROUP }, "id");
  const knowledgeBaseId = await createAsOperator(
    page,
    "/api/v1/admin/knowledge-bases",
    { name: KNOWLEDGE_BASE, groups: [groupId] },
    "id",
  );
  leftover.knowledgeBaseId = knowledgeBaseId;
  const groupAddress = `/documents?group=${groupId}`;

  await test.step("문서 둘을 새 지식베이스에 색인한다", async () => {
    await ingest(page, token, KEPT_FILE, KEPT_TEXT, groupId);
    await ingest(page, token, OTHER_FILE, OTHER_TEXT, groupId);
    await page.goto(groupAddress);
    for (const file of [KEPT_FILE, OTHER_FILE]) {
      await expect(rowOf(page, file).getByText("성공", { exact: true })).toBeVisible({
        timeout: INGEST_MS,
      });
    }
  });

  await test.step("조각 크기를 바꿔 재색인하면 실패한 문서가 옛 설정으로 검색 중이다", async () => {
    await setRejectedText(page, REJECTED_MARK);
    await page.goto(`/knowledge-bases/${knowledgeBaseId}`);
    const settings = page.getByRole("region", { name: "설정", exact: true });
    await settings.getByLabel("조각 최대 크기(토큰)", { exact: true }).fill("400");
    const saved = page.waitForResponse(
      (response) =>
        response.request().method() === "PATCH" &&
        new URL(response.url()).pathname === `/api/v1/admin/knowledge-bases/${knowledgeBaseId}`,
    );
    await settings.getByRole("button", { name: "저장", exact: true }).click();
    expect((await saved).status()).toBe(200);
    // 응답을 보고 화면을 옮긴다. 먼저 옮기면 요청이 끊기거나 거절을 못 보고, 뒤의 기다림이 실패한
    // 까닭이 가려진다.
    const started = page.waitForResponse(
      (response) =>
        response.request().method() === "POST" &&
        new URL(response.url()).pathname ===
          `/api/v1/admin/knowledge-bases/${knowledgeBaseId}/reindex`,
    );
    await page.getByRole("button", { name: "재색인 시작", exact: true }).click();
    expect((await started).status()).toBe(202);

    await page.goto(groupAddress);
    await expect(rowOf(page, KEPT_FILE).getByText(OLD_SETTINGS_LINE, { exact: true })).toBeVisible({
      timeout: INGEST_MS,
    });
    await expect(rowOf(page, OTHER_FILE).getByText("성공", { exact: true })).toBeVisible();

    await page.goto("/");
    const box = page.getByRole("region", { name: "확인 필요" });
    await expect(box).toContainText("앞서 만든 조각으로 계속 검색됩니다");
    await expect(box.getByRole("button", { name: "모두 다시 수집", exact: true })).toBeVisible();
    // 질문에도 거절하는 글이 들어 있어, 검색하기 전에 스텁의 거절을 푼다. 색인의 실패는 이미 정해졌다.
    await setRejectedText(page, "");
    await expectFoundInSearch(page, KNOWLEDGE_BASE, KEPT_QUERY, KEPT_FILE);
  });

  await test.step("'모두 다시 수집'을 누르면 알림과 한 줄이 사라진다", async () => {
    await page.goto("/");
    const box = page.getByRole("region", { name: "확인 필요" });
    await box.getByRole("button", { name: "모두 다시 수집", exact: true }).click();
    await expect(page.getByText(/^실패한 문서 \d+건을 다시 수집합니다\.$/u)).toBeVisible();
    await expect(page.getByRole("button", { name: "모두 다시 수집", exact: true })).toBeHidden({
      timeout: DASHBOARD_MS,
    });

    await page.goto(groupAddress);
    const row = rowOf(page, KEPT_FILE);
    await expect(row.getByText("성공", { exact: true })).toBeVisible({ timeout: INGEST_MS });
    await expect(row.getByText(OLD_SETTINGS_LINE, { exact: true })).toBeHidden();
  });

  expect(crashes).toEqual([]);
});
