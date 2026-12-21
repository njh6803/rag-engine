// 검색 시험의 값 규칙(티켓 14, 명세 "검색 시험"). 입력 칸의 글을 요청 본문으로 바꾸는 일, 서버가 거절한 까닭을 칸마다 사람의 말로
// 바꾸는 일, 점수와 걸린 시간을 글로 쓰는 일을 본다.

import { describe, expect, test } from "vitest";
import { RequestFailure } from "../api/failure";
import { aGroupId, aKnowledgeBaseId } from "../testing/ids";
import {
  EMPTY_DRAFT,
  bodyOf,
  groupsWithin,
  issuesOfFailure,
  resultsHeading,
  scoreText,
  type SearchDraft,
} from "./search";

// 칸의 값은 이름이 아니라 지식베이스의 UUID 다.
const KNOWLEDGE_BASE = aKnowledgeBaseId("default");

function draft(changes: Partial<SearchDraft> = {}): SearchDraft {
  // 화면의 기본 결과 수(10)는 비운 채로 두어 시험이 적은 칸만 본다.
  return {
    ...EMPTY_DRAFT,
    query: "월간 점검",
    knowledgeBase: KNOWLEDGE_BASE,
    topK: "",
    ...changes,
  };
}

function rejected(field: string, type = "value_error"): RequestFailure {
  return new RequestFailure(422, {
    type: "about:blank",
    title: "입력이 올바르지 않다",
    status: 422,
    code: "validation_error",
    request_id: "0190f2c1-0000-7000-8000-000000000001",
    errors: [{ loc: ["body", field], type, msg: "서버가 준 글" }],
  });
}

describe("입력 칸을 요청 본문으로 바꾼다", () => {
  test("질문과 지식베이스만 있으면 그 둘만 보낸다", () => {
    expect(bodyOf(draft())).toEqual({
      body: { query: "월간 점검", knowledge_base: KNOWLEDGE_BASE },
    });
  });

  test("그룹을 고르면 그 UUID 들을 보내고 비어 있으면 칸을 싣지 않는다", () => {
    const personnel = aGroupId("인사 규정");
    const common = aGroupId("개발 공통");

    expect(bodyOf(draft({ groups: [personnel, common] }))).toEqual({
      body: { query: "월간 점검", knowledge_base: KNOWLEDGE_BASE, groups: [personnel, common] },
    });
    expect(bodyOf(draft({ groups: [] }))).toEqual({
      body: { query: "월간 점검", knowledge_base: KNOWLEDGE_BASE },
    });
  });

  test("고른 그룹 가운데 고른 지식베이스에 든 것만 남긴다", () => {
    const knowledgeBase = {
      id: KNOWLEDGE_BASE,
      name: "default",
      groups: [
        { id: aGroupId("인사 규정"), name: "인사 규정", is_default: true, document_count: 12 },
      ],
    };

    expect(groupsWithin([aGroupId("인사 규정"), aGroupId("개발 공통")], knowledgeBase)).toEqual([
      aGroupId("인사 규정"),
    ]);
    expect(groupsWithin([aGroupId("인사 규정")], undefined)).toEqual([]);
  });

  test("화면이 처음 채워 둔 결과 수는 그대로 보낸다", () => {
    expect(EMPTY_DRAFT.topK).toBe("10");
    expect(bodyOf({ ...EMPTY_DRAFT, query: "월간 점검", knowledgeBase: KNOWLEDGE_BASE })).toEqual({
      body: { query: "월간 점검", knowledge_base: KNOWLEDGE_BASE, top_k: 10 },
    });
  });

  test("질문은 적은 그대로 보내고 앞뒤 공백을 자르지 않는다", () => {
    expect(bodyOf(draft({ query: "  월간 점검 " }))).toEqual({
      body: { query: "  월간 점검 ", knowledge_base: KNOWLEDGE_BASE },
    });
  });

  test("결과 수와 최소 점수는 숫자로 바꿔 보낸다", () => {
    expect(bodyOf(draft({ topK: "5", minScore: "0.5" }))).toEqual({
      body: { query: "월간 점검", knowledge_base: KNOWLEDGE_BASE, top_k: 5, min_score: 0.5 },
    });
  });

  test("최소 점수 0은 거르지 않겠다는 값이라 보낸다", () => {
    expect(bodyOf(draft({ minScore: "0" }))).toEqual({
      body: { query: "월간 점검", knowledge_base: KNOWLEDGE_BASE, min_score: 0 },
    });
  });

  test("서버가 판정할 범위 밖의 값은 막지 않고 그대로 보낸다", () => {
    expect(bodyOf(draft({ topK: "0", minScore: "1.5" }))).toEqual({
      body: { query: "월간 점검", knowledge_base: KNOWLEDGE_BASE, top_k: 0, min_score: 1.5 },
    });
    expect(bodyOf(draft({ topK: "-1" }))).toEqual({
      body: { query: "월간 점검", knowledge_base: KNOWLEDGE_BASE, top_k: -1 },
    });
  });

  test("갱신일은 고른 날의 0시(브라우저 시간대)를 오프셋이 붙은 시각으로 보낸다", () => {
    const result = bodyOf(draft({ after: "2026-11-01", before: "2026-11-30" }));

    expect(result).toEqual({
      body: {
        query: "월간 점검",
        knowledge_base: KNOWLEDGE_BASE,
        updated_after: new Date(2026, 10, 1).toISOString(),
        updated_before: new Date(2026, 10, 30).toISOString(),
      },
    });
  });

  test("질문이 비었거나 공백뿐이면 보내지 않고 알린다", () => {
    expect(bodyOf(draft({ query: "" }))).toEqual({ issues: { query: "질문을 적으세요." } });
    expect(bodyOf(draft({ query: "   " }))).toEqual({ issues: { query: "질문을 적으세요." } });
  });

  test("지식베이스를 고르지 못했으면 보내지 않고 알린다", () => {
    expect(bodyOf(draft({ knowledgeBase: "" }))).toEqual({
      issues: { rest: "찾을 지식베이스를 고르세요." },
    });
  });

  test("숫자가 아닌 결과 수와 최소 점수는 보내지 않고 그 칸에 알린다", () => {
    expect(bodyOf(draft({ topK: "열 개", minScore: "높게" }))).toEqual({
      issues: {
        topK: "결과 수는 정수로 적으세요.",
        minScore: "최소 점수는 숫자로 적으세요. 예: 0.5",
      },
    });
    expect(bodyOf(draft({ topK: "2.5" }))).toEqual({
      issues: { topK: "결과 수는 정수로 적으세요." },
    });
  });

  test("수의 모양이어도 너무 길어 무한대가 되는 값은 보내지 않고 그 칸에 알린다", () => {
    const tooLong = "9".repeat(400);

    expect(bodyOf(draft({ topK: tooLong, minScore: tooLong }))).toEqual({
      issues: {
        topK: "결과 수는 정수로 적으세요.",
        minScore: "최소 점수는 숫자로 적으세요. 예: 0.5",
      },
    });
  });

  test("날짜 모양이 아닌 갱신일은 보내지 않고 그 칸에 알린다", () => {
    expect(bodyOf(draft({ after: "어제", before: "2026-13-40" }))).toEqual({
      issues: { after: "날짜를 다시 고르세요.", before: "날짜를 다시 고르세요." },
    });
  });
});

