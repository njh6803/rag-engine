// 검색 시험의 훅(admin 명세 "검색 시험", 티켓 14). 지식베이스 목록은 30초마다 다시 읽는다. 지식베이스의 현재 색인 버전이 생기거나 없어진
// 것을 화면이 따라가게 하려는 것이다. 목록의 키는 대시보드와 따로 둔다(같은 키를 두 곳에서 주기로 읽지 않는다). 검색은 질문을 든
// 요청이라 SWR 의 키와 캐시에 올리지 않고 요청 하나씩 보낸다(질문이 키 글자로 남지 않는다).

import { useCallback, useRef, useState } from "react";
import { readKnowledgeBases, type KnowledgeBase } from "../../../api/dashboard";
import { RequestFailure, unreachable } from "../../../api/failure";
import { runSearch, type SearchBody, type SearchResponse } from "../../../api/search";
import { type PolledRead, usePolledRead } from "../../usePolledRead";

export const searchKeys = {
  knowledgeBases: () => ["search", "knowledge-bases"] as const,
};

/** 지식베이스 목록. 고르는 칸과 "현재 색인 버전이 없다"는 판정이 쓴다. */
export function useSearchKnowledgeBases(): PolledRead<readonly KnowledgeBase[]> {
  return usePolledRead(searchKeys.knowledgeBases(), readKnowledgeBases);
}

/** 검색 한 번의 상태. */
export interface SearchRun {
  /** 검색이 가는 동안 참이다. */
  readonly pending: boolean;
  /** 마지막 검색의 응답. 새 검색을 보내면 비고, 실패해도 비어 있다. */
  readonly response: SearchResponse | null;
  /** 마지막 검색의 실패. 다음 검색을 보내면 걷힌다. */
  readonly failure: RequestFailure | null;
  /** 검색을 보낸다. 앞서 보낸 검색의 응답이 늦게 와도 가장 나중에 보낸 검색의 결과만 쓴다. */
  readonly run: (body: SearchBody) => Promise<void>;
}

interface State {
  readonly pending: boolean;
  readonly response: SearchResponse | null;
  readonly failure: RequestFailure | null;
}

export function useSearchRun(): SearchRun {
  const [state, setState] = useState<State>({ pending: false, response: null, failure: null });
  const latest = useRef(0);
  const run = useCallback(async (body: SearchBody) => {
    latest.current += 1;
    const mine = latest.current;
    setState({ pending: true, response: null, failure: null });
    try {
      const response = await runSearch(body);
      if (mine === latest.current) {
        setState({ pending: false, response, failure: null });
      }
    } catch (error: unknown) {
      // 계약과 다른 응답을 읽다 난 오류도 실패로 알려, 화면이 "검색하는 중"에 갇히지 않게 한다.
      const failure = error instanceof RequestFailure ? error : unreachable(error);
      if (mine === latest.current) {
        setState({ pending: false, response: null, failure });
      }
    }
  }, []);
  return { ...state, run };
}
