// 대기 중이거나 도는 평가의 취소 확인 창(eval-screen 명세 "화면"의 "평가 시작과 진행"). 평가 실행의 화면, 짝 화면, 평가 세트와
// 지식베이스의 삭제 창이 함께 쓴다. 삭제 창(평가 실행의 것 포함)은 도는 판정의 취소에도 쓴다(티켓 24). 서버 요청은 모르고 처리기로 받는다.

import { Button } from "@rag-engine/ui";
import { describeFailure, type RequestFailure } from "../../api/failure";
import { count } from "../../format/time";
import { Dialog } from "../molecules/Dialog";
import { FailureAlert } from "../molecules/FailureAlert";

interface EvaluationCancelDialogProps {
  /** 취소할 것. 판정이면 `measured` 와 `total` 은 판정한 조각과 판정할 조각의 수다. */
  readonly kind?: "evaluation" | "judgment";
  readonly measured: number;
  readonly total: number;
  readonly pending: boolean;
  readonly failure: RequestFailure | null;
  readonly onConfirm: () => void;
  readonly onClose: () => void;
}

export function EvaluationCancelDialog({
  kind = "evaluation",
  measured,
  total,
  pending,
  failure,
  onConfirm,
  onClose,
}: EvaluationCancelDialogProps) {
  const rejected = failure === null ? null : describeFailure(failure);
  const judgment = kind === "judgment";
  const label = judgment ? "판정 취소" : "평가 취소";
  return (
    <Dialog
      title={label}
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            닫기
          </Button>
          <Button variant="danger" loading={pending} onClick={onConfirm}>
            {label}
          </Button>
        </>
      }
    >
      {rejected === null ? null : (
        <FailureAlert
          title={judgment ? "판정을 취소하지 못했습니다" : "평가를 취소하지 못했습니다"}
          message={rejected.message}
          requestId={rejected.requestId}
        />
      )}
      <p className="text-body">
        {judgment
          ? `판정을 취소합니다. ${count(total)}건 중 ${count(measured)}건을 판정했고, 받은 판정은 남습니다.`
          : `평가를 취소합니다. ${count(total)}건 중 ${count(measured)}건까지 쟀고, 일부만 잰 값으로는 지표를 내지 않습니다.`}
      </p>
    </Dialog>
  );
}
