// 대조 시험. 일부러 원칙 II 를 어기는 코드를 넣어 ESLint 가 빨갛게 잡는지 본다. 판정이 끝나면 이 파일은 negative/ 로 옮긴다.
// 1) any 2) 타입 단언 3) 값이 있다고 우기는 `!` 4) Recharts 말풍선에서 흔히 쓰는 entry.payload.<칸>(타입이 any)
import type { ReactNode } from "react";
import type { TooltipContentProps } from "recharts";

export function first(values: readonly number[]): number {
  const parsed: any = JSON.parse("{}");
  const asserted = values[0] as number;
  return asserted + values[1]! + parsed.offset;
}

export function PayloadTooltip({ payload }: TooltipContentProps): ReactNode {
  return <p>{payload[0]?.payload.ranAt}</p>;
}
