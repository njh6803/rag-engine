// 평가 실행과 짝의 서버 응답 틀. 생성 타입으로 적어 계약이 바뀌면 컴파일에서 깨진다. 시각은 화면 시간대의 값이다.

import type {
  EvaluationCandidate,
  Comparison,
  EvaluationBlocker,
  EvaluationPair,
  EvaluationPairDetail,
  EvaluationRun,
  EvaluationTrendRun,
  RankedQuery,
  RunHit,
  RunQuery,
  RunQueryDetail,
} from "../api/evaluations/runs";
import { aKnowledgeBaseId, anEvaluationId } from "./ids";

/** 화면 시간대의 시각을 서버가 주는 꼴로 쓴다. */
export function atLocal(month: number, day: number, hour: number, minute: number): string {
  return new Date(2026, month - 1, day, hour, minute, 0).toISOString();
}

interface RunOptions {
  readonly set?: string;
  readonly knowledgeBase?: string;
}

/** 도는 평가 하나. 다른 상태는 덮어서 만든다. `name` 은 UUID 를 정하는 씨앗이다. */
export function aRun(
  name: string,
  overrides: Partial<EvaluationRun> = {},
  { set = "사내 규정 질의", knowledgeBase = "전사 지식" }: RunOptions = {},
): EvaluationRun {
  return {
    id: anEvaluationId("run", name),
    evaluation_set_id: anEvaluationId("set", set),
    evaluation_set_name: set,
    knowledge_base_id: aKnowledgeBaseId(knowledgeBase),
    knowledge_base_name: knowledgeBase,
    status: "running",
    rerank: true,
    judge: false,
    judgment: {
      status: "none",
      progress: { measured: 0, total: 0 },
      reason: null,
      failure_category: null,
      model: null,
      finished_at: null,
      relevant_rate: null,
      agreement_rate: null,
      candidate_count: null,
    },
    progress: { measured: 124, total: 310 },
    started_by: { kind: "account", name: "ops-lead" },
    requested_at: atLocal(12, 23, 9, 52),
    started_at: atLocal(12, 23, 9, 52),
    finished_at: null,
    cancelled_at: null,
    cancelled_by: null,
    evaluation_set_modified_at: atLocal(12, 9, 17, 32),
    evaluation_set_fingerprint: "지문",
    settings: aRunSettings(),
    changed_index_version_number: null,
    failure_code: null,
    not_started_reason: null,
    metrics: null,
    is_baseline: false,
    baseline_comparison: null,
    queue: null,
    has_document_only_evidence: false,
    document_only_evidence_count: 0,
    missed_by_cause: {},
    query_tags: [],
    evaluation_set_changed: false,
    ...overrides,
  };
}

export function aRunSettings(): NonNullable<EvaluationRun["settings"]> {
  return {
    index_version_id: anEvaluationId("index", "v3"),
    index_version_number: 3,
    chunking: { strategy: "recursive", max_tokens: 512, overlap_tokens: 64 },
    embedding_model: "bge-m3",
    reranker_enabled: true,
    reranker_model: "bge-reranker",
    min_score: null,
    candidates: 50,
  };
}

/** 지표 한 단계. 적중률@5와 MRR 만 정하고 나머지는 같은 값이다. */
export function aStage(
  hitAt5: number,
  mrr: number,
): NonNullable<EvaluationRun["metrics"]>["stages"][string] {
  return {
    queries: 310,
    hit_at_1: mrr,
    hit_at_3: hitAt5,
    hit_at_5: hitAt5,
    hit_at_10: hitAt5,
    mrr,
    recall: hitAt5,
    ndcg_at_10: mrr,
    ndcg_truncated: 0,
    expected_document_ratio_at_10: mrr,
  };
}

/** 오르내림 한 단계. 적중률@5와 MRR 만 정한다. */
export function aDelta(
  hitAt5: number,
  mrr: number,
): NonNullable<EvaluationRun["baseline_comparison"]>["stages"][string] {
  return {
    hit_at_1: 0,
    hit_at_3: 0,
    hit_at_5: hitAt5,
    hit_at_10: 0,
    mrr,
    recall: 0,
    ndcg_at_10: 0,
    expected_document_ratio_at_10: 0,
  };
}

