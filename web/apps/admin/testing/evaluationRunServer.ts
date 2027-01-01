// 평가를 시작하고 지켜보는 화면 시험의 가짜 서버(MSW 처리기). 평가 세트의 처리기(`serveEvaluations`) 뒤에 부른다. 짝의
// 목록과 하나, 설치의 평가 값, 실행의 시작과 읽기와 취소, 판정 걸기와 취소, 기준 정하기, 끝난 실행의 질의 목록과 질의 하나,
// 판정을 걸 수 있는지 보는 지식베이스 목록과 하나에 답하고, 화면이 보낸 쓰기 요청을 `calls` 에 남긴다. 실행은 값으로 들고
// 취소와 기준 정하기와 판정이 그 값을 서버처럼 바꾼다. 지식베이스의 목록과 하나를 따로 흉내 내는 처리기
// (`serveKnowledgeBasesApi`)는 이것 뒤에 불러야 덮는다.

import type { components } from "@rag-engine/api-client";
import { http, HttpResponse } from "msw";
import type {
  Comparison,
  EvaluationCandidate,
  EvaluationOptions,
  EvaluationPair,
  EvaluationPairDetail,
  EvaluationRun,
  RunQuery,
  RunQueryDetail,
} from "../api/evaluations/runs";
import type { KnowledgeBaseDetail } from "../api/knowledgeBases";
import { aPairDetail, aRun, atLocal, comparedRun } from "./evaluationRuns";
import { anInstallation, aKnowledgeBaseDetail, summaryOf } from "./knowledgeBases";
import { api, network, problem } from "./network";
import type { Call } from "./sourceServer";

export interface RunScene {
  readonly pairs?: readonly EvaluationPair[];
  /** 짝 하나의 응답. 짝이 여기 없으면 빈 응답이다. */
  readonly pairDetails?: readonly EvaluationPairDetail[];
  readonly runs?: readonly EvaluationRun[];
  readonly options?: Partial<EvaluationOptions>;
  /** 끝난 실행의 질의. 거르기는 서버처럼 한다. */
  readonly queries?: readonly RunQuery[];
  /** 질의 하나의 응답. 여기 없는 질의를 읽으면 404 다. */
  readonly details?: readonly RunQueryDetail[];
  /** 비교의 응답. 왼쪽과 오른쪽은 물은 실행의 값으로 채운다. 없으면 비교가 404 다. */
  readonly comparison?: Comparison;
  /** 판정을 걸 수 있는지 볼 지식베이스. 기본은 내보내기를 허용하지 않는 셋이다. */
  readonly knowledgeBases?: readonly KnowledgeBaseDetail[];
  /** 빠진 정답 후보. 문체와 꼬리표의 거르기는 서버처럼 한다. */
  readonly candidates?: readonly EvaluationCandidate[];
  /** 후보 추가를 거절하는 응답. */
  readonly candidateRefusal?: {
    readonly code: components["schemas"]["ErrorCode"];
    readonly status: number;
  };
  /** 판정 걸기를 거절하는 코드. 있으면 409 다. */
  readonly judgmentRefusal?: "llm_export_not_allowed" | "judge_not_configured";
}

export interface RunServer {
  readonly calls: Call[];
  /** 실행 하나를 읽은 수. */
  readonly runReads: () => number;
  /** 짝 목록을 읽은 수. */
  readonly pairReads: () => number;
  /** 질의 목록을 읽을 때마다의 질의 인자. */
  readonly queryReads: () => readonly string[];
  /** 후보 목록을 읽을 때마다의 질의 인자. */
  readonly candidateReads: () => readonly string[];
  /** 서버가 든 실행의 값을 바꾼다. 다음 읽기부터 보인다. */
  readonly change: (run: EvaluationRun) => void;
  /** 서버가 든 질의 하나의 값을 바꾼다. 다음 읽기부터 보인다. */
  readonly changeDetail: (detail: RunQueryDetail) => void;
  /** 서버가 든 실행을 없앤다. 다른 운영자가 삭제한 것처럼 다음 읽기부터 보이지 않는다. */
  readonly remove: (runId: string) => void;
  /** 비교를 읽을 때마다의 질의 인자. */
  readonly comparisonReads: () => readonly string[];
}

