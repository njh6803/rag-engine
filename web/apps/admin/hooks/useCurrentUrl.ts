import { useMemo, useSyncExternalStore } from "react";

const subscribe = (): (() => void) => () => undefined;

/**
 * 지금 화면의 주소. 서버가 그린 그림과 hydration 의 첫 그림에서는 null 이다.
 *
 * 로그인 화면은 주소의 질의(`next`, `notice`)와 출처(`https` 인지)로 갈린다. 서버는 그 주소를 모르고, Next 의
 * `useSearchParams` 는 정적으로 미리 그리는 페이지를 경계(`Suspense`)로 갈라 다른 값을 주는 길이 하나 더 생긴다. 브라우저의
 * 주소를 직접 읽으면 갈래가 하나다.
 *
 * 주소의 변화는 구독하지 않는다. Next 의 `Link` 로 넘어온 첫 그림에서는 아직 앞 화면의 주소일 수 있고
 * (`.scratch/eval-screen/probes/link-address/`), 그때는 React 가 그림을 반영한 뒤 주소를 다시 읽어 달라졌으면 다시 그린다(Next
 * 16.3.6 에 든 react-dom 의 `updateStoreInstance` 를 읽었다). 그래서 이 값은 그릴 때마다 그대로 쓴다. 첫 값을 상태에 담아 두면 앞 화면의 주소가 남는다. 화면이 떠 있는 동안 `history.replaceState` 로
 * 고친 주소는 이 훅이 알리지 않으므로, 고치는 쪽이 고른 값을 자기 상태로 든다.
 */
export function useCurrentUrl(): URL | null {
  const href = useSyncExternalStore(
    subscribe,
    () => location.href,
    () => null,
  );
  return useMemo(() => (href === null ? null : new URL(href)), [href]);
}
