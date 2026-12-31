// 창이 `wide` 중단점(768px, `packages/ui` 의 `--breakpoint-wide`) 이상인지. 같은 내용을 CSS 로 접는 것으로 모자라 배치와 고를 수
// 있는 것이 달라지는 화면(질의 하나의 화면)이 쓴다.

import { useSyncExternalStore } from "react";

const QUERY = "(min-width: 768px)";

function subscribe(changed: () => void): () => void {
  const list = window.matchMedia(QUERY);
  list.addEventListener("change", changed);
  return () => {
    list.removeEventListener("change", changed);
  };
}

export function useWideScreen(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => window.matchMedia(QUERY).matches,
    () => true,
  );
}
