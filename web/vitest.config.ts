// 웹 워크스페이스의 단위 시험 설정. 프로젝트 셋이 돈다.
//
// - node: 판정자(eslint.config.test.ts), tsconfig 검사, 설정 파일, 순수 함수의 시험. DOM 이 필요 없다.
// - ui-pages: 부품 패키지의 `.test.tsx`. 화면을 그리는 시험이라 jsdom 에서 돈다.
// - admin-pages: 관리자 페이지 앱의 `.test.tsx`. 같은 jsdom 에서 돌고, 요청은 MSW 가 받는다
//   (apps/admin/testing/setup.ts).
//
// Storybook 견본 시험(@storybook/addon-vitest)과 사진 비교는 이 설정에 없다. 실제 브라우저가 필요해
// 브라우저 시험과 사진 비교를 여는 티켓(admin 10)이 CI 의 `e2e`·`visual` 잡과 함께 더한다.
import { configDefaults, defineConfig } from "vitest/config";

const UI_PAGES = "packages/ui/src/**/*.test.tsx";
const ADMIN_PAGES = "apps/admin/**/*.test.tsx";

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
    ],
  },
});
