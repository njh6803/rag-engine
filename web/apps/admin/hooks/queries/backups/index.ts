"use client";

// 백업 화면의 훅(backup-upgrade 명세 "화면", 티켓 13). 이 화면은 스스로 다시 읽지 않는다. 처음 한 번 읽고, 사람이 "새로 고침"을
// 누르거나 화면에서 한 일('지금 백업', 삭제)이 끝났을 때만 다시 읽는다(`usePolledRead` 의 `manual`). 컴포넌트는 요청 함수를
// 직접 부르지 않고 이 훅을 쓴다. 이 훅들은 로그인한 화면 안에서만 선다.
//
// 백업 목록은 20줄씩 읽는다. 첫 쪽은 읽기 훅이 맡고, "더 보기" 로 잇는 쪽들은 이 파일이 따로 쥔다. 첫 쪽을 다시 읽으면 이어
// 읽은 쪽들은 버린다. 새 백업이 맨 앞에 끼면 쪽의 경계가 밀려 이어 붙인 줄이 어긋나기 때문이다.

import { useState } from "react";
import {
  createBackup,
  createBackupSchedule,
  deleteBackup,
  deleteBackupSchedule,
  previewBackupSchedule,
  readBackups,
  readBackupSchedules,
  readBackupStatus,
  setBackupScheduleEnabled,
  updateBackupSchedule,
  type BackupList,
  type BackupRequest,
  type BackupRow,
  type BackupScheduleChange,
  type BackupSchedulePreview,
  type BackupSchedules,
  type BackupStatus,
  type NewBackupSchedule,
} from "../../../api/backups";
import { type PolledRead, usePolledRead } from "../../usePolledRead";

export { PREVIEW_DELAY_MS, type SchedulePreviewState, useSchedulePreview } from "./preview";

export const backupKeys = {
  list: () => ["backups", "list"] as const,
  status: () => ["backups", "status"] as const,
  schedules: () => ["backups", "schedules"] as const,
  // 옆 탐색의 세모가 읽는 백업 상태. 화면 안의 알림이 읽는 것과 키를 가른다(같은 키를 두 훅으로 읽지 않는다).
  navigation: () => ["backups", "navigation"] as const,
};

/**
 * 옆 탐색의 경고 세모. 화면의 틀이 뜰 때 백업 상태를 한 번 읽어 경고가 하나라도 있는지 알린다. `enabled` 가 거짓이면(시스템
 * 관리자가 아니거나 계정을 아직 읽지 못했으면) 그 경로를 부르지 않는다. 읽지 못했거나 아직 읽는 중이면 세모는 없다.
 */
export function useBackupNavigationWarning(enabled: boolean): boolean {
  const status = usePolledRead(backupKeys.navigation(), readBackupStatus, {
    manual: true,
    enabled,
  });
  return enabled && status.data !== undefined && status.data.warnings.length > 0;
}

/** 백업 목록. 첫 쪽에 이어 "더 보기" 로 읽은 쪽들까지 합친 줄들이다. */
export interface BackupListRead {
  /** 첫 쪽의 읽기. 요약(개수, 크기, 남은 자리)과 시간대는 여기서 온다. */
  readonly first: PolledRead<BackupList>;
  /** 읽은 줄들. 최근 것부터다. 아직 읽지 못했으면 빈 목록이다. */
  readonly rows: readonly BackupRow[];
  /** 읽지 않은 줄이 더 있는가. */
  readonly hasMore: boolean;
  /** "더 보기" 로 다음 쪽을 읽는 중이다. */
  readonly loadingMore: boolean;
  /** 마지막 "더 보기" 의 실패. 성공하거나 첫 쪽을 다시 읽으면 null 이다. */
  readonly moreFailure: unknown;
  readonly loadMore: () => void;
}

interface Extra {
  /** 이 쪽들을 읽은 때 첫 쪽의 읽은 때. 첫 쪽을 다시 읽으면 이 값과 달라져 이어 읽은 쪽들은 버려진다. */
  readonly basis: Date | null;
  readonly rows: readonly BackupRow[];
  /** 마지막으로 이어 읽은 쪽이 비어 더 읽을 것이 없다. */
  readonly exhausted: boolean;
  readonly failure: unknown;
}

