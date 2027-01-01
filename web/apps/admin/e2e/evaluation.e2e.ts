// 기능 eval-screen 의 첫째 브라우저 장면(eval-screen 명세 "브라우저 장면"). 문서를 수집 API 로 넣어 색인한 뒤 운영자가 하는 대로
// CSV 로 평가 세트를 올리고, 평가를 시작해 진행을 보고, 끝난 뒤 지표를 보고, 놓친 질의를 연다. 실제 서버와 작업자와 데이터베이스,
// 임베딩과 리랭커 서버 스텁, `next start` 로 띄운 관리자 페이지, 실제 중계를 지난다(준비는 stack.ts).
//
// 다른 장면의 문서가 결과에 섞이지 않게 새 그룹과 새 지식베이스를 쓰고, 끝에(실패해도) 도는 평가를 취소하고 세트와
// 지식베이스와 문서를 지운다. 그룹은 남는데, 어느 지식베이스에도 들지 않아 뒤 장면의 검색에 섞이지 않는다.
//
// 화면의 숫자는 화면에서 옮긴 것이 아니라 스텁의 규칙(`tests/support/tei_stub.py`)에서 정한 것이다. 임베딩은 낱말 주머니
// 벡터이고 리랭커의 점수는 질의 낱말 가운데 글에 든 비율이다. 문서 셋이 조각 열셋이 된다(제목마다 조각 하나).
//
// - 첫 질의 "숙박비 정산 기한"의 세 낱말은 국내 출장 문서의 조각 하나에만 있다. 모든 단계에서 1위라 찾는다.
// - 둘째 질의 "식대 지급"의 두 낱말은 식대 안내의 조각 열하나에만 있고, 기대 근거(생활 안내)의 조각에는 하나도 없다. 그
//   조각은 벡터 검색에서 열한 조각보다 뒤이고 키워드 검색에는 없으며 리랭커 점수가 0 이라 모든 단계의 10위 밖이다.
//
// 그래서 질의 둘 가운데 하나를 1위로 찾고 하나를 놓쳐, 적중률@5, MRR, nDCG@10, 재현율@10 이 모든 단계에서 1/2 이다. 정답
// 문서 비율@10 은 첫 질의가 위쪽 10개 가운데 1개, 둘째 질의가 0개라 (0.1 + 0) / 2 = 0.050 이다.

import { expect, type Page, test } from "@playwright/test";
import { ADMIN_URL, EMBEDDING_DELAY_SECONDS, EMBEDDING_URL, SERVER_URL } from "./env";
import { isRecord, LOCAL_MCP, searchHits } from "./mcp";
import { logIn } from "./screen";
import { docxBytes } from "./stack";

const DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
const GROUP = "장면 평가팀";
const KNOWLEDGE_BASE = "장면 평가 지식";
const SET = "장면 평가 세트";
const SOURCE = "default";

const FOUND_FILE = "국내 출장.docx";
const MISSED_FILE = "생활 안내.docx";
const DISTRACTOR_FILE = "식대 안내.docx";
const FOUND_QUERY = "숙박비 정산 기한";
const MISSED_QUERY = "식대 지급";
const FOUND_PASSAGE = "닷새 안에 낸다";
const MISSED_PASSAGE = "매달 스무닷새에 급여와 함께";
const DISTRACTOR_SECTIONS = 11;

const DOCUMENTS: ReadonlyArray<{
  readonly file: string;
  readonly outline: ReadonlyArray<string | readonly [number, string]>;
}> = [
  {
    file: FOUND_FILE,
    outline: [[1, "국내 출장"], `숙박비 정산 기한 안내. 출장을 마친 날부터 ${FOUND_PASSAGE}.`],
  },
  {
    file: MISSED_FILE,
    outline: [[1, "끼니 값"], `끼니 값은 ${MISSED_PASSAGE} 넣어 준다.`],
  },
  {
    file: DISTRACTOR_FILE,
    outline: Array.from({ length: DISTRACTOR_SECTIONS }, (_, index) => index + 1).flatMap(
      (number): ReadonlyArray<string | readonly [number, string]> => [
        [1, `식대 지급 안내 ${String(number)}`],
        `${String(number)}번 사업장의 식대 지급 방식을 적는다.`,
      ],
    ),
  },
];

