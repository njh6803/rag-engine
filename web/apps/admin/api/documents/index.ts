// 문서 화면이 서버로 보내는 요청(admin 명세 "화면이 쓰는 조회", "화면"). 목록과 원천 목록을 읽고, 파일을 올리고(수집 API),
// 밀어 넣는 원천의 문서를 지우고(수집 API), 임시 삭제한 문서를 복구하고, 실패하거나 건너뛴 문서를 다시 수집한다(관리 API).
// 클라이언트는 `api/session` 의 것을 쓴다.
// 갱신 규칙이 그 클라이언트에 꽂혀 있어 401 에서 갱신하고 한 번 다시 보낸다.

import type { components } from "@rag-engine/api-client";
import { failureOf, unreachable } from "../failure";
import { adminClient } from "../session";

export type DocumentRow = components["schemas"]["DocumentResponse"];
export type DocumentList = components["schemas"]["DocumentListResponse"];
export type OverallStatus = components["schemas"]["OverallStatus"];
export type SourceRow = components["schemas"]["SourceResponse"];
export type IngestBody = components["schemas"]["Body_ingest_document"];

/** 목록 한 쪽의 문서 수. 서버의 기본값과 같다(`limit` 의 기본 50). */
export const PAGE_SIZE = 50;
/** 파일 올리기가 문서를 넣는 원천. 서버가 처음부터 두는 밀어 넣는 원천이다. */
export const UPLOAD_SOURCE = "upload";
/** 올릴 수 있는 확장자(소문자). 서버는 키의 확장자로 형식을 가린다(`domain/media_types`). */
export const SUPPORTED_EXTENSIONS = [".pdf", ".docx", ".hwpx"] as const;

/** "모든 상태"일 때 지운 문서를 뺀 여섯. 임시 삭제는 따로 둔 스위치로만 보인다. */
const LIVE_STATUSES: readonly OverallStatus[] = [
  "waiting",
  "ingesting",
  "indexed",
  "no_knowledge_base",
  "skipped",
  "failed",
];

export interface DocumentQuery {
  /** 제목이나 키에 든 글. 빈 글이면 거르지 않는다. */
  readonly search: string;
  /** 원천 이름. null 이면 모든 원천이다. */
  readonly source: string | null;
  /** 그룹의 UUID. null 이면 모든 그룹이다. 서버의 `group` 질의는 UUID 만 받는다. */
  readonly group: string | null;
  /** 화면의 문서 상태 하나. null 이면 모든 상태다. */
  readonly status: OverallStatus | null;
  /** 임시 삭제한 문서도 보는가. */
  readonly includeDeleted: boolean;
  /** 이 문서 다음부터 낸다. 첫 쪽이면 null 이다. */
  readonly after: string | null;
}

/** 문서 목록의 질의 칸. 비운 칸은 싣지 않는다. */
export function documentQueryOf(query: DocumentQuery) {
  let overall: OverallStatus[] | undefined;
  if (query.status !== null) {
    overall = [query.status];
  } else if (!query.includeDeleted) {
    overall = [...LIVE_STATUSES];
  }
  return {
    overall_status: overall,
    source: query.source ?? undefined,
    group: query.group ?? undefined,
    q: query.search === "" ? undefined : query.search,
    after: query.after ?? undefined,
    limit: PAGE_SIZE,
  };
}

/** 문서 목록 한 쪽과 거른 전체 수를 읽는다(`GET /api/v1/admin/documents`). */
export async function readDocuments(query: DocumentQuery): Promise<DocumentList> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/documents", { params: { query: documentQueryOf(query) } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** 지우지 않은 원천을 읽는다(`GET /api/v1/admin/sources`). 원천 거르기와 지우기 단추가 쓴다. */
export async function readSources(): Promise<readonly SourceRow[]> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/sources")
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data.sources;
}

