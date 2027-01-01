// 기능 eval-screen 의 첫째 브라우저 장면(eval-screen 명세 "브라우저 장면"). 문서를 수집 API 로 넣어 색인한 뒤 운영자가 하는 대로
// CSV 로 평가 세트를 올리고, 평가를 시작해 진행을 보고, 끝난 뒤 지표를 보고, 놓친 질의를 연다. 실제 서버와 작업자와 데이터베이스,
// 임베딩과 리랭커 서버 스텁, `next start` 로 띄운 관리자 페이지, 실제 중계를 지난다(준비는 stack.ts). 문서와 세트의 준비와 정리,
// 질의 둘이 어떻게 찾히고 놓치는지는 evaluation.ts 가 적는다.
//
// 화면의 숫자는 화면에서 옮긴 것이 아니라 스텁의 규칙에서 정한 것이다. 질의 둘 가운데 하나를 1위로 찾고 하나를 놓쳐, 적중률@5,
// MRR, nDCG@10, 재현율@10 이 모든 단계에서 1/2 이다. 정답 문서 비율@10 은 첫 질의가 위쪽 10개 가운데 1개, 둘째 질의가 0개라
// (0.1 + 0) / 2 = 0.050 이다.

import { expect, type Page, test } from "@playwright/test";
import { ADMIN_URL, EMBEDDING_DELAY_SECONDS, EMBEDDING_URL } from "./env";
import { EvaluationScene, INGEST_MS, MISSED_PASSAGE, MISSED_QUERY, RUN_MS } from "./evaluation";
import { logIn } from "./screen";

const scene = new EvaluationScene({
  token: "e2e-evaluation",
  group: "장면 평가팀",
  knowledgeBase: "장면 평가 지식",
  set: "장면 평가 세트",
});

/** 평가하는 동안의 임베딩 기다림(초). 질의 둘이면 평가가 12초쯤 돌아, 5초마다 읽는 화면이 도는 것을 적어도 한 번 본다. */
const SLOW_EMBEDDING_SECONDS = 6;

async function setEmbeddingDelay(page: Page, seconds: number): Promise<void> {
  const answered = await page.request.put(
    `${EMBEDDING_URL}/control/embedding-delay?seconds=${String(seconds)}`,
  );
  expect(answered.status()).toBe(200);
}

test.afterEach(async ({ page }) => {
  await setEmbeddingDelay(page, EMBEDDING_DELAY_SECONDS);
  await scene.remove(page);
});

test("CSV 로 평가 세트를 올려 평가하고, 지표를 본 뒤 놓친 질의를 연다", async ({ page }) => {
  test.setTimeout(INGEST_MS + RUN_MS * 2);
  const crashes: string[] = [];
  page.on("pageerror", (error) => crashes.push(error.message));

  await page.goto("/evaluations?tab=sets");
  await logIn(page);
  await expect(page).toHaveURL(`${ADMIN_URL}/evaluations?tab=sets`);

  await test.step("문서 셋을 수집 API 로 새 그룹에 넣어 새 지식베이스에서 색인한다", async () => {
    await scene.ingestDocuments(page);
  });

  await test.step("CSV 를 화면에서 올려 평가 세트를 만든다", async () => {
    await page.reload();
    await scene.uploadSet(page);
  });

  await test.step("평가를 시작하면 진행이 보이고 끝남으로 바뀐다", async () => {
    await page.getByRole("button", { name: "평가 시작", exact: true }).click();
    const start = page.getByRole("dialog", { name: "평가 시작" });
    const line = start.locator("label").filter({ hasText: scene.names.knowledgeBase });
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
