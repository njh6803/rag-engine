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
 * 조각 목록이 비었을 때 그 까닭을 사람의 말로 쓴다. 문서의 상태가 까닭을 가르고, 색인을 마친 문서는 읽은 지식베이스가 없어서인지
 * 아직 이 버전에 색인하지 않아서인지를 가른다. 지식베이스 없음인 문서의 문서 화면은 이 글 대신 알림 칸(`NoKnowledgeBasePanel`)을
 * 그리므로 그 갈래는 모든 상태를 빠짐없이 가르려고 둔 것이다.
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
    case "no_knowledge_base":
      return "이 문서의 그룹이 어느 지식베이스에도 들어 있지 않아 조각이 없습니다.";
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
    case "no_knowledge_base":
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

/** 문서가 지식베이스 하나에 가진 색인 상태 한 줄(문서의 `indexes` 한 칸). */
export type DocumentIndex = DocumentRow["indexes"][number];

/** 지식베이스 하나의 버전 번호. 지식베이스 목록에서 읽고, 목록을 아직 읽지 못했으면 둘 다 null 이다. */
export interface KnowledgeBaseVersions {
  readonly current: number | null;
  readonly building: number | null;
}

/** 문서가 든 지식베이스 하나. 조각 목록의 선택지가 된다. */
export interface IndexedKnowledgeBase {
  readonly id: string;
  readonly name: string;
  /** 현재 버전에 든 이 문서의 조각 수. */
  readonly chunkCount: number;
}

/** 문서가 든 지식베이스들을 중복 없이 모은다. 순서는 서버가 준 이름순 그대로다. 그룹이 어느 지식베이스에도 들지 않았으면 빈 목록이다. */
export function indexedKnowledgeBases(
  indexes: readonly DocumentIndex[],
): readonly IndexedKnowledgeBase[] {
  const order: string[] = [];
  const found = new Map<string, { name: string; chunkCount: number }>();
  for (const index of indexes) {
    const known = found.get(index.knowledge_base_id);
    const chunkCount = index.index_version === "current" ? index.chunk_count : 0;
    if (known === undefined) {
      order.push(index.knowledge_base_id);
      found.set(index.knowledge_base_id, { name: index.knowledge_base, chunkCount });
    } else if (index.index_version === "current") {
      known.chunkCount = chunkCount;
    }
  }
  return order.flatMap((id) => {
    const known = found.get(id);
    return known === undefined ? [] : [{ id, name: known.name, chunkCount: known.chunkCount }];
  });
}

/**
 * 지식베이스마다 검색이 보는 버전 하나. 현재 버전이고, 현재 버전이 없으면 만드는 중인 버전이다. 서버는 한 지식베이스 안에서 현재 버전을
 * 먼저 낸다(서버의 상태 규칙 `_visible_indexes` 와 같다).
 */
export function visibleIndexes(indexes: readonly DocumentIndex[]): readonly DocumentIndex[] {
  const first = new Map<string, DocumentIndex>();
  for (const index of indexes) {
    if (!first.has(index.knowledge_base_id)) {
      first.set(index.knowledge_base_id, index);
    }
  }
  return [...first.values()];
}

/**
 * 문서 화면의 알림에 적는 검색 여부의 글(qdrant-search 티켓 05, 그려 둔 보드 doc-view, doc-kept, doc-dropped). 갈래는 서버의
 * `notice` 다. 검색에서 빠진 때에는 빠진 지식베이스를 모델을 바꾼 재색인 때문인 것과 아닌 것으로 나눠 적는다. 지금 모델이 바뀐
 * 지식베이스(`model_changed`)는 다시 수집해도 지금 색인에 들지 못할 수 있으므로 다시 수집하면 된다고 적지 않는다. 그런 지식베이스가 함께 있으면
 * 옛 설정으로 계속 검색되는 곳의 이름을 붙인다. 적을 것이 없으면 빈 목록이다.
 */
