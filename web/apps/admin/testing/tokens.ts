// 토큰 화면 시험과 견본이 쓰는 서버 응답의 틀. 생성 타입으로 적어 계약이 바뀌면 컴파일에서 깨진다. 기본값은 만료 없는 reader
// 토큰 하나(지식베이스 전부)이고 시험이 필요한 칸만 덮는다.

import type { components } from "@rag-engine/api-client";
import type { IssuedToken, ScopedKnowledgeBase, Token } from "../api/tokens";
import { aKnowledgeBaseId } from "./ids";

let serial = 0;

/** 시험마다 겹치지 않는 id 를 만든다. */
function nextId(): string {
  serial += 1;
  return `0190f2c1-0000-7000-8000-${String(serial).padStart(12, "0")}`;
}

export function aToken(overrides: Partial<Token> = {}): Token {
  return {
    id: nextId(),
    name: "claude-desktop-team",
    role: "reader",
    knowledge_bases: [],
    expires_at: null,
    revoked_at: null,
    created_at: new Date(2026, 10, 6, 13, 20).toISOString(),
    ...overrides,
  };
}

/** 시험이 쓰는 토큰 원문. 서버의 원문 꼴(`rag_` 와 43자의 URL 안전 글자)이다. */
export const RAW_TOKEN = "rag_Jk9mQx2vP7tL0wZ4nB8cD1eF3gH5iK6lM7oP9qR2sTu";

/** 발급 응답. 원문(`token`)이 한 번 실린다. */
export function anIssued(overrides: Partial<IssuedToken> = {}): IssuedToken {
  return { ...aToken(), token: RAW_TOKEN, ...overrides };
}

/** 지식베이스 목록 응답의 한 칸. 화면은 이름과 UUID 와 기본 표지만 쓰므로 나머지는 비운 값이다. */
export function aKnowledgeBase(name: string): components["schemas"]["KnowledgeBaseResponse"] {
  return {
    id: aKnowledgeBaseId(name),
    name,
    is_default: name === "default",
    description: "",
    document_count: 0,
    chunk_count: 0,
    current_index_version: null,
    reindex_needed: false,
    reindex_reasons: [],
    building: null,
    last_reindex: null,
    groups: [],
    search_blocked: false,
    llm_export_allowed: false,
  };
}

/** 토큰 범위의 지식베이스 하나. 이름이 있으면 살아 있는 것이다. */
export function aScope(name: string): ScopedKnowledgeBase {
  return { id: aKnowledgeBaseId(name), name };
}

/** 토큰 범위에 UUID 만 남은 삭제된 지식베이스 하나. */
export function aDeletedScope(id: string): ScopedKnowledgeBase {
  return { id, name: null };
}
