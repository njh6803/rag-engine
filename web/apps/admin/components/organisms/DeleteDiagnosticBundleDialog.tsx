"use client";

// 진단 묶음 삭제 확인 창(diag-bundle 명세 "화면", 그려 둔 보드 sys-del). 어느 묶음인지 생성 시각, 생성 방법, 크기, 파일로 보이고
// "진단 묶음 삭제"를 누르면 묶음 볼륨의 파일을 지운다. 이미 없는 묶음(404)도 쓰는 쪽(훅)이 성공으로 다루므로 이 창은 닫힌다.
// 그 밖의 이유로 지우지 못했으면 창을 닫지 않고 창 안에 까닭을 보인다. 목록을 다시 읽는 일은 쓰는 쪽이 응답 뒤에 시작하고 끝나기를
// 기다리지는 않으므로, 창이 닫힌 뒤 곧 바뀐 목록이 보인다. 요청이 가는 동안에는 창을 닫지 않는다. 백업 삭제 창(`DeleteBackupDialog`)과 같은 짜임이다.
import { Button } from "@rag-engine/ui";
import { useState } from "react";
import { describeFailure } from "../../api/failure";
import { FailureAlert } from "../molecules/FailureAlert";
import { Modal } from "../molecules/Modal";

/** 창이 보일 묶음 한 줄. 값은 모두 화면이 쓰는 글자로 바꾼 것이다. */
export interface BundleToDelete {
  /** 지울 묶음의 파일 이름. 서버에 주는 값이다. */
  readonly name: string;
  /** 생성 시각(서버의 일정 시간대). */
  readonly when: string;
  /** 생성 방법(`화면`, `명령`). */
  readonly via: string;
  /** 크기. */
  readonly size: string;
}

interface DeleteDiagnosticBundleDialogProps {
  readonly bundle: BundleToDelete;
  readonly onConfirm: () => Promise<void>;
  readonly onClose: () => void;
}

export function DeleteDiagnosticBundleDialog({
  bundle,
  onConfirm,
  onClose,
}: DeleteDiagnosticBundleDialogProps) {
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
      title="진단 묶음을 삭제합니다"
      onClose={() => {
        if (!pending) {
          onClose();
        }
      }}
    >
      {failureText === null ? null : (
        <FailureAlert
          title="진단 묶음을 삭제하지 못했습니다"
          message={failureText.message}
          requestId={failureText.requestId}
        />
      )}
      <dl className="m-0 flex flex-col gap-2 text-body">
        <div className="flex gap-4">
          <dt className="w-label-min shrink-0 text-text-muted">생성 시각</dt>
          <dd className="m-0 font-mono text-mono">{bundle.when}</dd>
        </div>
        <div className="flex gap-4">
          <dt className="w-label-min shrink-0 text-text-muted">생성 방법</dt>
          <dd className="m-0">{bundle.via}</dd>
        </div>
        <div className="flex gap-4">
          <dt className="w-label-min shrink-0 text-text-muted">크기</dt>
          <dd className="m-0 font-mono text-mono">{bundle.size}</dd>
        </div>
        <div className="flex gap-4">
          <dt className="w-label-min shrink-0 text-text-muted">파일</dt>
          <dd className="m-0 min-w-0 font-mono text-mono wrap-anywhere">{bundle.name}</dd>
        </div>
      </dl>
      <p className="text-body">
        묶음 볼륨에서 이 파일을 삭제합니다. 되돌릴 수 없습니다. 내려받은 사본은 그대로입니다.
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
          진단 묶음 삭제
        </Button>
      </div>
    </Modal>
  );
}
