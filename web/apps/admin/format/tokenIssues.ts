// 토큰을 발급할 때 서버가 거절한 까닭을 칸마다 사람의 말로 바꾼다(admin 명세 "토큰", "오류 코드", 티켓 12). 서버의 422 는 칸의
// 위치(`loc`)를 싣고, 서버가 준 `msg` 는 영어일 수 있어 화면에 그대로 보이지 않는다. 화면이 보내지 않는 키를 서버가 거절한
// 경우(`extra_forbidden`)는 사람이 고칠 칸이 없으므로 칸을 가리지 못한 실패로 다룬다.

import { describeFailure, type RequestFailure } from "../api/failure";

/** 사람의 말을 보일 칸. `rest` 는 칸을 가리지 못한 실패이고 창 안의 알림에 보인다. */
export interface TokenIssues {
  readonly name?: string;
  readonly knowledgeBases?: string;
  readonly expiresAt?: string;
  readonly rest?: string;
}

const FALLBACK = "입력한 값이 맞지 않습니다. 고쳐서 다시 하세요.";

/** 422 의 칸 하나. `loc` 에서 이 화면이 아는 칸 이름을 찾아 그 칸의 말을 정한다. */
function fieldIssue(loc: readonly (string | number)[]): TokenIssues {
  if (loc.includes("name")) {
    return { name: "이름은 1자 이상 200자 이하로 적으세요." };
  }
  if (loc.includes("expires_at")) {
    return { expiresAt: "만료 시각이 맞지 않습니다. 2027-05-31 00:00 꼴로 앞날을 적으세요." };
  }
  if (loc.includes("knowledge_bases")) {
    return { knowledgeBases: "admin 토큰에는 지식베이스를 가릴 수 없습니다." };
  }
  return { rest: FALLBACK };
}

/** 실패를 칸마다의 말로 나눈다. 같은 칸의 말이 여럿이면 처음 것만 쓴다. */
export function issuesOf(failure: RequestFailure): TokenIssues {
  if (failure.issues.length > 0) {
    let found: TokenIssues = {};
    for (const issue of failure.issues) {
      found = { ...fieldIssue(issue.loc), ...found };
    }
    return found;
  }
  if (failure.problem?.code === "knowledge_base_not_found") {
    return { knowledgeBases: "그 지식베이스가 없습니다. 목록에서 다시 고르세요." };
  }
  return { rest: describeFailure(failure).message };
}
