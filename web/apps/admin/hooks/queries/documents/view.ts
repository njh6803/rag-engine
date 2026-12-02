// 문서 하나의 화면이 읽는 훅(admin 명세 "화면", 티켓 16). 문서는 대기나 수집 중이면 5초마다, 아니면 30초마다 다시 읽는다. 조각과
// 파싱 결과는 문서가 아직 끝나지 않았으면 5초마다 읽어, 수집이 끝나는 대로 화면에 선다. 같은 키를 두 곳에서 읽지 않는다
// (`usePolledRead`).

import {
  type ChunkList,
  type ChunkQuery,
  type ContentPage,
  readChunks,
  readContent,
  readDocument,
} from "../../../api/documents/view";
import type { DocumentRow } from "../../../api/documents";
import { type PolledRead, usePolledRead } from "../../usePolledRead";

const DOCUMENT = "document";
const CHUNKS = "document-chunks";
const CONTENT = "document-content";

export const documentViewKeys = {
  document: (documentId: string) => [DOCUMENT, documentId] as const,
  chunks: (query: ChunkQuery) => [CHUNKS, query] as const,
  content: (documentId: string, start: number) => [CONTENT, documentId, start] as const,
};

/** 수집이 끝나지 않은 문서다. 대기와 수집 중이다. */
export function isUnfinished(document: DocumentRow): boolean {
  return document.overall_status === "waiting" || document.overall_status === "ingesting";
}

/** 문서 하나. 없는 문서(404)는 읽기 실패로 돌려준다. */
export function useDocument(documentId: string): PolledRead<DocumentRow> {
  return usePolledRead(documentViewKeys.document(documentId), () => readDocument(documentId), {
    busy: isUnfinished,
  });
}

/** 조각 목록 한 쪽. `unfinished` 가 참이면 5초마다 읽는다(문서의 수집이 끝나면 조각이 생긴다). */
export function useChunks(query: ChunkQuery, unfinished: boolean): PolledRead<ChunkList> {
  return usePolledRead(documentViewKeys.chunks(query), () => readChunks(query), {
    busy: () => unfinished,
  });
}

/** 파싱 결과의 블록 한 토막. `unfinished` 가 참이면 5초마다 읽는다. */
export function useContent(
  documentId: string,
  start: number,
  unfinished: boolean,
): PolledRead<ContentPage> {
  return usePolledRead(
    documentViewKeys.content(documentId, start),
    () => readContent(documentId, start),
    { busy: () => unfinished },
  );
}
