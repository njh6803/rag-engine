// 백업 화면 시험의 가짜 서버(MSW 처리기). 시험이 서버의 응답을 값으로 정하고, 화면이 보낸 요청을 남겨 본다. 서버처럼 삭제하면
// 목록에서 그 줄이 빠지고, '지금 백업'은 줄을 더하지 않는다(백업은 뒤에서 작업자가 만든다). 예약도 서버처럼 생성, 수정, 켜기와
// 끄기, 삭제가 목록에 반영된다. 본문은 모두 생성 타입의 값이다.

import { http, HttpResponse } from "msw";
import type {
  BackupList,
  BackupRow,
  BackupScheduleChange,
  BackupScheduleItem,
  BackupSchedules,
  NewBackupSchedule,
} from "../api/backups";
import type { BackupStatus } from "../api/backups";
import { aBackupList, aBackupSchedule, aBackupScheduleList } from "./backups";
import { aBackupStatus } from "./dashboard";
import { api, network, problem } from "./network";

/** 화면이 보낸 예약 쓰기 요청 하나. 본문이 없는 요청은 null 이다. */
export interface ScheduleCall {
  readonly method: string;
  readonly path: string;
  readonly body: unknown;
}

export interface BackupServer {
  /** 화면이 보낸 백업 쓰기 요청들(`POST /backups`, `DELETE /backups/<이름>`). 읽기는 세지 않는다. */
  readonly writes: string[];
  /** 화면이 보낸 예약 요청들(생성, 수정, 켜기, 끄기, 삭제, 일정 미리 보기)과 본문. 읽기는 세지 않는다. */
  readonly scheduleCalls: ScheduleCall[];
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
  /** 예약 목록. 기본은 켜진 `daily` 예약 하나다. */
  readonly schedules?: readonly BackupScheduleItem[];
  /** 예약을 이름 없이 수만 정할 때(알림 시험). 줄은 모두 꺼진 예약이다. `schedules` 가 있으면 쓰지 않는다. */
  readonly scheduleCount?: number;
}

/** 예약의 다음 실행(UTC). 가짜 서버는 일정을 풀지 않고 늘 같은 값을 준다. 서울 시각으로 12-08 02:00 이다. */
export const NEXT_RUN = "2026-12-07T17:00:00Z";
/** 일정 미리 보기가 주는 세 시각(UTC). */
export const PREVIEW_RUNS: readonly string[] = [
  "2026-12-07T17:00:00Z",
  "2026-12-08T17:00:00Z",
  "2026-12-09T17:00:00Z",
];

function offSchedules(count: number): BackupScheduleItem[] {
  return Array.from({ length: count }, (_, index) =>
    aBackupSchedule({
      name: `schedule-${String(index + 1)}`,
      enabled: false,
      next_run_at: null,
      backup_count: 0,
      last_backup: null,
    }),
  );
}

