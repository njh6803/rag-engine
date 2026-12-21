// 검색 시험의 시험과 견본이 쓰는 서버 응답의 틀. 생성 타입으로 적어 계약이 바뀌면 컴파일에서 깨진다. 기본값은 그려 둔 보드(try)의
// 값이다. 견본(Storybook)은 브라우저에서 도므로 이 파일은 `msw` 를 가져오지 않는다. 가짜 서버는 `searchServer.ts` 에 있다.

import type { SearchHit, SearchResponse } from "../api/search";
import { aGroupId, aKnowledgeBaseId } from "./ids";

export function aHit(overrides: Partial<SearchHit> = {}): SearchHit {
  return {
    chunk_id: "0190f2c1-0000-7000-8000-0000000000c1",
    document_id: "0190f2c1-0000-7000-8000-0000000000d1",
    source: "nas-manuals",
    key: "manuals/점검/장비 점검 매뉴얼 v4.pdf",
    title: "장비 점검 매뉴얼 v4.pdf",
    text: "월간 점검에서는 배전반 온도, 비상 발전기 시동, 소화 설비 압력을 확인한다. | 항목 | 기준 | 조치 | 배전반 온도 | 60℃ 이하 | 넘으면 부하를 줄이고 보고 | 비상 발전기 시동 | 10초 안에 시동 | 늦으면 정비 요청 | 소화 설비 압력 | 0.7MPa 이상 | 낮으면 충전 요청 |",
    location: {
      page: 12,
      section: ["3. 점검 주기", "3.2 월간 점검"],
      block_kind: "table",
      block_range: [14, 14],
    },
    updated_at: "2026-11-25T05:02:00Z",
    effective_date: null,
    access_groups: [],
    metadata: {},
    score: 0.82,
    rank: 1,
    group_id: aGroupId("인사 규정"),
    group: "인사 규정",
    ...overrides,
  };
}

/** 그려 둔 보드의 첫 네 결과. */
export function boardHits(): SearchHit[] {
  return [
    aHit(),
    aHit({
      chunk_id: "0190f2c1-0000-7000-8000-0000000000c2",
      document_id: "0190f2c1-0000-7000-8000-0000000000d2",
      key: "manuals/전기/배전반 관리 지침.pdf",
      title: "배전반 관리 지침.pdf",
      text: "배전반은 매월 첫째 주에 표면 온도와 이상음을 확인한다. 온도는 적외선 온도계로 재고, 60℃를 넘으면 부하를 나눠 다시 잰다. 결과는 점검 일지의 배전반 칸에 적고, 이상이 있으면 시설 담당에게 알린다.",
      location: {
        page: 4,
        section: ["2. 정기 점검", "2.1 월간 점검"],
        block_kind: "paragraph",
        block_range: [6, 6],
      },
      updated_at: "2026-11-20T00:41:00Z",
      score: 0.74,
      rank: 2,
    }),
    aHit({
      chunk_id: "0190f2c1-0000-7000-8000-0000000000c3",
      text: "일일 점검은 매일 작업 시작 전에 실시한다. 점검 항목은 전원부 이상음, 냉각팬 작동, 표시등 상태 세 가지다. 이상이 있으면 장비를 멈추고 관리자에게 알린다.",
      location: {
        page: 12,
        section: ["3. 점검 주기", "3.1 일일 점검"],
        block_kind: "paragraph",
        block_range: [12, 12],
      },
      score: 0.69,
      rank: 3,
    }),
    aHit({
      chunk_id: "0190f2c1-0000-7000-8000-0000000000c4",
      document_id: "0190f2c1-0000-7000-8000-0000000000d3",
      key: "manuals/소방/소화 설비 운영 매뉴얼.pdf",
      title: "소화 설비 운영 매뉴얼.pdf",
      text: "소화 설비의 압력계는 매월 확인한다. 바늘이 녹색 칸 안에 있어야 하고, 0.7MPa보다 낮으면 충전 업체에 연락한다. 압력계가 깨졌거나 바늘이 움직이지 않으면 설비를 바꾼다.",
      location: {
        page: 7,
        section: ["3. 점검", "3.2 압력 확인"],
        block_kind: "paragraph",
        block_range: [9, 9],
      },
      updated_at: "2026-10-30T07:05:00Z",
      score: 0.61,
      rank: 4,
    }),
  ];
}

export function aSearchResponse(overrides: Partial<SearchResponse> = {}): SearchResponse {
  return {
    knowledge_base_id: aKnowledgeBaseId("default"),
    knowledge_base: "default",
    results: boardHits(),
    took_ms: 182.4,
    ...overrides,
  };
}
