// 문서 목록의 상태 아래 한 줄(qdrant-search 티켓 05와 17, 그려 둔 보드 cmp-notice, doc-list, doc-list-m). 갈래는 서버가
// `notice` 로 정하고 글은 여기서 정한다. 좁은 폭에서는 짧은 글을 쓴다. 두 글을 함께 그리고 CSS 로 하나만 보인다. Qdrant를
// 기다리는 갈래는 그림대로 아이콘과 짧은 글을 알림 색으로 그린다.
import { Icon } from "@rag-engine/ui";
import type { ReactNode } from "react";
import type { DocumentRow } from "../../api/documents";
import { HistoryIcon } from "../atoms/HistoryIcon";
import { WAITING_TITLES } from "../../format/documents";

type Notice = NonNullable<DocumentRow["notice"]>;

interface NoticeLine {
  readonly text: string;
  readonly short: string;
  readonly icon: ReactNode;
  /** 아이콘과 짧은 글을 알림 색으로 그린다. */
  readonly waiting?: true;
}

const WAITING_ICON = <Icon name="info" size="14" />;

const NOTICES: Readonly<Record<Notice, NoticeLine>> = {
  waiting_unreachable: {
    text: WAITING_TITLES.waiting_unreachable,
    short: "Qdrant 기다림",
    icon: WAITING_ICON,
    waiting: true,
  },
  waiting_no_space: {
    text: WAITING_TITLES.waiting_no_space,
    short: "Qdrant 자리 기다림",
    icon: WAITING_ICON,
    waiting: true,
  },
  waiting_refused: {
    text: WAITING_TITLES.waiting_refused,
    short: "Qdrant 기다림",
    icon: WAITING_ICON,
    waiting: true,
  },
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
  const { text, short, icon, waiting } = NOTICES[notice];
  const tint = waiting === true ? "text-info" : "";
  return (
    <span className="flex items-start gap-1 text-small text-text-muted">
      <span className={`flex shrink-0 pt-px ${tint}`}>{icon}</span>
      <span className="max-wide:hidden">{text}</span>
      <span className={`wide:hidden ${tint}`}>{short}</span>
    </span>
  );
}
