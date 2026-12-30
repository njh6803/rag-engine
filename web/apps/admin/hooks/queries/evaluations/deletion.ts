"use client";

// 평가 세트와 지식베이스의 삭제 창이 지워지는 것을 읽는 훅(eval-screen 티켓 13, 명세 "관리 API"의 "삭제 확인 창이 쓰는 칸"). 창을
// 열 때마다 새로 읽고, 삭제를 막는 평가가 있는 동안 5초마다 읽는다. 앞 창이 읽어 둔 값을 새 창이 보이지 않게 여는 때마다 키를
// 새로 정한다.

import { useState } from "react";
import type { EvaluationBlocker } from "../../../api/evaluations/runs";
import { type PolledRead, usePolledRead } from "../../usePolledRead";

let openings = 0;

export function useDeletionRead<
  T extends { readonly evaluation_blockers: readonly EvaluationBlocker[] },
>(target: string, read: () => Promise<T>): PolledRead<T> {
  const [opening] = useState(() => {
    openings += 1;
    return openings;
  });
  return usePolledRead(["deletion", target, opening], read, {
    busy: (found) => found.evaluation_blockers.length > 0,
  });
}
