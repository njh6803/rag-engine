// 기준 실행과 견준 오르내림(eval-screen 명세 "화면", 그려 둔 보드 eval, run). 화살표와 부호 있는 수이고, 색만으로 가르지 않게
// 화면 읽기 프로그램에는 "기준보다 오름" 같은 말을 함께 읽힌다. 평가 결과의 첫 화면과 결과 화면이 함께 쓴다.

import { deltaText } from "../../format/evaluationRuns";

const ARROWS = {
  up: { words: "기준보다 오름 ", color: "text-success", path: "m5 12 7-7 7 7 M12 19V5" },
  down: { words: "기준보다 내림 ", color: "text-danger", path: "M12 5v14 M19 12l-7 7-7-7" },
  same: { words: "기준과 같음 ", color: "text-text-muted", path: "M5 12h14" },
} as const;

export function Delta({ delta }: { readonly delta: number }) {
  const { direction, text } = deltaText(delta);
  const { words, color, path } = ARROWS[direction];
  return (
    <span className={`inline-flex items-center gap-1 font-mono text-small ${color}`}>
      <svg
        width="14"
        height="14"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
        className="shrink-0"
      >
        <path d={path} vectorEffect="non-scaling-stroke" />
      </svg>
      <span className="sr-only">{words}</span>
      {text}
    </span>
  );
}
