"use client";

// 끝난 평가의 결과 화면의 읽기와 쓰기 훅(eval-screen 명세 "화면"의 "결과", 티켓 14). 질의 목록은 "50건 더 보기" 로 늘려 가며
// 30초마다 읽는다. 기준으로 정하기는 누를 때마다 짝을 다시 읽어, 기준이 없거나 방금 확인받은 그 기준이면 정하고 아니면 (새)
// 기준을 적어 되묻는다. 화면이 읽어 둔 뒤, 또는 되묻는 동안 다른 운영자가 기준을 정했어도 말없이 바꾸지 않게 하려는 것이다.
// 짝을 읽고 정하기까지의 짧은 사이에 정해진 기준은 막지 못한다(서버의 기준 정하기에는 조건이 없다).

import { useState } from "react";
import { type Pages } from "../../../api/evaluations";
import {
  CANDIDATE_PAGE_SIZE,
  type CandidateFilter,
  type EvaluationCandidate,
  type EvaluationRun,
  readAllEvaluationRunQueries,
  readEvaluationCandidates,
  readEvaluationPair,
  readEvaluationRunQueries,
  readEvaluationRunQuery,
  type RunQuery,
  type RunQueryDetail,
  type RunQueryFilter,
  setEvaluationBaseline,
} from "../../../api/evaluations/runs";
import { type RequestFailure } from "../../../api/failure";
import { NO_RUN_FILTER } from "../../../format/evaluationResultAddress";
import { type PolledRead, usePolledRead } from "../../usePolledRead";
import { type GrowingRead, useEvaluationAction, useGrowingRead } from "./index";

/** 끝난 실행의 거른 질의. `filter` 가 null 이면(질의를 보이지 않는 탭) 읽지 않는다. */
export function useRunQueries(
  runId: string,
  filter: RunQueryFilter | null,
): GrowingRead<Pages<RunQuery>> {
  // 키를 정한 차례의 값으로 짓는다. 거르기 객체를 그대로 넣으면 칸의 차례만 다른 같은 거르기를 SWR 은 같은 키로, 읽기 훅은 다른
  // 키로 보아 읽어 둔 값을 버리고 다음 주기까지 읽지 않는다.
  const key =
    filter === null
      ? null
      : [filter.outcome, filter.style, filter.tag, filter.untagged, filter.missCause];
  return useGrowingRead(
    ["evaluation-run-queries", runId, key],
    (pages) => readEvaluationRunQueries(runId, filter ?? NO_RUN_FILTER, pages),
    { enabled: filter !== null },
  );
}

/** 판정이 끝난 실행의 거른 빠진 정답 후보. `filter` 가 null 이면(후보를 보이지 않는 탭) 읽지 않는다. */
export function useCandidates(
  runId: string,
  filter: CandidateFilter | null,
): GrowingRead<Pages<EvaluationCandidate>> {
  const key = filter === null ? null : [filter.style, filter.tag, filter.untagged];
  return useGrowingRead(
    ["evaluation-candidates", runId, key],
    (pages) => readEvaluationCandidates(runId, filter ?? NO_RUN_FILTER, pages),
    { enabled: filter !== null, pageSize: CANDIDATE_PAGE_SIZE },
  );
}

/** 끝난 실행의 질의 하나와 그 조각의 글. */
export function useRunQueryDetail(runId: string, queryId: string): PolledRead<RunQueryDetail> {
  return usePolledRead(["evaluation-run-query", runId, queryId], () =>
    readEvaluationRunQuery(runId, queryId),
  );
}

/**
 * 거른 질의의 모든 줄. 앞 질의와 다음 질의를 알려고 읽는다. 끝난 실행의 질의는 늘거나 줄지 않아 한 번 읽은 뒤에는 다시 읽지
 * 않는다(질의 1,000건이면 요청이 여섯 번이다). 첫 읽기가 실패하면 다른 읽는 화면처럼 30초 뒤에 다시 읽는다. `filter` 가
 * null 이면(아직 어느 목록인지 모르면) 읽지 않는다.
 */
export function useAllRunQueries(
  runId: string,
  filter: RunQueryFilter | null,
): PolledRead<readonly RunQuery[]> {
  const key =
    filter === null
      ? null
      : [filter.outcome, filter.style, filter.tag, filter.untagged, filter.missCause];
  const [loaded, setLoaded] = useState(false);
  return usePolledRead(
    ["evaluation-run-query-list", runId, key],
    async () => {
      const rows = await readAllEvaluationRunQueries(runId, filter ?? NO_RUN_FILTER);
      setLoaded(true);
      return rows;
    },
    { enabled: filter !== null, manual: loaded },
  );
}

/** 기준으로 정할 실행. `startedAt` 은 되묻는 문장에 적는 때다. */
export interface BaselineChoice {
  readonly runId: string;
  readonly setId: string;
  readonly knowledgeBaseId: string;
  readonly startedAt: string;
}

/** 되묻는 중인 바꾸기. `from` 은 지금의 기준 실행을 시작한 때이고 `baselineId` 는 그 실행이다. */
interface BaselineQuestion extends BaselineChoice {
  readonly from: string;
  readonly baselineId: string;
}

export interface BaselineSetting {
  readonly pending: boolean;
  /** 마지막 요청의 실패. 되묻는 창이 열려 있으면 창이, 아니면 화면이 보인다. */
  readonly failure: RequestFailure | null;
  /** 되묻는 중이 아니면 null 이다. */
  readonly question: BaselineQuestion | null;
  readonly choose: (choice: BaselineChoice) => void;
  readonly confirm: () => void;
  readonly dismiss: () => void;
}

/** `onSet` 은 기준을 정한 뒤에, `onFailed` 는 읽거나 정하지 못한 뒤에 부른다. `onSet` 의 인자는 서버가 돌려준 그 실행이다. */
export function useBaselineSetting(
  onSet: (run: EvaluationRun) => void,
  onFailed: () => void,
): BaselineSetting {
  const action = useEvaluationAction();
  const [question, setQuestion] = useState<BaselineQuestion | null>(null);

  // `confirmed` 는 되물어 확인받은 기준이다. 그 기준 그대로일 때만 묻지 않고 바꾼다.
  const set = (choice: BaselineChoice, confirmed: string | null): void => {
    if (action.pending) {
      return;
    }
    void action
      .run(async () => {
        const pair = await readEvaluationPair(choice.setId, choice.knowledgeBaseId);
        const current = pair.baseline;
        if (current === null || current.id === choice.runId || current.id === confirmed) {
          return { kind: "set", run: await setEvaluationBaseline(choice.runId) } as const;
        }
        return {
          kind: "ask",
          from: current.started_at ?? current.requested_at,
          baselineId: current.id,
        } as const;
      })
      .then((result) => {
        if (!("value" in result)) {
          onFailed();
          return;
        }
        const { value } = result;
        if (value.kind === "set") {
          setQuestion(null);
          onSet(value.run);
        } else {
          setQuestion({ ...choice, from: value.from, baselineId: value.baselineId });
        }
      });
  };

  const choose = (choice: BaselineChoice): void => {
    set(choice, null);
  };

  const confirm = (): void => {
    if (question !== null) {
      set(question, question.baselineId);
    }
  };

  const dismiss = (): void => {
    action.reset();
    setQuestion(null);
  };

  return { pending: action.pending, failure: action.failure, question, choose, confirm, dismiss };
}
