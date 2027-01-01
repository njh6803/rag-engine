"use client";

// 빠진 정답 후보 하나를 기대 근거에 추가하는 창의 요청(eval-screen 티켓 25). 창을 열 때마다 새로 세워 앞 요청의 실패가 남지 않는다.

import type { EvaluationCandidate, EvaluationRun } from "../../api/evaluations/runs";
import { addCandidateEvidence, type CandidateEvidenceBody } from "../../api/evaluations/runs";
import { useEvaluationAction } from "../../hooks/queries/evaluations";
import { EvaluationCandidateDialog } from "../organisms/EvaluationCandidateDialog";

interface EvaluationCandidateAddProps {
  readonly run: EvaluationRun;
  readonly candidate: EvaluationCandidate;
  /** 추가한 뒤에 부른다. 인자는 추가한 기록이 붙은 후보다. */
  readonly onAdded: (added: EvaluationCandidate) => void;
  /** 거절됐거나 닿지 못한 뒤에 부른다. */
  readonly onFailed: () => void;
  readonly onClose: () => void;
}

export function EvaluationCandidateAdd({
  run,
  candidate,
  onAdded,
  onFailed,
  onClose,
}: EvaluationCandidateAddProps) {
  const action = useEvaluationAction();
  const add = (body: CandidateEvidenceBody): void => {
    if (action.pending) {
      return;
    }
    void action
      .run(() => addCandidateEvidence(run.id, candidate.id, body))
      .then((result) => {
        if ("value" in result) {
          onAdded(result.value);
          return;
        }
        onFailed();
      });
  };
  return (
    <EvaluationCandidateDialog
      candidate={candidate}
      setId={run.evaluation_set_id}
      setName={run.evaluation_set_name ?? "이"}
      pending={action.pending}
      failure={action.failure}
      onConfirm={add}
      onClose={onClose}
    />
  );
}
