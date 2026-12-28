// 검색 평가 화면 시험의 가짜 서버(MSW 처리기). 시험이 서버가 든 평가 세트와 질의를 값으로 정하고, 화면이 보낸 쓰기 요청을
// `calls` 에, 질의 목록을 읽은 질의 문자열을 `queryReads` 에 남겨 본다. 서버처럼 목록에 더하고 고치고 지우며, 거르기와
// `limit`, `after` 도 서버처럼 본다. 본문은 모두 생성 타입의 값이라 계약이 바뀌면 컴파일에서 깨진다. 다르게 답할 시험은 뒤에
// `network.use` 로 덮는다.

import type { components } from "@rag-engine/api-client";
import { http, HttpResponse } from "msw";
import type {
  EvaluationQuery,
  EvaluationSetDetail,
  EvaluationSetRow,
  Evidence,
  QueryBody,
  QueryStyle,
} from "../api/evaluations";
import { aQuery, aSetDetail } from "./evaluations";
import { aKnowledgeBaseId, anEvaluationId } from "./ids";
import { api, network, problem } from "./network";
import type { Call } from "./sourceServer";

export interface EvaluationScene {
  readonly detail: EvaluationSetDetail;
  readonly queries?: readonly EvaluationQuery[];
  /** 목록의 "돌린 지식베이스" 에 보일 지식베이스 이름. */
  readonly evaluated?: readonly string[];
}

export interface EvaluationServer {
  /** 화면이 보낸 쓰기 요청들(문체 추정과 읽기는 세지 않는다). */
  readonly calls: Call[];
  /** 질의 목록을 읽은 요청들의 질의 문자열. 보낸 차례다. */
  readonly queryReads: URLSearchParams[];
  /** 문체 추정을 부른 질의들. */
  readonly previews: string[];
}

interface Stored {
  detail: EvaluationSetDetail;
  queries: readonly EvaluationQuery[];
  readonly evaluated: readonly string[];
}

function rowOf({ detail, evaluated }: Stored): EvaluationSetRow {
  return {
    id: detail.id,
    name: detail.name,
    description: detail.description,
    modified_at: detail.modified_at,
    created_at: detail.created_at,
    query_count: detail.query_count,
    needs_check_count: detail.needs_check.query_count,
    evaluated_knowledge_bases: evaluated.map((name) => ({
      id: aKnowledgeBaseId(name),
      name,
    })),
  };
}

function matches(query: EvaluationQuery, params: URLSearchParams): boolean {
  const style = params.get("style");
  const tag = params.get("tag");
  const kind = params.get("evidence_kind");
  return (
    (style === null || query.style === style) &&
    (tag === null || query.tags.includes(tag)) &&
    (params.get("untagged") !== "true" || query.tags.length === 0) &&
    (kind === null || query.evidence.some((line) => line.kind === kind)) &&
    (params.get("needs_check") !== "true" || query.evidence.some((line) => line.problem !== null))
  );
}

/** `limit` 과 `after` 로 자른 줄. 서버의 쪽 넘기기와 같다. */
function paged<T extends { readonly id: string }>(
  rows: readonly T[],
  params: URLSearchParams,
): readonly T[] {
  const limit = Number(params.get("limit") ?? "50");
  const after = params.get("after");
  const start = after === null ? 0 : rows.findIndex((row) => row.id === after) + 1;
  return rows.slice(start, start + limit);
}

/** 저장한 질의의 기대 근거. 문서는 지금 있는 것으로 본다. */
function evidenceOf(body: QueryBody["evidence"][number]): Evidence {
  return {
    kind: body.kind,
    source: body.source,
    key: body.key,
    passage: body.kind === "passage" ? body.passage : null,
    page: body.kind === "page" ? body.page : null,
    document_id: anEvaluationId("document", `${body.source}/${body.key}`),
    problem: null,
  };
}

function isQueryBody(body: unknown): body is QueryBody {
  return typeof body === "object" && body !== null && "query" in body && "evidence" in body;
}

function fieldsIn(body: unknown): { name?: string; description?: string } {
  if (typeof body !== "object" || body === null) {
    return {};
  }
  const name: unknown = Reflect.get(body, "name");
  const description: unknown = Reflect.get(body, "description");
  return {
    ...(typeof name === "string" ? { name } : {}),
    ...(typeof description === "string" ? { description } : {}),
  };
}

