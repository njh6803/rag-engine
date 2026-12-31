"use client";

// 평가 일정을 만들고, 고치고, 삭제하는 흐름(eval-screen 티켓 20). 짝 화면이 쓴다. 창을 연 때의 일정을 들고 있어, 그사이 다시
// 읽은 일정이 창의 생성과 수정을 바꾸지 않는다. 기준 실행과 리랭커의 값은 지금 읽은 것을 쓴다. 수정은 연 때의 값에서 고친
// 칸만 보내, 그사이 다른 운영자가 고친 다른 칸을 되돌리지 않는다. 끝나거나 거절되면 `onChanged` 로 짝과 "확인 필요"를 다시
// 읽게 한다.

import { useState } from "react";
import type { EvaluationOptions, RunRow } from "../../api/evaluations/runs";
import {
  createEvaluationSchedule,
  deleteEvaluationSchedule,
  type EvaluationSchedule,
  previewEvaluationSchedule,
  updateEvaluationSchedule,
} from "../../api/evaluations/schedules";
import { draftOf, expressionOf } from "../../format/schedule";
import { useEvaluationAction } from "../../hooks/queries/evaluations";
import { judgeLockFrom, useExportSettings } from "../../hooks/queries/evaluations/judgment";
import { useOpening } from "../../hooks/useOpening";
import type { PolledRead } from "../../hooks/usePolledRead";
import {
  EvaluationScheduleDialog,
  type ScheduleValues,
} from "../organisms/EvaluationScheduleDialog";
import { EvaluationScheduleDeleteDialog } from "../organisms/EvaluationScheduleDeleteDialog";

interface EvaluationScheduleActionsProps {
  readonly setId: string;
  readonly setName: string;
  readonly queryCount: number;
  readonly knowledgeBaseId: string;
  readonly knowledgeBaseName: string;
  /** 창을 연 때의 일정. 만드는 창이면 null 이다. */
  readonly schedule: EvaluationSchedule | null;
  readonly baseline: RunRow | null;
  readonly rerankerInstalled: boolean | null;
  readonly rerankerEnabled: boolean;
  /** 설치에 판정기가 설정됐는가. 읽기 전이면 null 이다. */
  readonly judgeConfigured: boolean | null;
  /** 판정기 설정을 읽지 못하고 있으면 그 실패다. */
  readonly optionsFailure: PolledRead<EvaluationOptions>["failure"];
  readonly onChanged: () => void;
  readonly onClose: () => void;
}

export function EvaluationScheduleActions({
  setId,
  setName,
  queryCount,
  knowledgeBaseId,
  knowledgeBaseName,
  schedule,
  baseline,
  rerankerInstalled,
  rerankerEnabled,
  judgeConfigured,
  optionsFailure,
  onChanged,
  onClose,
}: EvaluationScheduleActionsProps) {
  const [deleting, setDeleting] = useState(false);
  const action = useEvaluationAction();
  const exports = useExportSettings(useOpening());
  const judgeLock = judgeLockFrom(exports, knowledgeBaseId, judgeConfigured, optionsFailure);

  const save = async (values: ScheduleValues): Promise<void> => {
    try {
      if (schedule === null) {
        await createEvaluationSchedule({
          evaluation_set_id: setId,
          knowledge_base_id: knowledgeBaseId,
          schedule: values.schedule,
          rerank: values.rerank,
          drop_threshold: values.dropThreshold,
          ...(values.judge ? { judge: true } : {}),
        });
      } else {
        // 서버는 표현식을 적은 그대로 저장한다. 창이 보내는 값(`expressionOf`)은 틀로 읽히는 표현식이면 틀의 꼴이고, 아니면 앞뒤
        // 빈칸만 뗀 글이다. 그래서 창을 연 때의 그 값과 견줘야 고쳤는지 안다.
        const opened = expressionOf(draftOf(schedule.schedule));
        await updateEvaluationSchedule(schedule.id, {
          ...(values.schedule === opened ? {} : { schedule: values.schedule }),
          ...(values.rerank === schedule.rerank ? {} : { rerank: values.rerank }),
          ...(values.dropThreshold === schedule.drop_threshold
            ? {}
            : { drop_threshold: values.dropThreshold }),
          ...(values.judge === schedule.judge ? {} : { judge: values.judge }),
          ...(values.enabled === null ? {} : { enabled: values.enabled }),
        });
      }
    } finally {
      // 거절돼도 다시 읽는다. 그사이 다른 운영자가 일정을 만들었거나 삭제했을 수 있다.
      onChanged();
    }
  };

  // 삭제 확인 창은 수정 창 위에 띄운다. 수정 창을 치우면 저장하지 않은 입력이 사라진다.
  return (
    <>
      <EvaluationScheduleDialog
        setName={setName}
        queryCount={queryCount}
        knowledgeBaseId={knowledgeBaseId}
        knowledgeBaseName={knowledgeBaseName}
        judgeLock={judgeLock}
        schedule={schedule}
        baseline={baseline}
        rerankerInstalled={rerankerInstalled}
        rerankerEnabled={rerankerEnabled}
        preview={previewEvaluationSchedule}
        onSave={save}
        onDelete={() => {
          setDeleting(true);
        }}
        onClose={onClose}
      />
      {schedule !== null && deleting ? (
        <EvaluationScheduleDeleteDialog
          setName={setName}
          knowledgeBaseName={knowledgeBaseName}
          expression={schedule.schedule}
          pending={action.pending}
          failure={action.failure}
          onConfirm={() => {
            if (action.pending) {
              return;
            }
            void action
              .run(() => deleteEvaluationSchedule(schedule.id))
              .then((result) => {
                onChanged();
                if ("value" in result) {
                  onClose();
                }
              });
          }}
          onClose={() => {
            action.reset();
            setDeleting(false);
          }}
        />
      ) : null}
    </>
  );
}
