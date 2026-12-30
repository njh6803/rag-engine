// 평가 실행의 상태 배지(eval-screen 티켓 13, 보드 cmp-badge). 서버의 상태 값을 배지의 상태로 옮긴다. 모르는 상태(뒤에 늘 수
// 있다)는 그리지 않는다.
import { type BadgeState, StateBadge } from "./StateBadge";

const STATES: Readonly<Record<string, BadgeState>> = {
  queued: "eval_waiting",
  running: "evaluating",
  completed: "eval_done",
  failed: "failed",
  cancelled: "cancelled",
  not_started: "eval_not_started",
};

export function RunBadge({ status }: { readonly status: string }) {
  const state = STATES[status];
  return state === undefined ? null : <StateBadge state={state} />;
}
