// UUID 견본의 규칙. 이름이 같으면 같은 UUID 이고 다르면 다른 UUID 이며, 모두 UUID 모양이다.

import { describe, expect, test } from "vitest";
import { aGroupId, aKnowledgeBaseId, isUuid } from "./ids";

describe("UUID 견본", () => {
  test("같은 이름은 같은 UUID 이고 다른 이름은 다른 UUID 다", () => {
    expect(aKnowledgeBaseId("default")).toBe(aKnowledgeBaseId("default"));
    expect(aKnowledgeBaseId("default")).not.toBe(aKnowledgeBaseId("wiki"));
    expect(aKnowledgeBaseId("default")).not.toBe(aGroupId("default"));
  });

  test("모두 UUID 모양이고 이름은 UUID 모양이 아니다", () => {
    for (const name of ["default", "영업 지원", "wiki", "a"]) {
      expect(isUuid(aKnowledgeBaseId(name))).toBe(true);
      expect(isUuid(aGroupId(name))).toBe(true);
    }
    expect(isUuid("default")).toBe(false);
  });
});
