// 원천 화면이 서버의 값을 화면의 말로 가르는 규칙(admin 명세 "화면이 쓰는 조회", "동기화의 진행", "동기화 취소", "원천 삭제와 복구의
// 진행"). 서버는 칸을 주고 이 파일이 어느 글자와 모양으로 보일지 정한다.

import type { Source, SyncRecord } from "../api/sources";
import { count } from "./time";

/** 원천의 종류 글자. 서버 경로 커넥터가 가져오는 원천은 "서버 폴더", 이름이 `upload` 인 밀어 넣는 원천은 "파일 올리기", 그 밖의 밀어 넣는 원천은 "수집 API" 다. */
export function sourceKindLabel(source: Pick<Source, "kind" | "connector" | "name">): string {
  if (source.kind === "pull") {
    return source.connector === "server_path" ? "서버 폴더" : (source.connector ?? "가져오는 원천");
  }
  return source.name === "upload" ? "파일 올리기" : "수집 API";
}

/** 동기화 기록 하나가 화면에서 어느 상태로 보이는가. */
export type RecordState =
  "queued" | "running" | "cancelling" | "succeeded" | "failed" | "cancelled" | "not_started";

/** 표시가 있고 `running` 인 기록은 취소하는 중, `failure_code` 가 `sync_cancelled` 인 기록은 취소됨이다. */
export function recordStateOf(record: SyncRecord): RecordState {
  if (record.status === "running" && record.cancel_requested_at !== null) {
    return "cancelling";
  }
  if (record.status === "failed" && record.failure_code === "sync_cancelled") {
    return "cancelled";
  }
  return record.status;
}

/** 대기 중이거나 돌고 있는 동기화인가. 이 동안은 취소할 수 있고 지금 동기화를 다시 누를 수 없다. */
export function isActive(record: SyncRecord | null): boolean {
  return record !== null && (record.status === "queued" || record.status === "running");
}

/** 대기 중이거나 도는 기록이면 그 기록이고, 아니면 null 이다. 타입을 좁혀 쓸 때 `isActive` 대신 쓴다. */
export function activeOf(record: SyncRecord | null): SyncRecord | null {
  return record !== null && isActive(record) ? record : null;
}

/** 진행 막대가 어떻게 보이는가. */
export type ProgressView =
  | { readonly kind: "listing" }
  | { readonly kind: "empty" }
  | { readonly kind: "none" }
  | { readonly kind: "bar"; readonly processed: number; readonly listed: number };

/**
 * 진행 막대는 `processed / listed` 다. `listed` 가 없으면 목록을 받는 중이다. `listed` 가 0 이면 폴더에 파일이 없어 0 으로
 * 나누지 않고 다 찬 막대다. `processed` 가 없는 옛 기록에는 막대를 그리지 않는다.
 */
export function progressOf(record: SyncRecord): ProgressView {
  if (record.listed === null) {
    return { kind: "listing" };
  }
  if (record.listed === 0) {
    return { kind: "empty" };
  }
  if (record.processed === null) {
    return { kind: "none" };
  }
  return { kind: "bar", processed: record.processed, listed: record.listed };
}

/** 원천 하나가 목록과 머리에서 보이는 상태. */
export type SourceState =
  | { readonly kind: "deleting"; readonly remaining: number }
  | { readonly kind: "restoring"; readonly remaining: number }
  | { readonly kind: "deleted" }
  | { readonly kind: "push" }
  | { readonly kind: "syncing"; readonly cancelling: boolean }
  | { readonly kind: "paused" }
  | { readonly kind: "failed" }
  | { readonly kind: "cancelled" }
  | { readonly kind: "not_started" }
  | { readonly kind: "done" }
  | { readonly kind: "never" };

