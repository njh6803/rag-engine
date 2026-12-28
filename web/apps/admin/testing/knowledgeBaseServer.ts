// 지식베이스 화면 시험의 가짜 서버(MSW 처리기). 시험이 서버가 든 지식베이스를 값으로 정하고, 화면이 보낸 쓰기 요청을 `calls` 에
// 남겨 본다. 서버처럼 만들면 목록에 더하고(201), 이름이 겹치면 409 `knowledge_base_name_taken`, 최소 점수 기본값이 있는데 리랭커를
// 끄면 422 `min_score_requires_reranker`, 리랭커 서버가 없는 설치에서 리랭커를 켜거나 최소 점수 기본값을 적으면 422
// `reranker_not_installed`, 그룹을 넣으면 든 그룹에 더하고(204. 서버에 없는 그룹은 404 `group_not_found`), 그룹을 빼면
// 든 그룹에서 덜어 내고(204. 들지 않은 그룹을 빼도 204), 지식베이스를 삭제하면 목록에서 덜어 내고(204. 기본 지식베이스는 409
// `knowledge_base_protected`), 재색인을 시작하면 만드는 중인 버전을 둔다(이미 있으면 409
// `reindex_in_progress`). 수정(`PATCH`)은 적은 칸만 바꾸고 같은 거절을 낸다. 본문은 모두
// 생성 타입의
// 값이라 계약이 바뀌면 컴파일에서 깨진다. 다르게 답할 시험은 뒤에 `network.use` 로 덮는다.

import type { components } from "@rag-engine/api-client";
import { http, HttpResponse } from "msw";
import type { Group } from "../api/groups";
import type { Installation, KnowledgeBaseDetail } from "../api/knowledgeBases";
import { aGroupId } from "./ids";
import {
  aKnowledgeBaseDetail,
  aKnowledgeBaseGroup,
  anInstallation,
  summaryOf,
} from "./knowledgeBases";
import { api, network, problem } from "./network";
import type { Call } from "./sourceServer";

export interface KnowledgeBaseServer {
  /** 화면이 보낸 쓰기 요청들(읽기는 세지 않는다). */
  readonly calls: Call[];
  /** 지금 서버가 든 지식베이스들(차례대로). */
  readonly knowledgeBases: () => readonly KnowledgeBaseDetail[];
  /** 지식베이스 하나 읽기(`GET /admin/knowledge-bases/{id}`)의 수. */
  readonly detailReads: () => number;
}

interface Served {
  readonly installation?: Installation;
  /** 서버에 있는 그룹들. 그룹 넣기가 성공하면 이 중에서 찾아 지식베이스의 든 그룹에 더한다. 없는 그룹은 404 `group_not_found` 다. */
  readonly groups?: readonly Group[];
  /** 그룹 UUID 마다 그룹 넣기를 거절할 오류 코드와 상태. 시험이 실패한 까닭을 고른다. */
  readonly rejected?: Readonly<
    Record<string, { readonly code: components["schemas"]["ErrorCode"]; readonly status: number }>
  >;
}

/** 요청 본문에서 화면이 보낸 생성 칸을 읽는다. */
function createdFields(body: unknown): {
  name: string;
  description: string;
  chunking: KnowledgeBaseDetail["settings"]["chunking"] | null;
  rerankerEnabled: boolean | null;
  minScore: number | null;
} {
  const read = (source: unknown, key: string): unknown => {
    if (typeof source === "object" && source !== null) {
      return Reflect.get(source, key);
    }
    return undefined;
  };
  const name = read(body, "name");
  const description = read(body, "description");
  const chunking = read(body, "chunking");
  const reranker = read(body, "reranker_enabled");
  const minScore = read(body, "min_score");
  const strategy = read(chunking, "strategy");
  const maxTokens = read(chunking, "max_tokens");
  const overlap = read(chunking, "overlap_tokens");
  return {
    name: typeof name === "string" ? name.trim() : "",
    description: typeof description === "string" ? description : "",
    chunking:
      typeof strategy === "string" && typeof maxTokens === "number" && typeof overlap === "number"
        ? { strategy, max_tokens: maxTokens, overlap_tokens: overlap }
        : null,
    rerankerEnabled: typeof reranker === "boolean" ? reranker : null,
    minScore: typeof minScore === "number" ? minScore : null,
  };
}