/** 백업 화면이 읽는 셋(목록, 상태, 예약 목록)에 답하고 쓰기를 받는 서버. 다르게 답할 시험은 뒤에 `network.use` 로 덮는다. */
export function serveBackups(served: Served = {}): BackupServer {
  const writes: string[] = [];
  const scheduleCalls: ScheduleCall[] = [];
  const afters: (string | null)[] = [];
  let list = 0;
  let status = 0;
  let schedules = 0;
  let current = served.list ?? aBackupList();
  let currentSchedules: BackupScheduleItem[] = [
    ...(served.schedules ??
      (served.scheduleCount === undefined
        ? [aBackupSchedule()]
        : offSchedules(served.scheduleCount))),
  ];
  const scheduleList = (): BackupSchedules => aBackupScheduleList(currentSchedules);
  const call = (request: Request, body: unknown): void => {
    scheduleCalls.push({ method: request.method, path: new URL(request.url).pathname, body });
  };
  const notFound = () =>
    HttpResponse.json(problem("backup_schedule_not_found", "없는 예약입니다", 404), {
      status: 404,
    });
  const change = (name: string, apply: (item: BackupScheduleItem) => BackupScheduleItem) => {
    const found = currentSchedules.find((item) => item.name === name);
    if (found === undefined) {
      return null;
    }
    const next = apply(found);
    currentSchedules = currentSchedules.map((item) => (item.name === name ? next : item));
    return next;
  };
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
      return HttpResponse.json(scheduleList());
    }),
    http.post<never, NewBackupSchedule>(api("/admin/backup-schedules"), async ({ request }) => {
      const body = await request.json();
      call(request, body);
      if (currentSchedules.some((item) => item.name === body.name)) {
        return HttpResponse.json(
          problem("backup_schedule_name_taken", "이미 있는 이름입니다", 409),
          { status: 409 },
        );
      }
      const created = aBackupSchedule({
        name: body.name,
        schedule: body.schedule,
        retention: body.retention,
        enabled: body.enabled,
        next_run_at: body.enabled ? NEXT_RUN : null,
        backup_count: 0,
        last_backup: null,
      });
      // 서버는 이름을 `collate "C"` 로 정렬한다(글자 값 순서). 이름은 겹치지 않으므로 같은 값은 없다.
      currentSchedules = [...currentSchedules, created].toSorted((a, b) =>
        a.name > b.name ? 1 : -1,
      );
      return HttpResponse.json(created, { status: 201 });
    }),
    http.patch<{ name: string }, BackupScheduleChange>(
      api("/admin/backup-schedules/:name"),
      async ({ request, params }) => {
        const body = await request.json();
        call(request, body);
        const updated = change(params.name, (item) => ({
          ...item,
          schedule: body.schedule,
          retention: body.retention,
        }));
        return updated === null ? notFound() : HttpResponse.json(updated);
      },
    ),
    http.post<{ name: string }>(
      api("/admin/backup-schedules/:name/enable"),
      ({ request, params }) => {
        call(request, null);
        const updated = change(params.name, (item) => ({
          ...item,
          enabled: true,
          next_run_at: NEXT_RUN,
        }));
        return updated === null ? notFound() : HttpResponse.json(updated);
      },
    ),
    http.post<{ name: string }>(
      api("/admin/backup-schedules/:name/disable"),
      ({ request, params }) => {
        call(request, null);
        const updated = change(params.name, (item) => ({
          ...item,
          enabled: false,
          next_run_at: null,
        }));
        return updated === null ? notFound() : HttpResponse.json(updated);
      },
    ),
    http.delete<{ name: string }>(api("/admin/backup-schedules/:name"), ({ request, params }) => {
      call(request, null);
      if (!currentSchedules.some((item) => item.name === params.name)) {
        return notFound();
      }
      currentSchedules = currentSchedules.filter((item) => item.name !== params.name);
      return new HttpResponse(null, { status: 204 });
    }),
    http.post<never, { schedule: string }>(
      api("/admin/backup-schedule-previews"),
      async ({ request }) => {
        const body = await request.json();
        call(request, body);
        return HttpResponse.json({ next_runs: [...PREVIEW_RUNS], timezone: "Asia/Seoul" });
      },
    ),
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
  return { writes, scheduleCalls, afters, reads: () => ({ list, status, schedules }) };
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

/** 예약 요청(`method` 와 경로 `path`)을 이 422 로 거절하게 한다. `errors` 가 칸마다의 까닭이다. */
export function refusingSchedule(
  method: "post" | "patch",
  path: string,
  errors: readonly {
    readonly loc: readonly (string | number)[];
    readonly type: string;
    readonly msg: string;
  }[],
): void {
  const reject = () =>
    HttpResponse.json(
      { ...problem("validation_error", "입력이 맞지 않습니다", 422), errors },
      { status: 422 },
    );
  network.use(method === "post" ? http.post(api(path), reject) : http.patch(api(path), reject));
}
