"use client";

// 백업 화면의 본문(backup-upgrade 명세 "화면", 그려 둔 보드 bk, bk-failed, bk-running, bk-empty, bk-off, bk-restore). 위에서부터 화면
// 머리(설명, "새로 고침", "지금 백업"), 알림, 백업 예약(표와 생성·수정·삭제 창, 티켓 14), 백업 목록, 복원 칸이다.
//
// 이 화면은 스스로 다시 읽지 않는다. "새로 고침"을 누르거나 화면에서 한 일('지금 백업', 백업 삭제, 예약의 켜기·끄기·생성·수정·삭제)이 끝났을 때만 다시 읽는다(읽기는
// 화면(pages)과 훅의 일이다). 도는 백업이 있으면 "지금 백업"이 꺼지고 "백업하는 중입니다. 끝나면 새로 고치세요."가 선다.
//
// 이 부품은 서버 요청을 모른다. 쓰기는 `actions` 로 받고, 읽은 값(목록, 알림에 쓸 경고, 예약의 수)은 props 로 받는다. 아직 읽은
// 값이 없으면 읽는 중 표시만 그린다.
import { Alert, Button, Progress } from "@rag-engine/ui";
import { type ReactNode, useId, useState } from "react";
import type { BackupList, BackupRow, BackupSchedules, BackupStatus } from "../../api/backups";
import { describeFailure } from "../../api/failure";
import {
  backupAlerts,
  backupSize,
  backupSummary,
  backupTrigger,
  backupWhen,
  latestCompleteName,
} from "../../format/backups";
import type { BackupActions } from "../../hooks/queries/backups";
import { FailureAlert } from "../molecules/FailureAlert";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { BackupScheduleSection } from "./BackupScheduleSection";
import { BackupTable } from "./BackupTable";
import { type BackupToDelete, DeleteBackupDialog } from "./DeleteBackupDialog";
import { RestoreGuide } from "./RestoreGuide";

/** 머리의 설명. 시각의 시간대 이름은 목록을 읽은 뒤에 끝에 붙는다. */
const DESCRIPTION =
  "데이터베이스(색인, 문서 정보, 원천 설정, 운영자 계정)와 올린 원본 문서를 파일 하나로 묶어 서버의 백업 볼륨에 둡니다. 복원은 서버에서 명령으로 합니다.";

interface BackupsViewProps {
  /** 목록의 첫 쪽을 읽은 응답(개수, 크기, 남은 자리, 시간대). 아직 읽지 못했으면 null 이다. */
  readonly list: BackupList | null;
  /** 읽은 줄들(첫 쪽과 "더 보기" 로 이은 쪽들). 최근 것부터다. */
  readonly rows: readonly BackupRow[];
  /** 첫 읽기가 가는 중이다. */
  readonly reading: boolean;
  /** 읽지 않은 줄이 더 있다. */
  readonly hasMore: boolean;
  /** "더 보기" 로 다음 쪽을 읽는 중이다. */
  readonly loadingMore: boolean;
  /** 마지막 "더 보기" 의 실패. 없으면 null 이다. */
  readonly moreFailure: unknown;
  /** 알림이 쓰는 백업 경고와 시간대. 아직 읽지 못했으면 null 이다. */
  readonly status: BackupStatus | null;
  /**
   * 읽은 예약 목록. 예약 표가 쓰고, 켜진 예약이 없다는 알림은 그 줄 수로 "예약이 없음"과 "모두 꺼짐"을 가른다. 아직 읽지 못했으면
   * null 이고, 그동안 예약 칸은 서지 않는다.
   */
  readonly schedules: BackupSchedules | null;
  /** 머리 아래에 서는 알림 자리(읽지 못한 알림). */
  readonly notice?: ReactNode;
  readonly actions: BackupActions;
  readonly onRefresh: () => void;
  readonly onLoadMore: () => void;
  /**
   * 열린 모양을 사진에 남기려는 견본이 args 로 준다. 사진 비교는 클릭하기 전의 그림이다. 화면(pages)은 쓰지 않는다.
   */
  readonly preview?: {
    /** 복원 칸을 편 채 그린다. */
    readonly restoreOpen?: boolean;
    /** 이 이름의 백업 줄 끝 메뉴를 연 채 그린다. */
    readonly openMenuOf?: string;
    /** 이 이름의 예약 줄 끝 메뉴를 연 채 그린다. */
    readonly scheduleMenuOf?: string;
  };
}

/** 삭제 창이 보일 값. 줄의 값을 화면이 쓰는 글자로 바꾼 것이다. 이름이 없는 줄은 삭제할 수 없다. */
function toDelete(row: BackupRow, timezone: string): BackupToDelete | null {
  if (row.name === null) {
    return null;
  }
  return {
    name: row.name,
    when: backupWhen(row.started_at, timezone),
    trigger: backupTrigger(row),
    size: row.size_bytes === null ? null : backupSize(row.size_bytes),
    failed: row.status === "failed",
  };
}

