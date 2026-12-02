// 원천 화면 시험의 가짜 서버(MSW 처리기). 시험이 서버의 응답을 값으로 정하고, 화면이 보낸 요청을 `calls` 에 남겨 본다. 읽기 응답과
// 쓰기 응답(일시 중지, 다시 시작, 취소, 동기화 시작, 지우기, 복구)의 본문은 모두 생성 타입의 값이라 계약이 바뀌면 컴파일에서
// 깨진다.

import type { components } from "@rag-engine/api-client";
import { http, HttpResponse } from "msw";
import type { Source, SyncRecord } from "../api/sources";
import { api, network, problem } from "./network";
import { aRecord, aSource } from "./sources";

/** 화면이 보낸 요청 하나. */
export interface Call {
  readonly method: string;
  readonly path: string;
  readonly body: unknown;
}

export interface SourceServer {
  /** 화면이 보낸 쓰기 요청들(읽기는 세지 않는다). */
  readonly calls: Call[];
  /** 읽기 요청의 수. 주기를 볼 때 쓴다. */
  readonly reads: () => number;
}

interface Served {
  /** 원천 목록. */
  readonly sources?: readonly Source[];
  /** 원천 하나(`/admin/sources/{name}`)의 응답. 차례대로 돌려주고 끝을 넘으면 마지막을 되풀이한다. */
  readonly source?: readonly Source[];
  /** 동기화 기록. 같은 방식으로 차례대로 돌려준다. */
  readonly records?: readonly (readonly SyncRecord[])[];
}

const JOB_ID = "0198f2c0-0000-7000-8000-000000000001";

const SYNC_REQUESTED: components["schemas"]["SyncRequestedResponse"] = {
  sync_record_id: "0198f2c0-0000-7000-8000-000000000002",
  job_id: JOB_ID,
};
const SOURCE_DELETION: components["schemas"]["SourceDeletionResponse"] = { job_id: JOB_ID };
const SOURCE_RESTORATION: components["schemas"]["SourceRestorationResponse"] = {
  job_id: JOB_ID,
  connection_check: null,
};

function nth<T>(items: readonly T[], at: number): T | undefined {
  return items[Math.min(at, items.length - 1)];
}

/** 읽기 응답을 정하고 쓰기 요청을 받아 적는다. 쓰기는 모두 성공(202 나 204)하며, 다르게 답할 시험은 뒤에 `network.use` 로 덮는다. */
export function serveSources(served: Served): SourceServer {
  const calls: Call[] = [];
  let reads = 0;
  const counters = { source: 0, records: 0 };
  network.use(
    http.get(api("/admin/sources"), () => {
      reads += 1;
      return HttpResponse.json({ sources: served.sources ?? [] });
    }),
    http.get(api("/admin/sources/:name"), () => {
      reads += 1;
      const found = nth(served.source ?? [], counters.source);
      counters.source += 1;
      return found === undefined
        ? HttpResponse.json(problem("source_not_found", "없음", 404), { status: 404 })
        : HttpResponse.json(found);
    }),
    http.get(api("/admin/sources/:name/sync-records"), () => {
      reads += 1;
      const found = nth(served.records ?? [], counters.records) ?? [];
      counters.records += 1;
      return HttpResponse.json({ sync_records: found });
    }),
    http.post(api("/admin/sources/:name/sync"), async ({ request }) => {
      calls.push({
        method: "POST",
        path: new URL(request.url).pathname,
        body: await request.json(),
      });
      return HttpResponse.json(SYNC_REQUESTED, { status: 202 });
    }),
    http.post(api("/admin/sources/:name/pause"), ({ request }) => {
      calls.push({ method: "POST", path: new URL(request.url).pathname, body: null });
      return HttpResponse.json(aSource({ paused: true }));
    }),
    http.post(api("/admin/sources/:name/resume"), ({ request }) => {
      calls.push({ method: "POST", path: new URL(request.url).pathname, body: null });
      return HttpResponse.json(aSource({ paused: false }));
    }),
    http.post(api("/admin/sources/:name/restore"), ({ request }) => {
      calls.push({ method: "POST", path: new URL(request.url).pathname, body: null });
      return HttpResponse.json(SOURCE_RESTORATION, { status: 202 });
    }),
    http.post(api("/admin/sources/:name/sync-records/:id/cancel"), ({ request }) => {
      calls.push({ method: "POST", path: new URL(request.url).pathname, body: null });
      return HttpResponse.json(aRecord({ status: "running", finished_at: null }));
    }),
    http.delete(api("/admin/sources/:name"), ({ request }) => {
      calls.push({ method: "DELETE", path: new URL(request.url).pathname, body: null });
      return HttpResponse.json(SOURCE_DELETION, { status: 202 });
    }),
  );
  return { calls, reads: () => reads };
}
