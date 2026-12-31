"use client";

// 평가를 시작하는 흐름(eval-screen 티켓 13). 첫 화면, 평가 세트 화면, 짝 화면, 평가 실행의 "같은 조건으로 다시 시작"이 함께 쓴다. 창에
// 필요한 값(설치의 값, 세트의 목록, 고른 세트의 지식베이스, 고른 짝, 지식베이스의 내보내기 허용)을 읽고, 시작하면 그 실행의
// 화면으로 간다. 처음 고른 값은 `preset` 이 있으면 그것이고, 없으면 목록의 첫 것과 지식베이스의 리랭커 사용 설정이며 판정은
// 꺼짐이다. 걸 수 없는 지식베이스에서는 판정을 보내지 않는다.

import { useState } from "react";
import { startEvaluation } from "../../api/evaluations/runs";
import { goTo } from "../../api/session";
import { pairBusyText, roughDuration, startQueueText } from "../../format/evaluationRuns";
import { useEvaluationAction } from "../../hooks/queries/evaluations";
import { judgeLockFrom, useExportSettings } from "../../hooks/queries/evaluations/judgment";
import {
  useStartOptions,
  useStartPair,
  useStartSet,
  useStartSets,
} from "../../hooks/queries/evaluations/runs";
import { useOpening } from "../../hooks/useOpening";
import { EvaluationStartDialog } from "../organisms/EvaluationStartDialog";

/** 창을 처음 열 때 채울 값. */
export interface StartPreset {
  readonly setId: string;
  readonly knowledgeBaseId?: string;
  readonly rerank?: boolean;
  readonly judge?: boolean;
}

interface EvaluationStartProps {
  readonly preset?: StartPreset | undefined;
  readonly onClose: () => void;
}

export function EvaluationStart({ preset, onClose }: EvaluationStartProps) {
  const opening = useOpening();
  const options = useStartOptions(opening);
  const sets = useStartSets(opening);
  const [chosenSet, setChosenSet] = useState<string | null>(preset?.setId ?? null);
  // 고르지 않은 칸은 처음 읽힌 첫 줄로 굳힌다. 굳히지 않으면 창을 연 사이 새 세트가 생겨 목록이 다시 읽힐 때 고른 것이
  // 바뀐다. 굳힌 줄이 목록에서 사라지면 지금의 첫 줄을 고른다. 지식베이스도 같다.
  const rows = sets.data;
  const setId =
    rows === undefined
      ? chosenSet
      : ((rows.find((row) => row.id === chosenSet) ?? rows[0])?.id ?? null);
  if (setId !== chosenSet) {
    setChosenSet(setId);
  }
  const detail = useStartSet(opening, setId);
  const [chosenBase, setChosenBase] = useState<string | null>(preset?.knowledgeBaseId ?? null);
  // 사람이 정한 값이다. null 이면 고른 지식베이스의 설정을 따른다.
  const [chosenRerank, setChosenRerank] = useState<boolean | null>(preset?.rerank ?? null);
  const bases = detail.data?.knowledge_bases ?? null;
  const base = bases?.find((line) => line.id === chosenBase) ?? bases?.[0] ?? null;
  const [chosenJudge, setChosenJudge] = useState(preset?.judge ?? false);
  if (base !== null && base.id !== chosenBase) {
    setChosenBase(base.id);
    // 고른 지식베이스가 사라져 저절로 바뀐 때도 판정은 다시 고르게 한다.
    if (chosenBase !== null) {
      setChosenJudge(false);
    }
  }
  const installed = options.data?.reranker_installed ?? null;
  const rerank = installed === true && (chosenRerank ?? base?.reranker_enabled ?? false);
  const exports = useExportSettings(opening);
  const judgeLock = judgeLockFrom(
    exports,
    base?.id ?? null,
    options.data?.judge_configured ?? null,
    options.failure,
  );
  const judge = judgeLock === null && chosenJudge;
  const pair = useStartPair(opening, setId, base?.id ?? null);
  const action = useEvaluationAction();
  // 시작한 뒤 실행의 화면으로 옮겨 가는 동안이다. 그동안 다시 누르면 평가가 하나 더 생긴다.
  const [leaving, setLeaving] = useState(false);

  const lastSeconds = rerank
    ? pair.data?.last_duration_seconds_with_rerank
    : pair.data?.last_duration_seconds_without_rerank;
  const active =
    pair.data?.active_runs.find((run) => run.status === "running") ?? pair.data?.active_runs[0];
  const readFailure =
    (options.failure ?? sets.failure ?? detail.failure ?? pair.failure ?? exports.failure)?.error ??
    null;

  const submit = (): void => {
    // 시작은 되풀이하면 평가가 둘이 된다. 제출이 겹쳐 와도 하나만 보낸다.
    if (action.pending || leaving || setId === null || base === null || installed === null) {
      return;
    }
    void action
      .run(async () => {
        const run = await startEvaluation({
          evaluation_set_id: setId,
          knowledge_base_id: base.id,
          rerank,
          ...(judge ? { judge } : {}),
        });
        setLeaving(true);
        return run;
      })
      .then((result) => {
        if ("value" in result) {
          goTo(`/evaluations/runs/${result.value.id}`);
        }
      });
  };

  return (
    <EvaluationStartDialog
      sets={sets.data ?? null}
      setId={setId}
      onSet={setChosenSet}
      knowledgeBases={bases}
      documentCount={detail.data?.document_count ?? 0}
      knowledgeBaseId={base?.id ?? null}
      onKnowledgeBase={(id) => {
        setChosenBase(id);
        setChosenRerank(null);
        // 다른 지식베이스의 글이 말없이 밖으로 나가지 않게 판정은 다시 고르게 한다.
        setChosenJudge(false);
      }}
      rerankerInstalled={installed}
      rerank={rerank}
      onRerank={setChosenRerank}
      judgeLock={judgeLock}
      judge={judge}
      onJudge={setChosenJudge}
      queue={
        options.data === undefined
          ? null
          : startQueueText(options.data.running_evaluations, options.data.waiting_evaluations)
      }
      lastDuration={
        lastSeconds === null || lastSeconds === undefined
          ? null
          : `이 짝의 지난 평가는 ${roughDuration(lastSeconds)} 걸렸습니다.`
      }
      busy={active === undefined ? null : pairBusyText(active.progress)}
      readFailure={readFailure}
      failure={action.failure}
      pending={action.pending || leaving}
      onSubmit={submit}
      onClose={onClose}
    />
  );
}
