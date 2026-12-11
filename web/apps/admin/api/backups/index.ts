// 백업 화면이 서버에서 읽고 쓰는 자리(backup-upgrade 명세 "화면", "관리 API", 티켓 13). 요청 함수는 성공하면 값을 돌려주고 실패하면
// `RequestFailure` 를 던진다(응답을 받지 못한 것도 포함). 다만 '지금 백업'이 이미 도는 백업 때문에 거절된 것(409
// `backup_in_progress`)은 화면이 문구를 달리 보이므로 던지지 않고 값으로 돌려준다. 이 함수들은 SWR 의 읽기 함수나 이벤트
// 처리기에서만 부른다(클라이언트가 `location` 을 읽으므로 브라우저에서만 선다).
//
// 백업 상태(`BackupStatus`)는 대시보드가 이미 쓰는 같은 응답이라 그 타입을 다시 내보낸다. 이 파일은 계약 파일을 고치지 않고
// 08, 09, 10, 12가 만든 생성 클라이언트를 쓴다.

import type { components } from "@rag-engine/api-client";
import type { BackupStatus } from "../dashboard";
import { failureOf, unreachable } from "../failure";
import { adminClient } from "../session";

export type { BackupStatus, BackupWarning } from "../dashboard";

export type BackupRow = components["schemas"]["BackupResponse"];
export type BackupList = components["schemas"]["BackupListResponse"];
export type BackupFailure = components["schemas"]["BackupFailureResponse"];
export type BackupSchedules = components["schemas"]["BackupScheduleListResponse"];
export type BackupScheduleItem = components["schemas"]["BackupScheduleItemResponse"];
export type BackupSchedulePreview = components["schemas"]["BackupSchedulePreviewResponse"];

/** 예약을 만들 때 보내는 값. `enabled` 는 켜진 채 만들지다. */
export interface NewBackupSchedule {
  readonly name: string;
  readonly schedule: string;
  readonly retention: number;
  readonly enabled: boolean;
}

/** 예약을 고칠 때 보내는 값. 이름은 고칠 수 없어 싣지 않는다. */
export interface BackupScheduleChange {
  readonly schedule: string;
  readonly retention: number;
}

/** 한 번에 읽는 줄 수(명세 "화면"). 더 보기도 같은 수만큼 잇는다. */
export const PAGE_SIZE = 20;

/**
 * 백업 목록의 한 쪽(`GET /api/v1/admin/backups`). 최근 것부터다. `after` 가 있으면 그 이름의 다음 줄부터 낸다. 이름이 없는
 * 대기 중인 작업의 줄은 첫 쪽의 맨 앞에만 온다.
 */
export async function readBackups(after: string | null = null): Promise<BackupList> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/backups", {
      params: { query: { limit: PAGE_SIZE, ...(after === null ? {} : { after }) } },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** 백업 경고와 서버의 일정 시간대(`GET /api/v1/admin/backup-status`). 대시보드가 읽는 경고와 같은 값이다. */
export async function readBackupStatus(): Promise<BackupStatus> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/backup-status")
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** 백업 예약 목록(`GET /api/v1/admin/backup-schedules`). 예약 표와 알림 문장을 고르는 데 쓴다. */
export async function readBackupSchedules(): Promise<BackupSchedules> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/backup-schedules")
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** 백업 예약을 만든다(`POST /api/v1/admin/backup-schedules`). 이름이 겹치면 409 `backup_schedule_name_taken` 을 던진다. */
export async function createBackupSchedule(schedule: NewBackupSchedule): Promise<void> {
  const { data, error, response } = await adminClient()
    .POST("/api/v1/admin/backup-schedules", { body: schedule })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
}

/** 예약의 일정과 보관 개수를 고친다(`PATCH /api/v1/admin/backup-schedules/{name}`). 없는 예약이면 404 `backup_schedule_not_found`. */
export async function updateBackupSchedule(
  name: string,
  change: BackupScheduleChange,
): Promise<void> {
  const { data, error, response } = await adminClient()
    .PATCH("/api/v1/admin/backup-schedules/{name}", {
      params: { path: { name } },
      body: change,
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
}

/** 예약을 켜거나 끈다(`POST /api/v1/admin/backup-schedules/{name}/enable`, `/disable`). 이미 그 상태여도 200 이다. */
export async function setBackupScheduleEnabled(name: string, enabled: boolean): Promise<void> {
  const client = adminClient();
  const params = { params: { path: { name } } };
  const { data, error, response } = await (
    enabled
      ? client.POST("/api/v1/admin/backup-schedules/{name}/enable", params)
      : client.POST("/api/v1/admin/backup-schedules/{name}/disable", params)
  ).catch((cause: unknown) => {
    throw unreachable(cause);
  });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
}

/** 예약을 지운다(`DELETE /api/v1/admin/backup-schedules/{name}`). 그 예약이 만든 백업은 그대로 남는다. */
export async function deleteBackupSchedule(name: string): Promise<void> {
  const { error, response } = await adminClient()
    .DELETE("/api/v1/admin/backup-schedules/{name}", { params: { path: { name } } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (!response.ok) {
    throw failureOf(response.status, error);
  }
}

/** 일정의 다음 실행 셋을 미리 본다(`POST /api/v1/admin/backup-schedule-previews`). 아무것도 저장하지 않는다. */
export async function previewBackupSchedule(schedule: string): Promise<BackupSchedulePreview> {
  const { data, error, response } = await adminClient()
    .POST("/api/v1/admin/backup-schedule-previews", { body: { schedule } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** '지금 백업'의 결과. 이미 도는 백업이 있어 거절된 것은 던지지 않고 돌려준다. */
export type BackupRequest = { readonly kind: "started" } | { readonly kind: "in_progress" };

/** 백업을 시작한다(`POST /api/v1/admin/backups`). 202 는 작업을 대기열에 넣었다는 뜻이고 백업은 뒤에서 작업자가 만든다. */
export async function createBackup(): Promise<BackupRequest> {
  const { data, error, response } = await adminClient()
    .POST("/api/v1/admin/backups")
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data !== undefined) {
    return { kind: "started" };
  }
  const failure = failureOf(response.status, error);
  if (response.status === 409 && failure.problem?.code === "backup_in_progress") {
    return { kind: "in_progress" };
  }
  throw failure;
}

/**
 * 백업 하나를 삭제한다(`DELETE /api/v1/admin/backups/{name}`). 다 된 백업은 파일째, 실패 기록은 기록만 지운다. 이미 없으면 404
 * `backup_not_found`, 만드는 중이면 409 `backup_in_progress` 를 던진다.
 */
export async function deleteBackup(name: string): Promise<void> {
  const { error, response } = await adminClient()
    .DELETE("/api/v1/admin/backups/{name}", { params: { path: { name } } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (!response.ok) {
    throw failureOf(response.status, error);
  }
}