export function searchSentences(document: DocumentRow): readonly string[] {
  switch (document.notice) {
    case null:
    case "waiting_unreachable":
    case "waiting_no_space":
    case "waiting_refused":
      // 기다리는 문서는 `waitingAlert` 가 제 알림을 낸다.
      return [];
    case "old_settings": {
      const visible = visibleIndexes(document.indexes);
      const still = visible.filter((index) => index.old_settings && !index.model_changed);
      const where = visible.some((index) => index.model_changed)
        ? `${still.map((index) => index.knowledge_base).join(", ")}에서는 `
        : "";
      const next =
        document.overall_status === "failed"
          ? "다시 수집이 성공하면 새 설정으로 만든 조각으로 바뀝니다."
          : "새 설정으로 조각을 만들면 바뀝니다.";
      return [`${where}옛 설정으로 만든 조각으로 계속 검색됩니다. ${next}`];
    }
    case "still_searchable":
      return ["앞서 만든 조각이 지금 내용에 맞아 검색은 그대로 됩니다."];
    case "not_searchable": {
      const missing = visibleIndexes(document.indexes).filter((index) => index.chunk_count === 0);
      const joined = (indexes: readonly DocumentIndex[]): string =>
        indexes.map((index) => index.knowledge_base).join(", ");
      const names = (byModel: boolean): string =>
        joined(
          missing.filter((index) => !index.model_changed && index.missing_by_model === byModel),
        );
      const changed = joined(missing.filter((index) => index.model_changed));
      const byModel = names(true);
      const others = names(false);
      return [
        ...(changed === ""
          ? []
          : [`지금 내용으로 만든 조각이 없어 ${changed}에서는 검색되지 않습니다.`]),
        ...(byModel === ""
          ? []
          : [
              `임베딩 모델을 바꾼 재색인이라 옛 조각을 쓸 수 없어 ${byModel}에서는 검색되지 않습니다. 다시 수집이 성공하면 다시 검색됩니다.`,
            ]),
        ...(others === ""
          ? []
          : [
              `지금 내용으로 만든 조각이 없어 ${others}에서는 검색되지 않습니다. 다시 수집이 성공하면 검색됩니다.`,
            ]),
      ];
    }
  }
}

/** Qdrant를 기다리는 까닭의 글. 문서 목록의 한 줄과 문서 화면의 알림 제목이 같다. */
export const WAITING_TITLES = {
  waiting_unreachable: "Qdrant가 돌아오기를 기다립니다",
  waiting_no_space: "Qdrant에 자리가 나기를 기다립니다",
  waiting_refused: "Qdrant가 다시 받기를 기다립니다",
} as const;

const WAITING_HEAD = "조각은 다 만들었지만";
const WAITING_UNTIL = "그때까지 이번에 넣거나 고친 내용은 검색에 나오지 않습니다.";

/**
 * 검색 사본(Qdrant)에 반영되기를 기다리는 문서의 알림(qdrant-search 티켓 17, 그려 둔 보드 doc-waiting 의 6d). 제목은 문서
 * 목록의 한 줄과 같은 글이고 까닭마다 글이 다르다. 닿지 못한 때는 검색이 모두 멈추므로 확정한 그림의 글("이 문서는")을 그대로
 * 둔다. 기다리지 않는 문서면 null 이다.
 */
export function waitingAlert(
  notice: DocumentRow["notice"],
): { readonly title: string; readonly body: string } | null {
  switch (notice) {
    case "waiting_unreachable":
      return {
        title: WAITING_TITLES.waiting_unreachable,
        body: `${WAITING_HEAD} Qdrant에 닿지 못해 검색 사본에 넣지 못했습니다. Qdrant가 돌아오면 저절로 마칩니다. 그때까지 이 문서는 검색에 나오지 않습니다.`,
      };
    case "waiting_no_space":
      return {
        title: WAITING_TITLES.waiting_no_space,
        body: `${WAITING_HEAD} Qdrant의 디스크에 남은 자리가 없어 검색 사본에 넣지 못했습니다. 자리를 늘리면 저절로 마칩니다. ${WAITING_UNTIL}`,
      };
    case "waiting_refused":
      return {
        title: WAITING_TITLES.waiting_refused,
        body: `${WAITING_HEAD} Qdrant가 거절해 검색 사본에 넣지 못했습니다. 대시보드의 알림을 확인하세요. 까닭이 풀리면 저절로 마칩니다. ${WAITING_UNTIL}`,
      };
    case null:
    case "old_settings":
    case "still_searchable":
    case "not_searchable":
      return null;
  }
}

