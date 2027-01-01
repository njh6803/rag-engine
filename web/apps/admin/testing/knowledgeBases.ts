// 지식베이스 화면 시험과 견본이 쓰는 서버 응답의 틀(group-kb 티켓 06). 생성 타입으로 적어 계약이 바뀌면 컴파일에서 깨진다. UUID 는
// 이름에서 정한다(`aKnowledgeBaseId`). 지식베이스 목록의 한 줄은 대시보드의 틀(`aKnowledgeBase`)을 그대로 쓰고, 이 파일은 그 위에
// 지식베이스 하나의 응답과 설치가 정하는 값, 든 그룹을 더한다. 견본(Storybook)은 브라우저에서 도므로 이 파일은 `msw` 를 가져오지
// 않는다. 가짜 서버는 `knowledgeBaseServer.ts` 에 있다.

import type {
  Installation,
  KnowledgeBaseDetail,
  KnowledgeBaseGroup,
  KnowledgeBaseSummary,
} from "../api/knowledgeBases";
import { aKnowledgeBase } from "./dashboard";
import { aGroupId } from "./ids";

/** 설치가 정하는 값. 처음 값은 리랭커 서버가 있는 설치(임베딩 `BAAI/bge-m3`, 리랭커 `BAAI/bge-reranker-v2-m3`)다. */
export function anInstallation(overrides: Partial<Installation> = {}): Installation {
  return {
    embedding_model: "BAAI/bge-m3",
    embedding_dimensions: 1024,
    reranker_installed: true,
    reranker_model: "BAAI/bge-reranker-v2-m3",
    default_chunking: { strategy: "structure_first", max_tokens: 512, overlap_tokens: 64 },
    chunking_strategies: ["structure_first"],
    ...overrides,
  };
}

/** 리랭커 서버가 없는 설치. 생성 창의 "리랭커 사용" 스위치가 꺼진 채 눌리지 않는다. */
export function anInstallationWithoutReranker(): Installation {
  return anInstallation({ reranker_installed: false, reranker_model: null });
}

/** 지식베이스에 든 그룹 하나. UUID 는 이름에서 정한다(`aGroupId`). */
export function aKnowledgeBaseGroup(
  name: string,
  overrides: Partial<KnowledgeBaseGroup> = {},
): KnowledgeBaseGroup {
  return {
    id: aGroupId(name),
    name,
    is_default: false,
    document_count: 0,
    chunk_count: 0,
    ...overrides,
  };
}

/**
 * 지식베이스 하나의 응답. 목록의 한 줄(`aKnowledgeBase`)에 지금 설정과 색인 버전 기록, 설치가 정하는 값을 더한다. 지금 설정은 현재
 * 버전의 청킹과 같아 재색인이 필요하지 않은 지식베이스다. 넘긴 칸만 바뀐다.
 */
export function aKnowledgeBaseDetail(
  name: string,
  overrides: Partial<KnowledgeBaseDetail> = {},
): KnowledgeBaseDetail {
  const summary: KnowledgeBaseSummary = aKnowledgeBase({ name });
  const version = summary.current_index_version;
  return {
    ...summary,
    settings: {
      embedding_endpoint: "http://tei:80",
      embedding_model: "BAAI/bge-m3",
      embedding_dimensions: 1024,
      reranker_endpoint: "http://reranker:80",
      reranker_model: "BAAI/bge-reranker-v2-m3",
      chunking: version?.chunking ?? {
        strategy: "structure_first",
        max_tokens: 512,
        overlap_tokens: 64,
      },
      reranker_enabled: true,
      min_score: null,
    },
    index_versions: version === null ? [] : [version],
    reader_token_count: 0,
    reindex_misses: { searchable: 0, missing: 0, missing_by_model: 0 },
    search_copy: { state: "ready", total_chunks: 18902, filled_chunks: 18902 },
    installation: anInstallation(),
    evaluation_runs_to_delete: { count: 0, baseline_count: 0, baseline_started_at: null },
    evaluation_schedules_to_delete: { count: 0, schedule: null },
    evaluation_blockers: [],
    ...overrides,
  };
}

/** 지식베이스 하나의 응답에서 목록의 한 줄을 뽑는다. 목록은 설정과 버전 기록과 설치의 값을 싣지 않는다. */
export function summaryOf(detail: KnowledgeBaseDetail): KnowledgeBaseSummary {
  return {
    id: detail.id,
    name: detail.name,
    description: detail.description,
    is_default: detail.is_default,
    document_count: detail.document_count,
    chunk_count: detail.chunk_count,
    current_index_version: detail.current_index_version,
    reindex_needed: detail.reindex_needed,
    reindex_reasons: detail.reindex_reasons,
    building: detail.building,
    groups: detail.groups,
    search_blocked: detail.search_blocked,
    llm_export_allowed: detail.llm_export_allowed,
    last_reindex: detail.last_reindex,
  };
}
