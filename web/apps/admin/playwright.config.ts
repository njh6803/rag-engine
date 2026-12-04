// 관리자 페이지의 브라우저 시험(④, admin 명세 "Testing Decisions"). 실제 서버와 작업자와 `next start` 로 띄운 관리자
// 페이지를 프로세스로 띄워 지난다(준비는 e2e/stack.ts. 프록시는 없다). CI 의 `e2e` 잡이 PR 마다 돌고(필수 검사 안),
// pre-commit 에는 없다. 로컬 명령은 `pnpm -C web e2e` 이고 브라우저는 `pnpm -C web exec playwright install chromium`
// 으로 한 번 깐다. 브라우저가 없으면 건너뛰지 않고 실패한다.

import { defineConfig, devices } from "@playwright/test";
import { ADMIN_URL } from "./e2e/env";

const CI = process.env.CI !== undefined && process.env.CI !== "";

export default defineConfig({
  testDir: "e2e",
  // Vitest 의 기본 이름(*.test.*, *.spec.*)과 겹치지 않게 한다.
  testMatch: "**/*.e2e.ts",
  globalSetup: "./e2e/stack.ts",
  // 준비가 띄운 서버 하나와 관리자 페이지 하나를 장면들이 함께 쓴다. 차례로 돈다.
  workers: 1,
  fullyParallel: false,
  forbidOnly: true,
  retries: 0,
  reporter: CI ? [["list"], ["html", { open: "never" }]] : "list",
  // 사진 비교와 같은 언어와 시간대로 고정한다.
  use: {
    baseURL: ADMIN_URL,
    trace: "retain-on-failure",
    timezoneId: "Asia/Seoul",
    locale: "ko-KR",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
