// 평가 일정과 "확인 필요" 화면 시험의 가짜 서버(MSW 처리기). 평가 실행의 처리기(`serveEvaluationRuns`) 뒤에 부른다. 일정을
// 값으로 들고 생성, 수정, 삭제가 그 값을 서버처럼 바꾸며, 짝 하나의 응답과 "확인 필요" 목록이 지금 값을 낸다.

import { http, HttpResponse } from "msw";
import type {
  CreateScheduleBody,
  EvaluationAttention,
  EvaluationSchedule,
  UpdateScheduleBody,
} from "../api/evaluations/schedules";
import type { EvaluationPairDetail } from "../api/evaluations/runs";
import { atLocal } from "./evaluationRuns";
import { aSchedule } from "./evaluationSchedules";
import { api, network, problem } from "./network";
import type { Call } from "./sourceServer";

export interface ScheduleScene {
  /** 짝 하나의 응답에서 일정을 뺀 것. */
  readonly pair?: Omit<EvaluationPairDetail, "schedule">;
  readonly schedule?: EvaluationSchedule | null;
  readonly attention?: readonly EvaluationAttention[];
}

export interface ScheduleServer {
  /** 화면이 보낸 일정의 쓰기 요청. */
  readonly calls: Call[];
  /** 미리 보기가 받은 표현식. */
  readonly previews: string[];
  /** "확인 필요"를 읽은 수. */
  readonly attentionReads: () => number;
  /** "확인 필요" 목록을 바꾼다. 다음 읽기부터 보인다. */
  readonly changeAttention: (items: readonly EvaluationAttention[]) => void;
}

export function serveSchedules(scene: ScheduleScene = {}): ScheduleServer {
  const calls: Call[] = [];
  const previews: string[] = [];
  let schedule = scene.schedule ?? null;
  let attention = [...(scene.attention ?? [])];
  let attentionReads = 0;
  const record = (request: Request, body: unknown): void => {
    calls.push({ method: request.method, path: new URL(request.url).pathname, body });
  };
  const { pair } = scene;

  network.use(
    ...(pair === undefined
      ? []
      : [
          http.get(api("/admin/evaluation-pairs/:set_id/:knowledge_base_id"), () =>
            HttpResponse.json<EvaluationPairDetail>({ ...pair, schedule }),
          ),
        ]),
    http.get(api("/admin/evaluation-attention"), () => {
      attentionReads += 1;
      return HttpResponse.json({ evaluation_attention: attention });
    }),
    http.post<never, { schedule: string }>(
      api("/admin/evaluation-schedules/preview"),
      async ({ request }) => {
        previews.push((await request.json()).schedule);
        return HttpResponse.json({
          next_runs: [atLocal(12, 28, 4, 0), atLocal(12, 29, 4, 0), atLocal(12, 30, 4, 0)],
          timezone: "Asia/Seoul",
        });
      },
    ),
    http.post<never, CreateScheduleBody>(
      api("/admin/evaluation-schedules"),
      async ({ request }) => {
        const body = await request.json();
        record(request, body);
        schedule = aSchedule({
          schedule: body.schedule,
          rerank: body.rerank ?? false,
          drop_threshold: body.drop_threshold ?? 0.02,
          judge: body.judge ?? false,
        });
        return HttpResponse.json(schedule, { status: 201 });
      },
    ),
    http.patch<{ schedule_id: string }, UpdateScheduleBody>(
      api("/admin/evaluation-schedules/:schedule_id"),
      async ({ request }) => {
        const body = await request.json();
        record(request, body);
        if (schedule === null) {
          return HttpResponse.json(
            problem("evaluation_schedule_not_found", "일정이 없습니다", 404),
            { status: 404 },
          );
        }
        const changed: EvaluationSchedule = {
          ...schedule,
          schedule: body.schedule ?? schedule.schedule,
          rerank: body.rerank ?? schedule.rerank,
          drop_threshold: body.drop_threshold ?? schedule.drop_threshold,
          enabled: body.enabled ?? schedule.enabled,
          judge: body.judge ?? schedule.judge,
        };
        // 끄면 다음 실행이 없고, 다시 켜면 서버처럼 새 시각을 정한다.
        const next = changed.enabled ? (changed.next_run_at ?? atLocal(12, 28, 4, 0)) : null;
        schedule = { ...changed, next_run_at: next };
        return HttpResponse.json(schedule);
      },
    ),
    http.delete(api("/admin/evaluation-schedules/:schedule_id"), ({ request }) => {
      record(request, null);
      schedule = null;
      return new HttpResponse(null, { status: 204 });
    }),
  );
  return {
    calls,
    previews,
    attentionReads: () => attentionReads,
    changeAttention: (items) => {
      attention = [...items];
    },
  };
}
