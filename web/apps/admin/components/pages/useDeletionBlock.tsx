"use client";

// 평가 세트와 지식베이스와 평가 실행의 삭제 창이 함께 쓰는, 지워지는 것의 읽기와 삭제를 막는 평가나 판정의 취소(eval-screen 티켓 13,
// 24). "평가 취소"나 "판정 취소"를 누르면 삭제 창 자리에 취소 확인 창을 세우고, 취소하면 지워지는 것을 다시 읽어 삭제 창으로
// 돌아온다.

import { type ReactNode, useState } from "react";
import {
  cancelEvaluation,
  cancelEvaluationJudgment,
  type EvaluationBlocker,
} from "../../api/evaluations/runs";
import { blockedSentences } from "../../format/evaluationRuns";
import { useEvaluationAction } from "../../hooks/queries/evaluations";
import { useDeletionRead } from "../../hooks/queries/evaluations/deletion";
import type { PolledRead } from "../../hooks/usePolledRead";
import type { BlockedNotice } from "../molecules/BlockedAlert";
import { EvaluationCancelDialog } from "../organisms/EvaluationCancelDialog";

interface DeletionBlock<T> {
  /** 지워지는 것의 읽기. */
  readonly facts: PolledRead<T>;
  /** 삭제를 막는 평가나 판정의 알림. 없으면 null 이다. */
  readonly blocked: BlockedNotice | null;
  /** 취소 확인 창. 있으면 삭제 창 대신 그린다. */
  readonly confirm: ReactNode;
}

export function useDeletionBlock<
  T extends { readonly evaluation_blockers: readonly EvaluationBlocker[] },
>(
  owner: "set" | "knowledge-base" | "run",
  id: string,
  read: () => Promise<T>,
  /** 취소를 보낸 뒤에 부른다. 앞서 거절된 삭제의 알림을 걷는다. */
  onCancelled: () => void,
): DeletionBlock<T> {
  const facts = useDeletionRead(`${owner}:${id}`, read);
  const [target, setTarget] = useState<EvaluationBlocker | null>(null);
  const action = useEvaluationAction();
  const cancel = (run: EvaluationBlocker): void => {
    if (action.pending) {
      return;
    }
    const send = run.kind === "judgment" ? cancelEvaluationJudgment : cancelEvaluation;
    void action
      .run(() => send(run.run_id))
      .then((result) => {
        // 그사이 끝난 평가나 판정이면 취소가 거절된다. 어느 쪽이든 지금의 상태를 다시 읽는다.
        onCancelled();
        facts.refresh();
        const code = "value" in result ? null : result.problem?.code;
        if (code === null || code === "evaluation_not_running" || code === "judgment_not_running") {
          setTarget(null);
        }
      });
  };
  const found = blockedSentences(facts.data?.evaluation_blockers ?? [], owner);
  return {
    facts,
    blocked:
      found === null
        ? null
        : {
            title: found.title,
            body: found.body,
            action: found.target.kind === "judgment" ? "판정 취소" : "평가 취소",
            onCancel: () => {
              // 앞서 연 확인 창의 실패가 새 창에 남지 않게 걷는다.
              action.reset();
              setTarget(found.target);
            },
          },
    confirm:
      target === null ? null : (
        <EvaluationCancelDialog
          kind={target.kind}
          measured={target.progress.measured}
          total={target.progress.total}
          pending={action.pending}
          failure={action.failure}
          onConfirm={() => {
            cancel(target);
          }}
          onClose={() => {
            setTarget(null);
          }}
        />
      ),
  };
}
