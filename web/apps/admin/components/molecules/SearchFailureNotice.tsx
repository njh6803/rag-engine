// 검색 시험이 검색되지 않는 까닭의 알림(qdrant-search 명세 "화면: 검색 시험", 그려 둔 보드 try, try-preparing, try-m). 까닭에 따라
// 운영자가 할 일이 다르다. 컨테이너를 살리거나, 기다리거나, 재색인을 시작한다. 사본을 채우는 중은 기다리면 끝나는 일이라 정보 톤이고
// 대시보드로 가는 링크를 둔다. 그 밖은 실패 알림이고 요청 식별자를 싣는다. 까닭이 없는 실패는 이 부품이 아니라 `FailureAlert` 다.
import { Alert } from "@rag-engine/ui";
import Link from "next/link";
import type { SearchCause } from "../../api/search";
import { FailureAlert } from "./FailureAlert";

const FAILED_MESSAGES = {
  qdrant_unreachable:
    "Qdrant에 닿지 못했습니다. 문서와 조각은 그대로 있습니다. Qdrant 컨테이너가 돌고 있는지 확인한 뒤 다시 검색하세요. MCP 클라이언트의 검색도 오류를 받습니다.",
  qdrant_refused:
    "Qdrant가 요청을 거절했습니다. 대시보드에 알림이 있으면 그대로 따르고, 없으면 Qdrant 컨테이너의 로그에서 까닭을 확인하세요. MCP 클라이언트의 검색도 오류를 받습니다.",
  embedding_model_changed:
    "임베딩 모델이 바뀌어 지금 색인으로는 검색할 수 없습니다. 재색인이 끝나면 다시 검색됩니다. 재색인 중이 아니면 지식베이스 화면에서 '재색인 시작'을 누르세요. MCP 클라이언트의 검색도 그때까지 오류를 받습니다.",
} as const satisfies Record<Exclude<SearchCause, "search_copy_filling">, string>;

interface SearchFailureNoticeProps {
  readonly cause: SearchCause;
  /** 검색한 지식베이스의 이름. 사본을 채우는 중의 글에 쓴다. */
  readonly knowledgeBaseName: string;
  readonly requestId: string | null;
}

export function SearchFailureNotice({
  cause,
  knowledgeBaseName,
  requestId,
}: SearchFailureNoticeProps) {
  if (cause === "search_copy_filling") {
    return (
      <Alert tone="info" title="검색을 준비하는 중입니다">
        <div className="flex flex-col gap-1">
          <p className="wrap-anywhere">
            {knowledgeBaseName}의 검색 사본을 조각에서 다시 채우고 있습니다. 다 채우면 저절로
            검색됩니다. MCP 클라이언트의 검색도 그때까지 오류를 받습니다.
          </p>
          <p>
            <Link href="/" className="text-accent hover:text-text">
              대시보드에서 진행 보기
            </Link>
          </p>
        </div>
      </Alert>
    );
  }
  return (
    <FailureAlert
      title="지금은 검색할 수 없습니다"
      message={FAILED_MESSAGES[cause]}
      requestId={requestId}
    />
  );
}
