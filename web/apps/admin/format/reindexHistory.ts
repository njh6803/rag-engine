// '마지막 재색인' 칸과 '재색인 기록' 표의 글(qdrant-search 명세 "화면: 지식베이스", 그려 둔 보드 9b `kb-ok`). 결과는 재색인이
// 끝난 때의 값이라 뒤에 문서를 다시 수집해도 바뀌지 않는다. 칸의 값이 `null` 인 것은 이 기능 전에 끝난 재색인이고(기록 없음),
// 까닭이 빈 목록인 것은 까닭 없이 시작한 것이다(직접 시작함).

import type { IndexVersion, LastReindex, ReindexReason } from "../api/knowledgeBases";
import { monthDayTime } from "./time";

/** 결과 글의 색. 기록이 없으면 `none` 이고 아이콘 없이 글만 선다. */
export type ResultTone = "success" | "danger" | "none";

/** '마지막 재색인' 칸. `when` 은 끝난 때이고 기록이 없으면 `null` 이다. */
export interface LastReindexFact {
  readonly when: string | null;
  readonly text: string;
  readonly tone: ResultTone;
}

/** 재색인 기록의 한 줄. `reasons` 와 `finishedAt` 의 `null` 은 그 값을 적은 적이 없다는 뜻이다. 올릴 때 돌고 있던 재색인은
 * `reasons` 만 비고 `finishedAt` 은 있다. */
export interface ReindexRow {
  readonly id: string;
  readonly number: number;
  readonly startedAt: string;
  readonly finishedAt: string | null;
  readonly reasons: string | null;
  readonly result: string;
  readonly tone: ResultTone;
}

/** 표에 보이는 재색인의 수. */
const HISTORY_LIMIT = 20;

const NO_RECORD = "기록 없음";

type ChunkingField = NonNullable<IndexVersion["changed_chunking"]>[number];

const CHANGED_CHUNKING_TEXT = {
  strategy: "청킹 전략을 바꿈",
  max_tokens: "조각 최대 크기를 바꿈",
  overlap_tokens: "겹침을 바꿈",
} as const satisfies Record<ChunkingField, string>;

const REASON_TEXT = {
  embedding_changed: "임베딩 모델을 바꿈",
  chunking_settings_changed: "청킹 설정을 바꿈",
  chunker_changed: "새 릴리스가 조각 나누기를 바꿈",
  tokenizer_changed: "새 릴리스가 낱말 분석기를 바꿈",
  schema_changed: "새 릴리스가 색인 형식을 바꿈",
  no_current_version: "색인 버전이 없었음",
} as const satisfies Record<ReindexReason, string>;

export function lastReindexFact(last: LastReindex | null): LastReindexFact {
  if (last === null) {
    return { when: null, text: "없음", tone: "none" };
  }
  const failed = failedCount(last);
  if (last.finished_at === null || last.outcome === null || failed === null) {
    return { when: null, text: NO_RECORD, tone: "none" };
  }
  const when = monthDayTime(last.finished_at);
  if (last.outcome === "kept") {
    return { when, text: "바꾸지 못함", tone: "danger" };
  }
  return failed === 0
    ? { when, text: "모두 성공", tone: "success" }
    : { when, text: `${String(failed)}건 실패`, tone: "danger" };
}

/**
 * 색인 버전 목록(최근 것부터)에서 재색인 기록의 줄을 만든다. 번호 1인 첫 색인과 도는 중인 재색인은 넣지 않고 최근 20건까지다.
 */
export function reindexHistoryOf(versions: readonly IndexVersion[]): readonly ReindexRow[] {
  return versions
    .filter((version) => version.number > 1 && version.status !== "building")
    .slice(0, HISTORY_LIMIT)
    .map((version) => ({
      id: version.id,
      number: version.number,
      startedAt: monthDayTime(version.created_at),
      finishedAt: version.finished_at === null ? null : monthDayTime(version.finished_at),
      reasons: reasonsText(version),
      ...resultOf(version),
    }));
}

/** 실패한 문서의 수. 기록이 없으면 `null` 이다. */
function failedCount(
  record: Pick<IndexVersion, "failed_searchable" | "failed_missing">,
): number | null {
  const { failed_searchable: searchable, failed_missing: missing } = record;
  return searchable === null || missing === null ? null : searchable + missing;
}

function reasonsText(version: IndexVersion): string | null {
  const reasons = version.reindex_reasons;
  if (reasons === null) {
    return null;
  }
  if (reasons.length === 0) {
    return "직접 시작함";
  }
  const changed = version.changed_chunking ?? [];
  return reasons
    .flatMap((reason) =>
      reason === "chunking_settings_changed" && changed.length > 0
        ? changed.map((field) => CHANGED_CHUNKING_TEXT[field])
        : [REASON_TEXT[reason]],
    )
    .join(", ");
}

function resultOf(version: IndexVersion): { readonly result: string; readonly tone: ResultTone } {
  const { outcome, failed_searchable: searchable, failed_missing: missing } = version;
  if (outcome === null || searchable === null || missing === null) {
    return { result: NO_RECORD, tone: "none" };
  }
  if (outcome === "kept") {
    return { result: "실패, 옛 색인을 그대로 둠", tone: "danger" };
  }
  const failed = searchable + missing;
  if (failed === 0) {
    return { result: "모두 성공", tone: "success" };
  }
  const head = `${String(failed)}건 실패`;
  if (missing === 0) {
    return { result: `${head}, 옛 설정의 조각으로 검색됨`, tone: "danger" };
  }
  if (searchable === 0) {
    return { result: `${head}, 검색에서 빠짐`, tone: "danger" };
  }
  return {
    result: `${head}(${String(searchable)}건은 옛 설정의 조각으로 검색됨, ${String(missing)}건은 검색에서 빠짐)`,
    tone: "danger",
  };
}