/** 평가 세트와 질의를 읽고 만들고 고치고 지우는 서버. 정하지 않은 UUID 는 404 다. */
export function serveEvaluations(
  scenes: readonly EvaluationScene[],
  estimate: (query: string) => QueryStyle = () => "sentence",
): EvaluationServer {
  const calls: Call[] = [];
  const queryReads: URLSearchParams[] = [];
  const previews: string[] = [];
  let stored: Stored[] = scenes.map((scene) => ({
    detail: scene.detail,
    queries: scene.queries ?? [],
    evaluated: scene.evaluated ?? [],
  }));
  const noSet = () =>
    HttpResponse.json(problem("evaluation_set_not_found", "세트가 없습니다", 404), {
      status: 404,
    });
  const noQuery = () =>
    HttpResponse.json(problem("evaluation_query_not_found", "질의가 없습니다", 404), {
      status: 404,
    });
  const taken = () =>
    HttpResponse.json(problem("evaluation_set_name_taken", "같은 이름이 있습니다", 409), {
      status: 409,
    });
  const find = (id: unknown): Stored | undefined => stored.find((entry) => entry.detail.id === id);
  const record = (request: Request, body: unknown): void => {
    calls.push({ method: request.method, path: new URL(request.url).pathname, body });
  };
  const toQuery = (id: string, body: QueryBody): EvaluationQuery => ({
    id,
    query: body.query,
    style: body.style ?? estimate(body.query),
    style_auto: body.style === null || body.style === undefined,
    tags: body.tags ?? [],
    evidence: body.evidence.map(evidenceOf),
  });

  network.use(
    http.get(api("/admin/evaluation-sets"), ({ request }) =>
      HttpResponse.json<components["schemas"]["EvaluationSetListResponse"]>({
        total: stored.length,
        evaluation_sets: [...paged(stored.map(rowOf), new URL(request.url).searchParams)],
      }),
    ),
    http.get(api("/admin/evaluation-sets/:set_id"), ({ params }) => {
      const found = find(params["set_id"]);
      return found === undefined ? noSet() : HttpResponse.json(found.detail);
    }),
    http.post(api("/admin/evaluation-sets"), async ({ request }) => {
      const body: unknown = await request.json();
      record(request, body);
      const fields = fieldsIn(body);
      const name = fields.name?.trim() ?? "";
      if (stored.some((entry) => entry.detail.name === name)) {
        return taken();
      }
      const detail = aSetDetail(name, { description: fields.description ?? "" });
      stored = [{ detail, queries: [], evaluated: [] }, ...stored];
      return HttpResponse.json(detail, { status: 201 });
    }),
    http.patch(api("/admin/evaluation-sets/:set_id"), async ({ request, params }) => {
      const body: unknown = await request.json();
      record(request, body);
      const found = find(params["set_id"]);
      if (found === undefined) {
        return noSet();
      }
      const fields = fieldsIn(body);
      if (
        fields.name !== undefined &&
        stored.some((entry) => entry !== found && entry.detail.name === fields.name)
      ) {
        return taken();
      }
      found.detail = { ...found.detail, ...fields };
      return HttpResponse.json(found.detail);
    }),
    http.delete(api("/admin/evaluation-sets/:set_id"), ({ request, params }) => {
      record(request, null);
      const found = find(params["set_id"]);
      if (found === undefined) {
        return noSet();
      }
      stored = stored.filter((entry) => entry !== found);
      return new HttpResponse(null, { status: 204 });
    }),
    http.get(api("/admin/evaluation-sets/:set_id/queries"), ({ request, params }) => {
      const found = find(params["set_id"]);
      const search = new URL(request.url).searchParams;
      queryReads.push(search);
      return found === undefined
        ? noSet()
        : HttpResponse.json<components["schemas"]["EvaluationQueryListResponse"]>({
            evaluation_queries: [
              ...paged(
                found.queries.filter((query) => matches(query, search)),
                search,
              ),
            ],
          });
    }),
    http.post(api("/admin/evaluation-sets/:set_id/queries"), async ({ request, params }) => {
      const body: unknown = await request.json();
      record(request, body);
      const found = find(params["set_id"]);
      if (found === undefined || !isQueryBody(body)) {
        return noSet();
      }
      const created = toQuery(aQuery(body.query).id, body);
      found.queries = [...found.queries, created];
      found.detail = { ...found.detail, query_count: found.detail.query_count + 1 };
      return HttpResponse.json(created, { status: 201 });
    }),
    http.put(
      api("/admin/evaluation-sets/:set_id/queries/:query_id"),
      async ({ request, params }) => {
        const body: unknown = await request.json();
        record(request, body);
        const found = find(params["set_id"]);
        const before = found?.queries.find((query) => query.id === params["query_id"]);
        if (found === undefined || before === undefined || !isQueryBody(body)) {
          return noQuery();
        }
        const changed = toQuery(before.id, body);
        found.queries = found.queries.map((query) => (query === before ? changed : query));
        return HttpResponse.json(changed);
      },
    ),
    http.delete(api("/admin/evaluation-sets/:set_id/queries/:query_id"), ({ request, params }) => {
      record(request, null);
      const found = find(params["set_id"]);
      const before = found?.queries.find((query) => query.id === params["query_id"]);
      if (found === undefined || before === undefined) {
        return noQuery();
      }
      found.queries = found.queries.filter((query) => query !== before);
      found.detail = { ...found.detail, query_count: found.detail.query_count - 1 };
      return new HttpResponse(null, { status: 204 });
    }),
    http.post(api("/admin/evaluation-query-style-preview"), async ({ request }) => {
      const body: unknown = await request.json();
      const query: unknown =
        typeof body === "object" && body !== null ? Reflect.get(body, "query") : null;
      const text = typeof query === "string" ? query : "";
      previews.push(text);
      return HttpResponse.json<components["schemas"]["QueryStylePreviewResponse"]>({
        style: estimate(text),
      });
    }),
  );
  return { calls, queryReads, previews };
}
