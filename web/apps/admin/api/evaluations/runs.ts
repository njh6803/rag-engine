// 평가 실행과 짝의 관리 API를 부르는 자리(eval-screen 명세 "관리 API", 티켓 13). 요청 함수는 성공하면 값을 돌려주고
// 실패하면 `RequestFailure` 를 던진다. 클라이언트는 부를 때 만들어지므로 이 함수들은 SWR 의 읽기 함수나 이벤트 처리기에서만
// 부른다.

import type { components } from "@rag-engine/api-client";
import { failureOf, unreachable } from "../failure";
import { PAGE_SIZE, type Pages } from "./index";
import { adminClient } from "../session";

/** 짝 목록의 한 줄. 최근에 끝난 실행의 지표와 지금 도는 평가를 싣는다. */
export type EvaluationPair = components["schemas"]["EvaluationPairSummaryResponse"];
/** 짝 하나. 도는 평가와 잰 곳마다의 지난 걸린 시간을 싣는다. */
export type EvaluationPairDetail = components["schemas"]["EvaluationPairResponse"];
/** 평가 실행 하나. */
export type EvaluationRun = components["schemas"]["EvaluationRunDetailResponse"];
export type RunStatus = components["schemas"]["RunStatus"];
export type RunStarter = components["schemas"]["RunStarterResponse"];
export type RunQueue = components["schemas"]["RunQueueResponse"];
export type StartBody = components["schemas"]["StartEvaluationRequest"];
export type EvaluationOptions = components["schemas"]["EvaluationOptionsResponse"];
export type EvaluationBlocker = components["schemas"]["EvaluationBlockerResponse"];
export type StageMetrics = components["schemas"]["StageMetricsResponse"];
/** 끝난 실행의 질의 하나. 조각의 글은 싣지 않는다. */
export type RunQuery = components["schemas"]["EvaluationRunQueryResponse"];
/** 질의 하나. 결과에 든 조각의 글과 단계마다의 순위를 함께 싣는다. */
export type RunQueryDetail = components["schemas"]["EvaluationRunQueryDetailResponse"];
export type RunHit = components["schemas"]["RunHitResponse"];
export type RunOutcome = components["schemas"]["RunOutcome"];
export type MissCause = components["schemas"]["MissCause"];
export type RunsToDelete = components["schemas"]["EvaluationRunsToDeleteResponse"];

/** 설치의 평가에 관한 값. 리랭커 서버가 있는지, 지금 도는 것과 기다리는 것의 수다. */
export async function readEvaluationOptions(): Promise<EvaluationOptions> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/evaluation-options")
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** 실행이 하나라도 있는 짝 모두. 가장 최근에 요청한 짝이 앞이다. */
export async function readEvaluationPairs(): Promise<readonly EvaluationPair[]> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/evaluation-pairs")
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data.evaluation_pairs;
}

/** 짝 하나. 실행이 없는 조합에도 답한다. */
export async function readEvaluationPair(
  setId: string,
  knowledgeBaseId: string,
): Promise<EvaluationPairDetail> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/evaluation-pairs/{set_id}/{knowledge_base_id}", {
      params: { path: { set_id: setId, knowledge_base_id: knowledgeBaseId } },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** 평가를 대기열에 넣는다(202). */
export async function startEvaluation(body: StartBody): Promise<EvaluationRun> {
  const { data, error, response } = await adminClient()
    .POST("/api/v1/admin/evaluation-runs", { body })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** 평가 실행 하나. 없으면 404 `evaluation_run_not_found` 다. */
export async function readEvaluationRun(id: string): Promise<EvaluationRun> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/evaluation-runs/{run_id}", { params: { path: { run_id: id } } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** 대기 중이거나 도는 평가를 취소하고 취소된 실행을 돌려준다. */
export async function cancelEvaluation(id: string): Promise<EvaluationRun> {
  const { data, error, response } = await adminClient()
    .POST("/api/v1/admin/evaluation-runs/{run_id}/cancel", { params: { path: { run_id: id } } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** 끝까지 돈 실행을 그 짝의 기준 실행으로 정한다. */
export async function setEvaluationBaseline(id: string): Promise<EvaluationRun> {
  const { data, error, response } = await adminClient()
    .PUT("/api/v1/admin/evaluation-runs/{run_id}/baseline", { params: { path: { run_id: id } } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** 끝난 실행의 질의를 거르는 조건. 거르지 않는 칸은 null 이다. */
export interface RunQueryFilter {
  readonly outcome: RunOutcome | null;
  readonly style: "sentence" | "keyword" | null;
  readonly tag: string | null;
  readonly untagged: boolean;
  readonly missCause: MissCause | null;
}

async function readRunQueryPage(
  runId: string,
  filter: RunQueryFilter,
  after: string | undefined,
  limit: number,
): Promise<readonly RunQuery[]> {
  const { outcome, style, tag, untagged, missCause } = filter;
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/evaluation-runs/{run_id}/queries", {
      params: {
        path: { run_id: runId },
        query: {
          limit,
          ...(outcome === null ? {} : { outcome }),
          ...(style === null ? {} : { style }),
          ...(tag === null ? {} : { tag }),
          ...(untagged ? { untagged } : {}),
          ...(missCause === null ? {} : { miss_cause: missCause }),
          ...(after === undefined ? {} : { after }),
        },
      },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data.evaluation_run_queries;
}

/** 거른 질의의 첫 줄부터 `pages` 쪽까지. 마지막 쪽은 한 줄을 더 읽어 남은 것이 있는지 안다. */
export async function readEvaluationRunQueries(
  runId: string,
  filter: RunQueryFilter,
  pages: number,
): Promise<Pages<RunQuery>> {
  const rows: RunQuery[] = [];
  for (let page = 1; ; page += 1) {
    const last = page >= pages;
    const found = await readRunQueryPage(
      runId,
      filter,
      rows.at(-1)?.id,
      last ? PAGE_SIZE + 1 : PAGE_SIZE,
    );
    rows.push(...found.slice(0, PAGE_SIZE));
    if (last || found.length < PAGE_SIZE) {
      return { rows, hasMore: found.length > PAGE_SIZE };
    }
  }
}

/** 한 번에 읽는 줄의 위 끝(관리 API 의 `limit` 상한). */
const LARGEST_PAGE = 200;

/** 거른 질의의 모든 줄. 앞 질의와 다음 질의를 알려고 읽는다. */
export async function readAllEvaluationRunQueries(
  runId: string,
  filter: RunQueryFilter,
): Promise<readonly RunQuery[]> {
  const rows: RunQuery[] = [];
  for (;;) {
    const found = await readRunQueryPage(runId, filter, rows.at(-1)?.id, LARGEST_PAGE);
    rows.push(...found);
    if (found.length < LARGEST_PAGE) {
      return rows;
    }
  }
}

/** 끝까지 돈 실행의 질의 하나. 없으면 404 `evaluation_query_not_found` 다. */
export async function readEvaluationRunQuery(
  runId: string,
  runQueryId: string,
): Promise<RunQueryDetail> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/evaluation-runs/{run_id}/queries/{run_query_id}", {
      params: { path: { run_id: runId, run_query_id: runQueryId } },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}