export function BackupsView({
  list,
  rows,
  reading,
  hasMore,
  loadingMore,
  moreFailure,
  status,
  schedules,
  notice,
  actions,
  onRefresh,
  onLoadMore,
  preview,
}: BackupsViewProps) {
  const listHeadingId = useId();
  const [starting, setStarting] = useState(false);
  const [startFailure, setStartFailure] = useState<unknown>(null);
  const [alreadyRunning, setAlreadyRunning] = useState(false);
  const [deleting, setDeleting] = useState<BackupToDelete | null>(null);

  const timezone = list?.timezone ?? status?.timezone ?? schedules?.timezone ?? "";
  const running = rows.some((row) => row.status === "running");

  async function start(): Promise<void> {
    if (starting) {
      return;
    }
    setStarting(true);
    setStartFailure(null);
    setAlreadyRunning(false);
    try {
      const result = await actions.create();
      setAlreadyRunning(result.kind === "in_progress");
    } catch (cause) {
      setStartFailure(cause);
    } finally {
      setStarting(false);
    }
  }

  const startFailureText = startFailure === null ? null : describeFailure(startFailure);
  const moreFailureText = moreFailure === null ? null : describeFailure(moreFailure);
  const alerts =
    status === null
      ? []
      : backupAlerts(status, schedules === null ? null : schedules.backup_schedules.length);
  return (
    <>
      <ScreenHeader
        title="백업"
        description={timezone === "" ? DESCRIPTION : `${DESCRIPTION} 시각은 ${timezone}입니다.`}
        action={
          <div className="flex flex-col items-start gap-2 wide:items-end">
            <div className="flex flex-wrap items-center gap-2">
              <Button variant="secondary" onClick={onRefresh}>
                새로 고침
              </Button>
              <Button
                disabled={running}
                loading={starting}
                onClick={() => {
                  void start();
                }}
              >
                지금 백업
              </Button>
            </div>
            {running ? (
              <p className="text-small text-text-muted">백업하는 중입니다. 끝나면 새로 고치세요.</p>
            ) : null}
          </div>
        }
      />
      {notice}
      {alerts.map((alert) => (
        <Alert key={alert.key} tone={alert.tone} title={alert.title}>
          {alert.body}
        </Alert>
      ))}
      {alreadyRunning ? (
        <Alert tone="warning" title="백업을 시작하지 않았습니다">
          이미 백업이 도는 중입니다. 끝난 뒤에 다시 누르세요.
        </Alert>
      ) : null}
      {startFailureText === null ? null : (
        <FailureAlert
          title="백업을 시작하지 못했습니다"
          message={startFailureText.message}
          requestId={startFailureText.requestId}
        />
      )}
      <BackupScheduleSection
        schedules={schedules}
        timezone={timezone}
        actions={actions}
        {...(preview?.scheduleMenuOf === undefined
          ? {}
          : { preview: { openMenuOf: preview.scheduleMenuOf } })}
      />
      <section aria-labelledby={listHeadingId} className="flex flex-col gap-3">
        <div className="flex flex-col gap-1">
          <div className="flex items-baseline gap-2">
            <h2 id={listHeadingId} className="text-body font-semibold">
              백업 목록
            </h2>
            {list === null ? null : (
              <span className="text-small text-text-muted">{`${String(list.total)}개`}</span>
            )}
          </div>
          {list === null || rows.length === 0 ? null : (
            <p className="text-small text-text-muted">{backupSummary(list)}</p>
          )}
        </div>
        {list === null ? (
          reading ? (
            <Progress value={null} label="백업 목록을 읽는 중" />
          ) : null
        ) : rows.length === 0 ? (
          <p className="text-body text-text-muted">아직 백업이 없습니다.</p>
        ) : (
          <>
            <BackupTable
              rows={rows}
              timezone={timezone}
              onDelete={(row) => {
                setDeleting(toDelete(row, timezone));
              }}
              {...(preview?.openMenuOf === undefined ? {} : { openMenuOf: preview.openMenuOf })}
            />
            {moreFailureText === null ? null : (
              <FailureAlert
                title="백업 목록을 더 읽지 못했습니다"
                message={moreFailureText.message}
                requestId={moreFailureText.requestId}
              />
            )}
            {hasMore ? (
              <div className="flex justify-center">
                <Button variant="secondary" loading={loadingMore} onClick={onLoadMore}>
                  더 보기
                </Button>
              </div>
            ) : null}
          </>
        )}
      </section>
      <RestoreGuide
        fileName={latestCompleteName(rows)}
        {...(preview?.restoreOpen === true ? { initiallyOpen: true } : {})}
      />
      {deleting === null ? null : (
        <DeleteBackupDialog
          backup={deleting}
          onConfirm={() => actions.remove(deleting.name)}
          onClose={() => {
            setDeleting(null);
          }}
        />
      )}
    </>
  );
}
