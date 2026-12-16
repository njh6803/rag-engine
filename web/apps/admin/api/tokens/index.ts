// 토큰 화면이 서버의 토큰 관리 API를 부르는 자리(admin 명세 "토큰", 티켓 12). 요청 함수는 성공하면 값을 돌려주고 실패하면
// `RequestFailure` 를 던진다(응답을 받지 못한 것도 포함). 갱신 규칙은 클라이언트 아래(`api/session`)에 있어 여기서는 모른다.
// 클라이언트는 부를 때 만들어지므로 이 함수들은 SWR 의 읽기 함수나 이벤트 처리기에서만 부른다.
//
// 발급 응답의 원문(`token`)은 서버가 이 응답에만 싣는다. 이 함수는 그 값을 돌려줄 뿐 어디에도 두지 않는다(캐시도 브라우저
// 저장소도 아니다). 값을 창을 닫을 때까지 들고 있는 일은 화면이 메모리에서만 한다.

import type { components } from "@rag-engine/api-client";
import { failureOf, unreachable } from "../failure";
import { adminClient } from "../session";

export type Token = components["schemas"]["TokenSummary"];
export type IssuedToken = components["schemas"]["IssuedTokenResponse"];
export type TokenRole = components["schemas"]["TokenRole"];

/** 토큰 목록. 회수한 토큰도 `revoked_at` 과 함께 오고, 어느 것을 보일지는 화면이 거른다. */
export async function readTokens(): Promise<readonly Token[]> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/tokens")
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data.tokens;
}

/** 토큰 범위의 지식베이스 하나. 지운 지식베이스는 UUID 만 남고 `name` 이 `null` 이다. */
export type ScopedKnowledgeBase = components["schemas"]["ScopedKnowledgeBaseResponse"];

/**
 * 발급하는 값. 만료가 `null` 이면 회수할 때까지 쓴다. 지식베이스는 이름이 아니라 UUID 로 가리키고, 비면 전부다(`admin` 은 늘
 * 비운다).
 */
export interface NewToken {
  readonly name: string;
  readonly role: TokenRole;
  readonly knowledgeBases: readonly string[];
  readonly expiresAt: string | null;
}

/** 토큰을 발급한다(201). 응답에만 원문이 실린다. 없는 지식베이스는 404, 값이 맞지 않으면 422 다. */
export async function issueToken(input: NewToken): Promise<IssuedToken> {
  const { data, error, response } = await adminClient()
    .POST("/api/v1/admin/tokens", {
      body: {
        name: input.name,
        role: input.role,
        knowledge_bases: [...input.knowledgeBases],
        expires_at: input.expiresAt,
      },
    })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data;
}

/** 토큰을 회수한다(204). 이미 회수한 토큰을 또 회수해도 성공이다. */
export async function revokeToken(id: string): Promise<void> {
  const { error, response } = await adminClient()
    .DELETE("/api/v1/admin/tokens/{token_id}", { params: { path: { token_id: id } } })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (!response.ok) {
    throw failureOf(response.status, error);
  }
}

/** 발급 창의 지식베이스 칸이 고를 지식베이스. 이름으로 보이고 UUID 를 보낸다. 기본 지식베이스는 `isDefault` 가 참이다. */
export interface KnowledgeBaseOption {
  readonly id: string;
  readonly name: string;
  readonly isDefault: boolean;
}

export async function readKnowledgeBaseOptions(): Promise<readonly KnowledgeBaseOption[]> {
  const { data, error, response } = await adminClient()
    .GET("/api/v1/admin/knowledge-bases")
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return data.knowledge_bases.map((knowledgeBase) => ({
    id: knowledgeBase.id,
    name: knowledgeBase.name,
    isDefault: knowledgeBase.is_default,
  }));
}
