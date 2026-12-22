// 대조 시험. 일부러 틀린 코드 둘을 넣어 tsc 가 빨갛게 잡는지 본다(검사가 실제로 이 폴더의 파일과 라이브러리 타입을 보는지).
// 1) 부품에 숫자를 points 로 넘긴다. 2) 데이터에 없는 칸 이름을 Line 의 dataKey 로 준다.
import type { ReactNode } from "react";
import { Line, LineChart } from "recharts";
import { EvalTrendChart } from "../src/EvalTrendChart.tsx";
import type { EvalPoint } from "../src/sample.ts";

export function WrongProps(): ReactNode {
  return <EvalTrendChart points={1} baseline={0.8} width={640} height={320} />;
}

export function WrongDataKey({ points }: { readonly points: readonly EvalPoint[] }): ReactNode {
  return (
    <LineChart<EvalPoint> width={640} height={320} data={points}>
      <Line<EvalPoint, number> dataKey="noSuchField" />
    </LineChart>
  );
}
