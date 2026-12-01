// 요청이 데이터 대신 돌려준 것(admin 명세 "오류 코드", "화면"). 서버의 오류 본문은 Problem Details 이고 화면은 그
// `code` 의 말(`messages.ts`)을 보인다. 모르는 코드이면 서버가 준 제목과 문구(`title`, `detail`)를 보이고, Problem
// Details 가 아닌 응답(중계가 서버에 닿지 못한 글자뿐인 500, 프록시의 HTML 504, 네트워크 실패)은 "서버에 닿지
// 못했습니다. 잠시 뒤에 다시 하세요."로 다룬다. Problem Details 는 비밀을 싣지 않는다(원칙 V).

import type { components } from "@rag-engine/api-client";
import { messageOfCode, UNREACHABLE } from "./messages";

export { UNREACHABLE } from "./messages";

export type Problem = components["schemas"]["ProblemDetails"];
export type ValidationProblem = components["schemas"]["ValidationProblem"];

/** 칸의 잘못 하나(422 의 `errors` 항목). */
export type ValidationIssue = ValidationProblem["errors"][number];

export class RequestFailure extends Error {
  /** 응답의 상태 코드. 응답이 없었으면 null 이다. */
  readonly status: number | null;
  /** 서버의 Problem Details. 응답이 그 모양이 아니었으면 null 이다. */
  readonly problem: Problem | ValidationProblem | null;

  constructor(
    status: number | null,
    problem: Problem | ValidationProblem | null,
    options?: ErrorOptions,
  ) {
    super(problem === null ? UNREACHABLE : problemText(problem), options);
    this.name = "RequestFailure";
    this.status = status;
    this.problem = problem;
  }

  /** 칸의 잘못(422). 그 밖의 실패는 빈 목록이다. */
  get issues(): readonly ValidationIssue[] {
    return this.problem !== null && "errors" in this.problem ? this.problem.errors : [];
  }
}

/** 코드의 말. 모르는 코드이면 서버가 준 제목과 문구다. */
function problemText(problem: Problem | ValidationProblem): string {
  const known = messageOfCode(problem.code);
  if (known !== null) {
    return known;
  }
  return problem.detail === null || problem.detail === undefined
    ? problem.title
    : `${problem.title} ${problem.detail}`;
}

/** 데이터가 아닌 응답. JSON 이 아닌 오류 본문은 글자로 오므로 모양을 보고 Problem Details 로 좁힌다. */
export function failureOf(status: number, body: unknown): RequestFailure {
  return new RequestFailure(status, isProblem(body) ? body : null);
}

/** 응답을 받지 못한 요청. */
export function unreachable(cause: unknown): RequestFailure {
  return new RequestFailure(null, null, { cause });
}

/** 화면에 보일 것. 문구와, 있으면 서버의 요청 식별자다. */
export function describeFailure(error: unknown): {
  readonly message: string;
  readonly requestId: string | null;
} {
  if (error instanceof RequestFailure && error.problem !== null) {
    return { message: error.message, requestId: error.problem.request_id };
  }
  return { message: UNREACHABLE, requestId: null };
}

function isProblem(value: unknown): value is Problem | ValidationProblem {
  return (
    typeof value === "object" &&
    value !== null &&
    "code" in value &&
    typeof value.code === "string" &&
    "title" in value &&
    typeof value.title === "string" &&
    "status" in value &&
    typeof value.status === "number" &&
    "request_id" in value &&
    typeof value.request_id === "string"
  );
}
