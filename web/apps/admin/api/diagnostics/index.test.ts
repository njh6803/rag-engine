// 진단 묶음을 만드는 요청이 실패했을 때 화면이 어떤 글을 보일지 가르는 판정의 시험(diag-bundle 명세 "화면", 티켓 14). 문제 응답
// 모양의 실패는 오류 코드로 가르고, 문제 응답 모양이 아닌 실패(연결이 끊긴 것, 본문이 글자뿐인 5xx)는 30초를 넘긴 것으로 본다.

import { describe, expect, test } from "vitest";
import { problem } from "../../testing/network";
import { RequestFailure } from "../failure";
import { createFailureKind } from ".";

describe("진단 묶음을 만들다 실패한 갈래", () => {
  test("응답을 받지 못한 것은 시간 초과다", () => {
    expect(createFailureKind(new RequestFailure(null, null))).toBe("timeout");
  });

  test("본문이 문제 응답 모양이 아닌 5xx 는 시간 초과다(중계가 30.1초 만에 낸 500)", () => {
    expect(createFailureKind(new RequestFailure(500, null))).toBe("timeout");
    expect(createFailureKind(new RequestFailure(504, null))).toBe("timeout");
  });

  test("이미 생성하는 중, 파일을 쓰지 못함, 폴더 없음은 오류 코드로 가른다", () => {
    expect(
      createFailureKind(
        new RequestFailure(409, problem("diagnostic_bundle_in_progress", "생성 중", 409)),
      ),
    ).toBe("in_progress");
    expect(
      createFailureKind(
        new RequestFailure(503, problem("diagnostic_bundle_write_failed", "쓰지 못함", 503)),
      ),
    ).toBe("write_failed");
    expect(
      createFailureKind(
        new RequestFailure(503, problem("diagnostic_folder_unavailable", "폴더 없음", 503)),
      ),
    ).toBe("folder_unavailable");
  });

  test("문제 응답 모양의 다른 실패는 다른 실패다", () => {
    expect(
      createFailureKind(new RequestFailure(500, problem("internal_error", "서버 오류", 500))),
    ).toBe("other");
    expect(createFailureKind(new RequestFailure(403, problem("forbidden", "권한 없음", 403)))).toBe(
      "other",
    );
  });

  test("문제 응답 모양이 아닌 4xx 는 시간 초과로 보지 않는다", () => {
    expect(createFailureKind(new RequestFailure(404, null))).toBe("other");
  });

  test("RequestFailure 가 아닌 것은 다른 실패다", () => {
    expect(createFailureKind(new Error("boom"))).toBe("other");
  });
});
