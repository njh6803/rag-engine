"use client";

// 창을 여는 때마다 다른 수. 읽기 키에 넣으면 앞서 연 창이 읽어 둔 값(SWR 의 캐시)을 새 창이 먼저 보이지 않는다.

import { useState } from "react";

let openings = 0;

export function useOpening(): number {
  const [opening] = useState(() => {
    openings += 1;
    return openings;
  });
  return opening;
}
