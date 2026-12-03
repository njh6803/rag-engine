// 토큰 발급이 거절된 까닭을 칸마다의 말로 바꾸는 규칙의 시험(admin 명세 "토큰", "오류 코드", 티켓 12).

import { describe, expect, test } from "vitest";
import { failureOf } from "../api/failure";
import { issuesOf } from "./tokenIssues";

const BASE = {
  type: "about:blank",
  title: "문제",
  request_id: "0190f2c1-0000-7000-8000-000000000001",
} as const;

function invalid(...locs: string[][]) {
  return failureOf(422, {
    ...BASE,
    status: 422,
    code: "validation_error",
    errors: locs.map((loc) => ({ loc: ["body", ...loc], type: "value_error", msg: "영어 문구" })),
  });
}

describe("issuesOf", () => {
  test("이름 칸의 거절은 이름 칸의 말이 된다", () => {
    expect(issuesOf(invalid(["name"]))).toEqual({
      name: "이름은 1자 이상 200자 이하로 적으세요.",
    });
  });

  test("만료 시각 칸의 거절은 만료 시각 칸의 말이 된다", () => {
    expect(issuesOf(invalid(["expires_at"]))).toEqual({
      expiresAt: "만료 시각이 맞지 않습니다. 2027-05-31 00:00 꼴로 앞날을 적으세요.",
    });
  });

  test("admin 토큰에 지식베이스를 준 거절은 지식베이스 칸의 말이 된다", () => {
    expect(issuesOf(invalid(["knowledge_bases"]))).toEqual({
      knowledgeBases: "admin 토큰에는 지식베이스를 가릴 수 없습니다.",
    });
  });

  test("계약에 없는 키를 보낸 거절(extra_forbidden)은 칸을 가리지 못한 실패다", () => {
    const failure = failureOf(422, {
      ...BASE,
      status: 422,
      code: "validation_error",
      errors: [{ loc: ["body", "knowledge_base"], type: "extra_forbidden", msg: "x" }],
    });

    expect(issuesOf(failure)).toEqual({
      rest: "입력한 값이 맞지 않습니다. 고쳐서 다시 하세요.",
    });
  });

  test("없는 지식베이스는 지식베이스 칸의 말이 된다", () => {
    const failure = failureOf(404, { ...BASE, status: 404, code: "knowledge_base_not_found" });

    expect(issuesOf(failure)).toEqual({
      knowledgeBases: "그 지식베이스가 없습니다. 목록에서 다시 고르세요.",
    });
  });

  test("그 밖의 실패는 칸을 가리지 않고 코드의 말을 낸다", () => {
    const failure = failureOf(500, { ...BASE, status: 500, code: "internal_error" });

    expect(issuesOf(failure)).toEqual({ rest: "서버에 문제가 생겼습니다. 잠시 뒤에 다시 하세요." });
  });

  test("응답을 받지 못한 실패도 칸을 가리지 않는다", () => {
    expect(issuesOf(failureOf(502, "<html>"))).toEqual({
      rest: "서버에 닿지 못했습니다. 잠시 뒤에 다시 하세요.",
    });
  });
});
