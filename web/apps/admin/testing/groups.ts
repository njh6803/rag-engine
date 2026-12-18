// 그룹 화면 시험과 견본이 쓰는 서버 응답의 틀. 생성 타입으로 적어 계약이 바뀌면 컴파일에서 깨진다. UUID 는 이름에서 정한다
// (`aGroupId`). 기본값은 어느 지식베이스에도 들지 않았고 문서와 원천이 없는 그룹이고, 시험이 필요한 칸만 덮는다.

import type { Group, GroupDetail } from "../api/groups";
import { aGroupId, aKnowledgeBaseId } from "./ids";

export function aGroup(name: string, overrides: Partial<Group> = {}): Group {
  return {
    id: aGroupId(name),
    name,
    description: "",
    is_default: false,
    knowledge_bases: [],
    document_count: 0,
    source_count: 0,
    ...overrides,
  };
}

/** 그룹이 든 지식베이스. UUID 는 이름에서 정한다(`aKnowledgeBaseId`). */
export function inKnowledgeBases(...names: readonly string[]): Group["knowledge_bases"] {
  return names.map((name) => ({ id: aKnowledgeBaseId(name), name }));
}

/** 그룹 하나의 응답. 삭제 창이 쓰는 수와 보관 기간이 끝나는 때를 더 싣는다. */
export function aGroupDetail(name: string, overrides: Partial<GroupDetail> = {}): GroupDetail {
  return {
    ...aGroup(name),
    deleted_document_count: 0,
    deleted_source_count: 0,
    retention_ends_at: null,
    ...overrides,
  };
}
