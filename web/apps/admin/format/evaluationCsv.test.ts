// CSV 로 올리고 내려받는 화면이 짓는 글(eval-screen 명세 "CSV", "화면"의 "평가 세트", 티켓 08). 틀린 곳의 까닭마다의 문장,
// 올린 뒤의 확인 필요 문장, 상한을 넘긴 문장, "CSV 양식 내려받기"의 파일이다.

import { readFileSync } from "node:fs";
import { describe, expect, test } from "vitest";
import type { CsvLine, NeedsCheck } from "../api/evaluations";
import {
  csvLineText,
  importedNeedsCheckText,
  needsCheckNote,
  TEMPLATE_CSV,
  templateHref,
  tooManyQueriesText,
} from "./evaluationCsv";

function line(fields: Partial<CsvLine> & Pick<CsvLine, "reason">): CsvLine {
  return { line: 2, column: null, value: null, cells: null, ...fields };
}

function text(fields: Partial<CsvLine> & Pick<CsvLine, "reason">): string {
  const found = csvLineText(line(fields));
  return `${found.value ?? ""}${found.text}`;
}

/** 계약 파일이 적은 까닭 코드. */
function contractReasons(): string[] {
  const file = readFileSync(new URL("../../../../openapi.json", import.meta.url), "utf8");
  const contract: unknown = JSON.parse(file);
  const found: unknown = ["components", "schemas", "CsvReason", "enum"].reduce<unknown>(
    (at, name) => (typeof at === "object" && at !== null ? Reflect.get(at, name) : undefined),
    contract,
  );
  if (!Array.isArray(found)) {
    throw new Error("계약 파일에서 CsvReason 을 찾지 못했다");
  }
  return found.filter((code): code is string => typeof code === "string");
}

describe("틀린 곳의 까닭 문장", () => {
  test.each<[Partial<CsvLine> & Pick<CsvLine, "reason">, string]>([
    [
      { reason: "column_missing", column: "key" },
      "머리 줄에 이 칸 이름이 없습니다. 머리 줄에 적으세요.",
    ],
    [
      { reason: "column_unknown", value: "qurey" },
      "qurey는 모르는 칸 이름입니다. 이름을 고치거나 그 칸을 지우세요.",
    ],
    [
      { reason: "column_unknown", value: "" },
      "머리 줄에 이름이 빈 칸이 있습니다. 이름을 적거나 그 칸을 지우세요.",
    ],
    [
      { reason: "column_duplicated", column: "query" },
      "머리 줄에 같은 칸 이름이 두 번 있습니다. 하나만 남기세요.",
    ],
    [
      { reason: "unreadable_line" },
      "이 줄부터 읽지 못했습니다. 따옴표가 바르게 닫혔는지 확인하세요.",
    ],
    [
      { reason: "cell_count_mismatch", cells: 9 },
      "칸이 9개입니다. 8개여야 합니다. 글귀에 쉼표가 있으면 따옴표로 감싸세요.",
    ],
    [{ reason: "required", column: "source" }, "비어 있습니다. 원천 이름을 적으세요."],
    [{ reason: "required", column: "key" }, "비어 있습니다. 문서 키를 적으세요."],
    [{ reason: "required", column: "query" }, "비어 있습니다. 질의를 적으세요."],
    [{ reason: "too_long", column: "query" }, "1,000자를 넘습니다. 질의를 줄여 적으세요."],
    [{ reason: "too_long", column: "passage" }, "2,000자를 넘습니다. 글귀를 줄여 적으세요."],
    [{ reason: "too_long", column: "tags" }, "50자를 넘는 꼬리표가 있습니다. 줄여 적으세요."],
    [
      { reason: "invalid_character", column: "key" },
      "저장할 수 없는 글자가 들었습니다. 지우고 다시 적으세요.",
    ],
    [{ reason: "too_many_tags", column: "tags" }, "꼬리표는 20개까지입니다."],
    [
      { reason: "style_unknown", column: "style", value: "문장" },
      "문장은 쓸 수 없습니다. 문장형이나 키워드형을 적거나 비우세요.",
    ],
    [{ reason: "page_not_a_number", column: "page", value: "십이" }, "십이는 숫자가 아닙니다."],
    [
      { reason: "page_out_of_range", column: "page", value: "0" },
      "0은 쪽 번호로 쓸 수 없습니다. 1 이상의 숫자를 적으세요.",
    ],
    [
      { reason: "passage_and_page", column: "passage" },
      "글귀와 쪽을 함께 적었습니다. 하나만 적으세요.",
    ],
    [
      { reason: "group_mismatch", column: "style" },
      "같은 묶음의 첫 줄과 다릅니다. 첫 줄과 같게 적거나 비우세요.",
    ],
    [{ reason: "too_many_evidence" }, "질의 하나의 기대 근거는 20개까지입니다."],
  ])("%o", (fields, expected) => {
    expect(text(fields)).toBe(expected);
  });

  test("파일에 적힌 값은 따로 내어 화면이 다르게 보일 수 있다", () => {
    expect(csvLineText(line({ reason: "page_not_a_number", value: "십이" }))).toEqual({
      value: "십이",
      text: "는 숫자가 아닙니다.",
    });
  });

  test("계약의 까닭 코드는 모두 제 문장이 있다", () => {
    const fallback = csvLineText({ ...line({ reason: "required" }), reason: "future_reason" }).text;
    for (const reason of contractReasons()) {
      const found = csvLineText({ ...line({ reason: "required" }), reason, value: "값", cells: 3 });
      expect(found.text, reason).not.toBe(fallback);
    }
  });

  test("화면이 모르는 까닭은 코드를 함께 보인다", () => {
    expect(csvLineText({ ...line({ reason: "required" }), reason: "future_reason" })).toEqual({
      value: null,
      text: "이 줄을 읽지 못했습니다(까닭: future_reason).",
    });
  });
});

