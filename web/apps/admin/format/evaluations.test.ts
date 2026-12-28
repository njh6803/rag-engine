import { describe, expect, test } from "vitest";
import type { Evidence } from "../api/evaluations";
import {
  filterFrom,
  filterParams,
  needsCheckSentence,
  problemSentence,
  shownEvidence,
  tagsIn,
} from "./evaluations";

describe("확인 필요 알림의 문장", () => {
  const KB = { id: "0190f2c1-0000-7000-8000-000000000001", name: "전사 지식" };

  test("까닭 다섯을 저마다의 수와 함께 적는다", () => {
    const sentence = needsCheckSentence({
      query_count: 5,
      knowledge_base: KB,
      problems: [
        { problem: "document_not_found", query_count: 1 },
        { problem: "document_deleted", query_count: 2 },
        { problem: "passage_not_in_document", query_count: 3 },
        { problem: "page_not_in_document", query_count: 4 },
        { problem: "document_not_in_knowledge_base", query_count: 5 },
      ],
    });

    expect(sentence).toBe(
      "문서를 찾지 못한 것이 1건, 문서가 삭제된 것이 2건, 글귀가 문서에 없는 것이 3건, " +
        "쪽이 문서에 없는 것이 4건, 최근에 돌린 전사 지식에 없는 문서를 가리키는 것이 5건입니다. " +
        "기대 근거를 수정하거나 문서가 다시 들어올 때까지 지표에서 빠집니다.",
    );
  });

  test("있는 까닭만 적는다", () => {
    const sentence = needsCheckSentence({
      query_count: 2,
      knowledge_base: null,
      problems: [{ problem: "document_deleted", query_count: 2 }],
    });

    expect(sentence).toBe(
      "문서가 삭제된 것이 2건입니다. 기대 근거를 수정하거나 문서가 다시 들어올 때까지 지표에서 빠집니다.",
    );
  });

  test("수는 천 단위로 끊는다", () => {
    const sentence = needsCheckSentence({
      query_count: 1240,
      knowledge_base: null,
      problems: [{ problem: "document_not_found", query_count: 1240 }],
    });

    expect(sentence).toContain("문서를 찾지 못한 것이 1,240건");
  });
});

describe("질의 줄의 기대 근거 문장", () => {
  test.each([
    ["document_not_found", "문서를 찾지 못했습니다"],
    ["document_deleted", "문서가 삭제됐습니다"],
    ["passage_not_in_document", "글귀가 문서에 없습니다"],
    ["page_not_in_document", "쪽이 문서에 없습니다"],
    ["document_not_in_knowledge_base", "전사 지식에 없는 문서입니다"],
  ] as const)("%s", (problem, expected) => {
    expect(problemSentence(problem, "전사 지식")).toBe(expected);
  });

  test("대어 본 지식베이스를 모르면 이름 없이 적는다", () => {
    expect(problemSentence("document_not_in_knowledge_base", null)).toBe(
      "최근에 돌린 지식베이스에 없는 문서입니다",
    );
  });
});

describe("꼬리표 칸의 글", () => {
  test("쉼표로 나누고 앞뒤 공백과 빈 것과 겹친 것을 뺀다", () => {
    expect(tagsIn(" 출장비, 표 ,, 출장비 ")).toEqual(["출장비", "표"]);
    expect(tagsIn("  ")).toEqual([]);
  });
});

describe("주소에 실은 거르기", () => {
  const NONE = { style: null, tag: null, untagged: false, kind: null, needsCheck: false };

  test("주소에서 읽는다", () => {
    const url = new URL(
      "http://localhost/evaluations/sets/a?style=keyword&tag=%ED%91%9C&kind=page&needs_check=true",
    );

    expect(filterFrom(url)).toEqual({
      ...NONE,
      style: "keyword",
      tag: "표",
      kind: "page",
      needsCheck: true,
    });
  });

  test("모르는 값은 거르지 않는다", () => {
    const url = new URL("http://localhost/evaluations/sets/a?style=x&kind=y&needs_check=1&tag=");

    expect(filterFrom(url)).toEqual(NONE);
  });

  test("쉼표가 든 꼬리표는 있을 수 없어 거르지 않는다", () => {
    const url = new URL("http://localhost/evaluations/sets/a?tag=%2C");

    expect(filterFrom(url)).toEqual(NONE);
  });

  test("꼬리표 없음은 꼬리표와 함께 고르지 못한다", () => {
    const url = new URL("http://localhost/evaluations/sets/a?untagged=true&tag=a");

    expect(filterFrom(url)).toEqual({ ...NONE, untagged: true });
  });

  test("주소에 쓴 것을 다시 읽으면 같다", () => {
    const filter = { ...NONE, style: "sentence", tag: "a b", needsCheck: true } as const;
    const url = new URL("http://localhost/evaluations/sets/a?other=1");

    filterParams(url.searchParams, filter);

    expect(url.searchParams.get("other")).toBe("1");
    expect(filterFrom(url)).toEqual(filter);
  });

  test("거르지 않으면 주소의 거르기 인자를 지운다", () => {
    const url = new URL("http://localhost/evaluations/sets/a?style=keyword&untagged=true");

    filterParams(url.searchParams, NONE);

    expect(url.search).toBe("");
  });
});

describe("질의 줄에 보일 기대 근거", () => {
  const line = (key: string, problem: Evidence["problem"]): Evidence => ({
    kind: "document",
    source: "nas-policies",
    key,
    passage: null,
    page: null,
    document_id: null,
    problem,
  });

  test("첫 근거와, 지금 문서와 맞지 않는 다른 근거를 보이고 나머지는 센다", () => {
    const first = line("첫째", null);
    const fine = line("둘째", null);
    const gone = line("셋째", "document_deleted");

    expect(shownEvidence([first, fine, gone])).toEqual({ shown: [first, gone], hidden: 1 });
  });

  test("맞지 않는 근거가 없으면 첫 근거만 보인다", () => {
    const first = line("첫째", null);

    expect(shownEvidence([first, line("둘째", null)])).toEqual({ shown: [first], hidden: 1 });
  });
});
