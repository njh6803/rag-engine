// LLM 판정의 상태 배지(eval-screen 티켓 24, 보드 cmp-badge). 서버의 상태 값을 배지의 상태로 옮긴다. 판정을 걸지 않은 실행과
// 모르는 상태(뒤에 늘 수 있다)는 그리지 않는다.
import { type BadgeState, StateBadge } from "./StateBadge";

const STATES: Readonly<Record<string, BadgeState>> = {
  queued: "judge_waiting",
  running: "judging",
  completed: "judged",
  failed: "judge_failed",
  skipped: "judge_skipped",
  stopped: "judge_stopped",
  cancelled: "judge_cancelled",
};

export function JudgmentBadge({ status }: { readonly status: string }) {
  const state = STATES[status];
  return state === undefined ? null : <StateBadge state={state} />;
}