const CSV = [
  "query,group,style,tags,source,key,passage,page",
  `${FOUND_QUERY},,키워드형,,${SOURCE},${FOUND_FILE},${FOUND_PASSAGE},`,
  `${MISSED_QUERY},,키워드형,,${SOURCE},${MISSED_FILE},${MISSED_PASSAGE},`,
  "",
].join("\n");

const INGEST_MS = 60_000;
const RUN_MS = 90_000;
/** 평가하는 동안의 임베딩 기다림(초). 질의 둘이면 평가가 12초쯤 돌아, 5초마다 읽는 화면이 도는 것을 적어도 한 번 본다. */
const SLOW_EMBEDDING_SECONDS = 6;

/** 지울 것. 걸음이 중간에 실패해도 `afterEach` 가 읽는다. */
interface Leftover {
  token: string | null;
  knowledgeBaseId: string | null;
  setId: string | null;
}

const leftover: Leftover = { token: null, knowledgeBaseId: null, setId: null };

/** 로그인한 브라우저가 관리 API 를 직접 부른다. 화면을 거치지 않는 준비와 정리에 쓴다. */
async function callAsOperator(
  page: Page,
  method: "GET" | "POST" | "DELETE",
  path: string,
  body: object | null = null,
): Promise<{ readonly status: number; readonly body: unknown }> {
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
  return { status: answered.status, body: parsed };
}

/** 201 응답의 글자 칸 하나. */
async function createAsOperator(
  page: Page,
  path: string,
  body: object,
  field: "id" | "token",
): Promise<string> {
  const created = await callAsOperator(page, "POST", path, body);
  expect(created.status).toBe(201);
  const value = isRecord(created.body) ? created.body[field] : undefined;
  if (typeof value !== "string") {
    throw new Error(`${path} 의 응답에 ${field} 가 없다`);
  }
  return value;
}

/**
 * 그 세트의 평가 실행을 모두 취소한다. 도는 평가가 있으면 세트와 지식베이스의 삭제가 거절된다. 끝난 평가의 취소는 거절되므로
 * 응답의 상태는 보지 않는다.
 */
async function cancelRuns(page: Page, setId: string): Promise<void> {
  const listed = await callAsOperator(
    page,
    "GET",
    `/api/v1/admin/evaluation-runs?evaluation_set_id=${setId}`,
  );
  const runs = isRecord(listed.body) ? listed.body.evaluation_runs : undefined;
  for (const run of Array.isArray(runs) ? runs : []) {
    if (isRecord(run) && typeof run.id === "string") {
      await callAsOperator(page, "POST", `/api/v1/admin/evaluation-runs/${run.id}/cancel`);
    }
  }
}

async function setEmbeddingDelay(page: Page, seconds: number): Promise<void> {
  const answered = await page.request.put(
    `${EMBEDDING_URL}/control/embedding-delay?seconds=${String(seconds)}`,
  );
  expect(answered.status()).toBe(200);
}

test.afterEach(async ({ page }) => {
  await setEmbeddingDelay(page, EMBEDDING_DELAY_SECONDS);
  // 하나가 실패해도 나머지는 지운다(`expect.soft`).
  if (leftover.setId !== null) {
    await cancelRuns(page, leftover.setId);
    const gone = await callAsOperator(
      page,
      "DELETE",
      `/api/v1/admin/evaluation-sets/${leftover.setId}`,
    );
    expect.soft(gone.status).toBe(204);
  }
  if (leftover.knowledgeBaseId !== null) {
    const gone = await callAsOperator(
      page,
      "DELETE",
      `/api/v1/admin/knowledge-bases/${leftover.knowledgeBaseId}`,
    );
    expect.soft(gone.status).toBe(204);
  }
  if (leftover.token !== null) {
    for (const { file } of DOCUMENTS) {
      await page.request.delete(`${SERVER_URL}/api/v1/ingest/documents`, {
        headers: { authorization: `Bearer ${leftover.token}` },
        params: { key: file },
      });
    }
  }
});

