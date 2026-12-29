// 검색 평가 화면이 서버의 평가 세트 관리 API를 부르는 자리(eval-screen 명세 "관리 API", 티켓 07). 요청 함수는 성공하면 값을
// 돌려주고 실패하면 `RequestFailure` 를 던진다(응답을 받지 못한 것도 포함). 클라이언트는 부를 때 만들어지므로 이 함수들은 SWR 의
// 읽기 함수나 이벤트 처리기에서만 부른다.
//
// 질의의 저장이 새 기대 근거 때문에 거절되면(422) 본문의 `evidence_index` 가 어느 것인지 싣는다. `EvidenceRefusedFailure` 가 그
// 자리를 들고 가서 화면이 그 기대 근거의 칸에 알린다.

import type { components } from "@rag-engine/api-client";
import { failureOf, RequestFailure, unreachable } from "../failure";
import { adminClient } from "../session";

export type EvaluationSet = components["schemas"]["EvaluationSetResponse"];
/** 평가 세트 목록의 한 줄. 질의의 수, 확인 필요한 질의의 수, 돌린 지식베이스를 싣는다. */
export type EvaluationSetRow = components["schemas"]["EvaluationSetSummaryResponse"];
/** 평가 세트 하나. 확인 필요의 까닭마다의 수, 쓰인 꼬리표, 지식베이스마다 든 문서 수를 더 싣는다. */
export type EvaluationSetDetail = components["schemas"]["EvaluationSetDetailResponse"];
export type NeedsCheck = components["schemas"]["NeedsCheckResponse"];
export type Coverage = components["schemas"]["KnowledgeBaseCoverageResponse"];
export type EvaluationQuery = components["schemas"]["EvaluationQueryResponse"];
export type Evidence = components["schemas"]["EvidenceResponse"];
export type EvidenceKind = components["schemas"]["EvidenceKind"];
export type EvidenceProblem = components["schemas"]["EvidenceProblem"];
export type QueryStyle = components["schemas"]["QueryStyle"];
export type QueryBody = components["schemas"]["EvaluationQueryRequest"];
export type EvidenceBody = QueryBody["evidence"][number];

/** 평가 세트의 이름과 설명. 생성과 수정의 칸이다. */
export interface SetFields {
  readonly name: string;
  readonly description: string;
}

/** 질의의 목록을 거르는 조건. */
export interface QueryFilter {
  readonly style: QueryStyle | null;
  readonly tag: string | null;
  readonly untagged: boolean;
  readonly kind: EvidenceKind | null;
  readonly needsCheck: boolean;
}

/** 목록을 "더 보기" 로 읽는 한 쪽의 줄 수. */
export const PAGE_SIZE = 50;

/** "더 보기" 로 읽은 쪽들까지의 줄. */
export interface Pages<T> {
  readonly rows: readonly T[];
  /** 읽지 않은 줄이 더 있는가. */
  readonly hasMore: boolean;
}

/** 저장이 새 기대 근거 때문에 거절됐다. 어느 기대 근거인지(요청에 적은 자리, 0부터)를 든다. */
export class EvidenceRefusedFailure extends RequestFailure {
  readonly evidenceIndex: number;

  constructor(failure: RequestFailure, evidenceIndex: number) {
    super(failure.status, failure.problem);
    this.name = "EvidenceRefusedFailure";
    this.evidenceIndex = evidenceIndex;
  }
}

/** 질의의 저장이 거절된 응답. 본문에 기대 근거의 자리가 있으면 그것을 든 실패다. */
function refused(status: number, body: unknown): RequestFailure {
  const failure = failureOf(status, body);
  if (typeof body === "object" && body !== null && "evidence_index" in body) {
    const index: unknown = body.evidence_index;
    if (typeof index === "number") {
      return new EvidenceRefusedFailure(failure, index);
    }
  }
  return failure;
}

/** 평가 세트의 첫 줄부터 `pages` 쪽까지. 서버가 준 차례(최근에 만든 것부터) 그대로 쓴다. */
export async function readEvaluationSets(
  pages: number,
): Promise<Pages<EvaluationSetRow> & { readonly total: number }> {
  const rows: EvaluationSetRow[] = [];
  let total = 0;
  for (let page = 0; page < pages; page += 1) {
    const after = rows.at(-1)?.id;
    const { data, error, response } = await adminClient()
      .GET("/api/v1/admin/evaluation-sets", {
        params: { query: { limit: PAGE_SIZE, ...(after === undefined ? {} : { after }) } },
      })
      .catch((cause: unknown) => {
        throw unreachable(cause);
      });
    if (data === undefined) {
      throw failureOf(response.status, error);
    }
    rows.push(...data.evaluation_sets);
    total = data.total;
    if (data.evaluation_sets.length < PAGE_SIZE) {
      break;
    }
  }
  return { rows, total, hasMore: rows.length < total };
}

