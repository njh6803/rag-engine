// 문서 목록의 상태 아래 한 줄(qdrant-search 티켓 05, 그려 둔 보드 cmp-notice, doc-list, doc-list-m). 갈래는 서버가 `notice` 로
// 정하고 글은 여기서 정한다. 좁은 폭에서는 짧은 글을 쓴다. 두 글을 함께 그리고 CSS 로 하나만 보인다.
import { Icon } from "@rag-engine/ui";
import type { ReactNode } from "react";
import type { DocumentRow } from "../../api/documents";
import { HistoryIcon } from "../atoms/HistoryIcon";

type Notice = NonNullable<DocumentRow["notice"]>;

const NOTICES: Readonly<
  Record<Notice, { readonly text: string; readonly short: string; readonly icon: ReactNode }>
> = {
  old_settings: { text: "옛 설정으로 검색 중", short: "옛 설정", icon: <HistoryIcon /> },
  still_searchable: {
    text: "검색은 그대로 됩니다",
    short: "그대로 검색됨",
    icon: <Icon name="circle-check" size="14" />,
  },
  not_searchable: {
    text: "검색되지 않습니다",
    short: "검색되지 않음",
    icon: <Icon name="circle-minus" size="14" />,
  },
};

export function DocumentNoticeLine({ notice }: { readonly notice: Notice }) {
  const { text, short, icon } = NOTICES[notice];
  return (
    <span className="flex items-start gap-1 text-small text-text-muted">
      <span className="flex shrink-0 pt-px">{icon}</span>
      <span className="max-wide:hidden">{text}</span>
      <span className="wide:hidden">{short}</span>
    </span>
  );
}
