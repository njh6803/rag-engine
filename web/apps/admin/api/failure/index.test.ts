// 요청이 데이터 대신 돌려준 것(admin 명세 "오류 코드", "화면"). 서버의 Problem Details 는 그 코드의 말로, 모르는 코드는 서버가 준
// 제목과 문구로, Problem Details 가 아닌 응답은 "서버에 닿지 못했습니다"로 보인다.

import { describe, expect, test } from "vitest";
import { describeFailure, failureOf, RequestFailure, UNREACHABLE, unreachable } from "./index.ts";

const REQUEST_ID = "0190f2c1-0000-7000-8000-000000000001";

function problemBody(code: string, extra: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    type: "about:blank",
    title: "서버가 준 제목",
    status: 409,
    code,
    request_id: REQUEST_ID,
    ...extra,
  };
}

describe("Problem Details", () => {
  test("아는 코드는 그 코드의 말을 보이고 요청 식별자를 함께 돌려준다", () => {
    const failure = failureOf(409, problemBody("source_already_exists"));

    expect(describeFailure(failure)).toEqual({
      message: "같은 이름의 원천이 이미 있습니다.",
      requestId: REQUEST_ID,
    });
    expect(failure.status).toBe(409);
  });

  test("모르는 코드는 서버가 준 제목과 문구를 그대로 보인다", () => {
    const failure = failureOf(
      409,
      problemBody("brand_new_code", { detail: "새로 생긴 사유입니다." }),
    );

    expect(describeFailure(failure).message).toBe("서버가 준 제목 새로 생긴 사유입니다.");
  });

  test("모르는 코드에 문구가 없으면 제목만 보인다", () => {
    const failure = failureOf(409, problemBody("brand_new_code"));

    expect(describeFailure(failure).message).toBe("서버가 준 제목");
  });

  test("422 는 칸마다의 잘못을 들고 있다", () => {
    const failure = failureOf(
      422,
      problemBody("validation_error", {
        status: 422,
        errors: [{ loc: ["body", "name"], type: "missing", msg: "Field required" }],
      }),
    );

    expect(failure.issues).toEqual([
      { loc: ["body", "name"], type: "missing", msg: "Field required" },
    ]);
  });
});

describe("Problem Details 가 아닌 응답", () => {
  test.each([
    ["글자뿐인 500", "Internal Server Error"],
    ["HTML 504", "<html><body>504 Gateway Time-out</body></html>"],
    ["빈 본문", undefined],
    ["코드가 없는 JSON", { message: "nope" }],
    ["요청 식별자가 없는 JSON", { title: "x", status: 500, code: "internal_error" }],
  ])("%s 는 서버에 닿지 못했다고 보인다", (_name, body) => {
    const failure = failureOf(500, body);

    expect(failure.problem).toBeNull();
    expect(describeFailure(failure)).toEqual({ message: UNREACHABLE, requestId: null });
  });

  test("네트워크 실패도 같다", () => {
    const failure = unreachable(new TypeError("fetch failed"));

    expect(failure).toBeInstanceOf(RequestFailure);
    expect(failure.status).toBeNull();
    expect(describeFailure(failure)).toEqual({ message: UNREACHABLE, requestId: null });
  });

  test("요청 실패가 아닌 것을 받아도 서버에 닿지 못했다고 보인다", () => {
    expect(describeFailure(new Error("뭔가 깨졌다"))).toEqual({
      message: UNREACHABLE,
      requestId: null,
    });
  });
});
