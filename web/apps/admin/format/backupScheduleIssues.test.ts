// 예약 생성과 수정에서 서버가 거절한 까닭을 칸마다의 말로 나누는 규칙. 이름은 겹침(409)과 꼴, 예약어(422)가 이름 칸에, 일정은
// 서버가 쓴 글이 일정 칸에, 보관 개수는 보관 개수 칸에 서고, 칸을 가리지 못한 실패는 창 안의 알림(`rest`)이 된다.

import { describe, expect, test } from "vitest";
import { RequestFailure } from "../api/failure";
import { NAME_INVALID, NAME_RESERVED, RETENTION_INVALID } from "./backupSchedule";
import { backupScheduleIssuesOf } from "./backupScheduleIssues";

function problem(
  status: number,
  code: "validation_error" | "backup_schedule_name_taken" | "backup_schedule_not_found",
  errors?: readonly { loc: (string | number)[]; type: string; msg: string }[],
): RequestFailure {
  return new RequestFailure(status, {
    type: "about:blank",
    title: "문제",
    status,
    code,
    request_id: "req-1",
    ...(errors === undefined ? {} : { errors: [...errors] }),
  });
}

describe("422 의 칸", () => {
  test("이름의 꼴이 맞지 않으면 이름 칸에 규칙을 알린다", () => {
    const failure = problem(422, "validation_error", [
      { loc: ["body", "name"], type: "string_pattern_mismatch", msg: "english" },
    ]);

    expect(backupScheduleIssuesOf(failure)).toEqual({ name: NAME_INVALID });
  });

  test("now 와 command 는 예약어라는 까닭이 이름 칸에 선다", () => {
    const failure = problem(422, "validation_error", [
      { loc: ["body", "name"], type: "reserved_name", msg: "english" },
    ]);

    expect(backupScheduleIssuesOf(failure)).toEqual({ name: NAME_RESERVED });
  });

  test("일정이 틀리면 서버가 쓴 글이 일정 칸에 선다", () => {
    const failure = problem(422, "validation_error", [
      { loc: ["body", "schedule"], type: "invalid_schedule", msg: "분 칸의 값이 범위를 벗어났다" },
    ]);

    expect(backupScheduleIssuesOf(failure)).toEqual({ schedule: "분 칸의 값이 범위를 벗어났다" });
  });

  test("일정 칸의 다른 오류는 서버의 영어를 쓰지 않고 안내 글을 쓴다", () => {
    const failure = problem(422, "validation_error", [
      { loc: ["body", "schedule"], type: "string_type", msg: "english" },
    ]);

    expect(backupScheduleIssuesOf(failure).schedule).toBe(
      "일정이 맞지 않습니다. 다섯 칸 표현식을 고쳐 쓰세요.",
    );
  });

  test("보관 개수가 범위 밖이면 보관 개수 칸에 선다", () => {
    const failure = problem(422, "validation_error", [
      { loc: ["body", "retention"], type: "less_than_equal", msg: "english" },
    ]);

    expect(backupScheduleIssuesOf(failure)).toEqual({ retention: RETENTION_INVALID });
  });

  test("여러 칸이 한꺼번에 틀리면 칸마다 나뉘고 같은 칸은 처음 것을 쓴다", () => {
    const failure = problem(422, "validation_error", [
      { loc: ["body", "name"], type: "reserved_name", msg: "a" },
      { loc: ["body", "retention"], type: "greater_than_equal", msg: "b" },
      { loc: ["body", "name"], type: "string_pattern_mismatch", msg: "c" },
    ]);

    expect(backupScheduleIssuesOf(failure)).toEqual({
      name: NAME_RESERVED,
      retention: RETENTION_INVALID,
    });
  });

  test("칸을 가리지 못한 오류는 창 안의 알림이 된다", () => {
    const failure = problem(422, "validation_error", [
      { loc: ["body", "enable"], type: "extra_forbidden", msg: "english" },
    ]);

    expect(backupScheduleIssuesOf(failure)).toEqual({
      rest: "입력한 값이 맞지 않습니다. 고쳐서 다시 하세요.",
      requestId: "req-1",
    });
  });
});

describe("칸이 없는 실패", () => {
  test("이름이 겹치면(409) 이름 칸에 알린다", () => {
    expect(backupScheduleIssuesOf(problem(409, "backup_schedule_name_taken"))).toEqual({
      name: "같은 이름의 예약이 이미 있습니다. 다른 이름으로 생성하세요.",
    });
  });

  test("없는 예약이면(404) 창 안의 알림이 된다", () => {
    expect(backupScheduleIssuesOf(problem(404, "backup_schedule_not_found"))).toEqual({
      rest: "그 예약이 이미 없습니다. 목록을 새로 고쳐 보세요.",
      requestId: "req-1",
    });
  });

  test("응답을 받지 못했거나 알 수 없는 값이면 알림이 된다", () => {
    const unreachable = backupScheduleIssuesOf(new RequestFailure(null, null));

    expect(unreachable.rest).toBeTruthy();
    expect(backupScheduleIssuesOf("이상한 값").rest).toBeTruthy();
  });
});