test("CSV 로 평가 세트를 올려 평가하고, 지표를 본 뒤 놓친 질의를 연다", async ({ page }) => {
  test.setTimeout(INGEST_MS + RUN_MS * 2);
  const crashes: string[] = [];
  page.on("pageerror", (error) => crashes.push(error.message));

  await page.goto("/evaluations?tab=sets");
  await logIn(page);
  await expect(page).toHaveURL(`${ADMIN_URL}/evaluations?tab=sets`);

  await test.step("문서 셋을 수집 API 로 새 그룹에 넣어 새 지식베이스에서 색인한다", async () => {
    const token = await createAsOperator(
      page,
      "/api/v1/admin/tokens",
      { name: "e2e-evaluation", role: "admin" },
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
    for (const { file, outline } of DOCUMENTS) {
      const answered = await page.request.post(`${SERVER_URL}/api/v1/ingest/documents`, {
        headers: { authorization: `Bearer ${token}` },
        multipart: {
          group: groupId,
          file: { name: file, mimeType: DOCX, buffer: docxBytes(outline) },
        },
      });
      expect(answered.status()).toBe(202);
    }
    // 수집이 끝났는지는 그 문서의 낱말로 검색해 본다. 검색에 나오면 평가가 재는 색인에도 들었다. 새 지식베이스의 검색은 첫
    // 문서의 조각이 표에 든 뒤 검색 사본을 다 채우기 전에는 `search_unavailable` 로 답한다(ADR 0046). `expect.poll` 은 던진
    // 예외를 다시 시도하지 않으므로 `toPass` 로 기다린다(Playwright 1.63.0 의 `lib/matchers/expect.js`). 한도까지 오류가
    // 이어지면 마지막 오류를 보이며 실패한다.
    for (const [query, file] of [
      [FOUND_QUERY, FOUND_FILE],
      ["끼니 값", MISSED_FILE],
      [MISSED_QUERY, DISTRACTOR_FILE],
    ] as const) {
      await expect(async () => {
        const hits = await searchHits(token, query, LOCAL_MCP, knowledgeBaseId);
        expect(hits.map((hit) => hit.key)).toContain(file);
      }).toPass({ timeout: INGEST_MS });
    }
  });

  await test.step("CSV 를 화면에서 올려 평가 세트를 만든다", async () => {
    await page.reload();
    await page.getByRole("button", { name: "CSV 올리기", exact: true }).click();
    const upload = page.getByRole("dialog", { name: "CSV로 평가 세트 생성" });
    await upload.getByLabel("평가 세트 이름", { exact: true }).fill(SET);
    await upload
      .getByLabel("올릴 CSV 파일")
      .setInputFiles({ name: "장면.csv", mimeType: "text/csv", buffer: Buffer.from(CSV, "utf-8") });
    // 세트의 ID 는 화면의 주소를 기다리지 않고 응답에서 바로 적어, 뒤의 판정이 실패해도 지운다.
    const imported = page.waitForResponse(
      (found) =>
        found.request().method() === "POST" &&
        new URL(found.url()).pathname === "/api/v1/admin/evaluation-sets/imports",
    );
    await upload.getByRole("button", { name: "올리기", exact: true }).click();
    const result: unknown = await (await imported).json();
    if (isRecord(result) && isRecord(result.evaluation_set)) {
      const { id } = result.evaluation_set;
      leftover.setId = typeof id === "string" ? id : null;
    }
    const done = page.getByRole("dialog", { name: "올렸습니다" });
    await expect(done).toContainText("2건");
    await done.getByRole("button", { name: "닫기", exact: true }).click();
    await expect(page).toHaveURL(`${ADMIN_URL}/evaluations/sets/${String(leftover.setId)}`);
  });

  await test.step("평가를 시작하면 진행이 보이고 끝남으로 바뀐다", async () => {
    await page.getByRole("button", { name: "평가 시작", exact: true }).click();
    const start = page.getByRole("dialog", { name: "평가 시작" });
    const line = start.locator("label").filter({ hasText: KNOWLEDGE_BASE });
    await expect(line).toContainText("세트의 문서 2건 중 2건");
    await line.getByRole("radio").check();
    await expect(start.getByRole("checkbox", { name: "리랭크까지 재기" })).toBeChecked();

    await setEmbeddingDelay(page, SLOW_EMBEDDING_SECONDS);
    await start.getByRole("button", { name: "평가 시작", exact: true }).click();
    await expect(page).toHaveURL(/\/evaluations\/runs\/[0-9a-f-]{36}$/u);
    await expect(page.getByText(/^질의 2건 중 [01]건을 쟀습니다$/u)).toBeVisible({
      timeout: RUN_MS,
    });
    await expect(page.getByText("끝남", { exact: true })).toBeVisible({ timeout: RUN_MS });
    await setEmbeddingDelay(page, EMBEDDING_DELAY_SECONDS);
  });

  await test.step("요약의 숫자는 질의 둘 가운데 하나를 1위로 찾은 값이다", async () => {
    const cards = page.getByRole("region", { name: "요약 숫자" }).locator(":scope > div");
    await expect(cards).toHaveText(
      [
        /^적중률@50\.500질의 2건 가운데 1건$/u,
        /^MRR0\.500첫 기대 근거의 위치$/u,
        /^nDCG@100\.500기대 근거가 위에 모인 정도$/u,
        /^놓친 질의1건위쪽 10개 안에 없음$/u,
        /^평가할 수 없음0건지표에서 뺀 질의$/u,
      ],
      { useInnerText: false },
    );
    const table = page.getByRole("table", { name: "단계마다의 지표" });
    for (const stage of ["벡터 검색", "키워드 검색", "합친 뒤", "리랭크 뒤"]) {
      const row = table.getByRole("row").filter({
        has: page.getByRole("rowheader", { name: new RegExp(`^${stage}`, "u") }),
      });
      // 적중률@1, @5, @10, MRR, 재현율@10, nDCG@10, 정답 문서 비율@10.
      await expect(row.getByRole("cell")).toHaveText(
        ["0.500", "0.500", "0.500", "0.500", "0.500", "0.500", "0.050"],
        { useInnerText: true },
      );
    }
  });

  await test.step("놓친 질의를 열면 조각의 글이 보인다", async () => {
    await page.getByRole("tab", { name: /^놓친 질의/u }).click();
    const rows = page.getByRole("table", { name: "놓친 질의" }).locator("tbody").getByRole("row");
    await expect(rows).toHaveCount(1);
    await expect(rows).toContainText("리랭크에서 밀림");
    await rows.getByRole("link", { name: MISSED_QUERY, exact: true }).click();
    await expect(
      page.getByRole("heading", { level: 1, name: MISSED_QUERY, exact: true }),
    ).toBeVisible();

    const expected = page.getByRole("group", { name: "기대 근거가 든 조각" });
    await expect(expected).toContainText("생활 안내");
    await expect(expected).toContainText(MISSED_PASSAGE);
    const instead = page.getByRole("group", { name: "고른 조각, 리랭크 뒤 1위" });
    await expect(instead).toContainText("식대 안내");
    await expect(instead).toContainText("식대 지급 방식을 적는다");
  });

  expect(crashes).toEqual([]);
});
