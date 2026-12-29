// 지식베이스 화면이 서버의 지식베이스 관리 API를 부르는 자리(group-kb 명세 "관리 API", 티켓 06). 요청 함수는 성공하면 값을 돌려주고
// 실패하면 `RequestFailure` 를 던진다(응답을 받지 못한 것도 포함). 클라이언트는 부를 때 만들어지므로 이 함수들은 SWR 의 읽기
// 함수나 이벤트 처리기에서만 부른다. 지식베이스는 이름이 아니라 UUID 로 가리킨다(ADR 0030).

import type { components } from "@rag-engine/api-client";
import { failureOf, unreachable } from "../failure";
import { adminClient } from "../session";

/** 지식베이스 목록의 한 줄. 든 그룹과 현재 버전, 재색인이 필요한지와 까닭, 만드는 중인 버전의 진행, 검색이 멈췄는지를 싣는다. */
export type KnowledgeBaseSummary = components["schemas"]["KnowledgeBaseResponse"];
/** 지식베이스 하나. 목록의 한 줄에 지금 설정과 색인 버전 기록, 설치가 정하는 값을 더 싣는다. */
export type KnowledgeBaseDetail = components["schemas"]["KnowledgeBaseDetailResponse"];
/** 지식베이스에 든 그룹 하나. 문서와 조각의 수는 그 그룹만의 수다. */
export type KnowledgeBaseGroup = components["schemas"]["KnowledgeBaseGroupResponse"];
/** 지식베이스의 지금 설정. 다음 재색인이 새 버전에 적는 값이다. */
export type KnowledgeBaseSettings = components["schemas"]["KnowledgeBaseSettingsResponse"];
/** 색인 버전 하나. */
export type IndexVersion = components["schemas"]["IndexVersionResponse"];
/** 마지막으로 끝난 재색인. 재색인한 적이 없으면 목록과 하나의 응답에서 `null` 이다. */
export type LastReindex = NonNullable<KnowledgeBaseSummary["last_reindex"]>;
/** 설치가 정하는 값(임베딩 모델, 리랭커 서버, 청킹의 처음 값과 고를 전략). */
export type Installation = components["schemas"]["InstallationResponse"];
/** 지식베이스를 생성하는 요청의 본문. */
export type CreateKnowledgeBaseBody = components["schemas"]["CreateKnowledgeBaseRequest"];
/** 지식베이스의 이름과 설정을 고치는 요청의 본문. 적은 칸만 고친다(`min_score` 는 null 이면 비운다). */
export type UpdateKnowledgeBaseBody = components["schemas"]["UpdateKnowledgeBaseRequest"];
/** 재색인이 필요한 까닭. */
export type ReindexReason = KnowledgeBaseSummary["reindex_reasons"][number];

/** 지식베이스 목록과 설치가 정하는 값. */
export interface KnowledgeBaseList {
  readonly knowledgeBases: readonly KnowledgeBaseSummary[];
  readonly installation: Installation;
}

/** 지식베이스 목록. 서버가 이름 순으로 준 차례 그대로 쓴다. 설치가 정하는 값이 함께 온다. */
export async function readKnowledgeBaseList(): Promise<KnowledgeBaseList> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/knowledge-bases")
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return { knowledgeBases: data.knowledge_bases, installation: data.installation };
}

/** 지식베이스 하나(`GET /api/v1/admin/knowledge-bases/{knowledge_base_id}`). 없는 지식베이스면 404 `knowledge_base_not_found` 다. */
export async function readKnowledgeBase(id: string): Promise<KnowledgeBaseDetail> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/knowledge-bases/{knowledge_base_id}", {
      params: { path: { knowledge_base_id: id } },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/**
 * 지식베이스를 생성한다(201). 이름이 겹치면 409 `knowledge_base_name_taken`, 값이 범위를 벗어나면 422 `validation_error`, 리랭커
 * 규칙에 어긋나면 422 `min_score_requires_reranker` 나 `reranker_not_installed`, 넣을 그룹이 없으면 404 `group_not_found` 다.
 */
