// 검색 평가 화면 시험과 견본이 쓰는 서버 응답의 틀. 생성 타입으로 적어 계약이 바뀌면 컴파일에서 깨진다. UUID 는 이름에서
// 정한다(`anEvaluationId`). 시각은 화면 시간대의 값이라 어느 시간대에서 시험을 돌려도 같은 글이 보인다.

import type {
  EvaluationQuery,
  EvaluationSetDetail,
  Evidence,
  EvidenceKind,
} from "../api/evaluations";
import { aKnowledgeBaseId, anEvaluationId } from "./ids";

/** 화면 시간대의 시각을 서버가 주는 꼴로 쓴다. */
function local(month: number, day: number, hour: number, minute: number): string {
  return new Date(2026, month - 1, day, hour, minute, 0).toISOString();
}

export function aSetDetail(
  name: string,
  overrides: Partial<EvaluationSetDetail> = {},
): EvaluationSetDetail {
  return {
    id: anEvaluationId("set", name),
    name,
    description: "",
    modified_at: local(12, 9, 17, 32),
    created_at: local(12, 1, 9, 0),
    query_count: 0,
    tags: [],
    document_count: 0,
    needs_check: { query_count: 0, problems: [], knowledge_base: null },
    knowledge_bases: [],
    evaluation_runs_to_delete: { count: 0, baseline_count: 0, baseline_started_at: null },
    evaluation_schedules_to_delete: { count: 0, schedule: null },
    evaluation_blockers: [],
    ...overrides,
  };
}

/** 세트의 문서가 지식베이스에 든 수 한 줄. */
export function coverageOf(
  name: string,
  documentCount: number,
): EvaluationSetDetail["knowledge_bases"][number] {
  return {
    id: aKnowledgeBaseId(name),
    name,
    current_version_number: 1,
    reranker_enabled: true,
    reindexing: false,
    document_count: documentCount,
  };
}

interface EvidenceOptions {
  readonly source?: string;
  readonly passage?: string;
  readonly page?: number;
  readonly problem?: Evidence["problem"];
  /** 문서가 지금 없으면 false 다(문서 화면으로 가는 링크가 없다). */
  readonly present?: boolean;
}

export function anEvidence(
  kind: EvidenceKind,
  key: string,
  { source = "nas-policies", passage, page, problem = null, present = true }: EvidenceOptions = {},
): Evidence {
  return {
    kind,
    source,
    key,
    passage: kind === "passage" ? (passage ?? "글귀") : null,
    page: kind === "page" ? (page ?? 1) : null,
    document_id: present ? anEvaluationId("document", `${source}/${key}`) : null,
    problem,
  };
}

export function aQuery(text: string, overrides: Partial<EvaluationQuery> = {}): EvaluationQuery {
  return {
    id: anEvaluationId("query", text),
    query: text,
    style: "sentence",
    style_auto: false,
    tags: [],
    evidence: [anEvidence("document", "policies/a.pdf")],
    ...overrides,
  };
}
