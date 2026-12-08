// 확인 필요 상자의 문장 규칙(티켓 02 "재색인 알림"). 서버가 주는 까닭 코드와 건설 중인 판의 진행을 화면의 말로 바꾼다.

import { describe, expect, test } from "vitest";
import { aKnowledgeBase } from "../testing/dashboard";
import {
  attentionRows,
  reindexReasonText,
  reindexScopeText,
  reindexSearchText,
  rebuildingText,
} from "./dashboard";

const BUILDING = {
  index_version_id: "0190f2c1-0000-7000-8000-0000000000d4",
  number: 4,
  total: 18902,
  pending: 6492,
  indexed: 12400,
  failed: 10,
};

describe("까닭 문장", () => {
  test.each([
    ["embedding_changed", "임베딩 모델 설정이 바뀌었습니다."],
    ["chunking_settings_changed", "조각 나누기 설정이 바뀌었습니다."],
    ["chunker_changed", "새 릴리스가 조각 나누기를 바꿨습니다."],
    ["tokenizer_changed", "새 릴리스가 낱말 분석기를 바꿨습니다."],
    ["schema_changed", "새 릴리스가 색인 형식을 바꿨습니다."],
    ["no_current_version", "아직 색인 버전이 없습니다."],
  ] as const)("%s 는 한 문장이다", (reason, text) => {
    expect(reindexReasonText([reason])).toBe(text);
  });

  test("까닭이 여럿이면 정해진 차례로 이어 쓴다", () => {
    expect(reindexReasonText(["tokenizer_changed", "embedding_changed"])).toBe(
      "임베딩 모델 설정이 바뀌었습니다. 새 릴리스가 낱말 분석기를 바꿨습니다.",
    );
  });
});

describe("범위 문장", () => {
  test("낱말 분석기만 바뀌었으면 키워드 토큰만 다시 만든다고 쓴다", () => {
    expect(reindexScopeText(["tokenizer_changed"])).toBe("조각의 키워드 토큰만 다시 만듭니다.");
  });

  test("그 밖의 까닭이면 문서를 처음부터 다시 색인한다고 쓴다", () => {
    const text = "문서를 처음부터 다시 색인합니다. 문서가 많으면 오래 걸립니다.";
    expect(reindexScopeText(["chunker_changed"])).toBe(text);
    expect(reindexScopeText(["tokenizer_changed", "chunker_changed"])).toBe(text);
    expect(reindexScopeText(["no_current_version"])).toBe(text);
  });
});

describe("검색 문장", () => {
  test("현재 색인 버전이 있으면 그 번호로 답한다고 쓴다", () => {
    expect(reindexSearchText(aKnowledgeBase())).toBe(
      "재색인하는 동안 검색은 지금의 색인 버전 3으로 답합니다.",
    );
  });

  test("현재 색인 버전이 없으면 쓰지 않는다", () => {
    expect(reindexSearchText(aKnowledgeBase({ current_index_version: null }))).toBeNull();
  });
});

describe("건설 중인 줄의 문장", () => {
  test("처리한 수와 전체를 천 단위로 끊고 만드는 판 번호와 검색 안내를 쓴다", () => {
    const row = rebuildingText(aKnowledgeBase({ building: BUILDING }));
    expect(row?.counts).toBe("12,410 / 18,902 문서");
    expect(row?.note).toBe(
      "색인 버전 4를 만듭니다. 그동안 검색은 색인 버전 3으로 답합니다. 끝나면 이 표시가 사라집니다.",
    );
    expect(row?.ratio).toBeCloseTo(12410 / 18902);
  });

  test("현재 색인 버전이 없으면 검색 안내를 뺀다", () => {
    const row = rebuildingText(
      aKnowledgeBase({ current_index_version: null, building: { ...BUILDING, number: 1 } }),
    );
    expect(row?.note).toBe("색인 버전 1을 만듭니다. 끝나면 이 표시가 사라집니다.");
  });

  test("문서가 없으면 비율은 0이다", () => {
    const row = rebuildingText(
      aKnowledgeBase({ building: { ...BUILDING, total: 0, indexed: 0, failed: 0, pending: 0 } }),
    );
    expect(row?.ratio).toBe(0);
  });

  test("건설 중인 판이 없으면 null 이다", () => {
    expect(rebuildingText(aKnowledgeBase())).toBeNull();
  });
});

describe("확인 필요 줄", () => {
  test("까닭이 없고 건설 중도 아니면 줄이 없다", () => {
    expect(attentionRows([aKnowledgeBase()])).toEqual([]);
  });

  test("까닭이 있으면 재색인 필요 줄이다", () => {
    const rows = attentionRows([
      aKnowledgeBase({ reindex_needed: true, reindex_reasons: ["chunker_changed"] }),
    ]);
    expect(rows.map((row) => [row.kind, row.knowledgeBase.name])).toEqual([["needed", "default"]]);
  });

  test("건설 중이면 까닭이 남아 있어도 진행 줄 하나만 선다", () => {
    const rows = attentionRows([
      aKnowledgeBase({
        reindex_needed: true,
        reindex_reasons: ["chunker_changed"],
        building: BUILDING,
      }),
    ]);
    expect(rows.map((row) => row.kind)).toEqual(["building"]);
  });

  test("지식베이스마다 따로 센다", () => {
    const rows = attentionRows([
      aKnowledgeBase({ name: "a", reindex_needed: true, reindex_reasons: ["schema_changed"] }),
      aKnowledgeBase({ name: "b" }),
      aKnowledgeBase({ name: "c", building: BUILDING }),
    ]);
    expect(rows.map((row) => row.knowledgeBase.name)).toEqual(["a", "c"]);
  });
});
