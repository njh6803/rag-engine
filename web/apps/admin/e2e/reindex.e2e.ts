// 재색인 알림 장면(티켓 02). 새 릴리스가 낱말 분석기를 바꾼 것처럼 현재 색인 버전을 고쳐 두면 대시보드 맨 위의 확인 필요 상자에
// 경고 줄이 서고, "재색인 시작" 을 누르면 실제 서버가 재색인을 시작해 그 경고 줄이 사라지는 것을 본다. 실제 서버, 작업자,
// `next start` 로 띄운 관리자 페이지, 실제 중계를 지난다(준비는 stack.ts).

import { expect, test } from "@playwright/test";
import { makeTokenizerOutdated } from "./database";
import { expectFrame, logIn } from "./screen";

const REINDEX_PATH =
  /\/api\/v1\/admin\/knowledge-bases\/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\/reindex$/u;

test("낱말 분석기가 바뀐 지식베이스는 확인 필요 상자에 서고 재색인 시작을 누르면 시작된다", async ({
  page,
}) => {
  makeTokenizerOutdated();
  const crashes: string[] = [];
  page.on("pageerror", (error) => crashes.push(error.message));
  await page.goto("/");
  await logIn(page);
  await expectFrame(page);

  // 맨 위의 확인 필요 상자에 경고 줄이 서고 까닭과 범위가 적힌다.
  const box = page.getByRole("region", { name: "확인 필요" });
  await expect(box.getByText("default 지식베이스를 다시 색인해야 합니다")).toBeVisible();
  await expect(box).toContainText("새 릴리스가 낱말 분석기를 바꿨습니다.");
  await expect(box).toContainText("조각의 키워드 토큰만 다시 만듭니다.");

  // 재색인 시작을 누르면 서버가 202 로 답하고 경고 줄이 걷힌다(진행 줄이 서거나, 이미 끝났으면 상자가 사라진다).
  // 경로는 이름이 아니라 지식베이스의 UUID 를 담는다.
  const started = page.waitForResponse(
    (response) =>
      REINDEX_PATH.test(new URL(response.url()).pathname) && response.request().method() === "POST",
  );
  await box.getByRole("button", { name: "재색인 시작" }).click();
  expect((await started).status()).toBe(202);
  await expect(page.getByText("default 지식베이스를 다시 색인해야 합니다")).toBeHidden();
  expect(crashes).toEqual([]);
});