/** 평가 세트 하나. 없으면 404 `evaluation_set_not_found` 다. */
export async function readEvaluationSet(id: string): Promise<EvaluationSetDetail> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/evaluation-sets/{set_id}", { params: { path: { set_id: id } } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** 평가 세트를 만든다(201). 이름이 겹치면 409 `evaluation_set_name_taken` 이다. */
export async function createEvaluationSet(fields: SetFields): Promise<EvaluationSet> {
  const { data, error, response } = await adminClient()
    .POST("/api/v1/admin/evaluation-sets", {
      body: { name: fields.name, description: fields.description },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** 평가 세트의 이름과 설명을 고친다. 고친 칸만 보낸다. */
export async function updateEvaluationSet(
  id: string,
  changes: Partial<SetFields>,
): Promise<EvaluationSet> {
  const { data, error, response } = await adminClient()
    .PATCH("/api/v1/admin/evaluation-sets/{set_id}", {
      params: { path: { set_id: id } },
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

/** 평가 세트를 삭제한다(204). */
export async function deleteEvaluationSet(id: string): Promise<void> {
  const { error, response } = await adminClient()
    .DELETE("/api/v1/admin/evaluation-sets/{set_id}", { params: { path: { set_id: id } } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (response.status !== 204) {
    throw failureOf(response.status, error);
  }
}

async function readQueryPage(
  setId: string,
  filter: QueryFilter,
  after: string | undefined,
  limit: number,
): Promise<readonly EvaluationQuery[]> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/evaluation-sets/{set_id}/queries", {
      params: {
        path: { set_id: setId },
        query: {
          ...(filter.style === null ? {} : { style: filter.style }),
          ...(filter.tag === null ? {} : { tag: filter.tag }),
          ...(filter.untagged ? { untagged: true } : {}),
          ...(filter.kind === null ? {} : { evidence_kind: filter.kind }),
          ...(filter.needsCheck ? { needs_check: true } : {}),
          ...(after === undefined ? {} : { after }),
          limit,
        },
      },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data.evaluation_queries;
}

/** 거른 질의의 첫 줄부터 `pages` 쪽까지. 마지막 쪽은 한 줄을 더 읽어 남은 것이 있는지 안다. */
export async function readEvaluationQueries(
  setId: string,
  filter: QueryFilter,
  pages: number,
): Promise<Pages<EvaluationQuery>> {
  const rows: EvaluationQuery[] = [];
  for (let page = 1; ; page += 1) {
    const last = page >= pages;
    const found = await readQueryPage(
      setId,
      filter,
      rows.at(-1)?.id,
      last ? PAGE_SIZE + 1 : PAGE_SIZE,
    );
    rows.push(...found.slice(0, PAGE_SIZE));
    if (last || found.length < PAGE_SIZE) {
      return { rows, hasMore: found.length > PAGE_SIZE };
    }
  }
}

/** 질의를 추가한다(201). */
export async function createEvaluationQuery(
  setId: string,
  body: QueryBody,
): Promise<EvaluationQuery> {
  const { data, error, response } = await adminClient()
    .POST("/api/v1/admin/evaluation-sets/{set_id}/queries", {
      params: { path: { set_id: setId } },
      body,
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw refused(response.status, error);
  }
  return data;
}

/** 질의를 통째로 바꾼다. */
export async function updateEvaluationQuery(
  setId: string,
  queryId: string,
  body: QueryBody,
): Promise<EvaluationQuery> {
  const { data, error, response } = await adminClient()
    .PUT("/api/v1/admin/evaluation-sets/{set_id}/queries/{query_id}", {
      params: { path: { set_id: setId, query_id: queryId } },
      body,
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw refused(response.status, error);
  }
  return data;
}

/** 질의를 삭제한다(204). */
export async function deleteEvaluationQuery(setId: string, queryId: string): Promise<void> {
  const { error, response } = await adminClient()
    .DELETE("/api/v1/admin/evaluation-sets/{set_id}/queries/{query_id}", {
      params: { path: { set_id: setId, query_id: queryId } },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (response.status !== 204) {
    throw failureOf(response.status, error);
  }
}

/** 저장 전에 보일 문체의 추정. */
export async function previewQueryStyle(query: string): Promise<QueryStyle> {
  const { data, error, response } = await adminClient()
    .POST("/api/v1/admin/evaluation-query-style-preview", { body: { query } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data.style;
}
