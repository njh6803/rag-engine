// 문서 하나의 화면이 서버에서 읽는 것(admin 명세 "화면이 쓰는 조회", 티켓 16). 문서 하나, 그 문서의 조각 목록, 파서가 낸 파싱 결과의
// 블록이다. 클라이언트는 `api/session` 의 것을 쓴다. 조각과 블록의 글은 문서의 내용이라 이 층은 글을 손대지 않고 그대로 돌려준다.

import type { components } from "@rag-engine/api-client";
import { failureOf, unreachable } from "../failure";
import { adminClient } from "../session";
import type { DocumentRow } from "./index";

export type ChunkList = components["schemas"]["ChunkListResponse"];
export type ChunkRow = components["schemas"]["ChunkResponse"];
export type ContentPage = components["schemas"]["ContentResponse"];
export type BlockRow = components["schemas"]["BlockResponse"];

/** 조각 목록 한 쪽의 조각 수. */
export const CHUNK_PAGE_SIZE = 20;
/** 파싱 결과 한 토막의 블록 수. 서버의 기본값(200)의 절반이다. 한 번에 화면에 그리는 블록을 줄인다. */
export const CONTENT_WINDOW = 100;

/** 조각 목록의 질의. */
export interface ChunkQuery {
  readonly documentId: string;
  /** 마지막으로 본 조각의 차례 번호. 첫 쪽이면 null 이다. */
  readonly after: number | null;
  /**
   * 조각을 읽을 지식베이스의 UUID. 비우면(없거나 null) 서버가 그 문서의 그룹이 든 지식베이스 가운데 이름순 첫째를 고른다. 지식베이스마다
   * 청킹이 달라 조각이 다르다.
   */
  readonly knowledgeBase?: string | null;
}

/** 문서 하나를 읽는다(`GET /api/v1/admin/documents/{document_id}`). */
export async function readDocument(documentId: string): Promise<DocumentRow> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/documents/{document_id}", {
      params: { path: { document_id: documentId } },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/**
 * 서버가 준 조각. 스키마(`components`)의 블록 범위는 두 칸 튜플이지만, 요청 함수가 돌려주는 응답 타입에서는 길이를 모르는
 * `number[]` 로 나온다(타입 검사가 그렇게 알렸다). 그래서 두 칸인지 보고 튜플로 옮긴다.
 */
interface RawChunk extends Omit<ChunkRow, "location"> {
  readonly location: Omit<ChunkRow["location"], "block_range"> & {
    readonly block_range: readonly number[];
  };
}

function chunkOf(raw: RawChunk): ChunkRow {
  const [first, last] = raw.location.block_range;
  if (first === undefined || last === undefined) {
    throw new Error("조각의 블록 범위가 두 칸이 아닙니다");
  }
  return { ...raw, location: { ...raw.location, block_range: [first, last] } };
}

/** 문서의 조각 한 쪽과 그 버전의 조각 수를 읽는다(`GET /api/v1/admin/documents/{document_id}/chunks`). */
export async function readChunks({
  documentId,
  after,
  knowledgeBase = null,
}: ChunkQuery): Promise<ChunkList> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/documents/{document_id}/chunks", {
      params: {
        path: { document_id: documentId },
        query: {
          limit: CHUNK_PAGE_SIZE,
          after: after ?? undefined,
          knowledge_base: knowledgeBase ?? undefined,
        },
      },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return { ...data, chunks: data.chunks.map(chunkOf) };
}

/** 파싱 결과의 블록 한 토막과 블록 전체 수를 읽는다(`GET /api/v1/admin/documents/{document_id}/content`). */
export async function readContent(documentId: string, start: number): Promise<ContentPage> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/documents/{document_id}/content", {
      params: { path: { document_id: documentId }, query: { start, limit: CONTENT_WINDOW } },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}
