"use client";

// 평가 실행의 삭제 흐름(eval-screen 티켓 16). 확인 창을 세우고 보낸다. 짝 화면과 결과 화면이 함께 쓴다. 창은 열 때마다 새로
// 세우므로 앞 삭제의 실패가 남지 않는다.

import { deleteEvaluationRun, type RunRow } from "../../api/evaluations/runs";
import { finalStage } from "../../format/evaluationResults";
import { runTime } from "../../format/evaluationPairs";
import { useEvaluationAction } from "../../hooks/queries/evaluations";
import { EvaluationRunDeleteDialog } from "../organisms/EvaluationRunDeleteDialog";

interface EvaluationRunRemoveProps {
  readonly run: RunRow;
  /** 삭제한 뒤에 부른다. */
  readonly onDeleted: () => void;
  /** 삭제하지 못한 뒤에 부른다. 응답을 받지 못했어도 서버가 삭제했을 수 있어 다시 읽게 한다. */
  readonly onFailed: () => void;
  readonly onClose: () => void;
}

export function EvaluationRunRemove({
  run,
  onDeleted,
  onFailed,
  onClose,
}: EvaluationRunRemoveProps) {
  const action = useEvaluationAction();
  const metrics = run.metrics?.stages[finalStage(run.rerank)];
  const confirm = (): void => {
    if (action.pending) {
      return;
    }
    void action
      .run(() => deleteEvaluationRun(run.id))
      .then((result) => {
        if ("value" in result) {
          onDeleted();
          return;
        }
        onFailed();
      });
  };
  return (
    <EvaluationRunDeleteDialog
      run={{
        startedAt: runTime(run),
        hitAt5: metrics?.hit_at_5 ?? null,
        mrr: metrics?.mrr ?? null,
        isBaseline: run.is_baseline,
      }}
      pending={action.pending}
      failure={action.failure}
      onConfirm={confirm}
      onClose={onClose}
    />
  );
}