export async function createKnowledgeBase(
  body: CreateKnowledgeBaseBody,
): Promise<KnowledgeBaseDetail> {
  const { data, error, response } = await adminClient()
    .POST("/api/v1/admin/knowledge-bases", { body })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/**
 * 지식베이스의 이름과 설정을 고친다(`PATCH`, 200). 본문에 적은 칸만 고치므로 다른 운영자가 그사이 고친 다른 칸을 덮어쓰지 않는다.
 * 돌려주는 값은 고친 뒤의 지식베이스 하나(재색인 필요 여부와 검색이 멈췄는지까지)다. 이름이 겹치면 409
 * `knowledge_base_name_taken`, 값이 범위를 벗어나면 422 `validation_error`, 리랭커 규칙에 어긋나면 422
 * `min_score_requires_reranker` 나 `reranker_not_installed`, 없는 지식베이스면 404 `knowledge_base_not_found` 다.
 */
export async function updateKnowledgeBase(
  knowledgeBaseId: string,
  body: UpdateKnowledgeBaseBody,
): Promise<KnowledgeBaseDetail> {
  const { data, error, response } = await adminClient()
    .PATCH("/api/v1/admin/knowledge-bases/{knowledge_base_id}", {
      params: { path: { knowledge_base_id: knowledgeBaseId } },
      body,
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/**
 * 지식베이스에 그룹을 넣는다(204, 본문 없음). 이미 든 그룹을 다시 넣어도 204 다. 넣은 그룹의 문서는 서버가 뒤에서 색인한다. 그
 * UUID 의 지식베이스가 없으면 404 `knowledge_base_not_found`, 그룹이 없으면 404 `group_not_found` 를 던진다.
 */
export async function addKnowledgeBaseGroup(
  knowledgeBaseId: string,
  groupId: string,
): Promise<void> {
  const { error, response } = await adminClient()
    .PUT("/api/v1/admin/knowledge-bases/{knowledge_base_id}/groups/{group_id}", {
      params: { path: { knowledge_base_id: knowledgeBaseId, group_id: groupId } },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (!response.ok) {
    throw failureOf(response.status, error);
  }
}

/**
 * 지식베이스에서 그룹을 뺀다(`DELETE`, 204, 본문 없음). 들지 않은 그룹을 빼도 204 다. 뺀 그룹의 조각은 요청이 끝난 순간부터 이
 * 지식베이스의 검색에 나오지 않고, 자리는 서버가 뒤에서 비운다. 그 UUID 의 지식베이스가 없으면 404 `knowledge_base_not_found`
 * 를 던진다.
 */
export async function removeKnowledgeBaseGroup(
  knowledgeBaseId: string,
  groupId: string,
): Promise<void> {
  const { error, response } = await adminClient()
    .DELETE("/api/v1/admin/knowledge-bases/{knowledge_base_id}/groups/{group_id}", {
      params: { path: { knowledge_base_id: knowledgeBaseId, group_id: groupId } },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (!response.ok) {
    throw failureOf(response.status, error);
  }
}

/**
 * 지식베이스를 삭제한다(`DELETE`, 204, 본문 없음). 되돌릴 수 없다. 요청이 끝난 순간부터 그 UUID 의 검색과 조회가 없는 지식베이스가
 * 되고, 조각이 차지한 자리는 서버가 뒤에서 비운다. 기본 지식베이스면 409 `knowledge_base_protected`, 없는 지식베이스면 404
 * `knowledge_base_not_found` 를 던진다.
 */
export async function deleteKnowledgeBase(knowledgeBaseId: string): Promise<void> {
  const { error, response } = await adminClient()
    .DELETE("/api/v1/admin/knowledge-bases/{knowledge_base_id}", {
      params: { path: { knowledge_base_id: knowledgeBaseId } },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (!response.ok) {
    throw failureOf(response.status, error);
  }
}

/**
 * 지식베이스의 재색인을 시작한다. 지식베이스는 이름이 아니라 UUID(`id`)로 가리킨다. 서버가 새 색인 버전을 만들고 문서마다 작업을
 * 넣은 뒤 202 로 답한다. 만드는 중인 버전이 이미 있으면 409 `reindex_in_progress` 를 던진다.
 */
export async function startReindex(knowledgeBaseId: string): Promise<void> {
  const { error, response } = await adminClient()
    .POST("/api/v1/admin/knowledge-bases/{knowledge_base_id}/reindex", {
      params: { path: { knowledge_base_id: knowledgeBaseId } },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (!response.ok) {
    throw failureOf(response.status, error);
  }
}
