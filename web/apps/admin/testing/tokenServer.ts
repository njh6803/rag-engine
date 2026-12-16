// 토큰 화면 시험의 가짜 서버(MSW 처리기). 시험이 서버의 응답을 값으로 정하고, 화면이 보낸 쓰기 요청을 `calls` 에 남겨 본다.
// 서버처럼 발급하면 목록에 더하고 회수하면 `revoked_at` 을 달아 목록에 남긴다(서버는 회수한 토큰도 목록에 낸다). 본문은 모두
// 생성 타입의 값이라 계약이 바뀌면 컴파일에서 깨진다.

import type { components } from "@rag-engine/api-client";
import { http, HttpResponse } from "msw";
import type { Token } from "../api/tokens";
import { api, network } from "./network";
import { aKnowledgeBase, aToken, RAW_TOKEN } from "./tokens";

export interface TokenServerCall {
  readonly method: string;
  readonly path: string;
  readonly body: unknown;
}

export interface TokenServer {
  /** 화면이 보낸 쓰기 요청들(읽기는 세지 않는다). */
  readonly calls: TokenServerCall[];
  /** 지금 서버가 든 토큰 목록(회수한 토큰도 든다). */
  readonly tokens: () => readonly Token[];
  /** 토큰 목록 읽기의 수. */
  readonly reads: () => number;
}

interface Served {
  readonly tokens?: readonly Token[];
  /** 지식베이스 이름들. UUID 는 이름에서 정한다(`aKnowledgeBaseId`). 기본은 `default` 하나다. */
  readonly knowledgeBases?: readonly string[];
}

type IssueBody = components["schemas"]["IssueTokenRequest"];

/** 목록을 읽고 발급과 회수를 받는 서버. 다르게 답할 시험은 뒤에 `network.use` 로 덮는다. */
export function serveTokens(served: Served = {}): TokenServer {
  const calls: TokenServerCall[] = [];
  let current: readonly Token[] = served.tokens ?? [];
  let reads = 0;
  const known = (served.knowledgeBases ?? ["default"]).map(aKnowledgeBase);
  network.use(
    http.get(api("/admin/tokens"), () => {
      reads += 1;
      return HttpResponse.json({ tokens: current });
    }),
    http.get(api("/admin/knowledge-bases"), () => HttpResponse.json({ knowledge_bases: known })),
    http.post<never, IssueBody>(api("/admin/tokens"), async ({ request }) => {
      const body = await request.json();
      calls.push({ method: "POST", path: new URL(request.url).pathname, body });
      const summary = aToken({
        name: body.name,
        role: body.role,
        // 서버처럼 UUID 마다 이름을 붙여 응답한다. 목록에 없는 UUID 는 삭제된 지식베이스다.
        knowledge_bases: (body.knowledge_bases ?? []).map((id) => ({
          id,
          name: known.find((knowledgeBase) => knowledgeBase.id === id)?.name ?? null,
        })),
        expires_at: body.expires_at ?? null,
      });
      current = [...current, summary];
      return HttpResponse.json({ ...summary, token: RAW_TOKEN }, { status: 201 });
    }),
    http.delete(api("/admin/tokens/:id"), ({ request, params }) => {
      calls.push({ method: "DELETE", path: new URL(request.url).pathname, body: null });
      current = current.map((token) =>
        token.id === params["id"] ? { ...token, revoked_at: new Date().toISOString() } : token,
      );
      return new HttpResponse(null, { status: 204 });
    }),
  );
  return { calls, tokens: () => current, reads: () => reads };
}