describe("서버가 거절한 까닭을 칸마다 사람의 말로 바꾼다", () => {
  test("칸의 위치를 보고 그 칸의 말을 정한다", () => {
    expect(issuesOfFailure(rejected("query"))).toEqual({ query: "질문을 적으세요." });
    expect(issuesOfFailure(rejected("top_k"))).toEqual({
      topK: "결과 수가 허용 범위 밖입니다. 1 이상이고 서버가 정한 상한 이하인 정수로 적으세요.",
    });
    expect(issuesOfFailure(rejected("min_score"))).toEqual({
      minScore:
        "최소 점수는 0 이상 1 이하의 수로 적으세요. 리랭커가 없는 지식베이스에는 쓸 수 없습니다.",
    });
    expect(issuesOfFailure(rejected("updated_after"))).toEqual({
      after: "날짜를 다시 고르세요.",
    });
    expect(issuesOfFailure(rejected("updated_before"))).toEqual({
      before: "날짜를 다시 고르세요.",
    });
  });

  test("칸을 가리지 못하는 422는 위 알림의 말로 둔다", () => {
    expect(issuesOfFailure(rejected("knowledge_base")).rest).toBe(
      "입력한 값이 맞지 않습니다. 고쳐서 다시 하세요.",
    );
  });

  test("서버가 준 글을 칸에 그대로 보이지 않는다", () => {
    const issues = issuesOfFailure(rejected("min_score"));

    expect(JSON.stringify(issues)).not.toContain("서버가 준 글");
  });

  test("422가 아닌 실패에는 칸의 말이 없다", () => {
    expect(issuesOfFailure(new RequestFailure(null, null))).toEqual({});
  });
});

describe("점수와 걸린 시간을 글로 쓴다", () => {
  test("점수는 0.1 이상이면 소수 둘째 자리까지, 작으면 셋째 자리까지 쓴다", () => {
    expect(scoreText(0.8213)).toBe("0.82");
    expect(scoreText(1)).toBe("1.00");
    expect(scoreText(0.0164)).toBe("0.016");
    expect(scoreText(0)).toBe("0.000");
  });

  test("결과 머리는 결과 수와 걸린 시간을 정수 밀리초로 쓴다", () => {
    expect(resultsHeading(8, 182.4)).toBe("결과 8건, 182ms 걸림");
    expect(resultsHeading(0, 95.6)).toBe("결과 0건, 96ms 걸림");
    expect(resultsHeading(1, 0.2)).toBe("결과 1건, 0ms 걸림");
  });
});
