// 원천을 만들거나 고칠 때 서버가 거절한 까닭을 칸마다 사람의 말로 바꾼다(admin 명세 "화면", "오류 코드", 티켓 20). 서버의 422 는
// 칸의 위치(`loc`)와 까닭의 종류(`type`)를 싣는다. 폴더 칸의 종류는 `invalid_config`, `not_found`, `rejected`, `unreadable`
// 이고 일정 칸의 종류는 `invalid_schedule` 이다. 서버가 준 `msg` 는 영어일 수 있고(일정의 `msg` 는 한국어로 고정되어 있다) 칸마다 말이 달라야 해서 화면에 그대로 보이지 않는다.

import { describeFailure, type RequestFailure } from "../api/failure";

/** 사람의 말을 보일 칸. `rest` 는 칸을 가리지 못한 실패이고 화면 위의 알림에 보인다. */
export interface SourceIssues {
  readonly name?: string;
  readonly folder?: string;
  readonly schedule?: string;
  readonly excludePatterns?: string;
  readonly group?: string;
  readonly rest?: string;
}

const FALLBACK = "입력한 값이 맞지 않습니다. 고쳐서 다시 하세요.";

// 서버가 준 `type` 을 키로 찾으므로 객체가 원래 가진 이름(`constructor` 등)에 걸리지 않도록 Map 으로 둔다.
const FOLDER_BY_TYPE: ReadonlyMap<string, string> = new Map([
  ["invalid_config", "폴더 이름의 모양이 맞지 않습니다."],
  ["not_found", "서버에 그 폴더가 없습니다."],
  ["rejected", "이 폴더는 쓸 수 없습니다. 링크이거나 폴더가 아닙니다."],
  ["unreadable", "서버가 그 폴더를 읽지 못했습니다. 폴더가 서버에 붙어 있는지 확인하세요."],
]);

/** 422 의 칸 하나. `loc` 에서 이 화면이 아는 칸 이름을 찾아 그 칸의 말을 정한다. */
function fieldIssue(loc: readonly (string | number)[], type: string): SourceIssues {
  if (loc.includes("config")) {
    return { folder: FOLDER_BY_TYPE.get(type) ?? FALLBACK };
  }
  if (loc.includes("schedule")) {
    return {
      schedule: "일정 표현식이 맞지 않습니다. 분, 시, 일, 월, 요일 다섯 칸을 띄어 쓰세요.",
    };
  }
  if (loc.includes("name")) {
    return {
      name: "이름은 영문 소문자나 숫자로 시작하고 영문 소문자, 숫자, -, _만 써서 63자까지 적습니다.",
    };
  }
  if (loc.includes("exclude_patterns")) {
    return { excludePatterns: "제외 패턴이 맞지 않습니다. 한 줄에 하나씩 쓰세요." };
  }
  if (loc.includes("connector")) {
    return { rest: "서버 폴더를 읽어 오는 기능을 쓸 수 없습니다. 서버 설정을 확인하세요." };
  }
  return { rest: FALLBACK };
}

/** 실패를 칸마다의 말로 나눈다. 같은 칸의 말이 여럿이면 처음 것만 쓴다. */
export function issuesOf(failure: RequestFailure): SourceIssues {
  if (failure.issues.length > 0) {
    let found: SourceIssues = {};
    for (const issue of failure.issues) {
      found = { ...fieldIssue(issue.loc, issue.type), ...found };
    }
    return found;
  }
  const code = failure.problem?.code;
  switch (code) {
    case "source_folder_overlap":
      return { folder: `${describeFailure(failure).message} 다른 폴더를 고르세요.` };
    case "source_already_exists":
      return { name: `${describeFailure(failure).message} 다른 이름을 적으세요.` };
    case "group_not_found":
      return { group: "그 그룹이 없습니다. 목록에서 다시 고르세요." };
    default:
      return { rest: describeFailure(failure).message };
  }
}
