// 백업 예약을 생성하거나 수정할 때 서버가 거절한 까닭을 칸마다 사람의 말로 바꾼다(backup-upgrade 명세 "백업 예약", "관리 API",
// 티켓 14). 이름이 겹치면 409 `backup_schedule_name_taken`이고 이름 칸에, 이름의 꼴이 맞지 않거나 `now`와 `command`이면 422가
// 이름 칸에, 일정이 틀리면 422 `invalid_schedule`이 일정 칸에, 보관 개수가 범위 밖이면 422가 보관 개수 칸에 선다. 일정은 서버가
// 쓴 한국어 글을 그대로 보이고, 이름과 보관 개수는 화면이 먼저 보는 같은 글을 쓴다. 칸을 가리지 못한 실패(없는 예약 404, 서버
// 오류, 응답을 받지 못함)는 창 안의 알림에 보이고, 그 알림은 서버가 준 요청 식별자를 함께 싣는다.

import { describeFailure, RequestFailure } from "../api/failure";
import { NAME_INVALID, NAME_RESERVED, RETENTION_INVALID } from "./backupSchedule";

/** 사람의 말을 보일 칸. `rest` 는 칸을 가리지 못한 실패이고 창 안의 알림에 보인다. */
export interface BackupScheduleIssues {
  readonly name?: string;
  readonly schedule?: string;
  readonly retention?: string;
  readonly rest?: string;
  /** `rest` 알림에 싣는 요청 식별자. 서버에 닿지 못했으면 없다. */
  readonly requestId?: string;
}

const SCHEDULE_FALLBACK = "일정이 맞지 않습니다. 다섯 칸 표현식을 고쳐 쓰세요.";
const FALLBACK = "입력한 값이 맞지 않습니다. 고쳐서 다시 하세요.";

interface Issue {
  readonly loc: readonly (string | number)[];
  readonly type: string;
  readonly msg: string;
}

/** 422 의 칸 하나. `loc` 에서 이 창이 아는 칸 이름을 찾아 그 칸의 말을 정한다. */
function fieldIssue(issue: Issue): BackupScheduleIssues {
  if (issue.loc.includes("name")) {
    return { name: issue.type === "reserved_name" ? NAME_RESERVED : NAME_INVALID };
  }
  if (issue.loc.includes("schedule")) {
    return { schedule: issue.type === "invalid_schedule" ? issue.msg : SCHEDULE_FALLBACK };
  }
  if (issue.loc.includes("retention")) {
    return { retention: RETENTION_INVALID };
  }
  return { rest: FALLBACK };
}

/** 칸을 가리지 못한 실패. 사람의 말과 요청 식별자다. */
function restOf(failure: unknown, message?: string): BackupScheduleIssues {
  const described = describeFailure(failure);
  const text = message ?? described.message;
  return described.requestId === null
    ? { rest: text }
    : { rest: text, requestId: described.requestId };
}

/** 실패를 칸마다의 말로 나눈다. 같은 칸의 말이 여럿이면 처음 것만 쓴다. */
export function backupScheduleIssuesOf(failure: unknown): BackupScheduleIssues {
  if (!(failure instanceof RequestFailure)) {
    return restOf(failure);
  }
  if (failure.issues.length > 0) {
    let found: BackupScheduleIssues = {};
    for (const issue of failure.issues.toReversed()) {
      found = { ...found, ...fieldIssue(issue) };
    }
    return found.rest === undefined ? found : { ...found, ...restOf(failure, found.rest) };
  }
  if (failure.problem?.code === "backup_schedule_name_taken") {
    return { name: describeFailure(failure).message };
  }
  return restOf(failure);
}
