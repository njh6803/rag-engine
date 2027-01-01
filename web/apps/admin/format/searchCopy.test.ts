// 검색 사본을 채우는 진행의 말과, 지식베이스 화면에 "검색을 준비하는 중입니다"(보드 kb-preparing)가 서는 때(qdrant-search
// 명세 "화면: 지식베이스").

import { describe, expect, test } from "vitest";
import { chunkProgressText, preparingCopyOf } from "./searchCopy";

describe("조각 수의 문장", () => {
  test("채운 수와 전체를 천 단위로 끊어 적는다", () => {
    expect(chunkProgressText({ filled_chunks: 11200, total_chunks: 18902 })).toBe(
      "11,200 / 18,902 조각",
    );
  });
});

describe("지식베이스 화면의 검색 준비", () => {
  test.each(["filling", "waiting"] as const)("%s 이고 조각이 있으면 그 진행을 낸다", (state) => {
    const copy = { state, total_chunks: 10, filled_chunks: 0 };
    expect(preparingCopyOf({ search_copy: copy })).toEqual(copy);
  });

  test.each([
    ["다 채운 사본", { state: "ready", total_chunks: 10, filled_chunks: 10 }],
    ["조각이 하나도 없는 지식베이스", { state: "waiting", total_chunks: 0, filled_chunks: 0 }],
    ["현재 색인 버전이 없는 지식베이스", null],
  ] as const)("%s 에는 알림이 없다", (_, copy) => {
    expect(preparingCopyOf({ search_copy: copy })).toBeNull();
  });
});
