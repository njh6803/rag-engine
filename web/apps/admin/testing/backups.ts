// 백업 화면 시험과 견본이 쓰는 서버 응답의 틀. 생성 타입으로 적어 계약이 바뀌면 컴파일에서 깨진다. 기본값은 그려 둔 보드(bk)의
// 값이다. 시험이 필요한 칸만 덮는다. 견본(Storybook)은 브라우저에서 도므로 이 파일은 `msw` 를 가져오지 않는다. 가짜 서버는
// `backupServer.ts` 에 있다.

import type { BackupList, BackupRow, BackupScheduleItem, BackupSchedules } from "../api/backups";

const GB = 1024 ** 3;
const MB = 1024 ** 2;

/** 백업 한 줄. 기본은 어제 새벽 2시에 `daily` 예약이 만든 다 된 백업이다. */
export function aBackup(overrides: Partial<BackupRow> = {}): BackupRow {
  return {
    name: "rag-engine-20261206T170000Z-daily.backup",
    status: "complete",
    started_at: "2026-12-06T17:00:00Z",
    trigger: "schedule",
    schedule_name: "daily",
    size_bytes: Math.round(2.14 * GB),
    failure: null,
    ...overrides,
  };
}

/** 지금 백업이 만든 줄. */
export function aManualBackup(overrides: Partial<BackupRow> = {}): BackupRow {
  return aBackup({
    name: "rag-engine-20261207T033000Z-now.backup",
    started_at: "2026-12-07T03:30:00Z",
    trigger: "now",
    schedule_name: null,
    size_bytes: Math.round(2.2 * GB),
    ...overrides,
  });
}

/** 만드는 중인 줄. 이름과 크기가 아직 없다. */
export function aRunningBackup(overrides: Partial<BackupRow> = {}): BackupRow {
  return aBackup({
    name: null,
    status: "running",
    started_at: "2026-12-07T04:00:00Z",
    trigger: "now",
    schedule_name: null,
    size_bytes: null,
    ...overrides,
  });
}

/** 실패 기록의 줄. 만들려던 백업의 이름은 있고 파일이 없어 크기가 비며, 실패 까닭이 든다. */
export function aFailedBackup(overrides: Partial<BackupRow> = {}): BackupRow {
  return aBackup({
    name: "rag-engine-20261205T170000Z-daily.backup",
    status: "failed",
    started_at: "2026-12-05T17:00:00Z",
    size_bytes: null,
    failure: { code: "no_space", required_bytes: Math.round(2.2 * GB), free_bytes: 1.1 * GB },
    ...overrides,
  });
}

/** 목록 응답. 합계는 줄에서 세지 않고 시험이 칸으로 정한다(다음 쪽이 있는 목록도 그려야 하기 때문이다). */
export function aBackupList(
  backups: readonly BackupRow[] = [aBackup()],
  overrides: Partial<BackupList> = {},
): BackupList {
  return {
    backups: [...backups],
    total: backups.length,
    total_bytes: backups.reduce((sum, row) => sum + (row.size_bytes ?? 0), 0),
    free_bytes: 112 * GB,
    timezone: "Asia/Seoul",
    ...overrides,
  };
}

/** 예약 한 줄. 기본은 켜진 `daily` 예약(매일 02:00, 보관 7개)이고 어제 새벽의 백업이 다 되어 있다. */
export function aBackupSchedule(overrides: Partial<BackupScheduleItem> = {}): BackupScheduleItem {
  return {
    name: "daily",
    schedule: "0 2 * * *",
    retention: 7,
    enabled: true,
    next_run_at: "2026-12-07T17:00:00Z",
    backup_count: 7,
    last_backup: { started_at: "2026-12-06T17:00:00Z", status: "complete" },
    ...overrides,
  };
}

/** 예약 목록 응답. */
export function aBackupScheduleList(
  schedules: readonly BackupScheduleItem[] = [aBackupSchedule()],
  timezone = "Asia/Seoul",
): BackupSchedules {
  return { backup_schedules: [...schedules], timezone };
}

/** 그려 둔 보드(bk)의 예약들. 매일, 매주(꺼짐), 직접 쓴 표현식(마지막 백업이 실패)이다. */
export function aMixedSchedules(): BackupScheduleItem[] {
  return [
    aBackupSchedule(),
    aBackupSchedule({
      name: "weekly",
      schedule: "0 3 * * 0",
      retention: 4,
      enabled: false,
      next_run_at: null,
      backup_count: 4,
      last_backup: { started_at: "2026-11-29T18:00:00Z", status: "complete" },
    }),
    aBackupSchedule({
      name: "hourly-check",
      schedule: "15 */6 * * 1-5",
      retention: 12,
      next_run_at: "2026-12-07T05:15:00Z",
      backup_count: 0,
      last_backup: { started_at: "2026-12-07T05:15:00Z", status: "failed" },
    }),
  ];
}

/** 그려 둔 보드(bk)의 목록. 지금 백업, 예약, 실패 기록이 섞여 있다. */
export function aMixedBackups(): BackupRow[] {
  return [
    aManualBackup({ size_bytes: Math.round(2.2 * GB) }),
    aBackup({ size_bytes: Math.round(2.14 * GB) }),
    aFailedBackup(),
    aBackup({
      name: "rag-engine-20261204T170000Z-daily.backup",
      started_at: "2026-12-04T17:00:00Z",
      size_bytes: 812 * MB,
    }),
  ];
}