/**
 * 원천의 상태. 지우거나 복구하는 작업이 도는 동안이 먼저고, 그다음 지운 원천, 밀어 넣는 원천, 돌고 있는 동기화, 일시 중지,
 * 마지막 동기화의 결과 차례다. 그룹을 옮기는 작업은 동기화와 일시 중지를 막지 않아 상태를 바꾸지 않는다(`changeLineOf` 가
 * 진행 줄로 알린다). 일시 중지한 원천도 사람이 누른 동기화는 돌 수 있어 돌고 있으면 그것이 먼저 보인다.
 */
export function sourceStateOf(source: Source): SourceState {
  if (source.change !== null && source.change.kind !== "move_group") {
    return {
      kind: source.change.kind === "delete" ? "deleting" : "restoring",
      remaining: source.change.remaining_documents,
    };
  }
  if (source.deleted_at !== null) {
    return { kind: "deleted" };
  }
  if (source.kind === "push") {
    return { kind: "push" };
  }
  const last = source.last_sync;
  const active = activeOf(last);
  if (active !== null) {
    return { kind: "syncing", cancelling: recordStateOf(active) === "cancelling" };
  }
  if (source.paused === true) {
    return { kind: "paused" };
  }
  if (last === null) {
    return { kind: "never" };
  }
  switch (recordStateOf(last)) {
    case "failed":
      return { kind: "failed" };
    case "cancelled":
      return { kind: "cancelled" };
    case "not_started":
      return { kind: "not_started" };
    default:
      return { kind: "done" };
  }
}

/** 서버가 준 설정에서 폴더 이름. 서버 경로 원천이 아니거나 폴더가 글자가 아니면 null 이다. */
export function folderOf(source: Pick<Source, "config">): string | null {
  const folder = source.config?.["folder"];
  return typeof folder === "string" ? folder : null;
}

/** 목록의 종류 거르기. 값은 `sourceKindLabel` 의 글자와 같은 갈래다. */
export type KindFilter = "all" | "server" | "api" | "upload";
/** 목록의 상태 거르기. */
export type StatusFilter = "all" | "failed" | "syncing" | "paused";

export interface SourceFilter {
  readonly name: string;
  readonly kind: KindFilter;
  readonly status: StatusFilter;
  /** 지운 원천도 보는가. 지우거나 복구하는 작업이 도는 원천은 이 값과 상관없이 보인다. */
  readonly showDeleted: boolean;
}

const KIND_OF_LABEL: Readonly<Record<string, Exclude<KindFilter, "all">>> = {
  "서버 폴더": "server",
  "수집 API": "api",
  "파일 올리기": "upload",
};

/** 목록에 보일 원천들. 읽은 차례를 지킨다. */
export function filterSources(sources: readonly Source[], filter: SourceFilter): readonly Source[] {
  const needle = filter.name.trim().toLowerCase();
  return sources.filter((source) => {
    if (source.deleted_at !== null && source.change === null && !filter.showDeleted) {
      return false;
    }
    if (needle !== "" && !source.name.toLowerCase().includes(needle)) {
      return false;
    }
    if (filter.kind !== "all" && KIND_OF_LABEL[sourceKindLabel(source)] !== filter.kind) {
      return false;
    }
    return filter.status === "all" || sourceStateOf(source).kind === filter.status;
  });
}

/** 건너뜀이나 실패처럼 사유별 개수의 합. */
export function sumOf(counts: Readonly<Record<string, number>>): number {
  return Object.values(counts).reduce((sum, value) => sum + value, 0);
}

/** 원천에 도는 작업(지우기, 복구, 그룹 옮기기)의 진행 줄. 도는 작업이 없으면 null 이다. */
export function changeLineOf(source: Pick<Source, "name" | "group" | "change">): string | null {
  const change = source.change;
  if (change === null) {
    return null;
  }
  const left = `남은 문서 ${count(change.remaining_documents)}건`;
  switch (change.kind) {
    case "delete":
      return `${source.name}: 지우는 중, ${left}`;
    case "restore":
      return `${source.name}: 복구하는 중, ${left}`;
    case "move_group":
      return `${source.name}: 문서를 ${source.group ?? ""} 그룹으로 옮기는 중입니다. ${left}`;
  }
}