const NO_EXTRA: Extra = { basis: null, rows: [], exhausted: false, failure: null };

/** `rows` 의 마지막 파일 줄의 이름. 이름이 없는 대기 중인 줄은 건너뛴다. 없으면 null 이다. */
function lastName(rows: readonly BackupRow[]): string | null {
  for (const row of rows.toReversed()) {
    if (row.name !== null) {
      return row.name;
    }
  }
  return null;
}

export function useBackupList(): BackupListRead {
  const first = usePolledRead(backupKeys.list(), () => readBackups(null), { manual: true });
  const [extra, setExtra] = useState<Extra>(NO_EXTRA);
  const [loadingMore, setLoadingMore] = useState(false);

  // 첫 쪽을 다시 읽은 뒤에 끝난 이어 읽기는 어긋난 쪽이다. 그 결과는 옛 읽은 때를 달고 있어 여기서 걸러진다.
  const current = extra.basis !== null && extra.basis === first.readAt ? extra : NO_EXTRA;
  const rows = [...(first.data?.backups ?? []), ...current.rows];
  const hasMore =
    first.data !== undefined && rows.length < first.data.total_count && !current.exhausted;

  function loadMore(): void {
    const basis = first.readAt;
    const after = lastName(rows);
    if (basis === null || after === null || loadingMore) {
      return;
    }
    setLoadingMore(true);
    readBackups(after)
      .then(
        (page) => {
          setExtra({
            basis,
            rows: [...current.rows, ...page.backups],
            exhausted: page.backups.length === 0,
            failure: null,
          });
        },
        (error: unknown) => {
          setExtra({ ...current, basis, failure: error });
        },
      )
      .finally(() => {
        setLoadingMore(false);
      });
  }

  return { first, rows, hasMore, loadingMore, moreFailure: current.failure, loadMore };
}

/** 백업 상태(경고와 시간대). 화면 위의 알림이 쓴다. */
export function useBackupStatus(): PolledRead<BackupStatus> {
  return usePolledRead(backupKeys.status(), readBackupStatus, { manual: true });
}

/** 백업 예약 목록. 예약 표가 쓰고, 알림 문장은 줄 수를 쓴다(예약이 하나도 없는지, 모두 꺼졌는지). */
export function useBackupSchedules(): PolledRead<BackupSchedules> {
  return usePolledRead(backupKeys.schedules(), readBackupSchedules, { manual: true });
}

/**
 * 백업 화면의 쓰기. 응답이 오면(실패해도) 화면의 읽기를 다시 하고, 실패는 그대로 던진다. `previewSchedule` 은 아무것도
 * 바꾸지 않아 다시 읽지 않는다.
 */
export interface BackupActions {
  readonly create: () => Promise<BackupRequest>;
  readonly remove: (name: string) => Promise<void>;
  readonly createSchedule: (schedule: NewBackupSchedule) => Promise<void>;
  readonly updateSchedule: (name: string, change: BackupScheduleChange) => Promise<void>;
  readonly setScheduleEnabled: (name: string, enabled: boolean) => Promise<void>;
  readonly removeSchedule: (name: string) => Promise<void>;
  readonly previewSchedule: (expression: string) => Promise<BackupSchedulePreview>;
}

/** 쓰기를 만든다. `reload` 는 화면이 읽는 것을 모두 다시 읽는 함수다. */
export function backupActions(reload: () => void): BackupActions {
  async function thenReload<T>(request: () => Promise<T>): Promise<T> {
    try {
      return await request();
    } finally {
      reload();
    }
  }
  return {
    create: () => thenReload(createBackup),
    remove: (name) => thenReload(() => deleteBackup(name)),
    createSchedule: (schedule) => thenReload(() => createBackupSchedule(schedule)),
    updateSchedule: (name, change) => thenReload(() => updateBackupSchedule(name, change)),
    setScheduleEnabled: (name, enabled) =>
      thenReload(() => setBackupScheduleEnabled(name, enabled)),
    removeSchedule: (name) => thenReload(() => deleteBackupSchedule(name)),
    previewSchedule: previewBackupSchedule,
  };
}
