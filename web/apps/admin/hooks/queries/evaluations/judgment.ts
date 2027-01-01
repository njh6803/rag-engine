"use client";

// 판정을 걸 수 있는지 보는 읽기 훅(eval-screen 티켓 24). 지식베이스의 "LLM으로 내보내기 허용"과 설치의 판정기 설정이다. 결과
// 화면은 지식베이스 하나를, 시작 창과 일정 창은 목록을 읽는다. 설정을 다른 곳에서 바꿀 수 있어 30초마다 다시 읽는다.

import { readEvaluationOptions, type EvaluationOptions } from "../../../api/evaluations/runs";
import {
  type KnowledgeBaseDetail,
  type KnowledgeBaseList,
  readKnowledgeBase,
  readKnowledgeBaseList,
} from "../../../api/knowledgeBases";
import { type JudgeLock, judgeLockOf, lockAfterRead } from "../../../format/evaluationJudgments";
import { type PolledRead, usePolledRead } from "../../usePolledRead";

/** 시작 창과 일정 창이 판정 칸을 잠글지 보는 지식베이스 목록. 키에 창을 연 때를 넣어 앞 창의 값을 보이지 않는다. */
export function useExportSettings(opening: number): PolledRead<KnowledgeBaseList> {
  return usePolledRead(["evaluation-judge-knowledge-bases", opening], readKnowledgeBaseList);
}

/** 그 지식베이스의 판정 칸이 잠긴 까닭. 목록이나 판정기 설정을 아직 못 읽었으면 읽는 중이고, 읽기가 실패했으면 읽지 못함이다. */
export function judgeLockFrom(
  list: PolledRead<KnowledgeBaseList>,
  knowledgeBaseId: string | null,
  configured: boolean | null,
  /** 판정기 설정(`configured`)을 읽은 훅의 실패다. 없으면 null 이다. */
  optionsFailure: PolledRead<EvaluationOptions>["failure"],
): JudgeLock {
  const found = list.data?.knowledgeBases.find((base) => base.id === knowledgeBaseId);
  return lockAfterRead(
    judgeLockOf(found?.llm_export_allowed ?? null, configured),
    list.failure ?? optionsFailure,
  );
}

export interface JudgeSettings {
  readonly lock: JudgeLock;
  /** 둘을 다시 읽는다. */
  readonly refresh: () => void;
}

/** `knowledgeBaseId` 가 null 이면(끝나지 않은 평가) 읽지 않는다. */
export function useJudgeSettings(knowledgeBaseId: string | null): JudgeSettings {
  const base = usePolledRead<KnowledgeBaseDetail>(
    ["evaluation-judge-knowledge-base", knowledgeBaseId],
    () => readKnowledgeBase(knowledgeBaseId ?? ""),
    { enabled: knowledgeBaseId !== null },
  );
  const options = usePolledRead<EvaluationOptions>(
    ["evaluation-judge-options"],
    readEvaluationOptions,
    {
      enabled: knowledgeBaseId !== null,
    },
  );
  return {
    lock: lockAfterRead(
      judgeLockOf(base.data?.llm_export_allowed ?? null, options.data?.judge_configured ?? null),
      base.failure ?? options.failure,
    ),
    refresh: () => {
      base.refresh();
      options.refresh();
    },
  };
}
