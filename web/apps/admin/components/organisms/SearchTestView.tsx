"use client";

// 검색 시험의 본문(admin 명세 "검색 시험", 보드 try, try-states, try-m). 질문과 조건(`SearchForm`) 아래 왼쪽에 조건, 오른쪽에 결과(`SearchResults`)가
// 선다. 고른 지식베이스에 현재 색인 버전이 없으면 결과 자리에 "아직 현재 색인 버전이 없습니다" 알림이 서고 검색은 보내지 못한다. 검색을 못
// 했으면 결과 자리에 실패 알림이 서고 적은 질문과 조건은 그대로 남는다. 이 부품은 서버 요청을 모른다.
import { Alert } from "@rag-engine/ui";
import type { ReactNode } from "react";
import type { SearchResponse } from "../../api/search";
import type { KnowledgeBaseChoice, SearchDraft, SearchIssues } from "../../format/search";
import { SearchForm } from "./SearchForm";
import { SearchResults } from "./SearchResults";

interface SearchTestViewProps {
  readonly draft: SearchDraft;
  readonly onChange: (draft: SearchDraft) => void;
  readonly knowledgeBases: readonly KnowledgeBaseChoice[];
  /** 고른 지식베이스에 현재 색인 버전이 없다. 지식베이스 목록의 응답에서 가른다. */
  readonly noCurrentVersion: boolean;
  readonly issues: SearchIssues;
  readonly pending: boolean;
  /** 지식베이스 목록을 읽지 못했거나 아직 읽는 중이라 검색을 보낼 수 없다. */
  readonly unreadable: boolean;
  readonly response: SearchResponse | null;
  /** 검색을 못 했을 때 결과 자리에 설 알림. 없으면 null 이다. */
  readonly failure: ReactNode;
  readonly onSubmit: () => void;
}

export function SearchTestView({
  draft,
  onChange,
  knowledgeBases,
  noCurrentVersion,
  issues,
  pending,
  unreadable,
  response,
  failure,
  onSubmit,
}: SearchTestViewProps) {
  // 알림 제목에는 사람이 읽는 이름을 쓴다. draft 의 값은 UUID 다.
  const chosenName = knowledgeBases.find((item) => item.id === draft.knowledgeBase)?.name ?? "";
  return (
    <SearchForm
      draft={draft}
      onChange={onChange}
      knowledgeBases={knowledgeBases}
      unreadable={unreadable}
      issues={issues}
      pending={pending}
      blocked={unreadable || noCurrentVersion}
      onSubmit={onSubmit}
    >
      {noCurrentVersion ? (
        <div className="min-w-0 flex-1 basis-results">
          <Alert
            tone="warning"
            title={`지식베이스 ${chosenName}에는 아직 현재 색인 버전이 없습니다`}
          >
            <p>
              색인을 다 만들기 전이라 검색할 수 없습니다. MCP 클라이언트가 같은 질문을 보내도 결과를
              받지 못합니다.
            </p>
            <p className="mt-1 text-small text-text-muted">
              대시보드의 색인 칸에서 만드는 중인 색인 버전을 확인하고, 끝난 뒤 다시 검색하세요.
            </p>
          </Alert>
        </div>
      ) : failure !== null ? (
        <div className="min-w-0 flex-1 basis-results">{failure}</div>
      ) : (
        <SearchResults response={response} pending={pending} />
      )}
    </SearchForm>
  );
}
