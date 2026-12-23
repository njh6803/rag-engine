// 오류 코드마다 사람의 말(admin 명세 "오류 코드"). 계약 파일(`openapi.json`)의 코드를 읽어, 계약의 코드가 모두 말을 가졌고
// 계약에 없는 코드에 말이 남아 있지 않은지 맞대어 본다. 서버에 코드를 더하는 티켓이 이 화면의 말을 빠뜨리면 여기서 빨개진다.

import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";
import { codesWithMessages, messageOfCode, UNREACHABLE } from "./messages.ts";

function contractCodes(): string[] {
  const text = readFileSync(new URL("../../../../../openapi.json", import.meta.url), "utf8");
  const contract: unknown = JSON.parse(text);
  if (
    typeof contract !== "object" ||
    contract === null ||
    !("components" in contract) ||
    typeof contract.components !== "object" ||
    contract.components === null ||
    !("schemas" in contract.components) ||
    typeof contract.components.schemas !== "object" ||
    contract.components.schemas === null ||
    !("ErrorCode" in contract.components.schemas)
  ) {
    throw new Error("계약 파일에서 ErrorCode 를 찾지 못했다");
  }
  const schema = contract.components.schemas.ErrorCode;
  if (
    typeof schema !== "object" ||
    schema === null ||
    !("enum" in schema) ||
    !Array.isArray(schema.enum)
  ) {
    throw new Error("ErrorCode 에 enum 이 없다");
  }
  return schema.enum.filter((code): code is string => typeof code === "string");
}

describe("오류 코드의 말", () => {
  test("계약의 오류 코드가 모두 말을 가졌다", () => {
    const missing = contractCodes().filter((code) => messageOfCode(code) === null);

    expect(missing, "말이 없는 코드(api/failure/messages.ts 에 더한다)").toEqual([]);
  });

  test("계약에 없는 코드에는 말이 남아 있지 않다", () => {
    const known = new Set(contractCodes());
    const stale = codesWithMessages().filter((code) => !known.has(code));

    expect(stale, "계약에 없는 코드(api/failure/messages.ts 에서 뺀다)").toEqual([]);
  });

  test("그룹의 새 코드 셋은 화면이 정한 문장을 가졌다", () => {
    expect(messageOfCode("group_name_taken")).toBe("같은 이름의 그룹이 이미 있습니다.");
    expect(messageOfCode("group_not_empty")).toBe(
      "문서나 원천이 남은 그룹은 삭제할 수 없습니다. 비운 뒤에 삭제하세요.",
    );
    expect(messageOfCode("group_protected")).toBe("기본 그룹은 삭제할 수 없습니다.");
  });

  test("지식베이스를 생성할 때의 새 코드 셋은 화면이 정한 문장을 가졌다", () => {
    expect(messageOfCode("knowledge_base_name_taken")).toBe(
      "같은 이름의 지식베이스가 이미 있습니다.",
    );
    expect(messageOfCode("min_score_requires_reranker")).toBe(
      "최소 점수 기본값이 있는 지식베이스는 리랭커를 끌 수 없습니다. 최소 점수 기본값을 비우거나 리랭커를 켜 두세요.",
    );
    expect(messageOfCode("reranker_not_installed")).toBe("설치에 리랭커 서버가 없습니다.");
  });

  test("기본 지식베이스를 삭제하려 할 때의 새 코드는 화면이 정한 문장을 가졌다", () => {
    expect(messageOfCode("knowledge_base_protected")).toBe("기본 지식베이스는 삭제할 수 없습니다.");
  });

  test("group-kb 의 새 오류 코드 일곱이 모두 계약과 표에 있다", () => {
    const added = [
      "group_name_taken",
      "group_not_empty",
      "group_protected",
      "knowledge_base_name_taken",
      "min_score_requires_reranker",
      "reranker_not_installed",
      "knowledge_base_protected",
    ];

    expect(added.filter((code) => !contractCodes().includes(code))).toEqual([]);
    expect(added.filter((code) => messageOfCode(code) === null)).toEqual([]);
  });

  test("계약을 읽었다면 코드가 하나 이상이다", () => {
    expect(contractCodes().length).toBeGreaterThan(0);
  });

  test("모르는 코드에는 말이 없다", () => {
    expect(messageOfCode("not_a_code")).toBeNull();
    expect(messageOfCode("__proto__")).toBeNull();
  });

  test("말은 모두 마침표로 끝나는 완성된 문장이다", () => {
    for (const code of codesWithMessages()) {
      expect(messageOfCode(code), code).toMatch(/\.$/);
    }
    expect(UNREACHABLE).toMatch(/\.$/);
  });
});
