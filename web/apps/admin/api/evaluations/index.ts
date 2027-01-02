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
/** CSV 를 올린 결과. 수는 올린 파일의 것이다. */
export type ImportResult = components["schemas"]["EvaluationSetImportResponse"];
/** 있는 세트에 올리는 방식. */
export type ImportMode = components["schemas"]["ImportMode"];
/** CSV 의 틀린 곳 하나. */
export type CsvLine = components["schemas"]["CsvLineProblem"];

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

/** CSV 에 틀린 줄이 있어 저장하지 않았다(422 `csv_invalid`). 틀린 곳의 목록은 처음 100곳까지다. */
export class CsvInvalidFailure extends RequestFailure {
  readonly lineErrors: readonly CsvLine[];
  readonly errorCount: number;
  readonly badLineCount: number;

  constructor(
    failure: RequestFailure,
    lineErrors: readonly CsvLine[],
    errorCount: number,
    badLineCount: number,
  ) {
    super(failure.status, failure.problem);
    this.name = "CsvInvalidFailure";
    this.lineErrors = lineErrors;
    this.errorCount = errorCount;
    this.badLineCount = badLineCount;
  }
}

/** 올리면 질의 수의 상한을 넘어 저장하지 않았다(422 `too_many_queries`). */
export class TooManyQueriesFailure extends RequestFailure {
  readonly maxQueries: number;
  readonly excess: number;

  constructor(failure: RequestFailure, maxQueries: number, excess: number) {
    super(failure.status, failure.problem);
    this.name = "TooManyQueriesFailure";
    this.maxQueries = maxQueries;
    this.excess = excess;
  }
}

/**
 * 고른 파일을 브라우저가 읽지 못해 보내지 않았다. 고른 뒤에(화면이 크기를 읽은 뒤에) 파일에 새 내용을 쓰면 Chromium 은 그
 * `File` 을 읽지도 보내지도 못한다(프로브 `.scratch/eval-screen/probes/csv-file-changed/`). 서버에 닿지 못한 것으로 보이면
 * 안 되므로 따로 든다.
 */
export class FileUnreadableFailure extends RequestFailure {
  constructor(cause: unknown) {
    super(null, null, { cause });
    this.name = "FileUnreadableFailure";
  }
}

/** 올리기가 거절된 응답. 틀린 줄과 상한은 화면이 따로 그리는 것을 든 실패다. */
function importRefused(status: number, body: unknown): RequestFailure {
  const failure = failureOf(status, body);
  if (typeof body !== "object" || body === null) {
    return failure;
  }
  if (failure.problem?.code === "csv_invalid") {
    const lines: unknown = Reflect.get(body, "line_errors");
    const errors: unknown = Reflect.get(body, "error_count");
    const badLines: unknown = Reflect.get(body, "bad_line_count");
    if (Array.isArray(lines) && typeof errors === "number" && typeof badLines === "number") {
      return new CsvInvalidFailure(failure, lines.filter(isCsvLine), errors, badLines);
    }
  }
  if (failure.problem?.code === "too_many_queries") {
    const max: unknown = Reflect.get(body, "max_queries");
    const excess: unknown = Reflect.get(body, "excess");
    if (typeof max === "number" && typeof excess === "number") {
      return new TooManyQueriesFailure(failure, max, excess);
    }
  }
  return failure;
}

function isCsvLine(value: unknown): value is CsvLine {
  return (
    typeof value === "object" &&
    value !== null &&
    "line" in value &&
    typeof value.line === "number" &&
    "reason" in value &&
    typeof value.reason === "string"
  );
}

/** 고른 파일을 읽을 수 있는지 첫 바이트로 본다. 읽지 못하면 `FileUnreadableFailure` 를 던진다. */
async function ensureReadable(file: File): Promise<void> {
  try {
    await file.slice(0, 1).arrayBuffer();
  } catch (cause: unknown) {
    throw new FileUnreadableFailure(cause);
  }
}

/** 올리기 요청의 몸. 파일과 글자 칸을 멀티파트 폼으로 보낸다. */
function importForm(file: File, fields: Readonly<Record<string, string>>): FormData {
  const form = new FormData();
  form.append("file", file, file.name);
  for (const [name, value] of Object.entries(fields)) {
    form.append(name, value);
  }
  return form;
}

/** CSV 의 질의를 담은 새 평가 세트를 만든다(201). 이름이 겹치면 409, 틀린 줄이 있으면 422 다. */
export async function importEvaluationSet(fields: SetFields, file: File): Promise<ImportResult> {
  await ensureReadable(file);
  const { data, error, response } = await adminClient()
    .POST("/api/v1/admin/evaluation-sets/imports", {
      body: { file, name: fields.name, description: fields.description },
      bodySerializer: () =>
        importForm(file, { name: fields.name, description: fields.description }),
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw importRefused(response.status, error);
  }
  return data;
}

/** 있는 평가 세트에 CSV 를 올린다. `replace` 면 지금 질의를 모두 삭제하고 넣고, `append` 면 뒤에 더한다. */
export async function importEvaluationQueries(
  setId: string,
  mode: ImportMode,
  file: File,
): Promise<ImportResult> {
  await ensureReadable(file);
  const { data, error, response } = await adminClient()
    .POST("/api/v1/admin/evaluation-sets/{set_id}/imports", {
      params: { path: { set_id: setId } },
      body: { file, mode },
      bodySerializer: () => importForm(file, { mode }),
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw importRefused(response.status, error);
  }
  return data;
}

/** 평가 세트를 CSV 로 내려받는 주소. 링크(`<a download>`)가 연다. */
export function exportPath(setId: string): string {
  return `/api/v1/admin/evaluation-sets/${encodeURIComponent(setId)}/export`;
}

/** 평가 세트 하나의 질의 수 상한. 올리는 창이 적는다. */
export async function readMaxQueries(): Promise<number> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/evaluation-options")
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data.max_queries;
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

/** 질의 하나. 없으면 404 `evaluation_query_not_found` 다. */
export async function readEvaluationQuery(
  setId: string,
  queryId: string,
): Promise<EvaluationQuery> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/evaluation-sets/{set_id}/queries/{query_id}", {
      params: { path: { set_id: setId, query_id: queryId } },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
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

/**
 * 올린 파일이 저장됐는지 모르는 실패다. 답을 받지 못했거나(프록시의 답을 포함해 Problem Details 가 아닌 것) 서버의 5xx 다.
 * 서버는 저장을 마친 뒤에도 답을 잃거나 500 을 낼 수 있어, 그대로 덧붙이기를 되풀이하면 질의가 두 번 들어간다.
 */
export function mayHaveSaved(failure: RequestFailure): boolean {
  return failure.problem === null || (failure.status !== null && failure.status >= 500);
}
