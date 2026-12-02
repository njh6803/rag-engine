// 값이 바뀐 뒤 `delayMs` 동안 더 바뀌지 않으면 그 값을 돌려주는 훅. 찾는 글을 칸에 칠 때마다 서버를 부르지 않으려고 쓴다.

import { useEffect, useState } from "react";

export function useDebouncedValue<T>(value: T, delayMs: number): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => {
      setSettled(value);
    }, delayMs);
    return () => {
      clearTimeout(timer);
    };
  }, [value, delayMs]);
  return settled;
}
