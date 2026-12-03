// 문서 화면의 "원본" 탭이 서버에 보내는 요청과 그 주소(admin 명세 "원본 내기", 티켓 18). 원본 경로는 쿠키 요청만 받는다. PDF 는
// 뷰어가 그 경로를 같은 출처로 읽고, 다른 형식은 내려받기 링크가 같은 경로를 연다. 그 앞에 이 화면이 한 번 불러 보고(`probeOriginal`)
// 409 와 503 을 사람의 말로 보인다. 뷰어와 링크는 오류 본문(JSON)을 보일 줄 모르기 때문이다.

import { failureOf, unreachable } from "../failure";
import { adminClient } from "../session";
import type { DocumentRow } from "./index";

/** 뷰어 파일(pdf.js)을 내는 같은 출처의 주소. `web/tools/fetch-pdfjs.ts` 가 `public/pdfjs/` 에 푼다. */
export const VIEWER_PATH = "/pdfjs/web/viewer.html";

/** 문서의 원본 경로. 뷰어에 `file=` 로 넘기고 내려받기 링크가 연다. */
export function originalPath(documentId: string): string {
  return `/api/v1/admin/documents/${encodeURIComponent(documentId)}/original`;
}

/** 원본을 PDF 뷰어로 띄울 수 있는 문서다. 서버가 `application/pdf` 로 내는 문서와 같다. */
export function isPdf(document: Pick<DocumentRow, "mime">): boolean {
  return document.mime === "application/pdf";
}

/** 키의 마지막 토막. 내려받기 링크의 이름이다. 서버가 보내는 이름이 우선이라 링크의 이름은 보조다. */
export function fileNameOf(key: string): string {
  return key.slice(key.lastIndexOf("/") + 1);
}

/** 조각을 골라 뷰어가 옮겨 갈 자리. `serial` 은 같은 쪽을 다시 골라도 주소가 달라지게 한다. */
export interface ViewerTarget {
  /** 쪽 번호(1부터). */
  readonly page: number;
  readonly serial: number;
}

/**
 * 뷰어를 여는 주소. 파일은 원본 경로 하나다. 고른 조각이 있으면 `#page=N` 으로 그 쪽을 연다. 뷰어는 이 부분(해시)이 바뀐 것을
 * 따라가므로, 같은 `<iframe>` 에서 이 값만 바꿔도 쪽이 넘어간다. `pick` 은 뷰어가 읽지 않는 칸이다.
 */
export function viewerAddress(documentId: string, target: ViewerTarget | null): string {
  const base = `${VIEWER_PATH}?file=${encodeURIComponent(originalPath(documentId))}`;
  return target === null
    ? base
    : `${base}#page=${String(target.page)}&pick=${String(target.serial)}`;
}

/**
 * 원본을 한 번 불러 본다(`GET /api/v1/admin/documents/{document_id}/original`). 200 이면 본문을 읽지 않고 닫고 돌아온다.
 * 실패는 RequestFailure 로 던진다(409 `original_changed`, 409 `original_unavailable`, 409 `source_deleted`, 503
 * `source_unreadable`, 404, 서버에 닿지 못함). `signal` 로 끊으면 그 오류를 그대로 던진다.
 */
export async function probeOriginal(documentId: string, signal: AbortSignal): Promise<void> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/documents/{document_id}/original", {
      params: { path: { document_id: documentId } },
      parseAs: "stream",
      signal,
    })
    .catch((cause: unknown) => {
      if (signal.aborted) {
        throw cause;
      }
      throw unreachable(cause);
    });
  if (!response.ok) {
    throw failureOf(response.status, error);
  }
  await data?.cancel();
}
