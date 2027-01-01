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
/** 지표의 흐름 그래프에 드는 끝난 실행 하나(대기 중과 평가 중이 아닌 것). 짝과 짝 목록의 줄이 싣는다. */
export type EvaluationTrendRun = components["schemas"]["EvaluationTrendRunResponse"];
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
/** 빠진 정답 후보 하나. 그때 검색한 조각의 글을 싣는다. */
export type EvaluationCandidate = components["schemas"]["EvaluationCandidateResponse"];
/** 후보를 기대 근거에 추가하는 본문. 글귀나 문서만이다. */
export type CandidateEvidenceBody =
  | components["schemas"]["PassageCandidateEvidenceRequest"]
  | components["schemas"]["DocumentCandidateEvidenceRequest"];
export type RunsToDelete = components["schemas"]["EvaluationRunsToDeleteResponse"];
/** 실행 목록의 한 줄. 지표의 요약과 기준과 견준 것을 싣는다. */
export type RunRow = components["schemas"]["EvaluationRunResponse"];
/** 끝난 두 실행의 비교. */
export type Comparison = components["schemas"]["EvaluationComparisonResponse"];
export type ComparedRun = components["schemas"]["ComparedRunResponse"];
export type ConditionDifference = components["schemas"]["ConditionDifferenceResponse"];
export type MetricsComparison = components["schemas"]["MetricsComparisonResponse"];
export type RankChanges = components["schemas"]["RankChangesResponse"];
export type RankedQuery = components["schemas"]["RankedQueryResponse"];
/** 비교에 고를 수 있는 단계. 계약의 질의 인자가 받는 값이다. */
export type ComparisonStage = "vector" | "keyword" | "fused" | "rerank" | "min_score";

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

