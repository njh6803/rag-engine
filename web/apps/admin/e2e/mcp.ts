// e2e 가 MCP 검색 도구를 부르는 길. 공식 SDK 클라이언트를 들이지 않고 MCP 의 HTTP 형식(JSON-RPC 를 POST 로 보내고,
// 답은 JSON 이나 SSE 로 온다)을 `fetch` 로 직접 밟는다. 서버(8000)로 바로 보낸다. 관리 포트의 중계는 `/api/` 만 넘기므로
// `/mcp` 는 그 길로 닿지 않는다(admin 명세 "요청이 닿는 길"). 인증은 토큰이다.

import { SERVER_URL } from "./env";

const PROTOCOL_VERSION = "2025-06-18";
const MCP_URL = `${SERVER_URL}/mcp`;

export interface SearchHit {
  readonly key: string;
  readonly documentId: string;
  readonly rank: number;
  readonly score: number;
}

type JsonObject = Record<string, unknown>;

export function isRecord(value: unknown): value is JsonObject {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** 이 토큰으로 `search` 도구를 불러 결과의 문서 키와 식별자를 순서대로 낸다. */
export async function searchHits(token: string, query: string): Promise<readonly SearchHit[]> {
  const baseHeaders: Record<string, string> = {
    authorization: `Bearer ${token}`,
    "content-type": "application/json",
    accept: "application/json, text/event-stream",
  };

  const initialized = await post(baseHeaders, {
    jsonrpc: "2.0",
    id: 1,
    method: "initialize",
    params: {
      protocolVersion: PROTOCOL_VERSION,
      capabilities: {},
      clientInfo: { name: "admin-e2e", version: "0" },
    },
  });
  await messageOf(initialized, 1);

  // 서버가 세션을 쓰면 그 식별자를 이어 달고, 쓰지 않으면 달지 않는다.
  const headers: Record<string, string> = {
    ...baseHeaders,
    "mcp-protocol-version": PROTOCOL_VERSION,
  };
  const sessionId = initialized.headers.get("mcp-session-id");
  if (sessionId !== null) {
    headers["mcp-session-id"] = sessionId;
  }

  const ack = await post(headers, { jsonrpc: "2.0", method: "notifications/initialized" });
  await ack.arrayBuffer();

  const called = await post(headers, {
    jsonrpc: "2.0",
    id: 2,
    method: "tools/call",
    params: { name: "search", arguments: { query } },
  });
  const message = await messageOf(called, 2);
  const result = isRecord(message) ? message.result : undefined;
  if (!isRecord(result) || result.isError === true || !isRecord(result.structuredContent)) {
    throw new Error("MCP search 가 결과를 내지 않았다");
  }
  const results = result.structuredContent.results;
  if (!Array.isArray(results)) {
    throw new Error("MCP search 의 결과에 results 가 없다");
  }
  return results.map((item: unknown): SearchHit => {
    if (
      !isRecord(item) ||
      typeof item.key !== "string" ||
      typeof item.document_id !== "string" ||
      typeof item.rank !== "number" ||
      typeof item.score !== "number"
    ) {
      throw new Error("MCP search 의 결과 항목이 key, document_id, rank, score 를 싣지 않았다");
    }
    return { key: item.key, documentId: item.document_id, rank: item.rank, score: item.score };
  });
}

async function post(headers: Record<string, string>, body: object): Promise<Response> {
  const response = await fetch(MCP_URL, {
    method: "POST",
    headers,
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(30_000),
  });
  if (!response.ok) {
    // 본문에는 질문이 들 수 있어 상태만 적는다.
    throw new Error(`MCP 요청이 ${String(response.status)} 로 거절됐다`);
  }
  return response;
}

/** 답에서 `id` 가 맞는 JSON-RPC 메시지를 꺼낸다. SSE 면 `data:` 줄들 가운데서 찾는다. */
async function messageOf(response: Response, id: number): Promise<unknown> {
  const text = await response.text();
  const contentType = response.headers.get("content-type") ?? "";
  const payloads = contentType.includes("text/event-stream")
    ? text
        .split(/\r?\n/u)
        .filter((line) => line.startsWith("data:"))
        .map((line) => line.slice("data:".length).trim())
    : [text];
  for (const payload of payloads) {
    const message: unknown = JSON.parse(payload);
    if (isRecord(message) && message.id === id) {
      return message;
    }
  }
  throw new Error(`MCP 답에 id ${String(id)} 의 메시지가 없다`);
}