export function serveEvaluationRuns(scene: RunScene = {}): RunServer {
  const calls: Call[] = [];
  let runs = [...(scene.runs ?? [])];
  let pairs = [...(scene.pairs ?? [])];
  let runReads = 0;
  let pairReads = 0;
  let details = [...(scene.details ?? [])];
  const knowledgeBases = scene.knowledgeBases ?? [
    aKnowledgeBaseDetail("전사 지식"),
    aKnowledgeBaseDetail("영업 지원"),
    aKnowledgeBaseDetail("개발 문서"),
  ];
  const queryReads: string[] = [];
  const candidateReads: string[] = [];
  let candidates = [...(scene.candidates ?? [])];
  const comparisonReads: string[] = [];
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
    http.get(api("/admin/knowledge-bases"), () =>
      HttpResponse.json<components["schemas"]["KnowledgeBaseListResponse"]>({
        knowledge_bases: knowledgeBases.map(summaryOf),
        installation: anInstallation(),
      }),
    ),
    http.get(api("/admin/knowledge-bases/:knowledge_base_id"), ({ params }) => {
      const found = knowledgeBases.find((base) => base.id === params["knowledge_base_id"]);
      return found === undefined
        ? HttpResponse.json(problem("knowledge_base_not_found", "지식베이스가 없습니다", 404), {
            status: 404,
          })
        : HttpResponse.json<KnowledgeBaseDetail>(found);
    }),
    http.post(api("/admin/evaluation-runs/:run_id/judgment"), ({ request, params }) => {
      record(request, null);
      const found = find(params["run_id"]);
      if (found === undefined) {
        return noRun();
      }
      if (scene.judgmentRefusal !== undefined) {
        return HttpResponse.json(problem(scene.judgmentRefusal, "판정을 걸 수 없습니다", 409), {
          status: 409,
        });
      }
      const queued: EvaluationRun = {
        ...found,
        judgment: {
          ...found.judgment,
          status: "queued",
          reason: null,
          failure_category: null,
          model: "claude-test",
          finished_at: null,
          relevant_rate: null,
          agreement_rate: null,
        },
      };
      change(queued);
      return HttpResponse.json<EvaluationRun>(queued, { status: 202 });
    }),
    http.post(api("/admin/evaluation-runs/:run_id/judgment/cancel"), ({ request, params }) => {
      record(request, null);
      const found = find(params["run_id"]);
      if (found === undefined) {
        return noRun();
      }
      const stopped: EvaluationRun = {
        ...found,
        judgment: { ...found.judgment, status: "cancelled", finished_at: atLocal(12, 23, 10, 20) },
      };
      change(stopped);
      return HttpResponse.json<EvaluationRun>(stopped);
    }),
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
    http.get(api("/admin/evaluation-runs"), ({ request }) => {
      const asked = new URL(request.url).searchParams;
      const set = asked.get("evaluation_set_id");
      const base = asked.get("knowledge_base_id");
      const status = asked.get("status");
      const rows = runs
        .filter(
          (run) =>
            (set === null || run.evaluation_set_id === set) &&
            (base === null || run.knowledge_base_id === base) &&
            (status === null || run.status === status),
        )
        .toSorted((a, b) => b.requested_at.localeCompare(a.requested_at));
      const after = asked.get("after");
      const from = after === null ? 0 : rows.findIndex((run) => run.id === after) + 1;
      const limit = Number(asked.get("limit") ?? "50");
      return HttpResponse.json<components["schemas"]["EvaluationRunListResponse"]>({
        evaluation_runs: rows.slice(from, from + limit),
      });
    }),
    http.delete(api("/admin/evaluation-runs/:run_id"), ({ request, params }) => {
      record(request, null);
      if (find(params["run_id"]) === undefined) {
        return noRun();
      }
      runs = runs.filter((run) => run.id !== params["run_id"]);
      return new HttpResponse(null, { status: 204 });
    }),
    http.get(api("/admin/evaluation-comparisons"), ({ request }) => {
      const asked = new URL(request.url).searchParams;
      comparisonReads.push(asked.toString());
      const left = find(asked.get("left_run_id"));
      const right = find(asked.get("right_run_id"));
      if (left === undefined || right === undefined || scene.comparison === undefined) {
        return noRun();
      }
      return HttpResponse.json<Comparison>({
        ...scene.comparison,
        left: comparedRun(left),
        right: comparedRun(right),
        stage: asked.get("stage") ?? scene.comparison.stage,
      });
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
      const found = find(params["run_id"]);
      const chosen: EvaluationRun =
        found === undefined
          ? aRun("기준", { is_baseline: true })
          : { ...found, is_baseline: true, baseline_comparison: null };
      change(chosen);
      return HttpResponse.json<EvaluationRun>(chosen);
    }),
    http.get(api("/admin/evaluation-runs/:run_id/candidates"), ({ request }) => {
      const asked = new URL(request.url).searchParams;
      candidateReads.push(asked.toString());
      const style = asked.get("style");
      const tag = asked.get("tag");
      const untagged = asked.get("untagged") === "true";
      const rows = candidates.filter(
        (row) =>
          (style === null || row.style === style) &&
          (tag === null || row.tags.includes(tag)) &&
          (!untagged || row.tags.length === 0),
      );
      const after = asked.get("after");
      const from = after === null ? 0 : rows.findIndex((row) => row.id === after) + 1;
      const limit = Number(asked.get("limit") ?? "50");
      return HttpResponse.json<components["schemas"]["EvaluationCandidateListResponse"]>({
        evaluation_candidates: rows.slice(from, from + limit),
      });
    }),
    http.post(
      api("/admin/evaluation-runs/:run_id/candidates/:hit_id/evidence"),
      async ({ request, params }) => {
        const body: unknown = await request.json();
        record(request, body);
        const refusal = scene.candidateRefusal;
        if (refusal !== undefined) {
          const rejected = problem(refusal.code, "추가할 수 없습니다", refusal.status);
          // 칸의 거절은 서버처럼 어느 칸인지 싣는다. 이 가짜가 거절하는 칸은 글귀뿐이다.
          const errors = [{ loc: ["body", "passage"], type: "invalid_value", msg: "글귀" }];
          return HttpResponse.json(
            refusal.code === "validation_error" ? { ...rejected, errors } : rejected,
            { status: refusal.status },
          );
        }
        const found = candidates.find((row) => row.id === params["hit_id"]);
        if (found === undefined) {
          return HttpResponse.json(
            problem("evaluation_candidate_not_found", "후보가 없습니다", 404),
            { status: 404 },
          );
        }
        const added: EvaluationCandidate = {
          ...found,
          added: { at: atLocal(12, 23, 10, 20), by: { kind: "account", name: "ops-lead" } },
        };
        candidates = candidates.map((row) => (row.id === added.id ? added : row));
        return HttpResponse.json<EvaluationCandidate>(added);
      },
    ),
    http.get(api("/admin/evaluation-runs/:run_id/queries/:query_id"), ({ params }) => {
      const found = details.find((detail) => detail.id === params["query_id"]);
      return found === undefined
        ? HttpResponse.json(problem("evaluation_query_not_found", "질의가 없습니다", 404), {
            status: 404,
          })
        : HttpResponse.json<RunQueryDetail>(found);
    }),
    http.get(api("/admin/evaluation-runs/:run_id/queries"), ({ request }) => {
      const asked = new URL(request.url).searchParams;
      queryReads.push(asked.toString());
      const outcome = asked.get("outcome");
      const style = asked.get("style");
      const tag = asked.get("tag");
      const cause = asked.get("miss_cause");
      const untagged = asked.get("untagged") === "true";
      const rows = (scene.queries ?? []).filter(
        (query) =>
          (outcome === null || query.outcome === outcome) &&
          (style === null || query.style === style) &&
          (tag === null || query.tags.includes(tag)) &&
          (cause === null || query.miss_cause === cause) &&
          (!untagged || query.tags.length === 0),
      );
      const after = asked.get("after");
      const from = after === null ? 0 : rows.findIndex((query) => query.id === after) + 1;
      const limit = Number(asked.get("limit") ?? "50");
      return HttpResponse.json<components["schemas"]["EvaluationRunQueryListResponse"]>({
        evaluation_run_queries: rows.slice(from, from + limit),
      });
    }),
  );
  return {
    calls,
    runReads: () => runReads,
    pairReads: () => pairReads,
    candidateReads: () => candidateReads,
    changeDetail: (next) => {
      details = details.map((detail) => (detail.id === next.id ? next : detail));
    },
    queryReads: () => queryReads,
    comparisonReads: () => comparisonReads,
    remove: (runId) => {
      runs = runs.filter((run) => run.id !== runId);
    },
    change,
  };
}
