import { describe, expect, test } from "vitest";
import { failureOf } from "../api/failure";
import { emptyEvidence, type QueryForm, queryCheck, queryIssuesOf } from "./evaluationForms";

const SOURCES = ["nas-policies"];

function formWith(line: Partial<QueryForm["evidence"][number]>): QueryForm {
  return {
    query: "질의",
    style: null,
    tags: "",
    evidence: [{ ...emptyEvidence(7), key: "a.pdf", ...line }],
  };
}

function refusedAt(...loc: (string | number)[]) {
  return failureOf(422, {
    type: "about:blank",
    title: "틀린 요청",
    status: 422,
    code: "validation_error",
    request_id: "0190f2c1-0000-7000-8000-000000000001",
    errors: [{ loc, msg: "틀렸습니다", type: "value_error" }],
  });
}

describe("글귀와 쪽의 상한", () => {
  const tooLong = "글귀는 2,000자 이하로 적습니다.";
  const tooBig = "쪽은 1 이상 2147483647 이하의 정수로 적습니다.";

  test("글귀는 앞뒤 빈칸을 뺀 글자 수가 2,000자까지다", () => {
    const fits = formWith({ passage: ` ${"𠮷".repeat(2000)} ` });
    const over = formWith({ passage: "가".repeat(2001) });

    expect(queryCheck(fits, SOURCES)).toBeNull();
    expect(queryCheck(over, SOURCES)?.evidence?.get(7)).toEqual({ passage: tooLong });
  });

  test("쪽은 2147483647 까지다", () => {
    const fits = formWith({ kind: "page", page: "2147483647" });
    const over = formWith({ kind: "page", page: "2147483648" });

    expect(queryCheck(fits, SOURCES)).toBeNull();
    expect(queryCheck(over, SOURCES)?.evidence?.get(7)).toEqual({ page: tooBig });
  });
});

describe("서버가 짚은 칸", () => {
  test.each(["source", "key", "passage", "page"] as const)(
    "기대 근거의 %s 칸에 알린다",
    (field) => {
      const issues = queryIssuesOf(formWith({}), refusedAt("body", "evidence", 0, field));

      expect(Object.keys(issues.evidence?.get(7) ?? {})).toEqual([field]);
    },
  );

  test("칸을 짚지 않은 기대 근거의 잘못은 창 위쪽에 알린다", () => {
    const issues = queryIssuesOf(formWith({}), refusedAt("body", "evidence"));

    expect(issues.evidence).toBeUndefined();
    expect(issues.rest).toBe("입력한 값이 맞지 않습니다. 고쳐서 다시 하세요.");
  });
});
