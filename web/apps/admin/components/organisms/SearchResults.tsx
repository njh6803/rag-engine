// 검색 시험의 결과 영역(admin 명세 "검색 시험", 보드 try, try-states). 상태는 넷이다. 검색하는 중, 결과가 있다, 결과가 없다, 아직
// 검색하지 않았다. 지식베이스에 현재 색인 버전이 없다는 알림과 검색을 못 했다는 알림은 이 영역 밖(`SearchTestView`)이 그린다. 이 부품은
// 요청을 모른다.
import { Icon, Progress } from "@rag-engine/ui";
import type { SearchResponse } from "../../api/search";
import { resultsHeading } from "../../format/search";
import { SearchResultCard } from "../molecules/SearchResultCard";

interface SearchResultsProps {
  /** 마지막 검색의 응답. 검색하는 중이거나 아직 검색하지 않았으면 null 이다. */
  readonly response: SearchResponse | null;
  /** 검색이 가는 동안 참이다. */
  readonly pending: boolean;
}

export function SearchResults({ response, pending }: SearchResultsProps) {
  if (pending) {
    return (
      <section aria-label="검색 결과" className="min-w-0 flex-1 basis-results">
        <Progress value={null} label="검색하는 중" />
      </section>
    );
  }
  if (response === null) {
    return (
      <section
        aria-label="검색 결과"
        className="flex min-w-0 flex-1 basis-results flex-col gap-2 text-text-muted"
      >
        <p className="text-body">
          질문을 적고 검색하면 MCP 클라이언트가 받는 결과가 여기에 섭니다.
        </p>
      </section>
    );
  }
  return (
    <section
      aria-labelledby="search-results"
      className="flex min-w-0 flex-1 basis-results flex-col gap-3"
    >
      <h2 id="search-results" className="text-body font-semibold">
        {resultsHeading(response.results.length, response.took_ms)}
      </h2>
      {response.results.length === 0 ? (
        <div className="flex flex-col items-center gap-2 rounded-m bg-bg-raised px-4 py-8 text-center">
          <Icon name="search" size="20" />
          <p className="text-body">맞는 조각이 없습니다.</p>
          <p className="text-small text-text-muted">
            질문을 다른 말로 바꾸거나, 최소 점수를 낮추거나, 갱신일 범위를 넓혀 보세요.
          </p>
        </div>
      ) : (
        response.results.map((hit) => <SearchResultCard key={hit.chunk_id} hit={hit} />)
      )}
    </section>
  );
}
