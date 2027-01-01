// 기능 eval-screen 의 둘째 브라우저 장면(eval-screen 명세 "브라우저 장면"). LLM 으로 내보내기를 허용하지 않은 지식베이스에서는
// 끝난 평가의 판정 단추가 잠기고 관리 API 로 직접 걸어도 거부되며 LLM 에 요청이 나가지 않는다(원칙 V, 스토리 57). 지식베이스
// 설정에서 허용을 켜면 판정이 돌고, 빠진 정답 후보 하나를 기대 근거에 추가하면 평가 세트에 보인다(스토리 62). LLM 자리는 스택의
// 가짜 판정 끝점이고 모든 조각을 관련 있다고 답한다(stack.ts, tests/support/claude_stub_main.py). 문서와 세트의 준비와 정리,
// 질의 둘이 어떻게 찾히고 놓치는지는 evaluation.ts 가 적는다.
//
// 가짜 끝점이 받은 요청의 수는 스택이 뜬 뒤 모두 센 것이다. 이 장면 말고는 LLM 으로 내보내기를 켜는 장면이 없어서, 허용을 켜기
// 전의 수는 0 이다. 허용을 켠 뒤 수가 느는 것까지 보아, 세는 장치가 멈춰 있어 0 인 경우를 가른다.

import { expect, type Page, test } from "@playwright/test";
import { ADMIN_URL, JUDGE_URL } from "./env";
import {
  callAsOperator,
  DISTRACTOR_FILE,
  EvaluationScene,
  FOUND_QUERY,
  INGEST_MS,
  MISSED_FILE,
  MISSED_PASSAGE,
  MISSED_QUERY,
  RUN_MS,
} from "./evaluation";
import { isRecord } from "./mcp";
import { logIn } from "./screen";

const scene = new EvaluationScene({
  token: "e2e-evaluation-judgment",
  group: "장면 판정팀",
  knowledgeBase: "장면 판정 지식",
  set: "장면 판정 세트",
});

/** 후보를 추가할 때 칸에 적는 글귀. 식대 안내의 조각마다 한 번씩 든다. */
const ADDED_PASSAGE = "사업장의 식대 지급 방식을 적는다";

test.afterEach(async ({ page }) => {
  await scene.remove(page);
});

/** 가짜 판정 끝점이 받은 요청의 수. */
async function judgeRequests(page: Page): Promise<number> {
  const answered = await page.request.get(`${JUDGE_URL}/requests/count`);
  expect(answered.status()).toBe(200);
  const body: unknown = await answered.json();
  if (!isRecord(body) || typeof body.count !== "number") {
    throw new Error("가짜 판정 끝점의 응답에 count 가 없다");
  }
  return body.count;
}