/**
 * 수집 요청의 몸. 멀티파트 폼으로 보낸다. `metadata` 는 객체를 JSON 글자로 바꿔 싣는다. 서버(`IngestFields`)는 이 칸을 JSON
 * 객체를 담은 글자로 받는다. 객체를 그대로 `FormData` 에 넣으면 `[object Object]` 가 가 422 가 난다. 올리기 화면은 이 칸을
 * 보내지 않지만 직렬화는 여기서 고정한다(admin 15, 시험 `index.test.tsx`).
 */
export function ingestForm(body: IngestBody): FormData {
  const form = new FormData();
  form.append("file", body.file, body.key ?? "file");
  if (body.key !== undefined && body.key !== null) {
    form.append("key", body.key);
  }
  if (body.source !== undefined && body.source !== null) {
    form.append("source", body.source);
  }
  if (body.group !== undefined && body.group !== null) {
    form.append("group", body.group);
  }
  if (body.metadata !== undefined) {
    form.append("metadata", JSON.stringify(body.metadata));
  }
  if (body.updated_at !== undefined && body.updated_at !== null) {
    form.append("updated_at", body.updated_at);
  }
  return form;
}

/**
 * 파일 하나를 올린다(`POST /api/v1/ingest/documents`, 원천 `upload`, 키는 파일 이름, 고른 그룹의 UUID). 그룹이 null 이면 그룹을
 * 싣지 않아 서버가 기본 그룹에 넣는다. 서버가 받았으면(202나 200) 돌아온다.
 * 실패는 RequestFailure 로 던진다(413, 415, 서버에 닿지 못함 등). `signal` 로 끊으면 요청이 끊기고 그 오류를 그대로 던진다.
 * 끊은 쪽이 `signal.aborted` 로 가려 읽는다.
 */
export async function uploadDocument(
  file: File,
  signal: AbortSignal,
  group: string | null,
): Promise<void> {
  const { error, response } = await adminClient()
    .POST("/api/v1/ingest/documents", {
      body: { file, key: file.name, source: UPLOAD_SOURCE, ...(group === null ? {} : { group }) },
      bodySerializer: ingestForm,
      signal,
    })
    .catch((cause: unknown) => {
      if (signal.aborted) {
        throw cause;
      }
      throw unreachable(cause);
    });
  if (response.status !== 200 && response.status !== 202) {
    throw failureOf(response.status, error);
  }
}

/** 밀어 넣는 원천의 문서를 지운다(`DELETE /api/v1/ingest/documents`). 204 면 임시 삭제됐다. */
export async function deleteDocument(source: string, key: string): Promise<void> {
  const { error, response } = await adminClient()
    .DELETE("/api/v1/ingest/documents", { params: { query: { key, source } } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (response.status !== 204) {
    throw failureOf(response.status, error);
  }
}

/** 임시 삭제한 문서를 복구한다(`POST /api/v1/admin/documents/{document_id}/restore`). */
export async function restoreDocument(documentId: string): Promise<void> {
  const { error, response } = await adminClient()
    .POST("/api/v1/admin/documents/{document_id}/restore", {
      params: { path: { document_id: documentId } },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (response.status !== 200) {
    throw failureOf(response.status, error);
  }
}

/**
 * 실패하거나 건너뛴 문서 하나를 다시 수집한다(`POST /api/v1/admin/documents/{document_id}/reingest`). 서버는 그 문서를 곧바로
 * 대기로 돌리고 202 로 돌린 뒤의 문서를 답한다. 그 문서를 돌려준다. 화면은 다음 읽기를 기다리지 않고 그 문서를 그린다.
 */
export async function reingestDocument(documentId: string): Promise<DocumentRow> {
  const { data, error, response } = await adminClient()
    .POST("/api/v1/admin/documents/{document_id}/reingest", {
      params: { path: { document_id: documentId } },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (response.status !== 202 || data === undefined) {
    throw failureOf(response.status, error);
  }
  return data.document;
}

/** 파일 이름의 확장자(소문자, 점 포함). 점이 없으면 빈 글이다. */
export function extensionOf(name: string): string {
  const dot = name.lastIndexOf(".");
  return dot < 0 ? "" : name.slice(dot).toLowerCase();
}