function check(
  problems: NeedsCheck["problems"],
  count: number,
  knowledgeBase: string | null = null,
): NeedsCheck {
  return {
    query_count: count,
    problems,
    knowledge_base: knowledgeBase === null ? null : { id: "kb", name: knowledgeBase },
  };
}

describe("올린 뒤의 확인 필요 문장", () => {
  test("확인할 것이 없으면 0건이다", () => {
    expect(importedNeedsCheckText(check([], 0))).toBe("0건");
    expect(needsCheckNote(check([], 0))).toBeNull();
  });

  test("까닭이 하나면 수 뒤에 까닭을 적는다", () => {
    const found = check([{ problem: "document_not_found", query_count: 3 }], 3);
    expect(importedNeedsCheckText(found)).toBe("3건, 문서를 찾지 못함");
    expect(needsCheckNote(found)).toBe(
      "문서를 찾지 못한 질의도 저장했습니다. 그 문서가 들어오고 적은 글귀나 쪽이 문서에 있으면 표시가 사라집니다.",
    );
  });

  test("까닭이 여럿이면 까닭마다의 수를 적는다", () => {
    const found = check(
      [
        { problem: "document_deleted", query_count: 1 },
        { problem: "passage_not_in_document", query_count: 2 },
        { problem: "page_not_in_document", query_count: 1 },
        { problem: "document_not_in_knowledge_base", query_count: 1 },
      ],
      4,
      "전사 지식",
    );
    expect(importedNeedsCheckText(found)).toBe(
      "4건, 문서가 삭제됨 1건, 글귀가 문서에 없음 2건, 쪽이 문서에 없음 1건, 전사 지식에 없는 문서 1건",
    );
    expect(needsCheckNote(found)).toBe(
      "확인이 필요한 질의도 저장했습니다. 기대 근거를 수정하거나 문서가 맞춰지면 표시가 사라집니다.",
    );
  });
});

test("상한을 넘긴 문장은 올렸을 때의 수와 상한이다", () => {
  expect(tooManyQueriesText(1000, 240)).toEqual({
    total: "올리면 질의가 1,240건이 됩니다",
    limit: "평가 세트 하나에 1,000건까지 넣을 수 있습니다.",
  });
});

describe("CSV 양식", () => {
  test("BOM 이 붙고 줄 끝이 CRLF 인 여덟 칸의 이름과 예시 두 줄이다", () => {
    expect(TEMPLATE_CSV.startsWith(String.fromCodePoint(0xfeff))).toBe(true);
    const lines = TEMPLATE_CSV.slice(1).split("\r\n");
    expect(lines.at(-1)).toBe("");
    expect(lines).toHaveLength(4);
    expect(lines[0]).toBe("query,group,style,tags,source,key,passage,page");
  });

  test("내려받기 주소가 파일의 글을 그대로 담는다", () => {
    const [head, body = ""] = templateHref().split(",", 2);
    expect(head).toBe("data:text/csv;charset=utf-8");
    expect(decodeURIComponent(body)).toBe(TEMPLATE_CSV);
  });
});
