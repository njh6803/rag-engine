"use client";

// 백업 삭제 확인 창(backup-upgrade 명세 "화면", 그려 둔 보드 bk-del-backup). 어느 백업인지 생성 시각, 생성 방법, 크기, 파일로 보이고
// "백업 삭제"를 누르면 지운다. 다 된 백업은 백업 볼륨의 파일을 지우고, 실패 기록은 목록의 그 줄만 지운다(파일이 없다).
//
// 서버가 지우지 못했으면 이 창 안에 까닭을 보인다. 그 백업이 이미 없으면(404 `backup_not_found`) "그 백업이 이미 없습니다. 목록을
// 새로 고쳐 보세요."이고, 그 사이 도는 중이 됐으면(409 `backup_in_progress`) "지금 만들고 있는 백업입니다. 끝난 뒤에 지울 수
// 있습니다."이다. 두 문구는 티켓 08이 `api/failure/messages.ts` 에 들인 것이고, 둘 다 창을 닫지 않고 창 안에 알리는 것은 이 티켓이
// 정했다(명세에 정해 둔 것이 없다). 목록을 다시 읽는 일은 쓰는 쪽(훅)이 응답
// 뒤에 하므로, 사람이 창을 닫으면 이미 바뀐 목록이 보인다. 요청이 가는 동안에는 창을 닫지 않는다.
import { Button } from "@rag-engine/ui";
import { useState } from "react";
import { describeFailure } from "../../api/failure";
import { FailureAlert } from "../molecules/FailureAlert";
import { Modal } from "../molecules/Modal";

/** 창이 보일 백업 한 줄. 값은 모두 화면이 쓰는 글자로 바꾼 것이다. */
export interface BackupToDelete {
  /** 지울 백업의 이름. 서버에 주는 값이다. */
  readonly name: string;
  /** 생성 시각(서버의 일정 시간대). */
  readonly when: string;
  /** 생성 방법(`daily 예약`, `지금 백업`, `명령`). */
  readonly trigger: string;
  /** 크기. 실패 기록이면 null 이다. */
  readonly size: string | null;
  /** 실패 기록이라 파일이 없다. */
  readonly failed: boolean;
}

interface DeleteBackupDialogProps {
  readonly backup: BackupToDelete;
  readonly onConfirm: () => Promise<void>;
  readonly onClose: () => void;
}

export function DeleteBackupDialog({ backup, onConfirm, onClose }: DeleteBackupDialogProps) {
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
      title="백업을 삭제합니다"
      onClose={() => {
        if (!pending) {
          onClose();
        }
      }}
    >
      {failureText === null ? null : (
        <FailureAlert
          title="백업을 삭제하지 못했습니다"
          message={failureText.message}
          requestId={failureText.requestId}
        />
      )}
      <dl className="m-0 flex flex-col gap-2 text-body">
        <div className="flex gap-4">
          <dt className="w-label-min shrink-0 text-text-muted">생성 시각</dt>
          <dd className="m-0 font-mono text-mono">{backup.when}</dd>
        </div>
        <div className="flex gap-4">
          <dt className="w-label-min shrink-0 text-text-muted">생성 방법</dt>
          <dd className="m-0">{backup.trigger}</dd>
        </div>
        <div className="flex gap-4">
          <dt className="w-label-min shrink-0 text-text-muted">크기</dt>
          <dd className="m-0 font-mono text-mono">{backup.size ?? "-"}</dd>
        </div>
        <div className="flex gap-4">
          <dt className="w-label-min shrink-0 text-text-muted">파일</dt>
          <dd className="m-0 min-w-0 font-mono text-mono wrap-anywhere">{backup.name}</dd>
        </div>
      </dl>
      <p className="text-body">
        {backup.failed
          ? "목록에서 이 실패 기록을 삭제합니다. 되돌릴 수 없습니다."
          : "백업 볼륨에서 이 파일을 삭제합니다. 되돌릴 수 없습니다. 서버 밖에 꺼내 둔 사본은 그대로입니다."}
      </p>
      <div className="flex flex-wrap items-center justify-end gap-2 border-t border-border pt-4">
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
          백업 삭제
        </Button>
      </div>
    </Modal>
  );
}
