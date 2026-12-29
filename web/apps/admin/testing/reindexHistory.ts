// 마지막 재색인과 재색인 기록을 시험과 견본이 짓는 틀(qdrant-search 티켓 03). 생성 타입으로 적어 계약이 바뀌면 컴파일에서
// 깨진다. 견본(Storybook)은 브라우저에서 돌므로 `msw` 를 가져오지 않는다.

import type { IndexVersion, LastReindex } from "../api/knowledgeBases";

const STARTED = "2026-12-23T22:50:00Z";
const FINISHED = "2026-12-24T01:05:00Z";

/** 마지막으로 끝난 재색인. 처음 값은 번호 2가 모두 성공해 새 색인으로 바뀐 것이다. */
export function aLastReindex(overrides: Partial<LastReindex> = {}): LastReindex {
  return {
    number: 2,
    started_at: STARTED,
    finished_at: FINISHED,
    outcome: "switched",
    failed_searchable: 0,
    failed_missing: 0,
    top_failure_code: null,
    ...overrides,
  };
}

/** 색인 버전 하나. 처음 값은 청킹 설정의 조각 최대 크기를 바꿔 재색인해 모두 성공한 물러난 버전이다. */
export function anIndexVersion(
  number: number,
  overrides: Partial<IndexVersion> = {},
): IndexVersion {
  return {
    id: `0190f2c1-0000-7000-8000-0000000001${String(number).padStart(2, "0")}`,
    number,
    status: "retired",
    schema_version: 1,
    embedding_endpoint: "http://tei:80",
    embedding_model: "BAAI/bge-m3",
    embedding_dimensions: 1024,
    chunking: { strategy: "structure_first", max_tokens: 512, overlap_tokens: 64 },
    chunking_hash: "c0ffee",
    tokenizer_version: "1",
    created_at: STARTED,
    retired_at: null,
    reindex_reasons: ["chunking_settings_changed"],
    changed_chunking: ["max_tokens"],
    finished_at: FINISHED,
    outcome: "switched",
    failed_searchable: 0,
    failed_missing: 0,
    top_failure_code: null,
    ...overrides,
  };
}
