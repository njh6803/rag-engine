"use client";

// 평가를 시작하고 지켜보는 화면의 읽기 훅(eval-screen 명세 "화면", 티켓 13). 대기 중이거나 도는 평가가 읽은 값에 있으면 5초마다,
// 아니면 30초마다 읽는다. 시작 창의 훅은 창을 연 화면의 읽기와 키가 겹치지 않게 따로 두고(`usePolledRead` 는 한 키를 두 곳에서
// 읽지 않는다), 키에 창을 연 때를 넣어 앞 창이 읽어 둔 값을 보이지 않는다.

import {
  readEvaluationSet,
  readEvaluationSets,
  type EvaluationSetDetail,
  type EvaluationSetRow,
} from "../../../api/evaluations";
import {
  type EvaluationOptions,
  type EvaluationPair,
  type EvaluationPairDetail,
  type EvaluationRun,
  readEvaluationOptions,
  readEvaluationPair,
  readEvaluationPairs,
  readEvaluationRun,
} from "../../../api/evaluations/runs";
import { isActiveJudgment } from "../../../format/evaluationJudgments";
import { isActiveRun } from "../../../format/evaluationRuns";
import { type PolledRead, usePolledRead } from "../../usePolledRead";

/**
 * 짝의 목록. `enabled` 가 거짓이면 읽지 않는다(평가 결과 탭이 아닐 때). `followActive` 는 도는 평가를 보이는 화면이 켠다.
 * 끄면 도는 평가가 있어도 30초마다 읽는다.
 */
export function useEvaluationPairs(
  enabled: boolean,
  { followActive = true }: { readonly followActive?: boolean } = {},
): PolledRead<readonly EvaluationPair[]> {
  return usePolledRead(["evaluation-pairs"], readEvaluationPairs, {
    enabled,
    busy: (pairs) => followActive && pairs.some((pair) => pair.active_run !== null),
  });
}

/** 평가 실행 하나. 평가나 판정이 대기 중이거나 도는 동안 5초마다 읽는다. */
export function useEvaluationRun(id: string): PolledRead<EvaluationRun> {
  return usePolledRead(["evaluation-run", id], () => readEvaluationRun(id), {
    busy: (run) => isActiveRun(run.status) || isActiveJudgment(run.judgment.status),
  });
}

/** 시작 창이 읽는 설치의 값. */
export function useStartOptions(opening: number): PolledRead<EvaluationOptions> {
  return usePolledRead(["evaluation-start-options", opening], readEvaluationOptions, {
    busy: (options) => options.running_evaluations + options.waiting_evaluations > 0,
  });
}

/** 시작 창의 평가 세트 선택지. 모든 세트를 읽는다. */
export function useStartSets(opening: number): PolledRead<readonly EvaluationSetRow[]> {
  return usePolledRead(["evaluation-start-sets", opening], async () => {
    const read = await readEvaluationSets(Number.MAX_SAFE_INTEGER);
    return read.rows;
  });
}

/** 시작 창에서 고른 세트. 고르기 전(`setId` 가 null)에는 읽지 않는다. */
export function useStartSet(
  opening: number,
  setId: string | null,
): PolledRead<EvaluationSetDetail> {
  return usePolledRead(
    ["evaluation-start-set", opening, setId],
    () => readEvaluationSet(setId ?? ""),
    {
      enabled: setId !== null,
    },
  );
}

/** 시작 창에서 고른 짝. 둘 다 고르기 전에는 읽지 않는다. */
export function useStartPair(
  opening: number,
  setId: string | null,
  knowledgeBaseId: string | null,
): PolledRead<EvaluationPairDetail> {
  return usePolledRead(
    ["evaluation-start-pair", opening, setId, knowledgeBaseId],
    () => readEvaluationPair(setId ?? "", knowledgeBaseId ?? ""),
    {
      enabled: setId !== null && knowledgeBaseId !== null,
      busy: (pair) => pair.active_runs.length > 0,
    },
  );
}
