// e2e 가 MCP 검색 도구를 부르는 길. 공식 SDK 클라이언트를 들이지 않고 MCP 의 HTTP 형식(JSON-RPC 를 POST 로 보내고,
// 답은 JSON 이나 SSE 로 온다)을 Node 의 `http`/`https` 로 직접 밟는다. 기본은 서버(8000)로 바로 보낸다. 관리 포트의 중계는
// `/api/` 만 넘기므로 `/mcp` 는 그 길로 닿지 않는다(admin 명세 "요청이 닿는 길"). 인증은 토큰이다.
// 설치본 시험(⑤)은 단독 compose 의 443 으로 보낸다. 자체 서명 인증서와 허용한 Host 이름을 주는 `McpTarget` 이 그 길이다.

import { request as httpRequest } from "node:http";
import { request as httpsRequest } from "node:https";
import { SERVER_URL } from "./env";

const PROTOCOL_VERSION = "2025-06-18";
const TIMEOUT_MS = 30_000;

/** MCP 서버의 주소와, 자체 서명 인증서를 쓰는 설치가 더 알려야 하는 것. */
export interface McpTarget {
  /** `/mcp` 까지 포함한 주소. */
  readonly url: string;
  /** 서버가 허용한 Host 이름. 주소가 IP 일 때 이 이름으로 보낸다. */
  readonly host?: string;
  /** 서버 인증서를 믿을 CA(자체 서명이면 인증서 자신)의 PEM. */
  readonly ca?: string;
}

/** e2e 준비(stack.ts)가 띄운 서버. */
export const LOCAL_MCP: McpTarget = { url: `${SERVER_URL}/mcp` };

export interface SearchHit {
  readonly key: string;
  readonly documentId: string;
  readonly rank: number;
  readonly score: number;
}

type JsonObject = Record<string, unknown>;

interface Answer {
  readonly status: number;
  readonly contentType: string;
  readonly sessionId: string | null;
  readonly text: string;
}

export function isRecord(value: unknown): value is JsonObject {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/**
 * 이 토큰으로 `search` 도구를 불러 결과의 문서 키와 식별자를 순서대로 낸다. `knowledgeBase` 는 지식베이스의 UUID 다(이름이
 * 아니다). 주지 않으면 서버가 토큰이 볼 수 있는 기본 지식베이스를 고른다.
 */
export async function searchHits(
  token: string,
  query: string,
  target: McpTarget = LOCAL_MCP,
  knowledgeBase?: string,
): Promise<readonly SearchHit[]> {
  const baseHeaders: Record<string, string> = {
    authorization: `Bearer ${token}`,
    "content-type": "application/json",
    accept: "application/json, text/event-stream",
  };

  const initialized = await post(target, baseHeaders, {
    jsonrpc: "2.0",
    id: 1,
    method: "initialize",
    params: {
      protocolVersion: PROTOCOL_VERSION,
      capabilities: {},
      clientInfo: { name: "admin-e2e", version: "0" },
    },
  });
  messageOf(initialized, 1);

  // 서버가 세션을 쓰면 그 식별자를 이어 달고, 쓰지 않으면 달지 않는다.
  const headers: Record<string, string> = {
    ...baseHeaders,
    "mcp-protocol-version": PROTOCOL_VERSION,
  };
  if (initialized.sessionId !== null) {
    headers["mcp-session-id"] = initialized.sessionId;
  }

  await post(target, headers, { jsonrpc: "2.0", method: "notifications/initialized" });

  const called = await post(target, headers, {
    jsonrpc: "2.0",
    id: 2,
    method: "tools/call",
    params: {
      name: "search",
      arguments: knowledgeBase === undefined ? { query } : { query, knowledge_base: knowledgeBase },
    },
  });
  const message = messageOf(called, 2);
  const result = isRecord(message) ? message.result : undefined;
  if (!isRecord(result) || result.isError === true || !isRecord(result.structuredContent)) {
    throw new Error(`MCP search 가 결과를 내지 않았다(${errorCodeOf(result)})`);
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

/** 도구 오류 결과의 글(서버의 `ToolError` JSON)에서 오류 코드만 꺼낸다. 읽지 못하면 "오류 코드 없음"이다. */
function errorCodeOf(result: unknown): string {
  const missing = "오류 코드 없음";
  const content = isRecord(result) && Array.isArray(result.content) ? result.content : [];
  const first: unknown = content[0];
  if (!isRecord(first) || typeof first.text !== "string") {
    return missing;
  }
  let problem: unknown;
  try {
    problem = JSON.parse(first.text);
  } catch {
    // 서버의 `ToolError` 가 아닌 오류 글(MCP SDK 가 낸 것 따위)은 JSON 이 아닐 수 있다.
    return missing;
  }
  return isRecord(problem) && typeof problem.code === "string" ? problem.code : missing;
}

function post(target: McpTarget, headers: Record<string, string>, body: object): Promise<Answer> {
  const url = new URL(target.url);
  const send = url.protocol === "https:" ? httpsRequest : httpRequest;
  const payload = JSON.stringify(body);
  return new Promise<Answer>((resolve, reject) => {
    const outgoing = send(
      url,
      {
        method: "POST",
        headers: {
          ...headers,
          ...(target.host === undefined ? {} : { host: target.host }),
          "content-length": Buffer.byteLength(payload),
        },
        ...(target.ca === undefined ? {} : { ca: target.ca }),
        timeout: TIMEOUT_MS,
      },
      (response) => {
        const chunks: Buffer[] = [];
        response.on("data", (chunk: Buffer) => chunks.push(chunk));
        response.on("error", reject);
        response.on("end", () => {
          const status = response.statusCode ?? 0;
          if (status < 200 || status >= 300) {
            // 본문에는 질문이 들 수 있어 상태만 적는다.
            reject(new Error(`MCP 요청이 ${String(status)} 로 거절됐다`));
            return;
          }
          const session = response.headers["mcp-session-id"];
          resolve({
            status,
            contentType: response.headers["content-type"] ?? "",
            sessionId: typeof session === "string" ? session : null,
            text: Buffer.concat(chunks).toString("utf8"),
          });
        });
      },
    );
    outgoing.on("timeout", () => {
      outgoing.destroy(new Error("MCP 요청이 시간 안에 답을 받지 못했다"));
    });
    outgoing.on("error", reject);
    outgoing.end(payload);
  });
}

/** 답에서 `id` 가 맞는 JSON-RPC 메시지를 꺼낸다. SSE 면 `data:` 줄들 가운데서 찾는다. */
function messageOf(answer: Answer, id: number): unknown {
  const payloads = answer.contentType.includes("text/event-stream")
    ? answer.text
        .split(/\r?\n/u)
        .filter((line) => line.startsWith("data:"))
        .map((line) => line.slice("data:".length).trim())
    : [answer.text];
  for (const payload of payloads) {
    const message: unknown = JSON.parse(payload);
    if (isRecord(message) && message.id === id) {
      return message;
    }
  }
  throw new Error(`MCP 답에 id ${String(id)} 의 메시지가 없다`);
}