test("허용하지 않은 지식베이스는 판정하지 않고, 허용하면 판정해 빠진 정답 후보를 추가한다", async ({
  page,
}) => {
  test.setTimeout(INGEST_MS + RUN_MS * 3);
  const crashes: string[] = [];
  page.on("pageerror", (error) => crashes.push(error.message));

  await page.goto("/evaluations?tab=sets");
  await logIn(page);
  await expect(page).toHaveURL(`${ADMIN_URL}/evaluations?tab=sets`);

  const knowledgeBaseId =
    await test.step("문서 셋을 새 지식베이스에 색인하고 평가 세트를 올린다", async () => {
      const id = await scene.ingestDocuments(page);
      await page.reload();
      await scene.uploadSet(page);
      return id;
    });

  const runUrl = await test.step("허용하지 않은 지식베이스로 평가를 끝까지 돌린다", async () => {
    await page.getByRole("button", { name: "평가 시작", exact: true }).click();
    const start = page.getByRole("dialog", { name: "평가 시작" });
    await start
      .locator("label")
      .filter({ hasText: scene.names.knowledgeBase })
      .getByRole("radio")
      .check();
    await start.getByRole("button", { name: "평가 시작", exact: true }).click();
    await expect(page).toHaveURL(/\/evaluations\/runs\/[0-9a-f-]{36}$/u);
    await expect(page.getByText("끝남", { exact: true })).toBeVisible({ timeout: RUN_MS });
    return page.url();
  });

  await test.step("판정 단추가 잠기고, 직접 걸어도 거부되며, 요청이 나가지 않는다", async () => {
    await expect(page.getByRole("button", { name: "LLM으로 판정하기" })).toBeDisabled();
    await expect(
      page.getByText(
        `${scene.names.knowledgeBase} 지식베이스는 LLM으로 내보내기를 허용하지 않습니다`,
      ),
    ).toBeVisible();
    const runId = new URL(runUrl).pathname.split("/").at(-1) ?? "";
    const refused = await callAsOperator(
      page,
      "POST",
      `/api/v1/admin/evaluation-runs/${runId}/judgment`,
    );
    expect(refused.status).toBe(409);
    expect(isRecord(refused.body) ? refused.body.code : undefined).toBe("llm_export_not_allowed");
    expect(await judgeRequests(page)).toBe(0);
  });

  await test.step("지식베이스 설정에서 허용을 켠다", async () => {
    await page.goto(`/knowledge-bases/${knowledgeBaseId}`);
    const settings = page.getByRole("region", { name: "설정", exact: true });
    await settings.getByRole("switch", { name: "LLM으로 내보내기 허용" }).click();
    const saved = page.waitForResponse(
      (found) =>
        found.request().method() === "PATCH" &&
        new URL(found.url()).pathname === `/api/v1/admin/knowledge-bases/${knowledgeBaseId}`,
    );
    await settings.getByRole("button", { name: "저장", exact: true }).click();
    expect((await saved).status()).toBe(200);
  });

  await test.step("판정을 걸면 끝남으로 바뀌고 요청이 나간다", async () => {
    await page.goto(runUrl);
    // 거부한 뒤 설정을 바꾸는 동안에도 나간 요청이 없다. 늦게 보내는 길을 거부 직후의 확인보다 오래 본다.
    expect(await judgeRequests(page)).toBe(0);
    await page.getByRole("button", { name: "LLM으로 판정하기" }).click();
    const confirm = page.getByRole("dialog", { name: "LLM으로 관련성을 판정합니다" });
    await expect(confirm).toContainText("질의와 조각의 글이 설치 밖의 LLM으로 나갑니다");
    await confirm.getByRole("button", { name: "판정 시작", exact: true }).click();
    await expect(page.getByText("판정 끝남", { exact: true })).toBeVisible({ timeout: RUN_MS });
    expect(await judgeRequests(page)).toBeGreaterThan(0);
  });

  await test.step("빠진 정답 후보 하나를 기대 근거에 추가한다", async () => {
    await page.getByRole("tab", { name: /^빠진 정답 후보/u }).click();
    const candidate = page
      .getByRole("listitem")
      .filter({ has: page.getByRole("link", { name: MISSED_QUERY, exact: true }) })
      .filter({ has: page.getByText("리랭크 뒤 1위", { exact: true }) });
    await expect(candidate).toContainText("식대 안내");
    await candidate.getByRole("button", { name: "기대 근거에 추가", exact: true }).click();
    const dialog = page.getByRole("dialog", { name: "기대 근거에 추가" });
    await dialog.getByRole("textbox", { name: "글귀", exact: true }).fill(ADDED_PASSAGE);
    await dialog.getByRole("button", { name: "추가", exact: true }).click();
    await expect(candidate).toContainText("추가함");
  });

  await test.step("평가 세트 화면에서 그 기대 근거가 보인다", async () => {
    await page.getByRole("link", { name: "평가 세트에서 보기", exact: true }).click();
    await expect(page).toHaveURL(`${ADMIN_URL}/evaluations/sets/${String(scene.setId)}`);
    const row = page
      .getByRole("table", { name: "질의", exact: true })
      .getByRole("row")
      .filter({ has: page.getByRole("button", { name: MISSED_QUERY, exact: true }) });
    await expect(row).toContainText("외 1곳");
    await row.getByRole("button", { name: MISSED_QUERY, exact: true }).click();
    const edit = page.getByRole("dialog", { name: "질의 수정" });
    const evidence = edit.getByRole("group", { name: /^기대 근거/u });
    await expect(evidence).toHaveCount(2);
    await expect(evidence.nth(0).getByLabel("문서 키")).toHaveValue(MISSED_FILE);
    await expect(evidence.nth(0).getByRole("textbox", { name: "글귀", exact: true })).toHaveValue(
      MISSED_PASSAGE,
    );
    await expect(evidence.nth(1).getByLabel("문서 키")).toHaveValue(DISTRACTOR_FILE);
    await expect(evidence.nth(1).getByRole("textbox", { name: "글귀", exact: true })).toHaveValue(
      ADDED_PASSAGE,
    );
    // 추가하지 않은 첫 질의는 기대 근거가 하나 그대로다.
    await edit.getByRole("button", { name: "취소", exact: true }).click();
    await expect(
      page
        .getByRole("table", { name: "질의", exact: true })
        .getByRole("row")
        .filter({ has: page.getByRole("button", { name: FOUND_QUERY, exact: true }) }),
    ).not.toContainText("외 ");
  });

  expect(crashes).toEqual([]);
});
