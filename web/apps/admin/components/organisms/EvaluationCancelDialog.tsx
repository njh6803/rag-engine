// 대기 중이거나 도는 평가의 취소 확인 창(eval-screen 명세 "화면"의 "평가 시작과 진행"). 평가 실행의 화면, 짝 화면, 평가 세트와
// 지식베이스의 삭제 창이 함께 쓴다. 서버 요청은 모르고 처리기로 받는다.

import { Button } from "@rag-engine/ui";
import { describeFailure, type RequestFailure } from "../../api/failure";
import { count } from "../../format/time";
import { Dialog } from "../molecules/Dialog";
import { FailureAlert } from "../molecules/FailureAlert";

interface EvaluationCancelDialogProps {
  readonly measured: number;
  readonly total: number;
  readonly pending: boolean;
  readonly failure: RequestFailure | null;
  readonly onConfirm: () => void;
  readonly onClose: () => void;
}

export function EvaluationCancelDialog({
  measured,
  total,
  pending,
  failure,
  onConfirm,
  onClose,
}: EvaluationCancelDialogProps) {
  const rejected = failure === null ? null : describeFailure(failure);
  return (
    <Dialog
      title="평가 취소"
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            닫기
          </Button>
          <Button variant="danger" loading={pending} onClick={onConfirm}>
            평가 취소
          </Button>
        </>
      }
    >
      {rejected === null ? null : (
        <FailureAlert
          title="평가를 취소하지 못했습니다"
          message={rejected.message}
          requestId={rejected.requestId}
        />
      )}
      <p className="text-body">
        {`평가를 취소합니다. ${count(total)}건 중 ${count(measured)}건까지 쟀고, 일부만 잰 값으로는 지표를 내지 않습니다.`}
      </p>
    </Dialog>
  );
}
