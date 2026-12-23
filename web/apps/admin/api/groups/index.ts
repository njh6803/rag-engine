// 그룹 화면이 서버의 그룹 관리 API를 부르는 자리(group-kb 명세 "관리 API", 티켓 05). 요청 함수는 성공하면 값을 돌려주고
// 실패하면 `RequestFailure` 를 던진다(응답을 받지 못한 것도 포함). 클라이언트는 부를 때 만들어지므로 이 함수들은 SWR 의 읽기
// 함수나 이벤트 처리기에서만 부른다.
//
// 그룹을 삭제할 때 문서나 원천이 남아 있으면 서버가 409 `group_not_empty` 로 답하고 본문에 남은 것의 수 넷과 날짜를 싣는다.
// 그 수는 `GroupNotEmptyFailure` 가 들고 가서 화면이 삭제 거부 창에 보인다.

import type { components } from "@rag-engine/api-client";
import { failureOf, RequestFailure, unreachable } from "../failure";
import { adminClient } from "../session";

/** 그룹 목록의 한 줄. 든 지식베이스와 문서·원천의 수를 싣는다. */
export type Group = components["schemas"]["GroupResponse"];
/** 그룹 하나. 삭제 창이 쓰는 수(임시 삭제한 문서, 보관 중인 원천)와 보관 기간이 끝나는 때를 더 싣는다. */
export type GroupDetail = components["schemas"]["GroupDetailResponse"];

/** 이름과 설명. 생성과 수정의 칸이다. */
export interface GroupFields {
  readonly name: string;
  readonly description: string;
}

/** 삭제를 거부당했을 때 남아 있던 것. 임시 삭제한 문서와 보관 중인 원천은 보관 기간이 끝나야 사라진다. */
export interface GroupRemaining {
  readonly documentCount: number;
  readonly deletedDocumentCount: number;
  readonly sourceCount: number;
  readonly deletedSourceCount: number;
  /** 보관 기간이 가장 늦게 끝나는 때(ISO 글). 없으면 null 이다. */
  readonly retentionEndsAt: string | null;
}

/** 지울 수 없는 그룹이 남은 것을 얼마나 가졌는지. 삭제 거부 창과 확인 창이 같은 모양으로 쓴다. */
export function remainingOf(group: GroupDetail): GroupRemaining {
  return {
    documentCount: group.document_count,
    deletedDocumentCount: group.deleted_document_count,
    sourceCount: group.source_count,
    deletedSourceCount: group.deleted_source_count,
    retentionEndsAt: group.retention_ends_at,
  };
}

/** 남은 것이 하나라도 있는가. */
export function hasRemaining(remaining: GroupRemaining): boolean {
  return (
    remaining.documentCount > 0 ||
    remaining.deletedDocumentCount > 0 ||
    remaining.sourceCount > 0 ||
    remaining.deletedSourceCount > 0
  );
}

/** 삭제가 409 `group_not_empty` 로 거부됐다. 남은 것의 수는 응답 본문에서 읽는다. */
export class GroupNotEmptyFailure extends RequestFailure {
  readonly remaining: GroupRemaining;

  constructor(failure: RequestFailure, remaining: GroupRemaining) {
    super(failure.status, failure.problem);
    this.name = "GroupNotEmptyFailure";
    this.remaining = remaining;
  }
}

function count(body: object, key: string): number | null {
  if (!(key in body)) {
    return null;
  }
  const value: unknown = Reflect.get(body, key);
  return typeof value === "number" ? value : null;
}

/** 거부 본문에서 남은 것을 읽는다. 수 넷이 모두 숫자가 아니면 null 이다(그러면 일반 실패로 다룬다). */
function remainingIn(body: unknown): GroupRemaining | null {
  if (typeof body !== "object" || body === null) {
    return null;
  }
  const documents = count(body, "document_count");
  const deletedDocuments = count(body, "deleted_document_count");
  const sources = count(body, "source_count");
  const deletedSources = count(body, "deleted_source_count");
  if (
    documents === null ||
    deletedDocuments === null ||
    sources === null ||
    deletedSources === null
  ) {
    return null;
  }
  const ends: unknown = "retention_ends_at" in body ? Reflect.get(body, "retention_ends_at") : null;
  return {
    documentCount: documents,
    deletedDocumentCount: deletedDocuments,
    sourceCount: sources,
    deletedSourceCount: deletedSources,
    retentionEndsAt: typeof ends === "string" ? ends : null,
  };
}

/** 그룹 목록. 서버가 이름 순으로 준 차례 그대로 쓴다. */
export async function readGroups(): Promise<readonly Group[]> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/groups")
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data.groups;
}

/** 그룹 하나(`GET /api/v1/admin/groups/{group_id}`). 없는 그룹이면 404 `group_not_found` 다. */
export async function readGroup(id: string): Promise<GroupDetail> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/groups/{group_id}", { params: { path: { group_id: id } } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** 그룹을 만든다(201). 이름이 겹치면 409 `group_name_taken`, 규칙에 어긋나면 422 다. */
export async function createGroup(fields: GroupFields): Promise<GroupDetail> {
  const { data, error, response } = await adminClient()
    .POST("/api/v1/admin/groups", { body: { name: fields.name, description: fields.description } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/**
 * 그룹의 이름과 설명을 고친다(200). 고친 칸만 보낸다. 다른 운영자가 그사이 고친 다른 칸을 덮어쓰지 않게 하려는 것이다.
 */
export async function updateGroup(id: string, changes: Partial<GroupFields>): Promise<GroupDetail> {
  const { data, error, response } = await adminClient()
    .PATCH("/api/v1/admin/groups/{group_id}", {
      params: { path: { group_id: id } },
      body: changes,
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
 * 그룹을 삭제한다(204). 문서나 원천이 남았으면 `GroupNotEmptyFailure` 를, 기본 그룹이면 `group_protected` 실패를 던진다.
 */
export async function deleteGroup(id: string): Promise<void> {
  const { error, response } = await adminClient()
    .DELETE("/api/v1/admin/groups/{group_id}", { params: { path: { group_id: id } } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (response.status === 204) {
    return;
  }
  const failure = failureOf(response.status, error);
  const remaining = failure.problem?.code === "group_not_empty" ? remainingIn(error) : null;
  throw remaining === null ? failure : new GroupNotEmptyFailure(failure, remaining);
}
