// 그룹 화면의 글을 정하는 규칙의 시험(group-kb 명세 "화면"의 오류 문장 표, 티켓 05). 서버의 거절이 칸마다의 화면 문장이 되는지,
// 보관 기간이 끝나는 날과 경고 문장, 첫 선택과 주소 질의의 읽기를 본다.

import { describe, expect, test } from "vitest";
import { failureOf, unreachable } from "../api/failure";
import { aGroup, inKnowledgeBases } from "../testing/groups";
import {
  defaultGroupOf,
  DESCRIPTION_RULE,
  endDate,
  GROUP_DELETED,
  groupParamOf,
  isGone,
  isUnused,
  isUuidShape,
  issuesOf,
  knowledgeBaseNames,
  moveLinesOf,
  NAME_RULE,
  NAME_TAKEN,
  unsearchableWarning,
} from "./groups";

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
    errors: locs.map((loc) => ({
      loc: ["body", ...loc],
      type: "string_too_long",
      msg: "영어 문구",
    })),
  });
}

describe("issuesOf", () => {
  test("이름 칸의 422 는 이름 규칙 문장이 되고 서버의 영어 글은 쓰지 않는다", () => {
    expect(issuesOf(invalid(["name"]))).toEqual({ name: NAME_RULE });
    expect(NAME_RULE).toBe(
      "이름은 1자 이상 50자 이하로 적습니다. 줄 바꿈과 UUID 모양의 글자는 쓸 수 없습니다.",
    );
  });

  test("설명 칸의 422 는 설명 규칙 문장이 된다", () => {
    expect(issuesOf(invalid(["description"]))).toEqual({ description: DESCRIPTION_RULE });
    expect(DESCRIPTION_RULE).toBe("설명은 500자 이하로 적습니다.");
  });

  test("두 칸이 함께 거절되면 두 문장이 모두 선다", () => {
    expect(issuesOf(invalid(["name"], ["description"]))).toEqual({
      name: NAME_RULE,
      description: DESCRIPTION_RULE,
    });
  });

  test("이 화면이 모르는 칸의 422 는 칸을 가리지 못한 실패다", () => {
    expect(issuesOf(invalid(["color"]))).toEqual({
      rest: "입력한 값이 맞지 않습니다. 고쳐서 다시 하세요.",
    });
  });

  test("이름이 겹치는 409 는 이름 칸의 문장이 된다", () => {
    const failure = failureOf(409, { ...BASE, status: 409, code: "group_name_taken" });

    expect(issuesOf(failure)).toEqual({ name: NAME_TAKEN });
    expect(NAME_TAKEN).toBe("같은 이름의 그룹이 이미 있습니다.");
  });

  test("그룹이 없는 404 는 삭제되었다는 문장이 된다", () => {
    const failure = failureOf(404, { ...BASE, status: 404, code: "group_not_found" });

    expect(issuesOf(failure)).toEqual({ rest: GROUP_DELETED });
    expect(GROUP_DELETED).toBe("이 그룹이 삭제되었습니다. 목록을 다시 확인하세요.");
  });

  test("기본 그룹을 막는 409 와 남은 것이 있는 409 는 코드의 말이 된다", () => {
    const protectedGroup = failureOf(409, { ...BASE, status: 409, code: "group_protected" });
    const notEmpty = failureOf(409, { ...BASE, status: 409, code: "group_not_empty" });

    expect(issuesOf(protectedGroup).rest).toBe("기본 그룹은 삭제할 수 없습니다.");
    expect(issuesOf(notEmpty).rest).toBe(
      "문서나 원천이 남은 그룹은 삭제할 수 없습니다. 비운 뒤에 삭제하세요.",
    );
  });

  test("서버에 닿지 못한 실패는 칸을 가리지 못한 실패다", () => {
    expect(issuesOf(unreachable(new Error("끊김"))).rest).toMatch(/서버/u);
  });
});

describe("isGone", () => {
  test("404 group_not_found 만 없는 그룹으로 본다", () => {
    expect(isGone(failureOf(404, { ...BASE, status: 404, code: "group_not_found" }))).toBe(true);
    expect(isGone(failureOf(404, { ...BASE, status: 404, code: "document_not_found" }))).toBe(
      false,
    );
    expect(isGone(unreachable(new Error("끊김")))).toBe(false);
    expect(isGone(null)).toBe(false);
  });
});