/** 기준과 견준 것. 기본은 12-02 14:10의 기준과 함께 든 질의 302건, 리랭크까지 잰 두 실행이다. */
export function aComparison(
  overrides: Partial<NonNullable<EvaluationRun["baseline_comparison"]>> = {},
): NonNullable<EvaluationRun["baseline_comparison"]> {
  return {
    baseline_run_id: anEvaluationId("run", "기준"),
    baseline_started_at: atLocal(12, 2, 14, 10),
    common_query_count: 302,
    baseline_measured_stages: ["vector", "keyword", "fused", "rerank"],
    stages: { rerank: aDelta(0.013, 0.011) },
    evaluation_set_change: null,
    ...overrides,
  };
}

/** 끝난 실행의 질의 하나. 기본은 찾은 질의이고 네 단계 모두 1위다. */
export function aRunQuery(name: string, overrides: Partial<RunQuery> = {}): RunQuery {
  return {
    id: anEvaluationId("query", name),
    evaluation_query_id: anEvaluationId("query", `원본 ${name}`),
    query: name,
    style: "sentence",
    tags: [],
    outcome: "found",
    miss_cause: null,
    first_ranks: { vector: 1, keyword: 1, fused: 1, rerank: 1 },
    evidence: [],
    ...overrides,
  };
}

/** 빠진 정답 후보 하나. `name` 은 후보의 UUID 를 가른다. */
export function aCandidate(
  name: string,
  overrides: Partial<EvaluationCandidate> = {},
): EvaluationCandidate {
  return {
    id: anEvaluationId("run", `후보 ${name}`),
    run_query_id: anEvaluationId("query", name),
    query: name,
    style: "sentence",
    tags: [],
    stage: "rerank",
    rank: 2,
    source: "drive",
    key: "신규 입사자 안내.hwpx",
    document_name: "신규 입사자 안내.hwpx",
    section: ["5. 복리후생", "경조금"],
    text: "본인 결혼은 500,000원을 지급합니다. 30일 안에 신청합니다.",
    document_id: anEvaluationId("document", "신규 입사자 안내.hwpx"),
    target_evidence: [
      {
        kind: "document",
        source: "drive",
        key: "policies/복리후생 안내.docx",
        passage: null,
        page: null,
        document_id: null,
      },
    ],
    added: null,
    ...overrides,
  };
}

/**
 * 끝난 평가 하나. 수는 결과 화면의 그림을 바탕으로 지었다. 리랭크를 재지 않았으면 마지막 단계는 합친 뒤다.
 * `min_score_stage` 를 켜면 최소 점수로 거른 참고 단계가 있다.
 */
export function aFinishedRun({
  min_score_stage = false,
  ...overrides
}: Partial<EvaluationRun> & { readonly min_score_stage?: boolean } = {}): EvaluationRun {
  const rerank = overrides.rerank ?? true;
  const metrics = (hitAt5: number, mrr: number, queries: number, hitAt10 = 0.944) => ({
    ...aStage(hitAt5, mrr),
    queries,
    hit_at_10: hitAt10,
    recall: hitAt5 + 0.006,
    ndcg_at_10: mrr + 0.034,
    expected_document_ratio_at_10: 0.412,
  });
  const last = rerank ? "rerank" : "fused";
  const only = (found: ReturnType<typeof metrics>) => ({ [last]: found });
  const before = {
    vector: metrics(0.781, 0.661, 306),
    keyword: metrics(0.735, 0.607, 306),
    fused: metrics(0.856, 0.724, 306, 289 / 306),
  };
  return aRun("끝", {
    status: "completed",
    progress: { measured: 310, total: 310 },
    started_by: { kind: "schedule", name: "0 3 * * 1" },
    requested_at: atLocal(12, 21, 3, 0),
    started_at: atLocal(12, 21, 3, 0),
    finished_at: atLocal(12, 21, 3, 41),
    settings: {
      ...aRunSettings(),
      chunking: { strategy: "structure_first", max_tokens: 512, overlap_tokens: 64 },
      reranker_enabled: rerank,
      reranker_model: rerank ? "bge-reranker" : null,
      min_score: min_score_stage ? 0.3 : null,
    },
    metrics: {
      stages: {
        ...before,
        ...(rerank ? { rerank: metrics(0.915, 0.792, 306, 289 / 306) } : {}),
        ...(min_score_stage ? { min_score: metrics(0.908, 0.789, 306) } : {}),
      },
      styles: {
        sentence: only(metrics(0.929, 0.812, 184, 176 / 184)),
        keyword: only(metrics(0.893, 0.762, 122, 113 / 122)),
      },
      tags: {
        계약: only(metrics(0.863, 0.731, 51, 46 / 51)),
        휴가: only(metrics(0.976, 0.871, 42, 1)),
      },
      untagged: only(metrics(0.915, 0.801, 118, 111 / 118)),
    },
    query_tags: ["계약", "휴가"],
    missed_by_cause: rerank
      ? { no_matching_chunk: 3, not_in_candidates: 5, lost_in_fusion: 2, lost_in_rerank: 7 }
      : { no_matching_chunk: 3, not_in_candidates: 5, lost_in_fusion: 9 },
    baseline_comparison: aComparison({
      stages: { fused: aDelta(0.007, 0.004), rerank: aDelta(0.013, 0.011) },
    }),
    ...overrides,
  });
}

