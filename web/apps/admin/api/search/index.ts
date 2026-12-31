// 검색 시험이 서버에 검색을 보내는 자리(admin 명세 "검색 시험", 티켓 14). 요청 함수는 성공하면 값을 돌려주고 실패하면
// `RequestFailure` 를 던진다(응답을 받지 못한 것도 포함). 질문은 요청 본문으로만 가고 주소나 브라우저 저장소에 두지 않는다.
// 지식베이스 목록은 대시보드와 같은 읽기(`api/dashboard`)를 쓴다.

import type { components } from "@rag-engine/api-client";
import { failureOf, RequestFailure, unreachable } from "../failure";
import { adminClient } from "../session";

export type SearchBody = components["schemas"]["SearchTestRequest"];
export type SearchResponse = components["schemas"]["SearchTestResponse"];
export type SearchHit = SearchResponse["results"][number];

/** 검색 시험의 503 `search_unavailable` 을 화면이 가르는 까닭. */
export type SearchCause = NonNullable<components["schemas"]["SearchUnavailableProblem"]["cause"]>;

// 계약이 까닭을 더하면 여기에 빠진 것을 컴파일이 잡는다.
const CAUSES = {
  qdrant_unreachable: true,
  qdrant_refused: true,
  search_copy_filling: true,
  embedding_model_changed: true,
} as const satisfies Record<SearchCause, true>;

function isCause(value: unknown): value is SearchCause {
  return typeof value === "string" && Object.hasOwn(CAUSES, value);
}

/** 실패가 싣고 온 까닭. 까닭이 없거나 화면이 모르는 값이면 null 이다. */
export function causeOf(failure: unknown): SearchCause | null {
  if (!(failure instanceof RequestFailure) || failure.problem === null) {
    return null;
  }
  const problem: object = failure.problem;
  return "cause" in problem && isCause(problem.cause) ? problem.cause : null;
}

/**
 * 서버가 준 결과 한 건. 스키마(`components`)의 블록 범위는 두 칸 튜플이지만, 요청 함수가 돌려주는 응답 타입에서는 길이를 모르는
 * `number[]` 로 나온다(문서 화면의 조각과 같다, `api/documents/view.ts`). 그래서 두 칸인지 보고 튜플로 옮긴다.
 */
interface RawHit extends Omit<SearchHit, "location"> {
  readonly location: Omit<SearchHit["location"], "block_range"> & {
    readonly block_range: readonly number[];
  };
}

function hitOf(raw: RawHit): SearchHit {
  const [first, last] = raw.location.block_range;
  if (first === undefined || last === undefined) {
    throw new Error("결과의 블록 범위가 두 칸이 아닙니다");
  }
  return { ...raw, location: { ...raw.location, block_range: [first, last] } };
}

/** 질문을 MCP 검색 도구와 같은 유스케이스로 찾는다. 질문은 서버에도 저장되지 않는다. */
export async function runSearch(body: SearchBody): Promise<SearchResponse> {
  const { data, error, response } = await adminClient()
    .POST("/api/v1/admin/search", { body })
    .catch((cause: unknown) => {
      throw unreachable(cause);
    });
  if (data === undefined) {
    throw failureOf(response.status, error);
  }
  return { ...data, results: data.results.map(hitOf) };
}
