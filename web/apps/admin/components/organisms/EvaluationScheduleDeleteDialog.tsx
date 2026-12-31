// 평가 일정의 삭제 확인 창(eval-screen 명세 "일정과 알림", 그려 둔 보드 sched-delete, 티켓 20). 일정을 삭제해도 지난 평가
// 실행과 기준 실행은 남는다. 서버 요청은 모르고 처리기로 받는다.

import { Button } from "@rag-engine/ui";
import { describeFailure, type RequestFailure } from "../../api/failure";
import { scheduleTime } from "../../format/evaluationSchedules";
import { Dialog } from "../molecules/Dialog";
import { FailureAlert } from "../molecules/FailureAlert";

interface EvaluationScheduleDeleteDialogProps {
  readonly setName: string;
  readonly knowledgeBaseName: string;
  /** 일정의 cron 표현식. */
  readonly expression: string;
  readonly pending: boolean;
  readonly failure: RequestFailure | null;
  readonly onConfirm: () => void;
  readonly onClose: () => void;
}

export function EvaluationScheduleDeleteDialog({
  setName,
  knowledgeBaseName,
  expression,
  pending,
  failure,
  onConfirm,
  onClose,
}: EvaluationScheduleDeleteDialogProps) {
  const rejected = failure === null ? null : describeFailure(failure);
  const { text, raw } = scheduleTime(expression);
  return (
    <Dialog
      title={`${setName}, ${knowledgeBaseName} 일정을 삭제합니다`}
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            취소
          </Button>
          <Button variant="danger" loading={pending} onClick={onConfirm}>
            일정 삭제
          </Button>
        </>
      }
    >
      {rejected === null ? null : (
        <FailureAlert
          title="일정을 삭제하지 못했습니다"
          message={rejected.message}
          requestId={rejected.requestId}
        />
      )}
      <p className="text-body">
        <span className={raw ? "font-mono text-mono" : undefined}>{text}</span>의 평가를 더는
        시작하지 않습니다. 지난 평가 실행과 기준 실행은 그대로 남습니다.
      </p>
    </Dialog>
  );
}
