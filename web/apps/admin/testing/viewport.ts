// jsdom 에는 창 폭에 따른 조건(`window.matchMedia`)이 없다. 화면 시험의 준비(`testing/setup.ts`)가 이 가짜를 걸고, 시험은
// `setViewportWidth` 로 창의 폭을 정한다. 조건은 `(min-width: Npx)` 와, 그래프 라이브러리가 묻는 움직임 줄이기
// (`prefers-reduced-motion`. 늘 아니다)만 알고, 다른 조건을 물으면 던진다.

/** 시험이 폭을 정하지 않았을 때의 폭. */
export const DEFAULT_WIDTH = 1280;

let width = DEFAULT_WIDTH;

/** 창의 폭을 정한다. 화면을 그리기 전에 부른다. */
export function setViewportWidth(next: number): void {
  width = next;
}

export function matchMedia(query: string): MediaQueryList {
  const found = /^\(min-width: (\d+)px\)$/.exec(query);
  if (found === null && query !== "(prefers-reduced-motion: reduce)") {
    throw new Error(`시험의 창 폭 가짜가 모르는 조건이다: ${query}`);
  }
  const matches = found !== null && width >= Number(found[1]);
  return Object.assign(new EventTarget(), {
    matches,
    media: query,
    onchange: null,
    addListener: () => undefined,
    removeListener: () => undefined,
  });
}
