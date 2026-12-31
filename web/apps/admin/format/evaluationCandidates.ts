// 빠진 정답 후보의 화면이 짓는 글(eval-screen 명세 "화면"의 "LLM 판정과 빠진 정답 후보", 그려 둔 보드 cands, cand-add, 티켓 25).
// 서버의 값을 글로 바꾸기만 하고 요청하지 않는다.

import type { EvaluationCandidate } from "../api/evaluations/runs";
import { RequestFailure } from "../api/failure";
import { monthDayTime } from "./time";

/** 추가한 줄의 "누가, 언제". */
export function additionText({ at, by }: NonNullable<EvaluationCandidate["added"]>): string {
  const who = by.kind === "token" ? `토큰 ${by.name}` : by.name;
  return `${who}, ${monthDayTime(at)}`;
}

/** 글귀 칸이 비었을 때. */
export const EMPTY_PASSAGE = "글귀를 적으세요.";

/** 서버가 글귀 칸의 값을 거절했을 때. 칸의 잘못이 아니면 null 이다. */
export function passageRejection(failure: RequestFailure | null): string | null {
  const rejected = failure?.issues.some((issue) => issue.loc.includes("passage")) ?? false;
  return rejected ? "조각의 글에 있는 글귀를 2,000자 안에서 적으세요." : null;
}

/** 평가 세트에서 직접 고쳐야 풀리는 거절인가. */
export function needsSetEdit(failure: RequestFailure): boolean {
  const code = failure.problem?.code;
  return code === "evaluation_query_changed" || code === "too_many_evidence";
}
