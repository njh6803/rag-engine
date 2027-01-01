"use client";

// 백업 화면의 예약 칸(backup-upgrade 명세 "화면", "백업 예약", 그려 둔 보드 bk, bk-empty, bk-off, 티켓 14). 알림과 백업 목록 사이에
// 선다. 제목 "백업 예약"과 예약 개수, "예약 생성" 단추, 예약 표, 표 아래의 보관 정리 범위 안내 한 문단이다. 예약이 하나도 없으면
// 표 대신 빈 상태가 서고 "예약 생성"은 그 안에 하나만 선다. 스위치를 누르면 켜거나 끄고(응답 뒤 예약 목록을 다시 읽는다), 켜고
// 끄는 데 실패하면(예를 들어 다른 창에서 지운 예약) 표 위에 알린다. 생성, 수정, 삭제 창을 이 칸이 연다.
//
// 이 부품은 서버 요청을 모른다. 쓰기는 `actions` 로 받는다.
import { Button } from "@rag-engine/ui";
import { useId, useState } from "react";
import type { BackupScheduleItem, BackupSchedules } from "../../api/backups";
import { describeFailure } from "../../api/failure";
import type { BackupActions } from "../../hooks/queries/backups";
import { FailureAlert } from "../molecules/FailureAlert";
import { BackupScheduleDialog } from "./BackupScheduleDialog";
import { BackupScheduleTable } from "./BackupScheduleTable";
import { DeleteBackupScheduleDialog } from "./DeleteBackupScheduleDialog";

type Dialog =
  | { readonly kind: "create" }
  | { readonly kind: "edit"; readonly schedule: BackupScheduleItem }
  | { readonly kind: "delete"; readonly schedule: BackupScheduleItem };

interface BackupScheduleSectionProps {
  /** 읽은 예약 목록. 아직 읽지 못했으면 null 이고, 그동안 이 칸은 서지 않는다. */
  readonly schedules: BackupSchedules | null;
  /** 시각을 쓰는 서버의 일정 시간대 이름. */
  readonly timezone: string;
  readonly actions: BackupActions;
  /**
   * 열린 모양을 사진에 남기려는 견본이 args 로 준다. 사진 비교는 클릭하기 전의 그림이다. 화면(pages)은 쓰지 않는다.
   */
  readonly preview?: {
    /** 이 이름의 줄 끝 메뉴를 연 채 그린다. */
    readonly openMenuOf?: string;
  };
}

export function BackupScheduleSection({
  schedules,
  timezone,
  actions,
  preview,
}: BackupScheduleSectionProps) {
  const headingId = useId();
  const [dialog, setDialog] = useState<Dialog | null>(null);
  const [switching, setSwitching] = useState<ReadonlySet<string>>(new Set());
  const [switchFailure, setSwitchFailure] = useState<unknown>(null);

  if (schedules === null) {
    return null;
  }

  async function toggle(schedule: BackupScheduleItem, enabled: boolean): Promise<void> {
    if (switching.has(schedule.name)) {
      return;
    }
    setSwitching((current) => new Set([...current, schedule.name]));
    setSwitchFailure(null);
    try {
      await actions.setScheduleEnabled(schedule.name, enabled);
    } catch (cause) {
      setSwitchFailure(cause);
    } finally {
      setSwitching((current) => new Set([...current].filter((name) => name !== schedule.name)));
    }
  }

  const list = schedules.backup_schedules;
  const switchFailureText = switchFailure === null ? null : describeFailure(switchFailure);
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-baseline gap-2">
          <h2 id={headingId} className="text-body font-semibold">
            백업 예약
          </h2>
          <span className="text-small text-text-muted">{`${String(list.length)}개`}</span>
        </div>
        {list.length === 0 ? null : (
          <Button
            variant="secondary"
            onClick={() => {
              setDialog({ kind: "create" });
            }}
          >
            예약 생성
          </Button>
        )}
      </div>
      {switchFailureText === null ? null : (
        <FailureAlert
          title="예약을 켜거나 끄지 못했습니다"
          message={switchFailureText.message}
          requestId={switchFailureText.requestId}
        />
      )}
      {list.length === 0 ? (
        <div className="flex flex-col items-start gap-3 rounded-l border border-border bg-bg-raised p-6">
          <div className="flex flex-col gap-1">
            <p className="text-body font-semibold">백업 예약이 없습니다</p>
            <p className="text-body text-text-muted">
              예약을 생성하면 정한 때마다 백업하고 최근 것부터 보관 개수만큼 남깁니다.
            </p>
          </div>
          <Button
            onClick={() => {
              setDialog({ kind: "create" });
            }}
          >
            예약 생성
          </Button>
        </div>
      ) : (
        <>
          <BackupScheduleTable
            schedules={list}
            timezone={timezone}
            switching={switching}
            onToggle={(schedule, enabled) => {
              void toggle(schedule, enabled);
            }}
            onEdit={(schedule) => {
              setDialog({ kind: "edit", schedule });
            }}
            onDelete={(schedule) => {
              setDialog({ kind: "delete", schedule });
            }}
            {...(preview?.openMenuOf === undefined ? {} : { openMenuOf: preview.openMenuOf })}
          />
          <p className="text-small text-text-muted">
            예약은 자기가 생성한 백업만 보관 개수만큼 남기고 오래된 것부터 삭제합니다. 지금 백업과
            명령으로 생성한 백업은 손으로 삭제할 때까지 남습니다.
          </p>
        </>
      )}
      {dialog === null || dialog.kind === "delete" ? null : (
        <BackupScheduleDialog
          schedule={dialog.kind === "edit" ? dialog.schedule : null}
          actions={actions}
          onClose={() => {
            setDialog(null);
          }}
        />
      )}
      {dialog?.kind === "delete" ? (
        <DeleteBackupScheduleDialog
          schedule={{ name: dialog.schedule.name, backupCount: dialog.schedule.backup_count }}
          onConfirm={() => actions.removeSchedule(dialog.schedule.name)}
          onClose={() => {
            setDialog(null);
          }}
        />
      ) : null}
    </section>
  );
}