/** 요청 본문의 칸 하나를 읽는다. */
function readKey(source: unknown, key: string): unknown {
  if (typeof source === "object" && source !== null) {
    return Reflect.get(source, key);
  }
  return undefined;
}

/**
 * 수정 요청이 적은 칸. 적지 않은 칸(또는 null)은 `undefined` 이고 그대로 둔다. 최소 점수 기본값만 null 이 "비움" 이라
 * 적지 않았을 때(`undefined`)와 가른다.
 */
function updatedFields(body: unknown): {
  name: string | undefined;
  description: string | undefined;
  chunking: KnowledgeBaseDetail["settings"]["chunking"] | undefined;
  rerankerEnabled: boolean | undefined;
  minScore: number | null | undefined;
  llmExportAllowed: boolean | undefined;
} {
  const name = readKey(body, "name");
  const description = readKey(body, "description");
  const chunking = readKey(body, "chunking");
  const reranker = readKey(body, "reranker_enabled");
  const minScore = readKey(body, "min_score");
  const llmExport = readKey(body, "llm_export_allowed");
  const strategy = readKey(chunking, "strategy");
  const maxTokens = readKey(chunking, "max_tokens");
  const overlap = readKey(chunking, "overlap_tokens");
  return {
    name: typeof name === "string" ? name.trim() : undefined,
    description: typeof description === "string" ? description : undefined,
    chunking:
      typeof strategy === "string" && typeof maxTokens === "number" && typeof overlap === "number"
        ? { strategy, max_tokens: maxTokens, overlap_tokens: overlap }
        : undefined,
    rerankerEnabled: typeof reranker === "boolean" ? reranker : undefined,
    minScore: typeof minScore === "number" ? minScore : minScore === null ? null : undefined,
    llmExportAllowed: typeof llmExport === "boolean" ? llmExport : undefined,
  };
}

/**
 * 지식베이스를 읽고 만들고 고치고 재색인하는 서버. 정하지 않은 UUID 의 읽기와 수정, 재색인은 404 `knowledge_base_not_found` 다.
 * 수정은 적은 칸만 바꾸고(청킹을 바꾸면 재색인이 필요해지고, 최소 점수 기본값이 남았는데 리랭커 서버가 없으면 검색이 멈춘다),
 * 고친 지식베이스를 돌려준다.
 */
