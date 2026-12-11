"use client";

// 백업 예약 삭제 확인 창(backup-upgrade 명세 "화면", 그려 둔 보드 bk-del-sched, 티켓 14). 예약을 삭제해도 그 예약이 생성한 백업은
// 삭제하지 않고 남긴다. 그래서 창은 남는 백업의 수(`backup_count`)를 먼저 알리고, 남은 백업은 더는 저절로 삭제되지 않는다고
// 알린다. `backup_count` 는 다 된 백업만 세므로 0개여도 만드는 중이던 백업과 실패 기록이 남을 수 있어, 두 문장은 0개일 때도 보인다.
//
// 서버가 지우지 못했으면 이 창 안에 까닭을 보이고 창을 닫지 않는다. 그 예약이 이미 없으면(404 `backup_schedule_not_found`)
// "그 예약이 이미 없습니다. 목록을 새로 고쳐 보세요."이다. 목록을 다시 읽는 일은 쓰는 쪽(훅)이 응답 뒤에 하므로, 사람이 창을
// 닫으면 이미 바뀐 목록이 보인다. 요청이 가는 동안에는 창을 닫지 않는다.
import { Button } from "@rag-engine/ui";
import { useState } from "react";
import { describeFailure } from "../../api/failure";
import { FailureAlert } from "../molecules/FailureAlert";
import { Modal } from "../molecules/Modal";

/** 창이 보일 예약. 이름은 서버에 주는 값이다. */
export interface BackupScheduleToDelete {
  readonly name: string;
  /** 그 예약이 생성한 다 된 백업의 수. 삭제해도 남는다. */
  readonly backupCount: number;
}

interface DeleteBackupScheduleDialogProps {
  readonly schedule: BackupScheduleToDelete;
  readonly onConfirm: () => Promise<void>;
  readonly onClose: () => void;
}

export function DeleteBackupScheduleDialog({
  schedule,
  onConfirm,
  onClose,
}: DeleteBackupScheduleDialogProps) {
  const [failure, setFailure] = useState<unknown>(null);
  const [pending, setPending] = useState(false);

  async function confirm(): Promise<void> {
    if (pending) {
      return;
    }
    setPending(true);
    setFailure(null);
    try {
      await onConfirm();
    } catch (cause) {
      setFailure(cause);
      setPending(false);
      return;
    }
    onClose();
  }

  const failureText = failure === null ? null : describeFailure(failure);
  return (
    <Modal
      title={`${schedule.name} 예약을 삭제합니다`}
      onClose={() => {
        if (!pending) {
          onClose();
        }
      }}
    >
      {failureText === null ? null : (
        <FailureAlert
          title="예약을 삭제하지 못했습니다"
          message={failureText.message}
          requestId={failureText.requestId}
        />
      )}
      <div className="flex flex-col gap-2 text-body">
        <p>{`이 예약이 생성한 백업 ${String(schedule.backupCount)}개는 삭제하지 않고 남깁니다.`}</p>
        <p>남은 백업은 더는 저절로 삭제되지 않습니다. 필요 없으면 백업 목록에서 삭제하세요.</p>
        <p>되돌릴 수 없습니다. 같은 일정이 다시 필요하면 새로 생성하세요.</p>
      </div>
      <div className="flex flex-col-reverse gap-2 border-t border-border pt-4 wide:flex-row wide:items-center wide:justify-end">
        <Button variant="secondary" disabled={pending} onClick={onClose}>
          취소
        </Button>
        <Button
          variant="danger"
          loading={pending}
          onClick={() => {
            void confirm();
          }}
        >
          예약 삭제
        </Button>
      </div>
    </Modal>
  );
}