interface PairOptions {
  readonly set?: string;
  readonly knowledgeBase?: string;
  readonly queries?: number;
}

/** 짝 목록의 한 줄. 기본은 끝난 실행 하나가 있고 기준이 없다. */
export function aPair(
  overrides: Partial<EvaluationPair> = {},
  { set = "개발 문서 질의", knowledgeBase = "개발 문서", queries = 120 }: PairOptions = {},
): EvaluationPair {
  return {
    evaluation_set_id: anEvaluationId("set", set),
    evaluation_set_name: set,
    query_count: queries,
    knowledge_base_id: aKnowledgeBaseId(knowledgeBase),
    knowledge_base_name: knowledgeBase,
    has_baseline: false,
    latest_run: aLatestRun(`${set} 최근`),
    active_run: null,
    schedule: null,
    recent_runs: [],
    baseline_stages: null,
    ...overrides,
  };
}

export function aLatestRun(
  name: string,
  overrides: Partial<NonNullable<EvaluationPair["latest_run"]>> = {},
): NonNullable<EvaluationPair["latest_run"]> {
  return {
    run_id: anEvaluationId("run", name),
    started_at: atLocal(12, 15, 16, 20),
    finished_at: atLocal(12, 15, 16, 58),
    stage: "rerank",
    hit_at_5: 0.883,
    mrr: 0.745,
    baseline_comparison: null,
    ...overrides,
  };
}

export function aPairDetail(
  overrides: Partial<EvaluationPairDetail> = {},
  { set = "사내 규정 질의", knowledgeBase = "전사 지식" }: RunOptions = {},
): EvaluationPairDetail {
  return {
    evaluation_set_id: anEvaluationId("set", set),
    knowledge_base_id: aKnowledgeBaseId(knowledgeBase),
    baseline: null,
    active_runs: [],
    last_duration_seconds_without_rerank: null,
    last_duration_seconds_with_rerank: null,
    schedule: null,
    recent_runs: [],
    ...overrides,
  };
}

export function aBlocker(
  name: string,
  overrides: Partial<EvaluationBlocker> = {},
): EvaluationBlocker {
  return {
    run_id: anEvaluationId("run", name),
    kind: "evaluation",
    evaluation_set_name: "영업 문의 질의",
    status: "running",
    started_at: atLocal(12, 23, 9, 52),
    progress: { measured: 124, total: 310 },
    ...overrides,
  };
}

/** 질의 결과의 조각 하나. 기본은 지금 있는 문서의 조각이고 어느 단계에도 들지 않았다. */
export function aRunHit(name: string, overrides: Partial<RunHit> = {}): RunHit {
  return {
    source: "nas-policies",
    key: `policies/${name}.docx`,
    document_name: `${name}.docx`,
    section: ["제1장 총칙"],
    text: `${name}의 조각 글`,
    document_id: anEvaluationId("document", name),
    stages: {},
    matched_evidence: [],
    ...overrides,
  };
}

/** 질의 하나를 읽은 응답. 기본은 조각이 없는 찾은 질의다. */
export function aRunQueryDetail(
  name: string,
  overrides: Partial<RunQueryDetail> = {},
): RunQueryDetail {
  return { ...aRunQuery(name), hits: [], ...overrides };
}

/** 실행 값에서 지은 비교의 한쪽. */
export function comparedRun(run: EvaluationRun): Comparison["left"] {
  return {
    run_id: run.id,
    evaluation_set_id: run.evaluation_set_id,
    evaluation_set_name: run.evaluation_set_name,
    knowledge_base_id: run.knowledge_base_id,
    knowledge_base_name: run.knowledge_base_name,
    rerank: run.rerank,
    requested_at: run.requested_at,
    started_at: run.started_at,
    is_baseline: run.is_baseline,
    query_count: run.progress.total,
    evaluation_set_modified_at: run.evaluation_set_modified_at,
    settings: run.settings,
  };
}

