// 설치본 브라우저 시험(⑤, admin 명세 "Testing Decisions"). 단독 compose 를 띄워 관리 포트(기본 8443)로 연 브라우저가 수락 장면을
// 처음부터 끝까지 밟는다. 스택을 띄우고 값을 넘기는 것은 `tests/standalone/test_standalone_compose.py` 의 브라우저 시험이고, CI 의
// `standalone` 잡과 릴리스 워크플로의 시험 단계가 그 시험을 돈다(main 으로 가는 PR 과 릴리스에서만). ④의 `playwright.config.ts` 와 달리
// 준비(globalSetup)가 없다. 브라우저는 `pnpm --filter @rag-engine/admin exec playwright install chromium` 으로 한 번 깐다.
// 값의 이름과 뜻은 e2e/installed/env.ts 다.

import { defineConfig, devices } from "@playwright/test";
import { INSTALLED_HOST, INSTALLED_ORIGIN } from "./e2e/installed/env";

const CI = process.env.CI !== undefined && process.env.CI !== "";

export default defineConfig({
  testDir: "e2e/installed",
  // ④의 시험(`*.e2e.ts`)과 겹치지 않게 이름을 따로 둔다.
  testMatch: "**/*.installed.ts",
  workers: 1,
  fullyParallel: false,
  forbidOnly: true,
  retries: 0,
  // 진짜 임베딩 서버로 수집하고 95MiB 파일을 올린다. 한 시험의 상한이다. 시험이 둘이라 합이 2400초이고, 이 설정을 부르는
  // tests/standalone 의 BROWSER_SECONDS(2700초)는 그 합에 시작과 정리 300초를 얹어 Playwright 가 먼저 실패를 알리게 한다.
  timeout: 1_200_000,
  reporter: CI
    ? [["list"], ["html", { open: "never", outputFolder: "playwright-report-installed" }]]
    : "list",
  outputDir: "test-results-installed",
  // 진짜 임베딩 서버를 지나는 화면 단언이 기본 5초에 걸리지 않게 한다. 수집을 기다리는 단언은 따로 상한을 준다.
  expect: { timeout: 30_000 },
  use: {
    baseURL: INSTALLED_ORIGIN,
    // 설치 안내가 자체 서명 인증서를 만들게 한다.
    ignoreHTTPSErrors: true,
    trace: "retain-on-failure",
    timezoneId: "Asia/Seoul",
    locale: "ko-KR",
    launchOptions: {
      // 인증서와 허용한 Host 이름이 이 이름이라, 브라우저가 그 이름으로 열되 닿는 곳은 이 기계다.
      args: [`--host-resolver-rules=MAP ${INSTALLED_HOST} 127.0.0.1`],
    },
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
