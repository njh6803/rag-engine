// 기준 실행을 바꾸기 전의 확인 창(eval-screen 명세 "화면"의 "결과"). 결과 화면, 검색 평가 첫 화면, 짝 화면이 함께 쓴다. 서버 요청은
// 모르고 처리기로 받는다.

import { Button } from "@rag-engine/ui";
import { describeFailure, type RequestFailure } from "../../api/failure";
import { baselineChangeSentence } from "../../format/evaluationResults";
import { Dialog } from "../molecules/Dialog";
import { FailureAlert } from "../molecules/FailureAlert";

interface EvaluationBaselineDialogProps {
  /** 지금의 기준 실행을 시작한 때. */
  readonly from: string;
  /** 새 기준 실행을 시작한 때. */
  readonly to: string;
  readonly pending: boolean;
  readonly failure: RequestFailure | null;
  readonly onConfirm: () => void;
  readonly onClose: () => void;
}

export function EvaluationBaselineDialog({
  from,
  to,
  pending,
  failure,
  onConfirm,
  onClose,
}: EvaluationBaselineDialogProps) {
  const rejected = failure === null ? null : describeFailure(failure);
  return (
    <Dialog
      title="기준 실행 바꾸기"
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            닫기
          </Button>
          <Button variant="primary" loading={pending} onClick={onConfirm}>
            기준 바꾸기
          </Button>
        </>
      }
    >
      {rejected === null ? null : (
        <FailureAlert
          title="기준 실행을 정하지 못했습니다"
          message={rejected.message}
          requestId={rejected.requestId}
        />
      )}
      <p className="text-body">{baselineChangeSentence(from, to)}</p>
    </Dialog>
  );
}
