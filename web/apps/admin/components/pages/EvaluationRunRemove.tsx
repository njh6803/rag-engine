// 평가 실행의 삭제 흐름(eval-screen 티켓 16, 24). 확인 창을 세우고 보낸다. 짝 화면과 결과 화면이 함께 쓴다. 창은 열 때마다
// 새로 세우므로 앞 삭제의 실패가 남지 않는다. 도는 판정이 있으면 서버가 삭제를 거절하므로, 창을 열 때 실행을 읽어 "판정 취소"를
// 먼저 하게 한다(세트와 지식베이스의 창이 쓰는 `useDeletionBlock`). 실행 목록의 줄에는 판정의 상태가 없다.

import {
  deleteEvaluationRun,
  type EvaluationBlocker,
  readEvaluationRun,
  type RunRow,
} from "../../api/evaluations/runs";
import { isActiveJudgment } from "../../format/evaluationJudgments";
import { finalStage } from "../../format/evaluationResults";
import { runTime } from "../../format/evaluationPairs";
import { useEvaluationAction } from "../../hooks/queries/evaluations";
import { EvaluationRunDeleteDialog } from "../organisms/EvaluationRunDeleteDialog";
import { useDeletionBlock } from "./useDeletionBlock";

/** 그 실행의 삭제를 막는 것. 대기 중이거나 도는 평가에는 삭제 메뉴가 없어 판정만 본다. */
async function readBlockers(
  runId: string,
): Promise<{ readonly evaluation_blockers: readonly EvaluationBlocker[] }> {
  const found = await readEvaluationRun(runId);
  if (!isActiveJudgment(found.judgment.status)) {
    return { evaluation_blockers: [] };
  }
  const blocker: EvaluationBlocker = {
    run_id: found.id,
    kind: "judgment",
    evaluation_set_name: found.evaluation_set_name,
    status: found.status,
    started_at: found.started_at,
    progress: found.judgment.progress,
  };
  return { evaluation_blockers: [blocker] };
}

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
  const { facts, blocked, confirm } = useDeletionBlock(
    "run",
    run.id,
    () => readBlockers(run.id),
    action.reset,
  );
  const metrics = run.metrics?.stages[finalStage(run.rerank)];
  const remove = (): void => {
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
        facts.refresh();
      });
  };
  if (confirm !== null) {
    return confirm;
  }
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
      blocked={blocked}
      staleRead={
        blocked === null || facts.failure === null
          ? null
          : { since: facts.failure.since, readAt: facts.readAt, error: facts.failure.error }
      }
      onConfirm={remove}
      onClose={onClose}
    />
  );
}
