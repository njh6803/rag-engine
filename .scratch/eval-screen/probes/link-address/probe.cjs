// 결과 화면의 링크를 눌러 평가 세트 화면으로 넘어올 때, 주소의 query 와 kind 가 듣는지 실제 브라우저에서 본다.
// API 응답만 가짜(fixtures.json)로 채운다. 화면 이동은 관리자 페이지의 것 그대로다. 실행은 README.md.
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require(
  path.resolve(__dirname, "../../../../web/apps/admin/node_modules/@playwright/test"),
);

const data = JSON.parse(fs.readFileSync(`${__dirname}/fixtures.json`, "utf-8"));
const BASE = process.env.BASE;

async function main() {
  const browser = await chromium.launch({ executablePath: process.env.CHROMIUM });
  const page = await browser.newPage();
  const asked = [];
  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    const route_ = url.pathname.replace("/api/v1", "");
    asked.push(route_ + url.search);
    const json = (body) => route.fulfill({ json: body });
    if (route_ === "/auth/me") return json(data.me);
    if (route_ === `/admin/evaluation-runs/${data.run.id}`) return json(data.run);
    if (route_ === `/admin/evaluation-runs/${data.run.id}/queries`)
      return json({ evaluation_run_queries: [data.listed] });
    if (route_ === `/admin/evaluation-sets/${data.detail.id}`) return json(data.detail);
    if (route_ === `/admin/evaluation-sets/${data.detail.id}/queries`)
      return json({ evaluation_queries: [data.stored] });
    if (route_ === `/admin/evaluation-sets/${data.detail.id}/queries/${data.stored.id}`)
      return json(data.stored);
    if (route_ === "/admin/sources") return json({ sources: [] });
    return route.fulfill({ status: 500, json: {} });
  });

  const start = `${BASE}/evaluations/runs/${data.run.id}`;

  // 1. 평가할 수 없는 질의의 글을 눌러 넘어간다.
  await page.goto(`${start}?tab=unevaluable`);
  await page.getByRole("link", { name: data.stored.query }).click();
  await page.waitForURL(/\/evaluations\/sets\//);
  await page.getByRole("table", { name: "질의" }).waitFor();
  await page.waitForTimeout(1500);
  console.log("query 링크: 주소", new URL(page.url()).search, "/ 수정 창", await page.getByRole("dialog").count());

  // 2. 문서만 적은 질의 보기를 눌러 넘어간다.
  await page.goto(start);
  asked.length = 0;
  await page.getByRole("link", { name: "문서만 적은 질의 보기" }).click();
  await page.waitForURL(/\/evaluations\/sets\//);
  await page.getByRole("table", { name: "질의" }).waitFor();
  await page.waitForTimeout(1500);
  console.log("kind 링크: 주소", new URL(page.url()).search, "/ 거르기 칸", await page.getByRole("combobox", { name: "기대 근거" }).inputValue());
  console.log("질의 목록 요청", asked.filter((line) => line.includes("/queries")));

  await browser.close();
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