describe("endDate", () => {
  test("보관 기간이 끝나는 날을 월-일 꼴로 적는다", () => {
    expect(endDate("2026-12-28T12:00:00Z")).toBe("12-28");
    expect(endDate("2027-01-05T12:00:00Z")).toBe("01-05");
  });
});

describe("든 지식베이스", () => {
  test("이름을 쉼표로 잇고 하나도 없으면 쓰지 않은 그룹이다", () => {
    const used = aGroup("설비", { knowledge_bases: inKnowledgeBases("전사", "설비") });

    expect(knowledgeBaseNames(used)).toBe("전사, 설비");
    expect(isUnused(used)).toBe(false);
    expect(knowledgeBaseNames(aGroup("빈"))).toBe("");
    expect(isUnused(aGroup("빈"))).toBe(true);
  });

  test("어느 지식베이스에도 들지 않은 그룹에만 검색되지 않는다는 경고가 있다", () => {
    expect(unsearchableWarning(aGroup("보관 문서"))).toBe(
      "보관 문서 그룹은 어느 지식베이스에도 들어 있지 않아 올린 문서가 검색되지 않습니다.",
    );
    expect(
      unsearchableWarning(aGroup("설비", { knowledge_bases: inKnowledgeBases("설비") })),
    ).toBeNull();
  });
});

describe("defaultGroupOf", () => {
  test("기본 그룹을 고르고 없으면 첫 그룹이며 목록이 비면 null 이다", () => {
    const first = aGroup("가");
    const standard = aGroup("나", { is_default: true });

    expect(defaultGroupOf([first, standard])).toBe(standard);
    expect(defaultGroupOf([first, aGroup("다")])).toBe(first);
    expect(defaultGroupOf([])).toBeNull();
  });
});

describe("isUuidShape", () => {
  test("8-4-4-4-12 꼴의 16진수만 UUID 모양으로 본다", () => {
    expect(isUuidShape("0190f2c1-0000-7000-8000-0000000000a1")).toBe(true);
    expect(isUuidShape("0190F2C1-0000-7000-8000-0000000000A1")).toBe(true);
    expect(isUuidShape("설비-매뉴얼")).toBe(false);
    expect(isUuidShape("0190f2c1-0000-7000-8000-0000000000a1x")).toBe(false);
    expect(isUuidShape("")).toBe(false);
  });
});

describe("groupParamOf", () => {
  const ID = "0190f2c1-0000-7000-8000-0000000000a1";

  test("주소의 group 질의가 UUID 모양이면 그 UUID 를 돌려준다", () => {
    expect(groupParamOf(`?group=${ID}`)).toBe(ID);
    expect(groupParamOf(`?q=가&group=${ID}`)).toBe(ID);
  });

  test("대문자 UUID 는 소문자로 바꾼다", () => {
    expect(groupParamOf(`?group=${ID.toUpperCase()}`)).toBe(ID);
  });

  test("질의가 없거나 UUID 모양이 아니면 null(모든 그룹)이다", () => {
    expect(groupParamOf("")).toBeNull();
    expect(groupParamOf("?group=")).toBeNull();
    expect(groupParamOf("?group=설비")).toBeNull();
    expect(groupParamOf(`?group=${ID}x`)).toBeNull();
  });
});

describe("원천 그룹 바꾸기 확인 창의 줄", () => {
  const from = aGroup("전사 공통", { knowledge_bases: inKnowledgeBases("전사 지식") });

  test("새 그룹만 든 지식베이스가 없으면 수집 중이라고 말하지 않는다", () => {
    const to = aGroup("platform", { knowledge_bases: inKnowledgeBases("전사 지식") });

    expect(moveLinesOf(12, from, to)).toEqual([
      "문서 12건이 전사 공통에서 platform 그룹으로 옮겨집니다.",
      "전사 지식 지식베이스에는 두 그룹이 모두 들어 있어 이 문서들이 그대로 검색됩니다.",
    ]);
  });

  test("새 그룹만 든 지식베이스가 있으면 새로 만드는 동안 수집 중이라고 알린다", () => {
    const to = aGroup("engineering", { knowledge_bases: inKnowledgeBases("개발 문서") });

    expect(moveLinesOf(12, from, to).at(-1)).toBe(
      "옮기는 동안 이 문서들이 수집 중으로 보이고, 개발 문서에서는 새 조각이 다 생길 때까지 일부가 검색에 나오지 않습니다.",
    );
  });
});
