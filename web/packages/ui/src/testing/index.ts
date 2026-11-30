// 디자인 시스템의 판정 함수(`@rag-engine/ui/testing`). 스토리의 play 와 미리보기의 afterEach 가 실제 chromium 에서
// 부른다. 의존성이 없고 진입점 `.` 에 넣지 않는다(design-system 명세의 "Storybook과 판정 함수").
// - contrastRatio, composite: 명암비 모듈(`styles/contrast.ts`)의 것을 다시 내보낸다. 정의와 설명은 그 파일이다.
// - sheetsDefining: 디자인 토큰 CSS 의 시트만 고른다. Storybook 자신의 시트를 뺀다.
// - classesWithoutRules: 그린 요소의 class 낱말 가운데 그것을 고르는 규칙이 시트에 하나도 없는 것. Tailwind 의 기본
//   테마를 비우면 `text-base` 같은 익숙한 클래스가 오류 없이 아무 CSS 도 만들지 않는다(ADR 0026).
// - arbitraryClasses: 임의값(`[...]`) 클래스. 규칙은 생기지만 디자인 토큰을 건너뛴다.

export { composite, contrastRatio } from "../styles/contrast";

/** 시트들의 스타일 규칙 전부. `@import`·`@media`·`@layer`·`@supports`·`@container` 와 CSS 중첩 안까지 내려간다. */
function styleRules(sheets: Iterable<CSSStyleSheet>): CSSStyleRule[] {
  const rules: CSSStyleRule[] = [];
  const visit = (list: CSSRuleList): void => {
    for (const rule of list) {
      if (rule instanceof CSSStyleRule) {
        rules.push(rule);
        visit(rule.cssRules);
      } else if (rule instanceof CSSGroupingRule) {
        visit(rule.cssRules);
      } else if (rule instanceof CSSImportRule && rule.styleSheet !== null) {
        visit(rule.styleSheet.cssRules);
      }
    }
  };
  for (const sheet of sheets) {
    visit(sheet.cssRules);
  }
  return rules;
}

/**
 * 이 사용자 정의 속성을 정의하는 규칙이 있는 시트만. 디자인 토큰 CSS 를 Storybook 과 사이트의 시트에서 가른다.
 * 디자인 토큰 CSS 는 `--gray-50` 을 정의한다.
 */
export function sheetsDefining(name: string, sheets: Iterable<CSSStyleSheet>): CSSStyleSheet[] {
  return Array.from(sheets).filter((sheet) =>
    styleRules([sheet]).some((rule) => rule.style.getPropertyValue(name) !== ""),
  );
}

/** root 와 그 아래 요소의 class 낱말 가운데 그것을 고르는 규칙이 시트에 없는 것. 정렬해 돌려준다. */
export function classesWithoutRules(root: Element, sheets: Iterable<CSSStyleSheet>): string[] {
  const selectors = styleRules(sheets).map((rule) => rule.selectorText);
  return [...classNames(root)]
    .filter((name) => !selectors.some((selector) => selects(selector, name)))
    .sort();
}

function selects(selector: string, className: string): boolean {
  const needle = `.${CSS.escape(className)}`;
  let at = selector.indexOf(needle);
  while (at !== -1) {
    const next = selector.charAt(at + needle.length);
    if (next === "" || !/[\w\\-]/.test(next)) {
      return true;
    }
    at = selector.indexOf(needle, at + 1);
  }
  return false;
}

/** root 와 그 아래 요소의 class 낱말 가운데 임의값(`[...]`)을 쓰는 것. 정렬해 돌려준다. */
export function arbitraryClasses(root: Element): string[] {
  return [...classNames(root)].filter((name) => name.includes("[")).sort();
}

/** root 와 그 아래 요소의 class 낱말 전부. */
function classNames(root: Element): Set<string> {
  const names = new Set<string>();
  for (const element of [root, ...root.querySelectorAll("*")]) {
    for (const name of element.classList) {
      names.add(name);
    }
  }
  return names;
}
