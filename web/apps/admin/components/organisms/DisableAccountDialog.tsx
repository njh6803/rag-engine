"use client";

// 비활성으로 바꾸기 확인 창(admin 명세 "계정 관리", 그려 둔 보드 fx-accounts-deactivate). 제목과 네 줄, 취소와 확인이다. 첫 줄의
// N분은 서버가 알려 준 로그인 유지 시간(`token_minutes`)이다. 되돌리는 쪽(활성으로 바꾸기)은 창 없이 바로 바꾼다. 요청이 가는
// 동안에는 창을 닫지 않는다. 서버가 바꾸지 못했으면 이 창 안에 까닭을 보인다.
import { Button } from "@rag-engine/ui";
import { useState } from "react";
import { describeFailure } from "../../api/failure";
import { withObjectParticle } from "../../format/korean";
import { FailureAlert } from "../molecules/FailureAlert";
import { Modal } from "../molecules/Modal";

interface DisableAccountDialogProps {
  readonly name: string;
  /** 로그인이 길어야 몇 분 안에 끊기는지. */
  readonly tokenMinutes: number;
  readonly onConfirm: () => Promise<void>;
  readonly onClose: () => void;
}

export function DisableAccountDialog({
  name,
  tokenMinutes,
  onConfirm,
  onClose,
}: DisableAccountDialogProps) {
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
      title={`${withObjectParticle(name)} 비활성으로 바꿉니다`}
      onClose={() => {
        if (!pending) {
          onClose();
        }
      }}
    >
      {failureText === null ? null : (
        <FailureAlert
          title="계정을 바꾸지 못했습니다"
          message={failureText.message}
          requestId={failureText.requestId}
        />
      )}
      <ul className="m-0 flex list-disc flex-col gap-2 pl-6 text-body">
        <li>이 계정의 로그인은 길어야 {tokenMinutes}분 안에 모두 끊깁니다.</li>
        <li>이 이름으로 새 계정을 만들 수 없습니다.</li>
        <li>로그인 기록에 남은 이름은 그대로입니다.</li>
        <li>언제든 활성으로 되돌릴 수 있습니다.</li>
      </ul>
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
          비활성으로 바꾸기
        </Button>
      </div>
    </Modal>
  );
}
