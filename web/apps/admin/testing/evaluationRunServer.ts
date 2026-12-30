// 평가를 시작하고 지켜보는 화면 시험의 가짜 서버(MSW 처리기). 평가 세트의 처리기(`serveEvaluations`) 뒤에 부른다. 짝의
// 목록과 하나, 설치의 평가 값, 실행의 시작과 읽기와 취소, 기준 정하기에 답하고, 화면이 보낸 쓰기 요청을 `calls` 에 남긴다.
// 실행은 값으로 들고 취소와 기준 정하기가 그 값을 서버처럼 바꾼다.

import type { components } from "@rag-engine/api-client";
import { http, HttpResponse } from "msw";
import type {
  EvaluationOptions,
  EvaluationPair,
  EvaluationPairDetail,
  EvaluationRun,
} from "../api/evaluations/runs";
import { aPairDetail, aRun, atLocal } from "./evaluationRuns";
import { api, network, problem } from "./network";
import type { Call } from "./sourceServer";

export interface RunScene {
  readonly pairs?: readonly EvaluationPair[];
  /** 짝 하나의 응답. 짝이 여기 없으면 빈 응답이다. */
  readonly pairDetails?: readonly EvaluationPairDetail[];
  readonly runs?: readonly EvaluationRun[];
  readonly options?: Partial<EvaluationOptions>;
}

export interface RunServer {
  readonly calls: Call[];
  /** 실행 하나를 읽은 수. */
  readonly runReads: () => number;
  /** 짝 목록을 읽은 수. */
  readonly pairReads: () => number;
  /** 서버가 든 실행의 값을 바꾼다. 다음 읽기부터 보인다. */
  readonly change: (run: EvaluationRun) => void;
}

export function serveEvaluationRuns(scene: RunScene = {}): RunServer {
  const calls: Call[] = [];
  let runs = [...(scene.runs ?? [])];
  let pairs = [...(scene.pairs ?? [])];
  let runReads = 0;
  let pairReads = 0;
  const record = (request: Request, body: unknown): void => {
    calls.push({ method: request.method, path: new URL(request.url).pathname, body });
  };
  const noRun = () =>
    HttpResponse.json(problem("evaluation_run_not_found", "실행이 없습니다", 404), {
      status: 404,
    });
  const find = (id: unknown): EvaluationRun | undefined => runs.find((run) => run.id === id);
  const change = (next: EvaluationRun): void => {
    runs = runs.some((run) => run.id === next.id)
      ? runs.map((run) => (run.id === next.id ? next : run))
      : [...runs, next];
  };

  network.use(
    http.get(api("/admin/evaluation-options"), () =>
      HttpResponse.json<EvaluationOptions>({
        max_queries: 1000,
        retention_days: 90,
        reranker_installed: true,
        running_evaluations: 0,
        waiting_evaluations: 0,
        judge_configured: false,
        judge_model: null,
        ...scene.options,
      }),
    ),
    http.get(api("/admin/evaluation-pairs"), () => {
      pairReads += 1;
      return HttpResponse.json<components["schemas"]["EvaluationPairListResponse"]>({
        evaluation_pairs: pairs,
      });
    }),
    http.get(api("/admin/evaluation-pairs/:set_id/:kb_id"), ({ params }) => {
      const found = scene.pairDetails?.find(
        (pair) =>
          pair.evaluation_set_id === params["set_id"] && pair.knowledge_base_id === params["kb_id"],
      );
      return HttpResponse.json<EvaluationPairDetail>(found ?? aPairDetail());
    }),
    http.post(api("/admin/evaluation-runs"), async ({ request }) => {
      const body: unknown = await request.json();
      record(request, body);
      const run = aRun("새 평가", { status: "queued", started_at: null });
      change(run);
      return HttpResponse.json<EvaluationRun>(run, { status: 202 });
    }),
    http.get(api("/admin/evaluation-runs/:run_id"), ({ params }) => {
      runReads += 1;
      const found = find(params["run_id"]);
      return found === undefined ? noRun() : HttpResponse.json<EvaluationRun>(found);
    }),
    http.post(api("/admin/evaluation-runs/:run_id/cancel"), ({ request, params }) => {
      record(request, null);
      const found = find(params["run_id"]);
      if (found === undefined) {
        return noRun();
      }
      const cancelled: EvaluationRun = {
        ...found,
        status: "cancelled",
        cancelled_at: atLocal(12, 23, 10, 20),
        cancelled_by: { kind: "account", name: "kim.dev" },
        finished_at: atLocal(12, 23, 10, 20),
        queue: null,
      };
      change(cancelled);
      return HttpResponse.json<EvaluationRun>(cancelled);
    }),
    http.put(api("/admin/evaluation-runs/:run_id/baseline"), ({ request, params }) => {
      record(request, null);
      pairs = pairs.map((pair) =>
        pair.latest_run?.run_id === params["run_id"] ? { ...pair, has_baseline: true } : pair,
      );
      return HttpResponse.json<EvaluationRun>(aRun("기준", { is_baseline: true }));
    }),
  );
  return { calls, runReads: () => runReads, pairReads: () => pairReads, change };
}
