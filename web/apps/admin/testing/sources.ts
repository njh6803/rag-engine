// 원천 화면 시험과 견본이 쓰는 서버 응답의 틀. 생성 타입으로 적어 계약이 바뀌면 컴파일에서 깨진다. 기본값은 서버 폴더 원천 하나이고
// 시험이 필요한 칸만 덮는다.

import type { Source, SyncRecord } from "../api/sources";
import { aGroupId } from "./ids";

const T0 = new Date(2026, 10, 26, 17, 36, 0);

/** 화면 시간대의 시각을 서버가 주는 꼴로 쓴다. */
export function at(month: number, day: number, hour: number, minute: number): string {
  return new Date(2026, month - 1, day, hour, minute, 0).toISOString();
}

export function aRecord(overrides: Partial<SyncRecord> = {}): SyncRecord {
  return {
    id: "0190f2c1-0000-7000-8000-0000000000a1",
    source: "nas-manuals",
    job_id: "0190f2c1-0000-7000-8000-0000000000b1",
    trigger: "schedule",
    options: {},
    status: "succeeded",
    failure_code: null,
    created_at: T0.toISOString(),
    started_at: T0.toISOString(),
    finished_at: new Date(T0.getTime() + 190_000).toISOString(),
    listed: 13,
    processed: 13,
    cancel_requested_at: null,
    added: 3,
    updated: 9,
    deleted: 1,
    unchanged: 0,
    skipped: { unsupported_format: 1 },
    not_accepted: {},
    failed: {},
    ...overrides,
  };
}

export function aSource(overrides: Partial<Source> = {}): Source {
  return {
    name: "nas-manuals",
    kind: "pull",
    connector: "server_path",
    config: { folder: "manuals" },
    group_id: aGroupId("engineering"),
    group: "engineering",
    schedule: "0 2 * * *",
    next_run_at: at(11, 27, 2, 0),
    paused: false,
    exclude_patterns: [],
    created_at: at(10, 1, 9, 0),
    deleted_at: null,
    documents: { total: 1104, failed: 2, skipped: 5 },
    last_sync: aRecord(),
    change: null,
    ...overrides,
  };
}

/** 밀어 넣는 원천. 가져오는 원천만 쓰는 칸은 null 이다. */
export function aPushSource(name: string, documents = 8): Source {
  return aSource({
    name,
    kind: "push",
    connector: null,
    config: null,
    group_id: null,
    group: null,
    schedule: null,
    next_run_at: null,
    paused: null,
    exclude_patterns: null,
    documents: { total: documents, failed: 0, skipped: 0 },
    last_sync: null,
  });
}