/**
 * 임베딩 모델이 바뀐 지식베이스에 든 문서의 화면이 알리는 글. 새 색인으로 바뀔 때까지 그 지식베이스의 검색이 오류로 답할 수 있다.
 * 문서가 든 지식베이스가 하나면 "이 지식베이스", 둘 이상이면 바뀐 곳의 이름을 쓴다. 바뀐 곳이 없으면 null 이다.
 */
export function modelChangedWarning(
  document: DocumentRow,
): { readonly title: string; readonly body: string } | null {
  const visible = visibleIndexes(document.indexes);
  const changed = visible.filter((index) => index.model_changed);
  if (changed.length === 0) {
    return null;
  }
  const subject =
    visible.length === 1
      ? "이 지식베이스"
      : `지식베이스 ${changed.map((index) => index.knowledge_base).join(", ")}`;
  return {
    title: "설치의 임베딩 모델이 바뀌었습니다",
    body: `재색인이 끝날 때까지 ${subject}의 검색이 오류로 답할 수 있습니다.`,
  };
}

/**
 * 그 버전의 조각이 검색 사본(Qdrant)에 반영되기를 기다려 "반영하는 중입니다"라고 쓸 때다. 색인이 성공했고 조각이 있을 때만이다.
 * 실패하거나 건너뛰며 조각을 지운 것도 사본에 반영을 기다리지만, 그 줄은 검색되는지를 조각으로 가른다.
 */
export function isReflecting(index: DocumentIndex): boolean {
  return index.copy_waiting !== null && index.status === "indexed" && index.chunk_count > 0;
}

/**
 * 문서가 지식베이스 하나의 버전 하나에 반영된 모양을 한 줄로 쓴다. 현재 버전은 지금 든 조각으로 가른다. 옛 설정의 조각이 있으면 "옛
 * 설정으로 검색됩니다", 색인을 마쳤거나 실패했으면 조각이 있는지에 따라 "검색됩니다"나 "검색되지 않습니다", 아직 색인하는 중이거나
 * 검색 사본(Qdrant)에 반영되기를 기다리면(`copy_waiting`) "반영하는 중입니다"다. 모델이 바뀐 지식베이스는 조각이 있어도 "검색이 안 될 수 있습니다"다. 파일을 읽지 못한 문서(`documentStatus` 가 `failed`)는 색인하는 중이 아니므로 조각으로 가른다. 새로 만드는 버전이면 "새
 * 색인 버전"에 반영한 모양이다. 버전 번호를 모르면 번호 없이 "현재 색인 버전"이라 쓴다.
 */
export function indexStatusText(
  index: DocumentIndex,
  versionNumber: number | null,
  documentStatus: DocumentRow["status"] = "parsed",
): string {
  const building = index.index_version === "building";
  const label = building
    ? "새 색인 버전"
    : versionNumber === null
      ? "현재 색인 버전"
      : `색인 버전 ${String(versionNumber)}`;
  if (building) {
    if (index.status === "failed") {
      return `${label} 색인에 실패했습니다`;
    }
    return index.status === "indexed" ? `${label}에 반영했습니다` : `${label}에 반영하는 중입니다`;
  }
  if (index.model_changed && index.chunk_count > 0) {
    return `${label}에서 검색이 안 될 수 있습니다`;
  }
  if (isReflecting(index)) {
    return `${label}에 반영하는 중입니다`;
  }
  if (index.old_settings) {
    return `${label}에서 옛 설정으로 검색됩니다`;
  }
  const settled =
    index.status === "indexed" || index.status === "failed" || documentStatus === "failed";
  if (!settled) {
    return `${label}에 반영하는 중입니다`;
  }
  return index.chunk_count > 0 ? `${label}에서 검색됩니다` : `${label}에 없어 검색되지 않습니다`;
}

/** 조각 목록에서 지식베이스를 고르는 칸의 선택지 글. 지식베이스마다 청킹이 달라 조각 수가 다르다. */
export function chunkPickerLabel(knowledgeBase: IndexedKnowledgeBase): string {
  return `${knowledgeBase.name} (조각 ${String(knowledgeBase.chunkCount)})`;
}