/** 끝까지 돈 실행에 LLM 관련성 판정을 걸고(202) 판정 대기가 된 실행을 돌려준다. */
export async function startEvaluationJudgment(id: string): Promise<EvaluationRun> {
  const { data, error, response } = await adminClient()
    .POST("/api/v1/admin/evaluation-runs/{run_id}/judgment", { params: { path: { run_id: id } } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** 대기 중이거나 도는 판정을 취소하고 취소된 실행을 돌려준다. */
export async function cancelEvaluationJudgment(id: string): Promise<EvaluationRun> {
  const { data, error, response } = await adminClient()
    .POST("/api/v1/admin/evaluation-runs/{run_id}/judgment/cancel", {
      params: { path: { run_id: id } },
    })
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

/** 빠진 정답 후보 목록의 한 쪽("20건 더 보기"). */
export const CANDIDATE_PAGE_SIZE = 20;

/** 후보 목록을 거르는 조건. */
export type CandidateFilter = Pick<RunQueryFilter, "style" | "tag" | "untagged">;

async function readCandidatePage(
  runId: string,
  { style, tag, untagged }: CandidateFilter,
  after: string | undefined,
  limit: number,
): Promise<readonly EvaluationCandidate[]> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/evaluation-runs/{run_id}/candidates", {
      params: {
        path: { run_id: runId },
        query: {
          limit,
          ...(style === null ? {} : { style }),
          ...(tag === null ? {} : { tag }),
          ...(untagged ? { untagged } : {}),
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
  return data.evaluation_candidates;
}

/** 순위가 위인 것부터의 후보 `pages` 쪽까지. 마지막 쪽은 한 줄을 더 읽어 남은 것이 있는지 안다. */
export async function readEvaluationCandidates(
  runId: string,
  filter: CandidateFilter,
  pages: number,
): Promise<Pages<EvaluationCandidate>> {
  const rows: EvaluationCandidate[] = [];
  for (let page = 1; ; page += 1) {
    const last = page >= pages;
    const limit = last ? CANDIDATE_PAGE_SIZE + 1 : CANDIDATE_PAGE_SIZE;
    const found = await readCandidatePage(runId, filter, rows.at(-1)?.id, limit);
    rows.push(...found.slice(0, CANDIDATE_PAGE_SIZE));
    if (last || found.length < CANDIDATE_PAGE_SIZE) {
      return { rows, hasMore: found.length > CANDIDATE_PAGE_SIZE };
    }
  }
}

/** 후보를 그 질의의 기대 근거에 추가하고 추가한 기록이 붙은 후보를 돌려준다. */
export async function addCandidateEvidence(
  runId: string,
  candidateId: string,
  body: CandidateEvidenceBody,
): Promise<EvaluationCandidate> {
  const { data, error, response } = await adminClient()
    .POST("/api/v1/admin/evaluation-runs/{run_id}/candidates/{hit_id}/evidence", {
      params: { path: { run_id: runId, hit_id: candidateId } },
      body,
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** 지난 평가 실행 표의 한 쪽(eval-screen 명세 "화면"의 "20건 더 보기"). */
export const RUN_PAGE_SIZE = 20;

/** 실행 목록을 거르는 조건. 거르지 않는 칸은 적지 않는다. */
export interface RunListFilter {
  readonly setId: string;
  readonly knowledgeBaseId?: string;
  readonly status?: RunStatus;
}

async function readRunPage(
  { setId, knowledgeBaseId, status }: RunListFilter,
  after: string | undefined,
  limit: number,
): Promise<readonly RunRow[]> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/evaluation-runs", {
      params: {
        query: {
          evaluation_set_id: setId,
          limit,
          ...(knowledgeBaseId === undefined ? {} : { knowledge_base_id: knowledgeBaseId }),
          ...(status === undefined ? {} : { status }),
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
  return data.evaluation_runs;
}

/** 최근 것부터의 실행 `pages` 쪽까지. 마지막 쪽은 한 줄을 더 읽어 남은 것이 있는지 안다. */
export async function readEvaluationRuns(
  filter: RunListFilter,
  pages: number,
): Promise<Pages<RunRow>> {
  const rows: RunRow[] = [];
  for (let page = 1; ; page += 1) {
    const last = page >= pages;
    const limit = last ? RUN_PAGE_SIZE + 1 : RUN_PAGE_SIZE;
    const found = await readRunPage(filter, rows.at(-1)?.id, limit);
    rows.push(...found.slice(0, RUN_PAGE_SIZE));
    if (last || found.length < RUN_PAGE_SIZE) {
      return { rows, hasMore: found.length > RUN_PAGE_SIZE };
    }
  }
}

/** 거른 실행 모두. 비교 화면의 고르는 칸이 쓴다. */
export async function readAllEvaluationRuns(filter: RunListFilter): Promise<readonly RunRow[]> {
  const rows: RunRow[] = [];
  for (;;) {
    const found = await readRunPage(filter, rows.at(-1)?.id, LARGEST_PAGE);
    rows.push(...found);
    if (found.length < LARGEST_PAGE) {
      return rows;
    }
  }
}

/** 평가 실행을 삭제한다. 이미 없는 실행이면 삭제된 것으로 본다. */
export async function deleteEvaluationRun(id: string): Promise<void> {
  const { error, response } = await adminClient()
    .DELETE("/api/v1/admin/evaluation-runs/{run_id}", { params: { path: { run_id: id } } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (response.status === 204) {
    return;
  }
  const failure = failureOf(response.status, error);
  if (failure.problem?.code !== "evaluation_run_not_found") {
    throw failure;
  }
}

/** 끝난 두 실행을 견준다. `stage` 가 null 이면 서버가 두 실행이 모두 잰 단계에서 참고 단계를 뺀 가장 뒤의 것을 고른다. */
export async function compareEvaluations(
  leftId: string,
  rightId: string,
  stage: ComparisonStage | null,
): Promise<Comparison> {
  const query = { left_run_id: leftId, right_run_id: rightId };
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/evaluation-comparisons", {
      params: { query: stage === null ? query : { ...query, stage } },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}
