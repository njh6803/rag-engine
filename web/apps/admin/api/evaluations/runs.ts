// 평가 실행과 짝의 관리 API를 부르는 자리(eval-screen 명세 "관리 API", 티켓 13). 요청 함수는 성공하면 값을 돌려주고
// 실패하면 `RequestFailure` 를 던진다. 클라이언트는 부를 때 만들어지므로 이 함수들은 SWR 의 읽기 함수나 이벤트 처리기에서만
// 부른다.

import type { components } from "@rag-engine/api-client";
import { failureOf, unreachable } from "../failure";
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