/** 지표 한 단계의 비교. 적중률@5만 다르게 정하고 나머지는 같은 값에서 짓는다. */
export function aMetricsComparison(left: number, right: number): Comparison["metrics"] & object {
  const before = aStage(left, left - 0.1);
  const after = aStage(right, right - 0.1);
  return {
    left: before,
    right: after,
    difference: {
      hit_at_1: after.hit_at_1 - before.hit_at_1,
      hit_at_3: after.hit_at_3 - before.hit_at_3,
      hit_at_5: after.hit_at_5 - before.hit_at_5,
      hit_at_10: after.hit_at_10 - before.hit_at_10,
      mrr: after.mrr - before.mrr,
      recall: after.recall - before.recall,
      ndcg_at_10: after.ndcg_at_10 - before.ndcg_at_10,
      expected_document_ratio_at_10:
        after.expected_document_ratio_at_10 - before.expected_document_ratio_at_10,
    },
  };
}

export function aRankedQuery(name: string, overrides: Partial<RankedQuery> = {}): RankedQuery {
  return {
    query: name,
    style: "sentence",
    tags: [],
    left_run_query_id: anEvaluationId("query", `왼쪽 ${name}`),
    right_run_query_id: anEvaluationId("query", `오른쪽 ${name}`),
    left_rank: 4,
    right_rank: null,
    ...overrides,
  };
}

/** 비교 화면의 그림(compare)을 바탕으로 지은 응답. 왼쪽과 오른쪽 실행은 가짜 서버가 채운다. */
export function aComparisonResult(overrides: Partial<Comparison> = {}): Comparison {
  const group = (total: number, queries: readonly RankedQuery[] = []) => ({
    total,
    queries: [...queries],
  });
  return {
    left: comparedRun(aFinishedRun()),
    right: comparedRun(aFinishedRun()),
    stage: "rerank",
    comparable_stages: ["vector", "keyword", "fused", "rerank"],
    differences: [
      { condition: "chunking", field: "overlap_tokens", left: 32, right: 64 },
      { condition: "index_version", field: null, left: 2, right: 3 },
      { condition: "evaluation_set", field: null, left: null, right: null },
    ],
    same_conditions: ["knowledge_base", "embedding_model", "reranker", "min_score"],
    query_counts: { common: 302, left_only: 1, right_only: 4, unevaluable: 2 },
    metrics: aMetricsComparison(0.901, 0.914),
    styles: {
      sentence: aMetricsComparison(0.911, 0.928),
      keyword: aMetricsComparison(0.885, 0.893),
    },
    tags: { 계약: aMetricsComparison(0.843, 0.863), 출장비: aMetricsComparison(0.963, 0.926) },
    rank_changes: {
      newly_missed: group(6, [
        aRankedQuery("해외 출장 숙박비 상한은 직급마다 얼마인가요?", { tags: ["출장비", "표"] }),
        aRankedQuery("퇴직연금 중도 인출 조건", { style: "keyword", left_rank: 6 }),
      ]),
      newly_found: group(8, [
        aRankedQuery("재택근무 신청 방법", { left_rank: null, right_rank: 3 }),
      ]),
      moved_down: group(23, [aRankedQuery("연차 이월", { left_rank: 2, right_rank: 7 })]),
      moved_up: group(33, [aRankedQuery("출장 일비", { left_rank: 9, right_rank: 1 })]),
      unchanged: group(232),
    },
    ...overrides,
  };
}

/**
 * 그래프에 드는 실행 하나. `fused` 와 `rerank` 는 그 단계의 적중률@5이고 MRR 은 0.12 낮다. null 이면 그 단계가 없다. 상태를
 * 덮어 값이 없는 실행을 만들면 두 값을 null 로 준다.
 */
export function aTrendRun(
  name: string,
  {
    at = atLocal(12, 21, 3, 0),
    fused = 0.856,
    rerank = 0.915,
    status = "completed",
  }: {
    readonly at?: string;
    readonly fused?: number | null;
    readonly rerank?: number | null;
    readonly status?: EvaluationTrendRun["status"];
  } = {},
): EvaluationTrendRun {
  return {
    run_id: anEvaluationId("run", name),
    status,
    rerank: rerank !== null,
    requested_at: at,
    started_at: status === "not_started" ? null : at,
    stages: {
      ...(fused === null ? {} : { fused: aStage(fused, fused - 0.12) }),
      ...(rerank === null ? {} : { rerank: aStage(rerank, rerank - 0.12) }),
    },
  };
}
