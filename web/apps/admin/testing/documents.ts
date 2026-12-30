// 문서 화면의 시험과 견본이 쓰는 가짜 값. 생성 타입으로 적어 계약이 바뀌면 컴파일에서 깨진다. msw 를 들이지 않아 견본(Storybook)도
// 가져다 쓴다.

import type { DocumentRow, SourceRow } from "../api/documents";
import type { BlockRow, ChunkRow } from "../api/documents/view";
import { aGroupId, aKnowledgeBaseId } from "./ids";

let counter = 0;

/** 문서 하나. 처음 값은 색인을 마친 PDF 다. 넘긴 칸만 바뀐다. */
export function documentRow(overrides: Partial<DocumentRow> = {}): DocumentRow {
  counter += 1;
  const serial = String(counter).padStart(12, "0");
  return {
    id: `0190f2c1-0000-7000-8000-${serial}`,
    key: `문서-${String(counter)}.pdf`,
    title: `문서-${String(counter)}.pdf`,
    source: "upload",
    group_id: aGroupId("default"),
    group: "default",
    mime: "application/pdf",
    size_bytes: 3_200_000,
    status: "parsed",
    error_code: null,
    overall_status: "indexed",
    overall_error_code: null,
    skip_reason: null,
    metadata: {},
    updated_at: "2026-11-25T05:02:00Z",
    created_at: "2026-11-25T05:00:00Z",
    deleted_at: null,
    indexes: [
      {
        knowledge_base_id: aKnowledgeBaseId("default"),
        knowledge_base: "default",
        index_version: "current",
        status: "indexed",
        chunk_count: 12,
        error_code: null,
        old_settings: false,
        missing_by_model: false,
        model_changed: false,
        copy_waiting: null,
      },
    ],
    notice: null,
    ...overrides,
  };
}

/** 조각 하나. 차례(0부터)가 같으면 같은 식별자다. 처음 값은 12쪽 문단 하나를 덮는 조각이다. 넘긴 칸만 바뀐다. */
export function chunkRow(ordinal: number, overrides: Partial<ChunkRow> = {}): ChunkRow {
  return {
    id: `0190f2c1-0000-7000-9000-${String(ordinal).padStart(12, "0")}`,
    ordinal,
    text: `${String(ordinal + 1)}번째 조각의 글이다.`,
    token_count: 120,
    location: { page: 12, section: ["3. 점검 주기"], block_kind: "paragraph", block_range: [0, 0] },
    ...overrides,
  };
}

/** 파싱 결과의 블록 하나. 처음 값은 12쪽의 문단이다. 넘긴 칸만 바뀐다. */
export function blockRow(ordinal: number, overrides: Partial<BlockRow> = {}): BlockRow {
  return {
    ordinal,
    kind: "paragraph",
    text: `${String(ordinal)}번 블록의 글이다.`,
    level: null,
    page: 12,
    ...overrides,
  };
}

/** 원천 하나. 처음 값은 밀어 넣는 원천이다. */
export function sourceRow(name: string, kind: SourceRow["kind"] = "push"): SourceRow {
  return {
    name,
    kind,
    connector: kind === "pull" ? "server_path" : null,
    config: null,
    group_id: null,
    group: null,
    schedule: null,
    next_run_at: null,
    paused: kind === "pull" ? false : null,
    exclude_patterns: null,
    created_at: "2026-11-01T00:00:00Z",
    deleted_at: null,
    documents: { total: 0, failed: 0, skipped: 0 },
    last_sync: null,
    change: null,
  };
}
