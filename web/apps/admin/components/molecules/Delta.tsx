// 기준 실행이나 비교의 왼쪽 실행과 견준 오르내림(eval-screen 명세 "화면", 그려 둔 보드 eval, run). 화살표와 부호 있는 수이고, 색만으로 가르지 않게
// 화면 읽기 프로그램에는 "기준보다 오름" 같은 말을 함께 읽힌다. 평가 결과의 첫 화면, 결과 화면, 짝 화면, 비교 화면이 함께 쓴다.

import { deltaText } from "../../format/evaluationRuns";

const ARROWS = {
  up: { words: "보다 오름 ", color: "text-success", path: "m5 12 7-7 7 7 M12 19V5" },
  down: { words: "보다 내림 ", color: "text-danger", path: "M12 5v14 M19 12l-7 7-7-7" },
  same: { words: "과 같음 ", color: "text-text-muted", path: "M5 12h14" },
} as const;

/** 견준 상대를 읽는 말. 비교 화면의 왼쪽이 기준 실행이 아니면 "왼쪽 평가"와 견준 것이다. */
export type Against = "기준" | "왼쪽";

/** 방향을 가리키는 화살표. 색만으로 가르지 않게 쓰는 쪽이 말을 함께 둔다. */
export function DeltaArrow({ direction }: { readonly direction: keyof typeof ARROWS }) {
  return (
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
      <path d={ARROWS[direction].path} vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

export const DELTA_COLOR = {
  up: ARROWS.up.color,
  down: ARROWS.down.color,
  same: ARROWS.same.color,
} as const;

export function Delta({
  delta,
  against = "기준",
}: {
  readonly delta: number;
  readonly against?: Against;
}) {
  const { direction, text } = deltaText(delta);
  const { words, color } = ARROWS[direction];
  return (
    <span className={`inline-flex items-center gap-1 font-mono text-small ${color}`}>
      <DeltaArrow direction={direction} />
      <span className="sr-only">{`${against}${words}`}</span>
      {text}
    </span>
  );
}