export function serveKnowledgeBasesApi(
  initial: readonly KnowledgeBaseDetail[],
  { installation = anInstallation(), groups = [], rejected = {} }: Served = {},
): KnowledgeBaseServer {
  const calls: Call[] = [];
  let current: readonly KnowledgeBaseDetail[] = initial;
  let detailReads = 0;
  const notFound = HttpResponse.json(
    problem("knowledge_base_not_found", "지식베이스가 없습니다", 404),
    { status: 404 },
  );
  const find = (id: unknown): KnowledgeBaseDetail | undefined =>
    current.find((knowledgeBase) => knowledgeBase.id === id);
  const record = (request: Request, body: unknown): void => {
    calls.push({ method: request.method, path: new URL(request.url).pathname, body });
  };

  network.use(
    http.get(api("/admin/knowledge-bases"), () =>
      HttpResponse.json({ knowledge_bases: current.map(summaryOf), installation }),
    ),
    http.get(api("/admin/knowledge-bases/:id"), ({ params }) => {
      detailReads += 1;
      const found = find(params["id"]);
      return found === undefined ? notFound : HttpResponse.json({ ...found, installation });
    }),
    http.post(api("/admin/knowledge-bases"), async ({ request }) => {
      const body: unknown = await request.json();
      record(request, body);
      const fields = createdFields(body);
      if (current.some((knowledgeBase) => knowledgeBase.name === fields.name)) {
        return HttpResponse.json(
          problem("knowledge_base_name_taken", "같은 이름이 있습니다", 409),
          { status: 409 },
        );
      }
      const enabled = fields.rerankerEnabled ?? installation.reranker_installed;
      if (!installation.reranker_installed && (enabled || fields.minScore !== null)) {
        return HttpResponse.json(problem("reranker_not_installed", "리랭커 서버가 없습니다", 422), {
          status: 422,
        });
      }
      if (fields.minScore !== null && !enabled) {
        return HttpResponse.json(
          problem("min_score_requires_reranker", "리랭커가 필요합니다", 422),
          { status: 422 },
        );
      }
      const base = aKnowledgeBaseDetail(fields.name, {
        description: fields.description,
        is_default: false,
        document_count: 0,
        chunk_count: 0,
      });
      const created: KnowledgeBaseDetail = {
        ...base,
        settings: {
          ...base.settings,
          chunking: fields.chunking ?? installation.default_chunking,
          reranker_enabled: enabled,
          min_score: fields.minScore,
        },
        groups: [],
      };
      current = [...current, created];
      return HttpResponse.json({ ...created, installation }, { status: 201 });
    }),
    http.patch(api("/admin/knowledge-bases/:id"), async ({ request, params }) => {
      const body: unknown = await request.json();
      record(request, body);
      const found = find(params["id"]);
      if (found === undefined) {
        return notFound;
      }
      const fields = updatedFields(body);
      if (
        fields.name !== undefined &&
        current.some(
          (knowledgeBase) => knowledgeBase.id !== found.id && knowledgeBase.name === fields.name,
        )
      ) {
        return HttpResponse.json(
          problem("knowledge_base_name_taken", "같은 이름이 있습니다", 409),
          { status: 409 },
        );
      }
      const enabled = fields.rerankerEnabled ?? found.settings.reranker_enabled;
      const minScore = fields.minScore === undefined ? found.settings.min_score : fields.minScore;
      if (
        !installation.reranker_installed &&
        (fields.rerankerEnabled === true || typeof fields.minScore === "number")
      ) {
        return HttpResponse.json(problem("reranker_not_installed", "리랭커 서버가 없습니다", 422), {
          status: 422,
        });
      }
      if (minScore !== null && !enabled) {
        return HttpResponse.json(
          problem("min_score_requires_reranker", "리랭커가 필요합니다", 422),
          { status: 422 },
        );
      }
      const chunkingChanged =
        fields.chunking !== undefined &&
        (fields.chunking.strategy !== found.settings.chunking.strategy ||
          fields.chunking.max_tokens !== found.settings.chunking.max_tokens ||
          fields.chunking.overlap_tokens !== found.settings.chunking.overlap_tokens);
      const reasons = found.reindex_reasons.includes("chunking_settings_changed")
        ? found.reindex_reasons
        : [...found.reindex_reasons, "chunking_settings_changed" as const];
      const updated: KnowledgeBaseDetail = {
        ...found,
        name: fields.name ?? found.name,
        description: fields.description ?? found.description,
        reindex_needed: found.reindex_needed || chunkingChanged,
        reindex_reasons: chunkingChanged ? reasons : found.reindex_reasons,
        search_blocked: !installation.reranker_installed && minScore !== null,
        llm_export_allowed: fields.llmExportAllowed ?? found.llm_export_allowed,
        settings: {
          ...found.settings,
          chunking: fields.chunking ?? found.settings.chunking,
          reranker_enabled: enabled,
          min_score: minScore,
        },
      };
      current = current.map((knowledgeBase) =>
        knowledgeBase.id === found.id ? updated : knowledgeBase,
      );
      return HttpResponse.json({ ...updated, installation });
    }),
    http.delete(api("/admin/knowledge-bases/:id"), ({ request, params }) => {
      record(request, null);
      const found = find(params["id"]);
      if (found === undefined) {
        return notFound;
      }
      if (found.is_default) {
        return HttpResponse.json(
          problem("knowledge_base_protected", "기본 지식베이스입니다", 409),
          { status: 409 },
        );
      }
      current = current.filter((knowledgeBase) => knowledgeBase.id !== found.id);
      return new HttpResponse(null, { status: 204 });
    }),
    http.put(api("/admin/knowledge-bases/:id/groups/:groupId"), ({ request, params }) => {
      record(request, null);
      const found = find(params["id"]);
      if (found === undefined) {
        return notFound;
      }
      const groupId = String(params["groupId"]);
      const refusal = rejected[groupId];
      if (refusal !== undefined) {
        return HttpResponse.json(problem(refusal.code, "거절", refusal.status), {
          status: refusal.status,
        });
      }
      const group = groups.find((candidate) => candidate.id === groupId);
      if (group === undefined) {
        return HttpResponse.json(problem("group_not_found", "그룹이 없습니다", 404), {
          status: 404,
        });
      }
      if (!found.groups.some((member) => member.id === group.id)) {
        const member = aKnowledgeBaseGroup(group.name, {
          is_default: group.is_default,
          document_count: group.document_count,
        });
        current = current.map((knowledgeBase) =>
          knowledgeBase.id === found.id
            ? { ...knowledgeBase, groups: [...knowledgeBase.groups, member] }
            : knowledgeBase,
        );
      }
      return new HttpResponse(null, { status: 204 });
    }),
    http.delete(api("/admin/knowledge-bases/:id/groups/:groupId"), ({ request, params }) => {
      record(request, null);
      const found = find(params["id"]);
      if (found === undefined) {
        return notFound;
      }
      const groupId = String(params["groupId"]);
      // 들지 않은 그룹을 빼도 서버처럼 204 이고 아무것도 바뀌지 않는다. 서버는 문서 수와 조각 수를
      // 지금 든 그룹에서 세므로 그룹을 빼면 두 총계도 남은 그룹의 합으로 줄어든다.
      if (found.groups.some((member) => member.id === groupId)) {
        const remaining = found.groups.filter((member) => member.id !== groupId);
        current = current.map((knowledgeBase) =>
          knowledgeBase.id === found.id
            ? {
                ...knowledgeBase,
                groups: remaining,
                document_count: remaining.reduce((sum, member) => sum + member.document_count, 0),
                chunk_count: remaining.reduce((sum, member) => sum + member.chunk_count, 0),
              }
            : knowledgeBase,
        );
      }
      return new HttpResponse(null, { status: 204 });
    }),
    http.post(api("/admin/knowledge-bases/:id/reindex"), ({ request, params }) => {
      record(request, null);
      const found = find(params["id"]);
      if (found === undefined) {
        return notFound;
      }
      if (found.building !== null) {
        return HttpResponse.json(problem("reindex_in_progress", "재색인이 돌고 있습니다", 409), {
          status: 409,
        });
      }
      const building = {
        index_version_id: aGroupId(`building:${found.id}`),
        number: (found.current_index_version?.number ?? 0) + 1,
        total: found.document_count,
        pending: found.document_count,
        indexed: 0,
        failed: 0,
      };
      current = current.map((knowledgeBase) =>
        knowledgeBase.id === found.id ? { ...knowledgeBase, building } : knowledgeBase,
      );
      return HttpResponse.json(
        { index_version_id: building.index_version_id, jobs_enqueued: found.document_count },
        { status: 202 },
      );
    }),
  );
  return { calls, knowledgeBases: () => current, detailReads: () => detailReads };
}
