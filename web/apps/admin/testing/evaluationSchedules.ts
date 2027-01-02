// 평가 일정과 "확인 필요" 항목의 서버 응답 틀. 생성 타입으로 적어 계약이 바뀌면 컴파일에서 깨진다. 값은 그려 둔 보드
// pair, pair-drop, eval-round-failed 의 것이다.

import type { EvaluationAttention, EvaluationSchedule } from "../api/evaluations/schedules";
import { atLocal } from "./evaluationRuns";
import { aKnowledgeBaseId, anEvaluationId } from "./ids";

interface PairNames {
  readonly set?: string;
  readonly knowledgeBase?: string;
}

/** 매주 월요일 03:00 에 리랭크까지 재는 켜진 일정 하나. */
export function aSchedule(
  overrides: Partial<EvaluationSchedule> = {},
  { set = "사내 규정 질의", knowledgeBase = "전사 지식" }: PairNames = {},
): EvaluationSchedule {
  return {
    id: anEvaluationId("run", `일정 ${set} ${knowledgeBase}`),
    evaluation_set_id: anEvaluationId("set", set),
    knowledge_base_id: aKnowledgeBaseId(knowledgeBase),
    schedule: "0 3 * * 1",
    rerank: true,
    judge: false,
    enabled: true,
    next_run_at: atLocal(12, 28, 3, 0),
    drop_threshold: 0.02,
    ...overrides,
  };
}

/** 떨어짐 항목 하나(보드 eval 의 영업 문의 질의). */
export function aDropItem(
  overrides: Partial<NonNullable<EvaluationAttention["drop"]>> = {},
  { set = "영업 문의 질의", knowledgeBase = "영업 지원" }: PairNames = {},
): EvaluationAttention {
  return {
    kind: "drop",
    evaluation_set_id: anEvaluationId("set", set),
    evaluation_set_name: set,
    knowledge_base_id: aKnowledgeBaseId(knowledgeBase),
    knowledge_base_name: knowledgeBase,
    run_id: anEvaluationId("run", `떨어진 ${set}`),
    requested_at: atLocal(12, 23, 4, 0),
    started_at: atLocal(12, 23, 4, 0),
    finished_at: atLocal(12, 23, 4, 20),
    drop: {
      baseline_run_id: anEvaluationId("run", `기준 ${set}`),
      stage: "fused",
      hit_at_5: { baseline: 0.854, current: 0.805 },
      mrr: { baseline: 0.712, current: 0.668 },
      drop_threshold: 0.02,
      ...overrides,
    },
    failure: null,
  };
}

/** 실패 항목 하나(보드 eval-round-failed). */
export function aFailureItem(
  overrides: Partial<NonNullable<EvaluationAttention["failure"]>> = {},
  { set = "영업 문의 질의", knowledgeBase = "영업 지원" }: PairNames = {},
): EvaluationAttention {
  return {
    kind: "failure",
    evaluation_set_id: anEvaluationId("set", set),
    evaluation_set_name: set,
    knowledge_base_id: aKnowledgeBaseId(knowledgeBase),
    knowledge_base_name: knowledgeBase,
    run_id: anEvaluationId("run", `실패한 ${set}`),
    requested_at: atLocal(12, 23, 4, 0),
    started_at: atLocal(12, 23, 4, 0),
    finished_at: atLocal(12, 23, 4, 9),
    drop: null,
    failure: {
      code: "embedding_unavailable",
      progress: { measured: 31, total: 84 },
      ...overrides,
    },
  };
}
