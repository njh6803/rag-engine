// 대시보드 시험과 견본이 쓰는 서버 응답의 틀. 생성 타입으로 적어 계약이 바뀌면 컴파일에서 깨진다. 기본값은 그려 둔 보드(dash)의
// 값이다. 시험이 필요한 칸만 덮는다. 견본(Storybook)은 브라우저에서 도므로 이 파일은 `msw` 를 가져오지 않는다. 가짜 서버는
// `dashboardServer.ts` 에 있다.

import type { BackupStatus, BackupWarning, Dashboard, KnowledgeBase } from "../api/dashboard";
import { aKnowledgeBaseId } from "./ids";

/** 백업 경고 하나. 기본은 마지막 백업 실패(보드 dash-a)다. 대시보드가 싣는 경고라 크기 칸은 늘 null 이다. */
export function aBackupWarning(overrides: Partial<BackupWarning> = {}): BackupWarning {
  return {
    kind: "latest_failed",
    schedule_name: "daily",
    at: "2026-12-06T17:00:00Z",
    code: "no_space",
    required_bytes: null,
    free_bytes: null,
    more: null,
    ...overrides,
  };
}

/** 대시보드가 싣는 백업 경고들. 기본은 경고가 없는 상태다. */
export function aBackupStatus(warnings: readonly BackupWarning[] = []): BackupStatus {
  return { warnings: [...warnings], timezone: "Asia/Seoul" };
}

/** 실패한 문서가 하나도 없는 집계의 칸. */
function noFailedDocuments(): Dashboard["failed_documents"] {
  return {
    searchable: 0,
    not_searchable: 0,
    not_searchable_all_by_model: false,
    reasons: [],
    other_reason_count: 0,
    other_document_count: 0,
  };
}

/** 실패한 문서 7건. 기본은 조각 나누기를 바꾼 재색인 뒤(보드 8a)다. */
export function someFailedDocuments(
  overrides: Partial<Dashboard["failed_documents"]> = {},
): Dashboard["failed_documents"] {
  return {
    ...noFailedDocuments(),
    searchable: 5,
    not_searchable: 2,
    reasons: [
      { error_code: "embedding_unavailable", documents: 5 },
      { error_code: "parse_failed", documents: 2 },
    ],
    ...overrides,
  };
}

/** 대시보드가 싣는 검색 사본의 칸. 기본은 Qdrant가 정상이고 채우는 것이 없는 상태다. */
export function aSearchCopy(
  overrides: Partial<Dashboard["search_copy"]> = {},
): Dashboard["search_copy"] {
  return { status: "ok", knowledge_bases: [], ...overrides };
}

/** 검색 사본을 채우는 중인 지식베이스 셋(보드 dash-filling). 채우는 중, 다 채움, 기다리는 중이다. */
export function somePreparingKnowledgeBases(): Dashboard["search_copy"]["knowledge_bases"] {
  return [
    {
      id: aKnowledgeBaseId("전사 지식"),
      name: "전사 지식",
      state: "filling",
      total_chunks: 18902,
      filled_chunks: 11200,
    },
    {
      id: aKnowledgeBaseId("영업 지원"),
      name: "영업 지원",
      state: "ready",
      total_chunks: 6210,
      filled_chunks: 6210,
    },
    {
      id: aKnowledgeBaseId("개발 문서"),
      name: "개발 문서",
      state: "waiting",
      total_chunks: 9876,
      filled_chunks: 0,
    },
  ];
}

/**
 * 기본값은 실패한 문서 줄이 서지 않는 값이다(`failed_documents` 가 모두 0). 줄을 볼 시험과 견본은 `someFailedDocuments` 로 덮는다.
 */
export function aDashboard(overrides: Partial<Dashboard> = {}): Dashboard {
  return {
    documents: {
      total: 1284,
      waiting: 1,
      ingesting: 2,
      indexed: 1277,
      no_knowledge_base: 0,
      skipped: 2,
      failed: 2,
    },
    chunks: 18902,
    search_latency: { window_hours: 24, count: 340, p50_ms: 182.4, p95_ms: 640.2 },
    backup: aBackupStatus(),
    failed_documents: noFailedDocuments(),
    evaluation_attention: [],
    search_copy: aSearchCopy(),
    ...overrides,
  };
}

/** 문서가 하나도 없는 첫 설치의 집계. 켜진 백업 예약도 아직 없어서 그 경고가 선다(보드 dash-first). */
export function anEmptyDashboard(): Dashboard {
  return {
    documents: {
      total: 0,
      waiting: 0,
      ingesting: 0,
      indexed: 0,
      no_knowledge_base: 0,
      skipped: 0,
      failed: 0,
    },
    chunks: 0,
    search_latency: { window_hours: 24, count: 0, p50_ms: null, p95_ms: null },
    backup: aBackupStatus([
      aBackupWarning({
        kind: "none_enabled",
        schedule_name: null,
        at: null,
        code: null,
      }),
    ]),
    failed_documents: noFailedDocuments(),
    evaluation_attention: [],
    search_copy: aSearchCopy(),
  };
}

/**
 * 지식베이스 하나. 이름을 덮으면 UUID(`id`)도 그 이름에서 새로 정한다. 기본 지식베이스(`default`)만 `is_default` 가 참이다.
 * 화면은 이름이 아니라 이 UUID 를 서버에 보낸다.
 */
export function aKnowledgeBase(overrides: Partial<KnowledgeBase> = {}): KnowledgeBase {
  const name = overrides.name ?? "default";
  return {
    id: aKnowledgeBaseId(name),
    name,
    is_default: name === "default",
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
      reindex_reasons: null,
      changed_chunking: null,
      finished_at: null,
      outcome: null,
      failed_searchable: null,
      failed_missing: null,
      top_failure_code: null,
    },
    reindex_needed: false,
    reindex_reasons: [],
    building: null,
    groups: [],
    search_blocked: false,
    llm_export_allowed: false,
    last_reindex: null,
    ...overrides,
  };
}
