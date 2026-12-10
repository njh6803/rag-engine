// 백업 화면 시험의 가짜 서버(MSW 처리기). 시험이 서버의 응답을 값으로 정하고, 화면이 보낸 요청을 남겨 본다. 서버처럼 삭제하면
// 목록에서 그 줄이 빠지고, '지금 백업'은 줄을 더하지 않는다(백업은 뒤에서 작업자가 만든다). 본문은 모두 생성 타입의 값이다.

import { http, HttpResponse } from "msw";
import type { BackupList, BackupRow, BackupSchedules } from "../api/backups";
import type { BackupStatus } from "../api/backups";
import { aBackupList } from "./backups";
import { aBackupStatus } from "./dashboard";
import { api, network, problem } from "./network";

export interface BackupServer {
  /** 화면이 보낸 쓰기 요청들(`POST /backups`, `DELETE /backups/<이름>`). 읽기는 세지 않는다. */
  readonly writes: string[];
  /** 목록을 읽은 요청의 `after` 값들(첫 쪽은 null 이다). */
  readonly afters: (string | null)[];
  /** 목록, 상태, 예약 목록을 읽은 수. */
  readonly reads: () => {
    readonly list: number;
    readonly status: number;
    readonly schedules: number;
  };
}

export interface Served {
  /** 첫 쪽의 목록. 기본은 줄 하나다. */
  readonly list?: BackupList;
  /** `after` 를 준 읽기에 줄 쪽들. 이름을 열쇠로, 그 이름 다음 줄들을 값으로 준다. */
  readonly pages?: Readonly<Record<string, readonly BackupRow[]>>;
  readonly status?: BackupStatus;
  readonly scheduleCount?: number;
}

function schedulesOf(count: number): BackupSchedules {
  return {
    schedules: Array.from({ length: count }, (_, index) => ({
      name: `schedule-${String(index + 1)}`,
      schedule: "daily 02:00",
      retention: 7,
      enabled: false,
      next_run_at: null,
      backup_count: 0,
      last_backup: null,
    })),
    timezone: "Asia/Seoul",
  };
}

/** 백업 화면이 읽는 셋(목록, 상태, 예약 목록)에 답하고 쓰기를 받는 서버. 다르게 답할 시험은 뒤에 `network.use` 로 덮는다. */
export function serveBackups(served: Served = {}): BackupServer {
  const writes: string[] = [];
  const afters: (string | null)[] = [];
  let list = 0;
  let status = 0;
  let schedules = 0;
  let current = served.list ?? aBackupList();
  network.use(
    http.get(api("/admin/backups"), ({ request }) => {
      const after = new URL(request.url).searchParams.get("after");
      afters.push(after);
      list += 1;
      if (after === null) {
        return HttpResponse.json(current);
      }
      return HttpResponse.json({ ...current, backups: served.pages?.[after] ?? [] });
    }),
    http.get(api("/admin/backup-status"), () => {
      status += 1;
      return HttpResponse.json(served.status ?? aBackupStatus());
    }),
    http.get(api("/admin/backup-schedules"), () => {
      schedules += 1;
      return HttpResponse.json(schedulesOf(served.scheduleCount ?? 1));
    }),
    http.post(api("/admin/backups"), () => {
      writes.push("POST /backups");
      return HttpResponse.json({ job_id: "0190f2c1-0000-7000-8000-0000000000b1" }, { status: 202 });
    }),
    http.delete(api("/admin/backups/:name"), ({ params }) => {
      const name = String(params["name"]);
      writes.push(`DELETE /backups/${name}`);
      current = {
        ...current,
        backups: current.backups.filter((row) => row.name !== name),
        total_count: current.total_count - 1,
      };
      return new HttpResponse(null, { status: 204 });
    }),
  );
  return { writes, afters, reads: () => ({ list, status, schedules }) };
}

/** `POST /backups` 가 이미 도는 백업 때문에 거절하게 한다(409 `backup_in_progress`). */
export function refusingBackupInProgress(): void {
  network.use(
    http.post(api("/admin/backups"), () =>
      HttpResponse.json(problem("backup_in_progress", "이미 백업이 도는 중입니다", 409), {
        status: 409,
      }),
    ),
  );
}
