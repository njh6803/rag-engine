"use client";

// 짝 화면과 비교 화면의 읽기 훅(eval-screen 티켓 16). 짝과 지난 평가 실행은 도는 평가가 있는 동안 5초마다, 아니면 30초마다
// 읽는다. 지난 평가 실행은 "20건 더 보기" 로 늘려 가며 읽는다. 비교는 30초마다 읽는다.

import { useState } from "react";
import {
  compareEvaluations,
  type Comparison,
  type ComparisonStage,
  type EvaluationOptions,
  type EvaluationPairDetail,
  readAllEvaluationRuns,
  readEvaluationOptions,
  readEvaluationPair,
  readEvaluationRuns,
  RUN_PAGE_SIZE,
  type RunRow,
} from "../../../api/evaluations/runs";
import type { Pages } from "../../../api/evaluations";
import { isActiveRun } from "../../../format/evaluationRuns";
import { type PolledRead, usePolledRead } from "../../usePolledRead";
import { type GrowingRead, useGrowingRead } from "./index";

/** 짝 하나. 없는 세트나 지식베이스면 읽기가 404 로 실패한다. */
export function usePairDetail(
  setId: string,
  knowledgeBaseId: string,
): PolledRead<EvaluationPairDetail> {
  return usePolledRead(
    ["evaluation-pair", setId, knowledgeBaseId],
    () => readEvaluationPair(setId, knowledgeBaseId),
    { busy: (pair) => pair.active_runs.length > 0 },
  );
}

/** 짝의 실행(최근 것부터). */
export function usePairRuns(setId: string, knowledgeBaseId: string): GrowingRead<Pages<RunRow>> {
  return useGrowingRead(
    ["evaluation-pair-runs", setId, knowledgeBaseId],
    (pages) => readEvaluationRuns({ setId, knowledgeBaseId }, pages),
    { pageSize: RUN_PAGE_SIZE, busy: (read) => read.rows.some((run) => isActiveRun(run.status)) },
  );
}

/** 두 실행의 비교. `runs` 가 null 이면(견줄 수 없는 주소) 읽지 않는다. */
export function useComparison(
  runs: { readonly left: string; readonly right: string } | null,
  stage: ComparisonStage | null,
): PolledRead<Comparison> {
  return usePolledRead(
    ["evaluation-comparison", runs?.left ?? null, runs?.right ?? null, stage],
    () => compareEvaluations(runs?.left ?? "", runs?.right ?? "", stage),
    { enabled: runs !== null },
  );
}

/**
 * 비교 화면의 고르는 칸이 보일, 평가 세트의 끝난 실행 모두. 세트를 알기 전(`setId` 가 null)에는 읽지 않는다. 고르는 칸은
 * 이름만 쓰는데 서버의 목록은 실행마다 기준 실행과의 견줌을 계산한다. 그래서 한 번 읽은 뒤에는 다시 읽지 않고, 첫 읽기가
 * 실패하면 30초 뒤에 다시 읽는다.
 */
export function useComparableRuns(setId: string | null): PolledRead<readonly RunRow[]> {
  const [loadedSet, setLoadedSet] = useState<string | null>(null);
  return usePolledRead(
    ["evaluation-comparable-runs", setId],
    async () => {
      const rows = await readAllEvaluationRuns({ setId: setId ?? "", status: "completed" });
      setLoadedSet(setId);
      return rows;
    },
    { enabled: setId !== null, manual: loadedSet === setId },
  );
}

/**
 * 설치의 평가에 관한 값(보관 날수, 리랭커 서버가 있는지). 설치의 설정이라 읽힌 뒤에는 다시 읽지 않고, 첫 읽기가 실패하면
 * 30초 뒤에 다시 읽는다. 읽지 못하면 일정을 만들 수 없어 화면이 실패를 알린다.
 */
export function usePairOptions(): PolledRead<EvaluationOptions> {
  const [loaded, setLoaded] = useState(false);
  return usePolledRead(
    ["evaluation-pair-options"],
    async () => {
      const options = await readEvaluationOptions();
      setLoaded(true);
      return options;
    },
    { manual: loaded },
  );
}
