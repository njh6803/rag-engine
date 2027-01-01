// 검색 시험의 가짜 서버(MSW 처리기). 화면이 부르는 검색과 지식베이스 목록에 답한다. 응답 본문은 생성 타입의 값이라 계약이 바뀌면
// 컴파일에서 깨진다. 견본(Storybook)은 브라우저에서 도므로 `msw` 를 가져오는 이 파일을 쓰지 않고 틀(`search.ts`)만 쓴다.

import { http, HttpResponse } from "msw";
import type { KnowledgeBase } from "../api/dashboard";
import type { SearchResponse } from "../api/search";
import { aKnowledgeBase } from "./dashboard";
import { api, network, problem } from "./network";
import { aSearchResponse } from "./search";

/** 가짜 서버가 받은 것. */
export interface SearchServer {
  /** 화면이 보낸 검색의 본문들. 보낸 차례다. */
  readonly bodies: unknown[];
}

/** 지식베이스 목록에 답한다. 모르면 `default` 하나다. */
export function serveKnowledgeBases(
  knowledgeBases: readonly KnowledgeBase[] = [aKnowledgeBase()],
): void {
  network.use(
    http.get(api("/admin/knowledge-bases"), () =>
      HttpResponse.json({ knowledge_bases: knowledgeBases }),
    ),
  );
}

/**
 * 지식베이스 목록과 검색에 답한다. 검색의 응답은 `answer` 가 정한다. 몇 번째 검색인지를 받아 응답을 낸다(응답 대신 `Response` 를 낼
 * 수도 있다).
 */
export function serveSearch(
  options: {
    readonly knowledgeBases?: readonly KnowledgeBase[];
    readonly answer?: (nth: number) => SearchResponse | Response;
  } = {},
): SearchServer {
  const bodies: unknown[] = [];
  serveKnowledgeBases(options.knowledgeBases);
  network.use(
    http.post(api("/admin/search"), async ({ request }) => {
      const body: unknown = await request.json();
      bodies.push(body);
      const answered = (options.answer ?? (() => aSearchResponse()))(bodies.length);
      return answered instanceof Response ? answered : HttpResponse.json(answered);
    }),
  );
  return { bodies };
}

/** 검색이 서버 오류로 끝난다. `cause`를 주면 그 까닭을 싣는다. */
export function searchUnavailable(cause?: string): Response {
  return HttpResponse.json(
    { ...problem("search_unavailable", "검색을 쓸 수 없다", 503), cause },
    { status: 503 },
  );
}

/** 검색이 칸 하나를 거절한다(422). */
export function searchRejects(field: string): Response {
  return HttpResponse.json(
    {
      ...problem("validation_error", "입력이 올바르지 않다", 422),
      errors: [{ loc: ["body", field], type: "value_error", msg: "서버가 준 글" }],
    },
    { status: 422 },
  );
}
