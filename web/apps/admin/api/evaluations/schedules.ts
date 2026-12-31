// 평가 일정과 "확인 필요" 목록의 관리 API를 부르는 자리(eval-screen 명세 "관리 API", 티켓 20). 요청 함수는 성공하면 값을
// 돌려주고 실패하면 `RequestFailure` 를 던진다. 클라이언트는 부를 때 만들어지므로 이 함수들은 SWR 의 읽기 함수나 이벤트
// 처리기에서만 부른다.

import type { components } from "@rag-engine/api-client";
import { failureOf, unreachable } from "../failure";
import { adminClient } from "../session";

/** 짝의 평가 일정. */
export type EvaluationSchedule = components["schemas"]["EvaluationScheduleResponse"];
export type CreateScheduleBody = components["schemas"]["CreateEvaluationScheduleRequest"];
export type UpdateScheduleBody = components["schemas"]["UpdateEvaluationScheduleRequest"];
export type SchedulePreview = components["schemas"]["EvaluationSchedulePreviewResponse"];
/** "확인 필요" 한 줄. 일정으로 돈 평가가 떨어졌거나 실패했다. */
export type EvaluationAttention = components["schemas"]["EvaluationAttentionResponse"];
export type SchedulesToDelete = components["schemas"]["EvaluationSchedulesToDeleteResponse"];

/** 대기 중인 "확인 필요" 목록. 최근에 끝난 실행의 것부터다. */
export async function readEvaluationAttention(): Promise<readonly EvaluationAttention[]> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/evaluation-attention")
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data.evaluation_attention;
}

/** 짝에 일정을 만든다. 만든 일정은 켜진 채로 시작한다. */
export async function createEvaluationSchedule(
  body: CreateScheduleBody,
): Promise<EvaluationSchedule> {
  const { data, error, response } = await adminClient()
    .POST("/api/v1/admin/evaluation-schedules", { body })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** 일정을 고친다. 보낸 칸만 고친다. */
export async function updateEvaluationSchedule(
  id: string,
  body: UpdateScheduleBody,
): Promise<EvaluationSchedule> {
  const { data, error, response } = await adminClient()
    .PATCH("/api/v1/admin/evaluation-schedules/{schedule_id}", {
      params: { path: { schedule_id: id } },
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

/** 일정을 삭제한다. 이미 없는 일정이면 삭제된 것으로 본다. */
export async function deleteEvaluationSchedule(id: string): Promise<void> {
  const { error, response } = await adminClient()
    .DELETE("/api/v1/admin/evaluation-schedules/{schedule_id}", {
      params: { path: { schedule_id: id } },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (response.status === 204) {
    return;
  }
  const failure = failureOf(response.status, error);
  if (failure.problem?.code !== "evaluation_schedule_not_found") {
    throw failure;
  }
}

/** 지금보다 뒤의 실행 시각 셋과 시간대. 저장하지 않는다. */
export async function previewEvaluationSchedule(schedule: string): Promise<SchedulePreview> {
  const { data, error, response } = await adminClient()
    .POST("/api/v1/admin/evaluation-schedules/preview", { body: { schedule } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}
