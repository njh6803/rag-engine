// 웹 워크스페이스의 단위 시험 설정. 프로젝트 다섯이 돈다.
//
// - node: 판정자(eslint.config.test.ts), tsconfig 검사, 설정 파일, 순수 함수의 시험. DOM 이 필요 없다.
// - ui-pages: 부품 패키지의 `.test.tsx`. 화면을 그리는 시험이라 jsdom 에서 돈다.
// - admin-pages: 관리자 페이지 앱의 `.test.tsx`. 같은 jsdom 에서 돌고, 요청은 MSW 가 받는다
//   (apps/admin/testing/setup.ts).
// - admin-storybook-wide, admin-storybook-narrow: 관리자 페이지 Storybook 의 스토리 시험(@storybook/addon-vitest).
//   스토리마다 실제 Chromium 에서 그리고 play, 미리보기의 afterEach(클래스 판정, 가로 스크롤), axe 를 돈다.
//
// 스토리 시험 둘은 브라우저가 있어야 해서 `pnpm test`(그래서 `pnpm verify` 와 CI 의 `web` 잡, 브라우저가 없다)가 돌지
// 않는다. `pnpm test` 는 `--project "!admin-storybook-*"` 로 둘을 빼고, 브라우저가 있는 CI 의 `visual` 잡이
// `pnpm test:storybook` 으로 돈다. 환경에 브라우저가 없다고 건너뛰는 시험을 `verify` 안에 두면 건너뛴 것이 초록으로
// 보이므로(원칙 I), 건너뛰지 않고 도는 자리를 갈랐다. 로컬에서는 `pnpm exec playwright install chromium` 뒤에
// `pnpm -C web test:storybook` 으로 친다.
import { join } from "node:path";
import { storybookTest } from "@storybook/addon-vitest/vitest-plugin";
import { playwright } from "@vitest/browser-playwright";
import { configDefaults, defineConfig } from "vitest/config";
import type { ViewportKey } from "./apps/admin/.storybook/viewports.ts";

const UI_PAGES = "packages/ui/src/**/*.test.tsx";
const ADMIN_PAGES = "apps/admin/**/*.test.tsx";
// 관리자 페이지는 같은 Storybook 을 창 두 벌(apps/admin/.storybook/viewports.ts)로 돈다. 창은 미리보기의 viewport 항목을
// `initialGlobals` 로 고른다. `test.browser.viewport` 는 스토리마다 1200×900 으로 덮였다(agent-os 에서 본 것). 프로젝트의
// 이름이 겹치면 Vitest 가 거부한다.
const ADMIN_STORYBOOK = join(import.meta.dirname, "apps", "admin", ".storybook");
const ADMIN_VIEWPORTS = ["wide", "narrow"] as const satisfies readonly ViewportKey[];

function chromium() {
  return {
    enabled: true,
    headless: true,
    provider: playwright(),
    instances: [{ browser: "chromium" as const }],
  };
}

export default defineConfig({
  test: {
    // 판정자 시험이 임시 트리를 만들고 tsconfig 검사 시험이 web/ 를 훑는다. 파일은 차례로 돈다.
    fileParallelism: false,
    // 타입 기반 린트는 TypeScript 프로그램을 세우느라 첫 호출이 수 초 걸린다.
    testTimeout: 60_000,
    hookTimeout: 120_000,
    projects: [
      {
        extends: true,
        test: {
          name: "node",
          exclude: [...configDefaults.exclude, UI_PAGES, ADMIN_PAGES],
        },
      },
      {
        extends: true,
        test: {
          name: "ui-pages",
          include: [UI_PAGES],
          environment: "jsdom",
          setupFiles: ["packages/ui/src/testing/setup.ts"],
        },
      },
      {
        extends: true,
        test: {
          name: "admin-pages",
          include: [ADMIN_PAGES],
          environment: "jsdom",
          setupFiles: ["apps/admin/testing/setup.ts"],
        },
      },
      ...ADMIN_VIEWPORTS.map((viewport) => ({
        extends: true,
        plugins: [
          storybookTest({
            configDir: ADMIN_STORYBOOK,
            initialGlobals: { viewport: { value: viewport, isRotated: false } },
          }),
        ],
        test: { name: `admin-storybook-${viewport}`, browser: chromium() },
      })),
    ],
  },
});
