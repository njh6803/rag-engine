// 문서 화면의 시험과 견본이 쓰는 가짜 값. 생성 타입으로 적어 계약이 바뀌면 컴파일에서 깨진다. msw 를 들이지 않아 견본(Storybook)도
// 가져다 쓴다.

import type { DocumentRow, SourceRow } from "../api/documents";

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
        knowledge_base: "default",
        index_version: "current",
        status: "indexed",
        chunk_count: 12,
        error_code: null,
      },
    ],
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
