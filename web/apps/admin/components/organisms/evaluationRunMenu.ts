// 끝났거나 멈춘 평가 실행의 ⋯ 메뉴 항목(eval-screen 명세 "화면"의 "평가 시작과 진행"). 짝 화면의 지난 평가 실행 줄과 실행
// 화면의 머리가 함께 쓴다. 대기 중이거나 도는 실행은 메뉴 대신 "평가 취소" 단추를 쓰므로 부르지 않는다.

import type { MenuItem } from "./EvaluationMenu";

interface RunMenuHandlers {
  readonly onSetBaseline: () => void;
  readonly onRestart: () => void;
  readonly onDelete: () => void;
}

/** 상태에 따라 되는 것만 담는다. 시작하지 않은 실행은 삭제만 된다. */
export function runMenuItems(
  run: { readonly status: string; readonly is_baseline: boolean },
  { onSetBaseline, onRestart, onDelete }: RunMenuHandlers,
): readonly MenuItem[] {
  const items: MenuItem[] = [];
  if (run.status === "completed" && !run.is_baseline) {
    items.push({ label: "기준 실행으로 정하기", onSelect: onSetBaseline });
  }
  if (run.status === "completed" || run.status === "failed" || run.status === "cancelled") {
    items.push({ label: "같은 조건으로 다시 시작", onSelect: onRestart });
  }
  items.push({ label: "평가 실행 삭제", danger: true, onSelect: onDelete });
  return items;
}
