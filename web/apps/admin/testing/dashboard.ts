// 대시보드 시험과 견본이 쓰는 서버 응답의 틀. 생성 타입으로 적어 계약이 바뀌면 컴파일에서 깨진다. 기본값은 그려 둔 보드(dash)의
// 값이다. 시험이 필요한 칸만 덮는다. 견본(Storybook)은 브라우저에서 도므로 이 파일은 `msw` 를 가져오지 않는다. 가짜 서버는
// `dashboardServer.ts` 에 있다.

import type { Dashboard, KnowledgeBase } from "../api/dashboard";

export function aDashboard(overrides: Partial<Dashboard> = {}): Dashboard {
  return {
    documents: { total: 1284, waiting: 1, ingesting: 2, indexed: 1277, skipped: 2, failed: 2 },
    chunks: 18902,
    search_latency: { window_hours: 24, count: 340, p50_ms: 182.4, p95_ms: 640.2 },
    ...overrides,
  };
}

/** 문서가 하나도 없는 첫 설치의 집계. */
export function anEmptyDashboard(): Dashboard {
  return {
    documents: { total: 0, waiting: 0, ingesting: 0, indexed: 0, skipped: 0, failed: 0 },
    chunks: 0,
    search_latency: { window_hours: 24, count: 0, p50_ms: null, p95_ms: null },
  };
}

export function aKnowledgeBase(overrides: Partial<KnowledgeBase> = {}): KnowledgeBase {
  return {
    name: "default",
    description: "",
    document_count: 1284,
    chunk_count: 18902,
    current_index_version: {
      id: "0190f2c1-0000-7000-8000-0000000000d3",
      number: 3,
      status: "current",
      schema_version: 1,
      embedding_endpoint: "http://tei:80",
      embedding_model: "BAAI/bge-m3",
      embedding_dimensions: 1024,
      chunking: { strategy: "heading", max_tokens: 512, overlap_tokens: 64 },
      chunking_hash: "c0ffee",
      tokenizer_version: "1",
      created_at: "2026-11-20T01:00:00Z",
      retired_at: null,
    },
    reindex_needed: false,
    reindex_reasons: [],
    building: null,
    ...overrides,
  };
}
