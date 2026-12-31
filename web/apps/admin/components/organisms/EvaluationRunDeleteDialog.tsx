// 평가 실행의 삭제 확인 창(eval-screen 명세 "화면", 그려 둔 보드 run-delete). 짝 화면과 결과 화면이 함께 쓴다. 기준 실행이면
// 기준이 없어진다는 것을 알리고, 도는 판정이 있으면 먼저 취소하게 한다(티켓 24). 서버 요청은 모르고 처리기로 받는다.

import { Button } from "@rag-engine/ui";
import { describeFailure, type RequestFailure } from "../../api/failure";
import { monthDayTime } from "../../format/time";
import { BlockedAlert, type BlockedNotice } from "../molecules/BlockedAlert";
import { Dialog } from "../molecules/Dialog";
import { FailureAlert } from "../molecules/FailureAlert";
import { ReadFailureAlert, type ReadFailureAlertProps } from "../molecules/ReadFailureAlert";

/** 창이 보이는 실행의 값. 값이 없으면 null 이다. */
export interface RunToDelete {
  readonly startedAt: string;
  readonly hitAt5: number | null;
  readonly mrr: number | null;
  readonly isBaseline: boolean;
}

interface EvaluationRunDeleteDialogProps {
  readonly run: RunToDelete;
  readonly pending: boolean;
  readonly failure: RequestFailure | null;
  /** 삭제를 막는 판정의 알림. 없으면 null 이다. */
  readonly blocked?: BlockedNotice | null;
  /** 막는 판정을 다시 읽지 못했으면 앞서 읽은 값이라고 알린다. */
  readonly staleRead?: ReadFailureAlertProps | null;
  readonly onConfirm: () => void;
  readonly onClose: () => void;
}

function Value({ term, value }: { readonly term: string; readonly value: string }) {
  return (
    <div className="flex gap-6">
      <dt className="shrink-0 text-text-muted wide:min-w-select-min">{term}</dt>
      <dd className="m-0 min-w-0 wrap-anywhere">
        <span className="font-mono text-mono">{value}</span>
      </dd>
    </div>
  );
}

function metricText(value: number | null): string {
  return value === null ? "없음" : value.toFixed(3);
}

export function EvaluationRunDeleteDialog({
  run,
  pending,
  failure,
  blocked = null,
  staleRead = null,
  onConfirm,
  onClose,
}: EvaluationRunDeleteDialogProps) {
  const rejected = failure === null ? null : describeFailure(failure);
  return (
    <Dialog
      title="평가 실행을 삭제합니다"
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            {blocked === null ? "취소" : "닫기"}
          </Button>
          <Button
            variant="danger"
            loading={pending}
            disabled={blocked !== null}
            onClick={onConfirm}
          >
            평가 실행 삭제
          </Button>
        </>
      }
    >
      {rejected === null ? null : (
        <FailureAlert
          title="평가 실행을 삭제하지 못했습니다"
          message={rejected.message}
          requestId={rejected.requestId}
        />
      )}
      {staleRead === null ? null : <ReadFailureAlert {...staleRead} />}
      {blocked === null ? null : <BlockedAlert {...blocked} />}
      <dl className="m-0 flex flex-col gap-2 rounded-m border border-border bg-bg px-4 py-3 text-body">
        <Value term="시작" value={monthDayTime(run.startedAt)} />
        <Value term="적중률@5" value={metricText(run.hitAt5)} />
        <Value term="MRR" value={metricText(run.mrr)} />
      </dl>
      <p className="text-body">
        {run.isBaseline
          ? "기준 실행입니다. 삭제하면 이 짝에 기준이 없어져, 새 기준을 정할 때까지 오르내림과 하락 알림이 보이지 않습니다. 되돌릴 수 없습니다."
          : "되돌릴 수 없습니다."}
      </p>
    </Dialog>
  );
}
