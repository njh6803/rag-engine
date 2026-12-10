"use client";

// 백업 화면(`/backups`, backup-upgrade 명세 "화면"). 시스템 관리자만 연다. 관리자가 주소로 열면 서버에 묻지 않고 "이 계정으로는
// 볼 수 없습니다" 안내만 보인다. 이 화면은 스스로 다시 읽지 않는다. 처음 한 번 읽고, "새로 고침"을 누르거나 화면에서 한
// 일('지금 백업', 삭제)이 끝났을 때만 목록, 백업 상태, 예약 목록을 함께 다시 읽는다. 읽기가 실패하면 마지막 값을 둔 채 알림을
// 보인다.

import {
  backupActions,
  useBackupList,
  useBackupSchedules,
  useBackupStatus,
} from "../../hooks/queries/backups";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { BackupsDenied } from "../organisms/BackupsDenied";
import { BackupsView } from "../organisms/BackupsView";
import { AdminScreen } from "./AdminScreen";

/** 시스템 관리자의 화면. 백업 경로는 이 단계만 부를 수 있어서 이 부품이 설 때만 읽는다. */
function ConnectedBackups() {
  const backups = useBackupList();
  const status = useBackupStatus();
  const schedules = useBackupSchedules();

  function reload(): void {
    backups.first.refresh();
    status.refresh();
    schedules.refresh();
  }

  // 읽기가 실패하면 그 가운데 가장 먼저 시작된 실패를 보인다. 마지막으로 읽은 값은 그대로 둔다.
  const failures = [backups.first, status, schedules].flatMap((read) =>
    read.failure === null ? [] : [{ failure: read.failure, readAt: read.readAt }],
  );
  const failed = failures.toSorted(
    (a, b) => a.failure.since.getTime() - b.failure.since.getTime(),
  )[0];

  return (
    <BackupsView
      list={backups.first.data ?? null}
      rows={backups.rows}
      reading={backups.first.failure === null}
      hasMore={backups.hasMore}
      loadingMore={backups.loadingMore}
      moreFailure={backups.moreFailure}
      status={status.data ?? null}
      scheduleCount={schedules.data === undefined ? null : schedules.data.schedules.length}
      notice={
        failed === undefined ? null : (
          <ReadFailureAlert
            since={failed.failure.since}
            readAt={failed.readAt}
            error={failed.failure.error}
          />
        )
      }
      actions={backupActions(reload)}
      onRefresh={reload}
      onLoadMore={backups.loadMore}
    />
  );
}

export function BackupsPage() {
  return (
    <AdminScreen current="backups">
      {(me) => (me.tier === "system_admin" ? <ConnectedBackups /> : <BackupsDenied />)}
    </AdminScreen>
  );
}
