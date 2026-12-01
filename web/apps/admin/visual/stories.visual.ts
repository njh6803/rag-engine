// 관리자 페이지의 사진 비교. 판정 스토리를 뺀 이 앱의 스토리를 기본 테마(녹청)의 라이트·다크로 찍어 커밋한 정답 사진과
// 비교한다. 밀도는 달지 않아 폭이 고르고, 폭은 프로젝트 둘(playwright.config.ts)이다. 정답 사진의 이름은
// `<스토리 id>-<폭>-<모드>.png` 다. 스토리가 globals 로 모드를 정했으면 그 모드만 찍는다. 정적 빌드를 여는 길은 부품
// 패키지와 나눠 쓴다(`@rag-engine/ui/visual`). 새 스토리는 저절로 찍히고, 정답 사진이 없으면 실패한다.
//
// 컴포넌트의 올림·누름·포커스는 찍지 않는다. 여기서는 앱이 부품을 엮어 그린 화면을 찍는다.
import { join } from "node:path";
import { test as base, expect, type Page } from "@playwright/test";
import {
  MODES,
  inDefaultTheme,
  missingBrowserArgs,
  photographedStories,
  storybookTest,
  type Globals,
} from "@rag-engine/ui/visual";

const SITE = join(import.meta.dirname, "..", "storybook-static");
const test = storybookTest(base, SITE);

/** 요청한 globals 로 그려졌는지. 스토리가 globals 로 모드를 정했으면 그 값이 URL 의 값을 이긴다. */
async function renderedAs(page: Page, globals: Globals): Promise<boolean> {
  const rendered = await page.evaluate(() => {
    const { theme, mode, density } = document.documentElement.dataset;
    return { theme, mode, density };
  });
  expect(rendered.theme, "기본 테마가 아닌 테마를 정한 스토리는 judgment 태그를 단다").toBe(
    globals.theme,
  );
  expect(rendered.density, "관리자 페이지는 문서 뿌리에 밀도를 달지 않는다").toBeUndefined();
  return rendered.mode === globals.mode;
}

for (const story of photographedStories(SITE)) {
  test(`${story.id} 를 기본 테마의 그려진 모드마다 찍은 사진이 정답과 같다`, async ({
    page,
    storybook,
  }, testInfo) => {
    const shot: string[] = [];
    for (const mode of MODES) {
      const globals = inDefaultTheme(mode, "auto");
      await storybook.open(story.id, globals);
      if (!(await renderedAs(page, globals))) {
        continue;
      }
      await expect(page).toHaveScreenshot(`${story.id}-${testInfo.project.name}-${mode}.png`, {
        fullPage: true,
      });
      shot.push(mode);
    }
    expect(shot, "찍은 모드").not.toEqual([]);
  });
}

// 화면의 사진이 인자 없이도 정답과 맞을 수 있어, 설정이 `BROWSER_ARGS` 를 넘기는지는 이 시험이 본다(`@rag-engine/ui/visual`
// 의 주석).
test("브라우저가 사진 비교의 실행 인자를 모두 받고 떠 있다", async ({ browser }) => {
  expect(await missingBrowserArgs(browser)).toEqual([]);
});
