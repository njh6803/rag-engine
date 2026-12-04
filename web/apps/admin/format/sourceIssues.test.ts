import { describe, expect, test } from "vitest";
import { failureOf, RequestFailure } from "../api/failure";
import { issuesOf } from "./sourceIssues";

const BASE = {
  type: "about:blank",
  title: "문제",
  request_id: "0190f2c1-aaaa-7000-8000-00000000007a",
} as const;

function invalid(loc: (string | number)[], type: string): RequestFailure {
  return failureOf(422, {
    ...BASE,
    status: 422,
    code: "validation_error",
    errors: [{ loc: ["body", ...loc], type, msg: "서버가 준 글" }],
  });
}

function conflict(code: string, status = 409): RequestFailure {
  return failureOf(status, { ...BASE, status, code });
}

describe("원천을 만들거나 고칠 때 서버가 거절한 까닭", () => {
  test.each([
    ["invalid_config", "폴더 이름의 모양이 맞지 않습니다."],
    ["not_found", "서버에 그 폴더가 없습니다."],
    ["rejected", "이 폴더는 쓸 수 없습니다. 링크이거나 폴더가 아닙니다."],
    ["unreadable", "서버가 그 폴더를 읽지 못했습니다. 폴더가 서버에 붙어 있는지 확인하세요."],
  ])("폴더 칸의 422 %s 는 사람의 말로 폴더 칸에 보인다", (type, message) => {
    expect(issuesOf(invalid(["config"], type))).toEqual({ folder: message });
  });

  test("일정 칸의 422 는 일정 칸에 보인다", () => {
    expect(issuesOf(invalid(["schedule"], "invalid_schedule"))).toEqual({
      schedule: "일정 표현식이 맞지 않습니다. 분, 시, 일, 월, 요일 다섯 칸을 띄어 쓰세요.",
    });
  });

  test("이름 칸의 422 는 이름의 규칙을 알려 준다", () => {
    expect(issuesOf(invalid(["name"], "string_pattern_mismatch"))).toEqual({
      name: "이름은 영문 소문자나 숫자로 시작하고 영문 소문자, 숫자, -, _만 써서 63자까지 적습니다.",
    });
  });

  test("제외 패턴 칸의 422 는 제외 패턴 칸에 보인다", () => {
    expect(issuesOf(invalid(["exclude_patterns", 1], "string_type"))).toEqual({
      excludePatterns: "제외 패턴이 맞지 않습니다. 한 줄에 하나씩 쓰세요.",
    });
  });

  test("커넥터를 쓸 수 없다는 422 는 그 말을 알린다", () => {
    expect(issuesOf(invalid(["connector"], "connector_unavailable"))).toEqual({
      rest: "서버 폴더를 읽어 오는 기능을 쓸 수 없습니다. 서버 설정을 확인하세요.",
    });
  });

  test("겹치는 폴더의 409 는 폴더 칸에 보인다", () => {
    expect(issuesOf(conflict("source_folder_overlap"))).toEqual({
      folder: "다른 원천이 쓰는 폴더와 겹칩니다. 다른 폴더를 고르세요.",
    });
  });

  test("같은 이름의 409 는 이름 칸에 보인다", () => {
    expect(issuesOf(conflict("source_already_exists"))).toEqual({
      name: "같은 이름의 원천이 이미 있습니다. 다른 이름을 적으세요.",
    });
  });

  test("없는 그룹의 404 는 그룹 칸에 보인다", () => {
    expect(issuesOf(conflict("group_not_found", 404))).toEqual({
      group: "그 그룹이 없습니다. 목록에서 다시 고르세요.",
    });
  });

  test("같은 칸의 거절이 여럿이면 서버가 먼저 준 것의 말만 쓴다", () => {
    const failure = failureOf(422, {
      ...BASE,
      status: 422,
      code: "validation_error",
      errors: [
        { loc: ["body", "config"], type: "not_found", msg: "첫째" },
        { loc: ["body", "config"], type: "rejected", msg: "둘째" },
      ],
    });

    expect(issuesOf(failure)).toEqual({ folder: "서버에 그 폴더가 없습니다." });
  });

  test("칸을 가리지 못하는 실패는 알림 글로 남긴다", () => {
    expect(issuesOf(conflict("source_deleted"))).toEqual({ rest: "지운 원천입니다." });
    expect(issuesOf(new RequestFailure(null, null))).toEqual({
      rest: "서버에 닿지 못했습니다. 잠시 뒤에 다시 하세요.",
    });
  });

  test("모르는 종류의 422 는 일반 문구를 알림 글로 남긴다", () => {
    expect(issuesOf(invalid(["config"], "something_new"))).toEqual({
      folder: "입력한 값이 맞지 않습니다. 고쳐서 다시 하세요.",
    });
  });

  test("객체가 원래 가진 이름과 같은 종류도 모르는 종류로 다룬다", () => {
    expect(issuesOf(invalid(["config"], "constructor"))).toEqual({
      folder: "입력한 값이 맞지 않습니다. 고쳐서 다시 하세요.",
    });
  });
});
