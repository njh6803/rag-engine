// 평가 실행과 짝의 서버 응답 틀. 생성 타입으로 적어 계약이 바뀌면 컴파일에서 깨진다. 시각은 화면 시간대의 값이다.

import type {
  EvaluationBlocker,
  EvaluationPair,
  EvaluationPairDetail,
  EvaluationRun,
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
