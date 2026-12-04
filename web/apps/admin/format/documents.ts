// 문서 하나의 화면이 쓰는 글자(admin 명세 "화면", 그려 둔 보드 doc-view). 형식 이름, 크기, 조각의 근거 위치를 한 줄로 쓴다.

import type { DocumentRow } from "../api/documents";
import type { ChunkRow } from "../api/documents/view";

const TYPES: Readonly<Record<string, string>> = {
  "application/pdf": "PDF",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "DOCX",
  // 서버가 HWPX 문서에 적는 형식 글자다(`domain/media_types.py` 의 `HWPX_MIME`).
  "application/hwp+zip": "HWPX",
};

/** 문서의 형식 이름. 아는 형식이 아니면 서버가 준 형식 글자를 그대로 쓴다. */
export function fileTypeOf(mime: string): string {
  return TYPES[mime] ?? mime;
}

/**
 * 파일 크기를 `2.4MB` 꼴로 쓴다. 1MB 보다 작으면 KB, 1KB 보다 작으면 바이트다. 1000 단위가 아니라 1024 단위다. 소수 첫째 자리로
 * 올리면 `1024.0KB` 가 되는 값(1MB 바로 아래)은 `1.0MB` 로 쓴다.
 */
export function sizeOf(bytes: number): string {
  const unit = 1024;
  if (bytes < unit) {
    return `${String(bytes)}B`;
  }
  const kilo = bytes / unit;
  if (kilo < unit - 0.05) {
    return `${kilo.toFixed(1)}KB`;
  }
  return `${(kilo / unit).toFixed(1)}MB`;
}

/** 조각의 차례. 서버의 번호는 0부터이고 화면은 1부터 센다. */
export function chunkNumber(chunk: Pick<ChunkRow, "ordinal">): number {
  return chunk.ordinal + 1;
}

/**
 * 조각 목록이 비었을 때 그 까닭을 사람의 말로 쓴다. 문서의 상태가 까닭을 가르고, 색인을 마친 문서는 지식베이스가 없어서인지
 * 아직 이 판에 색인하지 않아서인지를 가른다.
 */
export function emptyChunksMessage(
  status: DocumentRow["overall_status"],
  knowledgeBase: string | null,
): string {
  switch (status) {
    case "waiting":
    case "ingesting":
      return "아직 조각이 없습니다. 수집이 끝나면 조각이 여기에 나타납니다.";
    case "failed":
      return "수집하지 못해 조각이 없습니다.";
    case "skipped":
      return "건너뛴 문서라 조각이 없습니다.";
    case "deleted":
      return "임시 삭제한 문서라 조각이 없습니다.";
    case "indexed":
      return knowledgeBase === null
        ? "이 문서의 그룹이 든 지식베이스가 없어 조각이 없습니다."
        : "이 문서는 아직 이 지식베이스에 색인되지 않았습니다.";
  }
}

/** 파싱 결과가 비었을 때 그 까닭을 사람의 말로 쓴다. */
export function emptyContentMessage(status: DocumentRow["overall_status"]): string {
  switch (status) {
    case "waiting":
    case "ingesting":
      return "아직 파싱 결과가 없습니다. 수집이 끝나면 파싱 결과가 여기에 나타납니다.";
    case "failed":
      return "수집하지 못해 파싱 결과가 없습니다.";
    case "skipped":
      return "건너뛴 문서라 파싱 결과가 없습니다.";
    case "deleted":
      return "임시 삭제한 문서라 파싱 결과가 없습니다.";
    case "indexed":
      return "이 문서의 파싱 결과가 없습니다.";
  }
}

const KINDS: Readonly<Record<ChunkRow["location"]["block_kind"], string | null>> = {
  heading: null,
  paragraph: null,
  table: "표",
  list_item: "목록",
};

/**
 * 조각의 근거 위치를 한 줄로 쓴다. `12쪽, 3. 점검 주기 > 3.2 월간 점검, 표` 꼴이고, 쪽이 없는 형식은 쪽을 빼며, 절이 없으면 절을
 * 빼고, 첫 블록이 표나 목록 항목이면 그 말을 끝에 붙인다. 아무것도 없으면 빈 글이다.
 */
export function locationLine(location: ChunkRow["location"]): string {
  const parts: string[] = [];
  if (location.page !== null) {
    parts.push(`${String(location.page)}쪽`);
  }
  if (location.section.length > 0) {
    parts.push(location.section.join(" > "));
  }
  const kind = KINDS[location.block_kind];
  if (kind !== null) {
    parts.push(kind);
  }
  return parts.join(", ");
}
